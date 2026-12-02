# Delivery Unit dashboard

![Overview page of the Delivery Unit dashboard: four target cards, each showing its status, progress against the target and a trajectory chart](docs/overview.png)

**Live app: [delivery-unit-dashboard.onrender.com](https://delivery-unit-dashboard.onrender.com)**

*Static screenshot of the overview page, taken on 2 December 2026. The live app runs on Render's free plan, so the first load can take up to a minute while the service wakes up.*

**Is the government on course to hit its headline targets?** This dashboard answers that question for four UK government commitments, using only published official statistics. The data refreshes itself every week.

> Personal portfolio project using official statistics. Not affiliated with or endorsed by UK government.

## What it shows

| Target | What the latest data says (2 December 2026) | Status |
|---|---|---|
| **NHS waiting times:** 92% of patients waiting under 18 weeks by March 2029 (70% by March 2027 on the way) | 65.8% in September 2026. It is rising, but at about half the pace needed for March 2027 and two-fifths of the pace needed for 2029. | Off track |
| **Housing:** 1.5 million new homes in England this Parliament | 478,500 since July 2024 (MHCLG estimate). Homes are being added at about half the pace needed. | Off track |
| **Neighbourhood policing:** 13,000 more neighbourhood officers and PCSOs by the end of the Parliament | 20,989 full-time equivalent in March 2026, up 3,814 in a year. That is faster than the pace needed. | On track |
| **Net migration:** "lower net migration" (no number has been set) | 77,000 in the year to June 2026, down from 204,000 a year earlier | Not rated |

For each target, the dashboard gives:

- a **status**: On track, At risk, Off track, Met or Not met;
- **progress against the target**: for example "+3,814 of +13,000", "478,500 of 1.5m (32%)" or "65.8% (target 92%)", with a thin progress bar;
- a small **trajectory chart**. It shows recent actual values, then two lines from the latest value: the forecast (with its uncertainty band) and the path needed to reach the target. Any shortfall between the two is shaded red;
- a **forecast** with a shaded uncertainty range, where there is enough data for a reliable one;
- for targets with a number, a **"What would it take?"** panel. Move the sliders to see how fast things would need to change to hit the target, or a different target or date, compared with what has actually happened over the last year. Net migration has no numeric target, so it has no forecast and no such panel.

Every chart is titled with its finding (for example *"Homebuilding is running at about half the pace needed for 1.5 million by July 2029"*) and carries its source and the date of the data.

## Why it matters

A delivery unit's job is to tell ministers early, and plainly, whether a commitment is on course, so that attention goes where it is needed. Three principles guided the design:

1. **One simple, transparent rule for every status.** Compare the last 12 months' pace with the pace needed from now. At least the pace needed is on track, 80% to 99% is at risk, and below 80% is off track. Anyone can check it by hand.
2. **Clarity about what the numbers can't say.** No target is invented: where the government hasn't set a number (net migration, the size of the NHS waiting list), the dashboard shows the direction of travel instead. No forecast is drawn from too few data points. Uncertainty bands and the official statistics' own revisions are shown, not hidden.
3. **Built the way a central data team would build it.** Data comes straight from the publishers, is validated before use, and refreshes automatically. Each figure is traceable to its source.

## What it does not do

- It doesn't judge *why* a target is on or off track, or whether the target is the right one.
- It assumes recent progress continues at a steady rate. Planned step changes, such as new funding starting next year, are not modelled.
- It uses the measures the government itself uses. For example, neighbourhood policing is counted in full-time equivalent officers and PCSOs, as the Home Office counts it, even though the original pledge also mentioned special constables.

Two documents go into more depth: [METHODOLOGY.md](METHODOLOGY.md) explains each judgement in plain English, and [SOURCES.md](SOURCES.md) lists every dataset and target, with publisher, link, licence and update frequency.

---

## Technical guide

### How it fits together

```
 publishers' websites ──► pipeline ──► data/processed/*.parquet ──► Dash app
 (NHS England, MHCLG,     download →        (validated,              (reads parquet
  Home Office, ONS)       clean → validate   committed to git)        only)
                          → analyse
```

- **Pipeline** (`src/delivery_unit/pipeline/`): finds the latest files without hard-coding their names. It uses the GOV.UK Content API, the ONS `/data` listings and NHS England link text. It parses each file into one tidy format, validates it with pandera, runs the analysis and writes parquet. If anything fails, nothing is written.
- **Analysis** (`src/delivery_unit/analysis/`): pure functions for pace, status, forecasts, backtests, formatting and headline wording. They are shared by the pipeline and the app.
- **App** (`src/delivery_unit/app/`): Plotly Dash with an overview page, one detail page per metric, and method and sources pages. It reads only `data/processed`, and a test fails if it imports pipeline code.

### Set up

You need [uv](https://docs.astral.sh/uv/). It installs Python 3.12 for you.

```bash
uv sync                                       # install dependencies
uv run python -m delivery_unit.pipeline refresh   # download, validate, analyse (about 30 seconds)
uv run python -m delivery_unit.app                # open http://127.0.0.1:8050
```

Other commands:

```bash
uv run python -m delivery_unit.pipeline refresh --metric rtt   # one metric only
uv run python -m delivery_unit.pipeline analyse                # re-run analysis on existing data
uv run python -m delivery_unit.pipeline summary                # status table in Markdown
uv run ruff check . && uv run ruff format --check .            # lint and format check
uv run pytest                                                  # tests (offline, using saved source files)
```

### Project layout

```
config/targets.yaml          every target: value, deadline, quoted wording, source link
data/raw/                    downloads (not committed) + manifest.json of what was fetched
data/processed/              validated parquet read by the app (committed)
src/delivery_unit/
  pipeline/                  fetch.py, discover.py, schemas.py, targets.py, run.py, analyse.py
    metrics/                 one module per metric: rtt.py, housing.py, police.py, migration.py
  analysis/                  pace.py, rag.py, forecast.py, headlines.py, formatting.py, series.py
  app/                       main.py, data.py, charts.py, components.py, theme.py, pages/, assets/
tests/                       pipeline/, analysis/, app/ and fixtures/ (real published files)
notebooks/                   exploration only
```

### Adding a metric

1. Add `src/delivery_unit/pipeline/metrics/<name>.py`. It defines its series (labels, units and plausible ranges), a `fetch` function and a `parse` function, and exposes `METRIC = MetricSpec(...)`. The registry picks it up automatically.
2. Add its targets to `config/targets.yaml`, quoting the published wording and source.
3. Record the source in `SOURCES.md`, then add a fixture file and tests.
4. Optionally add context charts and a slider range in `src/delivery_unit/app/charts.py`.

### Data quality

Each metric's data passes a pandera schema before it is saved. The schema checks columns and types, one value per series, period and release, plausible ranges, uncertainty bounds and required series. The housing pipeline also rebuilds MHCLG's "progress towards 1.5 million homes" estimate and fails if it differs from the published figure by more than 1%. On the 26 November 2026 release it was within 0.05%.

### Automation

- **CI** (`.github/workflows/ci.yml`) runs ruff and pytest on every push and pull request.
- **Weekly refresh** (`.github/workflows/refresh.yml`) runs every Friday at 06:00 UTC, and can be started by hand from the Actions tab. It downloads, validates, lints, tests and writes a status summary, then commits `data/processed` if anything changed. A failed validation fails the job and commits nothing. If a publisher's website can't be reached, or it refuses automated traffic from GitHub's servers, that metric keeps its last good data, the other metrics still update, and the job summary flags the source. Once the data is older than its usual release cycle, the dashboard shows "This data may be out of date". You can refresh a single metric from your own computer and push the result: `uv run python -m delivery_unit.pipeline refresh --metric rtt`. GitHub pauses scheduled workflows in repositories with no activity for 60 days; the weekly data commits normally prevent that.
- **Keep awake** (`.github/workflows/keepalive.yml`) pings the deployed app every 10 minutes from 07:00 to 22:00 UK time on weekdays. Render's free plan otherwise puts the service to sleep after 15 minutes without traffic. This uses roughly 350 of Render's 750 free hours a month. Set the address once with `gh variable set RENDER_URL --body "https://<your-service>.onrender.com"`; until then, the workflow does nothing.

### Deploying to Render

1. Push the repository to GitHub.
2. In Render, choose **New → Blueprint** and select the repository. Render reads `render.yaml`: a free Python web service, built with `uv sync` and served by gunicorn.
3. Every push to the default branch redeploys the app, including the weekly data commit.

The free plan sleeps when idle, so the first visit after a quiet spell can take up to a minute. The keep-awake workflow prevents this on weekdays from 07:00 to 22:00 UK time.

### Licence and attribution

The data contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Sources: NHS England; Ministry of Housing, Communities and Local Government; Home Office; Office for National Statistics.
