"""Settings from .env, with .env.example filling any gap. Never prints or logs a value.

Shell variables win over both files (python-dotenv never overrides an existing variable).
"""
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / ".env.example")  # placeholders only; fills settings missing from .env

API_KEY_PLACEHOLDER = "your-key-here"


def _get(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is not set: copy .env.example to .env")
    return value


MODEL_BIG = _get("MODEL_BIG")
MODEL_DEV = _get("MODEL_DEV")
REASONING_EFFORT = _get("REASONING_EFFORT")
TEMPERATURE = float(_get("TEMPERATURE"))
SEED = int(_get("SEED"))
MAX_COMPLETION_TOKENS = int(_get("MAX_COMPLETION_TOKENS"))
PACE_SECONDS = float(_get("PACE_SECONDS"))
USD_INR = float(_get("USD_INR"))
AS_OF = datetime.fromisoformat(_get("AS_OF"))  # naive local time, like the sample data


def require_api_key() -> None:
    """Fail early, without echoing anything, if the key is missing or still the placeholder."""
    if os.getenv("GROQ_API_KEY", "").strip() in ("", API_KEY_PLACEHOLDER):
        raise RuntimeError("GROQ_API_KEY is missing or still the placeholder: "
                           "paste your real key into .env yourself, in your editor")
