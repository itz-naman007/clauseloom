"""Live check of a hosted provider (Claude API or an OpenAI-compatible API such as Groq) on real documents.

Usage (from the repository root, with LLM_PROVIDER and its key in .env or the environment):
    python scripts/check_hosted.py path/to/contract.pdf [more files...]

Reports, per document: clauses sent vs. explained (passed grounding checks), time, API calls, tokens and an
estimated cost. Writes each full result to eval/hosted_results/ (git-ignored contents) for manual review.
The API key is read by the Anthropic SDK and is never printed or written anywhere by this script.
"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# USD per million tokens for claude-haiku-5-5 (prompts up to 100K tokens); update if you change ANTHROPIC_MODEL.
PRICE_IN, PRICE_OUT = 0.10, 0.50


def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    os.environ.setdefault("LLM_PROVIDER", "anthropic")
    os.environ.setdefault("LLM_ENABLED", "true")
    key = {"anthropic": "ANTHROPIC_API_KEY", "openai_compatible": "HOSTED_LLM_API_KEY"}.get(os.environ["LLM_PROVIDER"])
    if not key:
        sys.exit("Set LLM_PROVIDER to anthropic or openai_compatible in .env.")
    if not os.environ.get(key):
        sys.exit(f"{key} is not set. Add it to .env (git-ignored) or the environment.")


def main(paths):
    load_env()
    sys.path.insert(0, str(ROOT / "backend"))
    from fastapi.testclient import TestClient
    from app.config import settings
    from app.llm.client import model
    from app.main import app, limits

    usage = {"calls": 0, "input": 0, "output": 0, "stops": {}}
    if settings.provider == "anthropic":
        create = model.client.messages.create

        async def counted(**kwargs):
            response = await create(**kwargs)
            usage["calls"] += 1
            usage["input"] += response.usage.input_tokens
            usage["output"] += response.usage.output_tokens
            usage["stops"][response.stop_reason] = usage["stops"].get(response.stop_reason, 0) + 1
            return response

        model.client.messages.create = counted
    else:
        request = model._request

        async def counted(*args):
            usage["calls"] += 1
            try:
                result = await request(*args)
                usage["stops"]["ok"] = usage["stops"].get("ok", 0) + 1
                return result
            except Exception as error:  # status only; the client never puts the key or body in errors
                usage["stops"][str(error)] = usage["stops"].get(str(error), 0) + 1
                raise

        model._request = counted
    out = ROOT / "eval/hosted_results"
    out.mkdir(parents=True, exist_ok=True)
    print(f"provider={settings.provider_name} model={settings.model_name} scope={settings.explain_scope}")
    with TestClient(app) as client:
        for _ in range(60):
            if not client.get("/api/health").json()["warming"]:
                break
            time.sleep(1)
        if not client.get("/api/ready").status_code == 200:
            sys.exit(f"{settings.provider_name} is not ready with this key/model (see /api/ready). Check the key and model ID.")
        for path in map(Path, paths):
            limits.clear()
            before = dict(usage, stops=dict(usage["stops"]))
            start = time.time()
            sid = client.post("/api/analyze", files={"file": (path.name, path.read_bytes())},
                              data={"doc_type": "auto", "lang": os.getenv("CHECK_LANG", "en")}).json()["session_id"]
            client.get(f"/api/analyze/{sid}/stream")
            result = client.get(f"/api/analyze/{sid}").json()
            client.delete(f"/api/analyze/{sid}")
            took = time.time() - start
            flagged = [c for c in result["clauses"] if c["flags"]]
            explained = sum(c["ai_available"] for c in flagged)
            calls = usage["calls"] - before["calls"]
            tin, tout = usage["input"] - before["input"], usage["output"] - before["output"]
            cost = tin / 1e6 * PRICE_IN + tout / 1e6 * PRICE_OUT
            print(f"\n{path.name}: type={result['doc_info']['doc_type']} clauses={len(result['clauses'])} "
                  f"flagged={len(flagged)} explained={explained}/{len(flagged)} time={took:.1f}s")
            if settings.provider == "anthropic":
                print(f"  API calls={calls} tokens in/out={tin}/{tout} est. cost=${cost:.5f}")
            else:
                print(f"  API calls={calls}")
            (out / f"{path.stem}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nstop reasons: {usage['stops']}\nFull results: {out}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
