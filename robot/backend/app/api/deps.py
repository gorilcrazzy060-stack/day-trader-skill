"""FastAPI dependency protecting the legacy v0.2 routers with the terminal's JWT login."""
from fastapi import Header, HTTPException

from app.core import security
from app.storage.docstore import get_store


def require_user(authorization: str = Header(default="")) -> str:
    store = get_store()
    user = security.decode_token(store, authorization[7:]) if authorization.lower().startswith("bearer ") else None
    if not user or not store.get("user", user):
        raise HTTPException(status_code=401, detail="Oturum gerekli: önce /v1/terminal/auth/login ile giriş yapın")
    return user
