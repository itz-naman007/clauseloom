#!/bin/sh
set -eu
if [ -z "${ALLOWED_ORIGINS:-}" ] && [ -n "${SPACE_HOST:-}" ]; then
  export ALLOWED_ORIGINS="https://$SPACE_HOST"
fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}" --workers 1 --no-access-log --limit-concurrency 32
