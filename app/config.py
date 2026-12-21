import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Data, models & static paths
DATA_DIR = BASE_DIR / "data"
COURSES_FILE = DATA_DIR / "courses.json"
INSTITUTE_INFO_FILE = DATA_DIR / "institute_info.json"
FAQS_FILE = DATA_DIR / "faqs.json"

MODELS_DIR = BASE_DIR / "models"
WEB_DIR = BASE_DIR / "web"
LOGS_DIR = BASE_DIR / "logs"
CHAT_LOG_FILE = LOGS_DIR / "chats.jsonl"

# Ollama server & model settings
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:9b")
OLLAMA_KEEP_ALIVE = os.getenv("OLLAMA_KEEP_ALIVE", "30m")
MODEL_NAME = OLLAMA_MODEL

# Optional local GGUF / Hugging Face fallback into models/
MODEL_REPO_ID = os.getenv("MODEL_REPO_ID", "unsloth/Qwen3.5-9B-GGUF")
MODEL_FILENAME = os.getenv("MODEL_FILENAME", "Qwen3.5-9B-Q4_K_M.gguf")

# Generation settings (tuned for 8GB+ VRAM GPU)
N_CTX = int(os.getenv("N_CTX", "16384"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.1"))
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "700"))
ENABLE_THINKING = os.getenv("ENABLE_THINKING", "false").strip().lower() == "true"
REQUEST_TIMEOUT_SECONDS = float(os.getenv("REQUEST_TIMEOUT_SECONDS", "180"))

# Agent & session limits
MAX_TOOL_ROUNDS = int(os.getenv("MAX_TOOL_ROUNDS", "3"))
MAX_HISTORY_TURNS = int(os.getenv("MAX_HISTORY_TURNS", "10"))
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "1800"))

# FastAPI server
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))
LOG_CHATS = os.getenv("LOG_CHATS", "true").strip().lower() == "true"
