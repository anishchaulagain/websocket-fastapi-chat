from typing import Dict, Set
from fastapi import WebSocket, WebSocketDisconnect
import json
from src.database import get_database
from src.model.chat import Message
from datetime import datetime, timezone
from bson import ObjectId


class ConnectionManager:
    def __init__(self):
        # Map of user_id -> Set of WebSocket connections
        self.active_connections: Dict[str, Set[WebSocket]] = {}
        # Map of chat_id -> Set of user_ids
        self.chat_connections: Dict[str, Set[str]] = {}

    async def connect(self, websocket: WebSocket, user_id: str):
        """Connect a user's WebSocket"""
        await websocket.accept()
        if user_id not in self.active_connections:
            self.active_connections[user_id] = set()
        self.active_connections[user_id].add(websocket)

    def disconnect(self, websocket: WebSocket, user_id: str):
        """Disconnect a user's WebSocket"""
        if user_id in self.active_connections:
            self.active_connections[user_id].discard(websocket)
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]

    async def send_personal_message(self, message: str, user_id: str):
        """Send message to a specific user"""
        if user_id in self.active_connections:
            disconnected = set()
            for connection in self.active_connections[user_id]:
                try:
                    await connection.send_text(message)
                except:
                    disconnected.add(connection)
            # Clean up disconnected connections
            for conn in disconnected:
                self.active_connections[user_id].discard(conn)

    async def send_to_chat(self, message: dict, chat_id: str):
        """Send message to all participants of a chat"""
        db = get_database()
        chat = await db.chats.find_one({"_id": ObjectId(chat_id)})
        if not chat:
            return
        
        participants = chat.get("participants", [])
        for participant_id in participants:
            await self.send_personal_message(json.dumps(message), participant_id)

    async def broadcast_to_chat(self, message: dict, chat_id: str, exclude_user: str = None):
        """Broadcast message to all participants except sender"""
        db = get_database()
        chat = await db.chats.find_one({"_id": ObjectId(chat_id)})
        if not chat:
            return
        
        participants = chat.get("participants", [])
        for participant_id in participants:
            if participant_id != exclude_user:
                await self.send_personal_message(json.dumps(message), participant_id)


manager = ConnectionManager()


async def save_message_to_db(message_data: dict) -> Message:
    """Save message to database"""
    db = get_database()
    
    # Verify chat exists and user is participant
    chat = await db.chats.find_one({"_id": ObjectId(message_data["chat_id"])})
    if not chat:
        raise ValueError("Chat not found")
    
    if message_data["sender_id"] not in chat.get("participants", []):
        raise ValueError("User is not a participant of this chat")
    
    # Create message document
    message_dict = {
        "content": message_data["content"],
        "sender_id": message_data["sender_id"],
        "chat_id": message_data["chat_id"],
        "read_by": [message_data["sender_id"]],
        "created_at": datetime.now(timezone.utc)
    }
    
    result = await db.messages.insert_one(message_dict)
    message_dict["id"] = str(result.inserted_id)
    
    # Update chat's updated_at timestamp
    await db.chats.update_one(
        {"_id": ObjectId(message_data["chat_id"])},
        {"$set": {"updated_at": datetime.now(timezone.utc)}}
    )
    
    return Message(**message_dict)

