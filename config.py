"""Application configuration for the Miro workflow generator."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values, load_dotenv


BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = Path(r"D:\miro flow.env")


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from environment variables."""

    base_dir: Path
    input_docx: Path
    images_dir: Path
    output_dir: Path
    workflow_json: Path
    board_name: str
    miro_token: str
    openai_api_key: str
    public_base_url: str
    miro_api_base_url: str = "https://api.miro.com/v2"
    request_timeout_seconds: int = 30


def normalize_env_value(value: object) -> str:
    """Normalize dotenv values without exposing secrets."""

    if value is None:
        return ""
    normalized = str(value).strip().strip("\"'").strip()
    return normalized.lstrip("\ufeff")


def is_placeholder(value: str) -> bool:
    """Return True when an environment value is a documented placeholder."""

    normalized = normalize_env_value(value).upper()
    return normalized in {"YOUR_MIRO_TOKEN", "YOUR_OPENAI_API_KEY", "YOUR_TOKEN", "TOKEN"} or normalized.startswith("YOUR_")


def is_probably_wrong_miro_token(value: str) -> bool:
    """Return True when MIRO_TOKEN contains a known non-Miro token format."""

    normalized = normalize_env_value(value)
    if normalized.lower().startswith("bearer "):
        normalized = normalized[7:].strip()
    return normalized.startswith(("sk-", "sk_proj_", "sk-proj-"))


def load_settings() -> Settings:
    """Load configuration from the project root .env, D:\\miro flow.env, and process environment."""

    load_dotenv(BASE_DIR / ".env", override=False)
    load_dotenv(ENV_PATH, override=False)
    root_values = {key: value for key, value in dotenv_values(BASE_DIR / ".env").items() if value is not None}
    external_values = {key: value for key, value in dotenv_values(ENV_PATH).items() if value is not None}

    def value(name: str, default: str = "") -> str:
        for candidate in (
            external_values.get(name),
            root_values.get(name),
            os.getenv(name),
            default,
        ):
            normalized = normalize_env_value(candidate)
            if normalized and not is_placeholder(normalized):
                return normalized
        return normalize_env_value(default)

    return Settings(
        base_dir=BASE_DIR,
        input_docx=BASE_DIR / "input" / "HowTo_Documentation.docx",
        images_dir=BASE_DIR / "images",
        output_dir=BASE_DIR / "output",
        workflow_json=BASE_DIR / "output" / "workflow.json",
        board_name=value("MIRO_BOARD_NAME", "QuickBooks Payment Workflow"),
        miro_token=value("MIRO_TOKEN"),
        openai_api_key=value("OPENAI_API_KEY"),
        public_base_url=value("PUBLIC_IMAGE_BASE_URL").rstrip("/"),
    )


settings = load_settings()


def update_env_value(key: str, value: str) -> None:
    """Create or update a key in D:\\miro flow.env."""

    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    updated = False
    next_lines: list[str] = []

    for line in lines:
        if line.strip().startswith(f"{key}="):
            next_lines.append(f"{key}={value}")
            updated = True
        else:
            next_lines.append(line)

    if not updated:
        next_lines.append(f"{key}={value}")

    ENV_PATH.write_text("\n".join(next_lines).rstrip() + "\n", encoding="utf-8")
