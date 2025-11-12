import logging
import uvicorn
import time
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware 
from pynamodb.exceptions import DoesNotExist
from .qdrant_client import qdrant_client, load_initial_data, get_cache_stats, clear_embedding_cache
import os
from contextlib import asynccontextmanager
from .websocket_manager import manager
from .api import api_router
from .db_models import SupervisorModel


# --- Logging Setup ---
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager - runs on startup and shutdown"""
    logger.info("FastAPI application startup...")
    # Always load initial data with caching - it's fast and cheap!
    logger.info("Loading Qdrant knowledge base (with embedding cache)...")
    load_initial_data()
    yield
    logger.info("FastAPI application shutdown...")


# --- FastAPI App Setup ---
app = FastAPI(title="voice-ai-backend", lifespan=lifespan)

# --- CORS Middleware ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows all origins (for testing)
    # You should restrict this to your frontend's URL in production
    # e.g., ["https://your-supervisor-ui.com"]
    allow_credentials=True,
    allow_methods=["*"],  # Allows all methods (GET, POST, etc.)
    allow_headers=["*"],  # Allows all headers (including x-api-key)
)


# Include API router (all routes under /api prefix)
app.include_router(api_router)


@app.get("/health")
async def health():
    cache_stats = get_cache_stats()
    return {
        "status": "ok", 
        "qdrant_connected": qdrant_client is not None,
        "embedding_cache": cache_stats
    }


@app.post("/admin/cache/clear")
async def clear_cache():
    """Clear the embedding cache. Useful when changing embedding models."""
    deleted = clear_embedding_cache()
    return {"status": "cleared", "files_deleted": deleted}


@app.get("/admin/cache/stats")
async def cache_stats():
    """Get embedding cache statistics."""
    return get_cache_stats()


# --- WebSocket Endpoint for Presence ---
@app.websocket("/ws/presence/{username}")
async def websocket_presence_endpoint(websocket: WebSocket, username: str):
    """
    Handles the persistent WebSocket connection for a supervisor's presence.
    """
    await manager.connect(username, websocket)
    
    # Set status to ONLINE using PynamoDB
    try:
        supervisor = SupervisorModel.get(username)
        supervisor.availability_status = "ONLINE"
        supervisor.last_heartbeat = time.time()
        supervisor.websocket_id = websocket.client.host
        supervisor.save()
    except DoesNotExist:
        logger.error(f"Supervisor {username} not found in database")
        manager.disconnect(username)
        return
    except Exception as e:
        logger.error(f"Failed to set user {username} to ONLINE: {e}")
        manager.disconnect(username)
        return

    await manager.broadcast_status_update() # Tell everyone who is here
    
    try:
        while True:
            # Keep connection alive and handle heartbeat pings
            data = await websocket.receive_text()
            if data == "ping":
                # Update heartbeat timestamp
                try:
                    supervisor = SupervisorModel.get(username)
                    supervisor.last_heartbeat = time.time()
                    supervisor.save()
                    await websocket.send_text("pong")
                except DoesNotExist:
                    logger.warning(f"Supervisor {username} disappeared during heartbeat")
                    break
                except Exception as e:
                    logger.warning(f"Heartbeat update failed for {username}: {e}")
    except WebSocketDisconnect:
        logger.info(f"WebSocket for {username} disconnected.")
    except Exception as e:
        logger.error(f"Error in WebSocket for {username}: {e}")
    finally:
        # --- Cleanup ---
        manager.disconnect(username)
        # Set status to OFFLINE
        try:
            supervisor = SupervisorModel.get(username)
            supervisor.availability_status = "OFFLINE"
            supervisor.websocket_id = None
            supervisor.save()
        except DoesNotExist:
            logger.warning(f"Supervisor {username} not found during cleanup")
        except Exception as e:
            logger.error(f"Failed to set user {username} to OFFLINE: {e}")
        
        await manager.broadcast_status_update() # Tell everyone they left


# Main entry point to run the FastAPI server
if __name__ == "__main__":
    logger.info("Starting FastAPI RAG server on http://localhost:8000...")
    uvicorn.run(app, host="0.0.0.0", port=8000)
