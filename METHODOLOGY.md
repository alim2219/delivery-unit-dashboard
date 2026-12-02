# Methodology

This page explains, in plain English, how the dashboard reaches each judgement. The code that implements it is in `src/delivery_unit/analysis/`, and every rule here has tests in `tests/analysis/`.

## 1. Status (RAG)

Every rated target gets one status from a single rule.

1. **Met / Not met.** If the deadline has passed, we compare the value at the deadline with the target. If the target has already been reached before its deadline, the status is Met.
2. Otherwise we work out the **pace ratio**:

   > pace ratio = recent pace ÷ pace needed

   - *Pace needed* is the change per month required to get from the latest figure to the target by the deadline.
   - *Recent pace* is the average change per month over the last 12 months. For series shorter than that, it covers the whole series.

| Pace ratio | Status | Meaning |
|---|---|---|
| 1.0 or more | **On track** (green) | At the recent pace, the target will be reached on time. |
| 0.8 to just under 1.0 | **At risk** (amber) | Close, but slightly too slow. |
| Below 0.8, or moving away from the target | **Off track** (red) | At the recent pace, the target will not be reached on time. |

Targets without a published number (net migration and NHS waiting list size) are **Not rated**. They show their direction of travel against a year earlier instead. "Little changed" means a change of less than 1%.

**Why this rule:** it can be said in one sentence, it works the same way for every metric (including series with only a few data points), and it connects directly to the "What would it take?" panel. The forecast is shown alongside it as a cross-check, not used for the rating.

**Limitations:** the rule assumes progress continues at a steady rate. It doesn't know about planned step changes, such as funding that starts in a particular year. Treat it as a prompt for questions, not a verdict.

## 2. "What would it take?"

The detail page lets you change the target level and the deadline. For each choice it shows:

- the change per month needed from the latest figure to reach that level by that date;
- how that compares with the last 12 months' pace, both as a ratio and in words ("about twice the recent pace").

Rates are per average month (365.25 ÷ 12 days).

## 3. Forecasts

Forecasts are deliberately simple, so that anyone can explain them. They only use a series' own past values, never other data.

| Series | Model | In plain English |
|---|---|---|
| NHS: share waiting under 18 weeks | Straight-line trend **or** damped-trend exponential smoothing, whichever was more accurate in the backtest (below). The straight line is kept unless smoothing is at least 10% more accurate. | Continue the recent trend, or let it level off gradually. |
| Housing: homes since July 2024 | Seasonal exponential smoothing on monthly completions (last 5 years), added up to a running total. 2,000 simulated paths give the bands. | Each future month delivers what recent years delivered in that month. |
| Neighbourhood policing | **No statistical forecast.** The series has fewer than 8 data points. | The chart instead shows "if the last 12 months' pace continues" and the government's own milestones. |
| Net migration | **No forecast.** | It is a heavily revised rolling 12-month total, and a straight line through the recent fall would go below zero. The ONS's own uncertainty range is shown instead. |

Shaded bands are **80% and 95% prediction intervals**: the range the figure is expected to fall in 8 or 19 times out of 20, if the past pattern continues. Real outcomes depend on policy and events that no trend model can see.

### Backtest

To choose the NHS model, and to show how much a forecast can be trusted, we re-run each model as if standing at each of the last 24 months. Each run uses only the data available then, and we record how far off it would have been 6 and 12 months later. The mean absolute errors are saved to `data/processed/backtest.parquet` and shown on the detail page.

## 4. Housing: rebuilding MHCLG's estimate

MHCLG publishes an estimate of net additional homes since Parliament first met (9 July 2024). We rebuild it from the published inputs, following MHCLG's stated method:

1. **Complete financial years** use annual net additional dwellings (Live Table 118). 2024-25 is cut at 9 July 2024 using the weekly pattern of new-home Energy Performance Certificates (EPCs).
2. **After the latest complete year**, we use quarterly new-home EPC lodgements (table NB1) for complete quarters, then weekly lodgements. Each is reduced by the 5-year ratio of demolitions to new-home EPCs.

The pipeline compares our total with MHCLG's latest published figure and **fails if they differ by more than 1%**. In the 26 November 2026 release, MHCLG estimated 478,500 homes up to 22 November 2026, and our rebuild gives 478,749 (+0.05%). The overview card shows MHCLG's own figure. The rebuilt weekly series feeds the charts, pace and forecast.

## 4b. Neighbourhood policing: what is counted

The target is 13,000 additional neighbourhood policing personnel, measured from 31 March 2025. The dashboard uses the Home Office's own measure, from the neighbourhood policing tables published with each *Police workforce, England and Wales* release:

- **Tables:** NHP1 (the 31 March 2025 baseline) and NHP3 (the count at each later date), England and Wales row (code `K04000001`).
- **Columns:** `Total (FTE)`, `Total police officers (FTE)` and `Total PCSOs (FTE)`. The September 2025 release labels them `Total (including those in training)` and so on.
- **Who is included:** full-time equivalent police officers and PCSOs whose primary role is neighbourhood policing, under the CIPFA Police Objective Analysis definition (Neighbourhood Policing Teams and Safer Neighbourhood Teams). Officers and PCSOs in training who are destined for neighbourhood roles also count.
- **Who is not included:** special constables, who have no contracted hours. The Home Office does not count them in this measure, although the original pledge wording mentions them. Total officer numbers (table H5) appear only as context and are not rated.

## 5. Data quality checks

Every dataset is checked with a [pandera](https://pandera.readthedocs.io/) schema before anything is written. The checks are:

- required columns and types;
- one value per series, period and release;
- every value inside a plausible range for its series (for example, a percentage between 30% and 100%);
- uncertainty bounds, where present, either side of the value;
- every required series present.

If any check fails, the refresh stops, **nothing is written**, and the scheduled job fails visibly. The dashboard keeps showing the last complete, valid data. A source that cannot be downloaded is treated differently from bad data. That metric keeps its last good data, the run reports it, and the dashboard warns readers once the data is older than its usual release cycle.

## 6. Revisions

Official statistics are revised. For net migration the pipeline keeps the previous release alongside the latest, and the detail page shows how estimates for the same period changed. For other series, the latest published figures replace earlier ones. The source note on each chart gives the release used.
