import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Data & static paths
DATA_DIR = BASE_DIR / "data"
COURSES_FILE = DATA_DIR / "arabic_cleaned_data.json"
INSTITUTE_INFO_FILE = DATA_DIR / "institute_info.json"
FAQS_FILE = DATA_DIR / "faqs.json"

WEB_DIR = BASE_DIR / "web"
LOGS_DIR = BASE_DIR / "logs"
CHAT_LOG_FILE = LOGS_DIR / "chats.jsonl"

# Local LLM server (llama-server / Ollama / LM Studio — OpenAI-compatible)
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8080/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "local-no-key")
MODEL_NAME = os.getenv("MODEL_NAME", "Qwen3.5-4B-Q4_K_M")

# Generation settings (tuned for low-resource 4B models)
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.3"))
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "768"))
ENABLE_THINKING = os.getenv("ENABLE_THINKING", "false").strip().lower() == "true"
REQUEST_TIMEOUT_SECONDS = float(os.getenv("REQUEST_TIMEOUT_SECONDS", "120"))

# Agent & session limits (keeps context comfortably inside 4K-8K window)
MAX_TOOL_ROUNDS = int(os.getenv("MAX_TOOL_ROUNDS", "3"))
MAX_HISTORY_TURNS = int(os.getenv("MAX_HISTORY_TURNS", "5"))
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "1800"))

# FastAPI server
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))
LOG_CHATS = os.getenv("LOG_CHATS", "true").strip().lower() == "true"
