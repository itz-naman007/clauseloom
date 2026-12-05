# Deployment and troubleshooting

ClauseLoom is one container: the React interface, the FastAPI backend, OCR and the
screening rules. AI features (clause explanations and the contract assistant) call
the Groq API, so no model runs on your server. Run commands from the repository root.

Review the [launch checklist](deployment-readiness.md) before accepting public traffic.

## Choose the deployment layout

| Layout | Entry point | API port | Notes |
| --- | --- | --- | --- |
| Docker Compose | `docker-compose.yml` and root `Dockerfile` | 8080 | Reads `.env` |
| Render | `render.yaml` (Blueprint) | 8080 | Free plan settings, secrets in the dashboard |
| Hugging Face Space | `deploy/huggingface/Dockerfile` | 7860 | Embeddable, origin from `SPACE_HOST` |
| Development | `python scripts/dev.py` | 8080 API / 5173 UI | Reads `GROQ_API_KEY` from your shell |

The root Dockerfile builds the frontend in a Node stage and copies its assets into
a non-root Python runtime with OCR and report fonts.

## Groq API

| Setting | Default | Notes |
| --- | --- | --- |
| `LLM_PROVIDER` | `groq` | `anthropic` switches to the Claude API (see below) |
| `GROQ_API_KEY` | secret | Store in `.env` or the host's secret manager, never in Git. `HOSTED_LLM_API_KEY` is still accepted |
| `HOSTED_LLM_MODEL` | `openai/gpt-oss-120b` | Any chat model from the Groq console; `openai/gpt-oss-20b` is faster and lighter |
| `HOSTED_LLM_REASONING_EFFORT` | `low` for gpt-oss, empty otherwise | `low`, `medium` or `high` |
| `HOSTED_LLM_JSON_MODE` | `json_schema` | `json_object` for models without strict structured output |
| `HOSTED_LLM_URL` | `https://api.groq.com/openai/v1` | Must be HTTPS and its host must be in `HOSTED_LLM_ALLOWED_HOSTS` |
| `HOSTED_LLM_ALLOWED_HOSTS` | `api.groq.com` | No wildcards |
| `HOSTED_LLM_NAME` | `Groq` | Shown to users wherever the app says where text goes |

`openai/gpt-oss-120b` was chosen on 2026-12-05 from the models the Groq API listed
for a free-tier key (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`,
`qwen/qwen3.8-27b`): it has the strongest reasoning of the three, a 131K-token
context, streaming and strict JSON schema output, and Groq recommends it as the
replacement for retired Qwen 3 models. Models are retired over time; if it
disappears, pick another from the Groq console and set `HOSTED_LLM_MODEL`.

### What is sent

The app always redacts common personal-detail patterns before analysis, and never
sends document excerpts for type detection or key-term lookup.

- **Explanations.** With the default `LLM_EXPLAIN_MODE=on_demand`, analysis makes no
  model calls. Each flagged clause shows **Explain this clause**, which calls
  `POST /api/analyze/{session}/explain/{clause}` and sends that one clause.
  `LLM_EXPLAIN_MODE=auto` explains every flagged clause during analysis instead.
  `LLM_EXPLAIN_SCOPE=all` would also allow unflagged clauses.
- **Contract assistant.** `POST /api/analyze/{session}/chat` sends the question, up
  to four best-matching clauses, the rule findings, key terms and the last five
  exchanges. The answer streams back as NDJSON (`sources`, `delta`…, then `done`
  or `error`). `DELETE /api/analyze/{session}/chat` forgets the conversation.

`/api/health` reports `provider`, `provider_name`, `explain_scope`,
`redaction_required` and `chat_available`; the interface uses them for its privacy
wording and to switch the assistant off when no key is configured.

### Rate limits and failures

Groq's free tier limits requests and tokens per minute and per day for each model;
check the current numbers on your account's limits page. The client:

- pauses before the per-minute token budget runs out (`HOSTED_LLM_TOKEN_RESERVE`)
  and waits up to `HOSTED_LLM_MAX_WAIT` seconds for a short reset;
- turns a 429 into a "busy, try again in N seconds" message in the assistant, and
  a rules-only fallback for explanations;
- stops calling after a 401/403 until the next availability check;
- caps visitors with `EXPLAIN_RATE_LIMIT` and `CHAT_RATE_LIMIT` (per IP, per hour)
  and the whole site with `EXPLAIN_DAILY_LIMIT` and `CHAT_DAILY_LIMIT`.

Redirects are never followed, explanation responses over 64 KB and chat answers
over 16,000 characters are cut off, and error messages carry a status or error
kind only, never the response body or the key.

What the code cannot control is the provider's own data handling. Read Groq's
current terms for your plan and state them accurately in the privacy policy
(`frontend/public/privacy.html`, served at `/privacy.html`) before launch.

### Claude API instead of Groq

Set `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` (start from
`deploy/hosted.env`, or `deploy/render-hosted.yaml` on Render). The same redaction,
scope and assistant rules apply.

## Docker Compose

```sh
cp .env.example .env
# Set GROQ_API_KEY, and ALLOWED_ORIGINS to the actual HTTPS origin when hosting.
docker compose config --quiet
docker compose up --build -d
docker compose logs -f app
```

The container uses a read-only filesystem, a bounded `/tmp` tmpfs, dropped Linux
capabilities, `no-new-privileges` and a 1 GB memory limit.

```sh
docker compose ps -a
curl -f http://127.0.0.1:8080/api/health
curl -f http://127.0.0.1:8080/api/ready
sh scripts/smoke.sh
```

`/api/health` is API liveness. `/api/ready` returns 200 once the Groq API is
reachable with the configured key and a request has succeeded; failed requests
clear readiness.

## VPS and HTTPS

1. Install Docker Engine and Compose on the Linux host.
2. Transfer or clone the private repository, configure `.env`, and start Compose.
3. Put a reverse proxy in front of the API. `deploy/Caddyfile` is a hostname
   template with streaming enabled and an upload-body limit.
4. Change the Compose host binding to `127.0.0.1:8080:8080` when the reverse proxy
   runs on the same host. Route public traffic through HTTPS.
5. Set `ALLOWED_ORIGINS` to the exact public origin.
6. Apply host firewall/access controls and configure proxy logging so it does not
   retain bearer session paths, filenames or document bodies.

Do not increase Uvicorn workers or app replicas: reviews, chat history and
cancellation state live in one process. Native parsing limits are not a
hostile-file sandbox.

## Render

`render.yaml` is a Blueprint for the free web service plan with settings tested
under its 512 MB / 0.1 CPU limits. Render asks for `GROQ_API_KEY` and
`ALLOWED_ORIGINS` when the Blueprint is created; never commit them. The proxy
setting `FORWARDED_FOR_MODE=rightmost_public` makes per-visitor rate limits work
behind Render's load balancer. Explanations and chat share Groq's daily request
budget, so the Blueprint splits it with `EXPLAIN_DAILY_LIMIT` and
`CHAT_DAILY_LIMIT`.

The assistant quota (5 messages, then a 5-hour cooldown) is stored in
`/data/chat_usage.sqlite3`. The Blueprint generates `CHAT_IDENTITY_SECRET` and sets
`COOKIE_SECURE=true`. On the free plan the disk is ephemeral, so counters reset on
each deploy or spin-down; attach a Render Disk at `/data` on a paid plan to keep
them. See [security](architecture.md#assistant-message-quota) for the design and
remaining risks.

## Hugging Face Docker Spaces

```sh
python scripts/prepare_space.py
```

Upload the contents of `artifacts/huggingface-space/` to the Space repository root
and add `GROQ_API_KEY` as a Space secret. The generated README declares
`sdk: docker` and `app_port: 7860`. The packaging script excludes environment
files, caches and generated frontend assets, and replaces stale generated contents.

The container derives its allowed HTTPS origin from `SPACE_HOST` when
`ALLOWED_ORIGINS` is not explicitly set. For a custom domain, set the complete
comma-separated origin list. Embedding is restricted to `https://huggingface.co`
by default; other exact HTTPS ancestors need an explicit `FRAME_ANCESTORS` value.

## Acceptance tests

After readiness returns 200, test the actual deployment origin:

```sh
python scripts/verify_live.py --base https://YOUR-ACTUAL-APP-ORIGIN --kind rental --require-ai
python scripts/verify_live.py --base https://YOUR-ACTUAL-APP-ORIGIN --kind freelance --lang hi --require-ai
python scripts/verify_formats.py --base https://YOUR-ACTUAL-APP-ORIGIN
```

Replace the example origin. The scripts use fictional documents, check streamed
completion, findings, PDFs and deletion, and retain QA outputs under ignored
`artifacts/`. `verify_formats.py` checks PDF/DOCX extraction and real PNG/JPEG OCR;
its local document generation needs an available DejaVu or Windows Arial font.

Also ask the assistant a question in English and Hindi on the deployed origin, and
check the embedded view, mobile layout, rate-limit messages and restart behavior.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Docker named-pipe / daemon connection error | Confirm Docker Desktop's Linux engine is running; this occurs before app code executes |
| Readiness stays 503 | Check `GROQ_API_KEY`, `HOSTED_LLM_MODEL` (still listed in the Groq console?) and outbound HTTPS to `api.groq.com` |
| Assistant says it is not available | No key is configured, or `LLM_ENABLED=false`; `/api/health` shows `chat_available` |
| Assistant says the AI service is busy | Groq's free-tier rate limit; wait, lower traffic, or use a paid plan |
| UI shows rule-only results | Explanations are on demand, or the request failed or failed grounding checks; rules still run and labels explain the fallback |
| Homepage is 404 during local API development | Build `frontend` first, or use Vite on port 5173 |
| Upload or question returns 403 | Check the actual Origin header against `ALLOWED_ORIGINS`, especially behind HTTPS proxies |
| Embedded page is blocked | Check the `frame-ancestors` CSP; the normal app blocks framing by default |
| OCR fails | Confirm Tesseract is on PATH and both `eng` and `hin` language data are installed |
| Hindi or Latin PDF text renders as boxes | Install the appropriate report fonts or set `REPORT_FONT` and `REPORT_HINDI_FONT` |
| Users receive 429 together | The direct-peer rate limiter may see the proxy as one client; set `FORWARDED_FOR_MODE` or add edge controls |
| Sessions return 404 after restart | Expected: session state is memory-only and is not restored |

See [architecture](architecture.md) for API/status semantics and
[verification](verification.md) for recorded test results.
