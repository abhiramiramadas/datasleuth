"""Evals: questions with answers computed independently in plain pandas.

A question passes when the agent records a VERIFIED finding whose value matches
the ground truth. So the agent has to be right AND prove it.

    python -m evals.run_evals            # needs ANTHROPIC_API_KEY
    python -m evals.run_evals --truth    # print ground truths only, no API calls
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pandas as pd

from datasleuth import datasets
from datasleuth.verify import _close


@dataclass
class Case:
    id: str
    question: str
    truth: Callable[[], float | str]
    tolerance: float = 0.02


def _co2() -> pd.DataFrame:
    return datasets.load("co2")


def _energy() -> pd.DataFrame:
    return datasets.load("energy")


def _grads() -> pd.DataFrame:
    return datasets.load("grads")


def _row(df, country, year, col):
    return float(df.loc[(df.country == country) & (df.year == year), col].iloc[0])


CASES = [
    Case("co2-india-pc", "What were India's CO2 emissions per person in 2025, in tonnes?",
         lambda: _row(_co2(), "India", 2025, "co2_per_capita")),
    Case("co2-top-country", "Which country (not region) emitted the most CO2 in total in 2025? "
         "Record the country name as the finding value.",
         lambda: _co2().query("year == 2025 and iso_code.notna() and not iso_code.str.startswith('OWID')",
                              engine="python").dropna(subset=["co2"]).sort_values("co2").country.iloc[-1]),
    Case("co2-us-peak", "In which year did US CO2 emissions per person peak?",
         lambda: int(_co2().loc[_co2().country == "United States"].set_index("year").co2_per_capita.idxmax())),
    Case("co2-india-growth", "By what factor did India's total CO2 emissions grow from 2000 to 2025?",
         lambda: _row(_co2(), "India", 2025, "co2") / _row(_co2(), "India", 2000, "co2")),
    Case("energy-india-solar", "What percentage of India's electricity came from solar in 2025?",
         lambda: _row(_energy(), "India", 2025, "solar_share_elec")),
    Case("energy-india-coal", "What percentage of India's electricity came from coal in 2015?",
         lambda: _row(_energy(), "India", 2015, "coal_share_elec")),
    Case("energy-world-lowcarbon", "What share of world electricity was low-carbon in 2024, in %?",
         lambda: _row(_energy(), "World", 2024, "low_carbon_share_elec")),
    Case("grads-top-major", "Which single major has the highest median pay? Record its name as the value.",
         lambda: _grads().sort_values("Median").Major.iloc[-1]),
    Case("grads-corr", "What is the Pearson correlation between ShareWomen and Median across all majors?",
         lambda: float(_grads().ShareWomen.corr(_grads().Median)), tolerance=0.03),
    Case("grads-cs-unemp", "What is the unemployment rate of the COMPUTER SCIENCE major, as a fraction?",
         lambda: float(_grads().loc[_grads().Major == "COMPUTER SCIENCE", "Unemployment_rate"].iloc[0]),
         tolerance=0.05),
]


def run(model: str | None = None, only: str | None = None, truth_only: bool = False) -> None:
    cases = [c for c in CASES if only in (None, c.id)]
    if truth_only:
        for c in cases:
            print(f"{c.id:<24} {c.truth()!r}")
        return

    from datasleuth.agent import DEFAULT_MODEL, Agent

    agent = Agent(model=model or DEFAULT_MODEL, log=lambda *_: None)
    out_root = Path("runs") / "evals"
    results = []
    for c in cases:
        truth = c.truth()
        session = agent.run(c.question, out_root / c.id)
        verified = [f for f in session.findings if f.status == "verified"]
        passed = any(_close(f.value, truth, c.tolerance) for f in verified)
        results.append({"id": c.id, "passed": passed, "truth": truth,
                        "verified": [f.value for f in verified],
                        "queries": len(session.queries)})
        print(f"{'PASS' if passed else 'FAIL'}  {c.id:<24} truth={truth!r}  "
              f"verified={[f.value for f in verified]}")
    score = sum(r["passed"] for r in results)
    print(f"\n{score}/{len(results)} passed · model {agent.model}")
    (out_root / "results.json").write_text(json.dumps(
        {"model": agent.model, "score": score, "total": len(results), "results": results},
        indent=2, default=str))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model")
    p.add_argument("--only")
    p.add_argument("--truth", action="store_true")
    a = p.parse_args()
    run(a.model, a.only, a.truth)
