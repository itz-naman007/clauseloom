FROM node:22-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin fonts-noto-core ca-certificates curl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip pip install --timeout 120 --retries 8 -r backend/requirements.txt && pip uninstall -y pip setuptools wheel && useradd --create-home --uid 1000 appuser && mkdir -p /data && chown appuser:appuser /data
# AI features use the Groq API. Set GROQ_API_KEY as a Space secret; it is read on the server only.
ENV LLM_PROVIDER=groq HOSTED_LLM_MODEL=openai/gpt-oss-120b LLM_CONCURRENCY=1 LLM_TIMEOUT=30 PORT=7860 PYTHONPATH=/app/backend PYTHONDONTWRITEBYTECODE=1
ENV HOME=/home/appuser PYTHONUNBUFFERED=1 FRAME_ANCESTORS=https://huggingface.co MAX_SESSIONS=8 MAX_MEMORY_MB=64 OMP_THREAD_LIMIT=1 CHAT_USAGE_DB=/data/chat_usage.sqlite3 COOKIE_SECURE=true
COPY backend/app backend/app
COPY samples samples
COPY --from=frontend /build/backend/app/static backend/app/static
COPY deploy/huggingface/start.sh /app/start.sh
RUN chmod +x /app/start.sh
USER appuser
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','7860')+'/api/health',timeout=4)"
CMD ["/app/start.sh"]
