<p align="center">
  <img src="../visuals/design/findings_header.svg" alt="In this model, the allocation is the third question, not the first. Map of the nine findings: 1 the reserve drives the loss, 2 the 26% limit is one window, 3 the tail is two or three episodes, 4 the limit moves with the floor, 5 above 25% forced selling, 6 the base case beats the allocation, 7 flips if lost revenue stays down (computed on an assumed channel), 8 cohorts cover little revenue, 9 placebo near-miss is a test-size problem (post hoc). Findings 1 to 6 and 8 are computed. Five recommendations follow." width="100%">
</p>

# Findings and Recommendations: `docs/FINDINGS_AND_RECOMMENDATIONS.md`

> What the committed results say about holding Bitcoin in a seed-stage SaaS reserve, what I would do about it, and what I did not test. Written by `Dgs-analytics`.

> [!IMPORTANT]
> ⚠️ **[SYNTHETIC DATA NOTICE]**: Bitcoin prices are real. The customer ledger is simulated by the same author who wrote the tests and the model, and the Bitcoin-to-spend effect is planted in one customer group. Findings about customers show that the method works. Findings about runway are model outputs on stated assumptions. Neither says what a real company's customers will do.

> [!NOTE]
> ⚠️ **[SCOPE BOUNDARY]**: No code was added to the repository for this document. Findings 1 to 8 are computed from the committed files in `results/` and can be reproduced by hand or in a spreadsheet, and each names its file and columns. Finding 9 is **post hoc scratch work** that needs the git-ignored price panel and a script that is not committed. It is labelled that way, and I do not rely on it for any recommendation. Every finding is marked **Computed**, **Post hoc** or **Proposed**.

> [!WARNING]
> ⚠️ **[SAMPLE ARTIFACT]**: The 456 runway windows overlap heavily. Where a finding counts windows, read it as a count of overlapping views of a few market episodes (Finding 3).

> [!NOTE]
> ⚠️ **[ILLUSTRATIVE ASSUMPTION]**: Operating cost (1.25 times revenue), starting runway (24 months), the 6-month floor and the 5% tolerance are stand-ins for figures the business would supply. The ledger holds no cost or cash data.

## Bottom line

**In this model the allocation is the third question, not the first.** The size of the loss is driven by the Bitcoin in the reserve, and the revenue channel the repository set out to measure is second order (Finding 1). But whether a given allocation breaches the 6-month floor depends more on the base-case runway (Finding 6), the choice of floor (Finding 4) and whether lost revenue recovers (Finding 7) than on the allocation itself. The headline limit of 26% is the point where a single window, the one starting 2017-12-20, crosses the floor (Finding 2).

The next three actions, in priority order:

1. **Fix the base case from real numbers** (Recommendation 1). Replace the assumed starting runway, operating cost and new-customer rate with the company's own.
2. **Set the floor and the tolerance before the allocation** (Recommendation 2), then re-read the limit at that floor.
3. **If the board proceeds, start at 5% to 10% and measure the Bitcoin link in real billing** (Recommendations 3 and 5). No window out of 456 needed a forced Bitcoin sale at or below 25%.

**Why the order matters.** If the base case is wrong, every allocation number is wrong with it. If the floor moves from 6 to 8 months, the 25% allocation goes from no added breach to 1.1% of windows (4.8% of bear windows). Choosing the allocation first would fix a number that the other two inputs can change.

## Contents

| # | Section |
|:---|:---|
| 1 | [Why this document exists](#why-this-document-exists) |
| 2 | [Findings](#findings) |
| 3 | [What the business should do next](#what-the-business-should-do-next) |
| 4 | [Tying the output to cost](#tying-the-output-to-cost) |
| 5 | [How I would validate it](#how-i-would-validate-it) |
| 6 | [Questions I would put to the stakeholders](#questions-i-would-put-to-the-stakeholders) |
| 7 | [What I would challenge in this design](#what-i-would-challenge-in-this-design) |
| 8 | [What was not verified or left out](#what-was-not-verified-or-left-out) |

## Why this document exists

The [`README.md`](../README.md) reports what the pipeline produced. A reader still has to ask three things a decision-maker would ask: which of these numbers would I be embarrassed to repeat, what moves them, and what should I do on Monday. This document tests the repository's own headline claims against its own files, one change at a time, and says where a claim is weaker than it looks.

## Findings

### Finding 1: the reserve drives the runway loss, and the revenue channel matters less than the premise assumed (Computed)

The repository's premise is a double hit: the reserve falls and customer revenue falls with it. Both happen, but they are very unequal. Median change in month-12 runway in bear windows (104 windows), by allocation:

| Share of reserve in Bitcoin | From the reserve | From lost crypto-customer revenue | Ratio |
|:---|:---|:---|:---|
| 0% | 0.00 months | -0.23 months | none |
| 5% | -0.65 months | -0.23 months | 2.9 to 1 |
| 10% | -1.31 months | -0.23 months | 5.8 to 1 |
| 25% | -3.27 months | -0.23 months | 14.5 to 1 |
| 50% | -6.55 months | -0.23 months | 29.0 to 1 |

*Source:* `results/22_scenario_summary.csv`, columns `median_runway_effect_treasury` and `median_runway_effect_revenue`, rows `regime = BEAR`.

- **The revenue effect does not depend on the allocation.** It is the same -0.23 months at 0% and at 50%. A company with no Bitcoin still loses that much in a bear market through its crypto customers.
- **The two effects barely interact.** The largest interaction term in the file is 0.03 months (`median_runway_effect_interaction`).
- **In sideways markets revenue matters more than the reserve at small allocations.** At 5%, the reserve effect is -0.10 months and the revenue effect is -0.27.
- **Alternative definition of exposure (null result).** I swapped the CRM label (39.7% of revenue) for the behaviour-detected lower bound (7.8%) in `results/25_robustness.csv`. Up to 25% in Bitcoin, nothing changes: zero added breaches either way. At 50%, added breach moves from 4.2% to 3.1% of windows. The choice of exposure measure does not change the conclusion at sensible allocations.

**So what:** the board's risk is mostly a decision about the reserve, and the customer-exposure work is a refinement. That is useful to know before spending effort on it.

**Caveat:** the revenue channel here is the estimated, short-lived one. Finding 7 shows what happens if it is not.

### Finding 2: the 26% limit is one window's arithmetic (Computed)

The first window to breach as the allocation rises is the one starting 2017-12-20, when Bitcoin fell 81% over the next 12 months. Its lowest runway, by allocation:

| Share of reserve in Bitcoin | Lowest runway in that window |
|:---|:---|
| 0% | 11.00 months |
| 5% | 10.07 months |
| 10% | 9.13 months |
| 25% | 6.33 months |
| 50% | 1.66 months |

*Source:* `results/23_worst_windows_monthly.csv`, `window_rank = 1`, minimum of `runway_months` by `allocation`.

The line is straight: about **-0.187 months for each point of allocation**. A straight line through the 25% and 50% points reaches 6.00 months at **26.8%**. That is why `results/26_allocation_curve.csv` shows the first added breach at 27%, and it is a single window out of 456 (`breach_added_share_all` of 0.0022). Further out the count grows: 2 windows at 30%, 8 at 40%, 20 at 51% (the 5% tolerance line, 4.4%), and 23 at 52% (5.0%).

**So what:** the "no added breach" limit is not a statistical result. It is where the single worst year touches the floor. The 51% tolerance line is where a count of overlapping windows from the same few episodes reaches 5%.

**Caveat:** a straight line is exact here because the reserve effect scales in proportion to the allocation. I checked that on the committed rows, not by re-running the model.

### Finding 3: the loss tail is two or three episodes, not 456 windows (Computed)

The 19 windows with an added breach at 50% in Bitcoin start on these dates:

| Episode | Windows | Bitcoin over the window |
|:---|:---|:---|
| 2017-11-29 to 2018-03-07 | 10 | -81% to -61% |
| 2021-10-06 to 2021-12-29 | 8 | -72% to -64% |
| 2022-02-09 | 1 | -47% |

The 104 bear windows come from only five episodes:

| Episode starts | Bear windows |
|:---|:---|
| 2017-11-22 | 25 |
| 2019-06-26 | 1 |
| 2021-03-10 | 55 |
| 2025-02-12 | 3 |
| 2025-05-21 | 20 |

*Source:* `results/21_window_outcomes.csv`, rows with `allocation = 0.5` and `breach_added_by_allocation = True`, and rows with `regime = BEAR` at `allocation = 0`. I grouped windows whose start dates are within 28 days of each other.

**So what:** the "456 windows" and "104 bear windows" read like large samples. The tail the board cares about rests on two crashes, plus a stray window. `results/20_runway_inputs.csv` already says about 9 independent periods in total (`independent_windows_approx = 8.9`). This is the same point made concrete.

### Finding 4: the limit moves with the floor (Computed)

Added breach, as a share of all 456 windows (and of the 104 bear windows in brackets), by allocation and by runway floor. The 6-month row reproduces the committed file.

| Floor (months) | 5% | 10% | 25% | 50% |
|:---|:---|:---|:---|:---|
| 5.0 | 0.0 (0.0) | 0.0 (0.0) | 0.0 (0.0) | 2.4 (10.6) |
| **6.0** | 0.0 (0.0) | 0.0 (0.0) | 0.0 (0.0) | **4.2 (18.3)** |
| 6.5 | 0.0 (0.0) | 0.0 (0.0) | 0.2 (1.0) | 5.0 (22.1) |
| 7.0 | 0.0 (0.0) | 0.0 (0.0) | 0.4 (1.9) | 5.9 (26.0) |
| 8.0 | 0.0 (0.0) | 0.0 (0.0) | 1.1 (4.8) | 9.2 (40.4) |

*Source:* `results/21_window_outcomes.csv`. For each floor `F`, a window has a breach when `min_runway_full` is below `F`, and the breach is added when the same window at `allocation = 0` has `min_runway_full` at or above `F`. A spreadsheet `COUNTIFS` over the two row sets reproduces it.

**So what:** "26%" is a statement about a 6-month floor. At a 6.5-month floor the 25% allocation already adds a breach. At 5% and 10% in Bitcoin nothing breaches at any of the five floors tested.

**Caveat:** only five allocations are in the window file, so I cannot recompute the exact limit at another floor from committed files. The table shows direction and size, not a new limit.

### Finding 5: above 25%, the problem becomes forced selling (Computed)

`btc_sale_needed` in `results/21_window_outcomes.csv` is true when the cash part of the reserve goes negative in any month, so Bitcoin would have to be sold to pay the bills. `btc_sale_at_loss` is true when the Bitcoin price at that moment is below its starting price.

| Share of reserve in Bitcoin | Windows needing a Bitcoin sale | of which at a loss | Bear windows at a loss |
|:---|:---|:---|:---|
| 0% to 25% | 0 of 456 | 0 | 0 |
| 50% | 31 of 456 (6.8%) | 15 (3.3%) | 13 of 104 (12.5%) |

*Source:* `results/21_window_outcomes.csv` and `results/22_scenario_summary.csv` (`btc_sale_needed_share`, `btc_sale_at_loss_share`).

**So what:** up to 25%, the reserve never has to realise a Bitcoin loss to fund operations in any window. At 50% the company would be forced to sell at a loss in one bear window in eight. That is a different kind of damage from a lower runway number, because it makes the loss permanent.

**Caveat:** the model has no sell-down or rebalancing rule. A real treasury policy would choose when to sell, which could make this better or worse.

### Finding 6: the base case decides more than the allocation does (Computed)

`results/24_assumption_grid.csv` varies three assumptions: operating cost (1.10, 1.25, 1.50 times revenue), starting runway (18, 24, 30 months) and the share of observed new-customer signups that continues (0 or 1). Baseline breach is the share of windows below the floor with **no** Bitcoin.

| Cost multiple | Starting runway | New signups continue | Baseline breach | Added by 25% | Added by 50% |
|:---|:---|:---|:---|:---|:---|
| 1.10 | 18 | no | 100.0% | 0.0% | 0.0% |
| 1.10 | 18 | yes | 3.5% | 2.6% | 9.4% |
| 1.10 | 24 | no | 100.0% | 0.0% | 0.0% |
| 1.10 | 24 | yes | 0.0% | 0.4% | 2.4% |
| 1.10 | 30 | no | 100.0% | 0.0% | 0.0% |
| 1.10 | 30 | yes | 0.0% | 0.0% | 0.4% |
| 1.25 | 18 | no | 100.0% | 0.0% | 0.0% |
| 1.25 | 18 | yes | 3.5% | 10.7% | 23.5% |
| 1.25 | 24 | no | 100.0% | 0.0% | 0.0% |
| **1.25** | **24** | **yes** | **0.0%** | **0.0%** | **4.2%** |
| 1.25 | 30 | no | 48.7% | 13.4% | 13.8% |
| 1.25 | 30 | yes | 0.0% | 0.0% | 0.4% |
| 1.50 | 18 | no | 100.0% | 0.0% | 0.0% |
| 1.50 | 18 | yes | 3.5% | 21.3% | 29.6% |
| 1.50 | 24 | no | 48.7% | 13.6% | 14.3% |
| 1.50 | 24 | yes | 0.0% | 0.0% | 6.6% |
| 1.50 | 30 | no | 0.0% | 0.9% | 14.3% |
| 1.50 | 30 | yes | 0.0% | 0.0% | 0.4% |

*Source:* `results/24_assumption_grid.csv`, columns `breach_share_all` at `allocation = 0` and `breach_added_share_all` at 0.25 and 0.5. The bold row is the main case.

- **11 of 18 combinations already breach with no Bitcoin.** Eight are the cases where no new customers arrive, and three are the 18-month starting runway.
- **"Added" breach shows 0.0% in the 100%-baseline rows because the breach is already there.** Those rows say the company is in trouble before Bitcoin, not that Bitcoin is safe.
- **Where the base case is only just safe, the limit collapses.** With new signups continuing, 1.25 times cost and an 18-month start, 25% in Bitcoin adds a breach in 10.7% of windows. At 1.50 times cost and 18 months, 21.3%.

**So what:** the same 25% allocation is harmless in the main case and expensive in a neighbouring one. The allocation line is only as reliable as the base case under it.

### Finding 7: the answer flips if lost revenue stays down (Computed on an assumed channel)

The estimated channel is transient: crypto-customer revenue falls for about a week after a crash, then recovers. `results/25_robustness.csv` adds an **assumed** alternative in which exposed revenue follows the Bitcoin price level and stays down. It is not estimated from any data. `GAMMA_0.25` and `GAMMA_0.50` set how strongly.

| Assumed strength | Share in Bitcoin | Breach with Bitcoin | Added by Bitcoin | Added, bear windows |
|:---|:---|:---|:---|:---|
| 0.25 | 0% | 0.4% | 0.0% | 0.0% |
| 0.25 | 10% | 1.5% | 1.1% | 4.8% |
| 0.25 | 25% | 5.5% | **5.0%** | 22.1% |
| 0.25 | 50% | 13.6% | 13.2% | 57.7% |
| 0.50 | 0% | **5.0%** | 0.0% | 0.0% |
| 0.50 | 5% | 7.0% | 2.0% | 8.7% |
| 0.50 | 25% | 12.5% | 7.5% | 32.7% |

*Source:* `results/25_robustness.csv`, rows `channel_form = ASSUMED_PERSISTENT`.

**So what:** with a persistent channel at strength 0.25, the 26% limit fails and the 25% allocation lands just above the 5% tolerance line (5.04%). At strength 0.50, the company breaches the floor in 5.0% of windows with no Bitcoin at all, and even 5% in Bitcoin adds a breach in 2.0%. Which form is true is the single biggest unknown in the model, and the synthetic ledger cannot answer it.

**Caveat:** I chose these strengths. They show how fast the answer moves, not where it is.

### Finding 8: the cohorts cover little of the revenue that matters (Computed)

| Cohort | Accounts | Billing in the latest 90 days | Share of trailing revenue |
|:---|:---|:---|:---|
| `HIGH_SENSITIVITY` | 19 | 3 | 3.3% |
| `MODERATE_SENSITIVITY` | 24 | 9 | 4.5% |
| `NO_DETECTABLE_RESPONSE` | 107 | 40 | 25.2% |
| `INVERSE_RESPONSE` | 5 | 2 | 0.4% |
| `INSUFFICIENT_HISTORY` | 195 | 117 | 66.6% |
| Total | 350 | 171 | 100.0% |

*Sources:* `results/12_cohort_counts.csv`, `results/13_revenue_exposure.csv`.

- **The responsive cohorts (43 accounts) hold 12 of the 171 billing accounts** and 7.8% of trailing revenue.
- **Two of every three revenue dollars sit in accounts that could not be scored**, because they lacked 250 mature days before `2023-12-31`. That group still shows a holdout long-run effect of 1.17 (`results/09_cohort_holdout_response.csv`), so responsive accounts are probably inside it.
- **Precision is good but not perfect.** `V9_cohort_precision` is 86.05% of 43 accounts, which means 37 are CRM-labelled crypto and 6 are not.
- **The inverse-response cohort is too small to act on:** 5 accounts, 2 billing, 0.4% of revenue.
- **Timing.** `lag90` is 8 days in `results/06_lag_summary.csv`, so 90% of the response has arrived within 8 days. A monthly review would see a crash and its recovery in the same period.

**So what:** a cohort-based policy would currently govern about 8% of revenue. The CRM label and the cohort measure disagree about exposure by a factor of five, and the truth lies in between.

### Finding 9: the placebo near-miss looks like a test-size problem, not a hidden effect (Post hoc)

`GENERAL_B2B` has no planted effect (`placebo_elasticity` is 0.0 in `data/ground_truth_dgp.json`), so any rejection is a false alarm by construction. Yet `V2_placebo_clean` failed with HAC p = 0.0444 and permutation p = 0.0480. I investigated with scratch code outside the repository on the git-ignored panel `results/00_lag_panel_export.csv`.

| Check | Result |
|:---|:---|
| HAC p-value at lag order 1, 3, 7, 14, 21 | 0.044, 0.053, 0.029, 0.011, 0.010 |
| Permutation p-value at order 1, 7, 14, 21 (999 shifts) | 0.044, 0.048, 0.045, 0.087 |
| Weekday dummies added, order 1, 7, 14 | p = 0.046, 0.030, 0.011 |
| Bitcoin returns clipped at the 1st and 99th percentile, order 1, 7, 14 | p = 0.042, 0.040, 0.019 |
| Placebo effect in first half of the ledger (to 2023-06-30) | coefficient -0.024, p = 0.48 |
| Placebo effect in second half | coefficient -0.102, p = 0.017 |
| **False-alarm rate of the HAC test on a null series, nominal 5%** | **6.2% at order 1, 7.9% at 7, 13.4% at 14, 20.3% at 21** |

*Method for the last row:* an AR(1) model fitted to the placebo log spend, innovations resampled in 21-day blocks, real Bitcoin returns, 2,000 draws, seed 777.

**So what:** the near-miss is not a weekday artefact and not driven by outliers. The HAC test rejects true nulls more often than 5%, and more often at higher lag orders, so a p of 0.044 at order 1 is unremarkable. The permutation p-values hover near 0.05 at orders 1 to 14. The second-half coefficient looks suggestive, but it is one of several looks I took and I treat it as noise.

**Caveat:** this cannot be reproduced from the committed files alone. It needs the price panel rebuilt by `scripts/01_build_database.py` and my scratch script, which is not committed. The method is described above so it can be redone. No recommendation depends on it.

## What the business should do next

| # | Recommendation | Owner | Effort | Evidence | Status |
|:---|:---|:---|:---|:---|:---|
| 1 | Replace the assumed starting runway, operating cost and new-customer rate with the company's own figures, and re-run the model | Finance lead | 1 to 2 days | Finding 6 | Sensitivity **computed**. The real inputs are **untested**. |
| 2 | Set the runway floor and the tolerance for added breach before choosing an allocation, then re-read the limit at that floor | Board, Finance lead | Half a day | Finding 4 | **Computed** for floors of 5 to 8 months at five allocations. The new limit is **not computed**. |
| 3 | If the board proceeds, start at 5% to 10% of the reserve, with a written rule against forced selling | Board | One meeting | Findings 4 and 5 | **Computed**: no added breach and no forced sale at 5% to 10% in any window. The size is **proposed**, because it is a risk-appetite decision. |
| 4 | Treat any limit as a description of two crashes, and re-check it after every new drawdown | Finance lead | Ongoing | Findings 2 and 3 | **Computed** |
| 5 | Measure the Bitcoin link in the company's own billing: whether it exists, how fast, and whether it fades | Revenue operations or data lead | 3 to 5 days | Findings 7 and 8 | **Proposed, not tested** |

**My view.** If I were advising this board, I would ship Recommendations 1 and 2 this week, because they cost almost nothing and everything else depends on them. I would not ship a specific allocation until both are done. Recommendation 3 is the only allocation advice I would stand behind today, and only because, at the 6-month floor, the tested range from 0% to 25% shows no added breach and no forced sale, at a cost of 0.65 to 1.31 months in a bear window at 5% to 10%. I would not ship anything based on the cohorts yet: they cover 7.8% of revenue (Finding 8). I would hold Recommendation 5 as the real unlock, because Finding 7 shows the largest uncertainty in this model is a question only real billing data can answer.

## Tying the output to cost

The model reports runway in months. The board will ask what that is in dollars. These are the observed inputs and the assumed ones, kept apart.

> [!NOTE]
> ⚠️ **[ILLUSTRATIVE ASSUMPTION]**: The reserve in dollars is not observed. It is derived from an assumed starting runway. Every dollar figure below scales with that assumption.

**Formulas**

- `runway_months = reserve_usd / net_burn_usd`
- `starting_reserve_usd = starting_runway_months x month_0_net_burn_usd`
- `bitcoin_holding_usd = allocation x starting_reserve_usd`
- `net_burn_usd = operating_cost_usd - revenue_usd`

| Input | Value | Kind |
|:---|:---|:---|
| Trailing monthly revenue | $88,796 | Observed |
| Monthly customer churn | 2.35% | Observed |
| Monthly new-customer rate | 2.71% | Observed |
| Operating cost multiple | 1.25 times revenue, so $110,995 a month | Assumed |
| Month-0 net burn | $22,199 a month | Derived from the assumed cost |
| Starting runway | 24 months, so a reserve of $532,775 | Assumed |

*Source:* `results/20_runway_inputs.csv`.

**Observed result, scaled by the assumed reserve.** The median bear-window effect of a 25% allocation is -$60,176 (`median_effect_treasury_usd` at `allocation = 0.25`, `regime = BEAR`), which is 11.3% of the reserve. That ratio does not depend on the starting runway, because the effect scales with the holding. The dollar figure does:

| Assumed starting runway | Reserve | Bitcoin holding at 25% | Median bear-window loss at 25% |
|:---|:---|:---|:---|
| 18 months | $399,581 | $99,895 | $45,132 |
| 24 months | $532,775 | $133,194 | $60,176 |
| 30 months | $665,968 | $166,492 | $75,220 |

**Why months and dollars differ.** The loss is 11.3% of the reserve, yet the model reports 3.27 months, which is 13.6% of the 24-month starting runway. Runway is a ratio. Net burn here is small (about a fifth of operating cost) and rises as customers churn, so the same dollars cost more months than a flat division suggests. I have not converted dollars to months with a fixed rate, because the model computes runway directly month by month.

**What I would not claim.** This is not a saving. A bear-window loss of about $60,000 is a cost the board chooses to risk in exchange for a bull-window gain, and the same 25% gives +$160,462 in the median bull window. The trade is about the width of the range, not an average.

## How I would validate it

The repository's nine pass marks test whether the code can find an effect that the same author planted. That is a test of the code. It passes by construction, apart from sampling noise, and it says nothing about the world.

**What would be informative** is a backtest on outcomes the author did not write: the company's own billing history. I would decide the pass marks before looking:

| Pass mark, fixed in advance | Test |
|:---|:---|
| Out-of-sample forecast | Fit the lag profile on the first 70% of days, then forecast the last 30%. The Bitcoin model must beat a forecast without Bitcoin. |
| Existence at neighbouring settings | The HAC and permutation p-values are both below 0.05 at the chosen lag order and at one order either side |
| Stable timing | Peak lag in the two halves differs by no more than 1 day |
| Clean placebo | Accounts with no plausible crypto link do not trip the detector at the same settings |

I would also report the false-alarm rate of the test on a null series (Finding 9) next to every p-value.

**Why I have not run this on the synthetic ledger.** The ledger was written to contain the effect, so a pass is guaranteed and a fail would be a bug. Running it and reporting the result would look like evidence and would be none. It stays a proposal until real billing data exists.

## Questions I would put to the stakeholders

| # | Question | Why it changes the answer |
|:---|:---|:---|
| 1 | What decision does this drive: whether to hold any Bitcoin, or how much? | Finding 5 argues for a small start. A yes or no decision needs a different analysis. |
| 2 | Who owns the runway floor and the tolerance, and are 6 months and 5% theirs? | Finding 4: moving the floor changes the limit |
| 3 | What does a false alarm cost against a miss? | Forgoing the bull case (+8.73 months at 25%) against a breach in a crash |
| 4 | How fast can the company sell Bitcoin, and at what cost? | Finding 5 assumes a sale is possible at the month-end price |
| 5 | Do investors or lenders hold the company to a cash covenant? | A covenant would make the floor a contract, not a preference |
| 6 | Will new customers keep arriving at the observed rate? | Finding 6: this assumption decides whether the base case is safe |
| 7 | Do real crypto customers cut spend when Bitcoin falls, and for how long? | Finding 7: this is the largest unknown |

## What I would challenge in this design

1. **One author wrote the data, the tests and the model.** The synthetic ledger and the pass marks share a creator, so the nine pass marks are tests of the code. I disclosed it in every figure. It does not go away.
2. **The channel form was chosen, then recovered.** The estimated channel reacts to returns over a few days and so recovers by construction. A level-following channel was added only as an assumed stress. The truth could be either.
3. **The floor, the tolerance and the regime thresholds are arbitrary.** Six months, 5%, and plus or minus 25% for bull and bear markets are defensible, but I picked them. Finding 4 shows the floor matters.
4. **Overlapping windows overstate the sample.** I reported about 9 independent periods, but headline counts still use 456 and 104 (Finding 3).
5. **Small net burn amplifies runway swings.** Runway divides by a number that is a fifth of operating cost, so modest dollar losses become large month losses.
6. **There is no sell-down policy.** The model sells Bitcoin only when cash runs out. A real treasury would rebalance, and I do not model it.
7. **Cohort sorting uses one signal.** A single 14-day lagged return decides the cohorts, and `V9_cohort_precision` treats the CRM label as the truth, which is itself imperfect.
8. **Two revenue bases are used.** The runway model uses the last three months and the cohort view uses the last 90 days. The shares agree to the first decimal, but it is one more thing to explain.
9. **The HAC test over-rejects** (Finding 9), and I report its p-value beside the permutation p-value for that reason. The header of `scripts/03_lag_diagnostics.py` records one pass-mark correction after a demo run, to `V4_mean_lag`, and none to `V2_placebo_clean`.

## What was not verified or left out

- **Finding 9 is not reproducible from committed files.** It needs the git-ignored price panel and an uncommitted script. How to verify: rebuild the panel with `scripts/01_build_database.py` and `scripts/03_lag_diagnostics.py`, then redo the checks as described.
- **The limit at other floors is not computed.** Finding 4 shows the added breach at five allocations. The exact limit at an 8-month floor needs a model re-run.
- **Findings 2 and 3 group windows by start date within 28 days.** A different grouping gives a different episode count. The conclusion that the tail is a few episodes does not depend on the exact number.
- **No real data of any kind was tested.** Every customer and cost figure is simulated or assumed.
- **Not modelled:** tax, accounting treatment, custody, liquidity, the cost of selling, any other asset, any horizon but 12 months.
- **I chose which findings to include.** I did not test lag-order choices other than those already in `results/08_sensitivity_grid.csv`, the cohort thresholds `t2_high` and `t2_moderate`, or the 14-day signal window.
