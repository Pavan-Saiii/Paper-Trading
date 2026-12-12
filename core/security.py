from pwdlib import PasswordHash
from datetime import datetime, timedelta, timezone
import jwt
from core.config import settings

password_hash = PasswordHash.recommended()

def hash_password(plain: str)-> str:
    return password_hash.hash(plain)

def verify_password(plain: str, hashed: str)-> bool:
    return password_hash.verify(plain, hashed)

def create_access_tokens(user_id: int)-> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes= settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "exp": expire
    }
    return jwt.encode(payload,settings.secret_key, algorithm= settings.algorithm)

def decode_access_tokens(token: str)-> int:
    payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    return int(payload["sub"])
