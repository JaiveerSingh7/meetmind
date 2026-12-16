import os
from pathlib import Path

from dotenv import load_dotenv


os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")


def gemini_api_key() -> str:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise ValueError("Set GEMINI_API_KEY in the project's .env file.")
    return key


def meeting_llm():
    from crewai import LLM

    return LLM(
        model=f"gemini/{GEMINI_MODEL}",
        api_key=gemini_api_key(),
        temperature=0,
        timeout=90,
    )
