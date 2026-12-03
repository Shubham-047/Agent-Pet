"""All settings for Agent Pet in one place."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "activity.db"
SUMMARY_DIR = DATA_DIR / "summaries"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
# "lite" models are the cheapest; a day summary is a small job, so they are plenty.
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
# Tried in order if GEMINI_MODEL is busy or unavailable (cheapest first).
GEMINI_FALLBACK_MODELS = ["gemini-3.1-flash-lite", "gemini-3.5-flash"]
SUMMARY_TIME = os.getenv("SUMMARY_TIME", "21:00").strip()  # "" disables the auto summary

# How often (seconds) the pet checks which window is in front.
POLL_SECONDS = 5
# No mouse/keyboard input for this long (seconds) = you're away.
IDLE_SECONDS = 300

# Apps whose window titles are never stored (only "[private]" is saved).
PRIVATE_APPS = {"keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe"}
# If a window title contains any of these words, the title is hidden as "[private]".
PRIVATE_KEYWORDS = ["bank", "password", "incognito", "inprivate", "private browsing"]


def has_api_key() -> bool:
    return bool(GEMINI_API_KEY) and GEMINI_API_KEY != "your-gemini-api-key-here"
