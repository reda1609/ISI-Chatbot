import json
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from openai import OpenAI

from app.config import (
    CHAT_LOG_FILE,
    ENABLE_THINKING,
    LLM_API_KEY,
    LLM_BASE_URL,
    LOG_CHATS,
    LOGS_DIR,
    MAX_HISTORY_TURNS,
    MAX_TOKENS,
    MAX_TOOL_ROUNDS,
    MODEL_NAME,
    REQUEST_TIMEOUT_SECONDS,
    SESSION_TTL_SECONDS,
    TEMPERATURE,
)
from app.prompt import SYSTEM_PROMPT
from app.tools import TOOL_SCHEMAS, execute_tool

_THINK_TAG_RE = re.compile(r"<think>.*?</think>\s*", flags=re.DOTALL)

# In-memory session store: { session_id: { "updated_at": float, "history": [...] } }
_SESSIONS: Dict[str, Dict[str, Any]] = {}

_client = OpenAI(
    base_url=LLM_BASE_URL,
    api_key=LLM_API_KEY,
    timeout=REQUEST_TIMEOUT_SECONDS,
)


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
    # Keep only the last N user/assistant pairs (2 messages per turn)
    max_msgs = MAX_HISTORY_TURNS * 2
    if len(entry["history"]) > max_msgs:
        entry["history"] = entry["history"][-max_msgs:]


def reset_session(session_id: str) -> None:
    _SESSIONS.pop(session_id, None)


def _clean_reply(text: Optional[str]) -> str:
    if not text:
        return ""
    return _THINK_TAG_RE.sub("", text).strip()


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
        # Never fail a user response due to logging
        pass


def chat(user_message: str, session_id: Optional[str] = None) -> Dict[str, Any]:
    start = time.perf_counter()
    sid = session_id or str(uuid.uuid4())
    user_message = user_message.strip()

    messages: List[Dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(_get_history(sid))
    messages.append({"role": "user", "content": user_message})

    tools_used: List[str] = []
    final_reply = ""

    extra_body: Dict[str, Any] = {
        "chat_template_kwargs": {"enable_thinking": ENABLE_THINKING}
    }

    for _ in range(MAX_TOOL_ROUNDS + 1):
        response = _client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            tools=TOOL_SCHEMAS,
            tool_choice="auto",
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
            extra_body=extra_body,
        )

        msg = response.choices[0].message
        tool_calls = getattr(msg, "tool_calls", None)

        if not tool_calls:
            final_reply = _clean_reply(msg.content)
            break

        # Append assistant tool-call message
        messages.append(
            {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in tool_calls
                ],
            }
        )

        # Execute each requested tool and feed compact results back
        for tc in tool_calls:
            fn_name = tc.function.name
            tools_used.append(fn_name)
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}

            tool_output = execute_tool(fn_name, args)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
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
