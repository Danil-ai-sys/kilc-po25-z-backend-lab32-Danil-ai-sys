import time
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.logs import log, request_id, setup_logging
from app.routers import auth, bids, live, lots, users

DESCRIPTION = """
Live auction: users open lots, others bid, and everyone watching a lot sees new bids at once.

**How to start:** `POST /api/v1/users` to sign up, then the **Authorize** button (or `POST /api/v1/auth/token`).
Access tokens live 15 minutes; get a new pair with `POST /api/v1/auth/refresh`.

Live bids: WebSocket `/api/v1/ws/lots/{lot_id}?token=<access token>`.
"""

TAGS = [
    {"name": "users", "description": "Sign up, your profile, password, avatar and notifications. Admins see all users."},
    {"name": "auth", "description": "Log in, get a new token pair, log out."},
    {"name": "lots", "description": "Lots for sale. Only the owner may change a lot."},
    {"name": "bids", "description": "Bids on a lot."},
    {"name": "health", "description": "Is the server alive?"},
]

setup_logging(settings.log_level)

app = FastAPI(title=settings.app_name, version="1.0.0", description=DESCRIPTION, openapi_tags=TAGS)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Give every request an id, log one line about it, turn a crash into a JSON 500."""
    rid = request.headers.get("X-Request-ID", "")
    if not rid or len(rid) > 64:
        rid = uuid4().hex
    request_id.set(rid)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error in %s %s", request.method, request.url.path)
        response = JSONResponse(status_code=500, content={"detail": "Internal server error", "request_id": rid})
    ms = round((time.perf_counter() - start) * 1000)
    log.info("%s %s %s %d ms", request.method, request.url.path, response.status_code, ms)
    response.headers["X-Request-ID"] = rid
    return response


@app.exception_handler(IntegrityError)
async def integrity_error(request: Request, exc: IntegrityError) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": "Conflict with existing data"})


API = "/api/v1"

for router in (auth.router, users.router, lots.router, bids.router, live.router):
    app.include_router(router, prefix=API)
    app.include_router(router, include_in_schema=False)      # old addresses keep working for old clients


@app.get("/health", tags=["health"])
def health():
    """Is the server alive?"""
    return {"status": "ok"}
