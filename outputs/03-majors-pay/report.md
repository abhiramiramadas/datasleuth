# Which majors pay recent US graduates most, and is a higher share of women linked to lower pay?

**Headline:** Engineering leads at **$57,000** typical median pay. Majors with more women
pay less: the correlation is a strong **r = -0.62**, and it barely moves (r = -0.58) when
small-sample majors are dropped.

![Median early-career pay by major category (top 8)](chart1.png)

![Share of women vs median pay, one dot per major](chart2.png)

**Caveats.** This is correlation across majors, not proof that any person is paid less for being a
woman; it mixes occupational sorting with pay gaps. Data is US Census ACS 2010-2012, full-time
workers under 28, so levels are dated and not inflation-adjusted.

## Findings, independently re-checked

1. Engineering is the best-paid major category … — ✅ verified (`q3`). Re-run gives 'Engineering'.
2. … with a typical median of $57,000. — ✅ verified (`q2`). Re-run gives 57000.0.
3. The lowest category's typical median was $30,000. — ✅ verified (`q4`). Re-run gives 30000.0.
4. Across majors, share of women and median pay correlate at r = -0.62. — ✅ verified (`q5`). Re-run gives -0.6186897512131612.
5. The link holds (r = -0.58) on the 141 majors with 30+ respondents. — ✅ verified (`q6`). Re-run gives -0.5751372213866299.

## Plan

1. Check what Median means (full-time workers under 28) and look at Sample_size.
2. Rank major categories by the median of their majors' median pay.
3. Correlate ShareWomen with Median, then repeat on majors with 30+ respondents.
4. Write caveats: correlation, survey years, small samples.

## Every query that was run

| id | dataset | expression | purpose |
|---|---|---|---|
| q1 | grads | `df.groupby("Major_category")["Median"].median().sort_values().tail(8)` | Median pay by category (median of majors) |
| q2 | grads | `df.groupby("Major_category")["Median"].median().max()` | Top category pay |
| q3 | grads | `df.groupby("Major_category")["Median"].median().idxmax()` | Top category name |
| q4 | grads | `df.groupby("Major_category")["Median"].median().min()` | Lowest category pay |
| q5 | grads | `df["ShareWomen"].corr(df["Median"])` | Correlation, all majors |
| q6 | grads | `df[df.Sample_size >= 30]["ShareWomen"].corr(df[df.Sample_size >= 30]["Median"])` | Correlation, majors with 30+ respondents |
| q7 | grads | `(df.Sample_size >= 30).sum()` | How many majors have 30+ respondents |
| q8 | grads | `df[["ShareWomen", "Median"]].dropna()` | Points for the scatter |

## Data

- **Recent college graduates by major (US)**: FiveThirtyEight / American Community Survey 2010-2012, CC BY 4.0. sha256 `754566bc1b3717e0…`
