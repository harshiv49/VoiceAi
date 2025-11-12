import logging
from typing import Dict
from fastapi import WebSocket

logger = logging.getLogger(__name__)

# --- WebSocket Connection Manager ---
class ConnectionManager:
    def __init__(self):
        # Stores active connections: {username: WebSocket}
        self.active_connections: Dict[str, WebSocket] = {}

    async def connect(self, username: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections[username] = websocket
        logger.info(f"WebSocket connected: {username}")

    def disconnect(self, username: str):
        if username in self.active_connections:
            del self.active_connections[username]
            logger.info(f"WebSocket disconnected: {username}")

    async def broadcast_status_update(self):
        # Get all current online supervisors
        online_users = list(self.active_connections.keys())
        message = {"type": "presence_update", "online_users": online_users}
        
        # Send the updated list to EVERY connected client
        for username, websocket in self.active_connections.items():
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.warning(f"Failed to send presence to {username}: {e}")
                
manager = ConnectionManager()
