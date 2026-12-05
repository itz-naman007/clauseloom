"""Environment configuration.

AI features run on the Groq API by default (`LLM_PROVIDER=groq`, an OpenAI-compatible HTTPS endpoint restricted
to an allowlisted host). `LLM_PROVIDER=anthropic` uses the Claude API instead. Either way clause text leaves the
server, so redaction is mandatory and only clauses the rules flagged are sent for explanations. API keys are read
from environment variables on the server only; they are never sent to the browser.
"""

import os
from pathlib import Path
from urllib.parse import urlparse
from dataclasses import dataclass


@dataclass
class Settings:
    concurrency: int = max(1, int(os.getenv("LLM_CONCURRENCY", "2")))
    timeout: float = float(os.getenv("LLM_TIMEOUT", "30"))
    max_upload: int = int(os.getenv("MAX_UPLOAD_MB", "10")) * 1024 * 1024
    max_pages: int = int(os.getenv("MAX_PAGES", "30"))
    max_chars: int = 150000
    # OCR limits. One page takes ~60 s at 0.1 CPU (Render free); raise the timeout and cap scanned pages there.
    ocr_timeout: int = int(os.getenv("OCR_TIMEOUT", "35"))
    ocr_max_side: int = int(os.getenv("OCR_MAX_SIDE", "2200"))
    ocr_max_pages: int = int(os.getenv("OCR_MAX_PAGES", os.getenv("MAX_PAGES", "30")))
    ttl: int = int(os.getenv("SESSION_TTL_MIN", "30")) * 60
    max_sessions: int = int(os.getenv("MAX_SESSIONS", "24"))
    max_memory: int = int(os.getenv("MAX_MEMORY_MB", "64")) * 1024 * 1024
    rate_limit: int = int(os.getenv("RATE_LIMIT", "10/hour").split("/")[0])
    jurisdiction: str = os.getenv("DEFAULT_JURISDICTION", "india")
    origins: tuple = tuple(os.getenv("ALLOWED_ORIGINS", "http://localhost:8080,http://localhost:5173").split(","))
    llm_enabled: bool = os.getenv("LLM_ENABLED", "true").lower() == "true"
    frame_ancestors: str = os.getenv("FRAME_ANCESTORS", "'none'")
    # "groq" (default) or "anthropic". "openai_compatible" is the older name for the Groq-style provider.
    provider: str = os.getenv("LLM_PROVIDER", "groq").lower()
    # Read only when provider is "anthropic". The API key comes from ANTHROPIC_API_KEY via the SDK, never from code.
    anthropic_model: str = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
    anthropic_effort: str = os.getenv("ANTHROPIC_EFFORT", "low")
    # Read only when provider is "groq". The key comes from GROQ_API_KEY (or HOSTED_LLM_API_KEY), a host secret.
    hosted_url: str = os.getenv("HOSTED_LLM_URL", "https://api.groq.com/openai/v1")
    # gpt-oss-120b: Groq's strongest free-tier chat model for reasoning, with streaming and strict JSON schema output.
    hosted_model: str = os.getenv("HOSTED_LLM_MODEL", "openai/gpt-oss-120b")
    hosted_name: str = os.getenv("HOSTED_LLM_NAME", "Groq")
    # Only these hosts may ever receive clause text; extend deliberately, never with a wildcard.
    hosted_allowed_hosts: tuple = tuple(
        h.strip().lower() for h in os.getenv("HOSTED_LLM_ALLOWED_HOSTS", "api.groq.com").split(",")
        if h.strip()
    )
    # "json_schema" (strict structured output) or "json_object" for models that only support plain JSON mode.
    hosted_json_mode: str = os.getenv("HOSTED_LLM_JSON_MODE", "json_schema")
    # Sent only when set; reasoning models (e.g. gpt-oss) use far fewer tokens at "low".
    hosted_reasoning_effort: str | None = os.getenv("HOSTED_LLM_REASONING_EFFORT")
    # Free tiers limit tokens per minute. Wait up to this long for the limit to reset before falling back to rules-only.
    hosted_max_wait: float = float(os.getenv("HOSTED_LLM_MAX_WAIT", "20"))
    # Pause before the per-minute token budget runs out, rather than after a 429.
    hosted_token_reserve: int = int(os.getenv("HOSTED_LLM_TOKEN_RESERVE", "1500"))
    # "flagged": only clauses with rule findings are sent for an AI explanation; "all": every clause.
    explain_scope: str = os.getenv("LLM_EXPLAIN_SCOPE", "")
    # "auto": explain eligible clauses during analysis. "on_demand": only when the user presses "Explain this clause",
    # so rule results are instant and paid or rate-limited quotas are spent only on clauses people want explained.
    explain_mode: str = os.getenv("LLM_EXPLAIN_MODE", "")
    # Per-IP cap on "Explain this clause" requests.
    explain_rate_limit: int = int(os.getenv("EXPLAIN_RATE_LIMIT", "60/hour").split("/")[0])
    force_redaction: bool = False
    # How to find the visitor's address for rate limits. "off": the direct peer (local, or a proxy you configure).
    # "rightmost_public": walk X-Forwarded-For from the right, skipping private proxy addresses, and use the first
    # public one. Proxies append to the right, so client-supplied (spoofable) entries further left are never reached.
    forwarded_for: str = os.getenv("FORWARDED_FOR_MODE", "off")
    # Site-wide cap on "Explain this clause" requests per 24 hours (0 = off). Keeps a free provider quota safe
    # even if visitor addresses cannot be told apart.
    explain_daily_limit: int = max(0, int(os.getenv("EXPLAIN_DAILY_LIMIT", "0")))
    # Contract assistant chat: per-IP questions per hour, answer length, and how many past exchanges are kept.
    chat_rate_limit: int = int(os.getenv("CHAT_RATE_LIMIT", "40/hour").split("/")[0])
    # Site-wide cap on assistant questions per 24 hours (0 = off), like EXPLAIN_DAILY_LIMIT.
    chat_daily_limit: int = max(0, int(os.getenv("CHAT_DAILY_LIMIT", "0")))
    chat_max_tokens: int = int(os.getenv("CHAT_MAX_TOKENS", "1200"))
    chat_history: int = 5
    # Per-user quota: CHAT_MESSAGE_LIMIT messages, then a CHAT_COOLDOWN_HOURS cooldown. Enforced on the server and
    # stored in SQLite (CHAT_USAGE_DB) so restarts do not reset it. CHAT_NETWORK_MESSAGE_LIMIT is the cap shared by
    # everyone behind one address; raise it only for audiences behind shared NAT, since it bounds cookie clearing.
    chat_message_limit: int = int(os.getenv("CHAT_MESSAGE_LIMIT") or "5")
    chat_cooldown_hours: float = float(os.getenv("CHAT_COOLDOWN_HOURS") or "5")
    # Empty values (as in a copied .env.example) mean "use the default".
    chat_network_limit: int = int(os.getenv("CHAT_NETWORK_MESSAGE_LIMIT") or "0")
    chat_usage_db: str = os.getenv("CHAT_USAGE_DB") or str(
        Path(__file__).resolve().parents[2] / "var" / "chat_usage.sqlite3"
    )
    # Optional; when empty a random secret is generated once and stored with the counters.
    chat_identity_secret: str = os.getenv("CHAT_IDENTITY_SECRET", "")
    # "auto": Secure cookies when the request arrived over HTTPS; "true" forces them (set this behind TLS proxies).
    cookie_secure: str = (os.getenv("COOKIE_SECURE") or "auto").lower()

    @property
    def hosted(self) -> bool:
        """Every supported provider is a hosted API; kept so callers can still ask."""
        return True

    @property
    def model_name(self) -> str:
        return self.anthropic_model if self.provider == "anthropic" else self.hosted_model

    @property
    def provider_name(self) -> str:
        """Shown to users wherever the app says where text is sent."""
        return "Anthropic's Claude API" if self.provider == "anthropic" else self.hosted_name

    def _check_hosted_url(self):
        parsed = urlparse(self.hosted_url)
        if (
            parsed.scheme != "https" or (parsed.hostname or "").lower() not in self.hosted_allowed_hosts
            or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.port not in (None, 443)
            or "*" in ",".join(self.hosted_allowed_hosts)
        ):
            raise ValueError("HOSTED_LLM_URL must be an https URL on a host listed in HOSTED_LLM_ALLOWED_HOSTS.")
        if not self.hosted_model:
            raise ValueError("Set HOSTED_LLM_MODEL to the provider's model ID.")
        if self.hosted_json_mode not in {"json_schema", "json_object"}:
            raise ValueError("HOSTED_LLM_JSON_MODE must be json_schema or json_object.")
        if self.hosted_reasoning_effort not in {"", "low", "medium", "high"}:
            raise ValueError("HOSTED_LLM_REASONING_EFFORT must be empty, low, medium or high.")
        if not 0 <= self.hosted_max_wait <= 60:
            raise ValueError("HOSTED_LLM_MAX_WAIT must be between 0 and 60 seconds.")
        if not self.hosted_name.strip() or len(self.hosted_name) > 60:
            raise ValueError("HOSTED_LLM_NAME must name the provider shown to users.")

    def __post_init__(self):
        if self.provider == "groq":
            self.provider = "openai_compatible"
        if self.provider not in {"anthropic", "openai_compatible"}:
            raise ValueError("LLM_PROVIDER must be groq or anthropic.")
        if self.hosted_reasoning_effort is None:
            # gpt-oss models think before answering; "low" keeps latency and free-tier token use down.
            self.hosted_reasoning_effort = "low" if "gpt-oss" in self.hosted_model else ""
        if self.provider == "openai_compatible":
            self._check_hosted_url()
        if not 100 <= self.chat_max_tokens <= 4000:
            raise ValueError("CHAT_MAX_TOKENS must be between 100 and 4000.")
        if not 1 <= self.chat_message_limit <= 100:
            raise ValueError("CHAT_MESSAGE_LIMIT must be between 1 and 100.")
        self.chat_network_limit = self.chat_network_limit or self.chat_message_limit
        if not self.chat_message_limit <= self.chat_network_limit <= 1000:
            raise ValueError("CHAT_NETWORK_MESSAGE_LIMIT must be at least CHAT_MESSAGE_LIMIT and at most 1000.")
        if not 0 < self.chat_cooldown_hours <= 168:
            raise ValueError("CHAT_COOLDOWN_HOURS must be more than 0 and at most 168.")
        if self.chat_identity_secret and len(self.chat_identity_secret) < 32:
            raise ValueError("CHAT_IDENTITY_SECRET must be at least 32 characters.")
        if self.cookie_secure not in {"auto", "true", "false"}:
            raise ValueError("COOKIE_SECURE must be auto, true or false.")
        if self.anthropic_effort not in {"low", "medium", "high"}:
            raise ValueError("ANTHROPIC_EFFORT must be low, medium or high.")
        self.explain_scope = self.explain_scope or ("flagged" if self.hosted else "all")
        if self.explain_scope not in {"flagged", "all"}:
            raise ValueError("LLM_EXPLAIN_SCOPE must be flagged or all.")
        if self.forwarded_for not in {"off", "rightmost_public"}:
            raise ValueError("FORWARDED_FOR_MODE must be off or rightmost_public.")
        self.explain_mode = self.explain_mode or ("on_demand" if self.hosted else "auto")
        if self.explain_mode not in {"auto", "on_demand"}:
            raise ValueError("LLM_EXPLAIN_MODE must be auto or on_demand.")
        # Redaction is mandatory when text leaves the server; it cannot be switched off for the hosted provider.
        self.force_redaction = self.hosted or os.getenv("FORCE_REDACTION", "false").lower() == "true"
        if any(character in self.frame_ancestors for character in "\r\n;"):
            raise ValueError("FRAME_ANCESTORS must contain exact HTTPS origins or 'none'.")
        ancestors = self.frame_ancestors.split()
        if not ancestors or ("'none'" in ancestors and len(ancestors) != 1):
            raise ValueError("FRAME_ANCESTORS must contain exact HTTPS origins or 'none'.")
        for ancestor in ancestors:
            if ancestor in {"'none'", "'self'"}:
                continue
            frame = urlparse(ancestor)
            if (
                frame.scheme != "https" or not frame.hostname or frame.path or frame.query or frame.fragment
                or frame.username or frame.password or "*" in ancestor or ";" in ancestor
                or "\r" in ancestor or "\n" in ancestor
            ):
                raise ValueError("FRAME_ANCESTORS must contain exact HTTPS origins or 'none'.")
        if self.jurisdiction not in {"india", "default"}:
            raise ValueError("Choose india or default jurisdiction.")


settings = Settings()
