import json
import os
import re
import shutil
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Dict, Iterator, List, Optional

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
    OLLAMA_KEEP_ALIVE,
    OLLAMA_MODEL,
    REQUEST_TIMEOUT_SECONDS,
    SESSION_TTL_SECONDS,
    TEMPERATURE,
)
from app.prompt import SYSTEM_PROMPT
from app.tools import TOOL_SCHEMAS, execute_tool

_THINK_TAG_RE = re.compile(r"<think>.*?</think>\s*", flags=re.DOTALL)
_TOOL_CALL_TAG_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", flags=re.DOTALL)
_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF]")
_LATIN_CHAR_RE = re.compile(r"[A-Za-z]")


def _is_english_only(text: str) -> bool:
    return bool(_LATIN_CHAR_RE.search(text) and not _ARABIC_CHAR_RE.search(text))


def _system_prompt_for_message(user_message: str) -> str:
    """Enforce 100% English replies when the user writes purely in English (even after Arabic tool JSON)."""
    if _is_english_only(user_message):
        return (
            f"{SYSTEM_PROMPT}\n"
            "CRITICAL OVERRIDE FOR THIS TURN: The user's message is in English. "
            "You MUST reply 100% in English (translate Arabic tool results to English, "
            "except keep 'مكتب الدورات المسائية (Maktab El-Dawrat El-Masa'eya)' untranslated)."
        )
    return SYSTEM_PROMPT


def _format_user_turn(user_message: str) -> str:
    """Attach a lightweight English-only reminder right on the user turn so mid-chat switches stick."""
    if _is_english_only(user_message):
        return (
            f"{user_message}\n\n"
            "[Reply 100% in English. Keep 'مكتب الدورات المسائية (Maktab El-Dawrat El-Masa'eya)' untranslated if mentioned.]"
        )
    return user_message

_TOOL_STATUS_AR = {
    "list_domains": "جاري عرض المجالات المتاحة في المعهد...",
    "search_courses": "جاري البحث في الدورات والأسعار...",
    "get_course_details": "جاري مراجعة تفاصيل ومنهج الدورة...",
    "get_institute_info": "جاري مراجعة بيانات المعهد والأسئلة الشائعة...",
}

# Official Qwen3/Qwen3.5 ChatML template with native tool calling + non-thinking support
_QWEN_MODELFILE_TEMPLATE = """FROM {gguf_path}
TEMPLATE \"\"\"{{- if or .System .Tools }}<|im_start|>system
{{- if .System }}
{{ .System }}
{{- end }}
{{- if .Tools }}

# Tools

You may call one or more functions to assist with the user query.

You are provided with function signatures within <tools></tools> XML tags:
<tools>
{{- range .Tools }}
{"type": "function", "function": {{ .Function }}}
{{- end }}
</tools>

For each function call, return a json object with function name and arguments within <tool_call></tool_call> XML tags:
<tool_call>
{"name": <function-name>, "arguments": <args-json-object>}
</tool_call>
{{- end }}<|im_end|>
{{ end }}
{{- range $i, $_ := .Messages }}
{{- $last := eq (len (slice $.Messages $i)) 1 -}}
{{- if eq .Role "user" }}<|im_start|>user
{{ .Content }}<|im_end|>
{{ else if eq .Role "assistant" }}<|im_start|>assistant
{{- if .Content }}
{{ .Content }}
{{- end }}
{{- if .ToolCalls }}
{{- range .ToolCalls }}
<tool_call>
{"name": "{{ .Function.Name }}", "arguments": {{ .Function.Arguments }}}
</tool_call>
{{- end }}
{{- end }}<|im_end|>
{{ else if eq .Role "tool" }}<|im_start|>user
<tool_response>
{{ .Content }}
</tool_response><|im_end|>
{{ end }}
{{- if and $last (ne .Role "assistant") }}<|im_start|>assistant
{{- if not $.IsThinkSet }}<think>

</think>

{{- else if not $.Think }}<think>

</think>

{{- end }}
{{- end }}
{{- end }}\"\"\"
PARAMETER stop "<|im_end|>"
PARAMETER stop "<|endoftext|>"
"""

# In-memory session store: { session_id: { "updated_at": float, "history": [...] } }
_SESSIONS: Dict[str, Dict[str, Any]] = {}
_model_ready = False
_model_preloaded = False


def _find_ollama_exe() -> str:
    """Locate the ollama executable even if Windows PATH hasn't refreshed after install."""
    found = shutil.which("ollama")
    if found:
        return found
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        win_default = Path(local_app_data) / "Programs" / "Ollama" / "ollama.exe"
        if win_default.exists():
            return str(win_default)
    raise FileNotFoundError(
        "Could not find 'ollama' executable. Please install Ollama from https://ollama.com/download/windows."
    )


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


def warmup_model() -> None:
    """Preload the model into GPU/RAM so the first user message has no cold-start delay."""
    global _model_preloaded
    if _model_preloaded:
        return
    print(f"[Ollama] Preloading '{OLLAMA_MODEL}' into memory (keep_alive={OLLAMA_KEEP_ALIVE}, num_ctx={N_CTX})...")
    start = time.perf_counter()
    resp = httpx.post(
        f"{OLLAMA_BASE_URL}/api/chat",
        json={
            "model": OLLAMA_MODEL,
            "messages": [],
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "options": {"num_ctx": N_CTX},
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    _model_preloaded = True
    print(f"[Ollama] Preloaded '{OLLAMA_MODEL}' in {time.perf_counter() - start:.1f}s.")


def _ensure_ollama_running() -> None:
    """If Ollama isn't reachable on localhost, start `ollama serve` automatically."""
    try:
        resp = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=2.0)
        if resp.status_code == 200:
            return
    except Exception:
        pass

    ollama_exe = _find_ollama_exe()
    print("[Ollama] Server not running — starting 'ollama serve' automatically...")
    creationflags = 0
    if os.name == "nt":
        creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [ollama_exe, "serve"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )

    for _ in range(20):
        try:
            resp = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=2.0)
            if resp.status_code == 200:
                print("[Ollama] Server is up.")
                return
        except Exception:
            time.sleep(1)

    raise RuntimeError(
        f"Started Ollama but could not reach {OLLAMA_BASE_URL} after 20s."
    )


def ensure_model_ready(preload: bool = False) -> None:
    """Ensure Ollama is reachable and OLLAMA_MODEL is available (imports local GGUF or pulls)."""
    global _model_ready
    _ensure_ollama_running()
    if not _model_ready:
        if _ollama_has_model(OLLAMA_MODEL):
            print(f"[Ollama] Model '{OLLAMA_MODEL}' is registered.")
            _model_ready = True

    if not _model_ready:
        ollama_exe = _find_ollama_exe()

        # If OLLAMA_MODEL looks like an official Ollama tag (e.g. qwen3.5:4b), pull it directly
        if ":" in OLLAMA_MODEL and not (MODELS_DIR / MODEL_FILENAME).exists():
            print(f"[Ollama] Pulling '{OLLAMA_MODEL}' via Ollama...")
            subprocess.run([ollama_exe, "pull", OLLAMA_MODEL], check=True)
            _model_ready = True
        else:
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
            modelfile_path.write_text(
                _QWEN_MODELFILE_TEMPLATE.replace("{gguf_path}", gguf_path.as_posix()),
                encoding="utf-8",
            )

            print(f"[Ollama] Importing '{gguf_path.name}' into Ollama as '{OLLAMA_MODEL}'...")
            subprocess.run(
                [ollama_exe, "create", OLLAMA_MODEL, "-f", str(modelfile_path)],
                check=True,
            )
            print(f"[Ollama] Model '{OLLAMA_MODEL}' is registered.")
            _model_ready = True

    if preload:
        warmup_model()


def is_model_ready() -> bool:
    return _model_ready


def is_model_preloaded() -> bool:
    return _model_preloaded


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


def _build_ollama_payload(messages: List[Dict[str, Any]], stream: bool) -> Dict[str, Any]:
    return {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "tools": TOOL_SCHEMAS,
        "stream": stream,
        "think": ENABLE_THINKING,
        "keep_alive": OLLAMA_KEEP_ALIVE,
        "options": {
            "temperature": TEMPERATURE,
            "num_ctx": N_CTX,
            "num_predict": MAX_TOKENS,
        },
    }


def _execute_tool_calls(
    tool_calls: List[Dict[str, Any]],
    messages: List[Dict[str, Any]],
    tools_used: List[str],
) -> None:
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


class _LiveTagFilter:
    """Streams tokens immediately while hiding <think>...</think> and <tool_call>...</tool_call>."""

    def __init__(self) -> None:
        self._buf = ""
        self._hide_until: Optional[str] = None

    def feed(self, delta: str) -> str:
        self._buf += delta
        out: List[str] = []

        while self._buf:
            if self._hide_until is not None:
                end_idx = self._buf.find(self._hide_until)
                if end_idx == -1:
                    # Keep only a small tail in case closing tag is split across chunks
                    keep = len(self._hide_until) - 1
                    if len(self._buf) > keep:
                        self._buf = self._buf[-keep:]
                    break
                self._buf = self._buf[end_idx + len(self._hide_until):].lstrip("\r\n")
                self._hide_until = None
                continue

            # Look for opening '<'
            lt_idx = self._buf.find("<")
            if lt_idx == -1:
                out.append(self._buf)
                self._buf = ""
                break

            if lt_idx > 0:
                out.append(self._buf[:lt_idx])
                self._buf = self._buf[lt_idx:]

            if self._buf.startswith("<think>"):
                self._buf = self._buf[len("<think>"):]
                self._hide_until = "</think>"
            elif self._buf.startswith("<tool_call>"):
                self._buf = self._buf[len("<tool_call>"):]
                self._hide_until = "</tool_call>"
            elif "<think>".startswith(self._buf) or "<tool_call>".startswith(self._buf):
                # Partial tag at chunk boundary — wait for next token
                break
            else:
                # Normal '<' character, emit it
                out.append("<")
                self._buf = self._buf[1:]

        return "".join(out)

    def flush(self) -> str:
        if self._hide_until is not None:
            self._buf = ""
            return ""
        rem = self._buf
        self._buf = ""
        return rem


async def chat_stream_async(
    user_message: str, session_id: Optional[str] = None
) -> AsyncIterator[Dict[str, Any]]:
    """Async token-by-token streamer with live tool status updates."""
    start = time.perf_counter()
    sid = session_id or str(uuid.uuid4())
    user_message = user_message.strip()

    ensure_model_ready(preload=False)

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": _system_prompt_for_message(user_message)}
    ]
    messages.extend(_get_history(sid))
    messages.append({"role": "user", "content": _format_user_turn(user_message)})

    tools_used: List[str] = []
    final_reply = ""

    yield {"type": "status", "text": "جاري قراءة سؤالك..."}

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
        for _ in range(MAX_TOOL_ROUNDS + 1):
            payload = _build_ollama_payload(messages, stream=True)
            round_content_parts: List[str] = []
            round_tool_calls: List[Dict[str, Any]] = []
            tag_filter = _LiveTagFilter()

            async with client.stream(
                "POST",
                f"{OLLAMA_BASE_URL}/api/chat",
                json=payload,
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    msg = chunk.get("message") or {}

                    if msg.get("tool_calls"):
                        round_tool_calls.extend(msg["tool_calls"])

                    delta = msg.get("content") or ""
                    if not delta:
                        continue

                    round_content_parts.append(delta)
                    if not round_tool_calls:
                        visible = tag_filter.feed(delta)
                        if visible:
                            yield {"type": "token", "text": visible}

            raw_content = "".join(round_content_parts)
            parsed_calls = _extract_tool_calls(
                {"content": raw_content, "tool_calls": round_tool_calls}
            )

            if parsed_calls:
                first_tool = parsed_calls[0].get("function", {}).get("name", "")
                status_text = _TOOL_STATUS_AR.get(first_tool, "جاري البحث في بيانات المعهد...")
                yield {"type": "clear"}
                yield {"type": "status", "text": status_text}

                messages.append(
                    {
                        "role": "assistant",
                        "content": raw_content,
                        "tool_calls": parsed_calls,
                    }
                )
                _execute_tool_calls(parsed_calls, messages, tools_used)
                yield {"type": "status", "text": "جاري صياغة الإجابة..."}
                continue

            tail = tag_filter.flush()
            if tail:
                yield {"type": "token", "text": tail}
            final_reply = _clean_reply(raw_content)
            break

    if not final_reply:
        final_reply = (
            "عذراً، حدث خطأ مؤقت أثناء تجهيز الإجابة. "
            "يمكنك إعادة صياغة سؤالك أو التواصل مع مكتب الحجز على: 02 22601406 / 02 24040059."
        )
        yield {"type": "token", "text": final_reply}

    _save_turn(sid, user_message, final_reply)
    latency_ms = int((time.perf_counter() - start) * 1000)
    _log_chat(sid, user_message, final_reply, tools_used, latency_ms)

    yield {
        "type": "done",
        "session_id": sid,
        "tools_used": tools_used,
        "latency_ms": latency_ms,
    }


def chat_stream(user_message: str, session_id: Optional[str] = None) -> Iterator[Dict[str, Any]]:
    """Sync streaming generator (kept for CLI/eval use)."""
    start = time.perf_counter()
    sid = session_id or str(uuid.uuid4())
    user_message = user_message.strip()

    ensure_model_ready(preload=False)

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": _system_prompt_for_message(user_message)}
    ]
    messages.extend(_get_history(sid))
    messages.append({"role": "user", "content": _format_user_turn(user_message)})

    tools_used: List[str] = []
    final_reply = ""

    yield {"type": "status", "text": "جاري قراءة سؤالك..."}

    for _ in range(MAX_TOOL_ROUNDS + 1):
        payload = _build_ollama_payload(messages, stream=True)
        round_content_parts: List[str] = []
        round_tool_calls: List[Dict[str, Any]] = []
        tag_filter = _LiveTagFilter()

        with httpx.stream(
            "POST",
            f"{OLLAMA_BASE_URL}/api/chat",
            json=payload,
            timeout=REQUEST_TIMEOUT_SECONDS,
        ) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                msg = chunk.get("message") or {}

                if msg.get("tool_calls"):
                    round_tool_calls.extend(msg["tool_calls"])

                delta = msg.get("content") or ""
                if not delta:
                    continue

                round_content_parts.append(delta)
                if not round_tool_calls:
                    visible = tag_filter.feed(delta)
                    if visible:
                        yield {"type": "token", "text": visible}

        raw_content = "".join(round_content_parts)
        parsed_calls = _extract_tool_calls(
            {"content": raw_content, "tool_calls": round_tool_calls}
        )

        if parsed_calls:
            first_tool = parsed_calls[0].get("function", {}).get("name", "")
            status_text = _TOOL_STATUS_AR.get(first_tool, "جاري البحث في بيانات المعهد...")
            yield {"type": "clear"}
            yield {"type": "status", "text": status_text}

            messages.append(
                {
                    "role": "assistant",
                    "content": raw_content,
                    "tool_calls": parsed_calls,
                }
            )
            _execute_tool_calls(parsed_calls, messages, tools_used)
            yield {"type": "status", "text": "جاري صياغة الإجابة..."}
            continue

        tail = tag_filter.flush()
        if tail:
            yield {"type": "token", "text": tail}
        final_reply = _clean_reply(raw_content)
        break

    if not final_reply:
        final_reply = (
            "عذراً، حدث خطأ مؤقت أثناء تجهيز الإجابة. "
            "يمكنك إعادة صياغة سؤالك أو التواصل مع مكتب الحجز على: 02 22601406 / 02 24040059."
        )
        yield {"type": "token", "text": final_reply}

    _save_turn(sid, user_message, final_reply)
    latency_ms = int((time.perf_counter() - start) * 1000)
    _log_chat(sid, user_message, final_reply, tools_used, latency_ms)

    yield {
        "type": "done",
        "session_id": sid,
        "tools_used": tools_used,
        "latency_ms": latency_ms,
    }


def chat(user_message: str, session_id: Optional[str] = None) -> Dict[str, Any]:
    """Non-streaming wrapper (used by /chat endpoint and eval/run_eval.py)."""
    tokens: List[str] = []
    done_meta: Dict[str, Any] = {}
    for event in chat_stream(user_message, session_id):
        if event["type"] == "clear":
            tokens.clear()
        elif event["type"] == "token":
            tokens.append(event["text"])
        elif event["type"] == "done":
            done_meta = event

    return {
        "reply": "".join(tokens).strip(),
        "session_id": done_meta.get("session_id", session_id or ""),
        "tools_used": done_meta.get("tools_used", []),
        "latency_ms": done_meta.get("latency_ms", 0),
    }
