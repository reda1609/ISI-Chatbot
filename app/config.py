import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Data, models & static paths
DATA_DIR = BASE_DIR / "data"
COURSES_FILE = DATA_DIR / "arabic_cleaned_data.json"
INSTITUTE_INFO_FILE = DATA_DIR / "institute_info.json"
FAQS_FILE = DATA_DIR / "faqs.json"

MODELS_DIR = BASE_DIR / "models"
WEB_DIR = BASE_DIR / "web"
LOGS_DIR = BASE_DIR / "logs"
CHAT_LOG_FILE = LOGS_DIR / "chats.jsonl"

# Model settings (auto-downloads from Hugging Face if missing from models/)
MODEL_REPO_ID = os.getenv("MODEL_REPO_ID", "unsloth/Qwen3.5-4B-GGUF")
MODEL_FILENAME = os.getenv("MODEL_FILENAME", "Qwen3.5-4B-Q4_K_M.gguf")
MODEL_NAME = MODEL_FILENAME

# llama-cpp-python runtime settings (tuned for 8GB RAM laptops)
N_CTX = int(os.getenv("N_CTX", "4096"))
N_GPU_LAYERS = int(os.getenv("N_GPU_LAYERS", "0"))  # 0 = CPU, -1 = all layers on GPU
N_THREADS = int(os.getenv("N_THREADS", "4"))

# Generation settings
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.3"))
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "768"))
ENABLE_THINKING = os.getenv("ENABLE_THINKING", "false").strip().lower() == "true"

# Agent & session limits
MAX_TOOL_ROUNDS = int(os.getenv("MAX_TOOL_ROUNDS", "3"))
MAX_HISTORY_TURNS = int(os.getenv("MAX_HISTORY_TURNS", "5"))
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "1800"))

# FastAPI server
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))
LOG_CHATS = os.getenv("LOG_CHATS", "true").strip().lower() == "true"
