from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from src.auth import get_current_active_user, get_current_admin_user
from src.database import get_database
from src.model.user import User, UserInDB, UserUpdate, ApprovalStatus
from bson import ObjectId
from datetime import datetime, timezone

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=List[User])
async def get_users(
    skip: int = 0,
    limit: int = 100,
    status_filter: Optional[str] = None,
    current_user: UserInDB = Depends(get_current_active_user)
):
    """Get all users - admins see all, regular users see only approved users"""
    db = get_database()
    users = []
    query = {}
    
    # Admins can filter by status, regular users only see approved users
    if current_user.is_admin:
        if status_filter:
            query["approval_status"] = status_filter
    else:
        query["approval_status"] = ApprovalStatus.APPROVED.value
    
    async for user in db.users.find(query).skip(skip).limit(limit):
        user["id"] = str(user["_id"])
        user.pop("hashed_password", None)
        users.append(User(**user))
    return users


@router.get("/approved", response_model=List[User])
async def get_approved_users(
    current_user: UserInDB = Depends(get_current_active_user)
):
    """Get all approved users (for chat participant selection)"""
    db = get_database()
    users = []
    async for user in db.users.find({"approval_status": ApprovalStatus.APPROVED.value}):
        user["id"] = str(user["_id"])
        user.pop("hashed_password", None)
        users.append(User(**user))
    return users


@router.get("/pending", response_model=List[User])
async def get_pending_users(
    current_user: UserInDB = Depends(get_current_admin_user)
):
    """Get all pending users (admin only)"""
    db = get_database()
    users = []
    async for user in db.users.find({"approval_status": ApprovalStatus.PENDING.value}):
        user["id"] = str(user["_id"])
        user.pop("hashed_password", None)
        users.append(User(**user))
    return users


@router.post("/{user_id}/approve", response_model=User)
async def approve_user(
    user_id: str,
    current_user: UserInDB = Depends(get_current_admin_user)
):
    """Approve a user (admin only)"""
    db = get_database()
    user = await db.users.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    await db.users.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {
            "approval_status": ApprovalStatus.APPROVED.value,
            "updated_at": datetime.now(timezone.utc)
        }}
    )
    
    updated_user = await db.users.find_one({"_id": ObjectId(user_id)})
    updated_user["id"] = str(updated_user["_id"])
    updated_user.pop("hashed_password", None)
    return User(**updated_user)


@router.post("/{user_id}/deny", response_model=User)
async def deny_user(
    user_id: str,
    current_user: UserInDB = Depends(get_current_admin_user)
):
    """Deny a user (admin only)"""
    db = get_database()
    user = await db.users.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    await db.users.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {
            "approval_status": ApprovalStatus.DENIED.value,
            "updated_at": datetime.now(timezone.utc)
        }}
    )
    
    updated_user = await db.users.find_one({"_id": ObjectId(user_id)})
    updated_user["id"] = str(updated_user["_id"])
    updated_user.pop("hashed_password", None)
    return User(**updated_user)


@router.get("/{user_id}", response_model=User)
async def get_user(
    user_id: str,
    current_user: UserInDB = Depends(get_current_active_user)
):
    """Get user by ID"""
    db = get_database()
    user = await db.users.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Users can only see their own profile unless they're admin
    if not current_user.is_admin and str(user["_id"]) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    user["id"] = str(user["_id"])
    user.pop("hashed_password", None)
    return User(**user)


@router.put("/{user_id}", response_model=User)
async def update_user(
    user_id: str,
    user_update: UserUpdate,
    current_user: UserInDB = Depends(get_current_admin_user)
):
    """Update user (admin only)"""
    db = get_database()
    user = await db.users.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    update_data = user_update.model_dump(exclude_unset=True)
    if "password" in update_data:
        from src.auth import get_password_hash
        update_data["hashed_password"] = get_password_hash(update_data.pop("password"))
    
    update_data["updated_at"] = datetime.now(timezone.utc)
    
    await db.users.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": update_data}
    )
    
    updated_user = await db.users.find_one({"_id": ObjectId(user_id)})
    updated_user["id"] = str(updated_user["_id"])
    updated_user.pop("hashed_password", None)
    return User(**updated_user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: str,
    current_user: UserInDB = Depends(get_current_admin_user)
):
    """Delete user (admin only)"""
    db = get_database()
    result = await db.users.delete_one({"_id": ObjectId(user_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return None

