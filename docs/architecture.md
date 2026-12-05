# Architecture and API reference

ClauseLoom has three main parts: a React browser client, one FastAPI process
and the Groq API for explanations and the contract assistant. Reviews live in memory; there is no database
or durable job queue. Run commands from the repository root.

## Components

| Component | Responsibility | Main files |
| --- | --- | --- |
| Browser client | Upload/sample selection, language, theme, streamed dashboard, filters, contract assistant and deletion | `frontend/src/pages/App.tsx`, `frontend/src/components/{layout,landing,review}/`, `frontend/src/styles/` |
| API boundary | Input limits, origins, security headers, routes, SSE and lifespan tasks | `backend/app/main.py`, `backend/app/core/body_limit.py` |
| Extraction | Validate content signatures; extract PDF/DOCX/TXT or perform OCR | `backend/app/core/extract.py`, `backend/app/core/ocr.py` |
| Preparation | Optional identifier redaction, contract classification and source offsets | `backend/app/core/redact.py`, `doctype.py`, `segment.py` |
| Rule engine | Clause findings, missing-protection checks and initial key terms | `backend/app/rules/engine.py`, `india.yaml`, `default.yaml` |
| Pipeline | Coordinate extraction, rules, concurrent clause tasks, explanations and scoring | `backend/app/core/pipeline.py` |
| Model adapter | Groq (OpenAI-compatible HTTPS) or Claude API calls, streaming chat, rate-limit pauses, concurrency and warmup | `backend/app/llm/client.py` |
| Contract assistant | Clause retrieval, chat prompt with findings and key terms, history | `backend/app/core/chat.py`, `frontend/src/components/review/ChatPanel.tsx`, `frontend/src/lib/chat.ts` |
| Output validation | Typed JSON schema, exact-source quote and numeric grounding | `backend/app/models.py`, `backend/app/llm/guard.py` |
| Session store | Bearer tokens, memory reservations, result/cache/event state and expiry | `backend/app/core/session.py` |
| PDF export | In-memory reports with Latin and Devanagari fonts | `backend/app/report/pdf.py` |

A production frontend build writes compiled browser assets to
`backend/app/static/`, which FastAPI mounts after the API routes. In development,
Vite serves the UI and proxies `/api` to the backend.

## Request lifecycle

```mermaid
sequenceDiagram
    participant UI as React client
    participant API as FastAPI
    participant Store as Memory store
    participant CPU as Extraction and rules
    participant LLM as Groq API

    UI->>API: POST /api/analyze (file and settings)
    API->>API: Body/origin/rate checks
    API->>Store: Reserve capacity and create session
    API-->>UI: session_id
    API->>CPU: Start background analysis
    UI->>API: GET /api/analyze/{sid}/stream
    CPU->>CPU: Extract, redact, classify and segment
    CPU->>Store: Document info and status events
    loop Per clause
        CPU->>CPU: Detect deterministic flags
        CPU->>LLM: Bounded JSON explanation request (auto mode, or on request)
        LLM-->>CPU: Candidate explanation
        CPU->>CPU: Schema, quote and numeric checks
        CPU->>Store: Grounded or rule-only clause result
        Store-->>UI: SSE clause_result
    end
    CPU->>Store: Key terms, score and done event
    Store-->>UI: SSE key_terms / summary / done
    UI->>API: POST /api/analyze/{sid}/chat (question)
    API->>LLM: Matching clauses, findings, history (stream)
    LLM-->>UI: NDJSON sources / delta / done
    UI->>API: GET report.pdf or DELETE session
```

1. The body-limit middleware buffers at most the configured upload size plus
   64 KiB of multipart overhead before multipart parsing.
2. The upload route closes the upload handle, reserves session memory and starts
   an asynchronous task. It does not wait for model inference before returning.
3. Native extraction runs in a worker thread. PDFium calls share a lock because
   PDFium does not support concurrent calls across threads. Tesseract has a
   per-call OCR timeout.
4. Redaction (mandatory, because text is sent to a hosted API) happens before classification, segmentation and inference.
   Clause offsets refer to the analyzed text, including any redaction changes.
5. Contract classification uses deterministic detection; with the default
   `flagged` scope no excerpt is sent to the model for classification. Unknown types receive no
   specialized rental/freelance rules.
6. Clause tasks run concurrently, but a global semaphore bounds model requests.
   Rule findings are calculated before a model explanation is requested.
7. The pipeline extracts key terms using patterns, then performs bounded,
   keyword-retrieved model lookups for relevant missing terms.
8. Final scoring uses deterministic flags. Event replay data and the final
   result remain in memory until deletion or expiry.

## Rules and model output

Rental screening covers supported patterns such as deposits, lock-in, unequal
notice, renewal, access, repair obligations, late charges and restrictions.
Freelance screening covers supported payment, revisions, liability, ownership,
termination and related patterns. Jurisdiction YAML files configure thresholds;
they are review heuristics rather than declarations that a clause is illegal.

The model receives one clause, its rule findings and an explanation example.
The prompt treats source text as data and neutralizes instruction-like wording.
An explanation must match the Pydantic schema, quote text present in the source and introduce no
new numeric tokens in its prose. Hindi responses must contain Devanagari in the
summary. There is one repair attempt for invalid responses; request failures or
repeated validation failures produce rule-only results.

The model cannot add flags or change displayed severity. A clause without a
matched configured rule is displayed as low risk, which is not a safety finding.
Quote/numeric checks do not validate legal interpretation or semantic accuracy.

Per-session explanation caching uses a hash of clause text, language and document
type.

The contract assistant ranks clauses by word overlap with the question (plus the
previous question, so follow-ups work), gives flagged clauses a small boost and
honours "clause N" references. It sends up to four clauses of 1,500 characters,
all rule findings, key terms and the last five exchanges. Clause text is
neutralized the same way as for explanations, and the system prompt tells the
model to answer only from that material, cite clauses and avoid new numbers. The
history is kept on the server so a client cannot forge earlier answers. Certain unflagged signature/definition clauses skip inference. The model
does not receive the entire document for an individual explanation.

The score is:

```text
min(100, high_flags × 15 + medium_flags × 7 + low_flags × 2)
```

Bands are 0–25, 26–55 and 56–100. Related flags in the same clause all count.
Document-wide absence findings mean a protection was not detected in the supplied
text. The check can miss protections expressed in unfamiliar wording.

## HTTP API

The browser and API normally share an origin. Session IDs are bearer capabilities;
holding a session ID grants access to that review, without a separate login.

| Method | Route | Behavior |
| --- | --- | --- |
| POST | `/api/analyze` | Multipart upload; returns `session_id` and starts analysis |
| GET | `/api/analyze/{sid}/stream` | SSE stream with replay using `Last-Event-ID` |
| GET | `/api/analyze/{sid}` | 202 while processing, 200 for a completed result, 422 for a failed analysis |
| DELETE | `/api/analyze/{sid}` | Cancel the task and clear session results, events and cache |
| GET | `/api/analyze/{sid}/report.pdf` | PDF download; 409 before the review is complete |
| POST | `/api/analyze/{sid}/explain/{clause}` | Explain one flagged clause on request |
| POST | `/api/analyze/{sid}/chat` | `application/json` `{question, lang}` only (415 otherwise, 422 for unknown fields); streams NDJSON `usage`, `sources`, `delta`…, then `done` or `error` (`kind`: `rate_limit`, `auth`, `unavailable`, `unconfigured`, `blocked`). 409 before the review is complete or while an answer is in progress, 429 over the chat limits (`code: chat_limit` with `limit`, `remaining`, `reset_in` and `Retry-After` for the message quota), 503 without a key or when the quota store is unavailable |
| GET | `/api/chat/usage` | The caller's message quota: `{limit, remaining, reset_in}` |
| DELETE | `/api/analyze/{sid}/chat` | Forget the assistant conversation |
| GET | `/api/sample/{kind}` | Fictional `rental` or `freelance` TXT sample |
| GET | `/api/health` | API liveness and session-limit information (the model name is not exposed) |
| GET | `/api/ready` | 200 when the Groq API is reachable and a request has succeeded; otherwise 503 |

The upload fields are `file`, `doc_type` (`auto`, `rental`, `freelance`), `lang`
(`en`, `hi`) and `redact_pii` (boolean). Invalid/deleted/expired session IDs return
404. Upload limits, rate limits and capacity exhaustion return 413, 429 and 503.
FastAPI's interactive API documentation routes are disabled.

### SSE events

| Event | Payload purpose |
| --- | --- |
| `status` | Processing stage, progress and availability notices |
| `doc_info` | Document type, language, page/clause counts and warnings |
| `clause_result` | Source clause, deterministic flags, explanation and confidence |
| `key_terms` | Final extracted term values |
| `summary` | Score, formula, counts, top findings and review label |
| `done` | Completion with the session ID |
| `error` | A user-facing failure message |

Stored events have increasing IDs. Reconnecting clients can request only events
after `Last-Event-ID`. Waiting notices and keepalive pings keep long-running
connections (OCR, rate-limit waits) active. The React client closes its stream after completion or error.

## State and resource limits

Sessions use cryptographically random 32-byte tokens. Expiry is measured from
creation, not last activity. The store purges on access and a background task
checks expiry every 15 seconds. Deletion cancels the pipeline and clears stored
results, event history and explanation cache. An in-flight native parser thread
may finish before releasing its buffers.

Each admitted session reserves a conservative budget for input, extracted text,
results and replay duplication. `MAX_MEMORY_MB` is this reservation budget, not a
measurement or hard cap on the whole Python process. Compose separately
limits the container to 1 GB.

| Limit | Default behavior |
| --- | --- |
| Upload | 10 MB, plus bounded multipart overhead |
| PDF pages | 30 |
| Extracted text | 150,000 characters |
| Clauses | 60 |
| Image / rendered OCR page | 24 million pixels |
| Expanded DOCX archive | 20 million bytes |
| OCR call | 35 seconds |
| Session lifetime | 30 minutes from creation |
| Analyses | 10/hour per direct peer IP |

One process/worker and one replica are required. Restarting loses all sessions.
Multiple workers or replicas would need shared storage, cancellation coordination
and a deliberate session-routing design.

## Environment configuration

`backend/app/config.py` reads environment variables at import time. Restart to
apply changes. Docker Compose uses `.env` for the variables referenced in its
configuration; local Python does not load that file automatically.

| Variable | Python default | Notes |
| --- | --- | --- |
| `LLM_PROVIDER` | `groq` | `groq` or `anthropic` |
| `GROQ_API_KEY` | none | Server-side secret; also accepted as `HOSTED_LLM_API_KEY` |
| `HOSTED_LLM_MODEL` | `openai/gpt-oss-120b` | Groq model ID |
| `HOSTED_LLM_REASONING_EFFORT` | `low` for gpt-oss | Empty for non-reasoning models |
| `LLM_CONCURRENCY` | `2` | Global model request semaphore, minimum 1 |
| `LLM_TIMEOUT` | `30` | Individual HTTP request timeout; queueing and total review time can be longer |
| `CHAT_MESSAGE_LIMIT` | `5` | Assistant messages per visitor before the cooldown |
| `CHAT_COOLDOWN_HOURS` | `5` | Cooldown that starts after the last allowed message |
| `CHAT_NETWORK_MESSAGE_LIMIT` | same as `CHAT_MESSAGE_LIMIT` | Messages per network address (IPv6 per /64) in the same window; raise it for shared offices |
| `CHAT_USAGE_DB` | `var/chat_usage.sqlite3` | SQLite quota store; Docker images use `/data/chat_usage.sqlite3` |
| `CHAT_IDENTITY_SECRET` | generated and stored in the quota DB | 32+ characters; signs the visitor cookie and hashes identities |
| `COOKIE_SECURE` | `auto` | `true` behind HTTPS, `auto` follows the request scheme |
| `CHAT_RATE_LIMIT` | `40/hour` | Assistant questions per visitor IP |
| `CHAT_DAILY_LIMIT` | `0` (off) | Assistant questions per site per 24 hours |
| `CHAT_MAX_TOKENS` | `1200` | Longest assistant answer |
| `LLM_ENABLED` | `true` | Direct environment switch for deliberate rule-only testing |
| `MAX_UPLOAD_MB` | `10` | File size limit |
| `MAX_PAGES` | `30` | PDF page limit |
| `SESSION_TTL_MIN` | `30` | Lifetime from creation |
| `MAX_SESSIONS` | `24` | Admission also depends on memory reservations |
| `MAX_MEMORY_MB` | `64` | Compose overrides to 128; single-container CPU image uses 64 |
| `RATE_LIMIT` | `10/hour` | Use `N/hour`; forwarded client-IP headers are not trusted |
| `DEFAULT_JURISDICTION` | `india` | Either `india` or `default` |
| `ALLOWED_ORIGINS` | Local ports 8080 and 5173 | Comma-separated exact origins; Compose defaults to localhost:8080 |
| `FRAME_ANCESTORS` | `'none'` | Space-separated exact HTTPS origins, or `'none'` / `'self'` |

The Docker entry points also read `PORT` when launching Uvicorn. The Compose
service uses fixed port 8080. `REPORT_FONT` and `REPORT_HINDI_FONT` can override
the Latin and Devanagari TTF/TTC report fonts. Docker installs Noto fonts; Windows
uses Nirmala where available. HarfBuzz shapes Devanagari runs.

The full list of Groq, explanation and rate-limit settings is in `.env.example`
and the [deployment guide](deployment.md#groq-api).

## Security and operating limits

Successful responses receive CSP, no-sniff, no-referrer and no-store headers.
Origins are checked for cross-site mutations. Timing logs omit document bodies,
filenames and session URLs; reverse proxies and hosting logs must be configured
separately. Model HTTP calls disable environment proxies and redirects.

Native document parsing runs inside the app container without a separate hardened
sandbox. A restart loses active jobs and reviews. For public hosting, add access
and abuse controls and assess outstanding dependency findings. The direct-peer
IP limiter needs particular attention behind a proxy, where visitors may share
one rate-limit bucket.

### API keys

The Groq key is read only from the server environment (`GROQ_API_KEY`). It is sent
only in the `Authorization` header to Groq, never in responses, the frontend bundle,
browser storage or logs (`httpx` request logging is turned off and errors log only
the exception type). Health, ready and review responses no longer name the model.
`.env`, the quota database and `var/` are excluded from Git and Docker builds.

### Request hardening

- Chat requests must be `application/json`; bodies are parsed only after that check,
  with unknown fields rejected. Non-upload POST bodies are capped at 16 KB.
- Cross-site requests (`Sec-Fetch-Site: cross-site` or a foreign `Origin`) get 403.
- Session IDs must match the token format before any lookup.
- Validation errors return a generic 422; unexpected errors return a generic 500 and
  log only the exception type, never a stack trace or request content.

### Assistant message quota

Each visitor gets `CHAT_MESSAGE_LIMIT` (5) messages. The cooldown
(`CHAT_COOLDOWN_HOURS`, 5) starts when the last allowed message is accepted; when
it ends the counter resets. The quota lives in a SQLite database (WAL mode) and is
updated in a single `BEGIN IMMEDIATE` transaction, so concurrent requests, even
from several workers sharing the file, cannot exceed it.

A visitor is identified by two keys, and both must have quota left:

- a device key, from a signed, HttpOnly, `SameSite=Strict` cookie (`cl_uid`);
  a missing or forged cookie gets a new identity, which does not help because of
- a network key, from the client address (IPv6 counted per /64).

Clearing cookies, refreshing or calling the API directly therefore does not reset
the quota, and changing networks does not reset the device's count. Both keys are
HMAC-hashed before storage. Requests refused before reaching the quota (invalid
input, busy session) are not counted; screened injection attempts are counted;
provider failures before any text is shown are refunded. If the store cannot be
read the endpoint fails closed with 503.

### Prompt protection

- Questions are NFKC-normalised, stripped of control and invisible characters and
  limited to 1,000 characters.
- Requests that try to override instructions, reveal the system prompt or keys, or
  switch the assistant's role get a fixed refusal without calling the model (they
  still use a message).
- Contract text, headings and key terms are data: markup characters are replaced
  and the text sits inside delimited `<contract>` blocks that the system prompt
  says never to obey.
- The system prompt states security rules first and carries a random per-request
  canary. Streamed output is held back by 80 characters and checked for the
  canary, system-prompt phrases and key-shaped strings; a match stops the answer
  (`blocked`) and it is not stored in the conversation.
- Model output is rendered as text (escaped Markdown), never executed, and the
  assistant has no tools or permissions to change.

### Remaining risks

- Render's free plan has an ephemeral disk: quota counters reset on redeploy or
  spin-down. Attach a Render Disk at `/data` (or move the store to Redis) for
  durable limits. Hugging Face Spaces without persistent storage behave the same.
- Visitors are anonymous. Someone who clears cookies *and* changes network address
  for each batch can get more messages; real accounts would be needed to stop this.
- Visitors behind one shared address (office, carrier NAT) share the network cap;
  raise `CHAT_NETWORK_MESSAGE_LIMIT` if that is a problem.
- Injection screening and leak detection are heuristics. They make extraction hard
  but cannot guarantee that a novel phrasing never gets through; the system prompt
  holds no secrets, so the impact is limited.
- Session IDs are bearer tokens: anyone with the ID can read that review until it
  expires.
- Questions and relevant contract clauses are sent to Groq under its data terms.
- If a Groq key was ever pasted into chat, a ticket or a commit elsewhere, rotate it
  in the Groq console.

See [deployment](deployment.md), [verification](verification.md) and
[deployment readiness](deployment-readiness.md) for operating instructions and
the limits of completed checks.
