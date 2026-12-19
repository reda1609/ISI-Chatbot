from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agent import chat, get_llm, is_model_loaded, reset_session
from app.config import MODEL_FILENAME, WEB_DIR
from app.tools import COURSES, FAQS


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Check models/ folder (download from Hugging Face if missing) and load GGUF once on startup
    get_llm()
    yield


app = FastAPI(
    title="ISI Course QA Agent",
    description="Local AI QA agent for the Military Information Systems Institute (ISI), Cairo.",
    version="1.0.0",
    lifespan=lifespan,
)

# Allow embedding web/widget.js on isi.com.eg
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
        "model": MODEL_FILENAME,
        "model_loaded": is_model_loaded(),
        "courses_loaded": len(COURSES),
        "faqs_loaded": len(FAQS),
    }


@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest):
    try:
        return chat(req.message, req.session_id)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Local model inference error: {exc}",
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
