from src.database import get_database
from src.auth import get_password_hash, get_user_by_email
from src.config import settings
from datetime import datetime, timezone

async def seed_admin():
    """Seed admin user if it doesn't exist, and ensure all admins are approved"""
    db = get_database()
    from src.model.user import ApprovalStatus
    
    existing_admin = await get_user_by_email(settings.admin_email)
    
    if not existing_admin:
        admin_dict = {
            "username": settings.admin_username,
            "email": settings.admin_email,
            "full_name": "Administrator",
            "hashed_password": get_password_hash(settings.admin_password),
            "is_admin": True,
            "is_active": True,
            "approval_status": ApprovalStatus.APPROVED.value,  # Admin is auto-approved
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc)
        }
        
        await db.users.insert_one(admin_dict)
        print(f"Admin user created: {settings.admin_email}")
    else:
        # Update existing admin to ensure it has approval_status and is approved
        await db.users.update_one(
            {"email": settings.admin_email},
            {"$set": {
                "approval_status": ApprovalStatus.APPROVED.value,
                "is_admin": True,
                "updated_at": datetime.now(timezone.utc)
            }}
        )
        print(f"Admin user already exists: {settings.admin_email} (updated)")
    
    # Also ensure all existing admin users are approved
    result = await db.users.update_many(
        {"is_admin": True},
        {"$set": {
            "approval_status": ApprovalStatus.APPROVED.value,
            "updated_at": datetime.now(timezone.utc)
        }}
    )
    if result.modified_count > 0:
        print(f"Updated {result.modified_count} admin user(s) to approved status")

