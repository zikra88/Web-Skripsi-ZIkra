"""
Password hashing and session utilities.
"""
import bcrypt
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from app.core.config import settings


def hash_password(plain_password: str) -> str:
    password_bytes = plain_password.encode("utf-8")[:72]
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    password_bytes = plain_password.encode("utf-8")[:72]
    hashed_bytes = hashed_password.encode("utf-8")
    return bcrypt.checkpw(password_bytes, hashed_bytes)


# Session token serializer
_serializer = URLSafeTimedSerializer(settings.SECRET_KEY)
SESSION_COOKIE_NAME = "session_token"


def create_session_token(user_id: int) -> str:
    return _serializer.dumps({"user_id": user_id}, salt="session")


def decode_session_token(token: str):
    """
    Returns dict with user_id or None if invalid/expired.
    Max age = SESSION_MAX_AGE seconds (default 8h).
    """
    try:
        data = _serializer.loads(
            token, salt="session", max_age=settings.SESSION_MAX_AGE
        )
        return data
    except (BadSignature, SignatureExpired):
        return None
