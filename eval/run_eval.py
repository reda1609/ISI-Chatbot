import json
import sys
from datetime import datetime
from pathlib import Path

# Allow running directly as: python eval/run_eval.py
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.agent import chat, reset_session  # noqa: E402
from app.config import MODEL_NAME  # noqa: E402


def main() -> None:
    questions_path = Path(__file__).resolve().parent / "test_questions.json"
    results_dir = Path(__file__).resolve().parent / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    with open(questions_path, "r", encoding="utf-8") as f:
        questions = json.load(f)

    results = []
    total_ms = 0

    print(f"Running {len(questions)} evaluation questions on model: {MODEL_NAME}\n")

    for idx, item in enumerate(questions, start=1):
        qid = item["id"]
        qtext = item["question"]
        sid = f"eval_{qid}"
        print(f"[{idx}/{len(questions)}] {qid} ({item['category']}): {qtext}")

        try:
            res = chat(qtext, session_id=sid)
            reset_session(sid)
            latency_ms = res["latency_ms"]
            total_ms += latency_ms
            record = {
                "id": qid,
                "category": item["category"],
                "question": qtext,
                "reply": res["reply"],
                "tools_used": res["tools_used"],
                "latency_ms": latency_ms,
                "error": None,
            }
            print(f"   -> Tools: {res['tools_used']} | {latency_ms} ms")
            print(f"   -> Reply: {res['reply'][:180].replace(chr(10), ' ')}...\n")
        except Exception as exc:
            record = {
                "id": qid,
                "category": item["category"],
                "question": qtext,
                "reply": None,
                "tools_used": [],
                "latency_ms": 0,
                "error": str(exc),
            }
            print(f"   -> ERROR: {exc}\n")

        results.append(record)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_model = "".join(c if c.isalnum() or c in "-_." else "_" for c in MODEL_NAME)
    out_file = results_dir / f"eval_{safe_model}_{timestamp}.json"

    summary = {
        "model": MODEL_NAME,
        "timestamp": timestamp,
        "total_questions": len(questions),
        "avg_latency_ms": int(total_ms / max(len(questions), 1)),
        "results": results,
    }

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"Saved evaluation report to: {out_file}")
    print(f"Average latency: {summary['avg_latency_ms']} ms")


if __name__ == "__main__":
    main()
