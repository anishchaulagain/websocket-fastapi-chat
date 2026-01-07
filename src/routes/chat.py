from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from src.auth import get_current_active_user
from src.database import get_database
from src.model.chat import Chat, ChatCreate, ChatWithMessages, Message, MessageCreate
from src.model.user import UserInDB
from bson import ObjectId
from datetime import datetime, timezone

router = APIRouter(prefix="/api/chats", tags=["chats"])


@router.post("", response_model=Chat, status_code=status.HTTP_201_CREATED)
async def create_chat(
    chat_data: ChatCreate,
    current_user: UserInDB = Depends(get_current_active_user)
):
    """Create a new chat (1-to-1 or group)"""
    db = get_database()
    
    # Validate participants
    if not chat_data.participants:
        raise HTTPException(status_code=400, detail="Chat must have at least one participant")
    
    # For 1-to-1 chat, ensure exactly 2 participants including current user
    if not chat_data.is_group:
        if len(chat_data.participants) != 1:
            raise HTTPException(status_code=400, detail="1-to-1 chat must have exactly one other participant")
        
        # Check if 1-to-1 chat already exists
        existing_chat = await db.chats.find_one({
            "is_group": False,
            "participants": {"$all": [str(current_user.id), chat_data.participants[0]]},
            "$expr": {"$eq": [{"$size": "$participants"}, 2]}
        })
        if existing_chat:
            existing_chat["id"] = str(existing_chat["_id"])
            return Chat(**existing_chat)
    
    # Verify all participants exist
    participant_ids = [str(current_user.id)] + chat_data.participants
    users = await db.users.find({"_id": {"$in": [ObjectId(pid) for pid in participant_ids]}}).to_list(length=None)
    if len(users) != len(participant_ids):
        raise HTTPException(status_code=400, detail="One or more participants not found")
    
    # Create chat
    chat_dict = {
        "name": chat_data.name,
        "is_group": chat_data.is_group,
        "participants": participant_ids,
        "created_by": str(current_user.id),
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc)
    }
    
    result = await db.chats.insert_one(chat_dict)
    chat_dict["id"] = str(result.inserted_id)
    
    return Chat(**chat_dict)


@router.put("/{chat_id}/participants", response_model=Chat)
async def add_participants(
    chat_id: str,
    participant_ids: List[str],
    current_user: UserInDB = Depends(get_current_active_user)
):
    """Add participants to a group chat"""
    db = get_database()
    chat = await db.chats.find_one({"_id": ObjectId(chat_id)})
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    # Only group chats can have participants added
    if not chat.get("is_group", False):
        raise HTTPException(status_code=400, detail="Can only add participants to group chats")
    
    # Check if user is a participant (or admin)
    if str(current_user.id) not in chat.get("participants", []) and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Not a participant of this chat")
    
    # Verify all new participants exist and are approved
    from src.model.user import ApprovalStatus
    new_participants = await db.users.find({
        "_id": {"$in": [ObjectId(pid) for pid in participant_ids]},
        "approval_status": ApprovalStatus.APPROVED.value
    }).to_list(length=None)
    
    if len(new_participants) != len(participant_ids):
        raise HTTPException(status_code=400, detail="One or more participants not found or not approved")
    
    # Add new participants (avoid duplicates)
    existing_participants = set(chat.get("participants", []))
    new_participant_ids = [str(p["_id"]) for p in new_participants]
    all_participants = list(existing_participants.union(new_participant_ids))
    
    await db.chats.update_one(
        {"_id": ObjectId(chat_id)},
        {"$set": {
            "participants": all_participants,
            "updated_at": datetime.now(timezone.utc)
        }}
    )
    
    updated_chat = await db.chats.find_one({"_id": ObjectId(chat_id)})
    updated_chat["id"] = str(updated_chat["_id"])
    return Chat(**updated_chat)


@router.get("", response_model=List[Chat])
async def get_user_chats(
    current_user: UserInDB = Depends(get_current_active_user)
):
    """Get all chats for current user"""
    db = get_database()
    chats = []
    async for chat in db.chats.find({"participants": str(current_user.id)}).sort("updated_at", -1):
        chat["id"] = str(chat["_id"])
        
        # Get last message
        last_message = await db.messages.find_one(
            {"chat_id": chat["id"]},
            sort=[("created_at", -1)]
        )
        if last_message:
            last_message["id"] = str(last_message["_id"])
            chat["last_message"] = Message(**last_message)
        
        chats.append(Chat(**chat))
    return chats


@router.get("/{chat_id}", response_model=ChatWithMessages)
async def get_chat(
    chat_id: str,
    current_user: UserInDB = Depends(get_current_active_user)
):
    """Get chat with messages"""
    db = get_database()
    chat = await db.chats.find_one({"_id": ObjectId(chat_id)})
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    # Check if user is a participant
    if str(current_user.id) not in chat.get("participants", []):
        raise HTTPException(status_code=403, detail="Not a participant of this chat")
    
    chat["id"] = str(chat["_id"])
    
    # Get messages
    messages = []
    async for msg in db.messages.find({"chat_id": chat_id}).sort("created_at", 1):
        msg["id"] = str(msg["_id"])
        messages.append(Message(**msg))
    
    chat["messages"] = messages
    
    return ChatWithMessages(**chat)


@router.get("/{chat_id}/messages", response_model=List[Message])
async def get_chat_messages(
    chat_id: str,
    skip: int = 0,
    limit: int = 50,
    current_user: UserInDB = Depends(get_current_active_user)
):
    """Get messages for a chat"""
    db = get_database()
    chat = await db.chats.find_one({"_id": ObjectId(chat_id)})
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    # Check if user is a participant
    if str(current_user.id) not in chat.get("participants", []):
        raise HTTPException(status_code=403, detail="Not a participant of this chat")
    
    messages = []
    async for msg in db.messages.find({"chat_id": chat_id}).sort("created_at", -1).skip(skip).limit(limit):
        msg["id"] = str(msg["_id"])
        messages.append(Message(**msg))
    
    return list(reversed(messages))

