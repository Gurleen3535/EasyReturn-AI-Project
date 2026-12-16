# This file manages application configuration, model settings, and environment variables.
import os
from pathlib import Path

from dotenv import load_dotenv

# Project root = the folder that contains "src"
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Load the .env file so os.getenv() can read it
load_dotenv(PROJECT_ROOT / ".env")

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma3:4b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

# SQLite database file (created by src/init_db.py)
DB_PATH = PROJECT_ROOT / "data" / "easyreturn.db"

# Maximum LangGraph steps (teacher requirement: recursion_limit=6)
RECURSION_LIMIT = 6


def get_llm():
    """Create the local Ollama chat model (4B parameters, 8192 context)."""
    from langchain_ollama import ChatOllama

    return ChatOllama(
        model=OLLAMA_MODEL,
        base_url=OLLAMA_BASE_URL,
        num_ctx=8192,
        temperature=0,  # 0 = most predictable answers
    )


def langfuse_enabled():
    """True only if both Langfuse keys are present in .env."""
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY")) and bool(os.getenv("LANGFUSE_SECRET_KEY"))


def get_langfuse_handler():
    """Create the Langfuse CallbackHandler that records LangGraph/tool/LLM steps."""
    from langfuse.langchain import CallbackHandler

    return CallbackHandler()
