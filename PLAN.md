# Delivery Unit dashboard: plan for approval

Status: **All six phases built (2 December 2026).** The plan and decisions D1 to D8 were approved on 2 December 2026. Two steps need the owner's accounts: pushing to GitHub (so the workflows run) and connecting Render.

What changed from this plan during the build:
- The overview card counts one card per metric (four), each showing the headline target with its interim milestones beneath it.
- `app/components/` became a single `components.py` module, plus `charts.py` for the figures.
- Housing also uses MHCLG's quarterly EPC table (NB1). The rebuild only matched MHCLG's figure (to within 0.05%) once quarterly counts were used for complete quarters, as MHCLG does.
- The fetcher spaces out requests and backs off on HTTP 429, after the ONS website rate-limited an early run.
- **D3 revised (2 December 2026, at the owner's request):** net migration no longer has an illustrative "What would it take?" slider. It shows no forecast or pace wording at all, only the trend, the ONS uncertainty range and revisions.
- Overview redesign (2 December 2026): cards show progress against target with a progress bar. Sparklines show the forecast and path needed side by side with the shortfall shaded. Milestones use outline badges, and the status key sits beside the summary counts.

---

## 1. What the research changed

The research turned up four things the brief didn't anticipate. Each needs a decision (section 2).

1. **The police headcount target no longer exists.** It was formally dropped in January 2026 and replaced by the Neighbourhood Policing Guarantee: +13,000 FTE neighbourhood officers and PCSOs by the end of the Parliament.
2. **There is no numeric net migration target.** The government's aim is "lower net migration", with no figure attached.
3. **There is no numeric target for the size of the NHS waiting list.** Only the 18-week percentage has one: 70% by March 2027, then 92% by March 2029.
4. **MHCLG already publishes an official "progress towards 1.5 million" estimate:** 478,500 homes delivered since 9 July 2024, as of 22 November 2026. We should build on it rather than compete with it.

### What the dashboard would say today (rough figures)

These use the verified latest figures and the RAG rule proposed in D5. They are rough estimates to show what the finished product will say, not final results.

| Target | Pace needed from now | Recent pace | Recent ÷ needed | Status |
|---|---|---|---|---|
| RTT: 70% within 18 weeks by March 2027 | +0.69 points a month | +0.34 points a month (September 2025 to September 2026) | 0.49 | Red |
| RTT: 92% within 18 weeks by March 2029 | +0.87 points a month | +0.34 points a month | 0.39 | Red |
| Housing: 1.5m homes by July 2029 | about 32,400 homes a month | about 16,000 a month (April to November 2026) | 0.49 | Red |
| Police: +13,000 neighbourhood FTE by July 2029 | about 234 FTE a month | about 318 a month (March 2025 to March 2026) | 1.36 | Green |
| Net migration | no numeric target | 77,000 (year ending June 2026), down from 204,000 | n/a | Falling (not rated) |

A chart title would then read, for example: *"Waiting times are improving, but at half the pace needed to reach 70% by March 2027."*

---

## 2. Decisions to approve

Each decision below has my recommendation. Approving the plan approves all of them unless you say otherwise.

| # | Decision | Recommendation |
|---|---|---|
| **D1** | Police metric | Track **neighbourhood policing FTE against +13,000** (the live target), with the interim milestones (+3,000 by March 2026, which was met, and +4,750 by March 2027). Show total officer headcount as a context chart on the same page. Note on the page that special constables are in the pledge wording but not in the Home Office measure. |
| **D2** | Forecasts for short series | The neighbourhood series has 3 data points. No statistical forecast below **8 observations**. Instead show a line labelled "if the last 12 months' pace continues", next to the government's milestone path. The RAG rule (D5) still works because it uses pace, not the forecast. |
| **D3** | Net migration with no target | The overview card shows **"No numeric target"** with a neutral grey status and a direction label ("Falling" or "Rising" against a year earlier), never Red/Amber/Green. The drill-down page shows the ONS's own uncertainty bounds and how each estimate has been revised over time. The "what would it take" slider becomes an **illustrative level**, clearly marked "not a government target". No forecast: the series is a rolling 12-month total that is heavily revised, and a straight-line trend through the recent fall would project below zero. |
| **D4** | RTT waiting list size | Show it as a direction-of-travel indicator, not RAG-rated. The planning framework only "expects" it to fall in 2026/27. RAG applies to the 18-week percentage. |
| **D5** | RAG rule | **Pace ratio** = recent actual rate ÷ rate needed to hit the target on time. Green at 1.0 or above, Amber from 0.8 to just under 1.0, Red below 0.8. Each status gets a text label as well as a colour. Why this rule: it fits in one sentence, it works on every series including short ones, and it ties the card directly to the "what would it take" panel. The forecast at the deadline, with its 80% band, is shown as a cross-check, not as the rating. Thresholds live in config. |
| **D6** | Housing headline | Use **MHCLG's own published estimate** as the headline. We also rebuild it from weekly EPCs and Live Table 118 using MHCLG's published method. A test checks that our figure is within 1% of theirs. |
| **D7** | "End of Parliament" deadline | **8 July 2029**, the latest legal date (Parliament first met on 9 July 2024; see the 2022 Act, section 4). Stated on the page as an assumption. |
| **D8** | Location and naming | Project folder `delivery-unit-dashboard`, Python package `delivery_unit`. `git init` happens in Phase 2. I'll ask before creating or pushing any GitHub repository. |

---

## 3. Repository structure

```
delivery-unit-dashboard/
├── README.md                 # non-technical first, then setup
├── SOURCES.md                # every source and target, verified
├── METHODOLOGY.md            # RAG, pace, forecasts and revisions in plain English
├── pyproject.toml            # uv-managed, Python 3.12, ruff + pytest config
├── uv.lock
├── .python-version           # 3.12
├── render.yaml
├── config/
│   └── targets.yaml          # each target: value, deadline, baseline, quoted wording, source URL
├── data/
│   ├── raw/                  # downloads (gitignored) + manifest.json (URL, sha256, retrieved_at)
│   └── processed/            # committed parquet: one file per metric + targets, status, forecasts, catalogue
├── notebooks/                # exploration only, never imported
├── src/delivery_unit/
│   ├── pipeline/             # download → clean → validate → write parquet
│   │   ├── __main__.py       # `uv run python -m delivery_unit.pipeline refresh [--metric rtt]`
│   │   ├── fetch.py          # HTTP with retries, checksums, manifest
│   │   ├── discover.py       # GOV.UK Content API, ONS /data editions, NHS page-link finder
│   │   ├── schemas.py        # shared pandera schema for the tidy series format
│   │   ├── targets.py        # load and validate targets.yaml
│   │   └── metrics/          # ONE MODULE PER METRIC: add a file to add a metric
│   │       ├── base.py       # Metric protocol + registry
│   │       ├── rtt.py
│   │       ├── housing.py
│   │       ├── police.py
│   │       └── migration.py
│   ├── analysis/             # pure functions, no I/O
│   │   ├── pace.py           # "what would it take"
│   │   ├── rag.py
│   │   ├── forecast.py       # linear + ETS with prediction intervals; rolling-origin backtest
│   │   └── headlines.py      # turns numbers into a title that states the finding
│   └── app/                  # Dash; reads data/processed only
│       ├── main.py           # exposes `server` for gunicorn
│       ├── data.py           # cached read-only parquet loader
│       ├── theme.py          # Plotly template, accessible palette
│       ├── components/       # card, sparkline, chart frame, source note
│       └── pages/
│           ├── overview.py   # one card per target
│           └── metric.py     # /metric/<id>: forecast chart + slider
├── tests/
│   ├── fixtures/             # the real published files (all under 1 MB, OGL)
│   ├── pipeline/  analysis/  app/
│   └── test_architecture.py  # fails if app imports pipeline
└── .github/workflows/
    ├── ci.yml                # ruff check, ruff format --check, pytest on every push and PR
    └── refresh.yml           # weekly cron + manual trigger → pipeline → commit changed parquet
```

**Design notes**

- **The data format is one tidy shape for every metric:** `metric_id, series_id, period_end, period_type, value, unit, lower, upper, provisional, vintage, retrieved_at`. A shared pandera schema checks every metric's data, and each metric adds its own range checks (for example, a percentage must be between 0 and 1, and the RTT list must be between 1m and 15m).
- **Pipeline and app stay separate.** The pipeline computes forecasts, status and pace and writes them to parquet. The app reads that parquet and calls only pure `analysis` functions for the live slider. An architecture test enforces this.
- **Bad data fails loudly.** If validation fails, the refresh job fails, nothing is committed, and the app keeps serving the last good data. A freshness check flags any source overdue against its expected release cycle. The app then shows "data may be out of date" instead of quietly going stale.
- **Revisions are kept.** Each release is stored as a vintage. This matters most for migration, where the ONS revises past estimates.
- **No government branding.** The site won't use the GOV.UK crown, the GDS Transport font or GOV.UK header styling, which are reserved for government services. A banner will say: "Independent portfolio project using published official statistics. Not an official government product." Chart colours will follow cross-government accessible data-visualisation guidance, which I'll check and cite in Phase 5.
- **Key libraries:** dash, plotly, pandas, pyarrow, pandera, statsmodels, httpx, odfpy (MHCLG and Home Office publish ODS files), openpyxl, gunicorn; ruff and pytest for development.

---

## 4. Phases

Each phase ends with a summary and evidence from me, then your go-ahead before the next one starts.

| Phase | Scope | Done when |
|---|---|---|
| **1. Research** ✅ | Sources, targets, SOURCES.md, this plan | You approve this plan |
| **2. Scaffold + RTT end to end** ✅ | uv project, ruff, pytest, shared schema, fetch and discover helpers, `targets.yaml` for all four metrics, RTT pipeline, `ci.yml` | `refresh --metric rtt` writes valid parquet matching the September 2026 figures (65.8%, 7,375,866). Ruff and pytest pass. Tests include a corrupted-file case that must fail validation. |
| **3. Other three pipelines** ✅ | Housing (including the reconciliation with MHCLG's estimate), police, migration (with vintages) | Each parquet validates. The housing rebuild is within 1% of MHCLG's 478,500. Migration keeps both the May and November 2026 vintages. |
| **4. Analysis** ✅ | Pace, RAG, forecasts (linear vs ETS chosen by rolling-origin backtest), headline generator, METHODOLOGY.md | A backtest table shows how each model would have performed historically. Edge cases are tested: target already met, deadline passed, too few points, falling direction. |
| **5. Dash app** ✅ | Overview cards with sparklines, drill-down pages, slider, finding-led titles, source and last-updated notes, accessibility pass | The app runs locally. I check it in the browser with screenshots. Smoke tests confirm every page and callback builds. |
| **6. Automation + deploy** ✅ built; the GitHub run and Render connection wait on your accounts | `refresh.yml`, `render.yaml`, README (non-technical first) | A manual run of the refresh workflow succeeds and commits data. Render serves the app from your account (you connect the repository; I'll prepare everything). |

Phases 2 and 3 are the riskiest, because published spreadsheet layouts change. Phase 2 proves the pattern on one metric before it's repeated.
