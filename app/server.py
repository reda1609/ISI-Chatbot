import json
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agent import (
    chat_async,
    chat_stream_async,
    ensure_model_ready,
    is_model_preloaded,
    is_model_ready,
    reset_session,
)
from app.config import OLLAMA_MODEL, WEB_DIR
from app.tools import COURSES, FAQS


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Register/import model if needed AND preload into GPU/RAM so first message is fast
    ensure_model_ready(preload=True)
    yield


app = FastAPI(
    title="ISI Course QA Agent",
    description="Local AI QA agent for the Military Information Systems Institute (ISI), Cairo.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    tools_used: List[str]
    latency_ms: int


class ResetRequest(BaseModel):
    session_id: str


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model": OLLAMA_MODEL,
        "model_ready": is_model_ready(),
        "model_preloaded": is_model_preloaded(),
        "courses_loaded": len(COURSES),
        "faqs_loaded": len(FAQS),
    }


@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(req: ChatRequest):
    try:
        return await chat_async(req.message, req.session_id)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Ollama inference error (is Ollama running?): {exc}",
        )


@app.post("/chat/stream")
async def chat_stream_endpoint(req: ChatRequest):
    async def event_generator():
        try:
            async for event in chat_stream_async(req.message, req.session_id):
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except Exception as exc:
            yield json.dumps(
                {"type": "error", "text": f"Ollama inference error: {exc}"},
                ensure_ascii=False,
            ) + "\n"

    return StreamingResponse(
        event_generator(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/reset")
def reset_endpoint(req: ResetRequest):
    reset_session(req.session_id)
    return {"status": "reset", "session_id": req.session_id}


if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    @app.get("/")
    def index():
        return FileResponse(WEB_DIR / "index.html")
