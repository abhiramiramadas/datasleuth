# How do India's CO2 emissions compare with China, the US and the world?

**Headline:** India is the world's #3 emitter in total, but per person it
emits **2.2 t**, under half the world average (4.7 t) and about a seventh of the US
(14.5 t). Its emissions have grown **3.3x since 2000**.

![CO2 per person since 1990](chart1.png)

The gap between "this year" and "all time" is the key nuance: India makes 8.2% of today's
emissions but has caused only 3.7% of the CO2 that has built up since 1750.

![Share of world CO2: this year vs all time](chart2.png)

**Caveats.** Figures are territorial emissions from fossil fuels and industry (land use excluded).
The latest year in Global Carbon Project data is often a preliminary estimate. Per-person averages
hide large differences within countries.

## Findings, independently re-checked

1. India ranked #3 among countries by total CO2 in 2025. — ✅ verified (`q8`). Re-run gives 3.0.
2. In 2025 an average person in India emitted 2.19 t of CO2. — ✅ verified (`q2`). Re-run gives 2.188.
3. The world average was 4.74 t per person. — ✅ verified (`q3`). Re-run gives 4.737.
4. The US average was 14.5 t per person, about 6.6x India's. — ✅ verified (`q4`). Re-run gives 14.5.
5. India's total emissions grew 3.34x between 2000 and 2025. — ✅ verified (`q5`). Re-run gives 3.337534850574904.
6. India produced 8.2% of world CO2 in 2025 … — ✅ verified (`q6`). Re-run gives 8.215.
7. … but only 3.7% of all CO2 emitted since 1750. — ✅ verified (`q7`). Re-run gives 3.667.

## Plan

1. Check units and that 'World' is an aggregate row, not a country.
2. Compare 2025 per-person emissions for India, China, US, World.
3. Measure how India's total changed since 2000.
4. Compare India's share of this year's vs all-time (cumulative) emissions.

## Every query that was run

| id | dataset | expression | purpose |
|---|---|---|---|
| q1 | co2 | `df[(df.year == 2025) & df.country.isin(["India", "China", "United States", "World"])].set_index("country")["co2_per_capita"].sort_values()` | 2025 per-capita emissions, tonnes/person |
| q2 | co2 | `df[(df.country == "India") & (df.year == 2025)]["co2_per_capita"]` | India 2025 |
| q3 | co2 | `df[(df.country == "World") & (df.year == 2025)]["co2_per_capita"]` | World 2025 |
| q4 | co2 | `df[(df.country == "United States") & (df.year == 2025)]["co2_per_capita"]` | US 2025 |
| q5 | co2 | `df[(df.country == "India") & (df.year == 2025)]["co2"].iloc[0] / df[(df.country == "India") & (df.year == 2000)]["co2"].iloc[0]` | India total in 2025 relative to 2000 |
| q6 | co2 | `df[(df.country == "India") & (df.year == 2025)]["share_global_co2"]` | India % of world emissions in 2025 |
| q7 | co2 | `df[(df.country == "India") & (df.year == 2025)]["share_global_cumulative_co2"]` | India % of all CO2 ever emitted |
| q8 | co2 | `df[(df.year == 2025) & df.iso_code.notna() & ~df.iso_code.str.startswith("OWID", na=False)].set_index("country")["co2"].rank(ascending=False)["India"]` | India's rank by total emissions among countries (aggregates excluded) |
| q9 | co2 | `df[df.country.isin(["India", "China", "United States", "World"]) & (df.year >= 1990)].pivot(index="year", columns="country", values="co2_per_capita")` | Per-capita trend since 1990 |
| q10 | co2 | `df[(df.year == 2025) & df.country.isin(["India", "China", "United States", "World"])].set_index("country")[["share_global_co2", "share_global_cumulative_co2"]].drop("World").rename(columns={"share_global_co2": "Share of 2025 emissions", "share_global_cumulative_co2": "Share of all emissions since 1750"})` | Share of today's vs all-time emissions |

## Data

- **CO2 and greenhouse gas emissions**: Our World in Data (github.com/owid/co2-data), CC BY 4.0. sha256 `300fb68fe6b0d514…`
