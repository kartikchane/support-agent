"""The web server: customer chat, sign-in, and the staff page."""
import json
import logging
import os
import secrets
import time
from collections.abc import Iterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

load_dotenv()

from app import db, language, llm, metrics  # noqa: E402  (after .env is loaded)
from app.agent import Agent  # noqa: E402
from app.answer import Answer  # noqa: E402
from app.limits import RateLimit  # noqa: E402

log = logging.getLogger("uvicorn.error")
STATIC = Path(__file__).parent / "static"
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD") or secrets.token_urlsafe(9)
chat_limit = RateLimit(20, 60)
login_limit = RateLimit(5, 60)


def mode() -> str:
    return "llm" if llm.is_configured() else "offline"


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init()
    log.info("Mode: %s", f"AI ({os.environ['LLM_MODEL']})" if mode() == "llm" else "free, no AI connected")
    if not os.getenv("ADMIN_PASSWORD"):
        log.info("Staff page password for this run: %s", ADMIN_PASSWORD)
    yield


app = FastAPI(title="Support Agent", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
agent = Agent()


class ChatMessage(BaseModel):
    message: str = Field(min_length=2, max_length=500)


class Login(BaseModel):
    email: str = Field(max_length=200)
    pin: str = Field(max_length=20)


class Decision(BaseModel):
    approve: bool


def address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def session_token(authorization: str = Header("")) -> str:
    return authorization.removeprefix("Bearer ").strip()


def chat_customer(request: Request, token: str = Depends(session_token)) -> int | None:
    """Checks that run before a chat message is handled."""
    chat_limit.check(address(request))
    customer_id = db.customer_for(token) if token else None
    if token and customer_id is None:
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    return customer_id


def admin(request: Request, x_admin_password: str = Header("")) -> None:
    if not secrets.compare_digest(x_admin_password.encode(), ADMIN_PASSWORD.encode()):
        login_limit.check("admin " + address(request))  # only wrong tries count
        raise HTTPException(401, "Wrong staff password.")


def talk(message: str, customer_id: int | None, token: str) -> Iterator[dict]:
    """Give each step as it happens, then the answer or an error."""
    started = time.perf_counter()
    used_tools: list[str] = []
    answer: Answer | None = None
    outcome = "error"
    history = db.recent_messages(token) if customer_id else []
    try:
        for item in agent.stream(message, customer_id, history):
            if isinstance(item, Answer):
                answer = item
            else:
                if item["tool"]:
                    used_tools.append(item["tool"])
                yield {"type": "step", "step": item}
        outcome = "refused" if answer.refused else "answered"
        if customer_id:
            db.save_message(token, "user", message)
            db.save_message(token, "assistant", answer.text)
        body = asdict(answer)
        del body["steps"]  # already sent one by one
        yield {"type": "answer", "ms": round((time.perf_counter() - started) * 1000), **body}
    except llm.ERRORS as error:
        text, hint = llm.explain(error)
        log.error("AI call failed. %s", hint)
        yield {"type": "error", "detail": text}
    finally:
        usage = answer.usage if answer else llm.Usage()
        db.log_chat(mode(), language.detect(message), round((time.perf_counter() - started) * 1000),
                    usage.input, usage.output, outcome, used_tools)


@app.api_route("/", methods=["GET", "HEAD"])  # hosting services check the site with HEAD
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/admin")
def admin_page():
    return FileResponse(STATIC / "admin.html")


@app.get("/health")
def health():
    return {"status": "ok", "mode": mode()}


@app.post("/login")
def login(body: Login, request: Request):
    login_limit.check("login " + address(request))
    result = db.login(body.email, body.pin)
    if not result:
        raise HTTPException(401, "Wrong email or PIN.")
    return {"token": result[0], "name": result[1]}


@app.post("/logout")
def logout(token: str = Depends(session_token)):
    db.logout(token)
    return {"ok": True}


@app.post("/chat")
def chat(body: ChatMessage, customer_id: int | None = Depends(chat_customer),
         token: str = Depends(session_token)):
    """The whole reply at once. Simple to use from other programs."""
    *steps, last = talk(body.message, customer_id, token)
    if last["type"] == "error":
        raise HTTPException(502, last["detail"])
    return {**last, "steps": [s["step"] for s in steps]}


@app.post("/chat/stream")
def chat_stream(body: ChatMessage, customer_id: int | None = Depends(chat_customer),
                token: str = Depends(session_token)):
    """One JSON object per line, sent as soon as each step is done."""
    lines = (json.dumps(event, ensure_ascii=False) + "\n" for event in talk(body.message, customer_id, token))
    return StreamingResponse(lines, media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"})


@app.get("/admin/data", dependencies=[Depends(admin)])
def admin_data():
    return db.admin_overview()


@app.get("/admin/metrics", dependencies=[Depends(admin)])
def admin_metrics():
    return metrics.summary()


@app.post("/admin/refunds/{refund_id}", dependencies=[Depends(admin)])
def decide(refund_id: int, body: Decision):
    if not db.decide_refund(refund_id, body.approve):
        raise HTTPException(409, "This refund is not pending.")
    db.log_action("staff", "approve_refund" if body.approve else "reject_refund", str(refund_id), "done")
    return {"ok": True}
