from datetime import datetime, timedelta, timezone
from typing import Optional
import jwt
from passlib.context import CryptContext
from app.core.config import settings


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.JWT_EXPIRATION_MINUTES)
    )
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(
        to_encode, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )
    return encoded_jwt


def decode_access_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except jwt.PyJWTError:
        return None


def normalize_indian_phone(phone: str) -> str:
    cleaned = phone.strip().replace(" ", "").replace("-", "")
    if cleaned.startswith("+91"):
        cleaned = cleaned[3:]
    elif cleaned.startswith("91") and len(cleaned) == 12:
        cleaned = cleaned[2:]
    elif cleaned.startswith("0") and len(cleaned) > 10:
        # Trunk prefix, e.g. "09876543210". The phone screen strips it too,
        # so both sides must end up with the same 10 digits.
        cleaned = cleaned[-10:]
    return cleaned


def validate_indian_phone(phone: str) -> bool:
    # Reuse the normaliser so validation and storage can never disagree.
    cleaned = normalize_indian_phone(phone)
    if len(cleaned) != 10 or not cleaned.isdigit():
        return False
    # Indian mobile numbers start with 6-9. Same rule the phone screen
    # enforces, so frontend and backend reject identical input.
    return cleaned[0] in "6789"
