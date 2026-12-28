import os
import time
from collections import defaultdict, deque
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from agent import kaltum_agent, clear_session

app = FastAPI()

ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "ALLOWED_ORIGINS",
        "https://kaltum.com,https://www.kaltum.com,https://ai.kaltum.com,http://localhost:3000",
    ).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

RATE_WINDOW_SEC = 60
RATE_MAX_REQUESTS = 15
_ip_hits: dict[str, deque[float]] = defaultdict(deque)


def enforce_rate_limit(request: Request) -> None:
    ip = (
        request.headers.get("cf-connecting-ip")
        or request.headers.get("x-real-ip")
        or (request.client.host if request.client else "anonymous")
    )
    now = time.monotonic()
    q = _ip_hits[ip]
    while q and now - q[0] > RATE_WINDOW_SEC:
        q.popleft()
    if len(q) >= RATE_MAX_REQUESTS:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a minute.")
    q.append(now)


class ChatRequest(BaseModel):
    user_input: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default="default", min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class ClearRequest(BaseModel):
    session_id: str = Field(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


@app.get("/")
def home():
    return {"message": "Kaltum AI Agent v2 is running"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat")
def chat_post(request: ChatRequest, http_req: Request):
    enforce_rate_limit(http_req)
    try:
        response = kaltum_agent(request.user_input.strip(), request.session_id)
        return {"response": response, "session_id": request.session_id}
    except Exception:
        raise HTTPException(status_code=500, detail="Assistant is temporarily unavailable.")


@app.post("/clear")
def clear(request: ClearRequest, http_req: Request):
    enforce_rate_limit(http_req)
    clear_session(request.session_id)
    return {"message": "Session cleared."}