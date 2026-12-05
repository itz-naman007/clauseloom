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
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sse_starlette.sse import EventSourceResponse
from .config import settings
from .core.session import store
from .core.pipeline import analyze, explain_on_request, NotExplainable
from .core.chat import build_messages, clean_question, is_injection, leaks, refusal
from .core.usage import COOKIE as USAGE_COOKIE, ChatUsage, LimitReached, UsageUnavailable
from .llm.client import model, api_key, ChatError
from .report.pdf import make_report
from .core.body_limit import BodyLimit

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"
if not SAMPLES.exists():
    SAMPLES = ROOT.parent / "samples"
logger = logging.getLogger("clauseloom")
logging.basicConfig(level=logging.INFO, format="%(message)s")
# httpx logs every request URL at INFO; keep provider traffic out of the logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
LEAK_WINDOW = 80  # characters of each answer held back until the leak check has seen what follows
usage = ChatUsage(
    settings.chat_usage_db, settings.chat_message_limit, settings.chat_cooldown_hours * 3600,
    network_limit=settings.chat_network_limit, secret=settings.chat_identity_secret,
)
limits = defaultdict(deque)
explain_limits = defaultdict(deque)
chat_limits = defaultdict(deque)
chat_daily = deque()  # timestamps of assistant questions across all visitors, for CHAT_DAILY_LIMIT
explain_daily = deque()  # timestamps of explain requests across all visitors, for EXPLAIN_DAILY_LIMIT


@asynccontextmanager
async def lifespan(app):
    async def cleanup():
        ticks = 0
        while True:
            await asyncio.sleep(15)
            store.purge()
            ticks += 1
            if ticks % 240 == 0:  # hourly
                try:
                    usage.prune()
                except UsageUnavailable:
                    pass
            now = time.monotonic()
            for table in (limits, explain_limits, chat_limits):
                for ip in list(table):
                    if not table[ip] or now - table[ip][-1] > 3600:
                        del table[ip]

    try:
        usage.check()
    except UsageUnavailable:
        # Fail closed: the assistant refuses requests until the quota store works.
        logger.error(json.dumps({"event": "chat_usage_store_unavailable"}))
    if settings.llm_enabled and settings.provider == "openai_compatible" and not api_key():
        logger.warning(json.dumps({"event": "config", "message": "GROQ_API_KEY is not set; AI features are off"}))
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
    # Type only: messages and tracebacks can contain document text or configuration.
    logger.error(json.dumps({"event": "unhandled_error", "type": type(exc).__name__}))
    return JSONResponse({"detail": "Something went wrong. Please try again."}, status_code=500)


@app.exception_handler(RequestValidationError)
async def validation_handler(request, exc):
    # FastAPI's default echoes the submitted values and the schema; return a plain message instead.
    return JSONResponse({"detail": "The request was not valid."}, status_code=422)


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
    session = store.get(sid) if re.fullmatch(r"[\w-]{20,64}", sid) else None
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
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=1000)
    lang: Literal["en", "hi"] | None = None


def chat_ready():
    return settings.llm_enabled and (settings.provider == "anthropic" or bool(api_key()))


def require_json(request: Request):
    """JSON only: a cross-site form post cannot send this content type without a CORS preflight, which is refused."""
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Send the question as JSON.")
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "This origin is not allowed.")


def chat_identity(request: Request):
    """The visitor's quota keys and, when a new identity was issued, the cookie value to set."""
    device, cookie = usage.identity(request.cookies.get(USAGE_COOKIE, ""))
    return usage.keys(device, client_ip(request)), cookie


def secure_request(request: Request):
    if settings.cookie_secure != "auto":
        return settings.cookie_secure == "true"
    forwarded = request.headers.get("x-forwarded-proto", "") if settings.forwarded_for == "rightmost_public" else ""
    return request.url.scheme == "https" or forwarded.split(",")[-1].strip() == "https"


def with_identity(response, request: Request, cookie):
    if cookie:
        response.set_cookie(
            USAGE_COOKIE, cookie, max_age=365 * 86400, path="/api", httponly=True, samesite="strict",
            secure=secure_request(request),
        )
    return response


def limit_response(request: Request, cookie, state):
    seconds = state.reset_in()
    body = {
        "detail": "You have reached the assistant's message limit. Please try again later.",
        "code": "chat_limit",
        **state.as_dict(),
    }
    return with_identity(
        JSONResponse(body, status_code=429, headers={"Retry-After": str(max(1, seconds))}), request, cookie
    )


@app.get("/api/chat/usage")
async def chat_usage(request: Request):
    """How many assistant messages this visitor has left, and when a cooldown ends. Never counts a message."""
    try:
        keys, cookie = chat_identity(request)
        state = usage.status(keys)
    except UsageUnavailable:
        raise HTTPException(503, "The contract assistant is temporarily unavailable.") from None
    return with_identity(JSONResponse(state.as_dict()), request, cookie)


@app.post("/api/analyze/{sid}/chat")
async def chat(sid: str, request: Request):
    """Answer a question about the analysed contract, streamed as NDJSON.

    Events: usage, sources, delta..., then done or error. Checks run cheapest first, and the per-user quota is
    reserved last, so requests refused for another reason never use up a message.
    """
    require_json(request)
    try:
        # Parsed here, after the content-type check, so non-JSON requests are refused before any parsing.
        body = ChatQuestion.model_validate_json(await request.body())
    except ValidationError:
        raise HTTPException(422, "The request was not valid.") from None
    session = get_session(sid)
    if not session.done or not session.result.get("summary"):
        raise HTTPException(409, "Please wait for analysis to finish.")
    if not chat_ready():
        raise HTTPException(503, "The contract assistant is not configured on this server.")
    question = clean_question(body.question)
    if not question:
        raise HTTPException(422, "Please type a question.")
    if session.chatting:
        raise HTTPException(409, "Please wait for the current answer to finish.")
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
    try:
        keys, cookie = chat_identity(request)
        state = usage.reserve(keys)  # atomic check-and-count; concurrent requests cannot exceed the limit
    except LimitReached as exc:
        logger.info(json.dumps({"event": "chat_limited"}))
        return limit_response(request, cookie, exc.usage)
    except UsageUnavailable:
        logger.error(json.dumps({"event": "chat_usage_store_unavailable"}))
        raise HTTPException(503, "The contract assistant is temporarily unavailable.") from None
    bucket.append(now)
    chat_daily.append(now)
    lang = body.lang or session.result["doc_info"].get("lang", "en")
    blocked = is_injection(question)
    messages, sources = build_messages(session.result, question, session.chat, lang)
    session.chatting = True

    def line(event):
        return json.dumps(event, ensure_ascii=False) + "\n"

    async def lines():
        answer = ""
        sent = 0
        try:
            yield line({"type": "usage", **state.as_dict()})
            if blocked:
                # Never forwarded to the model; the attempt still counts as a message.
                logger.info(json.dumps({"event": "chat_blocked", "reason": "instruction_override"}))
                yield line({"type": "sources", "sources": []})
                yield line({"type": "delta", "text": refusal(lang)})
                yield line({"type": "done"})
                return
            yield line({"type": "sources", "sources": sources})
            async for text in model.chat_stream(messages):
                if session.deleted or await request.is_disconnected():
                    return
                answer += text
                if leaks(answer, messages, api_key()):
                    logger.info(json.dumps({"event": "chat_blocked", "reason": "output_leak"}))
                    yield line({"type": "error", "kind": "blocked", "partial": sent > 0})
                    return
                # Hold back the tail so a leak spread over several chunks is caught before any of it is sent.
                safe = len(answer) - LEAK_WINDOW
                if safe > sent:
                    yield line({"type": "delta", "text": answer[sent:safe]})
                    sent = safe
            if not answer.strip():
                raise ChatError("unavailable")
            if sent < len(answer):
                yield line({"type": "delta", "text": answer[sent:]})
            session.chat = [*session.chat, {"question": question, "answer": answer}][-settings.chat_history:]
            yield line({"type": "done"})
        except ChatError as exc:
            logger.info(json.dumps({"event": "chat_error", "kind": exc.kind}))
            event = {"type": "error", "kind": exc.kind, "retry_after": exc.retry_after, "partial": sent > 0}
            if not sent:
                # The provider failed before answering: give the message back.
                try:
                    event["usage"] = usage.refund(keys).as_dict()
                except UsageUnavailable:
                    pass
            yield line(event)
        except Exception as exc:
            logger.error(json.dumps({"event": "chat_error", "kind": "internal", "type": type(exc).__name__}))
            yield line({"type": "error", "kind": "unavailable", "partial": sent > 0})
        finally:
            session.chatting = False

    response = StreamingResponse(lines(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"})
    return with_identity(response, request, cookie)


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
        {"status": "ready" if available else "degraded", "model_loaded": available},
        status_code=200 if available else 503,
    )


static = Path(__file__).parent / "static"
if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True), name="frontend")
