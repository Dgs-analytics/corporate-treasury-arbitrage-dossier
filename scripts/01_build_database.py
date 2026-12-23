#!/usr/bin/env python
"""
01_build_database.py
====================
Repository : corporate-treasury-arbitrage-dossier
Stage      : 1 of 5  (data layer)

PURPOSE
-------
Builds the local SQLite database `data/treasury.db` that every downstream
script (SQL views, lag diagnostics, runway stress test, visual export)
reads from.

TWO DATA ORIGINS (kept strictly separate and labelled in `data_provenance`)
---------------------------------------------------------------------------
1. `btc_daily`            -> REAL market data (Yahoo Finance via `yfinance`,
                             or a CoinGecko CSV you supply with --btc-csv).
                             ~9.75 years of daily history (2017-01-01 onward,
                             3,500+ rows) so the runway stress test (script 04)
                             can replay every historical BTC regime: 2017-18
                             boom/bust, 2020 COVID crash, 2021 peak, 2022 bear.
2. `accounts`,
   `daily_account_spend`  -> SYNTHETIC. No public dataset of a startup's
                             customer-level spend exists, so a parameterised
                             usage-billed SaaS ledger is simulated with a
                             FIXED random seed. A lagged BTC -> spend channel
                             is planted ONLY in WEB3_CRYPTO accounts; the
                             GENERAL_B2B accounts are an untouched placebo
                             control. The planted ground truth is written to
                             `data/ground_truth_dgp.json`. Only the final
                             validation step of script 03 reads it. The SQL
                             file and scripts 04 and 05 never do. The ledger window
                             (2021-01-01 -> 2026-09-30) is deliberately SHORTER
                             than the BTC history: a seed-stage company does not
                             have 9+ years of billing data, so BTC history is
                             longer than the company history by design.

SCALE GATES (the script refuses to finish if any of these fail)
---------------------------------------------------------------
    BTC rows >= 3,000 | live accounts >= 300 | ledger rows >= 50,000

USAGE (run from the repository root, inside the conda environment)
------------------------------------------------------------------
    python scripts/01_build_database.py                  # real BTC via yfinance
    python scripts/01_build_database.py --refresh        # force re-download
    python scripts/01_build_database.py --btc-csv data/raw/my_coingecko.csv
    python scripts/01_build_database.py --offline-demo   # SYNTHETIC BTC, pipeline test only

`--offline-demo` writes to `data/treasury_demo.db` so synthetic BTC can never
contaminate the real database.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

# ----------------------------------------------------------------------------
# PATHS
# ----------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
GROUND_TRUTH_PATH = DATA_DIR / "ground_truth_dgp.json"

# ----------------------------------------------------------------------------
# GLOBAL CONFIGURATION  (every number that shapes the data lives here)
# ----------------------------------------------------------------------------
WINDOW_START = pd.Timestamp("2021-01-01")   # first day of the SaaS ledger
WINDOW_END = pd.Timestamp("2026-09-30")     # last day of the SaaS ledger (inclusive)
BTC_HISTORY_START = pd.Timestamp("2017-01-01")  # first day of real BTC history (~9.75 years)
BTC_TICKER = "BTC-USD"

# Scale gates enforced by run_qa()
MIN_BTC_ROWS = 3_000
MIN_LIVE_ACCOUNTS = 300
MIN_LEDGER_ROWS = 50_000
MAX_FFILL_GAP_DAYS = 3                      # longest BTC gap we are willing to forward-fill

RNG_SEED = 20260601

# --- Synthetic SaaS ledger: population ---------------------------------------
N_ACCOUNTS = 360                            # ~3% never go live inside the window -> ~350 live accounts
SHARE_WEB3_CRYPTO = 0.40                    # share of accounts in the exposed vertical
SHARE_PRE_EXISTING = 0.25                   # accounts already live on WINDOW_START
BASE_SPEND_MEDIAN_USD = 14.0                # median baseline spend per active account-day
BASE_SPEND_SIGMA = 0.70                     # log-sd of baseline spend across accounts
DAILY_CHURN_HAZARD = 0.0007                 # ~22% annual logo churn
RAMP_DAYS = 30                              # new accounts ramp from 30% to 100% of baseline

# --- Synthetic SaaS ledger: noise structure ----------------------------------
IDIOSYNCRATIC_SIGMA = 0.30                  # account-day log noise
PLATFORM_SHOCK_PHI = 0.60                   # AR(1) persistence of platform-wide shock
PLATFORM_SHOCK_SD = 0.012                   # innovation sd of platform-wide shock
DOW_MULTIPLIER = np.array([1.05, 1.10, 1.10, 1.08, 1.00, 0.80, 0.75])  # Mon..Sun (re-normalised below)

# --- Synthetic SaaS ledger: PLANTED BTC -> spend channel (ground truth) -------
KERNEL_MAX_LAG = 10                         # days
KERNEL_SHAPE = 5.0                          # gamma shape  -> modal lag = (shape-1)*scale = 4 days
KERNEL_SCALE = 1.0
ELASTICITY_MEAN = 3.0                       # d log(spend) / d (kernel-weighted BTC log return)
ELASTICITY_SD = 0.8
ELASTICITY_FLOOR, ELASTICITY_CAP = 0.5, 6.0

VERTICAL_EXPOSED = "WEB3_CRYPTO"
VERTICAL_PLACEBO = "GENERAL_B2B"


# ----------------------------------------------------------------------------
# DDL
# ----------------------------------------------------------------------------
DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE btc_daily (
    price_date  TEXT PRIMARY KEY,            -- ISO date, UTC calendar day
    open_usd    REAL,
    high_usd    REAL,
    low_usd     REAL,
    close_usd   REAL NOT NULL CHECK (close_usd > 0),
    volume      REAL,
    log_return  REAL,                        -- ln(close_t / close_{t-1}); NULL on first row
    gap_filled  INTEGER NOT NULL DEFAULT 0   -- 1 = close forward-filled over a missing day
);

CREATE TABLE accounts (
    account_id          TEXT PRIMARY KEY,
    customer_vertical   TEXT NOT NULL CHECK (customer_vertical IN ('WEB3_CRYPTO', 'GENERAL_B2B')),
    plan_tier           TEXT NOT NULL CHECK (plan_tier IN ('STARTER', 'GROWTH', 'SCALE')),
    billing_anchor_day  INTEGER NOT NULL CHECK (billing_anchor_day BETWEEN 1 AND 28),
    signup_date         TEXT NOT NULL,
    churn_date          TEXT,                -- NULL = still active on WINDOW_END
    baseline_spend_usd  REAL NOT NULL        -- contracted/expected spend per active day
);

CREATE TABLE daily_account_spend (
    account_id  TEXT NOT NULL,
    spend_date  TEXT NOT NULL,
    spend_usd   REAL NOT NULL CHECK (spend_usd > 0),
    PRIMARY KEY (account_id, spend_date),
    FOREIGN KEY (account_id) REFERENCES accounts (account_id)
) WITHOUT ROWID;

CREATE INDEX idx_spend_date ON daily_account_spend (spend_date);

CREATE TABLE data_provenance (
    table_name     TEXT PRIMARY KEY,
    origin         TEXT NOT NULL CHECK (origin IN ('REAL_MARKET_DATA', 'SYNTHETIC_SIMULATION', 'SYNTHETIC_DEMO_ONLY')),
    source_detail  TEXT NOT NULL,
    generated_utc  TEXT NOT NULL
);
"""


# ----------------------------------------------------------------------------
# BTC LAYER
# ----------------------------------------------------------------------------
def synth_btc_demo(start: pd.Timestamp, end: pd.Timestamp, rng: np.random.Generator) -> pd.DataFrame:
    """Fat-tailed random-walk BTC stand-in. PIPELINE TESTING ONLY - not market data."""
    idx = pd.date_range(start, end, freq="D")
    n = len(idx)
    t_draws = rng.standard_t(df=4, size=n) / np.sqrt(4 / (4 - 2))  # unit-variance Student-t
    rets = 0.0004 + 0.030 * t_draws
    close = 1_000.0 * np.exp(np.cumsum(rets))
    df = pd.DataFrame(
        {
            "open_usd": np.r_[close[0], close[:-1]],
            "high_usd": close * 1.01,
            "low_usd": close * 0.99,
            "close_usd": close,
            "volume": np.nan,
        },
        index=idx,
    )
    return df


def download_btc_yahoo(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Daily BTC-USD OHLCV from Yahoo Finance (needs internet access)."""
    try:
        import yfinance as yf
    except ImportError as exc:  # pragma: no cover
        raise SystemExit("yfinance is not installed. Run: pip install -r requirements.txt") from exc

    raw = yf.Ticker(BTC_TICKER).history(
        start=start.strftime("%Y-%m-%d"),
        end=(end + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),  # Yahoo 'end' is exclusive
        interval="1d",
        auto_adjust=False,
    )
    if raw is None or raw.empty:
        raise SystemExit(
            "yfinance returned no rows for BTC-USD. Check your internet connection, or download a "
            "CoinGecko daily CSV and re-run with --btc-csv <path>."
        )
    idx = pd.to_datetime(raw.index).tz_localize(None).normalize()
    df = pd.DataFrame(
        {
            "open_usd": raw["Open"].to_numpy(dtype=float),
            "high_usd": raw["High"].to_numpy(dtype=float),
            "low_usd": raw["Low"].to_numpy(dtype=float),
            "close_usd": raw["Close"].to_numpy(dtype=float),
            "volume": raw["Volume"].to_numpy(dtype=float),
        },
        index=idx,
    )
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df


def read_manual_btc_csv(path: Path) -> pd.DataFrame:
    """Accepts a Yahoo-style CSV (Date, Close, ...) or a CoinGecko export (snapped_at, price, ...)."""
    raw = pd.read_csv(path)
    cols = {c.strip().lower(): c for c in raw.columns}
    date_col = cols.get("date") or cols.get("snapped_at")
    close_col = cols.get("close") or cols.get("price")
    if date_col is None or close_col is None:
        raise SystemExit(
            f"{path.name}: need a date column ('Date' or 'snapped_at') and a price column "
            f"('Close' or 'price'). Found: {list(raw.columns)}"
        )
    idx = pd.to_datetime(raw[date_col], utc=True).dt.tz_localize(None).dt.normalize()
    df = pd.DataFrame(index=pd.DatetimeIndex(idx))
    for out_col, src in (("open_usd", "open"), ("high_usd", "high"), ("low_usd", "low")):
        df[out_col] = raw[cols[src]].to_numpy(dtype=float) if src in cols else np.nan
    df["close_usd"] = raw[close_col].to_numpy(dtype=float)
    vol_src = cols.get("volume") or cols.get("total_volume")
    df["volume"] = raw[vol_src].to_numpy(dtype=float) if vol_src else np.nan
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df


def conform_btc(df: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> tuple[pd.DataFrame, int]:
    """Trim to the study window, enforce a gapless daily index, compute log returns."""
    df = df.loc[(df.index >= start) & (df.index <= end)].copy()
    if df.empty:
        raise SystemExit("BTC data does not overlap the study window.")
    if df.index.max() < end - pd.Timedelta(days=1):
        raise SystemExit(
            f"BTC data ends {df.index.max().date()} but the study window needs {end.date()}. "
            "Re-run with --refresh (or supply a fresher --btc-csv)."
        )
    full_idx = pd.date_range(start, end, freq="D")
    df = df.reindex(full_idx)
    missing = df["close_usd"].isna()
    # refuse to paper over long outages
    run = (missing != missing.shift()).cumsum()
    longest = int(missing.groupby(run).sum().max()) if missing.any() else 0
    if longest > MAX_FFILL_GAP_DAYS:
        raise SystemExit(f"BTC series has a {longest}-day gap; max tolerated is {MAX_FFILL_GAP_DAYS}.")
    df["gap_filled"] = missing.astype(int)
    df["close_usd"] = df["close_usd"].ffill()
    if df["close_usd"].isna().any():
        raise SystemExit("BTC series starts with missing values; widen the download window.")
    df["log_return"] = np.log(df["close_usd"]).diff()
    df.index.name = "price_date"
    return df, int(missing.sum())


def load_btc(args: argparse.Namespace, rng: np.random.Generator) -> tuple[pd.DataFrame, str, str, str]:
    """Returns (df, origin_label, source_detail, db_table_origin)."""
    start = BTC_HISTORY_START
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    if args.offline_demo:
        df = synth_btc_demo(start, WINDOW_END, rng)
        return df, "SYNTHETIC_DEMO_ONLY", "Student-t random walk; NOT market data; pipeline test only", "SYNTHETIC_DEMO_ONLY"

    if args.btc_csv:
        path = Path(args.btc_csv)
        if not path.is_absolute():
            path = REPO_ROOT / path
        if not path.exists():
            raise SystemExit(f"--btc-csv file not found: {path}")
        return read_manual_btc_csv(path), "REAL_MARKET_DATA", f"Manual CSV: {path.name}", "REAL_MARKET_DATA"

    cache = RAW_DIR / "btc_usd_daily_yahoo.csv"
    if cache.exists() and not args.refresh:
        cached = pd.read_csv(cache, index_col=0, parse_dates=True)
        covers_window = (
            not cached.empty
            and cached.index.min() <= start + pd.Timedelta(days=3)
            and cached.index.max() >= WINDOW_END - pd.Timedelta(days=1)
        )
        if covers_window:
            return cached, "REAL_MARKET_DATA", f"Yahoo Finance {BTC_TICKER} via yfinance (cached {cache.name})", "REAL_MARKET_DATA"
        print("      cached Yahoo file does not cover 2017-01-01 -> 2026-09-30; downloading a fresh copy ...")

    df = download_btc_yahoo(start, WINDOW_END)
    df.to_csv(cache)
    return df, "REAL_MARKET_DATA", f"Yahoo Finance {BTC_TICKER} via yfinance (downloaded {datetime.now(timezone.utc):%Y-%m-%d})", "REAL_MARKET_DATA"


# ----------------------------------------------------------------------------
# SYNTHETIC SAAS LEDGER
# ----------------------------------------------------------------------------
def build_kernel() -> np.ndarray:
    """Gamma-shaped, sum-to-one lag weights for lags 1..KERNEL_MAX_LAG (planted ground truth)."""
    k = np.arange(1, KERNEL_MAX_LAG + 1, dtype=float)
    w = k ** (KERNEL_SHAPE - 1.0) * np.exp(-k / KERNEL_SCALE)
    return w / w.sum()


def simulate_saas_ledger(btc: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    days = pd.date_range(WINDOW_START, WINDOW_END, freq="D")
    n_days = len(days)
    n_acc = N_ACCOUNTS

    # ---- accounts -----------------------------------------------------------
    n_web3 = int(round(N_ACCOUNTS * SHARE_WEB3_CRYPTO))
    vertical = np.array([VERTICAL_EXPOSED] * n_web3 + [VERTICAL_PLACEBO] * (n_acc - n_web3))
    rng.shuffle(vertical)

    baseline = BASE_SPEND_MEDIAN_USD * np.exp(rng.normal(0.0, BASE_SPEND_SIGMA, n_acc))
    tier = np.where(baseline < 8.0, "STARTER", np.where(baseline < 25.0, "GROWTH", "SCALE"))
    anchor = rng.integers(1, 29, n_acc)

    pre_existing = rng.random(n_acc) < SHARE_PRE_EXISTING
    signup_idx = np.where(
        pre_existing,
        -rng.integers(1, 366, n_acc),                              # live before the window opens
        rng.integers(0, max(n_days - 90, 1), n_acc),               # joins during the window
    )
    lifetime = rng.geometric(DAILY_CHURN_HAZARD, n_acc)            # days until churn (>=1)
    churn_idx = signup_idx + lifetime                              # first INACTIVE day

    elasticity = np.where(
        vertical == VERTICAL_EXPOSED,
        np.clip(rng.normal(ELASTICITY_MEAN, ELASTICITY_SD, n_acc), ELASTICITY_FLOOR, ELASTICITY_CAP),
        0.0,                                                       # placebo: zero BTC exposure
    )

    # ---- BTC signal: kernel-weighted lagged log returns ---------------------
    kernel = build_kernel()
    btc_ret = btc["log_return"].fillna(0.0)
    h = np.concatenate([[0.0], kernel])                            # h[0]=0 -> strictly lagged
    signal_full = pd.Series(np.convolve(btc_ret.to_numpy(), h)[: len(btc_ret)], index=btc_ret.index)
    signal = signal_full.reindex(days).to_numpy()
    if np.isnan(signal).any():
        raise SystemExit("BTC signal does not cover the full ledger window.")

    # ---- common (platform-wide) shock, independent of BTC -------------------
    eps_c = rng.normal(0.0, PLATFORM_SHOCK_SD, n_days)
    common = np.zeros(n_days)
    for t in range(1, n_days):
        common[t] = PLATFORM_SHOCK_PHI * common[t - 1] + eps_c[t]

    # ---- day-of-week multiplier (normalised to mean 1) ----------------------
    dow_mult = DOW_MULTIPLIER / DOW_MULTIPLIER.mean()
    dow_t = dow_mult[days.day_of_week.to_numpy()]

    # ---- assemble the (T x N) spend matrix ----------------------------------
    day_idx = np.arange(n_days)[:, None]
    active = (day_idx >= signup_idx[None, :]) & (day_idx < churn_idx[None, :])
    age = np.clip(day_idx - signup_idx[None, :], 0, None)
    ramp = np.clip(0.30 + 0.70 * age / RAMP_DAYS, 0.30, 1.0)

    noise = rng.normal(-0.5 * IDIOSYNCRATIC_SIGMA**2, IDIOSYNCRATIC_SIGMA, (n_days, n_acc))
    log_mult = elasticity[None, :] * signal[:, None] + common[:, None] + noise
    spend = baseline[None, :] * ramp * dow_t[:, None] * np.exp(log_mult)
    spend = np.where(active, spend, 0.0)

    # ---- long format --------------------------------------------------------
    t_ix, a_ix = np.nonzero(active)
    account_ids = np.array([f"ACC-{i + 1:04d}" for i in range(n_acc)])
    long_df = pd.DataFrame(
        {
            "account_id": account_ids[a_ix],
            "spend_date": days[t_ix].strftime("%Y-%m-%d"),
            "spend_usd": np.round(spend[t_ix, a_ix], 2),
        }
    )
    long_df = long_df[long_df["spend_usd"] > 0].reset_index(drop=True)

    signup_dates = pd.Timestamp(WINDOW_START) + pd.to_timedelta(signup_idx, unit="D")
    churn_dates = pd.Timestamp(WINDOW_START) + pd.to_timedelta(churn_idx, unit="D")
    still_active = churn_dates > WINDOW_END
    accounts_df = pd.DataFrame(
        {
            "account_id": account_ids,
            "customer_vertical": vertical,
            "plan_tier": tier,
            "billing_anchor_day": anchor.astype(int),
            "signup_date": signup_dates.strftime("%Y-%m-%d"),
            "churn_date": np.where(still_active, None, churn_dates.strftime("%Y-%m-%d")),
            "baseline_spend_usd": np.round(baseline, 2),
        }
    )
    # drop accounts that were never active inside the window (churned before WINDOW_START)
    live_ids = set(long_df["account_id"].unique())
    accounts_df = accounts_df[accounts_df["account_id"].isin(live_ids)].reset_index(drop=True)

    truth = {
        "WARNING": "GROUND TRUTH OF THE SYNTHETIC DATA. Only the final validation step of scripts/03_lag_diagnostics.py reads this file.",
        "rng_seed": RNG_SEED,
        "exposed_vertical": VERTICAL_EXPOSED,
        "placebo_vertical": VERTICAL_PLACEBO,
        "kernel_lags_days": list(range(1, KERNEL_MAX_LAG + 1)),
        "kernel_weights": [round(float(x), 6) for x in kernel],
        "kernel_modal_lag_days": int(np.argmax(kernel) + 1),
        "kernel_weighted_mean_lag_days": round(float(np.sum(kernel * np.arange(1, KERNEL_MAX_LAG + 1))), 4),
        "elasticity_mean_input": ELASTICITY_MEAN,
        "elasticity_sd_input": ELASTICITY_SD,
        "placebo_elasticity": 0.0,
        "n_accounts_simulated": int(n_acc),
        "n_accounts_live_in_window": int(len(accounts_df)),
        "ledger_window": [WINDOW_START.strftime("%Y-%m-%d"), WINDOW_END.strftime("%Y-%m-%d")],
        "btc_history_start": BTC_HISTORY_START.strftime("%Y-%m-%d"),
    }
    return accounts_df, long_df, truth


# ----------------------------------------------------------------------------
# DATABASE WRITE + QA
# ----------------------------------------------------------------------------
def write_database(db_path: Path, btc: pd.DataFrame, accounts: pd.DataFrame, spend: pd.DataFrame,
                   btc_origin: str, btc_detail: str) -> None:
    if db_path.exists():
        try:
            db_path.unlink()
        except PermissionError:
            raise SystemExit(
                f"Cannot replace {db_path.name}: another program (most likely DBeaver) has it open.\n"
                "In DBeaver, right-click the treasury connection -> Disconnect, then run this script again."
            )
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    btc_out = btc.reset_index()
    btc_out["price_date"] = pd.to_datetime(btc_out["price_date"]).dt.strftime("%Y-%m-%d")
    btc_out = btc_out[["price_date", "open_usd", "high_usd", "low_usd", "close_usd", "volume", "log_return", "gap_filled"]]

    with sqlite3.connect(db_path) as conn:
        conn.executescript(DDL)
        btc_out.to_sql("btc_daily", conn, if_exists="append", index=False)
        accounts.to_sql("accounts", conn, if_exists="append", index=False)
        spend.to_sql("daily_account_spend", conn, if_exists="append", index=False, chunksize=50_000)
        conn.executemany(
            "INSERT INTO data_provenance (table_name, origin, source_detail, generated_utc) VALUES (?, ?, ?, ?)",
            [
                ("btc_daily", btc_origin, btc_detail, now),
                ("accounts", "SYNTHETIC_SIMULATION", f"Seeded simulation (seed={RNG_SEED}); see data/ground_truth_dgp.json", now),
                ("daily_account_spend", "SYNTHETIC_SIMULATION", f"Seeded simulation (seed={RNG_SEED}); lagged BTC channel planted in {VERTICAL_EXPOSED} only", now),
            ],
        )
        conn.commit()


def run_qa(db_path: Path) -> None:
    print("\n--- QA CHECKS ---")
    with sqlite3.connect(db_path) as conn:
        def one(sql: str):
            return conn.execute(sql).fetchone()[0]

        checks = {
            "btc rows with NULL log_return (expect exactly 1)": one("SELECT COUNT(*) FROM btc_daily WHERE log_return IS NULL") == 1,
            "btc has no calendar gaps": one(
                "SELECT CAST(julianday(MAX(price_date)) - julianday(MIN(price_date)) AS INTEGER) + 1 = COUNT(*) FROM btc_daily"
            ) == 1,
            "no orphan spend rows": one(
                "SELECT COUNT(*) FROM daily_account_spend s LEFT JOIN accounts a USING (account_id) WHERE a.account_id IS NULL"
            ) == 0,
            "no spend before signup_date": one(
                "SELECT COUNT(*) FROM daily_account_spend s JOIN accounts a USING (account_id) WHERE s.spend_date < a.signup_date"
            ) == 0,
            "no spend on/after churn_date": one(
                "SELECT COUNT(*) FROM daily_account_spend s JOIN accounts a USING (account_id) "
                "WHERE a.churn_date IS NOT NULL AND s.spend_date >= a.churn_date"
            ) == 0,
            "ledger spans the full study window": one("SELECT MIN(spend_date) FROM daily_account_spend") == WINDOW_START.strftime("%Y-%m-%d")
            and one("SELECT MAX(spend_date) FROM daily_account_spend") == WINDOW_END.strftime("%Y-%m-%d"),
            f"SCALE: btc_daily rows >= {MIN_BTC_ROWS:,}": one("SELECT COUNT(*) FROM btc_daily") >= MIN_BTC_ROWS,
            "SCALE: btc history >= 8 years": one(
                "SELECT (julianday(MAX(price_date)) - julianday(MIN(price_date))) / 365.25 FROM btc_daily"
            ) >= 8.0,
            f"SCALE: live accounts >= {MIN_LIVE_ACCOUNTS}": one("SELECT COUNT(*) FROM accounts") >= MIN_LIVE_ACCOUNTS,
            f"SCALE: ledger rows >= {MIN_LEDGER_ROWS:,}": one("SELECT COUNT(*) FROM daily_account_spend") >= MIN_LEDGER_ROWS,
        }
        failed = [name for name, ok in checks.items() if not ok]
        for name, ok in checks.items():
            print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        if failed:
            raise SystemExit(f"QA failed: {failed}")

        print("\n--- TABLE SUMMARY ---")
        for table in ("btc_daily", "accounts", "daily_account_spend"):
            print(f"  {table:<22s} rows = {one(f'SELECT COUNT(*) FROM {table}'):>9,d}")
        print("\n  Accounts by vertical:")
        for vertical, n in conn.execute("SELECT customer_vertical, COUNT(*) FROM accounts GROUP BY 1 ORDER BY 1"):
            print(f"    {vertical:<12s} {n:>4d}")
        row = conn.execute(
            "SELECT ROUND(MIN(close_usd), 2), ROUND(MAX(close_usd), 2), SUM(gap_filled) FROM btc_daily"
        ).fetchone()
        print(f"\n  BTC close range (USD): {row[0]:,.2f} -> {row[1]:,.2f} | forward-filled days: {row[2]}")
        print("\n  Data provenance:")
        for table_name, origin, detail, _ in conn.execute("SELECT * FROM data_provenance ORDER BY table_name"):
            print(f"    {table_name:<22s} {origin:<22s} {detail}")


# ----------------------------------------------------------------------------
# MAIN
# ----------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build data/treasury.db (real BTC + synthetic SaaS ledger).")
    p.add_argument("--refresh", action="store_true", help="Ignore the cached Yahoo CSV and download again.")
    p.add_argument("--btc-csv", type=str, default=None, help="Path to a manual BTC CSV (Yahoo or CoinGecko format).")
    p.add_argument("--offline-demo", action="store_true", help="Use SYNTHETIC BTC (pipeline test only; writes treasury_demo.db).")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(RNG_SEED)

    print("[1/4] Loading BTC series ...")
    btc_raw, btc_origin, btc_detail, _ = load_btc(args, rng)
    btc, n_missing = conform_btc(btc_raw, BTC_HISTORY_START, WINDOW_END)
    print(f"      origin = {btc_origin} | rows = {len(btc):,} | missing days forward-filled = {n_missing}")
    if args.offline_demo:
        print("      *** SYNTHETIC BTC: results are NOT market evidence. Writing treasury_demo.db ***")

    print("[2/4] Simulating SaaS ledger (SYNTHETIC) ...")
    accounts, spend, truth = simulate_saas_ledger(btc, rng)
    print(f"      accounts = {len(accounts):,} | spend rows = {len(spend):,}")

    db_path = DATA_DIR / ("treasury_demo.db" if args.offline_demo else "treasury.db")
    print(f"[3/4] Writing SQLite database -> {db_path.relative_to(REPO_ROOT)}")
    write_database(db_path, btc, accounts, spend, btc_origin, btc_detail)
    truth["btc_origin"] = btc_origin
    GROUND_TRUTH_PATH.write_text(json.dumps(truth, indent=2), encoding="utf-8")

    print("[4/4] Running QA ...")
    run_qa(db_path)
    print("\nDONE. Open the .db file in DBeaver (SQLite connection) to inspect the tables.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
