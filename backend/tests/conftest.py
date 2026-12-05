import os
import tempfile
import pytest
from sse_starlette.sse import AppStatus

os.environ["LLM_ENABLED"] = "false"
# Chat quota counters go to a throwaway database, never the developer's var/ directory.
os.environ["CHAT_USAGE_DB"] = os.path.join(tempfile.mkdtemp(prefix="clauseloom-tests-"), "chat_usage.sqlite3")


@pytest.fixture(autouse=True)
def fresh_sse_loop():
    AppStatus.should_exit_event = None
    AppStatus.should_exit = False


@pytest.fixture(autouse=True)
def fresh_chat_quota():
    from app.main import usage

    usage.reset()
    yield
