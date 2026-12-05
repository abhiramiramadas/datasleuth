"""The agent loop: plan → act (tools) → check (verifier) → revise → report.

The loop is plain Python around the Anthropic Messages API with tool use, so
every step is visible and testable. No framework.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import report
from .tools import TOOL_SCHEMAS, Session, call_tool
from .verify import verify

DEFAULT_MODEL = os.environ.get("DATASLEUTH_MODEL", "claude-sonnet-5-5")

SYSTEM_PROMPT = """You are DataSleuth, a careful data analyst.

Work like this:
1. Call set_plan with 3-6 concrete steps.
2. Look at the data before trusting it: describe_dataset, check units, missing
   values, and whether rows are countries or aggregates (empty iso_code).
3. Answer with run_query. One pandas expression per call; `df` is the dataset.
4. Every number you state must come from a query. For each key fact, call
   record_finding with a query that returns exactly that single value.
5. Make 1-3 charts that support the answer.
6. Call write_report last: a one-line headline answer, 3-5 findings in plain
   English, the charts, and honest caveats (coverage, definitions, causality).

Findings are re-run by an independent checker. If one fails, you will be told
why; fix the query or drop the claim. Never invent numbers. Be concise."""


class Agent:
    def __init__(self, client=None, model: str = DEFAULT_MODEL, max_steps: int = 30,
                 max_revisions: int = 1, log=print):
        if client is None:
            import anthropic  # imported lazily so tests run without a key

            client = anthropic.Anthropic()
        self.client = client
        self.model = model
        self.max_steps = max_steps
        self.max_revisions = max_revisions
        self.log = log

    def run(self, question: str, out_dir: Path) -> Session:
        session = Session(out_dir=Path(out_dir))
        messages: list[dict] = [{"role": "user", "content": question}]
        transcript: list[dict] = []
        revisions = 0
        usage = {"input_tokens": 0, "output_tokens": 0}
        started = time.time()

        for step in range(1, self.max_steps + 1):
            resp = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=TOOL_SCHEMAS,
                messages=messages,
            )
            usage["input_tokens"] += getattr(resp.usage, "input_tokens", 0)
            usage["output_tokens"] += getattr(resp.usage, "output_tokens", 0)
            content = [b.model_dump(exclude_none=True) if hasattr(b, "model_dump") else b for b in resp.content]
            messages.append({"role": "assistant", "content": content})
            transcript.append({"step": step, "assistant": content})

            tool_results = []
            for block in content:
                if block.get("type") != "tool_use":
                    continue
                self.log(f"  step {step:>2} · {block['name']}({_short(block['input'])})")
                result = call_tool(session, block["name"], block["input"])
                tool_results.append({"type": "tool_result", "tool_use_id": block["id"],
                                     "content": result, "is_error": result.startswith("ERROR")})
            if tool_results:
                messages.append({"role": "user", "content": tool_results})
                transcript.append({"step": step, "tool_results": tool_results})

            finished = session.report_md is not None or resp.stop_reason == "end_turn"
            if not finished:
                continue

            ok, total = verify(session)
            self.log(f"  check · {ok}/{total} findings verified")
            failed = [f for f in session.findings if f.status == "failed"]
            if failed and revisions < self.max_revisions:
                revisions += 1
                session.report_md = None
                feedback = "\n".join(f"- \"{f.claim}\" ({f.query_id}): {f.note}" for f in failed)
                session.findings = [f for f in session.findings if f.status != "failed"]
                note = {"type": "text", "text": "The checker rejected these findings:\n" + feedback +
                        "\nFix or drop them, then call write_report again."}
                if messages[-1]["role"] == "user":  # keep user/assistant turns alternating
                    messages[-1]["content"].append(note)
                else:
                    messages.append({"role": "user", "content": [note]})
                continue
            break

        verify(session)
        report.save(session, question)
        meta = {"model": self.model, "steps": step, "revisions": revisions,
                "seconds": round(time.time() - started, 1), **usage}
        (session.out_dir / "transcript.json").write_text(
            json.dumps({"meta": meta, "transcript": transcript}, indent=2, default=str),
            encoding="utf-8")
        self.log(f"  done · {meta}")
        return session


def _short(args: dict, n: int = 90) -> str:
    s = ", ".join(f"{k}={v!r}" for k, v in args.items())
    return s if len(s) <= n else s[: n - 1] + "…"
