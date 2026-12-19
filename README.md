# ISI Course QA Agent (Local AI Chatbot)

A lightweight, 100% local AI QA and course-advising agent for the **Military Information Systems Institute (ISI)** in Cairo (`isi.com.eg`).
Runs locally using **Ollama** + `Qwen3.5-4B-Q4_K_M.gguf` + FastAPI + 4 lean Python tools (zero C++ compilation, no Vector DB, no LangChain, no MCP overhead).

---

## Project Structure

```text
ISI-Chatbot/
├── data/
│   ├── courses.json               # 54 ISI courses & 4 pricing tiers
│   ├── institute_info.json        # Address, contacts, working hours, booking, rules
│   └── faqs.json                  # Scalable student FAQs
├── models/                        # Place your .gguf here (or auto-downloaded from Hugging Face)
├── app/
│   ├── config.py                  # Settings & paths (.env)
│   ├── prompt.py                  # System prompt & guardrails
│   ├── tools.py                   # 4 smart tools + Arabic/English normalization
│   ├── agent.py                   # Ollama auto-import/pull + tool-calling loop + session memory
│   └── server.py                  # FastAPI API (/chat, /reset, /health)
├── web/
│   ├── index.html                 # Local browser test page
│   └── widget.js                  # Drop-in chat widget
├── eval/
│   ├── test_questions.json        # 16 real ISI student benchmark questions
│   └── run_eval.py                # Automated model benchmark runner
├── .env.example
└── requirements.txt
```

---

## Quick Start (Windows)

### 1. Install Ollama for Windows
Download and install from **https://ollama.com/download/windows** (it runs automatically in the background after install).

### 2. Install Python packages (pure Python — no C++ build needed)
```powershell
pip install -r requirements.txt
```

### 3. Configure `.env`
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```
- On startup, the app automatically checks if `OLLAMA_MODEL` (`isi-qwen3.5`) is registered in Ollama.
- If not, it imports your existing `models/Qwen3.5-4B-Q4_K_M.gguf` directly into Ollama (or downloads it from Hugging Face if missing—no manual steps needed!).
- *(Or you can set `OLLAMA_MODEL=qwen3.5:4b` in `.env` to use Ollama's official tag directly.)*

### 4. Run the Chatbot
```powershell
python -m uvicorn app.server:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000** in your browser to chat (or **http://127.0.0.1:8000/docs** for API docs).

### 5. Run the 16-Question Benchmark
```powershell
python eval\run_eval.py
```
Reports are saved in `eval/results/` with latency, tools used, and replies.
