"""Infrastructure: LLM client with a per-case call budget, MCP hub (3 stdio servers), JSONL trace."""
import asyncio
import json
import os
import re
import sys
import time
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import Client, StdioServerParameters
from openai import OpenAI

from servers.common import find_and_mask_aadhaar

ROOT = Path(__file__).resolve().parent.parent
SERVERS = ["doc_store", "case_db", "kyc_rules"]
MAX_LLM_CALLS = 10


def safe(obj):
    """JSON-dump with every 12-digit number masked (defence in depth for K07)."""
    return find_and_mask_aadhaar(json.dumps(obj, ensure_ascii=False, default=str))[0]


# ------------------------------------------------------------------ trace
class Trace:
    """One JSONL line per step: step, agent, event, tool, args, status, latency_ms."""
    EVENTS = {"plan", "delegate", "tool_call", "tool_result", "final", "error"}

    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8")
        self.step = 0

    def log(self, agent, event, tool=None, args=None, status="ok", latency_ms=0, **extra):
        assert event in self.EVENTS
        self.step += 1
        row = {"step": self.step, "agent": agent, "event": event, "tool": tool, "args": args, "status": status,
               "latency_ms": int(latency_ms)} | extra  # extra: chosen_by = llm | fallback
        self.f.write(safe(row) + "\n")
        self.f.flush()

    def close(self):
        self.f.close()


# ------------------------------------------------------------------ LLM
class LLM:
    """OpenAI-compatible chat client (OpenAI, vLLM, Ollama ...). Counts calls; refuses after MAX_LLM_CALLS per case.
    If LLM_BASE_URL / LLM_MODEL are not set, or a call fails, methods return None and agents use their
    deterministic fallback - the run never crashes because of the LLM."""

    def __init__(self):
        self.base = os.getenv("LLM_BASE_URL")
        self.model = os.getenv("LLM_MODEL")
        self.enabled = bool(self.base and self.model)
        self.client = OpenAI(base_url=self.base, api_key=os.getenv("LLM_API_KEY") or "none", timeout=90, max_retries=1) if self.enabled else None
        self.calls = 0
        self.errors = []

    def reset(self):
        self.calls, self.errors = 0, []

    def can_call(self):
        return self.enabled and self.calls < MAX_LLM_CALLS

    async def chat(self, messages, tools=None):
        if not self.can_call():
            return None
        self.calls += 1
        kw = {"model": self.model, "messages": messages, "temperature": 0}
        if tools:
            kw["tools"] = tools
        try:
            r = await asyncio.to_thread(self.client.chat.completions.create, **kw)
            return r.choices[0].message
        except Exception as e:  # network, model or schema errors -> fallback
            self.errors.append(str(e)[:200])
            return None

    async def json(self, system, user):
        msg = await self.chat([{"role": "system", "content": system}, {"role": "user", "content": user}])
        if msg is None or not msg.content:
            return None
        text = re.sub(r"<think>.*?</think>", "", msg.content, flags=re.S)
        m = re.search(r"\{.*\}", text, flags=re.S)
        try:
            return json.loads(m.group(0)) if m else None
        except json.JSONDecodeError:
            return None


# ------------------------------------------------------------------ MCP hub
class ToolFailed(Exception):
    pass


class Hub:
    """Starts the three MCP servers over stdio and discovers their tools at runtime (list_tools)."""

    def __init__(self):
        self.stack = AsyncExitStack()
        self.tools = {}  # tool name -> (server, client, Tool)

    async def start(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        env["PYTHONIOENCODING"] = "utf-8"
        for name in SERVERS:
            params = StdioServerParameters(command=sys.executable, args=["-m", f"servers.{name}"], cwd=str(ROOT), env=env)
            client = await self.stack.enter_async_context(Client(params, read_timeout_seconds=30))
            for t in (await client.list_tools()).tools:
                self.tools[t.name] = (name, client, t)

    async def close(self):
        await self.stack.aclose()

    def tools_of(self, servers, exclude=()):
        return [n for n, (s, _, _) in self.tools.items() if s in servers and n not in exclude]

    def schema(self, name):
        t = self.tools[name][2]
        return getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {"type": "object", "properties": {}}

    def openai_specs(self, names):
        return [{"type": "function", "function": {"name": n, "description": self.tools[n][2].description or "",
                                                  "parameters": self.schema(n)}} for n in names]

    async def call(self, name, args, trace, agent, retries=1, chosen_by="orchestrator"):
        """Call a tool; retry once on failure; raise ToolFailed after the last attempt."""
        if name not in self.tools:
            trace.log(agent, "error", name, args, "unknown_tool")
            raise ToolFailed(f"unknown tool {name}")
        _, client, _ = self.tools[name]
        last = None
        for attempt in range(retries + 1):
            trace.log(agent, "tool_call", name, args, "retry" if attempt else "ok", chosen_by=chosen_by)
            t0 = time.perf_counter()
            try:
                res = await client.call_tool(name, args)
                ms = (time.perf_counter() - t0) * 1000
                text = "".join(getattr(c, "text", "") for c in res.content)
                if getattr(res, "is_error", False) or getattr(res, "isError", False):
                    raise ToolFailed(text[:200])
                data = json.loads(text)
                status = "error" if isinstance(data, dict) and data.get("error") else "ok"
                trace.log(agent, "tool_result", name, {"summary": _summ(data)}, status, ms)
                return data
            except Exception as e:
                last = e
                trace.log(agent, "error", name, {"error": str(e)[:200]}, "failed", (time.perf_counter() - t0) * 1000)
        raise ToolFailed(f"{name} failed after {retries + 1} attempts: {last}")


def _summ(data):
    """Short result summary for the trace (no full document text)."""
    if isinstance(data, dict) and "text" in data:
        return {k: v for k, v in data.items() if k != "text"} | {"text_chars": len(data["text"])}
    return data
