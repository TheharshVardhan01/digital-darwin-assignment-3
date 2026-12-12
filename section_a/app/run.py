"""python -m app.run --input cases.jsonl --output out/

Writes out/results.jsonl (one line per case) and out/traces/<case_id>.jsonl, plus out/notes/<case_id>.json
(the agents' shared notes, for debugging).  One failing case never stops the run.
"""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from app.agents import Orchestrator
from app.infra import LLM, Hub, Trace, safe


def load_env():
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    for k in ("DATA_DB", "DOCS_DIR"):  # servers run in their own cwd: pass absolute paths
        if os.environ.get(k):
            os.environ[k] = str(Path(os.environ[k]).resolve())


async def main_async(inp, out):
    out = Path(out)
    (out / "traces").mkdir(parents=True, exist_ok=True)
    (out / "notes").mkdir(parents=True, exist_ok=True)
    rows = [json.loads(l) for l in open(inp, encoding="utf-8") if l.strip()]
    llm, hub = LLM(), Hub()
    await hub.start()
    print(f"MCP tools discovered: {sorted(hub.tools)} | LLM: {llm.model if llm.enabled else 'disabled (fallback mode)'}", file=sys.stderr)
    try:
        with open(out / "results.jsonl", "w", encoding="utf-8") as fo:
            for r in rows:
                cid = r.get("case_id", "unknown")
                trace = Trace(out / "traces" / f"{cid}.jsonl")
                llm.reset()
                try:
                    res, notes = await Orchestrator(hub, llm, trace).handle(cid, r.get("input", {}))
                    (out / "notes" / f"{cid}.json").write_text(safe({k: v for k, v in notes.items() if k != "texts"}), encoding="utf-8")
                except Exception as e:  # last line of defence: abstain, keep going
                    trace.log("orchestrator", "error", None, {"error": str(e)[:300]}, "failed")
                    res = {"case_id": cid, "status": "abstained", "final_answer": {"decision": None, "abstain_reason": f"internal error: {e}"[:300]},
                           "citations": []}
                trace.close()
                fo.write(safe(res) + "\n")
                fo.flush()
                print(f"{cid}: {res['status']} {(res['final_answer'] or {}).get('decision')} {(res['final_answer'] or {}).get('reason_codes')} "
                      f"(llm calls {llm.calls})", file=sys.stderr)
    finally:
        await hub.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    a = ap.parse_args()
    load_env()
    asyncio.run(main_async(a.input, a.output))


if __name__ == "__main__":
    main()
