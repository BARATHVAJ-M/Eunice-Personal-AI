"""Unified Configuration & Secret Manager for EUNICE."""
import logging
import os
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse
import yaml
from pydantic import BaseModel, Field

_cfg_log = logging.getLogger("EUNICE.config")


class DatabaseSettings(BaseModel):
    url: str = "sqlite:///storage/eunice.db"


class ServerSettings(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: List[str] = ["http://localhost:8000", "http://127.0.0.1:8000"]


class ModelSettings(BaseModel):
    default_model: str = "qwen3.5:4b"
    router_model: str = "qwen3.5:4b"
    reasoning_model: str = "qwen3.5:4b"
    embedding_model: str = "nomic-embed-text"
    context_window: int = 8192
    planning_context_window: int = 4096
    planning_max_tokens: int = 512
    think_and_flush: bool = False
    keep_alive: str = "15m"
    chat_thinking: bool = False
    task_planning_thinking: bool = False
    request_timeout_seconds: int = 180


class MemorySettings(BaseModel):
    short_term_ttl_days: int = 30
    short_term_max_messages: int = 50
    long_term_recall_limit: int = 3
    min_relevance_score: float = 0.35


class SafetySettings(BaseModel):
    strict_mode: bool = True
    auto_approve_safe_reads: bool = True
    max_terminal_timeout: int = 30
    max_continuous_seconds: int = 300
    default_poll_interval_seconds: int = 4
    max_continuous_iterations: int = 20
    max_lease_seconds: int = 300


class SchedulerSettings(BaseModel):
    enabled: bool = True
    poll_interval_seconds: int = 5
    max_catchup_seconds: int = 86400


class FeatureSettings(BaseModel):
    enable_os: bool = True
    enable_desktop: bool = True
    enable_web_search: bool = True
    enable_browser: bool = True
    enable_voice: bool = True
    enable_gmail: bool = True
    enable_gmail_mcp: bool = True
    enable_canva_mcp: bool = False


class PathSettings(BaseModel):
    database_file: str = "storage/eunice.db"
    secrets_dir: str = "storage/secrets"
    logs_file: str = "storage/eunice.log"


class VoiceSettings(BaseModel):
    tts_voice: str = "af_heart"
    tts_speed: float = 1.0
    kokoro_model_path: str = "storage/models/kokoro/kokoro-v1.0.onnx"
    kokoro_voices_path: str = "storage/models/kokoro/voices-v1.0.bin"


class SecretSettings(BaseModel):
    ollama_base_url: str = "http://127.0.0.1:11434"
    gmail_user: Optional[str] = None
    gmail_app_password: Optional[str] = None
    gmail_credentials_path: Optional[str] = None
    gmail_token_path: Optional[str] = None
    gmail_mcp_token_path: Optional[str] = None
    gmail_redirect_uri: str = "http://127.0.0.1:8000/api/mcp/gmail/callback"
    canva_client_id: Optional[str] = None
    canva_client_secret: Optional[str] = None
    canva_redirect_uri: str = "http://127.0.0.1:8000/api/mcp/canva/callback"
    canva_token_path: Optional[str] = None
    canva_mcp_url: str = "https://api.canva.com/connect/v1/mcp"
    search_api_key: Optional[str] = None
    secret_key: str = "eunice_default_secret_key"


class Settings(BaseModel):
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    server: ServerSettings = Field(default_factory=ServerSettings)
    models: ModelSettings = Field(default_factory=ModelSettings)
    memory: MemorySettings = Field(default_factory=MemorySettings)
    safety: SafetySettings = Field(default_factory=SafetySettings)
    scheduler: SchedulerSettings = Field(default_factory=SchedulerSettings)
    features: FeatureSettings = Field(default_factory=FeatureSettings)
    paths: PathSettings = Field(default_factory=PathSettings)
    voice: VoiceSettings = Field(default_factory=VoiceSettings)
    secrets: SecretSettings = Field(default_factory=SecretSettings)

    @staticmethod
    def _extract_db_secrets(db_url: Optional[str]) -> List[str]:
        if not db_url:
            return []
        secrets: List[str] = []
        try:
            parsed = urlparse(db_url)
            if parsed.password:
                secrets.append(parsed.password)
        except Exception:
            pass
        return secrets

    def mask_secret(self, text: str) -> str:
        """Sanitizes text by redacting sensitive passwords, DB credentials, and keys."""
        if not text:
            return text
        sanitized = text
        candidates = [
            self.secrets.gmail_app_password,
            self.secrets.canva_client_secret,
            self.secrets.search_api_key,
            self.secrets.secret_key,
            *self._extract_db_secrets(self.database.url),
        ]
        for secret_val in candidates:
            if secret_val and len(secret_val.strip()) > 3:
                sanitized = sanitized.replace(secret_val, "***REDACTED***")
        return sanitized


def _strip_matching_quotes(value: str) -> str:
    val = value.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1]
    if " #" in val:
        val = val.split(" #", 1)[0].rstrip()
    return val


def _load_env_file(filepath: str) -> Dict[str, str]:
    """Parses a simple .env file into a key-value dictionary."""
    env_vars: Dict[str, str] = {}
    if not os.path.exists(filepath):
        return env_vars
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env_vars[k.strip()] = _strip_matching_quotes(v)
    return env_vars


def _yaml_section(yaml_data: Dict[str, Any], key: str) -> Dict[str, Any]:
    raw = yaml_data.get(key)
    return dict(raw) if isinstance(raw, dict) else {}


def load_settings() -> Settings:
    """Loads and merges settings.yaml with secrets from .env."""
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    root_dir = os.path.abspath(os.path.join(base_dir, ".."))

    # 1. Load settings.yaml
    yaml_path = os.path.join(os.path.dirname(__file__), "settings.yaml")
    yaml_data: Dict[str, Any] = {}
    if os.path.exists(yaml_path):
        with open(yaml_path, "r", encoding="utf-8") as f:
            yaml_data = yaml.safe_load(f) or {}

    # Load .env (merge root first, then eunice/ so local .env wins cleanly)
    env_data: Dict[str, str] = {}
    for candidate in [os.path.join(root_dir, ".env"), os.path.join(base_dir, ".env")]:
        if os.path.exists(candidate):
            env_data.update(_load_env_file(candidate))

    def get_val(key: str, default: Any = None) -> Any:
        val = os.environ.get(key)
        if val is not None and val != "":
            return val
        env_val = env_data.get(key)
        if env_val is not None and env_val != "":
            return env_val
        return default

    def get_bool(key: str, default: bool) -> bool:
        raw = get_val(key)
        if raw is None:
            return default
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() in ("1", "true", "yes", "on")

    def get_int(key: str, default: int) -> int:
        raw = get_val(key)
        if raw is None:
            return default
        try:
            return int(raw)
        except (TypeError, ValueError):
            _cfg_log.warning(f"Invalid integer for '{key}' ({raw!r}); using default {default}.")
            return default

    def get_float(key: str, default: float) -> float:
        raw = get_val(key)
        if raw is None:
            return default
        try:
            return float(raw)
        except (TypeError, ValueError):
            _cfg_log.warning(f"Invalid float for '{key}' ({raw!r}); using default {default}.")
            return default

    def get_list(key: str, default: List[str]) -> List[str]:
        raw = get_val(key)
        if raw is None:
            return default
        if isinstance(raw, list):
            return raw
        items = [part.strip() for part in str(raw).split(",") if part.strip()]
        return items or default

    paths_cfg = _yaml_section(yaml_data, "paths")
    paths = PathSettings(
        database_file=get_val("EUNICE_DB_FILE", paths_cfg.get("database_file", "storage/eunice.db")),
        secrets_dir=get_val("EUNICE_SECRETS_DIR", paths_cfg.get("secrets_dir", "storage/secrets")),
        logs_file=get_val("EUNICE_LOGS_FILE", paths_cfg.get("logs_file", "storage/eunice.log")),
    )
    default_secrets_dir = os.path.join(base_dir, paths.secrets_dir)

    server_cfg = _yaml_section(yaml_data, "server")
    server = ServerSettings(
        host=get_val("EUNICE_HOST", server_cfg.get("host", "127.0.0.1")),
        port=get_int("EUNICE_PORT", int(server_cfg.get("port", 8000))),
        cors_origins=get_list("EUNICE_CORS_ORIGINS", list(server_cfg.get("cors_origins", ["http://localhost:8000", "http://127.0.0.1:8000"]))),
    )

    models_cfg = _yaml_section(yaml_data, "models")
    models = ModelSettings(
        default_model=get_val("OLLAMA_DEFAULT_MODEL", models_cfg.get("default_model", "qwen3.5:4b")),
        router_model=get_val("OLLAMA_ROUTER_MODEL", models_cfg.get("router_model", "qwen3.5:4b")),
        reasoning_model=get_val("OLLAMA_REASONING_MODEL", models_cfg.get("reasoning_model", "qwen3.5:4b")),
        embedding_model=get_val("OLLAMA_EMBEDDING_MODEL", models_cfg.get("embedding_model", "nomic-embed-text")),
        context_window=get_int("OLLAMA_CONTEXT_WINDOW", int(models_cfg.get("context_window", 8192))),
        planning_context_window=get_int("OLLAMA_PLANNING_CONTEXT_WINDOW", int(models_cfg.get("planning_context_window", 4096))),
        planning_max_tokens=get_int("OLLAMA_PLANNING_MAX_TOKENS", int(models_cfg.get("planning_max_tokens", 512))),
        think_and_flush=get_bool("OLLAMA_THINK_AND_FLUSH", bool(models_cfg.get("think_and_flush", False))),
        keep_alive=str(get_val("OLLAMA_KEEP_ALIVE", models_cfg.get("keep_alive", "15m"))),
        chat_thinking=get_bool("OLLAMA_CHAT_THINKING", bool(models_cfg.get("chat_thinking", False))),
        task_planning_thinking=get_bool("OLLAMA_TASK_PLANNING_THINKING", bool(models_cfg.get("task_planning_thinking", False))),
        request_timeout_seconds=get_int("OLLAMA_REQUEST_TIMEOUT", int(models_cfg.get("request_timeout_seconds", 180))),
    )

    memory_cfg = _yaml_section(yaml_data, "memory")
    memory = MemorySettings(
        short_term_ttl_days=get_int("MEMORY_SHORT_TERM_TTL_DAYS", int(memory_cfg.get("short_term_ttl_days", 30))),
        short_term_max_messages=get_int("MEMORY_SHORT_TERM_MAX_MESSAGES", int(memory_cfg.get("short_term_max_messages", 50))),
        long_term_recall_limit=get_int("MEMORY_LONG_TERM_RECALL_LIMIT", int(memory_cfg.get("long_term_recall_limit", 3))),
        min_relevance_score=get_float("MEMORY_MIN_RELEVANCE_SCORE", float(memory_cfg.get("min_relevance_score", 0.35))),
    )

    safety_cfg = _yaml_section(yaml_data, "safety")
    safety = SafetySettings(
        strict_mode=get_bool("EUNICE_STRICT_MODE", bool(safety_cfg.get("strict_mode", True))),
        auto_approve_safe_reads=get_bool("EUNICE_AUTO_APPROVE_READS", bool(safety_cfg.get("auto_approve_safe_reads", True))),
        max_terminal_timeout=get_int("EUNICE_MAX_TERMINAL_TIMEOUT", int(safety_cfg.get("max_terminal_timeout", 30))),
        max_continuous_seconds=max(10, get_int("EUNICE_MAX_CONTINUOUS_SECONDS", int(safety_cfg.get("max_continuous_seconds", 300)))),
        default_poll_interval_seconds=max(1, get_int("EUNICE_POLL_INTERVAL_SECONDS", int(safety_cfg.get("default_poll_interval_seconds", 4)))),
        max_continuous_iterations=max(1, get_int("EUNICE_MAX_CONTINUOUS_ITERATIONS", int(safety_cfg.get("max_continuous_iterations", 20)))),
        max_lease_seconds=max(10, get_int("EUNICE_MAX_LEASE_SECONDS", int(safety_cfg.get("max_lease_seconds", 300)))),
    )

    sched_cfg = _yaml_section(yaml_data, "scheduler")
    scheduler = SchedulerSettings(
        enabled=get_bool("SCHEDULER_ENABLED", bool(sched_cfg.get("enabled", True))),
        poll_interval_seconds=max(1, get_int("SCHEDULER_POLL_SECONDS", int(sched_cfg.get("poll_interval_seconds", 5)))),
        max_catchup_seconds=max(60, get_int("SCHEDULER_MAX_CATCHUP_SECONDS", int(sched_cfg.get("max_catchup_seconds", 86400)))),
    )

    features_cfg = _yaml_section(yaml_data, "features")
    features = FeatureSettings(
        enable_os=get_bool("EUNICE_ENABLE_OS", bool(features_cfg.get("enable_os", True))),
        enable_desktop=get_bool("EUNICE_ENABLE_DESKTOP", bool(features_cfg.get("enable_desktop", True))),
        enable_web_search=get_bool("EUNICE_ENABLE_WEB_SEARCH", bool(features_cfg.get("enable_web_search", True))),
        enable_browser=get_bool("EUNICE_ENABLE_BROWSER", bool(features_cfg.get("enable_browser", True))),
        enable_voice=get_bool("EUNICE_ENABLE_VOICE", bool(features_cfg.get("enable_voice", True))),
        enable_gmail=get_bool("EUNICE_ENABLE_GMAIL", bool(features_cfg.get("enable_gmail", True))),
        enable_gmail_mcp=get_bool("EUNICE_ENABLE_GMAIL_MCP", bool(features_cfg.get("enable_gmail_mcp", True))),
        enable_canva_mcp=get_bool("EUNICE_ENABLE_CANVA_MCP", bool(features_cfg.get("enable_canva_mcp", False))),
    )

    db_cfg = _yaml_section(yaml_data, "database")
    default_sqlite_url = f"sqlite:///{paths.database_file.replace(os.sep, '/')}"
    database = DatabaseSettings(
        url=get_val("DATABASE_URL", db_cfg.get("url", default_sqlite_url)),
    )

    voice_cfg = _yaml_section(yaml_data, "voice")
    voice = VoiceSettings(
        tts_voice=str(get_val("EUNICE_TTS_VOICE", voice_cfg.get("tts_voice", "af_heart"))).strip() or "af_heart",
        tts_speed=max(0.75, min(1.35, get_float("EUNICE_TTS_SPEED", float(voice_cfg.get("tts_speed", 1.0))))),
        kokoro_model_path=str(
            get_val(
                "EUNICE_KOKORO_MODEL_PATH",
                voice_cfg.get("kokoro_model_path", "storage/models/kokoro/kokoro-v1.0.onnx"),
            )
        ).strip(),
        kokoro_voices_path=str(
            get_val(
                "EUNICE_KOKORO_VOICES_PATH",
                voice_cfg.get("kokoro_voices_path", "storage/models/kokoro/voices-v1.0.bin"),
            )
        ).strip(),
    )

    secrets = SecretSettings(
        ollama_base_url=get_val("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        gmail_user=get_val("GMAIL_USER") or None,
        gmail_app_password=get_val("GMAIL_APP_PASSWORD") or None,
        gmail_credentials_path=get_val("GMAIL_CREDENTIALS_PATH") or os.path.join(default_secrets_dir, "gmail_credentials.json"),
        gmail_token_path=get_val("GMAIL_TOKEN_PATH") or os.path.join(default_secrets_dir, "gmail_token.json"),
        gmail_mcp_token_path=get_val("GMAIL_MCP_TOKEN_PATH") or os.path.join(default_secrets_dir, "gmail_mcp_credentials.json"),
        gmail_redirect_uri=get_val("GMAIL_REDIRECT_URI", "http://127.0.0.1:8000/api/mcp/gmail/callback"),
        canva_client_id=get_val("CANVA_CLIENT_ID") or None,
        canva_client_secret=get_val("CANVA_CLIENT_SECRET") or None,
        canva_redirect_uri=get_val("CANVA_REDIRECT_URI", "http://127.0.0.1:8000/api/mcp/canva/callback"),
        canva_token_path=get_val("CANVA_TOKEN_PATH") or os.path.join(default_secrets_dir, "canva_token.json"),
        canva_mcp_url=get_val("CANVA_MCP_URL", "https://api.canva.com/connect/v1/mcp"),
        search_api_key=get_val("SEARCH_API_KEY") or None,
        secret_key=get_val("EUNICE_SECRET_KEY", "eunice_default_secret_key"),
    )

    return Settings(
        database=database,
        server=server,
        models=models,
        memory=memory,
        safety=safety,
        scheduler=scheduler,
        features=features,
        paths=paths,
        voice=voice,
        secrets=secrets,
    )


# Global settings singleton
settings = load_settings()
