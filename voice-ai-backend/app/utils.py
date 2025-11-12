import logging
from fastapi import Header, HTTPException
from passlib.context import CryptContext
from fastapi import Depends, Request
from datetime import datetime, timedelta
from . import config

try:
    import jwt
except Exception:
    jwt = None


logger = logging.getLogger(__name__)

# Password context used by auth helpers
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


async def verify_api_key(x_api_key: str = Header(None)):
    """FastAPI dependency to verify the API key header.

    Returns True if auth is disabled or the key matches; otherwise raises HTTPException.
    """
    if not config.BACKEND_API_KEY:
        logger.warning("MY_BACKEND_API_KEY is not set. Skipping auth.")
        return True
    if x_api_key != config.BACKEND_API_KEY:
        logger.warning(f"Invalid API Key received: {x_api_key}")
        raise HTTPException(status_code=401, detail="Invalid API Key")
    return True


def get_password_hash(password: str) -> str:
    """Return a bcrypt hash for the given password.
    
    bcrypt 4.3.0+ raises ValueError for passwords > 72 bytes, so we truncate.
    """
    # Convert to bytes to check actual byte length
    password_bytes = password.encode('utf-8')
    
    # bcrypt has a 72-byte limit - truncate if necessary
    if len(password_bytes) > 72:
        password_bytes = password_bytes[:72]
        # Decode back to string, ignoring any incomplete UTF-8 sequences
        password = password_bytes.decode('utf-8', errors='ignore')
    
    try:
        return pwd_context.hash(password)
    except ValueError as e:
        if "72 bytes" in str(e) or "password" in str(e).lower():
            # If bcrypt still complains, try more aggressive truncation
            password = password[:50]  # Truncate to 50 characters to be safe
            return pwd_context.hash(password)
        raise e


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against a hashed password.
    
    Applies same truncation as get_password_hash for consistency.
    """
    # Convert to bytes to check actual byte length
    password_bytes = plain_password.encode('utf-8')
    
    # Apply same truncation as during hashing
    if len(password_bytes) > 72:
        password_bytes = password_bytes[:72]
        plain_password = password_bytes.decode('utf-8', errors='ignore')
    
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except ValueError as e:
        if "72 bytes" in str(e) or "password" in str(e).lower():
            # If bcrypt still complains, try the same aggressive truncation
            plain_password = plain_password[:50]
            return pwd_context.verify(plain_password, hashed_password)
        raise e





def create_access_token(subject: str, expires_delta: int | None = None) -> str:
    """Create a JWT access token for a supervisor username (subject)."""
    if jwt is None:
        raise RuntimeError("PyJWT is not installed")

    expire = datetime.utcnow() + (timedelta(minutes=expires_delta) if expires_delta else timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode = {"sub": subject, "exp": expire}
    token = jwt.encode(to_encode, config.SECRET_KEY, algorithm=config.JWT_ALGORITHM)
    return token


async def verify_jwt(request: Request) -> str:
    """FastAPI dependency to verify Authorization: Bearer <token> header.

    Returns the subject (username) if token is valid, otherwise raises HTTPException.
    """
    if jwt is None:
        raise HTTPException(status_code=500, detail="JWT support not installed on server")

    auth: str | None = request.headers.get("Authorization")
    if not auth or not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    token = auth.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, config.SECRET_KEY, algorithms=[config.JWT_ALGORITHM])
        subject = payload.get("sub")
        if not subject:
            raise HTTPException(status_code=401, detail="Invalid token payload")
        return subject
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")


async def get_current_supervisor(username: str = Depends(verify_jwt)):
    """Optional helper that loads the supervisor item from DynamoDB.

    Returns the supervisor item dict or raises 401 if not found.
    """
    item = config.supervisors_table.get_item(Key={"username": username}).get("Item")
    if not item:
        raise HTTPException(status_code=401, detail="Supervisor not found")
    return item
