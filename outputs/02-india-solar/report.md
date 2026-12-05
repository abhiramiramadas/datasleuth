# How fast is solar growing in India's electricity, and how dominant is coal still?

**Headline:** Solar went from a rounding error to **9.4%** of India's electricity in ten
years, a **28x** rise in output. But coal still generates **71%**, down only
6 points from 2015, because total generation also grew 59% over the
same years and coal supplied 61% of that extra electricity.

![India's electricity mix](chart1.png)

**Caveats.** Shares are of generation, not installed capacity (solar capacity looks bigger because
panels only produce in daylight). The latest year may be revised.

## Findings, independently re-checked

1. Solar made 9.4% of India's electricity in 2025, up from 0.5% in 2015. — ✅ verified (`q2`). Re-run gives 9.415.
2. Solar generation grew 28x in TWh over those ten years. — ✅ verified (`q4`). Re-run gives 27.643159379407617.
3. Solar's share rose 2.4 points in 2025 alone … — ✅ verified (`q9`). Re-run gives 2.389999999999999.
4. … its biggest one-year rise on record. — ✅ verified (`q10`). Re-run gives 2025.
5. Coal still made 70.8% of India's electricity in 2025. — ✅ verified (`q5`). Re-run gives 70.818.
6. Coal's share in 2015 was 76.8%. — ✅ verified (`q6`). Re-run gives 76.803.
7. Total generation grew 1.59x from 2015 to 2025 … — ✅ verified (`q7`). Re-run gives 1.5883286534000733.
8. … and 61% of that extra electricity came from coal. — ✅ verified (`q8`). Re-run gives 60.645362108321244.

## Plan

1. Find the electricity-share columns and check they are % of generation.
2. Track solar, wind and coal shares for India since 2010.
3. Measure solar's growth from 2015 to 2025, in share and in TWh.
4. Check how coal's share moved over the same period.

## Every query that was run

| id | dataset | expression | purpose |
|---|---|---|---|
| q1 | energy | `df[df.country == "India"].set_index("year").loc[2010:2025, ["coal_share_elec", "solar_share_elec", "wind_share_elec", "hydro_share_elec"]].rename(columns=lambda c: c.split("_")[0].title())` | Electricity mix since 2010, % of generation |
| q2 | energy | `df[df.country == "India"].set_index("year").loc[2025, "solar_share_elec"]` | Solar share 2025 |
| q3 | energy | `df[df.country == "India"].set_index("year").loc[2015, "solar_share_elec"]` | Solar share 2015 |
| q4 | energy | `df[df.country == "India"].set_index("year").loc[2025, "solar_electricity"] / df[df.country == "India"].set_index("year").loc[2015, "solar_electricity"]` | Solar generation growth 2015→2025 (TWh ratio) |
| q5 | energy | `df[df.country == "India"].set_index("year").loc[2025, "coal_share_elec"]` | Coal share 2025 |
| q6 | energy | `df[df.country == "India"].set_index("year").loc[2015, "coal_share_elec"]` | Coal share 2015 |
| q7 | energy | `df[df.country == "India"].set_index("year").loc[2025, "electricity_generation"] / df[df.country == "India"].set_index("year").loc[2015, "electricity_generation"]` | Total generation growth 2015→2025 |
| q8 | energy | `(df[df.country == "India"].set_index("year").loc[2025, "coal_electricity"] - df[df.country == "India"].set_index("year").loc[2015, "coal_electricity"]) / (df[df.country == "India"].set_index("year").loc[2025, "electricity_generation"] - df[df.country == "India"].set_index("year").loc[2015, "electricity_generation"]) * 100` | Share of the extra generation since 2015 that came from coal, % |
| q9 | energy | `df[df.country == "India"].set_index("year").loc[2025, "solar_share_elec"] - df[df.country == "India"].set_index("year").loc[2024, "solar_share_elec"]` | Solar share change in the last year, percentage points |
| q10 | energy | `df[df.country == "India"].set_index("year")["solar_share_elec"].diff().idxmax()` | Year with the biggest one-year rise in solar share |

## Data

- **Energy mix and electricity generation**: Our World in Data (github.com/owid/energy-data), CC BY 4.0. sha256 `266f2e2baad79753…`
