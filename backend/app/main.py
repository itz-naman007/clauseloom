import asyncio
import ipaddress
import json
import logging
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, UploadFile, File, Form, Request, HTTPException
from fastapi.responses import JSONResponse, Response, FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sse_starlette.sse import EventSourceResponse
from .config import settings
from .core.session import store
from .core.pipeline import analyze, explain_on_request, NotExplainable
from .core.chat import build_messages
from .llm.client import model, api_key, ChatError
from .report.pdf import make_report
from .core.body_limit import BodyLimit

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"
if not SAMPLES.exists():
    SAMPLES = ROOT.parent / "samples"
logger = logging.getLogger("clauseloom")
logging.basicConfig(level=logging.INFO, format="%(message)s")
limits = defaultdict(deque)
explain_limits = defaultdict(deque)
chat_limits = defaultdict(deque)
chat_daily = deque()  # timestamps of assistant questions across all visitors, for CHAT_DAILY_LIMIT
explain_daily = deque()  # timestamps of explain requests across all visitors, for EXPLAIN_DAILY_LIMIT


@asynccontextmanager
async def lifespan(app):
    async def cleanup():
        while True:
            await asyncio.sleep(15)
            store.purge()
            now = time.monotonic()
            for table in (limits, explain_limits, chat_limits):
                for ip in list(table):
                    if not table[ip] or now - table[ip][-1] > 3600:
                        del table[ip]

    cleaner = asyncio.create_task(cleanup())
    warmer = asyncio.create_task(model.warm())
    yield
    cleaner.cancel()
    warmer.cancel()
    tasks = [s.task for s in store.sessions.values() if s.task]
    for sid in list(store.sessions):
        store.delete(sid)
    await asyncio.gather(cleaner, warmer, *tasks, return_exceptions=True)


app = FastAPI(title="ClauseLoom", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.origins),
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Last-Event-ID"],
)


app.add_middleware(BodyLimit)


@app.middleware("http")
async def security(request: Request, call_next):
    start = time.perf_counter()
    # Reject cross-site mutations, including multipart form submissions.
    origin = request.headers.get("origin")
    if (
        request.method in {"POST", "DELETE"}
        and origin
        and origin not in settings.origins
        and origin != str(request.base_url).rstrip("/")
    ):
        return JSONResponse({"detail": "This origin is not allowed."}, status_code=403)
    response = await call_next(request)
    response.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'; "
            f"frame-ancestors {settings.frame_ancestors}; base-uri 'none'; form-action 'self'",
            "Permissions-Policy": "camera=(self), microphone=(), geolocation=()",
        }
    )
    logger.info(
        json.dumps(
            {
                "event": "request",
                "method": request.method,
                "status": response.status_code,
                "ms": round((time.perf_counter() - start) * 1000),
            }
        )
    )
    return response


@app.exception_handler(Exception)
async def error_handler(request, exc):
    return JSONResponse({"detail": "Something went wrong. Please try again."}, status_code=500)


def client_ip(request: Request) -> str:
    """Visitor address for rate limiting, honouring only the trusted proxies' entries in X-Forwarded-For."""
    direct = request.client.host if request.client else "local"
    if settings.forwarded_for != "rightmost_public":
        return direct
    for part in reversed(request.headers.get("x-forwarded-for", "").split(",")):
        try:
            address = ipaddress.ip_address(part.strip())
        except ValueError:
            continue
        if address.is_global:
            return str(address)
    return direct


def get_session(sid):
    session = store.get(sid)
    if not session:
        raise HTTPException(404, "This session was deleted or expired. Please analyze the document again.")
    return session


@app.post("/api/analyze")
async def upload(
    request: Request,
    file: UploadFile = File(...),
    doc_type: Literal["auto", "rental", "freelance"] = Form("auto"),
    lang: Literal["en", "hi"] = Form("en"),
    redact_pii: bool = Form(False),
):
    ip = client_ip(request)
    now = time.monotonic()
    bucket = limits[ip]
    while bucket and now - bucket[0] > 3600:
        bucket.popleft()
    if len(bucket) >= settings.rate_limit or len(limits) > 10000:
        raise HTTPException(429, "Please wait before starting another analysis.")
    bucket.append(now)
    try:
        data = await file.read(settings.max_upload + 1)
    finally:
        await file.close()
    if not data or len(data) > settings.max_upload:
        raise HTTPException(413, f"Please choose a non-empty file under {settings.max_upload // 1024 // 1024} MB.")
    filename = re.sub(r"[^\w. -]", "_", (file.filename or "document.txt").replace("\\", "/").split("/")[-1])[:100]
    try:
        session = store.create(len(data))
    except ValueError as exc:
        raise HTTPException(503, str(exc)) from None
    # With the hosted provider, redaction cannot be turned off by the client.
    redact_pii = redact_pii or settings.force_redaction
    session.task = asyncio.create_task(analyze(session, data, filename, doc_type, lang, redact_pii))
    return {"session_id": session.id}


@app.get("/api/analyze/{sid}/stream")
async def stream(sid: str, request: Request):
    session = get_session(sid)
    try:
        cursor = max(0, min(int(request.headers.get("last-event-id", "0")), len(session.events)))
    except ValueError:
        cursor = 0

    async def events():
        nonlocal cursor
        while not session.deleted:
            while cursor < len(session.events):
                event = session.events[cursor]
                cursor += 1
                yield event
            if session.done or await request.is_disconnected():
                break
            session.changed.clear()
            try:
                await asyncio.wait_for(session.changed.wait(), timeout=10)
            except asyncio.TimeoutError:
                yield {
                    "event": "status",
                    "data": json.dumps({"stage": "waiting", "notice": "Still working. Scanned pages and busy servers can take a few minutes."}),
                }
        if session.deleted:
            yield {"event": "error", "data": json.dumps({"message": "Session deleted or expired."})}

    return EventSourceResponse(events(), ping=10, headers={"X-Accel-Buffering": "no"})


@app.get("/api/analyze/{sid}")
async def result(sid: str):
    session = get_session(sid)
    if not session.done:
        return JSONResponse({"status": "processing"}, status_code=202)
    if session.result.get("summary") is None:
        raise HTTPException(422, "Analysis did not finish. Please try another file.")
    return session.result


@app.post("/api/analyze/{sid}/explain/{clause_id}")
async def explain(sid: str, clause_id: str, request: Request):
    session = get_session(sid)
    if not re.fullmatch(r"[\w-]{1,64}", clause_id):
        raise HTTPException(404, "Clause not found.")
    ip = client_ip(request)
    now = time.monotonic()
    bucket = explain_limits[ip]
    while bucket and now - bucket[0] > 3600:
        bucket.popleft()
    if len(bucket) >= settings.explain_rate_limit or len(explain_limits) > 10000:
        raise HTTPException(429, "Too many explanation requests. Please try again later.")
    while explain_daily and now - explain_daily[0] > 86400:
        explain_daily.popleft()
    if settings.explain_daily_limit and len(explain_daily) >= settings.explain_daily_limit:
        raise HTTPException(429, "Today's AI explanation limit for this site has been reached. Please try again tomorrow.")
    if clause_id in session.explaining:
        raise HTTPException(409, "This clause is already being explained.")
    session.explaining.add(clause_id)
    try:
        bucket.append(now)
        explain_daily.append(now)
        item = await explain_on_request(session, clause_id)
    except KeyError:
        raise HTTPException(404, "Clause not found.") from None
    except NotExplainable:
        raise HTTPException(403, "This clause is not sent for AI explanations on this site.") from None
    finally:
        session.explaining.discard(clause_id)
    if item is None:
        raise HTTPException(503, "The AI explanation service is busy or unavailable. Please try again in a minute.")
    return item


class ChatQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    lang: Literal["en", "hi"] | None = None


def chat_ready():
    return settings.llm_enabled and (settings.provider == "anthropic" or bool(api_key()))


@app.post("/api/analyze/{sid}/chat")
async def chat(sid: str, body: ChatQuestion, request: Request):
    """Answer a question about the analysed contract, streamed as NDJSON: sources, then text deltas, then done/error."""
    session = get_session(sid)
    if not session.done or not session.result.get("summary"):
        raise HTTPException(409, "Please wait for analysis to finish.")
    if not chat_ready():
        raise HTTPException(503, "The contract assistant is not configured on this server.")
    question = " ".join(body.question.split())
    if not question:
        raise HTTPException(422, "Please type a question.")
    ip = client_ip(request)
    now = time.monotonic()
    bucket = chat_limits[ip]
    while bucket and now - bucket[0] > 3600:
        bucket.popleft()
    if len(bucket) >= settings.chat_rate_limit or len(chat_limits) > 10000:
        raise HTTPException(429, "Too many questions. Please try again later.")
    while chat_daily and now - chat_daily[0] > 86400:
        chat_daily.popleft()
    if settings.chat_daily_limit and len(chat_daily) >= settings.chat_daily_limit:
        raise HTTPException(429, "Today's assistant limit for this site has been reached. Please try again tomorrow.")
    if session.chatting:
        raise HTTPException(409, "Please wait for the current answer to finish.")
    bucket.append(now)
    chat_daily.append(now)
    lang = body.lang or session.result["doc_info"].get("lang", "en")
    messages, sources = build_messages(session.result, question, session.chat, lang)
    session.chatting = True

    async def lines():
        answer = []
        try:
            yield json.dumps({"type": "sources", "sources": sources}) + "\n"
            async for text in model.chat_stream(messages):
                if session.deleted or await request.is_disconnected():
                    return
                answer.append(text)
                yield json.dumps({"type": "delta", "text": text}, ensure_ascii=False) + "\n"
            if not answer:
                raise ChatError("unavailable")
            session.chat = [*session.chat, {"question": question, "answer": "".join(answer)}][-settings.chat_history:]
            yield json.dumps({"type": "done"}) + "\n"
        except ChatError as exc:
            logger.info(json.dumps({"event": "chat_error", "kind": exc.kind}))
            yield json.dumps({"type": "error", "kind": exc.kind, "retry_after": exc.retry_after, "partial": bool(answer)}) + "\n"
        except Exception:
            logger.info(json.dumps({"event": "chat_error", "kind": "internal"}))
            yield json.dumps({"type": "error", "kind": "unavailable", "partial": bool(answer)}) + "\n"
        finally:
            session.chatting = False

    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"})


@app.delete("/api/analyze/{sid}/chat")
async def forget_chat(sid: str):
    """Start a new conversation: the assistant forgets earlier questions in this session."""
    get_session(sid).chat.clear()
    return {"cleared": True}


@app.delete("/api/analyze/{sid}")
async def delete(sid: str):
    get_session(sid)
    store.delete(sid)
    return {"deleted": True}


@app.get("/api/analyze/{sid}/report.pdf")
async def report(sid: str):
    session = get_session(sid)
    if not session.done or not session.result.get("summary"):
        raise HTTPException(409, "Please wait for analysis to finish.")
    content = await asyncio.to_thread(make_report, session.result)
    return Response(
        content, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="clauseloom-report.pdf"'}
    )


@app.get("/api/sample/{kind}")
async def sample(kind: Literal["rental", "freelance"]):
    return FileResponse(SAMPLES / f"sample_{kind}.txt", media_type="text/plain", filename=f"sample_{kind}.txt")


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "model": settings.model_name,
        # The UI uses these to describe where text is processed; they must match the real configuration.
        "provider": settings.provider,
        "provider_name": settings.provider_name,
        "explain_scope": settings.explain_scope,
        "explain_mode": settings.explain_mode,
        "redaction_required": settings.force_redaction,
        "model_loaded": model.loaded and model.inference_ready,
        "chat_available": chat_ready(),
        "warming": model.warming,
        "session_ttl_min": settings.ttl // 60,
        "max_upload_mb": settings.max_upload // 1024 // 1024,
    }


@app.get("/api/ready")
async def ready():
    available = await model.available()
    available = available and model.inference_ready
    return JSONResponse(
        {"status": "ready" if available else "degraded", "model": settings.model_name, "model_loaded": available},
        status_code=200 if available else 503,
    )


static = Path(__file__).parent / "static"
if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True), name="frontend")
