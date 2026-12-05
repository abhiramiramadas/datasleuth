"""Tests run offline: the agent loop is driven by a scripted fake model."""

from types import SimpleNamespace

import pandas as pd
import pytest

from datasleuth import datasets, sandbox
from datasleuth.agent import Agent
from datasleuth.tools import Session, record_finding, run_query
from datasleuth.verify import verify


@pytest.fixture(autouse=True)
def tiny_dataset(monkeypatch):
    """Swap in a small in-memory dataset so tests need no download."""
    df = pd.DataFrame({
        "country": ["India", "India", "World", "World"],
        "year": [2000, 2025, 2000, 2025],
        "co2": [1000.0, 3000.0, 25000.0, 39000.0],
    })
    monkeypatch.setitem(datasets._cache, "co2", df)
    yield df


# ---------------------------------------------------------------- sandbox

@pytest.mark.parametrize("expr", [
    "__import__('os').system('echo hi')",
    "df.__class__.__mro__",
    "open('/etc/passwd').read()",
    "df.to_csv('/tmp/x.csv')",
    "pd.read_csv('/etc/passwd')",
    "df.eval('co2 * 2')",
    "pd.io.common.get_handle('/etc/passwd', 'r')",
    "df.drop(columns='co2', inplace=True)",
    "[x for x in df]",
    "np.load('x.npy')",
    "x := 1",
])
def test_sandbox_blocks_escapes(expr):
    with pytest.raises(sandbox.UnsafeExpression):
        sandbox.evaluate(expr, pd.DataFrame({"a": [1]}))


def test_sandbox_allows_normal_pandas(tiny_dataset):
    out = sandbox.evaluate('df[df.country == "India"].set_index("year").co2.pct_change().iloc[-1]', tiny_dataset)
    assert out == pytest.approx(2.0)
    out = sandbox.evaluate('df.groupby("country").co2.apply(lambda s: s.max() - s.min())', tiny_dataset)
    assert out["World"] == 14000


def test_sandbox_cannot_mutate_dataset(tiny_dataset):
    with pytest.raises(sandbox.UnsafeExpression):
        sandbox.evaluate("df.pop('co2')", tiny_dataset)
    assert "co2" in tiny_dataset.columns


# ---------------------------------------------------------------- verifier

def test_verifier_accepts_true_and_rejects_false_claims(tmp_path):
    s = Session(out_dir=tmp_path)
    run_query(s, "co2", 'df[(df.country == "India") & (df.year == 2025)].co2', "India 2025")
    record_finding(s, "India emitted 3000 Mt", "q1", 3000)
    record_finding(s, "India emitted 3500 Mt", "q1", 3500)
    run_query(s, "co2", "df.co2", "many values")
    record_finding(s, "Not a single value", "q2", 1)
    assert verify(s) == (1, 3)
    assert [f.status for f in s.findings] == ["verified", "failed", "failed"]


def test_failed_query_is_reported_not_raised(tmp_path):
    s = Session(out_dir=tmp_path)
    out = run_query(s, "co2", "df.no_such_column", "")
    assert out.startswith("[q1] ERROR")


# ---------------------------------------------------------------- agent loop

class FakeModel:
    """Replays a fixed list of assistant turns, like the Messages API would."""

    def __init__(self, turns):
        self.turns = list(turns)
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        blocks = self.turns.pop(0)
        stop = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
        return SimpleNamespace(content=blocks, stop_reason=stop,
                               usage=SimpleNamespace(input_tokens=10, output_tokens=5))


def tool(i, name, **inp):
    return {"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}


def test_agent_loop_end_to_end_with_revision(tmp_path):
    q = 'df[(df.country == "India") & (df.year == 2025)].co2'
    model = FakeModel([
        [tool(1, "set_plan", steps=["look", "query", "report"])],
        [tool(2, "run_query", dataset="co2", expr=q, purpose="India 2025")],
        [tool(3, "record_finding", claim="India emitted 3200 Mt", query_id="q1", value=3200),
         tool(4, "make_chart", query_id="q1", kind="bar", title="India")],
        [tool(5, "write_report", markdown="India emitted 3200 Mt.")],
        # after the checker rejects 3200, the model fixes the claim
        [tool(6, "record_finding", claim="India emitted 3000 Mt", query_id="q1", value=3000),
         tool(7, "write_report", markdown="India emitted 3000 Mt.")],
    ])
    session = Agent(client=model, log=lambda *_: None).run("How much did India emit?", tmp_path)

    assert [f.status for f in session.findings] == ["verified"]
    assert session.report_md == "India emitted 3000 Mt."
    report = (tmp_path / "report.md").read_text()
    assert "✅ verified" in report and "3200" not in report
    assert (tmp_path / "chart1.png").exists()
    assert (tmp_path / "trace.json").exists() and (tmp_path / "transcript.json").exists()
    # the checker's feedback reached the model in the same user turn as the tool results
    messages = model.calls[-1]["messages"]
    assert all(a["role"] != b["role"] for a, b in zip(messages, messages[1:])), "roles must alternate"
    feedback = [m for m in messages if m["role"] == "user" and isinstance(m["content"], list)
                and any(b.get("type") == "text" and "rejected" in b["text"] for b in m["content"])]
    assert len(feedback) == 1 and feedback[0]["content"][0]["type"] == "tool_result"


def test_agent_stops_at_step_limit(tmp_path):
    turns = [[tool(i, "list_datasets")] for i in range(5)]
    session = Agent(client=FakeModel(turns), max_steps=3, log=lambda *_: None).run("loop", tmp_path)
    assert session.report_md is None
    assert (tmp_path / "report.md").exists()


# ---------------------------------------------------------------- registry

def test_every_dataset_is_pinned_to_a_commit_and_hash():
    for d in datasets.REGISTRY.values():
        assert len(d.sha256) == 64
        commit = d.url.split("/")[5]
        assert len(commit) == 40, f"{d.name} url is not pinned to a commit"
