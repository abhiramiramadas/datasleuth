"""The tools the agent can call, plus the session that records every call.

Design rule: the model never states a number it did not get from a tool.
Every query gets an id (q1, q2 …). A finding must cite the query id and the
value it relies on, so the verifier can re-run that query and check the claim.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import datasets, sandbox  # noqa: E402

MAX_ROWS_SHOWN = 40


@dataclass
class Query:
    id: str
    dataset: str
    expr: str
    purpose: str
    ok: bool
    preview: str


@dataclass
class Finding:
    claim: str
    query_id: str
    value: float | str
    tolerance: float = 0.01  # relative, for numbers
    status: str = "unverified"  # verified | failed | unverified
    note: str = ""


@dataclass
class Session:
    out_dir: Path
    queries: dict[str, Query] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    charts: list[dict] = field(default_factory=list)
    plan: list[str] = field(default_factory=list)
    report_md: str | None = None

    def next_qid(self) -> str:
        return f"q{len(self.queries) + 1}"


# ---------------------------------------------------------------- formatting

def _preview(result) -> str:
    if isinstance(result, pd.DataFrame):
        shown = result.head(MAX_ROWS_SHOWN)
        txt = shown.to_string(max_colwidth=40)
        if len(result) > MAX_ROWS_SHOWN:
            txt += f"\n… {len(result) - MAX_ROWS_SHOWN} more rows ({len(result)} total)"
        return txt
    if isinstance(result, pd.Series):
        shown = result.head(MAX_ROWS_SHOWN)
        txt = shown.to_string()
        if len(result) > MAX_ROWS_SHOWN:
            txt += f"\n… {len(result) - MAX_ROWS_SHOWN} more ({len(result)} total)"
        return txt
    if isinstance(result, (np.generic,)):
        result = result.item()
    return repr(result)[:4000]


def scalar(result):
    """Reduce a query result to one comparable value, if it is one."""
    if isinstance(result, (pd.DataFrame, pd.Series)):
        if result.size != 1:
            raise ValueError(f"Query returns {result.size} values, not one.")
        result = result.to_numpy().ravel()[0]
    if isinstance(result, np.generic):
        result = result.item()
    return result


# ---------------------------------------------------------------- tools

def list_datasets(session: Session) -> str:
    return "\n".join(
        f"- {d.name}: {d.title}. {d.description} Source: {d.source}."
        for d in datasets.REGISTRY.values()
    )


def describe_dataset(session: Session, dataset: str, columns_like: str = "") -> str:
    df = datasets.load(dataset)
    cols = [c for c in df.columns if columns_like.lower() in c.lower()]
    info = pd.DataFrame(
        {
            "dtype": df[cols].dtypes.astype(str),
            "non_null": df[cols].notna().sum(),
            "example": [df[c].dropna().iloc[0] if df[c].notna().any() else None for c in cols],
        }
    )
    head = f"{dataset}: {len(df):,} rows x {df.shape[1]} columns"
    if columns_like:
        head += f" (showing {len(cols)} columns matching '{columns_like}')"
    return head + "\n" + info.to_string(max_colwidth=30)


def run_query(session: Session, dataset: str, expr: str, purpose: str = "") -> str:
    qid = session.next_qid()
    try:
        result = sandbox.evaluate(expr, datasets.load(dataset))
        preview, ok = _preview(result), True
    except Exception as e:  # report every failure back to the model
        preview, ok = f"ERROR {type(e).__name__}: {e}", False
    session.queries[qid] = Query(qid, dataset, expr, purpose, ok, preview)
    return f"[{qid}] {preview}"


def make_chart(
    session: Session,
    query_id: str,
    kind: str,
    title: str,
    x: str = "",
    y: list[str] | None = None,
    y_label: str = "",
) -> str:
    q = session.queries.get(query_id)
    if q is None or not q.ok:
        return f"ERROR: {query_id} is not a successful query."
    data = sandbox.evaluate(q.expr, datasets.load(q.dataset))
    if isinstance(data, pd.Series):
        data = data.to_frame()
    if not isinstance(data, pd.DataFrame):
        return "ERROR: chart needs a table or series result."
    if x:
        data = data.set_index(x)
    cols = y or list(data.select_dtypes("number").columns)
    if not cols:
        return "ERROR: no numeric columns to plot."

    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=120)
    if kind == "line":
        data[cols].plot(ax=ax, linewidth=2)
    elif kind == "bar":
        data[cols].plot.bar(ax=ax, rot=0)
    elif kind == "barh":
        data[cols].plot.barh(ax=ax)
        ax.set_ylabel("")
    elif kind == "scatter":
        if len(cols) < 2:
            return "ERROR: scatter needs two y columns: [x_value, y_value]."
        ax.scatter(data[cols[0]], data[cols[1]], alpha=0.7)
        ax.set_xlabel(cols[0])
        ax.set_ylabel(cols[1])
    else:
        return "ERROR: kind must be line, bar, barh or scatter."
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold")
    if y_label:
        ax.set_ylabel(y_label)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    if kind != "scatter" and len(cols) == 1 and ax.get_legend():
        ax.get_legend().remove()
    fig.text(0.01, 0.01, f"Source: {datasets.REGISTRY[q.dataset].source} · query {query_id}",
             fontsize=7, color="#666")
    fig.tight_layout(rect=(0, 0.03, 1, 1))

    session.out_dir.mkdir(parents=True, exist_ok=True)
    name = f"chart{len(session.charts) + 1}.png"
    fig.savefig(session.out_dir / name)
    plt.close(fig)
    session.charts.append({"file": name, "title": title, "query_id": query_id})
    return f"Saved {name}"


def record_finding(session: Session, claim: str, query_id: str, value, tolerance: float = 0.01) -> str:
    if query_id not in session.queries:
        return f"ERROR: unknown query id {query_id}."
    session.findings.append(Finding(claim, query_id, value, tolerance))
    return f"Finding {len(session.findings)} recorded; it will be re-checked against {query_id}."


def set_plan(session: Session, steps: list[str]) -> str:
    session.plan = steps
    return "Plan saved."


def write_report(session: Session, markdown: str) -> str:
    session.report_md = markdown
    return "Report saved. Stop now."


# ---------------------------------------------------------------- schemas

TOOL_SCHEMAS = [
    {
        "name": "set_plan",
        "description": "Write a short numbered plan before analysing. Call once at the start.",
        "input_schema": {
            "type": "object",
            "properties": {"steps": {"type": "array", "items": {"type": "string"}}},
            "required": ["steps"],
        },
    },
    {
        "name": "list_datasets",
        "description": "List the available datasets with notes on units and quirks.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "describe_dataset",
        "description": "Show columns, types, non-null counts and an example value. "
        "Use columns_like to filter column names (e.g. 'solar').",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset": {"type": "string"},
                "columns_like": {"type": "string"},
            },
            "required": ["dataset"],
        },
    },
    {
        "name": "run_query",
        "description": "Evaluate ONE pandas expression against the dataset, available as `df` "
        "(also `pd`, `np`). No statements, imports, I/O, .query() or .eval(). "
        "Returns a query id like q3 that charts and findings must cite.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset": {"type": "string"},
                "expr": {"type": "string"},
                "purpose": {"type": "string", "description": "Why you are running this."},
            },
            "required": ["dataset", "expr"],
        },
    },
    {
        "name": "make_chart",
        "description": "Plot the result of a successful query. kind: line | bar | barh | scatter.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query_id": {"type": "string"},
                "kind": {"type": "string", "enum": ["line", "bar", "barh", "scatter"]},
                "title": {"type": "string"},
                "x": {"type": "string", "description": "Column to use as the x axis / index."},
                "y": {"type": "array", "items": {"type": "string"}},
                "y_label": {"type": "string"},
            },
            "required": ["query_id", "kind", "title"],
        },
    },
    {
        "name": "record_finding",
        "description": "Record one factual claim. query_id must be a query whose result is a "
        "single value equal to `value` (numbers within `tolerance`, relative). "
        "Findings are re-run and checked independently before the report is published.",
        "input_schema": {
            "type": "object",
            "properties": {
                "claim": {"type": "string"},
                "query_id": {"type": "string"},
                "value": {"type": ["number", "string"]},
                "tolerance": {"type": "number"},
            },
            "required": ["claim", "query_id", "value"],
        },
    },
    {
        "name": "write_report",
        "description": "Write the final markdown report (headline, findings, caveats). "
        "Reference charts as ![title](chartN.png). Call last.",
        "input_schema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
]

TOOL_FUNCS = {
    "set_plan": set_plan,
    "list_datasets": list_datasets,
    "describe_dataset": describe_dataset,
    "run_query": run_query,
    "make_chart": make_chart,
    "record_finding": record_finding,
    "write_report": write_report,
}


def call_tool(session: Session, name: str, args: dict) -> str:
    fn = TOOL_FUNCS.get(name)
    if fn is None:
        return f"ERROR: unknown tool {name}"
    try:
        return fn(session, **args)
    except TypeError as e:
        return f"ERROR: bad arguments for {name}: {e}"
    except Exception as e:
        return f"ERROR {type(e).__name__}: {e}"


def dump_json(obj) -> str:
    return json.dumps(obj, indent=2, default=str)
