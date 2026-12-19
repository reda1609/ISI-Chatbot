# ISI Course QA Agent (Local AI Chatbot)

A lightweight, 100% local AI QA and course-advising agent for the **Military Information Systems Institute (ISI)** in Cairo (`isi.com.eg`).
Runs **in-process** using `llama-cpp-python` + `Qwen3.5-4B-Q4_K_M.gguf` + FastAPI + 4 lean Python tools (no separate LLM server, no Vector DB, no LangChain, no MCP overhead).

---

## Project Structure

```text
ISI-Chatbot/
├── data/
│   ├── arabic_cleaned_data.json   # 54 ISI courses & 4 pricing tiers
│   ├── institute_info.json        # Address, contacts, working hours, booking, rules
│   └── faqs.json                  # Scalable student FAQs
├── models/                        # Place your .gguf here (or auto-downloaded from Hugging Face)
├── app/
│   ├── config.py                  # Settings & paths (.env)
│   ├── prompt.py                  # System prompt & guardrails
│   ├── tools.py                   # 4 smart tools + Arabic/English normalization
│   ├── agent.py                   # Auto-download check + llama-cpp-python tool loop + session memory
│   └── server.py                  # FastAPI API (/chat, /reset, /health)
├── web/
│   ├── index.html                 # Local browser test page
│   └── widget.js                  # Drop-in chat widget for isi.com.eg
├── eval/
│   ├── test_questions.json        # 16 real ISI student benchmark questions
│   └── run_eval.py                # Automated model benchmark runner
├── .env.example
└── requirements.txt
```

---

## Quick Start (Windows)

### 1. Create a virtual environment & install packages
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
*(If `pip install llama-cpp-python` tries to compile from source on Windows, install a prebuilt CPU wheel first: `pip install llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu`)*

### 2. Configure `.env`
```powershell
Copy-Item .env.example .env
```
- Put `Qwen3.5-4B-Q4_K_M.gguf` in `models/` — **or leave `models/` empty** and the app will automatically check `models/<MODEL_FILENAME>` on startup and download it from Hugging Face (`MODEL_REPO_ID`).
- To switch models later, just change `MODEL_REPO_ID` and `MODEL_FILENAME` in `.env`.
- Set `N_GPU_LAYERS=-1` if you have a GPU-enabled `llama-cpp-python` wheel (leave `0` for CPU).

### 3. Run the Chatbot (Single Command)
```powershell
uvicorn app.server:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000** in your browser to chat (or **http://127.0.0.1:8000/docs** for API docs).

### 4. Run the 16-Question Benchmark
```powershell
python eval\run_eval.py
```
Reports are saved in `eval/results/` with latency, tools used, and replies.

---

## Embedding on `isi.com.eg`
Drop this single tag before `</body>` on `isi.com.eg`:
```html
<script src="https://YOUR-CHATBOT-DOMAIN/static/widget.js" data-api="https://YOUR-CHATBOT-DOMAIN"></script>
```
