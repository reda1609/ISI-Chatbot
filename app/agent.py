import json
import re
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from huggingface_hub import hf_hub_download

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
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    REQUEST_TIMEOUT_SECONDS,
    SESSION_TTL_SECONDS,
    TEMPERATURE,
)
from app.prompt import SYSTEM_PROMPT
from app.tools import TOOL_SCHEMAS, execute_tool

_THINK_TAG_RE = re.compile(r"<think>.*?</think>\s*", flags=re.DOTALL)
_TOOL_CALL_TAG_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", flags=re.DOTALL)

# In-memory session store: { session_id: { "updated_at": float, "history": [...] } }
_SESSIONS: Dict[str, Dict[str, Any]] = {}
_model_ready = False


def _ollama_has_model(model_name: str) -> bool:
    resp = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5.0)
    resp.raise_for_status()
    models = resp.json().get("models", [])
    target = model_name.lower()
    for m in models:
        name = (m.get("name") or "").lower()
        if name == target or name == f"{target}:latest" or name.split(":")[0] == target:
            return True
    return False


def ensure_model_ready() -> None:
    """Ensure Ollama is reachable and OLLAMA_MODEL is available (imports local GGUF or pulls)."""
    global _model_ready
    if _model_ready:
        return

    try:
        if _ollama_has_model(OLLAMA_MODEL):
            print(f"[Ollama] Model '{OLLAMA_MODEL}' is ready.")
            _model_ready = True
            return
    except Exception as exc:
        raise RuntimeError(
            f"Cannot reach Ollama at {OLLAMA_BASE_URL}. "
            f"Make sure Ollama is installed and running. Details: {exc}"
        ) from exc

    # If OLLAMA_MODEL looks like an official Ollama tag (e.g. qwen3.5:4b), pull it directly
    if ":" in OLLAMA_MODEL and not (MODELS_DIR / MODEL_FILENAME).exists():
        print(f"[Ollama] Pulling '{OLLAMA_MODEL}' via Ollama...")
        subprocess.run(["ollama", "pull", OLLAMA_MODEL], check=True)
        _model_ready = True
        return

    # Otherwise ensure GGUF exists in models/ (download from Hugging Face if missing) and import it
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    gguf_path = MODELS_DIR / MODEL_FILENAME
    if not gguf_path.exists():
        print(f"[Model] '{MODEL_FILENAME}' not found in {MODELS_DIR}. Downloading from {MODEL_REPO_ID}...")
        hf_hub_download(
            repo_id=MODEL_REPO_ID,
            filename=MODEL_FILENAME,
            local_dir=str(MODELS_DIR),
        )

    modelfile_path = MODELS_DIR / f"Modelfile.{OLLAMA_MODEL.replace(':', '_')}"
    modelfile_path.write_text(f"FROM {gguf_path.as_posix()}\n", encoding="utf-8")

    print(f"[Ollama] Importing '{gguf_path.name}' into Ollama as '{OLLAMA_MODEL}'...")
    subprocess.run(
        ["ollama", "create", OLLAMA_MODEL, "-f", str(modelfile_path)],
        check=True,
    )
    print(f"[Ollama] Model '{OLLAMA_MODEL}' is ready.")
    _model_ready = True


def is_model_ready() -> bool:
    return _model_ready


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
    """Extract Ollama native tool_calls, with fallback for raw Qwen <tool_call> tags."""
    native_calls = msg.get("tool_calls") or []
    if native_calls:
        return native_calls

    content = msg.get("content") or ""
    parsed: List[Dict[str, Any]] = []
    for match in _TOOL_CALL_TAG_RE.finditer(content):
        try:
            payload = json.loads(match.group(1))
            fn_name = payload.get("name")
            fn_args = payload.get("arguments", {})
            if fn_name:
                parsed.append(
                    {
                        "function": {
                            "name": fn_name,
                            "arguments": fn_args if isinstance(fn_args, dict) else {},
                        }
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

    ensure_model_ready()

    messages: List[Dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(_get_history(sid))
    messages.append({"role": "user", "content": user_message})

    tools_used: List[str] = []
    final_reply = ""

    for _ in range(MAX_TOOL_ROUNDS + 1):
        payload: Dict[str, Any] = {
            "model": OLLAMA_MODEL,
            "messages": messages,
            "tools": TOOL_SCHEMAS,
            "stream": False,
            "think": ENABLE_THINKING,
            "options": {
                "temperature": TEMPERATURE,
                "num_ctx": N_CTX,
                "num_predict": MAX_TOKENS,
            },
        }

        resp = httpx.post(
            f"{OLLAMA_BASE_URL}/api/chat",
            json=payload,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        msg = resp.json().get("message", {})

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

            raw_args = fn.get("arguments", {})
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
