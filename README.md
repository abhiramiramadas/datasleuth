# DataSleuth 🔎

**An analytics agent that checks its own work.**

Most "chat with your data" tools let a language model write a number and hope it's right.
DataSleuth doesn't trust the model. Claude plans the analysis and runs pandas queries on real
datasets. Every number in the final report then gets **re-run by an independent checker** before
it's published. If a claim doesn't match the data, the agent is told why and must fix it or drop it.

```
$ python -m casestudies.run_casestudies
✓ 01-india-co2: 7/7 findings verified, 2 charts
✓ 02-india-solar: 8/8 findings verified, 1 charts
✓ 03-majors-pay: 5/5 findings verified, 2 charts
```

## What it found

These come from three reproducible case studies ([`outputs/`](outputs)). Every number below
passed the checker.

| Question | Headline | Report |
|---|---|---|
| How do India's CO2 emissions compare? | India is the world's **#3** emitter in total, but at **2.2 t per person** it's under half the world average (4.7 t) and about a seventh of the US (14.5 t). India makes 8.2% of today's emissions but only 3.7% of all CO2 since 1750. | [01-india-co2](outputs/01-india-co2/report.md) |
| How fast is solar growing in India? | Solar output grew **28x** in ten years, to **9.4%** of electricity. Coal still makes **71%**, because total generation grew 59% and coal supplied 61% of the extra. | [02-india-solar](outputs/02-india-solar/report.md) |
| Which majors pay graduates most? | Engineering leads at **$57,000** typical median pay. Majors with more women pay less (**r = −0.62**), and the link holds when small-sample majors are dropped. | [03-majors-pay](outputs/03-majors-pay/report.md) |

<p>
  <img src="outputs/02-india-solar/chart1.png" width="49%" alt="India's electricity mix since 2010">
  <img src="outputs/01-india-co2/chart2.png" width="49%" alt="Share of world CO2: this year vs all time">
</p>

## How it works

```mermaid
flowchart LR
    Q([Question]) --> P[Plan<br/><sub>set_plan</sub>]
    P --> A{{Claude<br/>tool-use loop}}
    A -->|describe_dataset| D[(Pinned datasets<br/><sub>commit + SHA-256</sub>)]
    A -->|run_query| S[Sandbox<br/><sub>AST-whitelisted pandas</sub>]
    S --> D
    A -->|make_chart| C[Charts]
    A -->|record_finding<br/>claim + query id + value| F[Findings]
    A -->|write_report| V[Checker<br/><sub>re-runs every query</sub>]
    F --> V
    V -->|any claim fails| A
    V -->|all verified| R([report.md<br/>trace.json<br/>transcript.json])
```

| Part | File | What it does |
|---|---|---|
| Agent loop | [`agent.py`](datasleuth/agent.py) | Plain Python around the Anthropic Messages API with tool use. Plan → act → check → revise, with a step limit and a revision budget. No framework, so every step is visible. |
| Tools | [`tools.py`](datasleuth/tools.py) | `set_plan`, `list_datasets`, `describe_dataset`, `run_query`, `make_chart`, `record_finding`, `write_report`. Every query gets an id (`q1`, `q2` …) that charts and findings must cite. |
| Sandbox | [`sandbox.py`](datasleuth/sandbox.py) | The model never gets `exec`. It sends one pandas expression, which is parsed and checked against a whitelist of syntax nodes. Dunder attributes, imports, file I/O, `.eval`/`.query` and in-place mutation are blocked, and there's a timeout. |
| Checker | [`verify.py`](datasleuth/verify.py) | Runs after the model, outside the model. It re-executes each finding's query and compares the result with the claimed value. Failures go back to the agent. |
| Data | [`datasets.py`](datasleuth/datasets.py) | Each dataset is pinned to an exact git commit and SHA-256, so everyone analyses byte-for-byte the same file. A hash mismatch stops the run. |
| Report | [`report.py`](datasleuth/report.py) | Writes `report.md` with verified badges and a table of every query run. Also writes `trace.json` and the full model `transcript.json` with token usage. |

### Design decisions

- **Claims must be provable.** A finding has to cite a query that returns exactly one value. "India
  emitted about 3 billion tonnes" can't be checked; `q6 → 3203.4` can.
- **The checker is not the model.** Self-critique by the same model tends to agree with itself. A
  deterministic re-run doesn't.
- **Expressions, not scripts.** Restricting the model to single pandas expressions keeps each step
  small and auditable, and makes the sandbox a syntax-tree check instead of a container.
- **Reproducible by default.** Pinned data + scripted case studies + CI means the numbers in this
  README are re-verified on every push.

## Datasets

| Name | Data | Source | License |
|---|---|---|---|
| `co2` | CO2 and greenhouse gas emissions, 1750–2025 | [Our World in Data](https://github.com/owid/co2-data) | CC BY 4.0 |
| `energy` | Energy mix and electricity generation | [Our World in Data](https://github.com/owid/energy-data) | CC BY 4.0 |
| `grads` | Earnings and jobs of recent US graduates, by major | [FiveThirtyEight](https://github.com/fivethirtyeight/data/tree/master/college-majors) (ACS 2010–12) | CC BY 4.0 |

## Quick start

```bash
git clone https://github.com/abhiramiramadas/datasleuth && cd datasleuth
pip install -e ".[dev]"
datasleuth fetch                      # downloads ~25 MB and checks hashes

pytest -q                             # 18 offline tests, incl. a full agent run on a fake model
python -m casestudies.run_casestudies # rebuilds outputs/ (no API key needed)

export ANTHROPIC_API_KEY=sk-ant-...
datasleuth ask "Which country cut CO2 per person the most since 2005?"
datasleuth eval                       # 10 questions with known answers
```

Set `DATASLEUTH_MODEL` or pass `--model` to choose the Claude model.

## Evals

[`evals/run_evals.py`](evals/run_evals.py) holds 10 questions whose answers are computed separately
in plain pandas. A question passes only when the agent records a **verified** finding that matches
the truth, so the agent has to be right and prove it. Some questions have traps: the largest
emitter is not the last row when sorted (missing values sort last), and "World" is a row but not a
country.

```bash
python -m evals.run_evals --truth     # see the ground truths without calling the API
```

## Limitations and trade-offs

- **Proof of arithmetic, not of judgement.** The checker proves a number matches a query. It can't prove the query asked the right thing, which is why every query is listed in the report for a human to read.
- **Public datasets only.** The case studies use open data that is clean enough to reason about. Messy company data (duplicates, unclear definitions, missing joins) would need more cleaning tools than the agent has.
- **Speed traded for trust.** Re-running every query to check each number costs extra tool calls and time on every report. That's the right trade for analysis someone acts on, and the wrong one for quick exploration.
- The sandbox protects a local tool. It isn't a security boundary for untrusted users; run it in a
  container if you expose it.
- The checker proves a number matches a query. It can't prove the query asked the right thing.
  That's why every query is listed in the report for a human to read.
- Case studies follow the same tool path as the agent, but their steps are scripted so they're
  reproducible without an API key. They show the pipeline works; they aren't a measure of how well
  the model plans an analysis on its own (the evals cover that).

## License

MIT. Data belongs to its publishers under CC BY 4.0.

## What I learned

**Don't trust a number an AI wrote: re-run it.** Language models can state a wrong number confidently. Here every finding must point to the exact query that produced it, and an independent checker re-runs each query outside the model. If the claim doesn't match, it goes back to be fixed or dropped. The model also never gets to run arbitrary code: each query is checked against a list of allowed syntax first.

More on [View Source](https://abhiramiramadas.github.io/view-source/projects/datasleuth.html), where I explain the tech behind my projects in plain words.
