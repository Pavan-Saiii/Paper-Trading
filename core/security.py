from pwdlib import PasswordHash
from datetime import datetime, timedelta, timezone
import jwt
from core.config import ACCESS_TOKEN_EXPIRE_MINUTES, ALGORITHM, SECRET_KEY

password_hash = PasswordHash.recommended()

def hash_password(plain: str)-> str:
    return password_hash.hash(plain)

def verify_password(plain: str, hashed: str)-> bool:
    return password_hash.verify(plain, hashed)

def create_access_tokens(user_id: int)-> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes= ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "exp": expire
    }
    return jwt.encode(payload,SECRET_KEY, algorithm= ALGORITHM)

def decode_access_tokens(token: str)-> int:
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    return int(payload["sub"])
