import logging
import re
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings read from the environment and from .env if there is one."""

    model_config = SettingsConfigDict(
        env_prefix="DEPTHMAP_",
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
        # an error at the start goes to the host's log, and it would quote the keys and passwords
        hide_input_in_errors=True,
    )

    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    # auto is anthropic when there is a key and the offline keyword program (fake) when not
    provider: Literal["auto", "fake", "anthropic", "local"] = "auto"
    # where the server of the local model listens
    local_url: str = "http://127.0.0.1:8080"
    # local is a small sentence model on this machine; fake makes a crude vector, for tests
    embedding_provider: Literal["none", "local", "fake"] = "none"
    # where scripts/get_model.py puts the files of the local model
    embedding_folder: Path = Path("models/all-MiniLM-L6-v2")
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
    # eval/run_retrieval.py picked it for the local model, so for another one it is a guess
    retrieval_threshold: float = 0.3
    # the web addresses a browser may call the API from, comma separated; the default is the
    # Vite dev server
    cors_origins: str = "http://localhost:5173"
    # answers and questions the API takes in ten minutes, from one client address and from everyone
    rate_limit_client: int = 30
    rate_limit_total: int = 100
    # of the model answers in a day (daily_model_answers), how many one client address can use
    rate_limit_client_day: int = 50
    # the header the host's proxy puts the visitor's address in; None means the address uvicorn
    # reports. Only name a header the proxy overwrites: a client can send any other itself
    client_ip_header: str | None = None
    # answers a day that may reach a paid service; None means 200 when one is in use and no
    # limit when everything runs offline. The checks of check_everyone do not count
    daily_model_answers: int | None = Field(default=None, ge=1)
    # when set, only people who give this code reach the provider above, and everyone else gets
    # the offline keyword program
    invite_code: SecretStr | None = None
    # with an invite code set, the provider above also reads everyone else's answers, for the
    # risk check and nothing more. The keyword program still writes their replies
    check_everyone: bool = False
    # Sign in with Google: all three, or the routes for it are not there
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    # scrambles Google's number for a person before it is stored. With another key nobody who signs
    # in with Google finds their account again, so it never changes
    google_id_key: SecretStr | None = None
    # dollars the Anthropic model may cost in one UTC month; None means no limit
    monthly_budget: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    # opens GET /admin/stats; without one the route answers 404
    admin_token: SecretStr | None = None
    # lets a therapist invite real people. Off while the limits in README.md stand. The made-up
    # people of the demo share either way
    sharing: bool = False

    @property
    def page(self) -> str:
        """The web address of the page, which is the first one in cors_origins."""
        return self.cors_origins.split(",")[0].strip()

    @field_validator("log_level")
    @classmethod
    def known_log_level(cls, value: str) -> str:
        # logging only knows the upper-case names and would crash at startup on "info"
        level = value.upper()
        if level not in logging.getLevelNamesMapping():
            raise ValueError("unknown log level")
        return level

    @model_validator(mode="after")
    def all_of_google_or_nothing(self):
        # the id key may be there alone: Render makes it before there is a client
        id_key = self.google_id_key.get_secret_value().strip() if self.google_id_key else ""
        if bool(self.google_client_id) != bool(self.google_client_secret) or (
            self.google_client_id and len(id_key) < 32
        ):
            raise ValueError(
                "DEPTHMAP_GOOGLE_CLIENT_ID needs DEPTHMAP_GOOGLE_CLIENT_SECRET, and "
                "DEPTHMAP_GOOGLE_ID_KEY with 32 or more characters"
            )
        # Google sends a code there, and takes no other address without https
        if self.google_client_id and not re.fullmatch(
            r"https://[^/*]+|http://(localhost|127\.0\.0\.1)(:\d+)?", self.page
        ):
            raise ValueError(
                "DEPTHMAP_GOOGLE_CLIENT_ID needs the address of the page first in "
                "DEPTHMAP_CORS_ORIGINS, with https and no / at the end"
            )
        return self

    @model_validator(mode="after")
    def default_provider(self):
        if self.provider == "auto":
            self.provider = "anthropic" if self.anthropic_api_key else "fake"
        if self.risk_classifier is None:
            self.risk_classifier = self.provider != "fake"
        if self.model is None:
            self.model = "qwen3.5-4b" if self.provider == "local" else "claude-haiku-5-5"
        if self.daily_model_answers is None and self.provider == "anthropic":
            self.daily_model_answers = 200
        return self

    def for_the_example(self) -> "Settings":
        """The same model for a visitor's answers as a made-up person, with half of what it may
        use in a day and a month. The other half stays for everyone else."""
        answers, dollars = self.daily_model_answers, self.monthly_budget
        return self.model_copy(
            update={
                "embedding_provider": "none",
                "daily_model_answers": answers and max(1, answers // 2),
                "monthly_budget": dollars and dollars / 2,
            }
        )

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
