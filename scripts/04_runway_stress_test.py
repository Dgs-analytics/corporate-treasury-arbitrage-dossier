#!/usr/bin/env python
"""
04_runway_stress_test.py
========================
Repository : corporate-treasury-arbitrage-dossier
Stage      : 4 of 5  (12-month cash runway stress test)

QUESTION
--------
A SaaS company holds part of its cash reserve in Bitcoin. Part of its revenue
also comes from customers whose spend follows Bitcoin with a lag (the channel
measured in script 03). If Bitcoin falls, the reserve shrinks AND revenue
shrinks a few days later. How much of the 12-month cash runway does each
allocation level put at risk, and where is the line the company should not cross?

HOW THE MODEL WORKS (plain language)
------------------------------------
1. Start from the company's CURRENT position: trailing revenue, revenue share of
   crypto customers, churn and new-logo rate all come from the ledger.
2. Take every 12-month window of real BTC history (a new start date every 7
   days from 2017 on) and replay it against that position.
3. In each window, crypto-customer revenue moves with the BTC returns of the
   previous days, using the lag profile estimated in script 03
   (`results/04_distributed_lag_profile.csv`). Other revenue does not move.
4. The reserve is split into cash and BTC. Costs are fixed. Each month the net
   burn (costs minus revenue) is paid from the whole reserve.
5. Runway at a month = reserve value divided by that month's net burn.
   A BREACH is any month where runway drops below the policy floor, or the
   reserve is gone.

The four runs behind every number (so each effect can be separated):

| Run          | BTC allocation | Revenue channel |
|--------------|----------------|-----------------|
| `NONE`       | 0              | off             |
| `REV_ONLY`   | 0              | on              |
| `TREAS_ONLY` | a              | off             |
| `FULL`       | a              | on              |

Dollar effects add up exactly. The compounding appears only in runway months
(a ratio) and in breach counts, because a smaller reserve is divided by a bigger
burn. The output reports both.

WHAT IS OBSERVED AND WHAT IS ASSUMED
------------------------------------
OBSERVED (computed from the database): trailing monthly revenue, crypto revenue
share, monthly churn, new-logo rate, BTC history.
ESTIMATED (script 03): the lag profile and its 90 percent interval.
ASSUMED (a stand-in the business must replace): operating cost multiple, starting
runway, policy floor, allocation levels. They are listed in the ASSUMPTIONS block
below and written to `20_runway_inputs.csv` with kind = ASSUMED. The ledger has no
cost or cash data, so no cost or cash figure here is an observation.

The estimated channel reacts to RETURNS over the last few days, so a crash cuts crypto
revenue for about a week and then it recovers. `25_robustness.csv` also shows an
ASSUMED alternative in which exposed revenue follows the BTC price LEVEL and stays
down. That alternative is not estimated from any data.

Granger-style lags describe predictive timing, not mechanism. Here the mechanism
exists because the simulation planted it.

HOW TO RUN (Anaconda Prompt, repository root, environment active)
-----------------------------------------------------------------
    python scripts/04_runway_stress_test.py          # real run, needs a FULL run of script 03
    python scripts/04_runway_stress_test.py --demo   # synthetic-BTC database, never published

OUTPUT (real runs: `results/`, demo runs: `data/raw/demo_results/`)
------
  20_runway_inputs.csv             observed, estimated and assumed inputs
  21_window_outcomes.csv           one row per window and allocation (main case)
  22_scenario_summary.csv          allocation by BTC regime
  23_worst_windows_monthly.csv     month-by-month path of the 5 worst separate windows
  24_assumption_grid.csv           breach and cash-out shares across assumption cells
  25_robustness.csv                exposure basis, channel strength and channel shape checks
  26_allocation_curve.csv          breach share for allocations 0 to 60 percent
  27_runway_run_metadata.json      settings, versions, integrity-check log
"""

from __future__ import annotations

import argparse
import itertools
import json
import platform
import sqlite3
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import scipy

warnings.filterwarnings("ignore")

# ----------------------------------------------------------------------------
# PATHS
# ----------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"

# ----------------------------------------------------------------------------
# ASSUMPTIONS (ILLUSTRATIVE: stand-ins for figures the business would supply)
# ----------------------------------------------------------------------------
OPEX_MULT_MAIN = 1.25                  # monthly operating cost = 1.25 x trailing monthly revenue
START_RUNWAY_MAIN = 24                 # months of runway at the start of every window
RHO_MAIN = 1.0                         # share of the observed new-logo rate that continues
RUNWAY_FLOOR_MONTHS = 6                # policy floor: below this the company must raise or cut
ALLOCATIONS = [0.0, 0.05, 0.10, 0.25, 0.50]   # share of the reserve held in BTC
GRID_OPEX = [1.10, 1.25, 1.50]
GRID_RUNWAY = [18, 24, 30]
GRID_RHO = [0.0, 1.0]
PERSISTENT_GAMMAS = [0.25, 0.50]       # elasticity of exposed revenue to the BTC price level (alternative channel, not estimated)
ADDED_BREACH_TOLERANCE = 0.05          # risk appetite for the allocation limit (5 percent of windows)

# ----------------------------------------------------------------------------
# MODEL SETTINGS (not assumptions about the business)
# ----------------------------------------------------------------------------
HORIZON_MONTHS = 12
DAYS_PER_MONTH = 30
HORIZON_DAYS = HORIZON_MONTHS * DAYS_PER_MONTH
WINDOW_STEP_DAYS = 7
RUNWAY_CAP = 99.0                      # runway shown when the month has no net burn
BEAR_RETURN = -0.25                    # window BTC return at or below this = BEAR
BULL_RETURN = 0.25                     # window BTC return at or above this = BULL
CURVE_MAX, CURVE_STEP = 0.60, 0.01
WORST_N = 5
EXPOSED = "WEB3_CRYPTO"
REGIMES = ["ALL", "BEAR", "SIDEWAYS", "BULL"]


# ----------------------------------------------------------------------------
# HELPERS
# ----------------------------------------------------------------------------
def banner(title: str) -> None:
    print("\n" + "=" * 78 + f"\n{title}\n" + "=" * 78)


def save_csv(df: pd.DataFrame, out_dir: Path, name: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    df.round(6).to_csv(out_dir / name, index=False)


def usd(x: float) -> str:
    return f"${x:,.0f}"


# ----------------------------------------------------------------------------
# INPUTS
# ----------------------------------------------------------------------------
def load_inputs(demo: bool):
    db_path = DATA_DIR / ("treasury_demo.db" if demo else "treasury.db")
    res_dir = (DATA_DIR / "raw" / "demo_results") if demo else (REPO_ROOT / "results")
    if not db_path.exists():
        raise SystemExit(f"{db_path.name} not found. Run scripts/01_build_database.py first.")
    conn = sqlite3.connect(db_path)
    have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    for needed in ("v_monthly_revenue", "v_monthly_logo_churn", "v_cohort_revenue_exposure", "btc_daily", "accounts", "data_provenance"):
        if needed not in have:
            raise SystemExit(f"{needed} is missing. Run sql/02_analytical_views.sql in DBeaver (Alt+X) first.")
    for needed in ("04_distributed_lag_profile.csv", "06_lag_summary.csv", "00_run_metadata.json"):
        if not (res_dir / needed).exists():
            raise SystemExit(f"{needed} not found in {res_dir.relative_to(REPO_ROOT).as_posix()}/. Run scripts/03_lag_diagnostics.py first.")
    meta3 = json.loads((res_dir / "00_run_metadata.json").read_text(encoding="utf-8"))
    prov = pd.read_sql("SELECT table_name, origin FROM data_provenance", conn).set_index("table_name")["origin"]
    btc_origin = str(prov["btc_daily"])
    if not demo:
        if btc_origin != "REAL_MARKET_DATA":
            raise SystemExit("The database holds synthetic BTC. Use --demo, or rebuild with scripts/01_build_database.py.")
        if meta3.get("mode") != "full":
            raise SystemExit(f"Script 03 results are from a '{meta3.get('mode')}' run. Re-run script 03 without --quick or --demo.")
        if meta3.get("btc_origin") != "REAL_MARKET_DATA":
            raise SystemExit("Script 03 results were not produced on real BTC data. Re-run script 03.")
    return conn, res_dir, meta3, btc_origin


def observed_inputs(conn) -> SimpleNamespace:
    last_date = pd.Timestamp(conn.execute("SELECT MAX(spend_date) FROM daily_account_spend").fetchone()[0])
    last_month = last_date.strftime("%Y-%m") if last_date == last_date + pd.offsets.MonthEnd(0) else (last_date - pd.offsets.MonthBegin(1)).strftime("%Y-%m")
    rev = pd.read_sql("SELECT revenue_month, customer_vertical, revenue_usd FROM v_monthly_revenue", conn)
    rev = rev[rev.revenue_month <= last_month]
    months3 = sorted(rev.revenue_month.unique())[-3:]
    r3 = rev[rev.revenue_month.isin(months3)]
    total3 = float(r3.revenue_usd.sum())
    web3_3 = float(r3[r3.customer_vertical == EXPOSED].revenue_usd.sum())
    churn = pd.read_sql("SELECT churn_month, accounts_at_start, monthly_churn_rate FROM v_monthly_logo_churn", conn)
    churn = churn[churn.churn_month <= last_month].tail(12)
    start12 = (pd.Timestamp(last_month + "-01") - pd.DateOffset(months=11)).strftime("%Y-%m-%d")
    signups = int(conn.execute("SELECT COUNT(*) FROM accounts WHERE signup_date >= ? AND signup_date <= ?",
                               (start12, (pd.Timestamp(last_month + "-01") + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d"))).fetchone()[0])
    coh = pd.read_sql("SELECT group_name, revenue_share, trailing_revenue_usd FROM v_cohort_revenue_exposure WHERE group_type = 'BEHAVIORAL_COHORT'", conn)
    detected = float(coh[coh.group_name.isin(["HIGH_SENSITIVITY", "MODERATE_SENSITIVITY"])].revenue_share.sum())
    btc = pd.read_sql("SELECT price_date, close_usd FROM btc_daily ORDER BY price_date", conn, parse_dates=["price_date"]).set_index("price_date")
    btc = btc.asfreq("D")
    if btc.close_usd.isna().any():
        raise SystemExit("btc_daily has gaps. Rebuild the database with script 01.")
    return SimpleNamespace(
        last_complete_month=last_month, revenue_months=months3, r0=total3 / len(months3), crm_share=web3_3 / total3,
        cohort_share=detected, churn=float(churn.monthly_churn_rate.mean()), churn_months=len(churn),
        signup_rate=signups / 12.0 / float(churn.accounts_at_start.mean()), signups_12m=signups,
        btc_close=btc.close_usd, btc_first=btc.index[0], btc_last=btc.index[-1])


def load_channel(res_dir: Path) -> SimpleNamespace:
    prof = pd.read_csv(res_dir / "04_distributed_lag_profile.csv")
    prof = prof[prof.vertical == EXPOSED].sort_values("lag_days")
    summ = pd.read_csv(res_dir / "06_lag_summary.csv").set_index("vertical").loc[EXPOSED]
    if str(summ["spec"]) != "level":
        raise SystemExit("Script 03 chose the differenced specification. This stress test supports the level specification only.")
    detected = bool(summ["channel_detected"])
    beta = prof.beta.to_numpy(float) if detected else np.zeros(len(prof))
    return SimpleNamespace(beta=beta, detected=detected, k=len(prof), long_run=float(summ["long_run_sum"]),
                           lr_lo=float(summ["long_run_sum_ci90_lo"]), lr_hi=float(summ["long_run_sum_ci90_hi"]),
                           mean_lag=float(summ["mean_lag"]), peak_lag=int(summ["peak_lag"]))


# ----------------------------------------------------------------------------
# WINDOW ARRAYS
# ----------------------------------------------------------------------------
def build_windows(close: pd.Series, beta: np.ndarray, strength: float = 1.0) -> SimpleNamespace:
    """For every window start: BTC price relative to the start, and the revenue multiplier of crypto customers
    relative to the start, exp(S_t - S_start), where S_t = sum_k beta_k * r_(t-k)."""
    r = np.log(close).diff()
    s = sum(beta[k - 1] * strength * r.shift(k) for k in range(1, len(beta) + 1))
    s_arr, p_arr = s.to_numpy(), close.to_numpy()
    first_valid = int(np.argmax(~np.isnan(s_arr)))
    starts = np.arange(first_valid, len(close) - HORIZON_DAYS, WINDOW_STEP_DAYS)
    if len(starts) < 50:
        raise SystemExit("Too few windows. The BTC history is too short.")
    d = np.arange(1, HORIZON_DAYS + 1)
    idx = starts[:, None] + d[None, :]
    price_rel = p_arr[idx] / p_arr[starts][:, None]
    mult_rel = np.exp(s_arr[idx] - s_arr[starts][:, None])
    run_max = np.maximum.accumulate(np.maximum(price_rel, 1.0), axis=1)
    return SimpleNamespace(starts=starts, start_dates=close.index[starts], end_dates=close.index[starts + HORIZON_DAYS],
                           price_rel=price_rel, mult_rel=mult_rel, win_return=price_rel[:, -1] - 1.0,
                           max_dd=(price_rel / run_max - 1.0).min(axis=1))


def regime_of(win_return: np.ndarray) -> np.ndarray:
    return np.where(win_return <= BEAR_RETURN, "BEAR", np.where(win_return >= BULL_RETURN, "BULL", "SIDEWAYS"))


# ----------------------------------------------------------------------------
# THE MODEL
# ----------------------------------------------------------------------------
def simulate(w: SimpleNamespace, obs: SimpleNamespace, alloc: float, channel_on: bool, opex_mult: float, start_runway: float,
             rho: float, share: float) -> SimpleNamespace:
    """Vectorised over all windows. Returns month-end paths with shape (windows, 12)."""
    r0 = obs.r0
    opex = opex_mult * r0
    t0 = start_runway * (opex - r0)
    factor = max(1.0 - obs.churn + rho * obs.signup_rate, 0.0)
    days = np.arange(1, HORIZON_DAYS + 1)
    retention = factor ** (days / DAYS_PER_MONTH)
    mult = w.mult_rel if channel_on else np.ones_like(w.mult_rel)
    rev_daily = (r0 / DAYS_PER_MONTH) * (share * mult + (1.0 - share)) * retention[None, :]
    revenue = rev_daily.reshape(len(w.starts), HORIZON_MONTHS, DAYS_PER_MONTH).sum(axis=2)
    burn = opex - revenue
    cumburn = np.cumsum(burn, axis=1)
    btc_value = alloc * t0 * w.price_rel[:, DAYS_PER_MONTH - 1::DAYS_PER_MONTH]
    cash = (1.0 - alloc) * t0 - cumburn
    total = cash + btc_value
    with np.errstate(divide="ignore", invalid="ignore"):
        runway = np.where(burn > 0, total / burn, RUNWAY_CAP)
    runway = np.where(total <= 0, 0.0, np.clip(runway, 0.0, RUNWAY_CAP))
    return SimpleNamespace(t0=t0, opex=opex, revenue=revenue, burn=burn, cash=cash, btc_value=btc_value, total=total, runway=runway)


def run_four(w, obs, alloc, opex_mult, start_runway, rho, share) -> SimpleNamespace:
    return SimpleNamespace(
        none=simulate(w, obs, 0.0, False, opex_mult, start_runway, rho, share),
        rev=simulate(w, obs, 0.0, True, opex_mult, start_runway, rho, share),
        treas=simulate(w, obs, alloc, False, opex_mult, start_runway, rho, share),
        full=simulate(w, obs, alloc, True, opex_mult, start_runway, rho, share))


def breach_flags(sim: SimpleNamespace) -> np.ndarray:
    return ((sim.runway < RUNWAY_FLOOR_MONTHS) | (sim.total <= 0)).any(axis=1)


# ----------------------------------------------------------------------------
# INTEGRITY CHECKS (the script stops if any fails)
# ----------------------------------------------------------------------------
def integrity_checks(w, obs, ch) -> list[str]:
    log = []
    # 1. Independent day-by-day loop must equal the vectorised model for a handful of windows.
    alloc, om, sr, rho, share = 0.25, OPEX_MULT_MAIN, START_RUNWAY_MAIN, RHO_MAIN, obs.crm_share
    sim = simulate(w, obs, alloc, True, om, sr, rho, share)
    opex = om * obs.r0
    t0 = sr * (opex - obs.r0)
    f = max(1.0 - obs.churn + rho * obs.signup_rate, 0.0)
    worst = 0.0
    for i in np.linspace(0, len(w.starts) - 1, 6).astype(int):
        cum = 0.0
        for m in range(HORIZON_MONTHS):
            rev_m = 0.0
            for dd in range(1, DAYS_PER_MONTH + 1):
                day = m * DAYS_PER_MONTH + dd
                rev_m += obs.r0 / DAYS_PER_MONTH * (share * w.mult_rel[i, day - 1] + 1.0 - share) * f ** (day / DAYS_PER_MONTH)
            cum += opex - rev_m
        total12 = (1 - alloc) * t0 - cum + alloc * t0 * w.price_rel[i, HORIZON_DAYS - 1]
        worst = max(worst, abs(total12 - sim.total[i, -1]))
    assert worst < 1e-6, f"Loop check failed: max gap {worst}"
    log.append(f"day-by-day loop equals vectorised model (max gap {worst:.1e} USD, 6 windows)")
    # 2. Dollar effects are additive.
    r = run_four(w, obs, alloc, om, sr, rho, share)
    gap = np.abs((r.full.total[:, -1] - r.none.total[:, -1]) - (r.treas.total[:, -1] - r.none.total[:, -1]) - (r.rev.total[:, -1] - r.none.total[:, -1])).max()
    assert gap < 1e-6, f"Additivity failed: {gap}"
    log.append(f"dollar effects add up exactly (max gap {gap:.1e} USD)")
    # 3. A flat BTC market changes nothing: all four runs coincide.
    flat = pd.Series(100.0, index=obs.btc_close.index)
    wf = build_windows(flat, ch.beta if ch.detected else np.ones(ch.k))
    rf = run_four(wf, obs, 0.5, om, sr, rho, share)
    spread = max(np.abs(rf.full.total - rf.none.total).max(), np.abs(rf.treas.total - rf.none.total).max(), np.abs(rf.rev.total - rf.none.total).max())
    assert spread < 1e-6, f"Flat-market check failed: {spread}"
    log.append(f"flat BTC leaves all four runs identical (max gap {spread:.1e} USD)")
    # 4. Month-0 runway equals the assumed starting runway.
    assert abs(sim.t0 / (sim.opex - obs.r0) - sr) < 1e-9
    log.append("starting reserve equals the assumed starting runway times month-0 burn")
    return log


# ----------------------------------------------------------------------------
# OUTPUT BUILDERS
# ----------------------------------------------------------------------------
def window_table(w, obs, alloc_list, cell) -> pd.DataFrame:
    om, sr, rho, share = cell
    reg = regime_of(w.win_return)
    rows = []
    for a in alloc_list:
        r = run_four(w, obs, a, om, sr, rho, share)
        rn = r.none.runway[:, -1]
        d_t = r.treas.runway[:, -1] - rn
        d_r = r.rev.runway[:, -1] - rn
        b_full, b_zero = breach_flags(r.full), breach_flags(r.rev)
        below = (r.full.runway < RUNWAY_FLOOR_MONTHS) | (r.full.total <= 0)
        first = np.where(below.any(axis=1), below.argmax(axis=1) + 1, np.nan)
        need = (r.full.cash < 0).any(axis=1) & (a > 0)
        sale_idx = (r.full.cash < 0).argmax(axis=1)
        sale_price = w.price_rel[:, DAYS_PER_MONTH - 1::DAYS_PER_MONTH][np.arange(len(sale_idx)), sale_idx]
        rows.append(pd.DataFrame({
            "start_date": w.start_dates.strftime("%Y-%m-%d"), "end_date": w.end_dates.strftime("%Y-%m-%d"),
            "btc_window_return": w.win_return, "btc_max_drawdown": w.max_dd, "regime": reg, "allocation": a,
            "reserve_t12_none_usd": r.none.total[:, -1], "reserve_t12_full_usd": r.full.total[:, -1],
            "effect_treasury_usd": r.treas.total[:, -1] - r.none.total[:, -1], "effect_revenue_usd": r.rev.total[:, -1] - r.none.total[:, -1],
            "runway_t12_none": rn, "runway_t12_full": r.full.runway[:, -1], "runway_effect_treasury": d_t, "runway_effect_revenue": d_r,
            "runway_effect_interaction": r.full.runway[:, -1] - rn - d_t - d_r,
            "min_runway_full": r.full.runway.min(axis=1), "breach_full": b_full, "breach_at_zero_allocation": b_zero,
            "breach_added_by_allocation": b_full & ~b_zero, "first_breach_month": first,
            "reserve_exhausted": (r.full.total <= 0).any(axis=1), "btc_sale_needed": need,
            "btc_price_rel_at_first_sale": np.where(need, sale_price, np.nan), "btc_sale_at_loss": need & (sale_price < 1.0)}))
    return pd.concat(rows, ignore_index=True)


def summarise(win: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for a, reg in itertools.product(sorted(win.allocation.unique()), REGIMES):
        sub = win[(win.allocation == a) & ((win.regime == reg) | (reg == "ALL"))]
        if sub.empty:
            continue
        q = lambda c, p: float(np.percentile(sub[c], p))
        rows.append({"allocation": a, "regime": reg, "n_windows": len(sub),
                     "reserve_t12_p05_usd": q("reserve_t12_full_usd", 5), "reserve_t12_median_usd": q("reserve_t12_full_usd", 50),
                     "reserve_t12_p95_usd": q("reserve_t12_full_usd", 95),
                     "runway_t12_median_none": float(sub.runway_t12_none.median()), "runway_t12_median_full": float(sub.runway_t12_full.median()),
                     "runway_t12_p05_full": q("runway_t12_full", 5), "min_runway_p05_full": q("min_runway_full", 5),
                     "median_effect_treasury_usd": float(sub.effect_treasury_usd.median()), "median_effect_revenue_usd": float(sub.effect_revenue_usd.median()),
                     "median_runway_effect_treasury": float(sub.runway_effect_treasury.median()),
                     "median_runway_effect_revenue": float(sub.runway_effect_revenue.median()),
                     "median_runway_effect_interaction": float(sub.runway_effect_interaction.median()),
                     "breach_share": float(sub.breach_full.mean()), "breach_at_zero_allocation_share": float(sub.breach_at_zero_allocation.mean()),
                     "breach_added_share": float(sub.breach_added_by_allocation.mean()),
                     "reserve_exhausted_share": float(sub.reserve_exhausted.mean()), "btc_sale_needed_share": float(sub.btc_sale_needed.mean()),
                     "btc_sale_at_loss_share": float(sub.btc_sale_at_loss.mean())})
    return pd.DataFrame(rows)


def worst_windows(w, obs, cell) -> pd.DataFrame:
    om, sr, rho, share = cell
    order, picked = np.argsort(w.win_return), []
    for i in order:
        if all(abs(int(w.starts[i]) - int(w.starts[j])) >= HORIZON_DAYS for j in picked):
            picked.append(int(i))
        if len(picked) == WORST_N:
            break
    rows = []
    for rank, i in enumerate(picked, 1):
        for a in ALLOCATIONS:
            s = simulate(w, obs, a, True, om, sr, rho, share)
            t0 = s.t0
            burn0 = s.opex - obs.r0
            rows.append({"window_rank": rank, "start_date": w.start_dates[i].strftime("%Y-%m-%d"), "btc_window_return": w.win_return[i],
                         "allocation": a, "month": 0, "btc_price_rel": 1.0, "reserve_usd": t0, "cash_usd": (1 - a) * t0, "btc_value_usd": a * t0,
                         "net_burn_usd": burn0, "runway_months": t0 / burn0})
            for m in range(HORIZON_MONTHS):
                rows.append({"window_rank": rank, "start_date": w.start_dates[i].strftime("%Y-%m-%d"), "btc_window_return": w.win_return[i],
                             "allocation": a, "month": m + 1, "btc_price_rel": w.price_rel[i, (m + 1) * DAYS_PER_MONTH - 1], "reserve_usd": s.total[i, m],
                             "cash_usd": s.cash[i, m], "btc_value_usd": s.btc_value[i, m], "net_burn_usd": s.burn[i, m], "runway_months": s.runway[i, m]})
    return pd.DataFrame(rows)


def assumption_grid(w, obs) -> pd.DataFrame:
    reg = regime_of(w.win_return)
    rows = []
    for om, sr, rho in itertools.product(GRID_OPEX, GRID_RUNWAY, GRID_RHO):
        for a in ALLOCATIONS:
            full = simulate(w, obs, a, True, om, sr, rho, obs.crm_share)
            zero = simulate(w, obs, 0.0, True, om, sr, rho, obs.crm_share)
            b, b0 = breach_flags(full), breach_flags(zero)
            bear = reg == "BEAR"
            rows.append({"opex_multiple": om, "start_runway_months": sr, "new_logo_replacement": rho, "allocation": a,
                         "baseline_breach_share_all": b0.mean(),
                         "breach_share_all": b.mean(), "breach_added_share_all": (b & ~b0).mean(),
                         "breach_share_bear": b[bear].mean() if bear.any() else np.nan,
                         "breach_added_share_bear": (b & ~b0)[bear].mean() if bear.any() else np.nan,
                         "reserve_exhausted_share_all": (full.total <= 0).any(axis=1).mean(),
                         "is_main_case": bool(om == OPEX_MULT_MAIN and sr == START_RUNWAY_MAIN and rho == RHO_MAIN)})
    return pd.DataFrame(rows)


def robustness(close, obs, ch) -> pd.DataFrame:
    """Main-case breach shares under other exposure bases, channel strengths and channel shapes."""
    rows = []

    def add(form, basis, share, strength_name, factor, w):
        reg = regime_of(w.win_return)
        for a in ALLOCATIONS:
            f = simulate(w, obs, a, True, OPEX_MULT_MAIN, START_RUNWAY_MAIN, RHO_MAIN, share)
            z = simulate(w, obs, 0.0, True, OPEX_MULT_MAIN, START_RUNWAY_MAIN, RHO_MAIN, share)
            b, b0 = breach_flags(f), breach_flags(z)
            rows.append({"channel_form": form, "exposure_basis": basis, "exposed_revenue_share": share, "channel_strength": strength_name,
                         "strength_factor": factor, "allocation": a, "breach_share_all": b.mean(), "breach_added_share_all": (b & ~b0).mean(),
                         "breach_added_share_bear": (b & ~b0)[reg == "BEAR"].mean() if (reg == "BEAR").any() else np.nan,
                         "median_runway_t12": float(np.median(f.runway[:, -1]))})

    bases = {"CRM_LABEL": obs.crm_share, "COHORT_DETECTED_LOWER_BOUND": obs.cohort_share}
    strengths = {"CI90_LOW": ch.lr_lo / ch.long_run, "POINT": 1.0, "CI90_HIGH": ch.lr_hi / ch.long_run} if ch.detected else {"CHANNEL_OFF": 1.0}
    for (bname, share), (sname, strength) in itertools.product(bases.items(), strengths.items()):
        add("ESTIMATED_TRANSIENT", bname, share, sname, strength, build_windows(close, ch.beta, strength))
    # ILLUSTRATIVE ASSUMPTION: crypto customers also scale spend with the BTC price LEVEL (revenue multiplier x price_rel ** gamma).
    # The estimated channel reacts to returns and fades within days. Real customers may react to the level and stay down.
    w0 = build_windows(close, ch.beta, 1.0)
    for gamma in PERSISTENT_GAMMAS:
        wp = SimpleNamespace(**vars(w0))
        wp.mult_rel = w0.mult_rel * np.power(w0.price_rel, gamma)
        add("ASSUMED_PERSISTENT", "CRM_LABEL", obs.crm_share, f"GAMMA_{gamma:.2f}", gamma, wp)
    return pd.DataFrame(rows)


def allocation_curve(w, obs) -> pd.DataFrame:
    reg = regime_of(w.win_return)
    zero = breach_flags(simulate(w, obs, 0.0, True, OPEX_MULT_MAIN, START_RUNWAY_MAIN, RHO_MAIN, obs.crm_share))
    rows = []
    for a in np.round(np.arange(0.0, CURVE_MAX + 1e-9, CURVE_STEP), 2):
        f = simulate(w, obs, a, True, OPEX_MULT_MAIN, START_RUNWAY_MAIN, RHO_MAIN, obs.crm_share)
        b = breach_flags(f)
        added = b & ~zero
        rows.append({"allocation": a, "breach_share_all": b.mean(), "breach_added_share_all": added.mean(),
                     "breach_added_share_bear": added[reg == "BEAR"].mean() if (reg == "BEAR").any() else np.nan,
                     "reserve_exhausted_share_all": (f.total <= 0).any(axis=1).mean(),
                     "within_tolerance": bool(added.mean() <= ADDED_BREACH_TOLERANCE)})
    return pd.DataFrame(rows)


def inputs_table(obs, ch, w, btc_origin) -> pd.DataFrame:
    n = len(w.starts)
    rows = [
        ("trailing_monthly_revenue_usd", obs.r0, "OBSERVED", f"mean of {', '.join(obs.revenue_months)} from v_monthly_revenue"),
        ("crypto_revenue_share_crm_label", obs.crm_share, "OBSERVED", "WEB3_CRYPTO share of the same 3 months"),
        ("crypto_revenue_share_cohort_detected", obs.cohort_share, "OBSERVED", "HIGH + MODERATE sensitivity cohorts, v_cohort_revenue_exposure"),
        ("monthly_logo_churn", obs.churn, "OBSERVED", f"mean of the last {obs.churn_months} complete months, v_monthly_logo_churn"),
        ("monthly_new_logo_rate", obs.signup_rate, "OBSERVED", f"{obs.signups_12m} signups in 12 months / 12 / mean accounts at month start"),
        ("btc_history_first_date", obs.btc_first.strftime("%Y-%m-%d"), "OBSERVED", f"btc_daily, origin {btc_origin}"),
        ("btc_history_last_date", obs.btc_last.strftime("%Y-%m-%d"), "OBSERVED", "btc_daily"),
        ("windows_replayed", n, "OBSERVED", f"12-month windows, a new start every {WINDOW_STEP_DAYS} days"),
        ("independent_windows_approx", round((len(obs.btc_close) - HORIZON_DAYS) / HORIZON_DAYS, 1), "OBSERVED", "history length divided by window length: the real sample size"),
        ("lag_profile_lags_used", ch.k, "ESTIMATED", "script 03, 04_distributed_lag_profile.csv"),
        ("channel_long_run_effect", ch.long_run, "ESTIMATED", "script 03, 06_lag_summary.csv"),
        ("channel_long_run_ci90_low", ch.lr_lo, "ESTIMATED", "script 03 block bootstrap"),
        ("channel_long_run_ci90_high", ch.lr_hi, "ESTIMATED", "script 03 block bootstrap"),
        ("channel_peak_lag_days", ch.peak_lag, "ESTIMATED", "script 03"),
        ("opex_multiple_of_revenue", OPEX_MULT_MAIN, "ASSUMED", "ILLUSTRATIVE ASSUMPTION: the ledger holds no cost data"),
        ("starting_runway_months", START_RUNWAY_MAIN, "ASSUMED", "ILLUSTRATIVE ASSUMPTION: the ledger holds no cash data"),
        ("new_logo_replacement_share", RHO_MAIN, "ASSUMED", "share of the observed new-logo rate that continues"),
        ("runway_floor_months", RUNWAY_FLOOR_MONTHS, "ASSUMED", "ILLUSTRATIVE ASSUMPTION: policy floor"),
        ("allocation_levels", "; ".join(f"{a:.0%}" for a in ALLOCATIONS), "ASSUMED", "share of the reserve held in BTC"),
        ("added_breach_tolerance", ADDED_BREACH_TOLERANCE, "ASSUMED", "risk appetite for the allocation limit"),
        ("bear_threshold", BEAR_RETURN, "SETTING", "12-month BTC return at or below this = BEAR"),
        ("bull_threshold", BULL_RETURN, "SETTING", "12-month BTC return at or above this = BULL"),
        ("implied_starting_reserve_usd", START_RUNWAY_MAIN * (OPEX_MULT_MAIN - 1.0) * obs.r0, "DERIVED", "starting runway x month-0 net burn"),
        ("implied_monthly_opex_usd", OPEX_MULT_MAIN * obs.r0, "DERIVED", "opex multiple x trailing revenue"),
    ]
    return pd.DataFrame(rows, columns=["input", "value", "kind", "source_or_derivation"])


# ----------------------------------------------------------------------------
# MAIN
# ----------------------------------------------------------------------------
def main() -> None:
    p = argparse.ArgumentParser(description="12-month cash runway stress test under BTC reserve allocations.")
    p.add_argument("--demo", action="store_true", help="Use data/treasury_demo.db (synthetic BTC). Writes to a git-ignored folder.")
    args = p.parse_args()
    started = time.time()
    conn, res_dir, meta3, btc_origin = load_inputs(args.demo)
    out_dir = (DATA_DIR / "raw" / "demo_results") if args.demo else (REPO_ROOT / "results")
    if args.demo or btc_origin != "REAL_MARKET_DATA":
        print("*** DEMO MODE: BTC is synthetic. These numbers must never be published. ***")

    obs = observed_inputs(conn)
    ch = load_channel(res_dir)
    conn.close()
    if not ch.detected:
        print("NOTE: script 03 found no detectable channel, so the revenue channel is switched off in every run.")
    w = build_windows(obs.btc_close, ch.beta)

    banner("INPUTS")
    print(f"Trailing monthly revenue : {usd(obs.r0)} (months {', '.join(obs.revenue_months)})")
    print(f"Crypto revenue share     : CRM label {obs.crm_share:.1%} | behavioral cohorts detect only {obs.cohort_share:.1%}")
    print(f"Monthly churn            : {obs.churn:.2%} | new-logo rate {obs.signup_rate:.2%}")
    print(f"Channel (script 03)      : long-run {ch.long_run:.2f} [{ch.lr_lo:.2f}, {ch.lr_hi:.2f}], peak lag {ch.peak_lag} days, {ch.k} lags")
    print(f"Windows                  : {len(w.starts)} replayed, about {(len(obs.btc_close) - HORIZON_DAYS) / HORIZON_DAYS:.1f} independent 12-month periods in the history")
    print(f"ASSUMED: opex {OPEX_MULT_MAIN}x revenue, start runway {START_RUNWAY_MAIN} months, floor {RUNWAY_FLOOR_MONTHS} months")

    banner("INTEGRITY CHECKS")
    checks = integrity_checks(w, obs, ch)
    for c in checks:
        print("OK  " + c)

    cell = (OPEX_MULT_MAIN, START_RUNWAY_MAIN, RHO_MAIN, obs.crm_share)
    banner("MAIN CASE: allocation by BTC regime")
    win = window_table(w, obs, ALLOCATIONS, cell)
    summ = summarise(win)
    show = summ[["allocation", "regime", "n_windows", "runway_t12_median_none", "runway_t12_median_full", "breach_share", "breach_added_share",
                 "reserve_exhausted_share", "btc_sale_needed_share", "btc_sale_at_loss_share"]].copy()
    for c in ("breach_share", "breach_added_share", "reserve_exhausted_share", "btc_sale_needed_share", "btc_sale_at_loss_share"):
        show[c] = (show[c] * 100).round(1)
    print(show.round(2).to_string(index=False))
    print("(shares are percent of windows; overlapping windows are not independent)")

    banner("WHERE THE LOSS COMES FROM (median effect on month-12 runway, months)")
    dec = summ[summ.allocation == 0.25][["regime", "median_runway_effect_treasury", "median_runway_effect_revenue", "median_runway_effect_interaction"]]
    print("Allocation 25 percent:\n" + dec.round(2).to_string(index=False))

    banner("WORST SEPARATE 12-MONTH WINDOWS")
    worst = worst_windows(w, obs, cell)
    wk = worst[(worst.month == HORIZON_MONTHS)].pivot_table(index=["window_rank", "start_date", "btc_window_return"], columns="allocation", values="runway_months")
    print(wk.round(1).to_string())

    banner("ALLOCATION LIMIT (added breach share at most %.0f percent of windows)" % (ADDED_BREACH_TOLERANCE * 100))
    curve = allocation_curve(w, obs)
    ok = curve[curve.within_tolerance]
    limit = float(ok.allocation.max()) if len(ok) else float("nan")
    contiguous = bool(curve.within_tolerance.iloc[: int(round(limit / CURVE_STEP)) + 1].all()) if len(ok) else False
    print(f"Highest allocation within tolerance: {limit:.0%}" + ("" if contiguous else "  (NOTE: tolerance is not met contiguously, read the curve)"))
    print(f"Breach already present with no BTC at all: {curve.breach_share_all.iloc[0]:.1%} of windows")

    banner("ASSUMPTION GRID AND ROBUSTNESS")
    grid = assumption_grid(w, obs)
    rob = robustness(obs.btc_close, obs, ch)
    g25 = grid[grid.allocation == 0.25]
    clean = g25[g25.baseline_breach_share_all <= 0.0]
    print(f"25 percent allocation across {len(g25)} assumption cells: {len(g25) - len(clean)} cells already breach in some windows with NO Bitcoin "
          f"(thin runway or no new-logo replacement), so an 'added' breach is not measurable there.")
    if len(clean):
        print(f"  In the {len(clean)} cells with a clean no-Bitcoin baseline, the added breach share ranges from {clean.breach_added_share_all.min():.1%} to "
              f"{clean.breach_added_share_all.max():.1%}. The allocation limit applies to the main case only.")
    r25 = rob[rob.allocation == 0.25][["channel_form", "exposure_basis", "channel_strength", "breach_added_share_all", "breach_added_share_bear"]]
    print(r25.round(3).to_string(index=False))

    banner("WRITING FILES")
    files = {"20_runway_inputs.csv": inputs_table(obs, ch, w, btc_origin), "21_window_outcomes.csv": win, "22_scenario_summary.csv": summ,
             "23_worst_windows_monthly.csv": worst, "24_assumption_grid.csv": grid, "25_robustness.csv": rob, "26_allocation_curve.csv": curve}
    for name, df in files.items():
        save_csv(df, out_dir, name)
    meta = {"run_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), "mode": "demo" if args.demo else "full", "btc_origin": btc_origin,
            "script_03_mode": meta3.get("mode"), "n_windows": int(len(w.starts)), "allocation_limit_main_case": None if np.isnan(limit) else limit,
            "settings": {"horizon_months": HORIZON_MONTHS, "window_step_days": WINDOW_STEP_DAYS, "runway_floor_months": RUNWAY_FLOOR_MONTHS,
                         "opex_multiple": OPEX_MULT_MAIN, "start_runway_months": START_RUNWAY_MAIN, "new_logo_replacement": RHO_MAIN,
                         "allocations": ALLOCATIONS, "bear_return": BEAR_RETURN, "bull_return": BULL_RETURN, "added_breach_tolerance": ADDED_BREACH_TOLERANCE},
            "integrity_checks": checks,
            "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__},
            "runtime_seconds": round(time.time() - started, 1)}
    (out_dir / "27_runway_run_metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Wrote {len(files) + 1} files to {out_dir.relative_to(REPO_ROOT).as_posix()}/")
    print(f"Runtime: {meta['runtime_seconds']} seconds")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
