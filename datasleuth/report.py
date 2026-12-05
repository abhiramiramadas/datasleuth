"""Turn a finished session into a report folder anyone can audit."""

from __future__ import annotations

import json
from dataclasses import asdict

from . import datasets
from .tools import Session

BADGE = {"verified": "✅ verified", "failed": "❌ failed check", "unverified": "⚪ not checked"}


def render(session: Session, question: str) -> str:
    lines = [f"# {question}", ""]
    if session.report_md:
        lines += [session.report_md.strip(), ""]

    lines += ["## Findings, independently re-checked", ""]
    if not session.findings:
        lines.append("_No findings were recorded._")
    for i, f in enumerate(session.findings, 1):
        lines.append(f"{i}. {f.claim} — {BADGE[f.status]} (`{f.query_id}`). {f.note}")
    lines.append("")

    if session.charts and not session.report_md:
        lines += ["## Charts", ""]
        lines += [f"![{c['title']}]({c['file']})" for c in session.charts]
        lines.append("")

    if session.plan:
        lines += ["## Plan", ""]
        lines += [f"{i}. {s}" for i, s in enumerate(session.plan, 1)]
        lines.append("")

    lines += ["## Every query that was run", "", "| id | dataset | expression | purpose |",
              "|---|---|---|---|"]
    for q in session.queries.values():
        expr = q.expr.replace("|", "\\|")
        status = "" if q.ok else " ⚠️ error"
        lines.append(f"| {q.id}{status} | {q.dataset} | `{expr}` | {q.purpose} |")
    lines.append("")

    used = sorted({q.dataset for q in session.queries.values()})
    if used:
        lines += ["## Data", ""]
        for name in used:
            d = datasets.REGISTRY[name]
            lines.append(f"- **{d.title}**: {d.source}, {d.license}. sha256 `{d.sha256[:16]}…`")
    return "\n".join(lines) + "\n"


def save(session: Session, question: str) -> None:
    session.out_dir.mkdir(parents=True, exist_ok=True)
    (session.out_dir / "report.md").write_text(render(session, question), encoding="utf-8")
    trace = {
        "question": question,
        "plan": session.plan,
        "queries": [asdict(q) for q in session.queries.values()],
        "findings": [asdict(f) for f in session.findings],
        "charts": session.charts,
    }
    (session.out_dir / "trace.json").write_text(json.dumps(trace, indent=2, default=str), encoding="utf-8")
