"""Reproducible case studies.

These scripts drive the SAME tool layer the agent uses (run_query, make_chart,
record_finding, verifier, report), just with the steps written out by hand.
So they run without an API key, give identical output every time, and show
exactly what a good agent run looks like. `datasleuth ask` runs the live agent.

    python -m casestudies.run_casestudies
"""

from __future__ import annotations

import shutil
from pathlib import Path

from datasleuth import report
from datasleuth.tools import (
    Session, make_chart, record_finding, run_query, scalar, set_plan,
)
from datasleuth import datasets, sandbox
from datasleuth.verify import verify

OUT = Path(__file__).resolve().parent.parent / "outputs"


def value(session: Session, qid: str):
    q = session.queries[qid]
    return scalar(sandbox.evaluate(q.expr, datasets.load(q.dataset)))


def q(session: Session, dataset: str, expr: str, purpose: str) -> str:
    out = run_query(session, dataset, expr, purpose)
    qid = out.split("]")[0][1:]
    if not session.queries[qid].ok:
        raise RuntimeError(out)
    return qid


# ---------------------------------------------------------------- 1. CO2

def india_co2() -> None:
    question = "How do India's CO2 emissions compare with China, the US and the world?"
    s = Session(out_dir=OUT / "01-india-co2")
    set_plan(s, [
        "Check units and that 'World' is an aggregate row, not a country.",
        "Compare 2025 per-person emissions for India, China, US, World.",
        "Measure how India's total changed since 2000.",
        "Compare India's share of this year's vs all-time (cumulative) emissions.",
    ])
    peers = '["India", "China", "United States", "World"]'
    q_peers = q(s, "co2", f'df[(df.year == 2025) & df.country.isin({peers})]'
                f'.set_index("country")["co2_per_capita"].sort_values()',
                "2025 per-capita emissions, tonnes/person")
    q_in = q(s, "co2", 'df[(df.country == "India") & (df.year == 2025)]["co2_per_capita"]', "India 2025")
    q_wd = q(s, "co2", 'df[(df.country == "World") & (df.year == 2025)]["co2_per_capita"]', "World 2025")
    q_us = q(s, "co2", 'df[(df.country == "United States") & (df.year == 2025)]["co2_per_capita"]', "US 2025")
    q_growth = q(s, "co2", 'df[(df.country == "India") & (df.year == 2025)]["co2"].iloc[0]'
                 ' / df[(df.country == "India") & (df.year == 2000)]["co2"].iloc[0]',
                 "India total in 2025 relative to 2000")
    q_share = q(s, "co2", 'df[(df.country == "India") & (df.year == 2025)]["share_global_co2"]',
                "India % of world emissions in 2025")
    q_cum = q(s, "co2", 'df[(df.country == "India") & (df.year == 2025)]["share_global_cumulative_co2"]',
              "India % of all CO2 ever emitted")
    q_rank = q(s, "co2", 'df[(df.year == 2025) & df.iso_code.notna() & ~df.iso_code.str.startswith("OWID", na=False)]'
               '.set_index("country")["co2"].rank(ascending=False)["India"]',
               "India's rank by total emissions among countries (aggregates excluded)")
    q_trend = q(s, "co2", 'df[df.country.isin(["India", "China", "United States", "World"]) & (df.year >= 1990)]'
                '.pivot(index="year", columns="country", values="co2_per_capita")',
                "Per-capita trend since 1990")
    q_cmp = q(s, "co2", f'df[(df.year == 2025) & df.country.isin({peers})]'
              '.set_index("country")[["share_global_co2", "share_global_cumulative_co2"]]'
              '.drop("World").rename(columns={"share_global_co2": "Share of 2025 emissions", '
              '"share_global_cumulative_co2": "Share of all emissions since 1750"})',
              "Share of today's vs all-time emissions")

    make_chart(s, q_trend, "line", "CO2 per person since 1990", y_label="tonnes per person")
    make_chart(s, q_cmp, "bar", "Share of world CO2: this year vs all time", y_label="% of world")

    v = {k: value(s, k) for k in [q_in, q_wd, q_us, q_growth, q_share, q_cum, q_rank]}
    record_finding(s, f"India ranked #{v[q_rank]:.0f} among countries by total CO2 in 2025.", q_rank, v[q_rank])
    record_finding(s, f"In 2025 an average person in India emitted {v[q_in]:.2f} t of CO2.", q_in, v[q_in])
    record_finding(s, f"The world average was {v[q_wd]:.2f} t per person.", q_wd, v[q_wd])
    record_finding(s, f"The US average was {v[q_us]:.1f} t per person, about "
                   f"{v[q_us] / v[q_in]:.1f}x India's.", q_us, v[q_us])
    record_finding(s, f"India's total emissions grew {v[q_growth]:.2f}x between 2000 and 2025.",
                   q_growth, v[q_growth])
    record_finding(s, f"India produced {v[q_share]:.1f}% of world CO2 in 2025 …", q_share, v[q_share])
    record_finding(s, f"… but only {v[q_cum]:.1f}% of all CO2 emitted since 1750.", q_cum, v[q_cum])

    s.report_md = f"""**Headline:** India is the world's #{v[q_rank]:.0f} emitter in total, but per person it
emits **{v[q_in]:.1f} t**, under half the world average ({v[q_wd]:.1f} t) and about a seventh of the US
({v[q_us]:.1f} t). Its emissions have grown **{v[q_growth]:.1f}x since 2000**.

![CO2 per person since 1990](chart1.png)

The gap between "this year" and "all time" is the key nuance: India makes {v[q_share]:.1f}% of today's
emissions but has caused only {v[q_cum]:.1f}% of the CO2 that has built up since 1750.

![Share of world CO2: this year vs all time](chart2.png)

**Caveats.** Figures are territorial emissions from fossil fuels and industry (land use excluded).
The latest year in Global Carbon Project data is often a preliminary estimate. Per-person averages
hide large differences within countries."""
    _finish(s, question)


# ---------------------------------------------------------------- 2. energy

def india_solar() -> None:
    question = "How fast is solar growing in India's electricity, and how dominant is coal still?"
    s = Session(out_dir=OUT / "02-india-solar")
    set_plan(s, [
        "Find the electricity-share columns and check they are % of generation.",
        "Track solar, wind and coal shares for India since 2010.",
        "Measure solar's growth from 2015 to 2025, in share and in TWh.",
        "Check how coal's share moved over the same period.",
    ])
    india = 'df[df.country == "India"].set_index("year")'
    q_mix = q(s, "energy", f'{india}.loc[2010:2025, ["coal_share_elec", "solar_share_elec", '
              '"wind_share_elec", "hydro_share_elec"]]'
              '.rename(columns=lambda c: c.split("_")[0].title())', "Electricity mix since 2010, % of generation")
    q_s25 = q(s, "energy", f'{india}.loc[2025, "solar_share_elec"]', "Solar share 2025")
    q_s15 = q(s, "energy", f'{india}.loc[2015, "solar_share_elec"]', "Solar share 2015")
    q_twh = q(s, "energy", f'{india}.loc[2025, "solar_electricity"] / {india}.loc[2015, "solar_electricity"]',
              "Solar generation growth 2015→2025 (TWh ratio)")
    q_c25 = q(s, "energy", f'{india}.loc[2025, "coal_share_elec"]', "Coal share 2025")
    q_c15 = q(s, "energy", f'{india}.loc[2015, "coal_share_elec"]', "Coal share 2015")
    q_gen = q(s, "energy", f'{india}.loc[2025, "electricity_generation"] / {india}.loc[2015, "electricity_generation"]',
              "Total generation growth 2015→2025")
    q_new = q(s, "energy", f'({india}.loc[2025, "coal_electricity"] - {india}.loc[2015, "coal_electricity"])'
              f' / ({india}.loc[2025, "electricity_generation"] - {india}.loc[2015, "electricity_generation"]) * 100',
              "Share of the extra generation since 2015 that came from coal, %")
    q_jump = q(s, "energy", f'{india}.loc[2025, "solar_share_elec"] - {india}.loc[2024, "solar_share_elec"]',
               "Solar share change in the last year, percentage points")
    q_maxjump = q(s, "energy", f'{india}["solar_share_elec"].diff().idxmax()',
                  "Year with the biggest one-year rise in solar share")

    make_chart(s, q_mix, "line", "India's electricity mix", y_label="% of generation")

    v = {k: value(s, k) for k in [q_s25, q_s15, q_twh, q_c25, q_c15, q_jump, q_gen, q_new]}
    record_finding(s, f"Solar made {v[q_s25]:.1f}% of India's electricity in 2025, up from {v[q_s15]:.1f}% in 2015.",
                   q_s25, v[q_s25])
    record_finding(s, f"Solar generation grew {v[q_twh]:.0f}x in TWh over those ten years.", q_twh, v[q_twh])
    record_finding(s, f"Solar's share rose {v[q_jump]:.1f} points in 2025 alone …", q_jump, v[q_jump])
    record_finding(s, "… its biggest one-year rise on record.", q_maxjump, 2025)
    record_finding(s, f"Coal still made {v[q_c25]:.1f}% of India's electricity in 2025.", q_c25, v[q_c25])
    record_finding(s, f"Coal's share in 2015 was {v[q_c15]:.1f}%.", q_c15, v[q_c15])
    record_finding(s, f"Total generation grew {v[q_gen]:.2f}x from 2015 to 2025 …", q_gen, v[q_gen])
    record_finding(s, f"… and {v[q_new]:.0f}% of that extra electricity came from coal.", q_new, v[q_new])

    s.report_md = f"""**Headline:** Solar went from a rounding error to **{v[q_s25]:.1f}%** of India's electricity in ten
years, a **{v[q_twh]:.0f}x** rise in output. But coal still generates **{v[q_c25]:.0f}%**, down only
{v[q_c15] - v[q_c25]:.0f} points from 2015, because total generation also grew {(v[q_gen] - 1) * 100:.0f}% over the
same years and coal supplied {v[q_new]:.0f}% of that extra electricity.

![India's electricity mix](chart1.png)

**Caveats.** Shares are of generation, not installed capacity (solar capacity looks bigger because
panels only produce in daylight). The latest year may be revised."""
    _finish(s, question)


# ---------------------------------------------------------------- 3. grads

def majors_pay() -> None:
    question = "Which majors pay recent US graduates most, and is a higher share of women linked to lower pay?"
    s = Session(out_dir=OUT / "03-majors-pay")
    set_plan(s, [
        "Check what Median means (full-time workers under 28) and look at Sample_size.",
        "Rank major categories by the median of their majors' median pay.",
        "Correlate ShareWomen with Median, then repeat on majors with 30+ respondents.",
        "Write caveats: correlation, survey years, small samples.",
    ])
    q_cat = q(s, "grads", 'df.groupby("Major_category")["Median"].median().sort_values().tail(8)',
              "Median pay by category (median of majors)")
    q_top = q(s, "grads", 'df.groupby("Major_category")["Median"].median().max()', "Top category pay")
    q_topname = q(s, "grads", 'df.groupby("Major_category")["Median"].median().idxmax()', "Top category name")
    q_low = q(s, "grads", 'df.groupby("Major_category")["Median"].median().min()', "Lowest category pay")
    q_r = q(s, "grads", 'df["ShareWomen"].corr(df["Median"])', "Correlation, all majors")
    q_r30 = q(s, "grads", 'df[df.Sample_size >= 30]["ShareWomen"].corr(df[df.Sample_size >= 30]["Median"])',
              "Correlation, majors with 30+ respondents")
    q_n30 = q(s, "grads", '(df.Sample_size >= 30).sum()', "How many majors have 30+ respondents")
    q_sc = q(s, "grads", 'df[["ShareWomen", "Median"]].dropna()', "Points for the scatter")

    make_chart(s, q_cat, "barh", "Median early-career pay by major category (top 8)", y_label="")
    make_chart(s, q_sc, "scatter", "Share of women vs median pay, one dot per major", y_label="Median pay (USD)")

    v = {k: value(s, k) for k in [q_top, q_low, q_r, q_r30, q_n30]}
    record_finding(s, "Engineering is the best-paid major category …", q_topname, "Engineering")
    record_finding(s, f"… with a typical median of ${v[q_top]:,.0f}.", q_top, v[q_top])
    record_finding(s, f"The lowest category's typical median was ${v[q_low]:,.0f}.", q_low, v[q_low])
    record_finding(s, f"Across majors, share of women and median pay correlate at r = {v[q_r]:.2f}.", q_r, v[q_r])
    record_finding(s, f"The link holds (r = {v[q_r30]:.2f}) on the {v[q_n30]} majors with 30+ respondents.",
                   q_r30, v[q_r30])

    s.report_md = f"""**Headline:** Engineering leads at **${v[q_top]:,.0f}** typical median pay. Majors with more women
pay less: the correlation is a strong **r = {v[q_r]:.2f}**, and it barely moves (r = {v[q_r30]:.2f}) when
small-sample majors are dropped.

![Median early-career pay by major category (top 8)](chart1.png)

![Share of women vs median pay, one dot per major](chart2.png)

**Caveats.** This is correlation across majors, not proof that any person is paid less for being a
woman; it mixes occupational sorting with pay gaps. Data is US Census ACS 2010-2012, full-time
workers under 28, so levels are dated and not inflation-adjusted."""
    _finish(s, question)


def _finish(s: Session, question: str) -> None:
    ok, total = verify(s)
    report.save(s, question)
    print(f"✓ {s.out_dir.name}: {ok}/{total} findings verified, {len(s.charts)} charts")
    if ok != total:
        raise SystemExit("A case-study finding failed verification.")


if __name__ == "__main__":
    if OUT.exists():
        shutil.rmtree(OUT)
    india_co2()
    india_solar()
    majors_pay()
