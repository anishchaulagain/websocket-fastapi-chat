from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, Query
from jose import jwt, JWTError
from src.config import settings
from src.websocket_manager import manager, save_message_to_db
import json

router = APIRouter()


async def get_user_from_token(token: str) -> str:
    """Get user ID from JWT token"""
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        email: str = payload.get("sub")
        if email is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        from src.auth import get_user_by_email
        user = await get_user_by_email(email)
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        
        return str(user.id)
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")


@router.websocket("/ws/{chat_id}")
async def websocket_endpoint(websocket: WebSocket, chat_id: str, token: str = Query(...)):
    """WebSocket endpoint for real-time chat"""
    try:
        user_id = await get_user_from_token(token)
        
        # Verify user is participant of chat
        from src.database import get_database
        from bson import ObjectId
        
        db = get_database()
        chat = await db.chats.find_one({"_id": ObjectId(chat_id)})
        if not chat:
            await websocket.close(code=1008, reason="Chat not found")
            return
        
        if user_id not in chat.get("participants", []):
            await websocket.close(code=1008, reason="Not a participant")
            return
        
        # Connect WebSocket
        await manager.connect(websocket, user_id)
        
        try:
            while True:
                data = await websocket.receive_text()
                message_data = json.loads(data)
                
                # Validate message data
                if "content" not in message_data or not message_data["content"].strip():
                    await websocket.send_text(json.dumps({"error": "Message content is required"}))
                    continue
                
                # Save message to database
                message_dict = {
                    "content": message_data["content"],
                    "sender_id": user_id,
                    "chat_id": chat_id
                }
                
                try:
                    saved_message = await save_message_to_db(message_dict)
                    
                    # Prepare message for broadcasting
                    broadcast_message = {
                        "type": "message",
                        "data": {
                            "id": saved_message.id,
                            "content": saved_message.content,
                            "sender_id": saved_message.sender_id,
                            "chat_id": saved_message.chat_id,
                            "created_at": saved_message.created_at.isoformat(),
                            "read_by": saved_message.read_by
                        }
                    }
                    
                    # Broadcast to all participants except sender
                    await manager.broadcast_to_chat(broadcast_message, chat_id, exclude_user=user_id)
                    
                    # Send confirmation to sender
                    await websocket.send_text(json.dumps({
                        "type": "message_sent",
                        "data": broadcast_message["data"]
                    }))
                    
                except Exception as e:
                    await websocket.send_text(json.dumps({"error": str(e)}))
                    
        except WebSocketDisconnect:
            manager.disconnect(websocket, user_id)
            
    except HTTPException as e:
        await websocket.close(code=1008, reason=e.detail)
    except Exception as e:
        await websocket.close(code=1011, reason=str(e))

