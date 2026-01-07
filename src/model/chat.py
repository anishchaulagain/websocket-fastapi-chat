from pydantic import BaseModel, ConfigDict
from typing import List, Optional
from datetime import datetime
from bson import ObjectId


class MessageBase(BaseModel):
    content: str
    sender_id: str
    chat_id: str


class MessageCreate(MessageBase):
    pass


class Message(MessageBase):
    id: str
    created_at: datetime
    read_by: List[str] = []

    model_config = ConfigDict(from_attributes=True)


class ChatBase(BaseModel):
    name: Optional[str] = None
    is_group: bool = False
    participants: List[str] = []


class ChatCreate(ChatBase):
    pass


class Chat(ChatBase):
    id: str
    created_by: str
    created_at: datetime
    updated_at: datetime
    last_message: Optional[Message] = None

    model_config = ConfigDict(from_attributes=True)


class ChatWithMessages(Chat):
    messages: List[Message] = []

