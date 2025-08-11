from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from typing import Any
from datetime import datetime
import uuid

from src.api.models.user import UserCreate, UserResponse, Token
from src.core.security import get_password_hash, verify_password, create_access_token, create_refresh_token
from src.api.deps import validate_refresh_token
from src.db.neo4j import db

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(user_in: UserCreate) -> Any:
    """
    Register a new user.
    
    Creates a new user account with the provided email, username, and password.
    
    Parameters:
    - **user_in**: User information including email, username, and password
    
    Returns:
    - User information without the password
    
    Raises:
    - 400: User with this email already exists
    - 500: Failed to create user
    """
    # Check if user with this email already exists
    query = """
    MATCH (u:User {email: $email})
    RETURN u
    """
    result = db.execute_read_query(query, {"email": user_in.email})
    
    if result and result[0].get("u"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists",
        )
    
    # Create new user
    user_id = str(uuid.uuid4())
    hashed_password = get_password_hash(user_in.password)
    
    query = """
    CREATE (u:User {
        id: $id,
        email: $email,
        username: $username,
        hashed_password: $hashed_password,
        created_at: $created_at,
        is_active: true
    })
    RETURN u
    """
    
    params = {
        "id": user_id,
        "email": user_in.email,
        "username": user_in.username,
        "hashed_password": hashed_password,
        "created_at": datetime.utcnow().isoformat()
    }
    
    result = db.execute_write_query(query, params)
    
    if not result or not result[0].get("u"):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create user",
        )
    
    user = result[0]["u"]
    return UserResponse(
        id=user["id"],
        email=user["email"],
        username=user["username"],
        created_at=datetime.fromisoformat(user["created_at"])
    )

@router.post("/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()) -> Any:
    """
    OAuth2 compatible token login, get an access token for future requests.
    
    Authenticates a user and returns access and refresh tokens.
    
    Parameters:
    - **form_data**: OAuth2 form containing username (email) and password
    
    Returns:
    - Access token and refresh token for authentication
    
    Raises:
    - 401: Incorrect email or password
    """
    # Authenticate user
    query = """
    MATCH (u:User {email: $email})
    RETURN u
    """
    result = db.execute_read_query(query, {"email": form_data.username})  # username field contains email
    
    if not result or not result[0].get("u"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user = result[0]["u"]
    
    if not verify_password(form_data.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Create access and refresh tokens
    access_token = create_access_token(user["id"])
    refresh_token = create_refresh_token(user["id"])
    
    # Store refresh token in database
    query = """
    MATCH (u:User {id: $user_id})
    MERGE (u)-[:HAS_TOKEN]->(t:RefreshToken {
        token: $refresh_token,
        expires_at: $expires_at
    })
    """
    
    expires_at = datetime.utcnow().timestamp() + (60 * 60 * 24 * 7)  # 7 days
    
    db.execute_write_query(query, {
        "user_id": user["id"],
        "refresh_token": refresh_token,
        "expires_at": expires_at
    })
    
    return Token(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer"
    )

@router.post("/refresh", response_model=Token)
async def refresh_token(refresh_token: str) -> Any:
    """
    Refresh access token.
    
    Uses a valid refresh token to generate a new access token without requiring re-authentication.
    
    Parameters:
    - **refresh_token**: A valid refresh token previously obtained from login
    
    Returns:
    - New access token and the same refresh token
    
    Raises:
    - 401: Invalid refresh token or expired token
    """
    user_id = await validate_refresh_token(refresh_token)
    
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Check if refresh token exists in database
    query = """
    MATCH (u:User {id: $user_id})-[:HAS_TOKEN]->(t:RefreshToken {token: $refresh_token})
    WHERE t.expires_at > $current_time
    RETURN t
    """
    
    result = db.execute_read_query(query, {
        "user_id": user_id,
        "refresh_token": refresh_token,
        "current_time": datetime.utcnow().timestamp()
    })
    
    if not result or not result[0].get("t"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Create new access token
    access_token = create_access_token(user_id)
    
    return Token(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer"
    )