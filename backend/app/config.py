"""Environment configuration.

Inference runs on a local/private endpoint by default. `LLM_PROVIDER=anthropic` (hosted Claude API) and
`LLM_PROVIDER=openai_compatible` (an allowlisted HTTPS API such as Groq or Hugging Face) are explicit opt-ins
that change the privacy model: flagged clause text leaves the server. Both turn on mandatory redaction and limit
what is sent to clauses the rules flagged.
"""

import os
import ipaddress
from urllib.parse import urlparse
from dataclasses import dataclass


@dataclass
class Settings:
    llm_base_url: str = os.getenv("LLM_BASE_URL", "http://127.0.0.1:11434")
    model: str = os.getenv("LLM_MODEL", "qwen2.5:3b-instruct")
    concurrency: int = max(1, int(os.getenv("LLM_CONCURRENCY", "2")))
    context: int = int(os.getenv("LLM_NUM_CTX", "4096"))
    threads: int = max(0, int(os.getenv("LLM_NUM_THREADS", "0")))
    timeout: float = float(os.getenv("LLM_TIMEOUT", "60"))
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
    provider: str = os.getenv("LLM_PROVIDER", "local").lower()
    # Read only when provider is "anthropic". The API key comes from ANTHROPIC_API_KEY via the SDK, never from code.
    anthropic_model: str = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
    anthropic_effort: str = os.getenv("ANTHROPIC_EFFORT", "low")
    # Read only when provider is "openai_compatible". The key comes from HOSTED_LLM_API_KEY (a host secret).
    hosted_url: str = os.getenv("HOSTED_LLM_URL", "https://api.groq.com/openai/v1")
    hosted_model: str = os.getenv("HOSTED_LLM_MODEL", "")
    hosted_name: str = os.getenv("HOSTED_LLM_NAME", "Groq")
    # Only these hosts may ever receive clause text; extend deliberately, never with a wildcard.
    hosted_allowed_hosts: tuple = tuple(
        h.strip().lower() for h in os.getenv("HOSTED_LLM_ALLOWED_HOSTS", "api.groq.com,router.huggingface.co").split(",")
        if h.strip()
    )
    # "json_schema" (strict structured output) or "json_object" for models that only support plain JSON mode.
    hosted_json_mode: str = os.getenv("HOSTED_LLM_JSON_MODE", "json_schema")
    # Sent only when set; reasoning models (e.g. gpt-oss) use far fewer tokens at "low".
    hosted_reasoning_effort: str = os.getenv("HOSTED_LLM_REASONING_EFFORT", "")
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

    @property
    def hosted(self) -> bool:
        return self.provider != "local"

    @property
    def model_name(self) -> str:
        return {"anthropic": self.anthropic_model, "openai_compatible": self.hosted_model}.get(self.provider, self.model)

    @property
    def provider_name(self) -> str:
        """Shown to users wherever the app says where text is sent."""
        return {"anthropic": "Anthropic's Claude API", "openai_compatible": self.hosted_name}.get(self.provider, "")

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
        if self.provider not in {"local", "anthropic", "openai_compatible"}:
            raise ValueError("LLM_PROVIDER must be local, anthropic or openai_compatible.")
        if self.provider == "openai_compatible":
            self._check_hosted_url()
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
        parsed = urlparse(self.llm_base_url)
        host = parsed.hostname or ""
        allowed = host in {"localhost", "ollama", "host.docker.internal", "llama"}
        try:
            address = ipaddress.ip_address(host)
            allowed = address.is_private or address.is_loopback
        except ValueError:
            pass
        if not allowed or parsed.scheme not in {"http", "https"} or parsed.username or parsed.password:
            raise ValueError("LLM_BASE_URL must be a local/private inference endpoint.")
        if self.jurisdiction not in {"india", "default"}:
            raise ValueError("Choose india or default jurisdiction.")


settings = Settings()
