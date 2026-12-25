import logging
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings read from the environment and from .env if there is one."""

    model_config = SettingsConfigDict(
        env_prefix="DEPTHMAP_", env_file=".env", extra="ignore", populate_by_name=True
    )

    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    openai_api_key: SecretStr | None = Field(default=None, validation_alias="OPENAI_API_KEY")
    voyage_api_key: SecretStr | None = Field(default=None, validation_alias="VOYAGE_API_KEY")
    provider: Literal["fake", "anthropic", "local"] | None = None
    # where the server of the local model listens
    local_url: str = "http://127.0.0.1:8080"
    # never picked from a key that happens to be set: a hosted service gets entry text, so
    # it has to be asked for by name
    # none looks earlier entries up by shared words; fake makes a crude vector, for tests
    embedding_provider: Literal["none", "local", "fake", "openai", "voyage"] = "none"
    # where scripts/get_model.py puts the files of the local model
    embedding_folder: Path = Path("models/all-MiniLM-L6-v2")
    # None means the service's default model
    embedding_model: str | None = None
    # None means claude-haiku-5-5 for anthropic and qwen3.5-4b for local
    model: str | None = None
    timeout: float = 60.0
    log_level: str = "INFO"
    db_path: str = "./depthmap.db"
    # a postgresql:// URL; when it is set, entries go to Postgres and db_path is not used
    database_url: SecretStr | None = None
    question_bank: Literal["v1", "v2"] = "v2"
    # None means on with a real model and off with the fake provider, whose classifier never
    # flags anything
    risk_classifier: bool | None = None
    # shown to a client whose entry was flagged; None means the wording in safe_response.json
    review_latency: str | None = None
    emergency_instructions: str | None = None
    # how many earlier entries the model sees, and how alike they must be; k = 0 turns it off
    retrieval_k: int = Field(default=3, ge=0)
    # None means 0.08 for shared words and 0.3 for vectors. eval/run_retrieval.py picked both,
    # the second one for the local model only, so for a hosted one it is a guess
    retrieval_threshold: float | None = None
    # the web addresses a browser may call the API from, comma separated; the default is the
    # Vite dev server
    cors_origins: str = "http://localhost:5173"
    # answers and questions the API takes in ten minutes, from one client address and from everyone
    rate_limit_client: int = 30
    rate_limit_total: int = 100
    # the header the host's proxy puts the visitor's address in; None means the address uvicorn
    # reports. Only name a header the proxy overwrites: a client can send any other itself
    client_ip_header: str | None = None
    # answers a day that may reach a paid service; None means 200 when one is in use and no
    # limit when everything runs offline. The checks of check_everyone do not count
    daily_model_answers: int | None = Field(default=None, ge=1)
    # when set, only accounts made with this code reach the provider above, and everyone else
    # gets the offline keyword program
    invite_code: SecretStr | None = None
    # with an invite code set, the provider above also reads everyone else's answers, for the
    # risk check and nothing more. The keyword program still writes their replies
    check_everyone: bool = False
    # dollars the Anthropic model may cost in one UTC month; None means no limit
    monthly_budget: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    # opens GET /admin/stats; without one the route answers 404
    admin_token: SecretStr | None = None

    @field_validator("log_level")
    @classmethod
    def known_log_level(cls, value: str) -> str:
        # logging only knows the upper-case names and would crash at startup on "info"
        level = value.upper()
        if level not in logging.getLevelNamesMapping():
            raise ValueError("unknown log level")
        return level

    @model_validator(mode="after")
    def default_provider(self):
        if self.provider is None:
            self.provider = "anthropic" if self.anthropic_api_key else "fake"
        if self.risk_classifier is None:
            self.risk_classifier = self.provider != "fake"
        if self.model is None:
            self.model = "qwen3.5-4b" if self.provider == "local" else "claude-haiku-5-5"
        if self.retrieval_threshold is None:
            self.retrieval_threshold = 0.08 if self.embedding_provider == "none" else 0.3
        paid = self.provider == "anthropic" or self.embedding_provider in ("openai", "voyage")
        if self.daily_model_answers is None and paid:
            self.daily_model_answers = 200
        return self

    def offline(self) -> "Settings":
        """The same settings with the keyword program, which costs nothing and has no limits."""
        return self.model_copy(
            update={
                "provider": "fake",
                "embedding_provider": "none",
                "risk_classifier": False,
                "daily_model_answers": None,
                "monthly_budget": None,
            }
        )
