<p align="center">
  <img src="visuals/design/exec_summary_header.svg" alt="The Bitcoin in the reserve, not the revenue it puts at risk, drives the runway loss. Chart: median runway lost to the reserve in a bear market, by share of the reserve in Bitcoin. 5% loses 0.65 months, 10% loses 1.31, 25% loses 3.27 and 50% loses 6.55. Share of all 456 replayed windows with an added breach of the 6-month floor: 0.0%, 0.0%, 0.0% and 4.2%. Model output on a simulated company." width="100%">
</p>

# Executive Summary: Bitcoin in the Reserve and the 12-Month Cash Runway

> For the board of a seed-stage SaaS company weighing a corporate Bitcoin reserve. Written by `Dgs-analytics`. Full evidence is in [`README.md`](README.md) and [`docs/FINDINGS_AND_RECOMMENDATIONS.md`](docs/FINDINGS_AND_RECOMMENDATIONS.md).

> [!IMPORTANT]
> ⚠️ **[SYNTHETIC DATA NOTICE]**: Bitcoin prices are real. The customer ledger is simulated, and the link between Bitcoin and customer spend is planted in one customer group. The customer findings below show that the method works. They do not show what your customers do.

> [!NOTE]
> ⚠️ **[ILLUSTRATIVE ASSUMPTION]**: Starting runway (24 months), operating cost (1.25 times revenue) and the runway floor (6 months) are stand-ins. The ledger holds no cost or cash data. Replace them with your own figures before relying on any runway number.

## Bottom line

In this model, **the Bitcoin held in the reserve, not the revenue it puts at risk, drives the runway loss.** At 25% of the reserve in Bitcoin, a bear market costs **3.27 months** of runway through the reserve and only **0.23 months** through lost customer revenue. The model finds **no added breach of the 6-month floor up to 26%** of the reserve in Bitcoin and keeps the added risk within a 5% tolerance up to 51%. Those lines are fragile: they rest on about nine independent years of history, on assumptions the ledger cannot confirm, and on lost revenue recovering within about a week. Settle the base-case runway first. In 11 of 18 assumption combinations tested, the company breaches the floor with no Bitcoin at all.

## The question

A board that copies the MicroStrategy playbook moves idle cash into Bitcoin. Two things can then go wrong together. The reserve shrinks when Bitcoin falls, and customers whose spend follows Bitcoin may spend less a few days later. The audit asks how many months of runway that costs, and where the allocation should stop.

## What was measured

| Finding | Number | What it means |
|:---|:---|:---|
| Customer spend follows Bitcoin with a delay | Peak at **4 days**; total effect **2.71** against **3.00** planted | The method recovers a planted effect. It is a method check, not a market result. |
| Behaviour sorts customers better than the CRM label | Out-of-sample effect **3.07** (high), **2.04** (moderate), **0.10** (none) | Sort accounts by what they do, not by what the CRM says |
| Exposure is hard to see in current revenue | **39.7%** crypto by CRM label, **7.8%** confirmed by behaviour, **66.6%** too new to score | The responsive share is a lower bound |
| Method self-check | **8 of 9** pass marks | The placebo group tripped the detector (p = 0.044 and 0.048) |

## What an allocation costs

Median change in month-12 runway in bear markets (Bitcoin down 25% or more over the window), 104 of 456 replayed 12-month windows:

| Share of reserve in Bitcoin | Runway change from the reserve | Added breach, all windows | Added breach, bear windows |
|:---|:---|:---|:---|
| 5% | -0.65 months | 0.0% | 0.0% |
| 10% | -1.31 months | 0.0% | 0.0% |
| 25% | -3.27 months | 0.0% | 0.0% |
| 50% | -6.55 months | 4.2% | 18.3% |

The reserve effect grows in direct proportion to the allocation. The revenue effect does not change with it. In bull markets the same 25% adds **8.73** months, so the trade is about the width of the range, not the average. In the five worst Bitcoin years, 50% in Bitcoin breaches the floor in **2 of 5**. At 25%, none breach, but the worst year bottoms at **6.33** months, a whisker above the floor.

## What would change the answer

| Risk to the conclusion | Evidence |
|:---|:---|
| **Lost revenue stays down instead of recovering.** The estimated channel recovers within about a week. If it persisted (an assumption, not an estimate), 25% in Bitcoin would add a breach in **5.0%** of windows, and the 26% line would fail. | `results/25_robustness.csv` |
| **The base case is already unsafe.** The allocation line only means something where the company is safe without Bitcoin: 7 of 18 combinations. There, 25% adds a breach in **0.0% to 0.9%** of windows. | `results/24_assumption_grid.csv` |
| **Thin history.** 456 overlapping windows are about **9** independent periods, and the two worst years start in December 2017 and November 2021. | `results/20_runway_inputs.csv` |

## What I would decide first

These are proposals. Each is labelled with how far it was tested.

1. **Fix the base-case runway and floor before choosing an allocation.** *Computed:* where the company already breaches without Bitcoin, the allocation question is secondary.
2. **If the board proceeds, treat 26% as a ceiling to test, not a target.** *Computed* for the cost: a 5% to 10% allocation costs **0.65 to 1.31** months in a bear window. *Proposed* for the size: that cost is the board's risk appetite to set, not the model's.
3. **Measure the Bitcoin link in the company's own billing before relying on it.** *Proposed, not tested:* the synthetic ledger cannot say whether real customers react, how fast, or whether the effect fades.

## How it was built

Real daily `BTC-USD` closes from 2017 to September 2026, a seeded synthetic ledger of 350 accounts, `SQL` views for cohorts and the crash-day study, and `Python` (`Pandas`, `Statsmodels`) for lag selection and the runway replay. Seven interactive charts are linked from the [`README.md`](README.md#interactive-charts-on-flourish).

## What was not tested

- Any real customer ledger, real cost data or real cash balance.
- Tax, accounting treatment, custody, liquidity or the cost of selling Bitcoin at a loss.
- Any asset other than Bitcoin, and any horizon other than 12 months.

This is an analytical exercise, not investment advice.
