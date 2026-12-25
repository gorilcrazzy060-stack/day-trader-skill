from fastapi import HTTPException, Request


def guard(request: Request) -> None:
    """localhost'ta açık; uzaktan terminal oturum anahtarı (Bearer) şart."""
    host = request.client.host if request.client else ""
    if host in ("127.0.0.1", "::1", "localhost"):
        return
    from app.api.terminal_api import T
    from app.core import security
    h = request.headers.get("authorization", "")
    if not (h.lower().startswith("bearer ") and security.decode_token(T().store, h[7:])):
        raise HTTPException(status_code=401, detail="Oturum gerekli")
