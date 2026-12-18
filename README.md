# ISI Course QA Agent (Local AI Chatbot)

A lightweight, 100% local AI QA and course-advising agent for the **Military Information Systems Institute (ISI)** in Cairo (`isi.com.eg`).
Supports Egyptian Arabic, Modern Standard Arabic, English, and Arabic/English technical code-switching using `llama.cpp` + FastAPI + 4 lean Python tools (no Vector DB, no LangChain, no MCP overhead).

---

## Project Structure

```text
ISI-Chatbot/
├── data/
│   ├── arabic_cleaned_data.json   # 54 ISI courses & 4 pricing tiers
│   ├── institute_info.json        # Address, contacts, working hours, booking, rules
│   └── faqs.json                  # Scalable student FAQs
├── app/
│   ├── config.py                  # Settings & paths (.env)
│   ├── prompt.py                  # System prompt & guardrails
│   ├── tools.py                   # 4 smart tools + Arabic/English normalization
│   ├── agent.py                   # Tool-calling loop + in-memory session history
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

### 2. Configure `.env`
Copy `.env.example` to `.env` (edit `MODEL_NAME` whenever you want to test another GGUF model):
```powershell
Copy-Item .env.example .env
```

### 3. Download the GGUF model from Hugging Face
Place your quantized model (e.g. `Qwen3.5-4B-Q4_K_M.gguf`) inside a local `models/` folder:
```text
models/Qwen3.5-4B-Q4_K_M.gguf
```

### 4. Start `llama-server` (from `llama.cpp`)
Download the latest Windows release of `llama.cpp` (try the **Vulkan** build to use an older NVIDIA MX130 GPU, or the **CPU** build as fallback), then run:
```powershell
llama-server.exe -m models\Qwen3.5-4B-Q4_K_M.gguf --host 127.0.0.1 --port 8080 --ctx-size 4096 --jinja
```
*Tips for 8 GB RAM laptops:*
- Keep `--ctx-size 4096` (or `8192` if you have free RAM).
- Keep `ENABLE_THINKING=false` in `.env` for fast responses.
- Add `-ngl 99` (or `-ngl 20`) if using the Vulkan build to offload layers to your GPU.

### 5. Start the FastAPI Chatbot Server
In a second terminal (with `.venv` activated):
```powershell
uvicorn app.server:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000** in your browser to test the chatbot (or **http://127.0.0.1:8000/docs** for the API docs).

### 6. Run the 16-Question Benchmark
With `llama-server` running:
```powershell
python eval\run_eval.py
```
Reports are saved in `eval/results/` with latency, tools called, and replies so you can compare models objectively.

