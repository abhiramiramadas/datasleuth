"""Command line: `datasleuth fetch`, `datasleuth ask`, `datasleuth eval`."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from . import datasets


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "run"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="datasleuth", description="An analytics agent that checks its own work.")
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="Download the pinned datasets and verify their hashes.")
    f.add_argument("--force", action="store_true")

    a = sub.add_parser("ask", help="Ask a question; writes report.md, charts and a trace.")
    a.add_argument("question")
    a.add_argument("--out", type=Path, help="Output folder (default: runs/<slug>)")
    a.add_argument("--model", help="Claude model id (default: $DATASLEUTH_MODEL or claude-sonnet-5-5)")
    a.add_argument("--max-steps", type=int, default=30)

    e = sub.add_parser("eval", help="Score the agent on questions with known answers.")
    e.add_argument("--model")
    e.add_argument("--only", help="Run one eval id")

    args = p.parse_args(argv)

    if args.cmd == "fetch":
        for name in datasets.REGISTRY:
            path = datasets.fetch(name, force=args.force)
            print(f"✓ {name:<7} {path} (sha256 ok)")
    elif args.cmd == "ask":
        from .agent import DEFAULT_MODEL, Agent

        out = args.out or Path("runs") / _slug(args.question)
        agent = Agent(model=args.model or DEFAULT_MODEL, max_steps=args.max_steps)
        print(f"DataSleuth · {agent.model}\n? {args.question}")
        agent.run(args.question, out)
        print(f"Report: {out / 'report.md'}")
    elif args.cmd == "eval":
        from evals.run_evals import run

        run(model=args.model, only=args.only)


if __name__ == "__main__":
    main()
