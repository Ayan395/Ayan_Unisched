from datetime import datetime, timedelta
from typing import Optional

from passlib.context import CryptContext
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from starlette import status

# Use python-jose for robust JWT handling
from jose import jwt as jose_jwt 
from jose import JWTError 

from .config import settings
from . import database

# --- Configuration ---
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto") 
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login") 

# --- Exceptions ---
CREDENTIALS_EXCEPTION = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)
USER_NOT_FOUND_EXCEPTION = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND,
    detail="User not found in database",
    headers={"WWW-Authenticate": "Bearer"},
)

# --- Hashing and Verification ---

def hash_password(password: str) -> str:
    """Hashes a plain text password."""
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plain text password against a stored hash."""
    return pwd_context.verify(plain_password, hashed_password)


# --- JWT Token Generation ---

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Creates a signed JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        # Default expiration from settings (e.g., 1 day)
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({"exp": expire, "sub": data["sub"]})
    encoded_jwt = jose_jwt.encode(
        to_encode, 
        settings.JWT_SECRET_KEY, 
        algorithm=settings.JWT_ALGORITHM
    )
    return encoded_jwt


# --- JWT Token Decoding and User Retrieval (The Secured Dependency) ---

def decode_token(token: str):
    """Decodes the JWT token and handles expiration/malformation."""
    try:
        # Use python-jose for robust decoding
        payload = jose_jwt.decode(
            token, 
            settings.JWT_SECRET_KEY, 
            algorithms=[settings.JWT_ALGORITHM]
        )
        # Extract the username (subject)
        username: str = payload.get("sub")
        if username is None:
            raise CREDENTIALS_EXCEPTION
        return payload
    except JWTError:
        # Handle all JWT-related errors (expiration, invalid signature, etc.)
        raise CREDENTIALS_EXCEPTION


def get_current_user(token: str = Depends(oauth2_scheme)):
    """
    Dependency that verifies the token and retrieves the user object from the database.
    This is used by the /professors/me endpoint.
    """
    # Ensure database is connected (in case it wasn't initialized yet)
    if database.db is None:
        database.connect_to_mongo()
    
    if database.db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection unavailable"
        )
    
    payload = decode_token(token)
    username: str = payload.get("sub")
    
    # 1. Look up the user in the MongoDB database using the username from the token
    try:
        user = database.db.users.find_one({"username": username})
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error: {str(e)}"
        )

    if user is None:
        raise USER_NOT_FOUND_EXCEPTION
    
    # 2. Return a dictionary that matches the UserOut Pydantic model structure
    user_data = {
        "username": user["username"],
        "email": user["email"],
        "role": user.get("role", "professor"),
        "is_verified": user.get("is_verified", False),
        "is_2fa_enabled": user.get("is_2fa_enabled", False),
    }
    
    return user_data

# NOTE: The unused function get_current_admin_user was intentionally removed 
# from main.py and auth.py to fix the persistent ImportError.