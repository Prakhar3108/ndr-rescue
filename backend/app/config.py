"""All settings come from environment variables (see .env.example)."""

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    app_secret: str = "dev-only-secret-change-me"
    database_url: str = "sqlite+aiosqlite:///./ndr.db"

    # TMS
    tms_base_url: str = "https://d2fx6o52qv8n2b.cloudfront.net"
    tms_api_key: str = ""  # the pilot tenant; eval conversations bring their own key
    tms_rate_per_minute: int = 30
    tms_background_per_minute: int = 18  # polling may never use more than this
    tms_timeout_s: float = 10.0
    tms_read_deadline_s: float = 65.0  # both long enough to sit out one full rate-limit window
    tms_write_deadline_s: float = 65.0
    tms_read_back_deadline_s: float = 8.0  # the customer is already waiting when we check a lost write

    # Test hooks for the automated evaluation
    eval_hooks_enabled: bool = False

    # LLM (optional: the agent works on local rules alone without a key)
    openai_api_key: str = ""
    openai_model: str = "gpt-6-luna"
    openai_reasoning_effort: str = "none"  # leave empty for models without reasoning
    llm_timeout_s: float = 8.0
    llm_input_usd_per_m: float = 0.10
    llm_output_usd_per_m: float = 0.50
    llm_daily_budget_inr: float = 5.0  # about 750 messages. Beyond it the rules carry on alone. 0 means no limit

    # Cost model, in rupees
    usd_inr: float = 90.0
    whatsapp_template_inr: float = 0.115  # utility template, India list price

    # Conversation timing
    poll_enabled: bool = True
    poll_interval_s: int = 300
    reminder_after_min: int = 60
    handoff_after_min: int = 60  # after the reminder
    outreach_max_age_h: int = 24  # do not cold-message very old failures automatically
    outreach_batch: int = 25
    arrival_check_after_h: int = 2  # after a booked slot is over, ask once whether the parcel came
    holdout_pct: int = 0  # share of fresh failures the assistant leaves to the desk, to measure what it really changes

    # Ops console
    ops_password: str = "rescue-demo"
    demo_mode: bool = False  # true shows the password on the login page: only for a public demo
    webhook_secret: str = ""
    keep_awake: bool = False  # for hosts that put a quiet service to sleep: visit our own address every ten minutes
    public_url: str = Field("", validation_alias=AliasChoices("public_url", "render_external_url"))  # where the TMS can reach us

    @property
    def sqlalchemy_url(self) -> str:
        """Hosts hand out postgres:// URLs; SQLAlchemy needs the async driver named."""
        url = self.database_url
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+asyncpg://" + url[len(prefix):]
        return url.replace("sslmode=require", "ssl=require").replace("&channel_binding=require", "")


@lru_cache
def get_settings() -> Settings:
    return Settings()
