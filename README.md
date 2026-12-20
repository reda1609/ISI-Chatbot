# ISI Course QA Agent (Local AI Chatbot)

A lightweight, 100% local AI QA and course-advising agent for the **Military Information Systems Institute (ISI)** in Cairo (`isi.com.eg`).

Built with **Ollama (`qwen3.5:9b`)** + **FastAPI** + **4 lean Python tools** + **live token-streaming Markdown chat widget**—zero C++ compilation, no Vector DB, no LangChain, and no MCP overhead.

---

## Features
* **Multilingual & Egyptian code-switching:** Naturally handles Egyptian Arabic, Modern Standard Arabic, Full English, and mixed Arabic/English technical terms.
* **4 lean Python tools (`app/tools.py`):**
  1. `list_domains` — Compact overview of all 23 domains / 54 courses.
  2. `search_courses` — Arabic/English normalized search with bilingual synonyms, budget/level/kids filters, and exact 4-tier pricing labels (`مدنيون`, `ضباط شرطة`, `أسر ضباط القوات المسلحة`, `ضباط القوات المسلحة`, plus fixed-price detection).
  3. `get_course_details` — Full syllabus (`modules`), prerequisites, skills, and side-by-side comparison for up to 3 courses (internal `data_quality_note` fields stripped automatically).
  4. `get_institute_info` — Unified lookup for `institute_info.json` and scalable `faqs.json`.
* **Grounded & zero-hallucination:** Verified institute facts and core policies (address, phones, WhatsApp, website, Facebook, hours, onsite-only delivery, lab PCs, accreditation) are dynamically loaded into the system prompt from `data/`.
* **Live streaming & Markdown UI:** Streams live Arabic status updates (*"جاري البحث في الدورات والأسعار..."*) followed by token-by-token Markdown-rendered replies (bold, lists, clickable links) via `POST /chat/stream`.
* **Auto-start & model preloading:** Automatically starts `ollama serve` if not running, pulls/imports `qwen3.5:9b`, and preloads it into memory on server startup (`OLLAMA_KEEP_ALIVE=30m`).

---

## Project Structure

```text
ISI-Chatbot/
├── data/
│   ├── courses.json               # 54 ISI courses & 4 pricing tiers
│   ├── institute_info.json        # Address (AR/EN), contacts, hours, booking, rules
│   └── faqs.json                  # Scalable student FAQs
├── app/
│   ├── config.py                  # Settings & paths (.env)
│   ├── prompt.py                  # Dynamic system prompt & anti-hallucination guardrails
│   ├── tools.py                   # 4 smart tools + Arabic/English normalization & synonyms
│   ├── agent.py                   # Ollama auto-start/preload + async streaming tool loop + session memory
│   └── server.py                  # FastAPI API (/chat, /chat/stream, /reset, /health)
├── web/
│   ├── index.html                 # Local browser test page
│   └── widget.js                  # Standalone streaming Markdown chat widget
├── notebook/
│   ├── test_repo.ipynb            # One-click Colab/Kaggle GPU runner (Ollama + FastAPI + Cloudflare tunnel)
│   └── test_model_chat.ipynb      # Raw multi-turn model tester on Colab/Kaggle
├── eval/
│   ├── test_questions.json        # 16 ISI student benchmark questions
│   └── run_eval.py                # Automated benchmark runner
├── .env.example
└── requirements.txt
```

---

## Quick Start (Local Machine)

### 1. Install Ollama
Download and install Ollama from **https://ollama.com/download**.

### 2. Install Python packages (100% pure Python)
```powershell
pip install -r requirements.txt
```

### 3. Configure `.env`
```powershell
Copy-Item .env.example .env
```
Default model is **`qwen3.5:9b`** (`N_CTX=8192`, `MAX_TOKENS=600`, `TEMPERATURE=0.1`, `ENABLE_THINKING=false`).
On startup, the server automatically starts Ollama if needed, pulls `qwen3.5:9b` if not already present (or imports a local `.gguf` from `models/`), and preloads it into memory.

### 4. Run the Server
```powershell
python -m uvicorn app.server:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000** in your browser to chat (or **http://127.0.0.1:8000/docs** for API docs).

---

## Running on Google Colab / Kaggle GPU
Upload [notebook/test_repo.ipynb](notebook/test_repo.ipynb) to **Google Colab** or **Kaggle**, enable a **GPU** (T4 / P100), and click **Run All**. It clones the repo, installs Ollama + `qwen3.5:9b`, launches FastAPI, runs a live streaming check, and prints a public Cloudflare URL for testing the UI in your browser.

---

## Running the Benchmark
```powershell
python eval\run_eval.py
```
Reports (replies, tools used, and latency) are saved to `eval/results/`.
