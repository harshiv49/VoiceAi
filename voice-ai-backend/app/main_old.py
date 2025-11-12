import logging
import uvicorn
import uuid
import decimal
import time
from fastapi import FastAPI, HTTPException, Body, Depends, Header, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware 
from .qdrant_client import qdrant_client, transformer, COLLECTION_NAME, load_initial_data, qdrant_search
import os
from app.config import (
    requests_table,      
    supervisors_table,
    transfers_table,
)
from contextlib import asynccontextmanager
from .websocket_manager import manager
from typing import Dict
from boto3.dynamodb.conditions import Key
from .utils import (
    verify_api_key,
)
from .config import twilio_client, TWILIO_PHONE_NUMBER
from .controllers import supervisor as supervisor_controller
from .controllers import requests as requests_controller
# Helper to convert Decimal objects returned by DynamoDB into native Python types
from decimal import Decimal
from .models import DeclineTransferPayload,PhoneTransferPayload


# --- Logging Setup ---
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


def _decimal_to_native(obj):
    """Recursively convert Decimal objects to floats or ints for JSON serialization."""
    if isinstance(obj, Decimal):
        # If it's an integer value, cast to int, else float.
        try:
            if obj == obj.to_integral_value():
                return int(obj)
        except Exception:
            pass
        return float(obj)
    if isinstance(obj, dict):
        return {k: _decimal_to_native(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_decimal_to_native(v) for v in obj]
    return obj


# --- FastAPI App Setup ---
app = FastAPI(title="voice-ai-backend")

# --- ADD THIS ENTIRE BLOCK TO FIX CORS ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows all origins (for testing)
    # You should restrict this to your frontend's URL in production
    # e.g., ["https://your-supervisor-ui.com"]
    allow_credentials=True,
    allow_methods=["*"],  # Allows all methods (GET, POST, etc.)
    allow_headers=["*"],  # Allows all headers (including x-api-key)
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("FastAPI application startup...")
    if os.environ.get("IS_LOCAL_DEV", "true").lower() == "true":
        logger.info("IS_LOCAL_DEV is true, running local data load...")
        load_initial_data()
    else:
        logger.info("IS_LOCAL_DEV is false (production), skipping data load.")
    yield
    logger.info("FastAPI application shutdown...")


# Include controllers (MVC-like routers)
app.include_router(supervisor_controller.router)
app.include_router(requests_controller.router)




@app.get("/health")
async def health():
    return {"status": "ok", "qdrant_connected": qdrant_client is not None}



# --- WebSocket Endpoint for Presence ---
@app.websocket("/ws/presence/{username}")
async def websocket_presence_endpoint(websocket: WebSocket, username: str):
    """
    Handles the persistent WebSocket connection for a supervisor's presence.
    """
    await manager.connect(username, websocket)
    
    # Set status to ONLINE in DynamoDB
    try:
        supervisors_table.update_item(
            Key={'username': username},
            UpdateExpression="set availability_status = :s, last_heartbeat = :t, websocket_id = :ws",
            ExpressionAttributeValues={
                ':s': 'ONLINE',
                ':t': decimal.Decimal(str(time.time())),
                ':ws': websocket.client.host # Store a unique ID for this connection
            }
        )
    except Exception as e:
        logger.error(f"Failed to set user {username} to ONLINE in DynamoDB: {e}")
        # Don't broadcast, just disconnect
        manager.disconnect(username)
        return

    await manager.broadcast_status_update() # Tell everyone who is here
    
    try:
        while True:
            # Just keep the connection alive.
            # In a real app, this would receive heartbeat pings
            data = await websocket.receive_text()
            if data == "ping":
                # Update heartbeat timestamp
                supervisors_table.update_item(
                    Key={'username': username},
                    UpdateExpression="set last_heartbeat = :t",
                    ExpressionAttributeValues={':t': decimal.Decimal(str(time.time()))}
                )
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        logger.info(f"WebSocket for {username} disconnected.")
    except Exception as e:
        logger.error(f"Error in WebSocket for {username}: {e}")
    finally:
        # --- Cleanup ---
        manager.disconnect(username)
        # Set status to OFFLINE in DynamoDB
        try:
            supervisors_table.update_item(
                Key={'username': username},
                UpdateExpression="set availability_status = :s, websocket_id = :ws",
                ExpressionAttributeValues={
                    ':s': 'OFFLINE',
                    ':ws': None
                }
            )
        except Exception as e:
            logger.error(f"Failed to set user {username} to OFFLINE in DynamoDB: {e}")
        
        await manager.broadcast_status_update() # Tell everyone they left




# --- Helper functions to make `handle_user_query` readable ---
def _check_system_ready(query: str, caller_id: str, room_name: str) -> bool:
    """Return True when minimal inputs and qdrant components are present.

    This mirrors the original `if not all([...])` check exactly.
    """
    return all([query, caller_id, room_name, qdrant_client, transformer])


def _search_query(query: str):
    """Perform the Qdrant search using the existing `qdrant_search` helper.

    Kept as a single-line wrapper so callers read clearly.
    """
    return qdrant_search(query)


def _find_fresh_supervisor(threshold_seconds: int = 30 * 60):
    """Query DynamoDB for a fresh, ONLINE supervisor.

    Returns a tuple (supervisor_id, supervisor_name) or (None, None) when
    no suitable supervisor is found. This reproduces the original query and
    filtering logic exactly.
    """
    try:
        thirty_minutes_ago = decimal.Decimal(str(time.time() - threshold_seconds))
        response = supervisors_table.query(
                    IndexName='AvailabilityIndex',
                    KeyConditionExpression=Key('availability_status').eq('ONLINE') & Key('last_heartbeat').gt(thirty_minutes_ago),
                    ScanIndexForward=True, # Sort by last_heartbeat (oldest first)
                    Limit=1
                )

        if response.get("Count", 0) > 0:
            sup = response.get("Items", [])[0]
            return sup.get("username"), sup.get("full_name")
        return None, None
    except Exception as e:
        logger.error(f"Failed to query supervisor availability: {e}. Sticking with 'pending' ticket.")
        return None, None


def _create_transfer_log(transfer_id: str, room_name: str, caller_id: str, supervisor_id: str, current_timestamp, request_id: str):
    """Create an item in the `transfers_table` exactly as the original code does."""
    ttl_timestamp = int(time.time()) + (24 * 60 * 60)
    transfers_table.put_item(
        Item={
            "transfer_id": transfer_id,
            "call_id": room_name,
            "customer_phone": caller_id,
            "supervisor_username": supervisor_id,
            "status": "pending_invite",
            "created_at": current_timestamp,
            "expires_at": current_timestamp + 30,
            "TTL": decimal.Decimal(ttl_timestamp),
            "associated_request_id": request_id,
        }
    )


def _save_request_ticket(request_id: str, caller_id: str, query: str, ticket_status: str, current_timestamp):
    """Persist the ticket into `requests_table` (same fields and order)."""
    requests_table.put_item(
        Item={
            "request_id": request_id,
            "caller_id": caller_id,
            "query_text": query,
            "status": ticket_status,
            "created_at": current_timestamp,
        }
    )


@app.post("/handle-user-query", dependencies=[Depends(verify_api_key)])
async def handle_user_query(query_data: dict = Body(...)):
    """Main handler split into small helpers above for readability.

    The behavior is unchanged; the function calls the helpers and returns
    the same dicts as before.
    """
    query = query_data.get("query")
    caller_id = query_data.get("caller_id")
    room_name = query_data.get("room_name")

    # Exactly the original readiness check.
    if not _check_system_ready(query, caller_id, room_name):
        logger.error("Backend is not fully configured (QDrant/model/room missing or bad request)")
        return {"status": "failure", "reason": "My internal systems are currently offline."}

    logger.info(f"Backend received query: {query} from {caller_id}")

    try:
        search_results = _search_query(query)

        if search_results:
            # --- SUCCESS CASE ---
            context = search_results[0].payload["answer"]
            logger.info(f"Found context: {context}")
            return {"status": "success", "context": context}
        else:
            # --- FAILURE CASE (pessimistic logic) ---
            logger.warning(f"No context found for: {query}. Creating ticket first.")

            request_id = str(uuid.uuid4())
            current_timestamp = decimal.Decimal(str(time.time()))
            ticket_status = "pending_resolution"

            supervisor_id = None
            supervisor_name = None
            transfer_id = None

            sup_id, sup_name = _find_fresh_supervisor()
            if sup_id:
                supervisor_id = sup_id
                supervisor_name = sup_name
                ticket_status = "pending_summary"

                transfer_id = str(uuid.uuid4())
                _create_transfer_log(transfer_id, room_name, caller_id, supervisor_id, current_timestamp, request_id)
                logger.info(f"Created 'Transfers' log {transfer_id} for {supervisor_id}.")
            else:
                logger.warning("Found 0 supervisors who are ONLINE and FRESH. Sticking with 'pending_resolution' ticket.")

            _save_request_ticket(request_id, caller_id, query, ticket_status, current_timestamp)
            logger.info(f"Created request {request_id} with status '{ticket_status}'.")

            if supervisor_id:
                return {
                    "status": "transfer_phone_available",
                    "reason": f"I couldn't find an answer for that, but my supervisor {supervisor_name} is available right now.",
                    "supervisor_id": supervisor_id,
                    "supervisor_name": supervisor_name,
                    "request_id": request_id,
                    "transfer_id": transfer_id,
                }
            else:
                return {
                    "status": "failure",
                    "reason": "I couldn't find an answer for that.",
                    "request_id": request_id,
                }

    except Exception as e:
        logger.error(f"Error in handle_user_query: {e}")
        return {"status": "failure", "reason": f"An unexpected error occurred: {e}"}




# --- NEW ENDPOINT: FOR WHEN THE USER SAYS "NO" ---
@app.post("/decline-transfer", dependencies=[Depends(verify_api_key)])
async def decline_transfer(payload: DeclineTransferPayload):
    """
    The agent calls this when the user DECLINES a transfer offer.
    This "rolls back" the transfer you "pessimistically" created.
    """
    logger.info(f"User declined transfer. Rolling back request {payload.request_id}")
    try:
        # 1. Flip the Requests ticket from 'pending_summary' back to 'pending'
        requests_table.update_item(
            Key={'request_id': payload.request_id},
            UpdateExpression="set #s = :s",
            ExpressionAttributeNames={'#s': 'status'},
            ExpressionAttributeValues={':s': 'pending'}
        )
        
        # 2. Delete the (now-unneeded) log from the Transfers table
        transfers_table.delete_item(
            Key={'transfer_id': payload.transfer_id}
        )
        
        logger.info(f"Rollback complete for request {payload.request_id}.")
        return {"status": "success", "message": "Transfer declined and ticket updated."}
        
    except Exception as e:
        logger.error(f"Error during transfer decline: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/initiate-phone-transfer", dependencies=[Depends(verify_api_key)])
async def initiate_phone_transfer(payload: PhoneTransferPayload):
    """
    1. Send the context SMS to the supervisor.
    2. Set the supervisor to "BUSY".
    3. Update the Transfer log status.
    4. Return the supervisor's phone number to the agent.
    """
    logger.info(f"Attempting to initiate phone transfer to {payload.supervisor_id}")
    
    try:
        # --- RACE CONDITION CHECK ---
        response = supervisors_table.get_item(Key={'username': payload.supervisor_id})
        supervisor = response.get('Item')
        
        # We also check the *30-minute window* again, just to be safe
        thirty_minutes_ago = decimal.Decimal(str(time.time() - (30 * 60)))
        
        if not supervisor or \
           supervisor.get('availability_status') != 'ONLINE' or \
           supervisor.get('last_heartbeat', 0) < thirty_minutes_ago:
            
            logger.warning(f"Race condition: {payload.supervisor_id} is no longer 'ONLINE' or 'FRESH'.")
            return {"status": "error", "reason": "Supervisor is no longer available."}
        
        supervisor_phone = supervisor.get('phone_number')
        if not supervisor_phone:
            logger.error(f"Supervisor {payload.supervisor_id} has no phone number.")
            return {"status": "error", "reason": "Supervisor has no phone number configured."}

        # --- 1. Set Supervisor to "BUSY" ---
        current_timestamp = decimal.Decimal(str(time.time()))
        supervisors_table.update_item(
            Key={'username': payload.supervisor_id},
            UpdateExpression="set availability_status = :s, last_heartbeat = :t",
            ExpressionAttributeValues={
                ':s': 'BUSY',
                ':t': current_timestamp
            }
        )
        
        # --- 2. Send the Context SMS ---
        sms_body = (
            f"Incoming Call Transfer from: {payload.caller_id}\n\n"
            f"Query: \"{payload.query_text}\"\n\n"
            f"Connecting you now..."
        )
        logger.info(f"Sending context SMS to supervisor {payload.supervisor_id} at {supervisor_phone}")
        if twilio_client and TWILIO_PHONE_NUMBER:
            message = twilio_client.messages.create(
                body=sms_body,
                from_=TWILIO_PHONE_NUMBER,
                to=supervisor_phone
            )
            logger.info(f"Sent context SMS (SID: {message.sid}) to supervisor {payload.supervisor_id}")
        else:
            logger.warning("Twilio not configured. Simulating SMS send to supervisor.")
            logger.info(f"SMS to {supervisor_phone}: {sms_body}")

        # --- 3. Update the Transfer Log status ---
        transfers_table.update_item(
            Key={'transfer_id': payload.transfer_id},
            UpdateExpression="set #s = :s",
            ExpressionAttributeNames={'#s': 'status'},
            ExpressionAttributeValues={':s': 'initiated'}
        )
        
        # --- 4. Return the phone number to the agent ---
        return {"status": "success", "phone_number": supervisor_phone}
        
    except Exception as e:
        logger.error(f"Error during phone transfer initiation: {e}")
        # Rollback: Set supervisor back to ONLINE
        supervisors_table.update_item(
            Key={'username': payload.supervisor_id},
            UpdateExpression="set availability_status = :s",
            ExpressionAttributeValues={':s': 'ONLINE'}
        )
        return {"status": "error", "reason": f"An unexpected server error occurred: {e}"}



# Main entry point to run the FastAPI server
if __name__ == "__main__":
    logger.info("Starting FastAPI RAG server on http://localhost:8000...")
    uvicorn.run(app, host="0.0.0.0", port=8000)