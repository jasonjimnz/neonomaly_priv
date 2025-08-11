from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from typing import Optional
from datetime import datetime

from src.core.config import settings
from src.core.security import create_access_token, create_refresh_token
from src.db.neo4j import db
from src.api.models.user import TokenPayload

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/auth/login")

async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    """
    Validate access token and return current user.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
        
        # Check if token is an access token
        if token_data.type != "access":
            raise credentials_exception
        
        # Check if token is expired
        if token_data.exp < datetime.utcnow().timestamp():
            raise credentials_exception
            
        user_id = token_data.sub
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    
    # Get user from database
    query = """
    MATCH (u:User {id: $user_id})
    RETURN u
    """
    result = db.execute_read_query(query, {"user_id": user_id})
    
    if not result or not result[0].get("u"):
        raise credentials_exception
        
    return result[0]["u"]

async def get_current_active_user(current_user: dict = Depends(get_current_user)) -> dict:
    """
    Check if the current user is active.
    """
    if current_user.get("is_active") is False:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user

async def validate_refresh_token(refresh_token: str) -> Optional[str]:
    """
    Validate refresh token and return user_id if valid.
    """
    try:
        payload = jwt.decode(
            refresh_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
        
        # Check if token is a refresh token
        if token_data.type != "refresh":
            return None
        
        # Check if token is expired
        if token_data.exp < datetime.utcnow().timestamp():
            return None
            
        return token_data.sub
    except JWTError:
        return None