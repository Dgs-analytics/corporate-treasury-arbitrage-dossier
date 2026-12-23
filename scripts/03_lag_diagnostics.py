#!/usr/bin/env python
"""
03_lag_diagnostics.py
=====================
Repository : corporate-treasury-arbitrage-dossier
Stage      : 3 of 5  (time-series causal lag selection)

QUESTION
--------
Do customer spend levels react to Bitcoin price moves, and if they do, after how
many days? This script answers it for two customer groups that the CRM labels as
WEB3_CRYPTO (exposed) and GENERAL_B2B (placebo control), then repeats the lag
test for the behavioral cohorts built in SQL (sql/02_analytical_views.sql).

"CAUSAL" HERE MEANS GRANGER-PREDICTIVE
--------------------------------------
Granger causality shows that past BTC returns improve the prediction of spend.
It is not proof of mechanism. In this repository the mechanism exists only
because the simulation planted it, so the tests below are a RECOVERY TEST of the
method, not a market finding. btc_daily is real. The spend ledger is synthetic.

PIPELINE (each stage prints and saves its own table)
----------------------------------------------------
  1 Stationarity      ADF and KPSS decide level versus first difference
  2 Lag-order choice  AIC, BIC, HQIC and FPE on a VAR in (BTC return, log spend)
  3 Lag profile       distributed-lag regression, K chosen by BIC, block bootstrap
  4 Existence tests   HAC Wald (Granger), classical VAR F, circular-shift
                      permutation, lead test, reverse direction
  5 Impulse response  VAR impulse response with Monte Carlo bands
  6 Sensitivity grid  does the answer survive other specs and lag orders?
  7 Cohort holdout    same lag test on behavioral cohorts, out-of-sample days only
  8 SQL exports       event study and cohort tables copied for hand checking
  9 Validation        compare with the planted truth (reads ground truth LAST)

HOW TO RUN (Anaconda Prompt, from the repository root, environment active)
--------------------------------------------------------------------------
    python scripts/03_lag_diagnostics.py            # full run, about 2 to 4 minutes
    python scripts/03_lag_diagnostics.py --quick    # smoke test, about 20 seconds
    python scripts/03_lag_diagnostics.py --demo     # synthetic-BTC database, never published

Prerequisites: scripts/01_build_database.py and sql/02_analytical_views.sql
have both been run against the same database file.

OUTPUT
------
Real runs write to results/ (small CSV and JSON files you commit, so every
number can be rechecked in a spreadsheet). Demo runs write to
data/raw/demo_results/ which is git-ignored, so demo numbers cannot be committed
by accident.

PASS MARKS (fixed in the code BEFORE any run, in the PASS_MARKS block below)
---------------------------------------------------------------------------
They are checked in stage 9. A failed mark is reported as FAIL and is never
hidden or reworded.

One definition was corrected after the first test run on the synthetic demo
database (not on real BTC data): V4 originally compared the recovered mean lag
with the planted mean lag over all 10 lags, but the profile only keeps K lags
(chosen by BIC), so it cannot see the tail beyond K. V4 now compares like with
like (planted weights cut at K and renormalised). The uncut comparison is still
printed and saved as `planted_mean_lag_full` so the truncation bias stays visible.
"""

from __future__ import annotations

import argparse
import json
import platform
import sqlite3
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import statsmodels
import statsmodels.api as sm
from scipy import stats
from statsmodels.tsa.api import VAR
from statsmodels.tsa.stattools import adfuller, kpss

warnings.filterwarnings("ignore")

# ----------------------------------------------------------------------------
# PATHS
# ----------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"
GROUND_TRUTH_PATH = DATA_DIR / "ground_truth_dgp.json"

# ----------------------------------------------------------------------------
# CONFIGURATION (every analyst choice lives here)
# ----------------------------------------------------------------------------
SEED = 20260603
K_MAX = 21                      # longest lag searched, in days (three weeks)
HAC_LAGS = 14                   # Newey-West bandwidth, in days
LEAD_K = 10                     # number of future BTC days used in the lead test
IRF_HORIZON = 20                # impulse response length, in days
ALPHA = 0.05                    # significance level for existence tests
BOOT_BLOCK = 21                 # block length of the moving block bootstrap, in days
PERM_MIN_SHIFT = 90             # smallest circular shift, in days
CI_LEVEL = 0.90                 # interval level for bootstraps and bands
GRID_FIXED_ORDERS = [3, 7, 14, 21]
SPEC_RULE = "level if ADF rejects a unit root at 5 percent, otherwise first difference"

VERTICALS = {"WEB3_CRYPTO": "idx_web3_crypto_dow_adj", "GENERAL_B2B": "idx_general_b2b_dow_adj"}
EXPOSED, PLACEBO = "WEB3_CRYPTO", "GENERAL_B2B"
COHORT_ORDER = ["HIGH_SENSITIVITY", "MODERATE_SENSITIVITY", "NO_DETECTABLE_RESPONSE", "INSUFFICIENT_HISTORY"]

# PASS MARKS: decided before the first run, checked in stage 9.
PASS_MARKS = {
    "V1_exposed_channel_detected": "WEB3_CRYPTO: HAC Granger p < 0.05 AND permutation p < 0.05",
    "V2_placebo_clean": "GENERAL_B2B: HAC Granger p >= 0.05 AND permutation p >= 0.05 (a 5 percent false alarm risk is built in)",
    "V3_peak_lag": "recovered peak lag within 1 day of the planted modal lag",
    "V4_mean_lag": "planted mean lag, cut at the K lags the profile keeps, inside the 90 percent block-bootstrap interval of the recovered mean lag",
    "V5_shape": "correlation between recovered and planted lag weights over lags 1 to 10 is at least 0.90",
    "V6_elasticity": "recovered long-run effect within 25 percent of the planted mean elasticity",
    "V7_no_anticipation": "WEB3_CRYPTO lead test p >= 0.05 (future BTC must not predict spend)",
    "V8_cohort_dose_response": "holdout long-run effect ordered HIGH >= MODERATE >= NO_DETECTABLE",
    "V9_cohort_precision": "at least 80 percent of HIGH and MODERATE accounts are WEB3_CRYPTO in the CRM",
}


# ----------------------------------------------------------------------------
# SMALL HELPERS
# ----------------------------------------------------------------------------
def banner(title: str) -> None:
    print("\n" + "=" * 78 + f"\n{title}\n" + "=" * 78)


def fmt_p(p: float) -> str:
    return "n/a" if p is None or np.isnan(p) else (f"{p:.2e}" if p < 1e-3 else f"{p:.4f}")


def save_csv(df: pd.DataFrame, out_dir: Path, name: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    # p-values are written unrounded: rounding to 8 decimals would turn a tiny real p-value (1e-12, say) into a misleading 0.0
    p_cols = [c for c in df.columns if c == "p_value" or c.endswith("_p")]
    out = df.copy()
    for c in out.columns:
        if c not in p_cols and pd.api.types.is_float_dtype(out[c]):
            out[c] = out[c].round(8)
    out.to_csv(out_dir / name, index=False, float_format="%.10g")


def load_panel(db_path: Path):
    if not db_path.exists():
        raise SystemExit(f"{db_path.name} not found. Run scripts/01_build_database.py first.")
    conn = sqlite3.connect(db_path)
    have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    for needed in ("v_lag_panel", "v_daily_group_series", "v_account_cohorts", "analysis_params"):
        if needed not in have:
            raise SystemExit(f"{needed} is missing. Run sql/02_analytical_views.sql in DBeaver (Alt+X) first.")
    panel = pd.read_sql("SELECT * FROM v_lag_panel ORDER BY price_date", conn, parse_dates=["price_date"]).set_index("price_date")
    steps = panel.index.to_series().diff().dropna().dt.days
    if not (steps == 1).all():
        raise SystemExit("v_lag_panel has gaps in its daily index. Rebuild the database with script 01.")
    panel = panel.asfreq("D")
    prov = pd.read_sql("SELECT table_name, origin, source_detail FROM data_provenance", conn).set_index("table_name")
    train_end = conn.execute("SELECT text_value FROM analysis_params WHERE param_key = 'train_end_date'").fetchone()[0]
    return conn, panel, prov, pd.Timestamp(train_end)


# ----------------------------------------------------------------------------
# REGRESSION MACHINERY (numpy, so the permutation and bootstrap loops are fast)
# ----------------------------------------------------------------------------
def make_lags(s: pd.Series, name: str, ks) -> pd.DataFrame:
    return pd.concat({f"{name}_L{k}": s.shift(k) for k in ks}, axis=1)


def design(y: pd.Series, r: pd.Series, k_r: int, y_lags: int = 0, leads: int = 0):
    """Rows are dropped only when a value is missing. Returns y vector, X matrix, names, index."""
    parts = [make_lags(r, "r", range(1, k_r + 1))]
    if leads:
        parts.append(pd.concat({f"r_F{k}": r.shift(-k) for k in range(1, leads + 1)}, axis=1))
    if y_lags:
        parts.append(make_lags(y, "y", range(1, y_lags + 1)))
    d = pd.concat([y.rename("y")] + parts, axis=1).dropna()
    X = np.column_stack([np.ones(len(d)), d.drop(columns="y").to_numpy()])
    return d["y"].to_numpy(), X, ["const"] + list(d.columns[1:]), d.index


def ols_hac(y: np.ndarray, X: np.ndarray, hac_lags: int = HAC_LAGS):
    """OLS with a Newey-West (Bartlett) covariance matrix."""
    xtx_inv = np.linalg.inv(X.T @ X)
    beta = xtx_inv @ X.T @ y
    e = y - X @ beta
    xe = X * e[:, None]
    s = xe.T @ xe
    for l in range(1, hac_lags + 1):
        g = xe[l:].T @ xe[:-l]
        s += (1.0 - l / (hac_lags + 1.0)) * (g + g.T)
    return beta, xtx_inv @ s @ xtx_inv, e


def wald(beta: np.ndarray, cov: np.ndarray, idx: list[int]):
    b, v = beta[idx], cov[np.ix_(idx, idx)]
    stat = float(b @ np.linalg.solve(v, b))
    return stat, float(stats.chi2.sf(stat, len(idx)))


def cols(names: list[str], prefix: str) -> list[int]:
    return [i for i, c in enumerate(names) if c.startswith(prefix)]


def info_criteria(y: np.ndarray, X: np.ndarray) -> dict:
    n, k = X.shape
    sse = float(np.sum((y - X @ np.linalg.lstsq(X, y, rcond=None)[0]) ** 2))
    ll = -0.5 * n * (np.log(2 * np.pi) + np.log(sse / n) + 1.0)
    return {"aic": -2 * ll + 2 * k, "bic": -2 * ll + k * np.log(n), "hqic": -2 * ll + 2 * k * np.log(np.log(n)), "n_obs": n}


def lag_metrics(resp) -> dict:
    """Lag summary of a response vector for lags 1..H. Uses the part with the sign of the total."""
    resp = np.asarray(resp, float)
    lags = np.arange(1, len(resp) + 1)
    total = float(resp.sum())
    s = (1.0 if total >= 0 else -1.0) * resp
    pos = np.clip(s, 0, None)
    if pos.sum() <= 0:
        return {"peak_lag": np.nan, "mean_lag": np.nan, "lag90": np.nan, "long_run_sum": total, "peak_response": np.nan}
    cum = np.cumsum(pos) / pos.sum()
    return {
        "peak_lag": int(lags[np.argmax(s)]),
        "mean_lag": float((lags * pos).sum() / pos.sum()),
        "lag90": int(lags[np.argmax(cum >= 0.9)]),
        "long_run_sum": total,
        "peak_response": float(resp[np.argmax(s)]),
    }


# ----------------------------------------------------------------------------
# STAGE 1: STATIONARITY
# ----------------------------------------------------------------------------
def stage_stationarity(series: dict[str, pd.Series]) -> tuple[pd.DataFrame, dict]:
    rows, spec = [], {}
    for name, s in series.items():
        for form, x in (("level", s.dropna()), ("diff1", s.dropna().diff().dropna())):
            adf_p = float(adfuller(x, autolag="AIC")[1])
            kpss_p = float(kpss(x, regression="c", nlags="auto")[1])
            rows.append({"series": name, "form": form, "n_obs": len(x), "adf_p": adf_p, "kpss_p": kpss_p,
                         "adf_rejects_unit_root": adf_p < ALPHA, "kpss_rejects_stationarity": kpss_p < ALPHA})
        lvl = next(r for r in rows if r["series"] == name and r["form"] == "level")
        spec[name] = "level" if lvl["adf_rejects_unit_root"] else "diff1"
    out = pd.DataFrame(rows)
    out["note"] = np.where((out.form == "level") & out.adf_rejects_unit_root & out.kpss_rejects_stationarity,
                           "ADF and KPSS disagree: both specs are reported in stage 6", "")
    return out, spec


# ----------------------------------------------------------------------------
# STAGE 2: LAG-ORDER SELECTION
# ----------------------------------------------------------------------------
def stage_order_selection(y: pd.Series, r: pd.Series, vertical: str):
    d = pd.DataFrame({"r": r, "y": y}).dropna()
    sel = VAR(d).select_order(maxlags=K_MAX)
    table = pd.DataFrame({"vertical": vertical, "lag_order": range(K_MAX + 1)})
    for crit in ("aic", "bic", "hqic", "fpe"):
        table[crit] = np.asarray(sel.ics[crit])
    orders = {k: max(int(v), 1) for k, v in sel.selected_orders.items()}
    return table, orders


# ----------------------------------------------------------------------------
# STAGE 3: EXISTENCE TESTS
# ----------------------------------------------------------------------------
def granger_hac(y: pd.Series, r: pd.Series, p: int):
    """Wald test that all p lags of r are zero in a regression of y on p lags of y and p lags of r."""
    yv, X, names, _ = design(y, r, k_r=p, y_lags=p)
    beta, cov, _ = ols_hac(yv, X)
    stat, pv = wald(beta, cov, cols(names, "r_L"))
    return stat, pv, len(yv)


def cross_check_hac(y: pd.Series, r: pd.Series, p: int) -> float:
    """Integrity guard: the numpy Wald statistic must equal the statsmodels one."""
    yv, X, names, _ = design(y, r, k_r=p, y_lags=p)
    idx = cols(names, "r_L")
    res = sm.OLS(yv, X).fit(cov_type="HAC", cov_kwds={"maxlags": HAC_LAGS, "use_correction": False})
    r_mat = np.zeros((len(idx), X.shape[1]))
    r_mat[np.arange(len(idx)), idx] = 1.0
    ref = float(res.wald_test(r_mat, use_f=False, scalar=True).statistic)
    mine, _ = wald(*ols_hac(yv, X)[:2], idx)
    return abs(mine - ref) / max(abs(ref), 1e-12)


def permutation_p(y: pd.Series, r: pd.Series, p: int, observed: float, reps: int, rng: np.random.Generator) -> float:
    """Circularly shift BTC by a random number of days. Keeps its autocorrelation, destroys its timing."""
    values, n, count = r.to_numpy(), len(r), 0
    for _ in range(reps):
        shifted = pd.Series(np.roll(values, int(rng.integers(PERM_MIN_SHIFT, n - PERM_MIN_SHIFT))), index=r.index)
        yv, X, names, _ = design(y, shifted, k_r=p, y_lags=p)
        stat, _ = wald(*ols_hac(yv, X)[:2], cols(names, "r_L"))
        count += stat >= observed
    return (1 + count) / (1 + reps)


def stage_existence(vertical: str, y: pd.Series, r: pd.Series, p: int, k_star: int, perm_reps: int, rng) -> list[dict]:
    rows = []
    stat, pv, n = granger_hac(y, r, p)
    rows.append({"vertical": vertical, "test": "granger_hac_wald_btc_to_spend", "order_or_k": p, "statistic": stat, "p_value": pv, "n_obs": n,
                 "expectation": "reject" if vertical == EXPOSED else "not reject"})
    d = pd.DataFrame({"r": r, "y": y}).dropna()
    f = VAR(d).fit(p).test_causality("y", ["r"], kind="f")
    rows.append({"vertical": vertical, "test": "granger_classical_var_f_btc_to_spend", "order_or_k": p, "statistic": float(f.test_statistic),
                 "p_value": float(f.pvalue), "n_obs": len(d) - p, "expectation": "reject" if vertical == EXPOSED else "not reject"})
    rows.append({"vertical": vertical, "test": "permutation_circular_shift", "order_or_k": p, "statistic": stat,
                 "p_value": permutation_p(y, r, p, stat, perm_reps, rng), "n_obs": perm_reps,
                 "expectation": "reject" if vertical == EXPOSED else "not reject"})
    yv, X, names, _ = design(y, r, k_r=k_star, leads=LEAD_K)
    lstat, lp = wald(*ols_hac(yv, X)[:2], cols(names, "r_F"))
    rows.append({"vertical": vertical, "test": f"lead_test_future_btc_{LEAD_K}_days", "order_or_k": k_star, "statistic": lstat, "p_value": lp,
                 "n_obs": len(yv), "expectation": "not reject"})
    rstat, rp, rn = granger_hac(r, y, p)       # roles swapped: do spend lags predict BTC?
    rows.append({"vertical": vertical, "test": "reverse_spend_to_btc", "order_or_k": p, "statistic": rstat, "p_value": rp, "n_obs": rn,
                 "expectation": "not reject"})
    return rows


# ----------------------------------------------------------------------------
# STAGE 4: DISTRIBUTED-LAG PROFILE
# ----------------------------------------------------------------------------
def stage_profile(vertical: str, y: pd.Series, r: pd.Series, spec: str, boot_reps: int, rng):
    """y on r(t-1..t-K) only. K is picked by BIC on one common sample."""
    yv, X, names, _ = design(y, r, k_r=K_MAX)
    crit_rows = []
    for k in range(1, K_MAX + 1):
        crit_rows.append({"vertical": vertical, "k": k, **info_criteria(yv, X[:, : 1 + k])})
    crit = pd.DataFrame(crit_rows)
    k_star = int(crit.loc[crit["bic"].idxmin(), "k"])
    yk, Xk, nk, _ = design(y, r, k_r=k_star)
    beta, cov, _ = ols_hac(yk, Xk)
    se = np.sqrt(np.diag(cov))
    z = stats.norm.ppf(0.5 + CI_LEVEL / 2)
    prof = pd.DataFrame({"vertical": vertical, "lag_days": range(1, k_star + 1), "beta": beta[1:], "hac_se": se[1:]})
    prof["t_stat"] = prof.beta / prof.hac_se
    prof["p_value"] = 2 * stats.norm.sf(np.abs(prof.t_stat))
    prof["ci90_lo"], prof["ci90_hi"] = prof.beta - z * prof.hac_se, prof.beta + z * prof.hac_se
    prof["pct_spend_change_per_10pct_btc_day"] = 100 * (np.exp(np.log(1.10) * prof.beta) - 1.0) if spec == "level" else np.nan
    resp = beta[1:] if spec == "level" else np.cumsum(beta[1:])
    point = lag_metrics(resp)
    n, nb = len(yk), int(np.ceil(len(yk) / BOOT_BLOCK))
    peaks, means, sums = [], [], []
    for _ in range(boot_reps):
        starts = rng.integers(0, n - BOOT_BLOCK + 1, nb)
        idx = (starts[:, None] + np.arange(BOOT_BLOCK)).ravel()[:n]
        bb = np.linalg.lstsq(Xk[idx], yk[idx], rcond=None)[0][1:]
        m = lag_metrics(bb if spec == "level" else np.cumsum(bb))
        peaks.append(m["peak_lag"]); means.append(m["mean_lag"]); sums.append(m["long_run_sum"])
    lo, hi = (1 - CI_LEVEL) / 2 * 100, (1 + CI_LEVEL) / 2 * 100
    summary = {"vertical": vertical, "spec": spec, "k_star_bic": k_star, "n_obs": n, **point,
               "peak_lag_ci90_lo": float(np.nanpercentile(peaks, lo)), "peak_lag_ci90_hi": float(np.nanpercentile(peaks, hi)),
               "mean_lag_ci90_lo": float(np.nanpercentile(means, lo)), "mean_lag_ci90_hi": float(np.nanpercentile(means, hi)),
               "long_run_sum_ci90_lo": float(np.nanpercentile(sums, lo)), "long_run_sum_ci90_hi": float(np.nanpercentile(sums, hi))}
    return prof, crit, summary, k_star


# ----------------------------------------------------------------------------
# STAGE 5 AND 6: IMPULSE RESPONSE AND SENSITIVITY GRID
# ----------------------------------------------------------------------------
def var_response(y: pd.Series, r: pd.Series, p: int, spec: str):
    d = pd.DataFrame({"r": r, "y": y}).dropna()
    if spec == "diff1":
        d["y"] = d["y"].diff()
        d = d.dropna()
    res = VAR(d).fit(p)
    irf = res.irf(IRF_HORIZON)
    level = irf.irfs[:, 1, 0] if spec == "level" else irf.cum_effects[:, 1, 0]
    return res, irf, level


def stage_irf(vertical: str, y: pd.Series, r: pd.Series, p: int, spec: str, mc_reps: int, seed: int) -> pd.DataFrame:
    _, irf, level = var_response(y, r, p, spec)
    lo_q = (1 - CI_LEVEL)
    cum = spec != "level"
    lower, upper = (irf.cum_errband_mc if cum else irf.errband_mc)(orth=False, repl=mc_reps, signif=lo_q, rng=np.random.default_rng(seed))
    return pd.DataFrame({"vertical": vertical, "spec": spec, "var_order": p, "horizon_days": range(IRF_HORIZON + 1),
                         "response_level": level, "ci90_lo": lower[:, 1, 0], "ci90_hi": upper[:, 1, 0]})


def stage_grid(series: dict[str, pd.Series], r: pd.Series, orders: dict[str, dict]) -> pd.DataFrame:
    rows = []
    for vertical, s in series.items():
        chosen = sorted(set([orders[vertical]["aic"], orders[vertical]["bic"], orders[vertical]["hqic"]] + GRID_FIXED_ORDERS))
        for spec in ("level", "diff1"):
            y = s if spec == "level" else s.diff()
            for p in chosen:
                stat, pv, _ = granger_hac(y, r, p)
                _, _, level = var_response(s, r, p, spec)
                m = lag_metrics(level[1:])
                rows.append({"vertical": vertical, "spec": spec, "var_order": p, "granger_hac_p": pv,
                             "peak_lag": m["peak_lag"], "mean_lag": m["mean_lag"], "lag90": m["lag90"]})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# STAGE 7: BEHAVIORAL COHORTS ON HOLDOUT DAYS ONLY
# ----------------------------------------------------------------------------
def stage_cohorts(conn, r: pd.Series, k_star: int) -> pd.DataFrame:
    g = pd.read_sql("SELECT spend_date, group_name, n_mature_accounts, idx_dow_adj FROM v_daily_group_series "
                    "WHERE group_type = 'BEHAVIORAL_COHORT' AND is_holdout = 1", conn, parse_dates=["spend_date"])
    rows = []
    for cohort in COHORT_ORDER:
        sub = g[g.group_name == cohort].set_index("spend_date").sort_index()
        if len(sub) < 200:
            rows.append({"cohort": cohort, "n_days": len(sub), "note": "too few holdout days"})
            continue
        y = np.log(sub["idx_dow_adj"]).reindex(r.index)
        yv, X, names, _ = design(y, r, k_r=k_star)
        beta, cov, _ = ols_hac(yv, X)   # design drops missing y, so only holdout days with data remain
        stat, pv = wald(beta, cov, cols(names, "r_L"))
        lr = float(beta[1:].sum())
        c = np.ones(k_star)
        lr_se = float(np.sqrt(c @ cov[1:, 1:] @ c))
        m = lag_metrics(beta[1:])
        rows.append({"cohort": cohort, "n_days": len(yv), "mean_accounts": float(sub["n_mature_accounts"].mean()), "k_used": k_star,
                     "wald_hac_p": pv, "long_run_sum": lr, "long_run_sum_se": lr_se, "peak_lag": m["peak_lag"], "mean_lag": m["mean_lag"],
                     "note": "" if pv < ALPHA else "no detectable lag response"})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# STAGE 9: VALIDATION AGAINST THE PLANTED TRUTH (the only place the truth is read)
# ----------------------------------------------------------------------------
def stage_validation(conn, existence: pd.DataFrame, summaries: dict, profiles: dict, cohorts: pd.DataFrame, btc_origin: str) -> dict:
    exp_s_k = summaries[EXPOSED]["k_star_bic"]
    if not GROUND_TRUTH_PATH.exists():
        return {"status": "SKIPPED", "reason": "data/ground_truth_dgp.json not found"}
    truth = json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    kernel = np.array(truth["kernel_weights"])
    lags_k = np.arange(1, len(kernel) + 1)
    planted_mean_lag = float((lags_k * kernel).sum())
    kk = min(int(exp_s_k), len(kernel))
    planted_mean_lag_cut = float((lags_k[:kk] * kernel[:kk]).sum() / kernel[:kk].sum())
    planted_modal = int(truth["kernel_modal_lag_days"])
    planted_elasticity = float(truth["elasticity_mean_input"])
    exp_s, plc_s = summaries[EXPOSED], summaries[PLACEBO]

    def p_of(vertical: str, test: str) -> float:
        return float(existence[(existence.vertical == vertical) & (existence.test == test)].p_value.iloc[0])

    prof = profiles[EXPOSED].set_index("lag_days").beta
    n_common = min(len(kernel), len(prof))
    shape_corr = float(np.corrcoef(prof.iloc[:n_common].to_numpy(), kernel[:n_common])[0, 1])
    coh = cohorts.set_index("cohort")
    lr = lambda c: float(coh.loc[c, "long_run_sum"]) if c in coh.index and "long_run_sum" in coh.columns and pd.notna(coh.loc[c, "long_run_sum"]) else np.nan
    cohort_lbl = pd.read_sql("SELECT behavioral_cohort, customer_vertical, COUNT(*) AS n FROM v_account_cohorts GROUP BY 1, 2", conn)
    resp = cohort_lbl[cohort_lbl.behavioral_cohort.isin(["HIGH_SENSITIVITY", "MODERATE_SENSITIVITY"])]
    precision = float(resp[resp.customer_vertical == EXPOSED].n.sum() / resp.n.sum()) if resp.n.sum() else np.nan

    checks = {
        "V1_exposed_channel_detected": (p_of(EXPOSED, "granger_hac_wald_btc_to_spend") < ALPHA and p_of(EXPOSED, "permutation_circular_shift") < ALPHA,
                                        f"HAC p={fmt_p(p_of(EXPOSED, 'granger_hac_wald_btc_to_spend'))}, permutation p={fmt_p(p_of(EXPOSED, 'permutation_circular_shift'))}"),
        "V2_placebo_clean": (p_of(PLACEBO, "granger_hac_wald_btc_to_spend") >= ALPHA and p_of(PLACEBO, "permutation_circular_shift") >= ALPHA,
                             f"HAC p={fmt_p(p_of(PLACEBO, 'granger_hac_wald_btc_to_spend'))}, permutation p={fmt_p(p_of(PLACEBO, 'permutation_circular_shift'))}"),
        "V3_peak_lag": (abs(exp_s["peak_lag"] - planted_modal) <= 1, f"recovered {exp_s['peak_lag']}, planted {planted_modal}"),
        "V4_mean_lag": (exp_s["mean_lag_ci90_lo"] <= planted_mean_lag_cut <= exp_s["mean_lag_ci90_hi"],
                        f"planted cut at K={kk}: {planted_mean_lag_cut:.2f} (uncut {planted_mean_lag:.2f}), recovered {exp_s['mean_lag']:.2f} "
                        f"[{exp_s['mean_lag_ci90_lo']:.2f}, {exp_s['mean_lag_ci90_hi']:.2f}]"),
        "V5_shape": (shape_corr >= 0.90, f"correlation {shape_corr:.3f} over lags 1 to {n_common}"),
        "V6_elasticity": (abs(exp_s["long_run_sum"] / planted_elasticity - 1.0) <= 0.25,
                          f"recovered {exp_s['long_run_sum']:.2f}, planted mean {planted_elasticity:.2f}"),
        "V7_no_anticipation": (p_of(EXPOSED, f"lead_test_future_btc_{LEAD_K}_days") >= ALPHA, f"lead p={fmt_p(p_of(EXPOSED, f'lead_test_future_btc_{LEAD_K}_days'))}"),
        "V8_cohort_dose_response": (lr("HIGH_SENSITIVITY") >= lr("MODERATE_SENSITIVITY") >= lr("NO_DETECTABLE_RESPONSE"),
                                    f"HIGH {lr('HIGH_SENSITIVITY'):.2f}, MODERATE {lr('MODERATE_SENSITIVITY'):.2f}, NONE {lr('NO_DETECTABLE_RESPONSE'):.2f}"),
        "V9_cohort_precision": (precision >= 0.80, f"{precision:.2%} of {int(resp.n.sum())} responsive accounts are WEB3_CRYPTO"),
    }
    return {"status": "RUN", "btc_origin": btc_origin,
            "data_notice": "Spend data is synthetic. A PASS means the method recovers a channel the simulation planted. It is not a market finding.",
            "planted": {"modal_lag": planted_modal, "planted_mean_lag_full": planted_mean_lag, "planted_mean_lag_cut_at_k": planted_mean_lag_cut, "k_used": kk, "mean_elasticity": planted_elasticity},
            "pass_marks": PASS_MARKS,
            "checks": {k: {"result": "PASS" if ok else "FAIL", "detail": d} for k, (ok, d) in checks.items()},
            "n_pass": int(sum(ok for ok, _ in checks.values())), "n_total": len(checks)}


# ----------------------------------------------------------------------------
# MAIN
# ----------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Lag diagnostics for BTC returns and SaaS customer spend.")
    p.add_argument("--demo", action="store_true", help="Use data/treasury_demo.db (synthetic BTC). Writes to a git-ignored folder.")
    p.add_argument("--quick", action="store_true", help="Smoke test with small simulation counts. Not for published results.")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    started = time.time()
    perm_reps, boot_reps, mc_reps = (150, 200, 100) if args.quick else (999, 1000, 500)
    db_path = DATA_DIR / ("treasury_demo.db" if args.demo else "treasury.db")
    out_dir = (DATA_DIR / "raw" / "demo_results") if args.demo else (REPO_ROOT / "results")
    conn, panel, prov, train_end = load_panel(db_path)
    btc_origin = str(prov.loc["btc_daily", "origin"])
    if args.demo or btc_origin != "REAL_MARKET_DATA":
        print("*** DEMO MODE: BTC is synthetic. These numbers must never be published. ***")
    if args.quick:
        print("*** QUICK MODE: simulation counts reduced. These numbers must never be published. ***")

    r = panel["log_return"]
    y_log = {v: np.log(panel[col]) for v, col in VERTICALS.items()}
    rng = np.random.default_rng(SEED)

    banner("STAGE 1  Stationarity (ADF and KPSS)")
    stat_tbl, spec = stage_stationarity({"btc_log_return": r, **{f"log_spend_{v}": s for v, s in y_log.items()}})
    print(stat_tbl.drop(columns="note").round(4).to_string(index=False))
    print(f"Rule: {SPEC_RULE}\nChosen: " + ", ".join(f"{k}={v}" for k, v in spec.items()))
    series = {v: (s if spec[f"log_spend_{v}"] == "level" else s.diff()) for v, s in y_log.items()}

    banner("STAGE 2  Lag-order selection (VAR in BTC return and log spend)")
    order_tables, orders = [], {}
    for v, s in series.items():
        t, o = stage_order_selection(s, r, v)
        order_tables.append(t); orders[v] = o
        print(f"{v:12s} selected orders: {o}")
    order_tbl = pd.concat(order_tables)
    p_star = {v: orders[v]["bic"] for v in VERTICALS}
    print(f"Primary order = BIC choice: {p_star}")

    banner("STAGE 3  Distributed-lag profile (K is needed by the lead test in stage 4)")
    profiles, crit_tbls, summaries, k_star = {}, [], {}, {}
    for v, s in series.items():
        prof, crit, summ, ks = stage_profile(v, s, r, spec[f"log_spend_{v}"], boot_reps, np.random.default_rng(SEED + 1))
        profiles[v], summaries[v], k_star[v] = prof, summ, ks
        crit_tbls.append(crit)
        print(f"{v:12s} K by BIC = {ks:2d} | peak lag {summ['peak_lag']} [{summ['peak_lag_ci90_lo']:.0f}, {summ['peak_lag_ci90_hi']:.0f}] | "
              f"mean lag {summ['mean_lag']:.2f} [{summ['mean_lag_ci90_lo']:.2f}, {summ['mean_lag_ci90_hi']:.2f}] | long-run sum {summ['long_run_sum']:.3f}")

    banner("STAGE 4  Existence tests")
    drift = cross_check_hac(series[EXPOSED], r, p_star[EXPOSED])
    if drift > 1e-6:
        raise SystemExit(f"Integrity guard failed: numpy and statsmodels HAC Wald differ by {drift:.2e}")
    print(f"Integrity guard passed: numpy HAC equals statsmodels HAC (relative difference {drift:.1e}).")
    exist_rows = []
    for v, s in series.items():
        exist_rows += stage_existence(v, s, r, p_star[v], k_star[v], perm_reps, np.random.default_rng(SEED + 2))
    existence = pd.DataFrame(exist_rows)
    print(existence.assign(p_value=existence.p_value.map(fmt_p)).round(4).to_string(index=False))
    for v in VERTICALS:   # lag metrics are only meaningful when a channel exists
        ok = (existence[(existence.vertical == v) & existence.test.isin(["granger_hac_wald_btc_to_spend", "permutation_circular_shift"])].p_value < ALPHA).all()
        summaries[v]["channel_detected"] = bool(ok)
        if not ok:
            print(f"NOTE {v}: no channel detected, so its lag metrics are descriptive noise and are not reported as findings.")

    banner("STAGE 5  Impulse response (VAR, Monte Carlo 90 percent bands)")
    irf_tbl = pd.concat([stage_irf(v, y_log[v], r, p_star[v], spec[f"log_spend_{v}"], mc_reps, SEED + 3) for v in VERTICALS])
    for v in VERTICALS:
        sub = irf_tbl[irf_tbl.vertical == v]
        m = lag_metrics(sub.response_level.to_numpy()[1:])
        print(f"{v:12s} VAR({p_star[v]}) impulse response peak lag {m['peak_lag']}, mean lag {m['mean_lag']:.2f}")

    banner("STAGE 6  Sensitivity grid (specification x lag order)")
    grid = stage_grid(y_log, r, orders)
    print(grid.assign(granger_hac_p=grid.granger_hac_p.map(fmt_p)).round(2).to_string(index=False))
    exp_grid = grid[(grid.vertical == EXPOSED) & (grid.granger_hac_p < ALPHA)]
    print("NOTE: the diff1 rows are a robustness view only. Differencing a level relationship distorts the lag shape (long tails, shifted peaks).")
    print(f"{EXPOSED}: peak lag ranges from {exp_grid.peak_lag.min()} to {exp_grid.peak_lag.max()} across {len(exp_grid)} significant specifications.")

    banner("STAGE 7  Behavioral cohorts, holdout days only")
    cohorts = stage_cohorts(conn, r, k_star[EXPOSED])
    print(cohorts.round(4).to_string(index=False))

    banner("STAGE 8  SQL results copied for hand checking")
    event_tbl = pd.read_sql("SELECT * FROM v_event_study_summary ORDER BY event_scope, group_type, group_name, day_offset", conn)
    events_list = pd.read_sql("SELECT * FROM v_btc_shock_events ORDER BY event_id", conn)
    cohort_cnt = pd.read_sql("SELECT behavioral_cohort, COUNT(*) AS n_accounts FROM v_account_cohorts GROUP BY 1 ORDER BY 2 DESC", conn)
    exposure = pd.read_sql("SELECT * FROM v_cohort_revenue_exposure ORDER BY group_type, trailing_revenue_usd DESC", conn)
    print(f"event study rows: {len(event_tbl)} | crash days: {len(events_list)} | cohort rows: {len(cohort_cnt)}")

    banner("STAGE 9  Validation against the planted truth (truth is read here and nowhere else)")
    validation = stage_validation(conn, existence, summaries, profiles, cohorts, btc_origin)
    if validation["status"] == "RUN":
        for k, v in validation["checks"].items():
            print(f"[{v['result']}] {k:28s} {v['detail']}")
        print(f"\n{validation['n_pass']} of {validation['n_total']} pass marks met. Pass marks were fixed before the run (V4 definition corrected once, see file header).")
    else:
        print(validation)

    banner("WRITING FILES")
    panel_out = panel.reset_index().rename(columns={"price_date": "date"})
    panel_out["date"] = panel_out["date"].dt.strftime("%Y-%m-%d")
    files = {
        "00_lag_panel_export.csv": panel_out, "01_stationarity_tests.csv": stat_tbl, "02_lag_order_selection.csv": order_tbl,
        "03_existence_tests.csv": existence, "04_distributed_lag_profile.csv": pd.concat(profiles.values()),
        "05_distributed_lag_k_selection.csv": pd.concat(crit_tbls), "06_lag_summary.csv": pd.DataFrame(summaries.values()),
        "07_impulse_response.csv": irf_tbl, "08_sensitivity_grid.csv": grid, "09_cohort_holdout_response.csv": cohorts,
        "10_event_study_summary.csv": event_tbl, "11_btc_crash_days.csv": events_list,
        "12_cohort_counts.csv": cohort_cnt, "13_revenue_exposure.csv": exposure,
    }
    for name, df in files.items():
        save_csv(df, out_dir, name)
    meta = {
        "run_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), "mode": "demo" if args.demo else ("quick" if args.quick else "full"),
        "btc_origin": btc_origin, "ledger_origin": str(prov.loc["daily_account_spend", "origin"]),
        "database": db_path.name, "panel_rows": int(len(panel)), "train_end_date": train_end.strftime("%Y-%m-%d"),
        "specification_rule": SPEC_RULE, "specification_chosen": spec, "var_order_bic": p_star, "dl_k_by_bic": k_star,
        "settings": {"seed": SEED, "k_max": K_MAX, "hac_lags": HAC_LAGS, "lead_k": LEAD_K, "irf_horizon": IRF_HORIZON, "alpha": ALPHA,
                     "boot_block": BOOT_BLOCK, "perm_min_shift": PERM_MIN_SHIFT, "perm_reps": perm_reps, "boot_reps": boot_reps, "mc_reps": mc_reps},
        "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__, "statsmodels": statsmodels.__version__},
        "runtime_seconds": round(time.time() - started, 1),
    }
    (out_dir / "00_run_metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (out_dir / "14_ground_truth_validation.json").write_text(json.dumps(validation, indent=2, default=float), encoding="utf-8")
    print(f"Wrote {len(files) + 2} files to {out_dir.relative_to(REPO_ROOT).as_posix()}/")
    print(f"Runtime: {meta['runtime_seconds']} seconds")
    conn.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
