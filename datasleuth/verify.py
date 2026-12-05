"""The checker: re-run every finding's query and compare it to the claimed value.

This runs outside the model, after the model has finished. A finding the data
does not support is marked FAILED in the report instead of being published as
fact. That is the main thing that separates this agent from a chatbot.
"""

from __future__ import annotations

import math

from . import datasets, sandbox
from .tools import Session, scalar


def _close(claimed, actual, tol: float) -> bool:
    try:
        c, a = float(claimed), float(actual)
    except (TypeError, ValueError):
        return str(claimed).strip().lower() == str(actual).strip().lower()
    if math.isnan(a):
        return False
    if a == 0:
        return abs(c) <= tol
    return abs(c - a) / abs(a) <= tol


def verify(session: Session) -> tuple[int, int]:
    """Mark each finding verified or failed. Returns (verified, total)."""
    for f in session.findings:
        q = session.queries.get(f.query_id)
        if q is None or not q.ok:
            f.status, f.note = "failed", f"{f.query_id} did not run successfully."
            continue
        try:
            actual = scalar(sandbox.evaluate(q.expr, datasets.load(q.dataset)))
        except Exception as e:
            f.status, f.note = "failed", f"Re-run failed: {e}"
            continue
        if _close(f.value, actual, f.tolerance):
            f.status, f.note = "verified", f"Re-run gives {actual!r}."
        else:
            f.status, f.note = "failed", f"Claimed {f.value!r}, re-run gives {actual!r}."
    ok = sum(f.status == "verified" for f in session.findings)
    return ok, len(session.findings)
