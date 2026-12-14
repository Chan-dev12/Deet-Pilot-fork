"""Runtime settings (environment variables with the ``DSP_`` prefix; see ``.env.example``)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DSP_", env_file=".env", extra="ignore")

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'var' / 'datasheet_pilot.db').as_posix()}"
    storage_dir: Path = BACKEND_DIR / "var" / "storage"
    config_dir: Path = BACKEND_DIR / "config"
    datasets_dir: Path = REPO_DIR / "datasets" / "synthetic" / "v1"

    # Built frontend served by the API process on the same port (`npm run build` first). Skipped
    # when the folder has no index.html; `npm run dev` on :5173 keeps working either way.
    frontend_dist: Path = REPO_DIR / "frontend" / "dist"
    serve_frontend: bool = True

    # Uploads
    max_upload_mb: int = 50

    # Sessions
    session_hours: int = 12
    cookie_secure: bool = False  # set true behind HTTPS

    # Local LLM (Ollama). Empty model = AI extraction disabled (labelled no-AI fallback is used).
    llm_base_url: str = "http://127.0.0.1:11434"
    llm_model: str = ""
    llm_timeout_s: float = 120.0
    # Can only narrow the D24 local set (validated below; see app.llm.egress).
    llm_allowed_hosts: str = "localhost,127.0.0.1,host.docker.internal"

    # Jobs: run inline (synchronously) instead of in a background thread. Tests set this true.
    jobs_inline: bool = False

    @field_validator("llm_allowed_hosts")
    @classmethod
    def _only_local_llm_hosts(cls, value: str) -> str:
        # Imported here: app.llm imports this module (factory -> Settings).
        from app.llm.egress import non_local_hosts

        rejected = non_local_hosts(value.split(","))
        if rejected:
            raise ValueError(
                "DSP_LLM_ALLOWED_HOSTS may only list localhost, loopback IP addresses "
                "(127.0.0.0/8, ::1) or host.docker.internal (P8, D24); "
                f"not allowed: {', '.join(rejected)}. Reach a remote GPU through an SSH tunnel "
                "to localhost instead."
            )
        return value

    @property
    def allowed_llm_hosts(self) -> set[str]:
        return {
            h.strip().lower().strip("[]") for h in self.llm_allowed_hosts.split(",") if h.strip()
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
