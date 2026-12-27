"""Settings, read from the environment or a local .env file. Names start with SUBMITTAL_."""

import sys
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_CACHES = Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SUBMITTAL_", env_file=".env", extra="ignore")

    # provider:model/effort. Providers: anthropic, openai, claude-cli (a signed-in Claude Code, local use only)
    model_small: str = "anthropic:claude-haiku-5-5/low"
    model_mid: str = "anthropic:claude-sonnet-5-6/low"
    model_critic: str = "anthropic:claude-opus-5-6/low"

    max_parallel_calls: int = 6
    call_timeout_seconds: float = 180
    max_cost_per_review: float = 3.00  # dollars, at list price

    data_dir: Path = Path(".data")
    results_dir: Path = Path("results")  # scorecards shown on the evaluation screen
    web_dir: Path = Path("web/dist")
    cache_dir: Path = _CACHES / "submittal-review-agent"
    database_url: str = ""  # empty means an embedded Postgres in data_dir, for local work
    max_upload_mb: float = 80
    max_upload_pages: int = 2500
    read_drawings: bool = False  # look in the drawing set for schedules and notes. See the README for what it brought
    embeddings: bool = True  # search by meaning as well as by words. Downloads a 70 MB model on first use

    def use_claude_cli(self) -> "Settings":
        """The same models through a signed-in Claude Code instead of an API key."""
        swap = {n: getattr(self, n).replace("anthropic:", "claude-cli:", 1) for n in
                ("model_small", "model_mid", "model_critic")}  # fmt: skip
        return self.model_copy(update=swap)


@lru_cache
def settings() -> Settings:
    return Settings()
