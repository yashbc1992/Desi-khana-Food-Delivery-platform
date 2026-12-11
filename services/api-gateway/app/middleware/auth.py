"""
JWT Auth middleware for the API Gateway.

In production:
  - Tokens issued by a proper auth service (or Cognito/Auth0)
  - Refresh token rotation, revocation list in Redis
  - HTTPS only

Locally:
  - POST /auth/login with any username returns a valid token
  - Token contains user_id — passed to downstream services as X-User-ID header
"""
import os
from datetime import datetime, timedelta

from fastapi import HTTPException, Request
from jose import JWTError, jwt

JWT_SECRET = os.getenv("JWT_SECRET", "desi-khana-local-secret")
ALGORITHM = "HS256"
TOKEN_EXPIRY_HOURS = 24


def create_token(user_id: str) -> str:
    payload = {
        "sub": user_id,
        "exp": datetime.utcnow() + timedelta(hours=TOKEN_EXPIRY_HOURS),
        "iat": datetime.utcnow(),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[ALGORITHM])
    except JWTError as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {e}")


def get_current_user_id(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    token = auth_header.split(" ", 1)[1]
    payload = decode_token(token)
    return payload["sub"]
