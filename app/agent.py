import json
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from huggingface_hub import hf_hub_download
from llama_cpp import Llama

from app.config import (
    CHAT_LOG_FILE,
    ENABLE_THINKING,
    LOG_CHATS,
    LOGS_DIR,
    MAX_HISTORY_TURNS,
    MAX_TOKENS,
    MAX_TOOL_ROUNDS,
    MODEL_FILENAME,
    MODEL_NAME,
    MODEL_REPO_ID,
    MODELS_DIR,
    N_CTX,
    N_GPU_LAYERS,
    N_THREADS,
    SESSION_TTL_SECONDS,
    TEMPERATURE,
)
from app.prompt import SYSTEM_PROMPT
from app.tools import TOOL_SCHEMAS, execute_tool

_THINK_TAG_RE = re.compile(r"<think>.*?</think>\s*", flags=re.DOTALL)
_TOOL_CALL_TAG_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", flags=re.DOTALL)

# In-memory session store: { session_id: { "updated_at": float, "history": [...] } }
_SESSIONS: Dict[str, Dict[str, Any]] = {}

# Singleton llama-cpp-python instance + lock for thread-safe inference
_llm: Optional[Llama] = None
_llm_lock = threading.Lock()


def ensure_model_downloaded() -> Path:
    """Ensure MODEL_FILENAME exists inside models/; download from Hugging Face if missing."""
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model_path = MODELS_DIR / MODEL_FILENAME

    if model_path.exists():
        print(f"[Model] Found local model: {model_path}")
        return model_path

    print(f"[Model] '{MODEL_FILENAME}' not found in {MODELS_DIR}.")
    print(f"[Model] Downloading from Hugging Face ({MODEL_REPO_ID})...")
    downloaded_path = hf_hub_download(
        repo_id=MODEL_REPO_ID,
        filename=MODEL_FILENAME,
        local_dir=str(MODELS_DIR),
    )
    print(f"[Model] Downloaded successfully to: {downloaded_path}")
    return Path(downloaded_path)


def get_llm() -> Llama:
    """Lazy-load (or return cached) Llama instance."""
    global _llm
    if _llm is None:
        with _llm_lock:
            if _llm is None:
                model_path = ensure_model_downloaded()
                print(
                    f"[Model] Loading {model_path.name} "
                    f"(n_ctx={N_CTX}, n_gpu_layers={N_GPU_LAYERS}, n_threads={N_THREADS})..."
                )
                _llm = Llama(
                    model_path=str(model_path),
                    n_ctx=N_CTX,
                    n_gpu_layers=N_GPU_LAYERS,
                    n_threads=N_THREADS,
                    verbose=False,
                )
                print("[Model] Ready.")
    return _llm


def is_model_loaded() -> bool:
    return _llm is not None


def _prune_expired_sessions() -> None:
    now = time.time()
    expired = [
        sid for sid, data in _SESSIONS.items()
        if now - data["updated_at"] > SESSION_TTL_SECONDS
    ]
    for sid in expired:
        _SESSIONS.pop(sid, None)


def _get_history(session_id: str) -> List[Dict[str, str]]:
    _prune_expired_sessions()
    entry = _SESSIONS.get(session_id)
    if not entry:
        return []
    entry["updated_at"] = time.time()
    return list(entry["history"])


def _save_turn(session_id: str, user_msg: str, assistant_reply: str) -> None:
    entry = _SESSIONS.setdefault(session_id, {"updated_at": time.time(), "history": []})
    entry["updated_at"] = time.time()
    entry["history"].append({"role": "user", "content": user_msg})
    entry["history"].append({"role": "assistant", "content": assistant_reply})
    max_msgs = MAX_HISTORY_TURNS * 2
    if len(entry["history"]) > max_msgs:
        entry["history"] = entry["history"][-max_msgs:]


def reset_session(session_id: str) -> None:
    _SESSIONS.pop(session_id, None)


def _clean_reply(text: Optional[str]) -> str:
    if not text:
        return ""
    text = _THINK_TAG_RE.sub("", text)
    text = _TOOL_CALL_TAG_RE.sub("", text)
    return text.strip()


def _extract_tool_calls(msg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract OpenAI-format tool_calls, with fallback for raw Qwen <tool_call> tags."""
    native_calls = msg.get("tool_calls") or []
    if native_calls:
        return native_calls

    content = msg.get("content") or ""
    parsed: List[Dict[str, Any]] = []
    for idx, match in enumerate(_TOOL_CALL_TAG_RE.finditer(content)):
        try:
            payload = json.loads(match.group(1))
            fn_name = payload.get("name")
            fn_args = payload.get("arguments", {})
            if fn_name:
                parsed.append(
                    {
                        "id": f"call_{idx}_{uuid.uuid4().hex[:8]}",
                        "type": "function",
                        "function": {
                            "name": fn_name,
                            "arguments": json.dumps(fn_args, ensure_ascii=False)
                            if isinstance(fn_args, dict)
                            else str(fn_args),
                        },
                    }
                )
        except json.JSONDecodeError:
            continue
    return parsed


def _log_chat(
    session_id: str,
    user_msg: str,
    reply: str,
    tools_used: List[str],
    latency_ms: int,
) -> None:
    if not LOG_CHATS:
        return
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "session_id": session_id,
            "model": MODEL_NAME,
            "user": user_msg,
            "assistant": reply,
            "tools_used": tools_used,
            "latency_ms": latency_ms,
        }
        with open(CHAT_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass


def chat(user_message: str, session_id: Optional[str] = None) -> Dict[str, Any]:
    start = time.perf_counter()
    sid = session_id or str(uuid.uuid4())
    user_message = user_message.strip()

    llm = get_llm()

    system_content = SYSTEM_PROMPT
    if not ENABLE_THINKING:
        system_content = f"{SYSTEM_PROMPT}\n/no_think"

    messages: List[Dict[str, Any]] = [{"role": "system", "content": system_content}]
    messages.extend(_get_history(sid))
    messages.append({"role": "user", "content": user_message})

    tools_used: List[str] = []
    final_reply = ""

    for _ in range(MAX_TOOL_ROUNDS + 1):
        with _llm_lock:
            response = llm.create_chat_completion(
                messages=messages,
                tools=TOOL_SCHEMAS,
                tool_choice="auto",
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS,
            )

        msg = response["choices"][0]["message"]
        tool_calls = _extract_tool_calls(msg)

        if not tool_calls:
            final_reply = _clean_reply(msg.get("content"))
            break

        messages.append(
            {
                "role": "assistant",
                "content": msg.get("content") or "",
                "tool_calls": tool_calls,
            }
        )

        for tc in tool_calls:
            fn = tc.get("function", {})
            fn_name = fn.get("name", "")
            tools_used.append(fn_name)

            raw_args = fn.get("arguments", "{}")
            if isinstance(raw_args, dict):
                args = raw_args
            else:
                try:
                    args = json.loads(raw_args or "{}")
                except json.JSONDecodeError:
                    args = {}

            tool_output = execute_tool(fn_name, args)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.get("id", f"call_{fn_name}"),
                    "name": fn_name,
                    "content": tool_output,
                }
            )

    if not final_reply:
        final_reply = (
            "عذراً، حدث خطأ مؤقت أثناء تجهيز الإجابة. "
            "يمكنك إعادة صياغة سؤالك أو التواصل مع مكتب الحجز على: 02 22601406 / 02 24040059."
        )

    _save_turn(sid, user_message, final_reply)
    latency_ms = int((time.perf_counter() - start) * 1000)
    _log_chat(sid, user_message, final_reply, tools_used, latency_ms)

    return {
        "reply": final_reply,
        "session_id": sid,
        "tools_used": tools_used,
        "latency_ms": latency_ms,
    }
