# ClauseLoom

**Unravel the fine print.**

ClauseLoom helps tenants and freelancers read a contract before signing. Upload
a document, review flagged clauses alongside the source text, and leave with
questions to ask the other party. The app combines configurable screening rules
with English or Hindi explanations from the Groq API, and a contract assistant
that answers follow-up questions about the uploaded document.

ClauseLoom provides information, not legal advice. Its score reflects matched
rules; a low score does not mean a contract is safe.

## What it does

- Reads PDF, DOCX, TXT, PNG and JPEG files, with OCR for scanned documents.
- Screens rental and freelance agreements for supported risk patterns.
- Streams clause results, key terms and suggested negotiation questions.
- Checks model explanations against source quotes and numeric values.
- Answers questions about the contract in a streaming chat, citing the clauses it
  used; citations jump to the clause in the review.
- Exports a PDF report and lets the user delete an active review.
- Supports English/Hindi explanations, light/dark themes and mobile layouts.

Where text is processed depends on `LLM_PROVIDER`:

| Provider | What leaves the server | Use for |
| --- | --- | --- |
| `groq` (default) | Rule-flagged clauses (when someone asks for an explanation) and assistant questions with the best-matching clauses, all after mandatory redaction, sent to Groq (`openai/gpt-oss-120b` by default). | Free-tier hosting; check Groq's data terms first |
| `anthropic` | The same redacted text, sent to the Claude API (`claude-haiku-5-5` by default). | Paid hosting with higher rate limits |

Screening rules, OCR, redaction and scoring always run on the server. There is no
database, and results expire from memory. API keys are read from environment
variables by the backend only and are never sent to the browser. The in-app privacy
text names the provider, redaction cannot be turned off, and you must publish an
accurate privacy policy (a draft is at `frontend/public/privacy.html`). Without a
key, reviews still work rules-only and the assistant is switched off.

## Run with Docker

You need Docker with a running Linux engine, Compose 2.24 or newer, and a Groq
API key from [console.groq.com/keys](https://console.groq.com/keys).

```sh
git clone https://github.com/itz-naman007/clauseloom.git
cd clauseloom
cp .env.example .env   # then set GROQ_API_KEY in .env
docker compose up --build -d
docker compose logs -f app
```

The repository is private, so cloning requires access. In PowerShell, use
`Copy-Item .env.example .env` in place of `cp`.

Open **http://localhost:8080**.

```sh
curl -f http://localhost:8080/api/health
curl -f http://localhost:8080/api/ready
```

Health checks API liveness. Readiness returns 200 once the Groq API is reachable
with the configured key and a request has succeeded. If an explanation fails, the
app still shows results from the rules, labeled accordingly.

Use `docker compose down` to stop the stack.

## Develop locally

Install Python 3.11 or 3.12 and Node.js 22. Docker uses Python 3.11; local checks
also cover Python 3.12. AI features need `GROQ_API_KEY` in your shell.

### macOS / Linux

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
npm --prefix frontend ci
export GROQ_API_KEY=your-key   # never commit it
python scripts/dev.py
```

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt
npm.cmd --prefix frontend ci
$env:GROQ_API_KEY='your-key'   # never commit it
python scripts/dev.py
```

Open **http://localhost:5173**. Vite proxies `/api` to FastAPI on port 8080.
Restart the helper after Python changes; it does not enable backend reload.
Local Python reads environment variables from your shell, not from `.env`.

For OCR, install Tesseract with `eng` and `hin` language data and add it to PATH.
Text-based PDFs, DOCX and TXT files do not need OCR. Docker includes Tesseract
and the fonts used for PDF reports.

To serve the compiled frontend directly from FastAPI:

```sh
npm --prefix frontend run build
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8080 --workers 1 --no-access-log
```

## How it works

```mermaid
flowchart LR
    UI[React interface] --> API[FastAPI]
    API --> Extract[Extraction and optional OCR]
    Extract --> Prepare[Redaction and clause segmentation]
    Prepare --> Rules[Screening rules]
    Rules --> Model[Groq explanations on request]
    Model --> Checks[Schema and source checks]
    Checks --> Session[In-memory review]
    Session -->|SSE results| UI
    Session --> PDF[PDF report]
    UI -->|question| Chat[Contract assistant]
    Session -->|matching clauses, findings| Chat
    Chat -->|streamed answer, NDJSON| UI
```

Rules determine the flags and their severity. The model explains those findings;
it cannot add flags or change their severity. Invalid responses get one repair
attempt before the app falls back to a rule-only explanation. Source checks help
catch unsupported output, but do not establish that an interpretation is correct.

The contract assistant (`POST /api/analyze/{id}/chat`) picks the clauses that best
match a question, adds the rule findings and key terms, and streams Groq's answer
back line by line. It keeps the last five exchanges for follow-up questions, cites
clauses as "Clause N", and reports rate limits and connection failures as plain
messages instead of failing silently.

The frontend uses React 19, TypeScript, Vite and Tailwind. The backend uses
FastAPI, PDFium, python-docx, Pillow and Tesseract; ReportLab and HarfBuzz handle
PDF reports. See the [architecture reference](docs/architecture.md) for the API,
score formula, session lifecycle and full configuration table.

## Project layout

```text
backend/app/       API, document pipeline, rules, model adapter and reports
backend/tests/     Backend and deployment tests
frontend/src/      React UI, translations and frontend tests
deploy/            Hosting files, reverse proxy and resource profiles
docs/              Architecture, deployment and verification guides
eval/              Synthetic regression corpus and model evaluation
samples/           Fictional rental and freelance documents
scripts/           Development, packaging and live verification tools
```

The root `Dockerfile` builds the app and `docker-compose.yml` runs it with your
`.env`. Frontend builds go to `backend/app/static/`. Build output, virtual
environments, `.env` and QA artifacts are excluded from Git.

## Configuration

For Compose, copy `.env.example` and edit it before starting the stack. For local
development, export settings in your shell. Restart the app after changes.

| Setting | When to change it |
| --- | --- |
| `GROQ_API_KEY` | Required for explanations and the assistant; keep it in `.env` or the host's secret store |
| `HOSTED_LLM_MODEL` | Another Groq model, such as `openai/gpt-oss-20b`; default `openai/gpt-oss-120b` |
| `LLM_CONCURRENCY`, `LLM_TIMEOUT` | Parallel Groq requests and per-request timeout |
| `CHAT_MESSAGE_LIMIT`, `CHAT_COOLDOWN_HOURS` | Assistant messages per visitor (5) and the cooldown after the last one (5 hours) |
| `CHAT_USAGE_DB`, `CHAT_IDENTITY_SECRET` | Where the quota is stored and the secret that signs visitor cookies |
| `CHAT_RATE_LIMIT`, `CHAT_DAILY_LIMIT` | Assistant questions per visitor per hour, and per site per day |
| `ALLOWED_ORIGINS` | Set the exact browser origin for a hosted deployment |
| `MAX_UPLOAD_MB`, `MAX_PAGES` | Adjust the default 10 MB / 30-page input limits |
| `MAX_SESSIONS`, `MAX_MEMORY_MB` | Set admission limits for in-memory reviews |
| `DEFAULT_JURISDICTION` | Select `india` or `default` rule thresholds |

See `.env.example` for every setting and the [deployment guide](docs/deployment.md)
for Render and Hugging Face Spaces.

## Checks and evaluation

With development dependencies installed, run from the repository root:

```sh
python -m pytest -q
python -m ruff check backend eval scripts
npm --prefix frontend test
npm --prefix frontend run build
```

GitHub Actions runs backend lint/tests and frontend tests/build on pushes and
pull requests. It does not deploy the app.

To check a running instance with fictional documents:

```sh
python scripts/verify_live.py --base http://localhost:8080 --kind rental --require-ai
python scripts/verify_live.py --base http://localhost:8080 --kind freelance --lang hi --require-ai
python scripts/verify_formats.py --base http://localhost:8080
```

For rule evaluation, run `python eval/run_eval.py`. To compare Groq models, set
`GROQ_API_KEY` and use
`python eval/run_eval.py --models openai/gpt-oss-120b openai/gpt-oss-20b --limit 6`. Each run
replaces `eval/RESULTS.md`, so save any measurements you want to keep first.
The 62-clause corpus is a development regression set, not independent legal
validation. [Recorded results](eval/RESULTS.md) include the model's limitations.

## Before hosting

Use one worker and one replica: sessions live in memory, expire after 30 minutes
by default, and disappear on restart. Session URLs contain bearer tokens;
anyone with a token can access that review until deletion or expiry.

Multipart parsing and OCR can use temporary files. Deletion clears session state
but does not securely erase memory or remove downloaded reports. Identifier
redaction is best-effort. Rules primarily match English source text, even when
explanations are requested in Hindi.

Local container checks have passed; a public deployment still needs hosted
acceptance tests, access controls and assessment of outstanding container
advisories. Follow the [deployment guide](docs/deployment.md) and
[launch review](docs/deployment-readiness.md) before accepting public traffic.

## Further reading

- [Architecture, API and configuration](docs/architecture.md)
- [Deployment and troubleshooting](docs/deployment.md)
- [Verification record](docs/verification.md)
- [Launch review and remaining work](docs/deployment-readiness.md)
- [Demo walkthrough](docs/demo.md)
- [Product brief](docs/reference/design-brief.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

Keep credentials, real contracts, generated reports and model weights out of
commits. Use feature branches and run the relevant checks before opening a PR.
This private repository does not grant an open-source license for ClauseLoom;
third-party components retain their own licenses.
