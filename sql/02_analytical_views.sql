/* =============================================================================
   02_analytical_views.sql
   Repository : corporate-treasury-arbitrage-dossier
   Stage      : 2 of 5  (SQL analytical layer)
   Engine     : SQLite (needs version 3.25 or newer for window functions)
   Reads      : btc_daily, accounts, daily_account_spend   (built by script 01)
   Creates    : 1 parameter table, 1 scored table, 17 views

   HOW TO RUN IN DBEAVER
   ---------------------
   1. Connect to data/treasury.db (SQLite connection), then open this file.
   2. Press Alt+X (Execute SQL Script), NOT Ctrl+Enter (that runs one statement).
   3. Safe to re-run: every object is dropped first and rebuilt.
   4. The SELECT queries at the very bottom are the validation checks.
      Each one opens its own result tab.
   5. If a statement fails, DBeaver shows the red error and stops. Fix, re-run.

   FORMATTING RULES (so DBeaver never splits a statement in the wrong place)
   -------------------------------------------------------------------------
   - No blank line appears inside any statement.
   - No semicolon appears inside any comment or string.
   - No math functions (LN, SQRT, EXP, POWER) are used. Their availability
     depends on how the SQLite driver was compiled. Anything that needs a log
     or a square root is done in Python (script 03).

   DATA ORIGIN WARNING
   -------------------
   btc_daily is REAL market data. accounts and daily_account_spend are a
   SYNTHETIC simulation (see data_provenance). Every result from this file
   that involves spend is a recovery test of the method, not a market finding.

   ANTI-LEAKAGE RULES FOR THIS FILE
   --------------------------------
   - customer_vertical is a CRM label. It is never used to build the
     behavioral cohorts. It only appears next to them for validation.
   - Behavioral cohorts are scored on days up to train_end_date only.
     Anything judged AFTER that date is an out-of-sample (holdout) result.
   - Section 19 compares cohorts against the label for validation only.

   OBJECT MAP (creation order)
   ---------------------------
   1  analysis_params            table  every tunable threshold in one place
   2  v_btc_features             view   BTC returns, lagged signal, drawdown, variance
   3  v_account_day              view   ledger rows plus account attributes
   4  v_daily_vertical_series    view   daily spend index per customer vertical
   5  v_lag_panel                view   one wide table for the lag diagnostics
   6  account_btc_sensitivity    table  per-account regression on lagged BTC
   7  v_account_cohorts          view   behavioral cohort assignment
   8  v_daily_cohort_series      view   daily spend index per behavioral cohort
   9  v_daily_group_series       view   vertical and cohort series stacked
   10 v_btc_shock_events         view   isolated BTC crash days
   11 v_event_study_detail       view   spend path around every crash day
   12 v_event_study_summary      view   average spend path by group
   13 v_monthly_revenue          view   revenue by month and vertical
   14 v_revenue_concentration    view   share of revenue from crypto customers
   15 v_cohort_revenue_exposure  view   trailing revenue by cohort and vertical
   16 v_cohort_grid              view   plan tier x billing window stratification
   17 v_monthly_logo_churn       view   monthly customer churn rate
   18 v_signup_cohort_retention  view   survival by signup quarter
   19 v_btc_calendar_year_stats  view   BTC return and drawdown by year
   20 validation queries (plain SELECTs)
   ============================================================================= */

SELECT sqlite_version() AS sqlite_version_must_be_3_25_or_higher;

/* ---------------------------------------------------------------------------
   0. HOUSEKEEPING: drop everything in reverse dependency order
   --------------------------------------------------------------------------- */

DROP VIEW IF EXISTS v_btc_calendar_year_stats;
DROP VIEW IF EXISTS v_signup_cohort_retention;
DROP VIEW IF EXISTS v_monthly_logo_churn;
DROP VIEW IF EXISTS v_cohort_grid;
DROP VIEW IF EXISTS v_cohort_revenue_exposure;
DROP VIEW IF EXISTS v_revenue_concentration;
DROP VIEW IF EXISTS v_monthly_revenue;
DROP VIEW IF EXISTS v_event_study_summary;
DROP VIEW IF EXISTS v_event_study_detail;
DROP VIEW IF EXISTS v_btc_shock_events;
DROP VIEW IF EXISTS v_daily_group_series;
DROP VIEW IF EXISTS v_daily_cohort_series;
DROP VIEW IF EXISTS v_account_cohorts;
DROP TABLE IF EXISTS account_btc_sensitivity;
DROP VIEW IF EXISTS v_lag_panel;
DROP VIEW IF EXISTS v_daily_vertical_series;
DROP VIEW IF EXISTS v_account_day;
DROP VIEW IF EXISTS v_btc_features;
DROP TABLE IF EXISTS analysis_params;

/* ---------------------------------------------------------------------------
   1. PARAMETERS
   Every threshold below is a plain constant set in this file. No other code in
   this repository changes it, and nothing here reads the synthetic ground truth.
   Edit a value here and re-run the file to
   change the whole analysis.
   --------------------------------------------------------------------------- */

CREATE TABLE analysis_params (
    param_key     TEXT PRIMARY KEY,
    numeric_value REAL,
    text_value    TEXT,
    description   TEXT NOT NULL
);

INSERT INTO analysis_params (param_key, numeric_value, text_value, description) VALUES
    ('mature_age_days',        30,    NULL,         'An account-day counts only once the account is this many days past signup. Removes the onboarding ramp.'),
    ('train_end_date',         NULL,  '2023-12-31', 'Behavioral cohorts are scored on days up to and including this date. Later days are out-of-sample.'),
    ('min_scored_days',        250,   NULL,         'Minimum mature days inside the scoring window. Fewer means INSUFFICIENT_HISTORY.'),
    ('t2_high',                9.0,   NULL,         'Squared t-statistic for HIGH_SENSITIVITY (about |t| of 3.0).'),
    ('t2_moderate',            4.0,   NULL,         'Squared t-statistic for MODERATE_SENSITIVITY and INVERSE_RESPONSE (about |t| of 2.0).'),
    ('event_return_threshold', -0.06, NULL,         'A BTC day is a crash day when its log return is at or below this value.'),
    ('event_min_gap_days',     14,    NULL,         'A crash day only counts if no other crash day fell in the previous N days.'),
    ('trailing_revenue_days',  90,    NULL,         'Window used for current revenue exposure.');

/* ---------------------------------------------------------------------------
   2. v_btc_features
   One row per BTC calendar day.
   prior14_log_return : sum of the 14 log returns BEFORE today (today excluded).
                        This is the behavioral signal. It is strictly lagged, so
                        a customer cannot react to a price they have not seen yet.
   The window is 14 days on purpose: two billing weeks. It is wider than any lag
   the distributed-lag profile uses (10 lags).
   drawdown_365d      : close divided by the highest close of the last 365 days
                        (shorter window during 2017) minus 1. Always zero or less.
   variance_30d       : variance of daily log returns over the last 30 days.
                        Take the square root in Python for volatility.
   --------------------------------------------------------------------------- */

CREATE VIEW v_btc_features AS
SELECT
    price_date,
    close_usd,
    log_return,
    gap_filled,
    CASE WHEN COUNT(log_return) OVER (ORDER BY price_date ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING) = 14
         THEN SUM(log_return)   OVER (ORDER BY price_date ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING)
    END AS prior14_log_return,
    CASE WHEN COUNT(log_return) OVER (ORDER BY price_date ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) = 5
         THEN SUM(log_return)   OVER (ORDER BY price_date ROWS BETWEEN 4 PRECEDING AND CURRENT ROW)
    END AS cum5_log_return,
    close_usd * 1.0 / MAX(close_usd) OVER (ORDER BY price_date ROWS BETWEEN 364 PRECEDING AND CURRENT ROW) - 1.0 AS drawdown_365d,
    CASE WHEN COUNT(log_return) OVER (ORDER BY price_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW) = 30
         THEN AVG(log_return * log_return) OVER (ORDER BY price_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)
              - AVG(log_return) OVER (ORDER BY price_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)
              * AVG(log_return) OVER (ORDER BY price_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)
    END AS variance_30d
FROM btc_daily;

/* ---------------------------------------------------------------------------
   3. v_account_day
   One row per account per billing day.
   spend_index  : spend divided by the baseline of the same account. A value of
                  1.0 means the account spent exactly its usual amount. It makes
                  a small account and a large account comparable without logs.
   is_mature    : 1 once the account is mature_age_days past signup.
   billing_cycle_window : which quarter of the month the billing anchor day falls in.
   dow_num      : 0 = Sunday ... 6 = Saturday (SQLite convention).
   --------------------------------------------------------------------------- */

CREATE VIEW v_account_day AS
SELECT
    x.*,
    CASE WHEN x.account_age_days >= (SELECT numeric_value FROM analysis_params WHERE param_key = 'mature_age_days')
         THEN 1 ELSE 0 END AS is_mature
FROM (
    SELECT
        s.account_id,
        s.spend_date,
        s.spend_usd,
        a.customer_vertical,
        a.plan_tier,
        a.billing_anchor_day,
        CASE WHEN a.billing_anchor_day <= 7  THEN 'W1_DAY_01_07'
             WHEN a.billing_anchor_day <= 14 THEN 'W2_DAY_08_14'
             WHEN a.billing_anchor_day <= 21 THEN 'W3_DAY_15_21'
             ELSE                                 'W4_DAY_22_28' END AS billing_cycle_window,
        a.baseline_spend_usd,
        s.spend_usd * 1.0 / a.baseline_spend_usd AS spend_index,
        CAST(julianday(s.spend_date) - julianday(a.signup_date) AS INTEGER) AS account_age_days,
        CAST(strftime('%w', s.spend_date) AS INTEGER) AS dow_num
    FROM daily_account_spend s
    JOIN accounts a ON a.account_id = s.account_id
) x;

/* ---------------------------------------------------------------------------
   4. v_daily_vertical_series
   One row per date per customer vertical, mature accounts only.
   mean_spend_index : average spend_index across mature accounts that day.
   idx_dow_adj      : mean_spend_index divided by the average of the same vertical
                      for the same weekday. Removes the weekday pattern (full-sample
                      weekday means, a descriptive adjustment).
   Take the natural log of idx_dow_adj in Python before running the VAR.
   --------------------------------------------------------------------------- */

CREATE VIEW v_daily_vertical_series AS
SELECT
    d.spend_date,
    d.customer_vertical,
    d.dow_num,
    d.n_mature_accounts,
    d.total_spend_usd,
    d.mean_spend_index,
    d.mean_spend_index / AVG(d.mean_spend_index) OVER (PARTITION BY d.customer_vertical, d.dow_num) AS idx_dow_adj
FROM (
    SELECT spend_date, customer_vertical, dow_num,
           COUNT(*)         AS n_mature_accounts,
           SUM(spend_usd)   AS total_spend_usd,
           AVG(spend_index) AS mean_spend_index
    FROM v_account_day
    WHERE is_mature = 1
    GROUP BY spend_date, customer_vertical, dow_num
) d;

/* ---------------------------------------------------------------------------
   5. v_lag_panel
   The single wide table that script 03 loads. One row per BTC day.
   Rows before the ledger starts keep their BTC columns and have NULL spend
   columns, so Python can build lags without losing the first weeks.
   --------------------------------------------------------------------------- */

CREATE VIEW v_lag_panel AS
SELECT
    f.price_date,
    f.close_usd,
    f.log_return,
    f.drawdown_365d,
    MAX(CASE WHEN s.customer_vertical = 'WEB3_CRYPTO' THEN s.n_mature_accounts END) AS n_web3_crypto,
    MAX(CASE WHEN s.customer_vertical = 'WEB3_CRYPTO' THEN s.idx_dow_adj       END) AS idx_web3_crypto_dow_adj,
    MAX(CASE WHEN s.customer_vertical = 'GENERAL_B2B' THEN s.n_mature_accounts END) AS n_general_b2b,
    MAX(CASE WHEN s.customer_vertical = 'GENERAL_B2B' THEN s.idx_dow_adj       END) AS idx_general_b2b_dow_adj
FROM v_btc_features f
LEFT JOIN v_daily_vertical_series s ON s.spend_date = f.price_date
GROUP BY f.price_date, f.close_usd, f.log_return, f.drawdown_365d;

/* ---------------------------------------------------------------------------
   6. account_btc_sensitivity  (a TABLE, because the regression is heavy)
   For every account, one simple regression on its OWN history:
       y = spend_index minus the average of the same account for that weekday
       x = prior14_log_return (BTC, strictly lagged)
   Only mature days up to train_end_date are used.
   No square roots: the squared t-statistic is built from r2 directly.
       t2 = r2 * (n - 2) / (1 - r2)
   The sign of the slope is kept separately in signed_r2.
   customer_vertical is NOT read anywhere in this statement.
   --------------------------------------------------------------------------- */

CREATE TABLE account_btc_sensitivity AS
WITH scored AS (
    SELECT d.account_id,
           d.spend_index - AVG(d.spend_index) OVER (PARTITION BY d.account_id, d.dow_num) AS y,
           f.prior14_log_return AS x
    FROM v_account_day d
    JOIN v_btc_features f ON f.price_date = d.spend_date
    WHERE d.is_mature = 1
      AND f.prior14_log_return IS NOT NULL
      AND d.spend_date <= (SELECT text_value FROM analysis_params WHERE param_key = 'train_end_date')
),
sums AS (
    SELECT account_id, COUNT(*) AS n, SUM(x) AS sx, SUM(y) AS sy,
           SUM(x * x) AS sxx, SUM(y * y) AS syy, SUM(x * y) AS sxy
    FROM scored
    GROUP BY account_id
),
centered AS (
    SELECT account_id, n,
           sxx - sx * sx / n AS cxx,
           syy - sy * sy / n AS cyy,
           sxy - sx * sy / n AS cxy
    FROM sums
    WHERE n >= 3
),
fit AS (
    SELECT account_id, n,
           cxy / cxx AS beta,
           (cxy * cxy) / (cxx * cyy) AS r2
    FROM centered
    WHERE cxx > 0 AND cyy > 0
)
SELECT account_id,
       n AS n_scored_days,
       beta AS beta_index_per_log_return,
       r2,
       r2 * (n - 2) / NULLIF(1.0 - r2, 0) AS t2,
       CASE WHEN beta >= 0 THEN r2 ELSE -r2 END AS signed_r2
FROM fit;

/* ---------------------------------------------------------------------------
   7. v_account_cohorts
   Behavioral cohort per account, built only from the response of that account.
   HIGH_SENSITIVITY      spend rises after BTC rises, squared t at least t2_high
   MODERATE_SENSITIVITY  same direction, squared t at least t2_moderate
   INVERSE_RESPONSE      spend falls after BTC rises, squared t at least t2_moderate
   NO_DETECTABLE_RESPONSE everything else with enough history
   INSUFFICIENT_HISTORY  fewer than min_scored_days mature days before train_end_date
   sensitivity_quintile  1 (least responsive) to 5 (most), among scored accounts.
   Under pure noise about 2.5 percent of accounts still reach MODERATE by luck.
   COVERAGE LIMIT: an account needs min_scored_days mature days before
   train_end_date to be scored. Accounts that joined later are
   INSUFFICIENT_HISTORY, and they can hold most of the CURRENT revenue.
   On the demo run that bucket held 62 to 74 percent of trailing revenue.
   Check v_cohort_revenue_exposure before relying on the cohorts for sizing.
   --------------------------------------------------------------------------- */

CREATE VIEW v_account_cohorts AS
SELECT
    q.account_id,
    q.customer_vertical,
    q.plan_tier,
    q.billing_cycle_window,
    q.baseline_spend_usd,
    q.signup_date,
    q.churn_date,
    q.n_scored_days,
    q.beta_index_per_log_return,
    q.r2,
    q.t2,
    q.signed_r2,
    CASE
        WHEN q.n_scored_days IS NULL OR q.n_scored_days < (SELECT numeric_value FROM analysis_params WHERE param_key = 'min_scored_days')
            THEN 'INSUFFICIENT_HISTORY'
        WHEN q.beta_index_per_log_return > 0 AND q.t2 >= (SELECT numeric_value FROM analysis_params WHERE param_key = 't2_high')
            THEN 'HIGH_SENSITIVITY'
        WHEN q.beta_index_per_log_return > 0 AND q.t2 >= (SELECT numeric_value FROM analysis_params WHERE param_key = 't2_moderate')
            THEN 'MODERATE_SENSITIVITY'
        WHEN q.beta_index_per_log_return < 0 AND q.t2 >= (SELECT numeric_value FROM analysis_params WHERE param_key = 't2_moderate')
            THEN 'INVERSE_RESPONSE'
        ELSE 'NO_DETECTABLE_RESPONSE'
    END AS behavioral_cohort,
    CASE WHEN q.eligible = 1 THEN NTILE(5) OVER (PARTITION BY q.eligible ORDER BY q.signed_r2) END AS sensitivity_quintile
FROM (
    SELECT
        a.account_id,
        a.customer_vertical,
        a.plan_tier,
        CASE WHEN a.billing_anchor_day <= 7  THEN 'W1_DAY_01_07'
             WHEN a.billing_anchor_day <= 14 THEN 'W2_DAY_08_14'
             WHEN a.billing_anchor_day <= 21 THEN 'W3_DAY_15_21'
             ELSE                                 'W4_DAY_22_28' END AS billing_cycle_window,
        a.baseline_spend_usd,
        a.signup_date,
        a.churn_date,
        s.n_scored_days,
        s.beta_index_per_log_return,
        s.r2,
        s.t2,
        s.signed_r2,
        CASE WHEN s.n_scored_days >= (SELECT numeric_value FROM analysis_params WHERE param_key = 'min_scored_days')
              AND s.signed_r2 IS NOT NULL THEN 1 ELSE 0 END AS eligible
    FROM accounts a
    LEFT JOIN account_btc_sensitivity s ON s.account_id = a.account_id
) q;

/* ---------------------------------------------------------------------------
   8. v_daily_cohort_series
   Same construction as section 4, but grouped by behavioral cohort.
   is_holdout = 1 for dates after train_end_date. Only holdout rows are an honest
   test of a cohort, because the cohort was chosen from the earlier dates.
   --------------------------------------------------------------------------- */

CREATE VIEW v_daily_cohort_series AS
SELECT
    d.spend_date,
    d.behavioral_cohort,
    d.dow_num,
    d.n_mature_accounts,
    d.mean_spend_index,
    d.mean_spend_index / AVG(d.mean_spend_index) OVER (PARTITION BY d.behavioral_cohort, d.dow_num) AS idx_dow_adj,
    CASE WHEN d.spend_date > (SELECT text_value FROM analysis_params WHERE param_key = 'train_end_date') THEN 1 ELSE 0 END AS is_holdout
FROM (
    SELECT a.spend_date, c.behavioral_cohort, a.dow_num,
           COUNT(*)            AS n_mature_accounts,
           AVG(a.spend_index)  AS mean_spend_index
    FROM v_account_day a
    JOIN v_account_cohorts c ON c.account_id = a.account_id
    WHERE a.is_mature = 1
    GROUP BY a.spend_date, c.behavioral_cohort, a.dow_num
) d;

/* ---------------------------------------------------------------------------
   9. v_daily_group_series
   Customer-vertical series and behavioral-cohort series in one shape, so the
   event study below is written once.
   --------------------------------------------------------------------------- */

CREATE VIEW v_daily_group_series AS
SELECT spend_date, 'CUSTOMER_VERTICAL' AS group_type, customer_vertical AS group_name,
       n_mature_accounts, idx_dow_adj,
       CASE WHEN spend_date > (SELECT text_value FROM analysis_params WHERE param_key = 'train_end_date') THEN 1 ELSE 0 END AS is_holdout
FROM v_daily_vertical_series
UNION ALL
SELECT spend_date, 'BEHAVIORAL_COHORT' AS group_type, behavioral_cohort AS group_name,
       n_mature_accounts, idx_dow_adj, is_holdout
FROM v_daily_cohort_series;

/* ---------------------------------------------------------------------------
   10. v_btc_shock_events
   Isolated BTC crash days. A crash day is a log return at or below
   event_return_threshold, AND no other crash day in the previous
   event_min_gap_days days. So a 5-day selloff counts once, on its first day.
   Events too close to either end of the ledger are dropped so every event has
   14 days of baseline and 14 days of aftermath.
   is_holdout_event = 1 when the event is after train_end_date.
   --------------------------------------------------------------------------- */

CREATE VIEW v_btc_shock_events AS
SELECT
    ROW_NUMBER() OVER (ORDER BY f.price_date) AS event_id,
    f.price_date AS event_date,
    f.log_return AS event_log_return,
    f.drawdown_365d,
    CASE WHEN f.price_date > (SELECT text_value FROM analysis_params WHERE param_key = 'train_end_date') THEN 1 ELSE 0 END AS is_holdout_event
FROM v_btc_features f
WHERE f.log_return <= (SELECT numeric_value FROM analysis_params WHERE param_key = 'event_return_threshold')
  AND f.price_date >= date((SELECT MIN(spend_date) FROM daily_account_spend), '+28 day')
  AND f.price_date <= date((SELECT MAX(spend_date) FROM daily_account_spend), '-14 day')
  AND NOT EXISTS (
        SELECT 1 FROM btc_daily b
        WHERE b.price_date >= date(f.price_date, printf('-%d day', CAST((SELECT numeric_value FROM analysis_params WHERE param_key = 'event_min_gap_days') AS INTEGER)))
          AND b.price_date <  f.price_date
          AND b.log_return <= (SELECT numeric_value FROM analysis_params WHERE param_key = 'event_return_threshold')
  );

/* ---------------------------------------------------------------------------
   11. v_event_study_detail
   For every crash day and every group: the spend index on each day from 7 days
   before to 14 days after, as a fraction of the average of the same group over
   the 14 days BEFORE the crash.  rel_change_vs_pre14 = -0.04 means spend is 4
   percent below its pre-crash level.
   READ WITH CARE: this is the response to the whole BTC path around a crash day,
   not to an isolated one-day shock. BTC keeps moving after the crash, and the
   spend response includes those moves. With few events the path is noisy.
   --------------------------------------------------------------------------- */

CREATE VIEW v_event_study_detail AS
WITH RECURSIVE offsets(k) AS (
    SELECT -7
    UNION ALL
    SELECT k + 1 FROM offsets WHERE k < 14
),
base AS (
    SELECT e.event_id, g.group_type, g.group_name, AVG(g.idx_dow_adj) AS base_idx
    FROM v_btc_shock_events e
    JOIN v_daily_group_series g
      ON g.spend_date >= date(e.event_date, '-14 day')
     AND g.spend_date <  e.event_date
    GROUP BY e.event_id, g.group_type, g.group_name
)
SELECT
    e.event_id,
    e.event_date,
    e.event_log_return,
    e.is_holdout_event,
    b.group_type,
    b.group_name,
    o.k AS day_offset,
    g.idx_dow_adj * 1.0 / b.base_idx - 1.0 AS rel_change_vs_pre14
FROM v_btc_shock_events e
CROSS JOIN offsets o
JOIN base b ON b.event_id = e.event_id
JOIN v_daily_group_series g
  ON g.spend_date = date(e.event_date, printf('%+d day', o.k))
 AND g.group_type = b.group_type
 AND g.group_name = b.group_name;

/* ---------------------------------------------------------------------------
   12. v_event_study_summary
   Average spend path across crash days.
   event_scope ALL_EVENTS     : every crash day (valid for customer verticals).
   event_scope HOLDOUT_EVENTS : only crash days after train_end_date (the only
                                valid scope for behavioral cohorts, because the
                                cohorts were selected on the earlier days).
   t2_vs_zero is the squared t-statistic of the mean against zero. No square root.
   --------------------------------------------------------------------------- */

CREATE VIEW v_event_study_summary AS
SELECT
    x.event_scope, x.group_type, x.group_name, x.day_offset,
    COUNT(*) AS n_events,
    AVG(x.rel_change_vs_pre14) AS mean_rel_change,
    (SUM(x.rel_change_vs_pre14 * x.rel_change_vs_pre14) - SUM(x.rel_change_vs_pre14) * SUM(x.rel_change_vs_pre14) / COUNT(*)) / NULLIF(COUNT(*) - 1, 0) AS var_rel_change,
    AVG(x.rel_change_vs_pre14) * AVG(x.rel_change_vs_pre14) * COUNT(*)
      / NULLIF((SUM(x.rel_change_vs_pre14 * x.rel_change_vs_pre14) - SUM(x.rel_change_vs_pre14) * SUM(x.rel_change_vs_pre14) / COUNT(*)) / NULLIF(COUNT(*) - 1, 0), 0) AS t2_vs_zero
FROM (
    SELECT 'ALL_EVENTS' AS event_scope, d.* FROM v_event_study_detail d
    WHERE d.group_type = 'CUSTOMER_VERTICAL'
    UNION ALL
    SELECT 'HOLDOUT_EVENTS' AS event_scope, d.* FROM v_event_study_detail d
    WHERE d.is_holdout_event = 1
) x
GROUP BY x.event_scope, x.group_type, x.group_name, x.day_offset;

/* ---------------------------------------------------------------------------
   13. v_monthly_revenue
   Billed revenue by month and customer vertical.
   --------------------------------------------------------------------------- */

CREATE VIEW v_monthly_revenue AS
SELECT
    strftime('%Y-%m', s.spend_date) AS revenue_month,
    a.customer_vertical,
    COUNT(DISTINCT s.account_id) AS accounts_billed,
    ROUND(SUM(s.spend_usd), 2)   AS revenue_usd
FROM daily_account_spend s
JOIN accounts a ON a.account_id = s.account_id
GROUP BY strftime('%Y-%m', s.spend_date), a.customer_vertical;

/* ---------------------------------------------------------------------------
   14. v_revenue_concentration
   How much of the revenue of each month depends on crypto-exposed customers.
   This is the number the runway stress test multiplies by the BTC scenario.
   --------------------------------------------------------------------------- */

CREATE VIEW v_revenue_concentration AS
SELECT
    revenue_month,
    ROUND(SUM(revenue_usd), 2) AS total_revenue_usd,
    ROUND(SUM(CASE WHEN customer_vertical = 'WEB3_CRYPTO' THEN revenue_usd ELSE 0 END), 2) AS web3_revenue_usd,
    ROUND(SUM(CASE WHEN customer_vertical = 'WEB3_CRYPTO' THEN revenue_usd ELSE 0 END) * 1.0 / SUM(revenue_usd), 4) AS web3_revenue_share
FROM v_monthly_revenue
GROUP BY revenue_month;

/* ---------------------------------------------------------------------------
   15. v_cohort_revenue_exposure
   Revenue over the trailing window, split two ways:
     BEHAVIORAL_COHORT  : what you can observe from spend behavior alone
     CUSTOMER_VERTICAL  : what your CRM label says
   Comparing the two shows how much revenue risk the CRM label misses.
   --------------------------------------------------------------------------- */

CREATE VIEW v_cohort_revenue_exposure AS
WITH recent AS (
    SELECT s.account_id, s.spend_usd
    FROM daily_account_spend s
    WHERE s.spend_date > date((SELECT MAX(spend_date) FROM daily_account_spend),
                              printf('-%d day', CAST((SELECT numeric_value FROM analysis_params WHERE param_key = 'trailing_revenue_days') AS INTEGER)))
),
by_group AS (
    SELECT 'BEHAVIORAL_COHORT' AS group_type, c.behavioral_cohort AS group_name,
           COUNT(DISTINCT r.account_id) AS accounts_billed, SUM(r.spend_usd) AS revenue_usd
    FROM recent r JOIN v_account_cohorts c ON c.account_id = r.account_id
    GROUP BY c.behavioral_cohort
    UNION ALL
    SELECT 'CUSTOMER_VERTICAL', c.customer_vertical,
           COUNT(DISTINCT r.account_id), SUM(r.spend_usd)
    FROM recent r JOIN v_account_cohorts c ON c.account_id = r.account_id
    GROUP BY c.customer_vertical
)
SELECT group_type, group_name, accounts_billed,
       ROUND(revenue_usd, 2) AS trailing_revenue_usd,
       ROUND(revenue_usd * 1.0 / SUM(revenue_usd) OVER (PARTITION BY group_type), 4) AS revenue_share
FROM by_group;

/* ---------------------------------------------------------------------------
   16. v_cohort_grid
   Plan tier x billing-cycle window x customer vertical.
   In this simulation, tier and billing window carry NO planted BTC effect. A
   healthy result is therefore a flat grid: the share of responsive accounts
   should depend on the vertical only. If it varied by tier or window, that
   would be a red flag about the scoring method, not a discovery.
   Each cell holds only about 10 to 20 scored accounts. Differences between
   cells are mostly noise. On the demo run the billing windows of crypto
   accounts looked ordered (25 to 72 percent responsive), but that did not
   repeat on 4 other random seeds, so do not read a pattern into it.
   --------------------------------------------------------------------------- */

CREATE VIEW v_cohort_grid AS
SELECT
    plan_tier,
    billing_cycle_window,
    customer_vertical,
    COUNT(*) AS n_accounts,
    SUM(CASE WHEN behavioral_cohort <> 'INSUFFICIENT_HISTORY' THEN 1 ELSE 0 END) AS n_scored,
    SUM(CASE WHEN behavioral_cohort IN ('HIGH_SENSITIVITY', 'MODERATE_SENSITIVITY') THEN 1 ELSE 0 END) AS n_responsive,
    ROUND(SUM(CASE WHEN behavioral_cohort IN ('HIGH_SENSITIVITY', 'MODERATE_SENSITIVITY') THEN 1.0 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN behavioral_cohort <> 'INSUFFICIENT_HISTORY' THEN 1 ELSE 0 END), 0), 4) AS share_responsive
FROM v_account_cohorts
GROUP BY plan_tier, billing_cycle_window, customer_vertical;

/* ---------------------------------------------------------------------------
   17. v_monthly_logo_churn
   Customers active at the start of each month and how many left during it.
   Feeds the churn assumption in the runway model (script 04).
   --------------------------------------------------------------------------- */

CREATE VIEW v_monthly_logo_churn AS
WITH RECURSIVE months(month_start) AS (
    SELECT date(MIN(spend_date), 'start of month') FROM daily_account_spend
    UNION ALL
    SELECT date(month_start, '+1 month') FROM months
    WHERE month_start < (SELECT date(MAX(spend_date), 'start of month') FROM daily_account_spend)
)
SELECT
    strftime('%Y-%m', m.month_start) AS churn_month,
    (SELECT COUNT(*) FROM accounts a
     WHERE a.signup_date < m.month_start
       AND (a.churn_date IS NULL OR a.churn_date >= m.month_start)) AS accounts_at_start,
    (SELECT COUNT(*) FROM accounts a
     WHERE a.churn_date >= m.month_start
       AND a.churn_date <  date(m.month_start, '+1 month')) AS accounts_churned,
    ROUND(1.0 *
      (SELECT COUNT(*) FROM accounts a
       WHERE a.churn_date >= m.month_start AND a.churn_date < date(m.month_start, '+1 month'))
      / NULLIF((SELECT COUNT(*) FROM accounts a
                WHERE a.signup_date < m.month_start
                  AND (a.churn_date IS NULL OR a.churn_date >= m.month_start)), 0), 5) AS monthly_churn_rate
FROM months m;

/* ---------------------------------------------------------------------------
   18. v_signup_cohort_retention
   Classic cohort retention: customers grouped by the quarter they signed up,
   then followed for 90, 180 and 365 days.
   Only accounts that signed up INSIDE the ledger window are used. Accounts that
   were already live on day one are excluded, because their earlier history is
   unseen and including them would overstate survival.
   An account only counts for a horizon if the ledger is long enough to observe it.
   Churn in this simulation is random and independent of BTC, so retention should
   look the same for both verticals. This view is a baseline, not a finding.
   --------------------------------------------------------------------------- */

CREATE VIEW v_signup_cohort_retention AS
WITH horizons(horizon_days) AS (
    VALUES (90), (180), (365)
),
joined_in_window AS (
    SELECT * FROM accounts
    WHERE signup_date >= (SELECT MIN(spend_date) FROM daily_account_spend)
)
SELECT
    strftime('%Y', a.signup_date) || '-Q' || ((CAST(strftime('%m', a.signup_date) AS INTEGER) + 2) / 3) AS signup_quarter,
    a.customer_vertical,
    h.horizon_days,
    COUNT(*) AS n_observable,
    SUM(CASE WHEN a.churn_date IS NULL OR a.churn_date > date(a.signup_date, printf('+%d day', h.horizon_days)) THEN 1 ELSE 0 END) AS n_survived,
    ROUND(SUM(CASE WHEN a.churn_date IS NULL OR a.churn_date > date(a.signup_date, printf('+%d day', h.horizon_days)) THEN 1.0 ELSE 0 END) / COUNT(*), 4) AS survival_rate
FROM joined_in_window a
CROSS JOIN horizons h
WHERE date(a.signup_date, printf('+%d day', h.horizon_days)) <= (SELECT MAX(spend_date) FROM daily_account_spend)
GROUP BY signup_quarter, a.customer_vertical, h.horizon_days;

/* ---------------------------------------------------------------------------
   19. v_btc_calendar_year_stats
   What each real BTC year looked like. Script 04 replays these regimes against
   the runway. max_drawdown_in_year is measured from the highest close so far
   inside that calendar year.
   --------------------------------------------------------------------------- */

CREATE VIEW v_btc_calendar_year_stats AS
WITH marked AS (
    SELECT
        strftime('%Y', price_date) AS calendar_year,
        price_date,
        close_usd,
        log_return,
        close_usd * 1.0 / MAX(close_usd) OVER (PARTITION BY strftime('%Y', price_date) ORDER BY price_date ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) - 1.0 AS dd_in_year,
        ROW_NUMBER() OVER (PARTITION BY strftime('%Y', price_date) ORDER BY price_date ASC)  AS rn_first,
        ROW_NUMBER() OVER (PARTITION BY strftime('%Y', price_date) ORDER BY price_date DESC) AS rn_last
    FROM btc_daily
)
SELECT
    calendar_year,
    COUNT(*) AS n_days,
    MIN(CASE WHEN rn_first = 1 THEN close_usd END) AS first_close_usd,
    MIN(CASE WHEN rn_last  = 1 THEN close_usd END) AS last_close_usd,
    ROUND(MIN(CASE WHEN rn_last = 1 THEN close_usd END) * 1.0 / MIN(CASE WHEN rn_first = 1 THEN close_usd END) - 1.0, 4) AS simple_return_in_year,
    ROUND(MIN(dd_in_year), 4) AS max_drawdown_in_year,
    ROUND(MIN(log_return), 4) AS worst_day_log_return,
    ROUND(MAX(log_return), 4) AS best_day_log_return,
    ROUND(AVG(log_return * log_return) - AVG(log_return) * AVG(log_return), 6) AS daily_return_variance
FROM marked
GROUP BY calendar_year;

/* ---------------------------------------------------------------------------
   20. VALIDATION QUERIES
   Plain SELECTs. Each opens its own result tab in DBeaver.
   --------------------------------------------------------------------------- */

SELECT 'Q1 provenance: which tables are real and which are synthetic' AS check_name, table_name, origin, source_detail
FROM data_provenance ORDER BY table_name;

SELECT 'Q2 row counts' AS check_name, 'btc_daily' AS object_name, COUNT(*) AS row_count FROM btc_daily
UNION ALL SELECT 'Q2 row counts', 'accounts', COUNT(*) FROM accounts
UNION ALL SELECT 'Q2 row counts', 'daily_account_spend', COUNT(*) FROM daily_account_spend
UNION ALL SELECT 'Q2 row counts', 'v_account_day', COUNT(*) FROM v_account_day
UNION ALL SELECT 'Q2 row counts', 'v_daily_vertical_series', COUNT(*) FROM v_daily_vertical_series
UNION ALL SELECT 'Q2 row counts', 'v_lag_panel', COUNT(*) FROM v_lag_panel
UNION ALL SELECT 'Q2 row counts', 'account_btc_sensitivity', COUNT(*) FROM account_btc_sensitivity
UNION ALL SELECT 'Q2 row counts', 'v_account_cohorts', COUNT(*) FROM v_account_cohorts
UNION ALL SELECT 'Q2 row counts', 'v_btc_shock_events', COUNT(*) FROM v_btc_shock_events
UNION ALL SELECT 'Q2 row counts', 'v_event_study_summary', COUNT(*) FROM v_event_study_summary
UNION ALL SELECT 'Q2 row counts', 'v_monthly_logo_churn', COUNT(*) FROM v_monthly_logo_churn
UNION ALL SELECT 'Q2 row counts', 'v_btc_calendar_year_stats', COUNT(*) FROM v_btc_calendar_year_stats;

SELECT 'Q3 cohort sizes' AS check_name, behavioral_cohort, COUNT(*) AS n_accounts
FROM v_account_cohorts GROUP BY behavioral_cohort ORDER BY n_accounts DESC;

SELECT 'Q4 VALIDATION ONLY: cohort versus CRM label' AS check_name, behavioral_cohort, customer_vertical, COUNT(*) AS n_accounts
FROM v_account_cohorts GROUP BY behavioral_cohort, customer_vertical ORDER BY behavioral_cohort, customer_vertical;

SELECT 'Q5 VALIDATION ONLY: top quintile precision' AS check_name, sensitivity_quintile, customer_vertical, COUNT(*) AS n_accounts
FROM v_account_cohorts WHERE sensitivity_quintile IS NOT NULL
GROUP BY sensitivity_quintile, customer_vertical ORDER BY sensitivity_quintile, customer_vertical;

SELECT 'Q6 average spend path after a crash day, customer verticals' AS check_name, group_name, day_offset, n_events, ROUND(mean_rel_change, 4) AS mean_rel_change, ROUND(t2_vs_zero, 2) AS t2_vs_zero
FROM v_event_study_summary
WHERE event_scope = 'ALL_EVENTS' AND group_type = 'CUSTOMER_VERTICAL' AND day_offset BETWEEN -2 AND 10
ORDER BY group_name, day_offset;

SELECT 'Q7 revenue concentration, latest 6 months' AS check_name, revenue_month, total_revenue_usd, web3_revenue_share
FROM v_revenue_concentration ORDER BY revenue_month DESC LIMIT 6;

SELECT 'Q8 BTC regimes by year' AS check_name, calendar_year, n_days, simple_return_in_year, max_drawdown_in_year, worst_day_log_return
FROM v_btc_calendar_year_stats ORDER BY calendar_year;
