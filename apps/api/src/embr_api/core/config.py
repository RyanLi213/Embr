"""Application settings, read from environment variables (and `.env` locally)."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EMBR_", env_file=".env", extra="ignore")

    app_name: str = "Embr API"
    environment: str = "local"
    version: str = "0.1.0"

    # Default matches the local database in docker-compose.yml. Never a real secret.
    database_url: str = "postgresql+asyncpg://embr:embr@localhost:5432/embr"

    # Web addresses allowed to call this API from a browser. Sign-in tokens
    # must also have been made for one of these sites.
    cors_origins: list[str] = ["http://localhost:3000"]

    # Our Clerk app's public address, which signs the sign-in tokens. Not a
    # secret. Without it, sign-in endpoints answer 503 "not set up".
    clerk_issuer: str | None = None

    # Voyage AI's key, for turning text into numbers (embeddings) for Ask Embr's
    # search. Secret: only in `.env` and Secret Manager. Hidden when settings are printed.
    voyage_api_key: SecretStr | None = None
    # Which Voyage model makes the numbers. Changing it means reloading the library
    embedding_model: str = "voyage-4"

    # Anthropic's key, for Ask Embr's safety check and answers. Secret, like Voyage's.
    # Without it the chat answers "isn't answering right now"
    anthropic_api_key: SecretStr | None = None
    # The Claude model for each step, one setting each so the benchmark can compare others
    check_model: str = "claude-haiku-5-5"
    answer_model: str = "claude-haiku-5-5"
    # "fake" swaps Claude and Voyage for canned replies (tests, and trying the chat for free
    # on your laptop). Never allowed online
    ai_mode: Literal["real", "fake"] = "real"
    # Questions each person may ask Ask Embr in any 24 hours
    daily_question_limit: int = 30
    # The daily news job stops itself once a run has cost this many US dollars
    news_run_cost_limit: float = 0.50
    # Sent to PubMed's search API as its contact email, so NCBI can warn before blocking;
    # blank means it isn't sent. Set in .env and terraform.tfvars, never in the repo
    ncbi_email: str = ""
    # The agent version of the daily job (step 3) runs after the fixed job only when "on"
    news_agent: Literal["on", "off"] = "off"

    # Langfuse, which shows how each chat went in numbers only (time, tokens, cost), never
    # what was said. Tracing is off unless both are set. The key is secret; the project's
    # ID is not
    langfuse_secret_key: SecretStr | None = None
    langfuse_project_id: str | None = None
    langfuse_otel_endpoint: str = "https://us.cloud.langfuse.com/api/public/otel/v1/traces"

    @model_validator(mode="after")
    def _never_fake_online(self) -> Self:
        if self.ai_mode == "fake" and self.environment == "production":
            raise ValueError("the fake AI can't be used in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
