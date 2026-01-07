from datetime import timedelta, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from src.auth import authenticate_user, create_access_token, get_password_hash, get_current_active_user
from src.config import settings
from src.database import get_database
from src.model.user import UserCreate, User, UserLogin, Token, UserInDB, UserSignup, ApprovalStatus
from bson import ObjectId

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=User, status_code=status.HTTP_201_CREATED)
async def signup(user_data: UserSignup):
    """Public signup endpoint - creates user with pending approval"""
    db = get_database()
    
    # Check if user already exists
    existing_user = await db.users.find_one({"$or": [{"email": user_data.email}, {"username": user_data.username}]})
    if existing_user:
        raise HTTPException(status_code=400, detail="User with this email or username already exists")
    
    # Create new user with pending approval
    hashed_password = get_password_hash(user_data.password)
    user_dict = {
        "username": user_data.username,
        "email": user_data.email,
        "full_name": user_data.full_name,
        "hashed_password": hashed_password,
        "is_admin": False,
        "is_active": True,
        "approval_status": ApprovalStatus.PENDING.value,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc)
    }
    
    result = await db.users.insert_one(user_dict)
    user_dict["id"] = str(result.inserted_id)
    user_dict.pop("hashed_password", None)
    
    return User(**user_dict)


@router.post("/register", response_model=User, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserCreate, current_user: UserInDB = Depends(get_current_active_user)):
    """Register a new user (admin only)"""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Only admins can create users")
    
    db = get_database()
    
    # Check if user already exists
    existing_user = await db.users.find_one({"$or": [{"email": user_data.email}, {"username": user_data.username}]})
    if existing_user:
        raise HTTPException(status_code=400, detail="User with this email or username already exists")
    
    # Create new user (admin creates users as approved by default)
    hashed_password = get_password_hash(user_data.password)
    user_dict = {
        "username": user_data.username,
        "email": user_data.email,
        "full_name": user_data.full_name,
        "hashed_password": hashed_password,
        "is_admin": user_data.is_admin,
        "is_active": user_data.is_active,
        "approval_status": ApprovalStatus.APPROVED.value,  # Admin-created users are auto-approved
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc)
    }
    
    result = await db.users.insert_one(user_dict)
    user_dict["id"] = str(result.inserted_id)
    user_dict.pop("hashed_password", None)
    
    return User(**user_dict)


@router.post("/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    """Login and get access token"""
    user = await authenticate_user(form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    
    # Check approval status (admins bypass this check)
    if not user.is_admin:
        if user.approval_status == ApprovalStatus.PENDING.value:
            raise HTTPException(status_code=403, detail="Your account is pending admin approval")
        if user.approval_status == ApprovalStatus.DENIED.value:
            raise HTTPException(status_code=403, detail="Your account has been denied. Please contact administrator")
    
    access_token_expires = timedelta(minutes=settings.jwt_access_token_expire_minutes)
    access_token = create_access_token(
        data={"sub": user.email}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/me", response_model=User)
async def read_users_me(current_user: UserInDB = Depends(get_current_active_user)):
    """Get current user information"""
    return User(
        id=str(current_user.id),
        username=current_user.username,
        email=current_user.email,
        full_name=current_user.full_name,
        is_admin=current_user.is_admin,
        is_active=current_user.is_active,
        approval_status=current_user.approval_status,
        created_at=current_user.created_at,
        updated_at=current_user.updated_at
    )

