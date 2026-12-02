# Sources

Every dataset and target used by this dashboard is listed here. Each one was checked on **2 December 2026**: the page loaded, the data file downloaded and opened, and the latest figure was read from the file itself.

All four publishers release under the **Open Government Licence v3.0** (OGL). Under the OGL we can reuse the data as long as we attribute it. Each chart's source note handles that attribution.

How the pipeline finds new files:

- **GOV.UK** (MHCLG and Home Office): the GOV.UK Content API (`https://www.gov.uk/api/content/<page path>`) returns each page's attachments as JSON, so the pipeline doesn't need to guess file names. For collections, it lists the documents in the collection, so the pipeline can find the newest release. Used live for every GOV.UK source below.
- **ONS**: adding `/data` to a dataset page URL returns JSON that lists every edition, newest first. Tested on the migration dataset.
- **NHS England**: the statistics site has no API, and its file names end in a random suffix (for example `...Sep26-XLS-140K-ojyW5x.xlsx`). The pipeline therefore reads the financial-year page and picks the link by its text.

---

## 1. NHS elective waiting times (referral to treatment, RTT)

### Targets

| Target | Value | Deadline | Source |
|---|---|---|---|
| Patients waiting 18 weeks or less (interim) | **70%** nationally. Each trust must improve by at least 7 percentage points or reach 65%, whichever is greater. | March 2027 | NHS England, [Medium Term Planning Framework 2026/27 to 2028/29](https://www.england.nhs.uk/long-read/medium-term-planning-framework-delivering-change-together-2026-27-to-2028-29/) (October 2025) |
| Patients waiting 18 weeks or less (constitutional standard) | **92%** | End of 2028/29 (31 March 2029) | Same framework: "92% 18-week referral to treatment by the end of 2028/29". Also a [Plan for Change](https://www.gov.uk/government/publications/plan-for-change) milestone (December 2024). |
| Earlier interim target (now passed) | 65% | March 2026 | NHS England, [2025/26 priorities and operational planning guidance](https://www.england.nhs.uk/long-read/2025-26-priorities-and-operational-planning-guidance/) (January 2025). **Met:** March 2026 was 65.3%. |
| Waiting list size | **No national number.** The framework says only: "we expect to see the waiting list reduce during 2026/27". | n/a | Same framework |

**What this means for the dashboard:** the 18-week percentage gets a RAG rating against 70% (March 2027) and 92% (March 2029). The waiting list size is shown as a direction-of-travel indicator, not rated against a number we would have had to make up.

### Dataset

| Field | Detail |
|---|---|
| Publisher | NHS England (Accredited Official Statistics) |
| Landing page | https://www.england.nhs.uk/statistics/statistical-work-areas/rtt-waiting-times/ |
| Year page (current) | https://www.england.nhs.uk/statistics/statistical-work-areas/rtt-waiting-times/rtt-data-2026-27/ |
| File used | "RTT Overview Timeseries Including Estimates for Missing Trusts" (xlsx, about 140 KB, one sheet `Full Time Series`). Latest verified: [Sep26 file](https://www.england.nhs.uk/statistics/wp-content/uploads/sites/2/2026/11/RTT-Overview-Timeseries-Including-Estimates-for-Missing-Trusts-Sep26-XLS-140K-ojyW5x.xlsx) |
| Coverage | England, commissioner basis, monthly from April 2007. The 18-week percentage is filled from August 2007. |
| Licence | Open Government Licence v3.0 (stated on the landing page) |
| Update frequency | Monthly. Data for a month is published about six weeks after it ends (September 2026 data appeared in November 2026). |
| Columns we need | `Incomplete RTT pathways`: `% within 18 weeks` and `Total waiting (mil)`, each with a twin column "with estimates for missing data". Despite its name, `Total waiting (mil)` holds whole numbers, not millions. |
| Latest values (September 2026) | 65.9% within 18 weeks as reported (65.8% with estimates for missing trusts). Waiting list 7,074,324 as reported, or 7,375,866 with estimates for missing trusts. |
| Discovery | Read the year page (`rtt-data-YYYY-YY/`) and take the link whose text starts "RTT Overview Timeseries Including Estimates for Missing Trusts". In April and May, when a new year page may be empty, fall back to the previous year's page. |

**Caveats**

- Some trusts don't submit data in some months. The "with estimates for missing data" columns fill those gaps and give a complete England total. We'll use them as the headline figure and keep the reported figures alongside.
- From February 2024, community service pathways are no longer reported in RTT (footnote 11 in the file), which causes a small step change.
- The file ends with footnote rows and placeholder rows for future months up to March 2027. The parser must drop both.

---

## 2. Housing: 1.5 million homes

### Target

| Target | Value | Deadline | Source |
|---|---|---|---|
| New homes in England this Parliament | **1,500,000 net additional dwellings** | End of this Parliament | [Plan for Change](https://www.gov.uk/government/publications/plan-for-change) (December 2024): "we will measure progress through the number of net additional dwellings delivered in England over the course of this Parliament." |

**Deadline used:** Parliament first met on 9 July 2024. Under the [Dissolution and Calling of Parliament Act 2022, section 4](https://www.legislation.gov.uk/ukpga/2022/11/section/4), "a Parliament dissolves at the beginning of the day that is the fifth anniversary of the day on which it first met". The latest possible window is therefore **9 July 2024 to 8 July 2029**. *Assumption: an earlier election would shorten it. The dashboard will state this.*

### Datasets

**(a) MHCLG's own progress estimate: the primary series for the target**

MHCLG publishes an official estimate of homes delivered since 9 July 2024. It starts from net additional dwellings and is brought up to date with weekly Energy Performance Certificates (EPCs) lodged for new homes, adjusted for demolitions. This is labelled Official Statistics (not *Accredited* Official Statistics).

| Field | Detail |
|---|---|
| Publisher | Ministry of Housing, Communities and Local Government (MHCLG) |
| Where it appears | Table 4 of the annual [net additional dwellings 2025 to 2026 release](https://www.gov.uk/government/statistics/housing-supply-net-additional-dwellings-england-2025-to-2026) (figure tables ODS), and Table 1 of each quarterly [indicators of new supply release](https://www.gov.uk/government/collections/house-building-statistics) |
| Latest value | **478,500** net additional homes between 9 July 2024 and 22 November 2026, and 124,100 between 1 April and 22 November 2026 (release of 26 November 2026) |
| Method | Set out in the release's section 10 and technical notes; unchanged since May 2024. |

**(b) Weekly EPC lodgements for new dwellings: high-frequency input**

| Field | Detail |
|---|---|
| Publisher | MHCLG (Official Statistics in development) |
| Page | https://www.gov.uk/government/statistical-data-sets/live-tables-on-energy-performance-of-buildings-certificates |
| File | "Weekly EPCs for domestic properties" (ODS, about 110 KB). The file name changes every week (latest verified: `EPC_live_table_231126.ods`). Sheet `New`: one row per region, one column per week, from the week beginning 25 February 2019. |
| Licence | Open Government Licence v3.0 |
| Update frequency | Weekly |
| Discovery | GOV.UK Content API for the page above, then the attachment whose URL contains `EPC_live_table`. Verified. |

**(b2) Quarterly EPC lodgements for new dwellings (table NB1)**

MHCLG's method uses de-duplicated quarterly EPC counts for complete quarters and weekly counts after that. We do the same.

| Field | Detail |
|---|---|
| Publisher | MHCLG (Official Statistics) |
| Page | Same live tables page as (b) |
| File | `NB1-_New_Domestic_Properties.ods` (about 1.4 MB). Sheet `NB1_England_Only`: lodgements by calendar quarter, to 30 September 2026 in the version verified. |
| Update frequency | Quarterly. The version verified was first published on 29 October 2026; the next is due 28 January 2027 (both dates stated in the file). |
| Discovery | GOV.UK Content API, then the attachment whose URL contains `/NB1-`. Verified. |

**(c) Annual net additional dwellings: the accredited outturn**

| Field | Detail |
|---|---|
| Publisher | MHCLG (Accredited Official Statistics) |
| Page | https://www.gov.uk/government/statistical-data-sets/live-tables-on-net-supply-of-housing |
| File | Live Table 118: annual net additional dwellings and components (including demolitions) for England and the regions, 2000-01 to 2025-26. Sheets `LT118_rounded` and `LT118_unrounded`. |
| Latest values | 203,690 in 2025-26, down 2% on 208,820 (revised) in 2024-25 |
| Update frequency | Annual, each November. The 2026-27 figures are expected in November 2027. |

**What this means for the dashboard:** the overview card shows series (a), so the headline number matches the government's own. The pipeline rebuilds (a) weekly from (b), (b2) and (c) using MHCLG's published method, and fails if the rebuild differs from MHCLG's latest published figure by more than 1%. On the 26 November 2026 release, the rebuild gave 478,749 against MHCLG's 478,500 (+0.05%). The rebuilt weekly series feeds the charts, pace and forecast.

**Caveats**

- EPC-based figures are revised when the annual outturn arrives. Release Tables 5 and 6 compare earlier estimates with the outturn. The detail page plots each of MHCLG's published estimates next to the rebuilt line.
- Building-control completions (quarterly) are a different measure, so we won't mix them in.

---

## 3. Police: neighbourhood policing

### Important change to the brief

The brief asked for **police officer headcount**. On 28 January 2026 the government formally dropped the overall officer headcount target:

> "The Government will therefore remove the overall officer headcount target and replace it with a Neighbourhood Policing target in 2026–27."
> [Written ministerial statement HCWS1285](https://questions-statements.parliament.uk/written-statements/detail/2026-01-28/hcws1285), 28 January 2026

The live target is the Neighbourhood Policing Guarantee. **I recommend tracking that as the headline, with total officer numbers shown as context.**

### Targets

| Target | Value | Deadline | Source |
|---|---|---|---|
| Additional neighbourhood policing personnel | **+13,000** on the 31 March 2025 baseline of 17,175 FTE, which means about **30,175 FTE** | End of this Parliament (8 July 2029 at the latest; see the housing section) | [Plan for Change](https://www.gov.uk/government/publications/plan-for-change) milestone. Measure defined in the [police workforce release](https://www.gov.uk/government/statistics/police-workforce-england-and-wales-31-march-2026), chapter 3. |
| Interim milestone | +3,000 FTE | March 2026 | HCWS1285. **Met:** +3,814 FTE at 31 March 2026. |
| Interim milestone | +4,750 FTE cumulative | March 2027 | HCWS1285 |

**Caveat on the measure:** the Plan for Change wording includes special constables. The Home Office measures progress in full-time equivalents (FTE) of officers and police community support officers (PCSOs) in neighbourhood roles, including those in training, and special constables aren't counted. We follow the Home Office measure and will say so on the page.

### Datasets

| Field | Detail |
|---|---|
| Publisher | Home Office. Workforce totals are Accredited Official Statistics; the neighbourhood policing tables are Official Statistics. |
| Release (latest) | https://www.gov.uk/government/statistics/police-workforce-england-and-wales-31-march-2026 (published 22 July 2026) |
| Collection | https://www.gov.uk/government/collections/police-workforce-england-and-wales |
| Neighbourhood file | `police-workforce-mar26-neighbourhood-policing-tables-220726.ods`. Sheets `NHP1` (baseline by force), `NHP3` (latest count by force), `NHP4` (growth) and others. |
| Context file | `police-workforce-mar26-tables-220726.ods` (main tables), plus the [open data tables](https://www.gov.uk/government/statistics/police-workforce-open-data-tables) for long officer time series |
| Latest values (31 March 2026) | **20,989 FTE** in neighbourhood roles (14,599 officers and 6,390 PCSOs), up 3,814 on the baseline. Total officers: 145,886 FTE (147,822 headcount). |
| Licence | Open Government Licence v3.0 |
| Update frequency | Twice a year: 31 March data is published in July, 30 September data in January. The next update is January 2027 (stated in the file). |
| Discovery | GOV.UK Content API: the collection lists every release, and each release page gives its attachments. The pipeline reads the neighbourhood tables from every release that has them (30 September 2025 onwards: `police-workforce-sep25-neighbourhood-policing-tables-280126.ods` and the March 2026 file above) and takes total officers from table H5 of the latest main tables. Verified. |

**Caveat:** the neighbourhood series began at the 31 March 2025 baseline, so it has only **three data points**: 17,175 in March 2025, 19,558 in September 2025 and 20,989 in March 2026. A statistical forecast on three points would claim more certainty than the data supports, so none is made (PLAN.md, decision D2). The table headings change wording between releases (for example "Total" and "Total (FTE)"), and the parser accepts both.

---

## 4. Net migration

### Target: none published

There is **no numerical net migration target**. The government's stated aim is direction only:

- [Plan for Change](https://www.gov.uk/government/publications/plan-for-change) (December 2024): "delivering lower net migration".
- [Restoring control over the immigration system](https://www.gov.uk/government/publications/restoring-control-over-the-immigration-system-white-paper) (May 2025): net migration should "come down further and faster over time to sustainable levels". The white paper gives no figure, and I found no later official one. An earlier "tens of thousands" net migration target was dropped in 2019.

We will not invent a target. See PLAN.md, decision D3, for how the dashboard handles this.

### Dataset

| Field | Detail |
|---|---|
| Publisher | Office for National Statistics (ONS). The estimates are provisional and are revised in later releases. |
| Bulletin (latest) | https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/internationalmigration/bulletins/longterminternationalmigrationprovisional/yearendingjune2026 (26 November 2026) |
| Dataset | https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/internationalmigration/datasets/longterminternationalimmigrationemigrationandnetmigrationflowsprovisional |
| File | `nov2026publicationspreadsheetfinal.xlsx`. Sheet `1`: immigration, emigration and net migration by nationality group (British, EU+, non-EU+) for rolling years ending each quarter from June 2012. Sheet `2`: lower and upper bounds for the same series. |
| Latest values | Net migration **77,000** in the year ending June 2026 (provisional), down from 204,000 (revised) a year earlier. Immigration 738,000; emigration 661,000. |
| Licence | Open Government Licence v3.0 (stated on the dataset page) |
| Update frequency | Twice a year, in May and November. Next release: **27 May 2027**. |
| Discovery | Dataset URL plus `/data` returns a JSON list of editions, newest first. Verified. |

**Caveats**

- Every period is a 12-month rolling total ending in a quarter, not a monthly flow. A "monthly rate" isn't meaningful here.
- The ONS revises past estimates in each release (for example, the year ending June 2025 is now 204,000). The pipeline keeps the previous release as a vintage, and the detail page shows how the estimates moved.
- The ONS changed its uncertainty method this release to revision-based intervals. The dashboard plots the bounds from sheet 2 as published, and reads both the older and newer sheet layouts.

---

## Considered and not used (for now)

| Source | Why not |
|---|---|
| NHS England trust-level RTT files (up to 10 MB) | Not needed for national figures. They could support a later trust-level drill-down. |
| MHCLG building-control starts and completions (quarterly) | A leading indicator, not the measure the target uses. |
| Home Office immigration system statistics (visas) | A possible leading indicator for migration. A candidate for a later phase. |
| OBR migration and housing forecasts | These are forecasts, not targets. They could appear as a labelled comparison line if you want (D3). |
