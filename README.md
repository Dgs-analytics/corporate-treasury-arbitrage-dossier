<p align="center">
  <img src="visuals/design/banner.svg" alt="If Bitcoin falls, how much of our 12-month cash runway do we lose? Chart: cash runway by month in the worst Bitcoin year (window from 2017-12-20, Bitcoin down 81%) with no Bitcoin, 25% and 50% of the reserve in Bitcoin, against the 6-month floor. Model output on a simulated company." width="100%">
</p>

# corporate-treasury-arbitrage-dossier

> A diagnostic capital allocation risk audit modeling the time-series impact of macroeconomic digital reserve assets on SaaS operational cash runways.

**Strategic Case Study: Corporate Capital Allocation Risk Audit** | by `Dgs-analytics` (D.G.S) | Stack: `Python` (`Pandas`, `Statsmodels`), `SQL`, `Flourish`, `Markdown`

<p align="center">
  <img src="visuals/design/headline_numbers.svg" alt="Four headline numbers. Recovery check: crypto-customer spend peaks 4 days after a Bitcoin move (a planted effect, so this checks the method). Model: runway lost to the reserve in a bear market at 25% of the reserve in Bitcoin is 3.27 months, and lost revenue adds only 0.23. Model: the largest share of the reserve in Bitcoin with no added breach of the 6-month floor is 26%, set by one window. Observed: 39.7% of revenue comes from customers the CRM calls crypto, against 7.8% from customers whose spend measurably follows Bitcoin." width="100%">
</p>

A seed-stage SaaS board is considering the MicroStrategy playbook: move part of its idle cash reserve into Bitcoin. This repository answers the question the board should ask first: **if Bitcoin falls, how much of our 12-month cash runway do we lose, and where is the line we should not cross?** It does so in two layers. First it measures whether customer spend follows Bitcoin and after how many days. Then it replays every 12-month stretch of real Bitcoin history against a company that holds part of its reserve in Bitcoin and also earns part of its revenue from customers whose spend follows Bitcoin.

> [!IMPORTANT]
> ⚠️ **[SYNTHETIC DATA NOTICE]**: The Bitcoin prices are real (`BTC-USD` daily closes, Yahoo Finance). The customer ledger is **simulated** with a fixed random seed, and the Bitcoin-to-spend effect is **planted** in one customer group. So the lag results in Figures 1 to 3 are **recovery checks** (does the method find what was planted?), not market findings. The runway results in Figures 4 to 6 are **model outputs** built on three labelled assumptions (operating cost, starting runway, runway floor). Nothing here says what a real company's customers do.

> [!NOTE]
> ⚠️ **[SCOPE NOTICE]**: "Arbitrage" in the repository name is a label for a **capital-allocation thesis** (idle cash moved into a reserve asset in the hope of a higher return). It is not a risk-free trade, and nothing here is investment advice.

## Contents

<p align="center">
<a href="#start-here">Start here</a> &nbsp;·&nbsp; <a href="#result-at-a-glance">Result at a glance</a> &nbsp;·&nbsp; <a href="#how-the-answer-was-built">How the answer was built</a> &nbsp;·&nbsp; <a href="#the-data-two-origins">The data: two origins</a> &nbsp;·&nbsp; <a href="#the-six-figures">The six figures</a> &nbsp;·&nbsp; <a href="#interactive-charts-on-flourish">Interactive charts on Flourish</a> &nbsp;·&nbsp; <a href="#colour-key">Colour key</a> &nbsp;·&nbsp; <a href="#validation-scorecard">Validation scorecard</a> &nbsp;·&nbsp; <a href="#limits-what-this-does-not-prove">Limits: what this does not prove</a> &nbsp;·&nbsp; <a href="#reading-guide-for-the-terms">Reading guide for the terms</a> &nbsp;·&nbsp; <a href="#re-run-it-yourself">Re-run it yourself</a> &nbsp;·&nbsp; <a href="#repository-map">Repository map</a> &nbsp;·&nbsp; <a href="#result-file-dictionary">Result file dictionary</a> &nbsp;·&nbsp; <a href="#tools-used-and-not-used">Tools used and not used</a> &nbsp;·&nbsp; <a href="#data-terms-and-licence">Data terms and licence</a>
</p>


## Start here

| If you have | Open | What you get |
|:---|:---|:---|
| ⏱️ 4 minutes | [`EXECUTIVE_SUMMARY.md`](EXECUTIVE_SUMMARY.md) | The board-level answer, the limit, and the three things to decide first |
| 📑 20 minutes | [`docs/FINDINGS_AND_RECOMMENDATIONS.md`](docs/FINDINGS_AND_RECOMMENDATIONS.md) | Computed findings, tested limits, recommendations with owners, and what was not tested |
| 🖼️ 1 minute, visual only | [The six figures](#the-six-figures) | Six annotated charts, each with its one-line finding |
| 🖱️ Want to hover and click | [Interactive charts on Flourish](#interactive-charts-on-flourish) | Seven public charts (Figure 3 is two charts) |
| 🔎 Want to check a number | [Result file dictionary](#result-file-dictionary) | Every number in this repository comes from a small CSV or JSON file in [`results/`](results/) |
| ▶️ Want to re-run it | [Re-run it yourself](#re-run-it-yourself) | Five commands, in order |

## Result at a glance

All figures below are read from the committed files in `results/`. Rows marked **model** depend on the assumptions listed under [Limits](#limits-what-this-does-not-prove).

| Question | Answer in this repository | Kind | Evidence file |
|:---|:---|:---|:---|
| Do crypto customers' spend levels follow Bitcoin, and after how long? | Yes. Spend peaks **4 days** after a Bitcoin move. After a +10% Bitcoin day, daily spend of the crypto group peaks at **+5.1%** (90% band 4.6 to 5.7). | recovery check | `07_impulse_response.csv`, `06_lag_summary.csv` |
| How big is the total effect? | `long_run_sum` = **2.71** (90% interval 2.47 to 2.89) against **3.00** planted | recovery check | `06_lag_summary.csv`, `14_ground_truth_validation.json` |
| Does the method pass the nine pass marks in its own script? | **8 of 9** pass marks. The placebo mark `V2_placebo_clean` **fails marginally** (see [Validation scorecard](#validation-scorecard)). | recovery check | `14_ground_truth_validation.json` |
| After a Bitcoin crash, what happens to spend? | Across **25** crash days, crypto-customer spend averages **-4.6%** on days 3 to 7. The placebo group averages **+0.1%**. | recovery check | `10_event_study_summary.csv`, `11_btc_crash_days.csv` |
| Can individual accounts be sorted by sensitivity? | Yes, on days the sorting never saw. Out-of-sample long-run effect: **HIGH 3.07**, **MODERATE 2.04**, **NO_DETECTABLE 0.10** (1,004 holdout days). | recovery check | `09_cohort_holdout_response.csv` |
| How exposed is current revenue? | **39.7%** of trailing revenue comes from customers the CRM labels crypto. Behaviour-based cohorts can confirm only **7.8%** as responsive. **66.6%** sits in accounts too new to score. | observed | `13_revenue_exposure.csv` |
| What drives the runway loss in a Bitcoin crash? | The **reserve**, not the lost revenue. At **25%** of the reserve in Bitcoin, month-12 runway falls **3.27 months** from the reserve and **0.23 months** from lost revenue in bear windows. | model | `22_scenario_summary.csv` |
| Where is the allocation line? | No added breach of the 6-month runway floor up to **26%** of the reserve in Bitcoin. Within the 5% risk tolerance up to **51%**. | model | `26_allocation_curve.csv` |
| What do the five worst Bitcoin years do? | At **50%** in Bitcoin, **2 of 5** breach the floor (lows of 1.66 and 5.24 months). At **25%**, **0 of 5** breach, but the worst one bottoms at **6.33** months. | model | `23_worst_windows_monthly.csv` |
| Does that line survive other assumptions? | Not on its own. In **11 of 18** assumption combinations the company already breaches the floor with **no** Bitcoin at all. In the 7 clean combinations, 25% in Bitcoin adds a breach in **0.0% to 0.9%** of windows. If the lost revenue stays down instead of recovering (an assumed channel, not an estimate), 25% adds a breach in **5.0%** of windows. | model | `24_assumption_grid.csv`, `25_robustness.csv` |

## How the answer was built

| Stage | File | What it does | Output |
|:---|:---|:---|:---|
| 1 Data layer | [`scripts/01_build_database.py`](scripts/01_build_database.py) | Downloads real Bitcoin closes, simulates the SaaS ledger, checks scale gates, writes a local `SQLite` database | `data/treasury.db` (git-ignored, rebuilt by you) |
| 2 SQL layer | [`sql/02_analytical_views.sql`](sql/02_analytical_views.sql) | 1 parameter table, 1 scored table, 17 views: lag panel, behavioural cohorts, crash-day event study, revenue exposure, churn, retention | views inside the database |
| 3 Lag diagnostics | [`scripts/03_lag_diagnostics.py`](scripts/03_lag_diagnostics.py) | Stationarity tests, lag-order choice, distributed-lag profile with bootstrap, five existence tests, impulse response, sensitivity grid, cohort holdout, validation against the planted truth | `results/00` to `results/14` |
| 4 Runway stress test | [`scripts/04_runway_stress_test.py`](scripts/04_runway_stress_test.py) | Replays 456 twelve-month Bitcoin windows against the company, with and without Bitcoin and with and without the revenue channel | `results/20` to `results/27` |
| 5 Visual layer | [`scripts/05_export_visual_layers.py`](scripts/05_export_visual_layers.py) | Turns result files into six static figures and the import-ready chart data for `Flourish` | `visuals/figures/`, `visuals/flourish/` |

**Technique proved: Time-Series Causal Lag Selection.** Choosing how many days of Bitcoin history to look at is a statistical decision, not a guess. Stage 3 picks the lag order with `AIC`, `BIC`, `HQIC` and `FPE`, then chooses the number of lag terms `K` by `BIC`, estimates the day-by-day response with block-bootstrap bands, and tests whether the effect exists with five different tests. "Causal" here means **Granger-predictive**: past Bitcoin returns improve the forecast of spend. It is not proof of mechanism. The mechanism exists in this repository only because the simulation planted it.

**Skill proved: Behavioral Cohort Optimization.** Customers are grouped by how their own spend behaves, never by their CRM label. Each account is regressed on the prior 14 days of Bitcoin returns using only days up to `2023-12-31`, then sorted into `HIGH_SENSITIVITY`, `MODERATE_SENSITIVITY`, `INVERSE_RESPONSE`, `NO_DETECTABLE_RESPONSE` or `INSUFFICIENT_HISTORY`. Days after that date are an out-of-sample test of the sorting. The CRM label `customer_vertical` is used only to check the answer afterwards.

**How the runway model works, in plain words.** Start from the company's current position (revenue, crypto share, churn, new customers, all from the ledger). Take a 12-month stretch of real Bitcoin history that starts every 7 days from 2017. Crypto-customer revenue moves with the previous days' Bitcoin returns, using the lag profile from stage 3. The reserve is split into cash and Bitcoin, costs are fixed, and each month's shortfall is paid from the whole reserve. Runway is the reserve divided by that month's net burn. A **breach** is any month where runway falls below the policy floor or the reserve is gone. Each window is run four ways so every effect can be separated:

| Run | Bitcoin in reserve | Revenue channel |
|:---|:---|:---|
| `NONE` | 0% | off |
| `REV_ONLY` | 0% | on |
| `TREAS_ONLY` | the tested allocation | off |
| `FULL` | the tested allocation | on |

Dollar effects add up exactly (checked inside the script). The compounding shows up only in runway months, because a smaller reserve is divided by a larger burn.

## The data: two origins

| Table | Origin | What it is | Size and window |
|:---|:---|:---|:---|
| `btc_daily` | **REAL** | `BTC-USD` daily closes from Yahoo Finance via `yfinance` | 2017-01-01 to 2026-09-30, 3,560 days |
| `accounts`, `daily_account_spend` | **SYNTHETIC** | A simulated usage-billed SaaS ledger, fixed seed `20260601`. The Bitcoin-to-spend effect is planted only in `WEB3_CRYPTO` accounts. `GENERAL_B2B` accounts are an untouched placebo control. | Ledger window 2021-01-01 to 2026-09-30, **274,494** account-day rows. **350 accounts ever**, of which **171** billed in the latest 90 days. |

Three design choices to know about:

- **The company history is shorter than the Bitcoin history on purpose.** A seed-stage company does not have nine years of billing data. The long Bitcoin history is there so the stress test can replay the 2017 to 2018 boom and bust, the 2020 crash, the 2021 peak and the 2022 bear market.
- **The planted truth is committed.** [`data/ground_truth_dgp.json`](data/ground_truth_dgp.json) records what the simulation planted. Only the last step of `03_lag_diagnostics.py` reads it. The SQL file and scripts 04 and 05 never do.
- **Scale gates.** `01_build_database.py` refuses to finish unless there are at least 3,000 Bitcoin rows, 300 live accounts and 50,000 ledger rows.

## The six figures

Static figures are drawn by `scripts/05_export_visual_layers.py` with `matplotlib`. They use a dark theme made for screen, not print. Each carries a data-origin tag, and Figures 1 and 2 are labelled as recovery checks.

### Figure 1: how fast does spend react?

![Figure 1: crypto-customer spend response to a Bitcoin move](visuals/figures/fig1_spend_response_to_btc.png)

After a +10% Bitcoin day, crypto-customer daily spend peaks at **+5.1% on day 4**. The placebo group stays near zero, with one small dip: **-0.5% on day 1**, whose 90% band (-0.9% to -0.1%) sits just below zero. Every later day is within 0.04% of zero (`07_impulse_response.csv`). That dip is part of the same near-miss as `V2_placebo_clean` (see [Validation scorecard](#validation-scorecard)). The crypto-customer response is the planted channel being recovered, which is why this figure is labelled a recovery check. The distributed-lag profile in `04_distributed_lag_profile.csv` is a second estimate of the same response and peaks at +5.6% on day 4. Interactive version: [Fig 1](https://public.flourish.studio/visualisation/31310052/).

### Figure 2: what happens after a crash?

![Figure 2: average spend change around Bitcoin crash days](visuals/figures/fig2_event_study.png)

Against the 14 days before each of **25** crash days (a daily log return of -6% or worse, at least 14 days apart), crypto-customer spend averages **-4.6%** on days 3 to 7. General B2B averages **+0.1%** over the same window. The path includes Bitcoin's own movement after the crash day, so this is a response to the whole path, not to an isolated one-day shock. Interactive version: [Fig 2](https://public.flourish.studio/visualisation/31321228/).

### Figure 3: which customers carry the exposure?

![Figure 3: behavioural cohorts, out-of-sample response and revenue coverage](visuals/figures/fig3_cohorts.png)

Left: out-of-sample long-run effect by cohort (HIGH 3.07, MODERATE 2.04, NO_DETECTABLE 0.10). The dose-response order holds on days the sorting never saw. Right: the coverage problem. Only **7.8%** of trailing 90-day revenue sits in accounts scored as responsive, while **66.6%** sits in accounts too new to score. The `INSUFFICIENT_HISTORY` group still shows a long-run effect of 1.17, which suggests responsive accounts are hiding inside it. Interactive versions: [Fig 3a](https://public.flourish.studio/visualisation/31321300/) and [Fig 3b](https://public.flourish.studio/visualisation/31321392/).

> [!WARNING]
> ⚠️ **[THIN EVIDENCE WARNING]**: The cohort-level crash studies are too noisy to read. Only 8 of the 25 crash days fall after `2023-12-31`, so each cohort's crash path is built from 8 events. The holdout regression (Figure 3, left) is the evidence for the cohorts, not the crash paths in `10_event_study_summary.csv`.

### Figure 4: where is the allocation line?

![Figure 4: share of replayed windows where Bitcoin adds a runway breach](visuals/figures/fig4_allocation_limit.png)

The share of the 456 replayed 12-month windows in which holding Bitcoin **adds** a breach of the 6-month floor, by allocation. No added breach up to **26%** of the reserve. That line is set by one window: the year starting 2017-12-20, when Bitcoin fell 81%, touches the 6-month floor at about 26.8%, so at 27% it is the only one of the 456 windows that breaches ([Finding 2](docs/FINDINGS_AND_RECOMMENDATIONS.md#finding-2-the-26-limit-is-one-windows-arithmetic-computed)). Within the 5% tolerance up to **51%**. At 44% the added breach is 2.0% of all windows and 8.7% of bear windows. The dotted teal line is an **assumed** alternative in which lost crypto-customer revenue stays down instead of recovering: it reaches **5.0%** added breach at 25% in Bitcoin, which is why the 26% line is not a safe harbour on its own. Only about **9 independent** 12-month periods stand behind these numbers, because the windows overlap. Interactive version: [Fig 4](https://public.flourish.studio/visualisation/31325315/).

### Figure 5: what actually moves the runway?

![Figure 5: runway lost to the Bitcoin reserve versus lost customer revenue](visuals/figures/fig5_runway_loss_sources.png)

At 25% of the reserve in Bitcoin, the month-12 median change in runway, split by source:

| Market regime (windows) | From the Bitcoin reserve | From lost crypto-customer revenue |
|:---|:---|:---|
| Bear (104) | **-3.27** months | -0.23 months |
| Sideways (81) | -0.48 months | -0.27 months |
| Bull (271) | **+8.73** months | +0.04 months |

The reserve effect scales in direct proportion to the allocation. The revenue effect is the same at every allocation. Interactive version: [Fig 5](https://public.flourish.studio/visualisation/31325331/).

### Figure 6: the five worst Bitcoin years

![Figure 6: runway through the five worst non-overlapping 12-month Bitcoin windows](visuals/figures/fig6_worst_windows.png)

The five worst non-overlapping 12-month windows, shown month by month:

| Window | Starts | Bitcoin over the window | Lowest runway, no Bitcoin | at 25% in Bitcoin | at 50% in Bitcoin |
|:---|:---|:---|:---|:---|:---|
| 1 | 2017-12-20 | -81% | 11.00 | 6.33 | **1.66** (breach) |
| 2 | 2021-11-17 | -72% | 15.74 | 10.49 | **5.24** (breach) |
| 3 | 2025-08-13 | -47% | 14.90 | 11.56 | 8.22 |
| 4 | 2019-06-26 | -28% | 11.90 | 10.14 | 7.12 |
| 5 | 2024-03-13 | +18% | 13.77 | 14.96 | 15.64 |

Window 5 is the least bad of the five, not a crash: Bitcoin rose in it. Starting runway (24 months), operating cost (1.25 times revenue) and the floor (6 months) are illustrative assumptions. Interactive version: [Fig 6](https://public.flourish.studio/visualisation/31325610/), which shows one window at a time through a selector.

## Interactive charts on Flourish

Seven public charts, all published by `DGS ANALYTICS` on the free plan of `Flourish`.

| Chart | Link | Data file |
|:---|:---|:---|
| Fig 1 | [Spend response to a Bitcoin move](https://public.flourish.studio/visualisation/31310052/) | `fig1_spend_response.csv` |
| Fig 2 | [Event study around crash days](https://public.flourish.studio/visualisation/31321228/) | `fig2_event_study.csv` |
| Fig 3a | [Cohort response, out of sample](https://public.flourish.studio/visualisation/31321300/) | `fig3a_cohort_response.csv` |
| Fig 3b | [Cohort revenue coverage](https://public.flourish.studio/visualisation/31321392/) | `fig3b_cohort_revenue_coverage.csv` |
| Fig 4 | [Allocation limit](https://public.flourish.studio/visualisation/31325315/) | `fig4_allocation_curve.csv` |
| Fig 5 | [Runway loss sources](https://public.flourish.studio/visualisation/31325331/) | `fig5_runway_loss_sources_25pct.csv` |
| Fig 6 | [Worst Bitcoin years, one window at a time](https://public.flourish.studio/visualisation/31325610/) | `fig6_worst_windows_by_window.csv` |

How they differ from the static figures:

- **Same data and colours, simpler styling.** The glow, backdrop and annotation pills in the static figures cannot be drawn in `Flourish`. The interactive versions have no 90% bands or whiskers. The static figures are generated by `matplotlib`; they are not screenshots of the `Flourish` charts.
- **Figure 3 is two charts** (3a and 3b) where the static figure is one image.
- **Figure 6 shows one window at a time.** A dropdown selects the window. The static figure shows all five side by side. The chart opens on Window 1, while its title counts all five windows.
- **Figure 4 has a sampled teal series.** The teal line has a point every 5 allocation points, so it is drawn as straight segments and is left out of the hover popup.
- **Figure 5 uses a slice.** The chart plots the 25% allocation only (3 rows). The full 15-row file is [`visuals/flourish/fig5_runway_loss_sources.csv`](visuals/flourish/fig5_runway_loss_sources.csv).
- **Free-plan `Flourish` charts are public.** They carry `Flourish` branding, and their data tables are public and copyable. Nothing in them is sensitive: all customer data is synthetic and all prices are public.

All ten files in [`visuals/flourish/`](visuals/flourish/) are import-ready, one row per point, with plain column names.

## Colour key

Colour follows the entity, never the rank, so a series keeps its colour in every figure.

| Entity | Colour | Hex | Used for |
|:---|:---|:---|:---|
| Exposed crypto customers | Indigo | `#7C8CFF` | Figures 1 to 3 |
| Placebo, no Bitcoin, tolerance line | Slate | `#8893A5` | General B2B, the no-Bitcoin runway, the 5% tolerance |
| Bitcoin reserve | Amber | `#D48806` | Figure 5 reserve bars and the allocation ramp |
| Crypto-customer revenue, assumed persistent channel | Teal | `#17B6A8` | Figure 4 persistent-channel line, Figure 5 revenue bars |
| Breach, floor, bear market | Coral | `#EF6567` | Runway floor, breach shares, bear windows |
| Allocation ramp, darker means less | Dark amber to amber | `#964F00` 5%, `#B26600` 10%, `#CF7D06` 25%, `#E8960F` 50% | Figure 6 lines |
| Backdrop, card, text | Midnight | `#0A1022`, `#121C3A`, `#F3F5FC` | All figures |

The banner, headline cards, summary header and findings header in [`visuals/design/`](visuals/design/) use the same palette. They are static images: the banner chart is `window_rank = 1` of `23_worst_windows_monthly.csv` (months 0 to 12 for 0%, 25% and 50% in Bitcoin), the summary header bars are the `BEAR` and `ALL` rows of `22_scenario_summary.csv`, the findings header lists the nine finding titles of [`docs/FINDINGS_AND_RECOMMENDATIONS.md`](docs/FINDINGS_AND_RECOMMENDATIONS.md), and the four card numbers are copied from the table above, so none of them update if the results are re-run.

The indigo and slate pair is close in lightness, so series are also named in legends and hover popups. The figures are made for screen, not print. `scripts/05_export_visual_layers.py --theme light` can draw an optional print set into `visuals/figures_print/`, which is not committed.

## Validation scorecard

The nine pass marks are the `PASS_MARKS` constants in `scripts/03_lag_diagnostics.py`. Stage 9 checks them against the planted truth, read last. One definition changed after a run: `V4_mean_lag` was corrected after the first test run on the demo database (not on real Bitcoin data), because it compared the recovered mean lag with the planted one over all 10 lags while the profile keeps only `K` lags. The script header explains it, and the uncut comparison is still saved as `planted_mean_lag_full` in `14_ground_truth_validation.json`. The first commit holds the code and its results together, so the history cannot show the order of any other mark. A failed mark is reported as `FAIL`.

| Mark | Test | Result | Detail |
|:---|:---|:---|:---|
| `V1_exposed_channel_detected` | `WEB3_CRYPTO`: HAC Granger p < 0.05 and permutation p < 0.05 | PASS | HAC p = 5.21e-114, permutation p = 0.0010 |
| `V2_placebo_clean` | `GENERAL_B2B`: both p-values at or above 0.05 | **FAIL** | HAC p = 0.0444, permutation p = 0.0480 |
| `V3_peak_lag` | Recovered peak lag within 1 day of planted | PASS | recovered 4, planted 4 |
| `V4_mean_lag` | Planted mean lag (cut at `K`) inside the 90% bootstrap interval | PASS | planted 4.75, recovered 4.84 (4.66 to 4.99) |
| `V5_shape` | Correlation of recovered and planted lag weights at least 0.90 | PASS | 0.984 over lags 1 to 9 |
| `V6_elasticity` | Recovered long-run effect within 25% of planted | PASS | recovered 2.71, planted 3.00 |
| `V7_no_anticipation` | Future Bitcoin must not predict spend | PASS | lead p = 0.0845 |
| `V8_cohort_dose_response` | Holdout effect ordered HIGH, MODERATE, NO_DETECTABLE | PASS | 3.07, 2.04, 0.10 |
| `V9_cohort_precision` | At least 80% of responsive cohort accounts are `WEB3_CRYPTO` in the CRM | PASS | 86.05% of 43 accounts |

> [!CAUTION]
> ⚠️ **[OPERATIONAL SYSTEM TRAP]**: Read `V2_placebo_clean` before you trust the other eight. The placebo group, where no effect was planted, tripped the detector at p = 0.044 and 0.048. A 5% false-alarm rate is built into any test at this threshold, so one near-miss is not a scandal. But `08_sensitivity_grid.csv` shows the placebo rejecting in **6 of 10** specification and lag-order combinations (HAC p between 0.003 and 0.095), while the exposed group rejects in **14 of 14**. The HAC test is therefore treated as over-confident for this series, and the permutation p-value is shown beside it everywhere. The 8 of 9 is reported as 8 of 9.

## Limits: what this does not prove

| # | Limit | Where you can see it |
|:---|:---|:---|
| 1 | **The customers are simulated and the effect is planted.** Figures 1 to 3 test the method, not the market. A real ledger could show a weaker, stronger or absent channel. | `data/ground_truth_dgp.json` |
| 2 | **The placebo is not perfectly clean** (see the trap above), and **the order of the pass marks cannot be shown**: the first commit holds the code and its results together, and `V4_mean_lag` was corrected once after a demo run (see the [Validation scorecard](#validation-scorecard)). | `03_existence_tests.csv`, `08_sensitivity_grid.csv`, header of `scripts/03_lag_diagnostics.py` |
| 3 | **About 9 independent periods.** The 456 windows start every 7 days, so they overlap heavily. Windows 1 and 2 of the five worst years start in December 2017 and November 2021, and 271 of the 456 windows are bull markets. The 26% and 51% lines are descriptions of this history, not forecasts, and the 26% line rests on a single window ([Finding 2](docs/FINDINGS_AND_RECOMMENDATIONS.md#finding-2-the-26-limit-is-one-windows-arithmetic-computed)). | `20_runway_inputs.csv`, `26_allocation_curve.csv`, `23_worst_windows_monthly.csv` |
| 4 | **Starting runway, operating cost and the floor are assumptions.** The ledger has no cost or cash data. In 11 of 18 assumption combinations the company breaches the floor even with no Bitcoin. The allocation line only means something where the base case is already safe (7 of 18 combinations). | `20_runway_inputs.csv` (`kind = ASSUMED`), `24_assumption_grid.csv` |
| 5 | **The estimated channel is transient.** Crypto revenue falls for about a week after a crash, then recovers. If it stayed down instead (an assumed alternative, not estimated from any data), 25% in Bitcoin would add a breach in 5.0% of windows and the 26% line would not hold. | `25_robustness.csv` (`ASSUMED_PERSISTENT`) |
| 6 | **Two thirds of current revenue could not be scored.** 66.6% of trailing revenue sits in accounts with fewer than 250 mature days before `2023-12-31`. The 7.8% responsive share is a lower bound, not an estimate of true exposure. | `13_revenue_exposure.csv` |
| 7 | **Cohort crash paths are thin.** Eight out-of-sample crash days. | `10_event_study_summary.csv` |
| 8 | **Granger-style lags describe timing, not mechanism.** | `scripts/03_lag_diagnostics.py` docstring |
| 9 | **Two revenue bases are in use, on purpose.** The runway model uses the mean of the last 3 calendar months ($88,796 a month, $266,387 over the three months). The cohort exposure uses the trailing 90 days ($260,045). Shares agree to the first decimal (crypto 39.7%). | `20_runway_inputs.csv`, `13_revenue_exposure.csv` |
| 10 | **Not investment advice.** It is an analytical exercise on public prices and simulated customers. | |

## Reading guide for the terms

| Term | Plain meaning |
|:---|:---|
| Runway | Months the reserve lasts: reserve value divided by that month's net burn (costs minus revenue) |
| Floor, breach | The policy minimum runway (6 months). A breach is any month below it, or an empty reserve |
| Window | One 12-month stretch of real Bitcoin history, replayed against the company. A new one starts every 7 days |
| Regime | `BEAR` if Bitcoin fell 25% or more over the window, `BULL` if it rose 25% or more, otherwise `SIDEWAYS` |
| Allocation | Share of the reserve held in Bitcoin; the rest is cash |
| Added breach | A breach that happens with Bitcoin but not without it, in the same window |
| Tolerance | The share of windows with an added breach that the board would accept. 5% is an assumption. |
| `long_run_sum` | The lag weights added up: the total response of spend to Bitcoin returns across the lag window |
| Peak lag, mean lag | The day with the biggest response, and the weighted average day of the response |
| HAC Granger test | Asks whether past Bitcoin returns help predict spend, with standard errors that allow for patterns in the noise |
| Permutation test | Re-runs the test after shifting the Bitcoin series around the calendar. If a shifted series "works" as often as the real one, the effect is not real |
| `channel_detected` | `True` when both the HAC test and the permutation test reject at 5%. It is `True` for `GENERAL_B2B` in `06_lag_summary.csv`, which is the `V2_placebo_clean` false alarm, not a finding. Its `long_run_sum` is -0.05 against 2.71 for the exposed group. |
| `t2_vs_zero` | The squared t-statistic of an average against zero. A value of about 4 or more is roughly 5% significance. |
| Cohort | A group of accounts sorted by their own spend behaviour: `HIGH_SENSITIVITY` (`t2` of 9 or more), `MODERATE_SENSITIVITY` (4 or more), `INVERSE_RESPONSE` (4 or more, negative), `NO_DETECTABLE_RESPONSE`, `INSUFFICIENT_HISTORY` |
| Holdout | Days after `2023-12-31`, which the cohort sorting never saw |
| Crash day | A Bitcoin day with a log return of -6% or worse, with no other crash day in the previous 14 days |

## Re-run it yourself

**What you need:** `Python` 3.13 with the pinned packages in [`requirements.txt`](requirements.txt), and internet access for the first step (Yahoo Finance). The committed results were produced with Anaconda-built packages (`Python` 3.13.18, `numpy` 2.5.4, `pandas` 3.1.0, `scipy` 1.18.1, `statsmodels` 0.15.0). `statsmodels` 0.15.0 removed an argument that older code uses, so do not change versions casually.

```bash
pip install -r requirements.txt
```

Run from the repository root, in this order:

```bash
python scripts/01_build_database.py
python -c "import sqlite3; c = sqlite3.connect('data/treasury.db'); c.executescript(open('sql/02_analytical_views.sql', encoding='utf-8').read()); c.commit()"
python scripts/03_lag_diagnostics.py
python scripts/04_runway_stress_test.py
python scripts/05_export_visual_layers.py
```

| Step | What it does | Time |
|:---|:---|:---|
| 1 | Builds `data/treasury.db` (real Bitcoin, simulated ledger) | not timed, needs internet |
| 2 | Runs the `SQL` file through `Python`'s built-in `sqlite3`, so no database tool is required. A SQL client such as DBeaver also works: open the file and use Execute SQL Script. | not timed |
| 3 | Full lag diagnostics. `--quick` is a smoke test only and its output is rejected by steps 4 and 5. | 214 seconds on the committed run |
| 4 | Runway stress test. Needs a **full** run of step 3. | 6 seconds on the committed run |
| 5 | Writes 16 files: 10 chart-data CSVs and 6 PNGs | not timed |

Rebuild caveats:

- **The ledger is reproducible; the prices may not be.** The simulation uses fixed seeds. Yahoo Finance can revise old closes, so a rebuild may differ from the committed results in the later decimals. The date window is fixed (2017-01-01 to 2026-09-30) so the data does not silently grow.
- **The full daily Bitcoin series is not committed.** `results/00_lag_panel_export.csv` is git-ignored because market-data terms limit redistribution. Step 1 rebuilds it.
- **`--demo` is for testing only.** It uses a synthetic Bitcoin series and a separate database (`data/treasury_demo.db`), writes to a git-ignored folder, and tags every demo figure with a red "DEMO" label, so demo numbers cannot reach the committed results.
- **Integrity checks run inside script 04** and are recorded in `results/27_runway_run_metadata.json`: the day-by-day loop equals the vectorised model, dollar effects add up exactly, flat Bitcoin leaves all four runs identical, and the starting reserve equals the starting runway times the month-0 burn.

## Repository map

```text
corporate-treasury-arbitrage-dossier/
├── data/
│   └── ground_truth_dgp.json  # what the simulation planted (read only by the last step of script 03)
├── docs/
│   └── FINDINGS_AND_RECOMMENDATIONS.md  # computed findings, tested limits, recommendations
├── results/  # small CSV and JSON files behind every number
│   ├── 00_run_metadata.json
│   ├── 01_stationarity_tests.csv
│   ├── 02_lag_order_selection.csv
│   ├── 03_existence_tests.csv
│   ├── 04_distributed_lag_profile.csv
│   ├── 05_distributed_lag_k_selection.csv
│   ├── 06_lag_summary.csv
│   ├── 07_impulse_response.csv
│   ├── 08_sensitivity_grid.csv
│   ├── 09_cohort_holdout_response.csv
│   ├── 10_event_study_summary.csv
│   ├── 11_btc_crash_days.csv
│   ├── 12_cohort_counts.csv
│   ├── 13_revenue_exposure.csv
│   ├── 14_ground_truth_validation.json
│   ├── 20_runway_inputs.csv
│   ├── 21_window_outcomes.csv
│   ├── 22_scenario_summary.csv
│   ├── 23_worst_windows_monthly.csv
│   ├── 24_assumption_grid.csv
│   ├── 25_robustness.csv
│   ├── 26_allocation_curve.csv
│   └── 27_runway_run_metadata.json
├── scripts/
│   ├── 01_build_database.py  # stage 1: real Bitcoin plus simulated ledger into SQLite
│   ├── 03_lag_diagnostics.py  # stage 3: time-series causal lag selection and cohort holdout
│   ├── 04_runway_stress_test.py  # stage 4: 456-window runway stress test
│   └── 05_export_visual_layers.py  # stage 5: six PNG figures and ten chart-data CSVs
├── sql/
│   └── 02_analytical_views.sql  # stage 2: 1 table, 1 scored table, 17 views
├── visuals/
│   ├── design/  # banner, headline cards, summary and findings headers (static images)
│   │   ├── banner.svg
│   │   ├── exec_summary_header.svg
│   │   ├── findings_header.svg
│   │   └── headline_numbers.svg
│   ├── figures/  # six static figures (dark theme, for screen)
│   │   ├── fig1_spend_response_to_btc.png
│   │   ├── fig2_event_study.png
│   │   ├── fig3_cohorts.png
│   │   ├── fig4_allocation_limit.png
│   │   ├── fig5_runway_loss_sources.png
│   │   └── fig6_worst_windows.png
│   └── flourish/  # import-ready chart data
│       ├── fig1_spend_response.csv
│       ├── fig2_event_study.csv
│       ├── fig3a_cohort_response.csv
│       ├── fig3b_cohort_revenue_coverage.csv
│       ├── fig4_allocation_curve.csv
│       ├── fig5_runway_loss_sources.csv
│       ├── fig5_runway_loss_sources_25pct.csv
│       ├── fig6_worst_window_1_wide.csv
│       ├── fig6_worst_windows_by_window.csv
│       └── fig6_worst_windows_long.csv
├── .gitattributes  # makes GitHub count the SQL file in its language bar
├── .gitignore  # keeps the local database and the full price series out of the repo
├── EXECUTIVE_SUMMARY.md  # two-page board-level answer
├── LICENSE  # licence terms
├── README.md  # this file
└── requirements.txt  # pinned package versions
```

Tracked files: **56** (`.gitattributes` is the last file added, after the three documents, the licence, the four design images and this README).

## Result file dictionary

| File | What it holds |
|:---|:---|
| `results/00_run_metadata.json` | Settings, seeds, package versions and runtime of script 03 |
| `results/01_stationarity_tests.csv` | `ADF` and `KPSS` tests that decide level or first difference |
| `results/02_lag_order_selection.csv` | `AIC`, `BIC`, `HQIC`, `FPE` by lag order |
| `results/03_existence_tests.csv` | Five tests per customer group: HAC Granger, classical VAR F, permutation, lead, reverse direction |
| `results/04_distributed_lag_profile.csv` | Day-by-day response with 90% block-bootstrap bands |
| `results/05_distributed_lag_k_selection.csv` | `BIC` choice of the number of lag terms `K` |
| `results/06_lag_summary.csv` | Peak lag, mean lag, `long_run_sum`, intervals, `channel_detected` |
| `results/07_impulse_response.csv` | VAR impulse response with Monte Carlo bands |
| `results/08_sensitivity_grid.csv` | 24 specification and lag-order combinations |
| `results/09_cohort_holdout_response.csv` | Long-run effect per cohort on holdout days |
| `results/10_event_study_summary.csv` | Average spend path around crash days, by group, with `t2_vs_zero` |
| `results/11_btc_crash_days.csv` | The 25 crash days and whether each is out of sample |
| `results/12_cohort_counts.csv` | Accounts per behavioural cohort (350 in total) |
| `results/13_revenue_exposure.csv` | Trailing 90-day revenue by cohort and by CRM label |
| `results/14_ground_truth_validation.json` | The nine pass marks with `PASS` or `FAIL` and details |
| `results/20_runway_inputs.csv` | Every model input, tagged `OBSERVED`, `ESTIMATED`, `ASSUMED`, `SETTING` or `DERIVED` |
| `results/21_window_outcomes.csv` | One row per window and allocation, main case |
| `results/22_scenario_summary.csv` | Outcomes by allocation and market regime |
| `results/23_worst_windows_monthly.csv` | Month-by-month path of the five worst windows |
| `results/24_assumption_grid.csv` | 18 assumption combinations at 5 allocations each |
| `results/25_robustness.csv` | Other exposure bases, channel strengths and an assumed persistent channel |
| `results/26_allocation_curve.csv` | Added-breach share for each allocation from 0% to 60% |
| `results/27_runway_run_metadata.json` | Settings and the four integrity checks of script 04 |

## Tools used and not used

| Tool | Role |
|:---|:---|
| `Python` with `Pandas`, `Statsmodels`, `NumPy`, `SciPy` | Lag diagnostics, bootstrap, cohort holdout, runway model |
| `SQL` (`SQLite`) | Behavioural cohorts, lag panel, event study, revenue exposure, churn and retention views |
| `matplotlib` | The six static figures |
| `Flourish` | The seven interactive charts |
| `Markdown` | This README, the executive summary and the findings document |
| `Amplitude Sandbox` | **Not used.** It was in the original plan. The behavioural cohorts are built in `SQL` and `Python` from the same ledger, so no separate product-analytics tool was needed. |

## Data terms and licence

- **Bitcoin prices** come from Yahoo Finance through `yfinance`, which is intended for personal use. The repository commits derived results and per-window outputs, not the full daily price series.
- **Customer data** is simulated. No real customer, company or person appears anywhere in this repository.
- **Code and documents** are covered by the licence in [`LICENSE`](LICENSE).

Contact: `dgs.analytics@proton.me`
