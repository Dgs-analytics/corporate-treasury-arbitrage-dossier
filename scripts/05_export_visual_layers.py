#!/usr/bin/env python
"""
05_export_visual_layers.py
==========================
Repository : corporate-treasury-arbitrage-dossier
Stage      : 5 of 5  (visual layer)

WHAT IT DOES
------------
Turns the result files of scripts 03 and 04 into two visual layers:

  1. FLOURISH LAYER   tidy CSV files, one per chart, ready to upload to Flourish
                      (browser-based, no local BI tool needed).
  2. STATIC LAYER     six PNG figures drawn with matplotlib, so the repository
                      shows its evidence even if a hosted chart link ever dies.
                      The default look is a dark theme (visuals/figures/). An optional
                      light theme for paper (visuals/figures_print/) can be drawn
                      from the same numbers with --theme light.

It reads only the CSV files in `results/`. It does not touch the database and it
does not read the ground-truth file, so every chart can be rebuilt by anyone who
clones the repository.

FIGURES
-------
| Figure | PNG                                | Flourish CSV                                      | Suggested Flourish chart |
|--------|------------------------------------|---------------------------------------------------|--------------------------|
| 1      | `fig1_spend_response_to_btc.png`   | `fig1_spend_response.csv`                         | Line chart with bands    |
| 2      | `fig2_event_study.png`             | `fig2_event_study.csv`                            | Line chart with bands    |
| 3      | `fig3_cohorts.png`                 | `fig3a_cohort_response.csv`,                      | Bar chart (two)          |
|        |                                    | `fig3b_cohort_revenue_coverage.csv`               |                          |
| 4      | `fig4_allocation_limit.png`        | `fig4_allocation_curve.csv`                       | Line chart               |
| 5      | `fig5_runway_loss_sources.png`     | `fig5_runway_loss_sources.csv`,                   | Grouped bar chart        |
|        |                                    | `fig5_runway_loss_sources_25pct.csv`              |                          |
| 6      | `fig6_worst_windows.png`           | `fig6_worst_windows_long.csv`,                    | Line chart               |
|        |                                    | `fig6_worst_window_1_wide.csv`,                   |                          |
|        |                                    | `fig6_worst_windows_by_window.csv`                |                          |

Every figure carries the same frame: a figure label, a headline that states the
finding (every number in it is computed from the result files, never typed in),
a plain-language subtitle, a legend row, a data-origin tag (real Bitcoin prices,
synthetic customer ledger) and a footer with the source and the assumptions.
Figures 1 and 2 are labelled as recovery checks, because the crypto response is
planted in the synthetic ledger; figures 4 to 6 are labelled as model outputs.

HOW TO RUN (Anaconda Prompt, repository root, environment active)
-----------------------------------------------------------------
    python scripts/05_export_visual_layers.py                  # real run, dark theme (needs FULL runs of 03 and 04)
    python scripts/05_export_visual_layers.py --theme dark     # dark theme only (same as the default)
    python scripts/05_export_visual_layers.py --theme light    # optional light theme for paper
    python scripts/05_export_visual_layers.py --theme both     # dark and light
    python scripts/05_export_visual_layers.py --demo           # synthetic-BTC demo results, never published

OUTPUT
------
Real runs write to `visuals/flourish/` and `visuals/figures/` (dark). The optional
light theme writes to `visuals/figures_print/`. Demo runs write to `data/raw/demo_results/visuals/`,
which is git-ignored, and every demo figure carries a red "DEMO" tag.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)

# ----------------------------------------------------------------------------
# PATHS
# ----------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"

# ----------------------------------------------------------------------------
# THEMES: one visual system, two looks. ONE meaning per colour in both:
#     indigo = crypto customers (exposed)     slate = placebo / control / no response
#     amber  = Bitcoin held in the reserve    teal  = revenue channel (assumed persistent)
#     coral  = breach, floor, bear markets    ink   = key line and limits
#   Both palettes were checked with the dataviz palette validator against their own surface
#   (lightness band, colour-vision separation, contrast); the amber and indigo ramps were
#   checked as ordered ramps. Dark: "more" is brighter. Light: "more" is darker.
# ----------------------------------------------------------------------------
THEMES = {
    "dark": {
        "FIG_BG": "#0A1022", "SURFACE": "#121C3A", "INK": "#F3F5FC", "INK2": "#A4AFCB", "FOOT": "#8590B0",
        "GRID": "#25335E", "BASELINE": "#3E4F85", "TILE": "#1A2750", "TILE_EDGE": "#2F4179",
        "INDIGO": "#7C8CFF", "INDIGO_HI": "#8393FF", "INDIGO_LO": "#5662CA", "SLATE": "#8893A5",
        "AMBER": "#D48806", "TEAL": "#17B6A8", "CORAL": "#EF6567",
        "AMBER_RAMP": {0.05: "#964F00", 0.10: "#B26600", 0.25: "#CF7D06", 0.50: "#E8960F"},
        "GLOW": 0.16, "BACKDROP_GLOW": True, "DEMO_FC": "#3A1A2B", "FOLDER": "figures",
    },
    "light": {
        "FIG_BG": "#F3EFE6", "SURFACE": "#FFFFFF", "INK": "#14213D", "INK2": "#4F5A70", "FOOT": "#6B7385",
        "GRID": "#E9E5DB", "BASELINE": "#BDB8AD", "TILE": "#F6F3EC", "TILE_EDGE": "#E2DDD0",
        "INDIGO": "#3B4BD6", "INDIGO_HI": "#2A3794", "INDIGO_LO": "#6F7EE8", "SLATE": "#7D879B",
        "AMBER": "#E8930C", "TEAL": "#0E9A93", "CORAL": "#E04B4B",
        "AMBER_RAMP": {0.05: "#E6A53A", 0.10: "#D98710", 0.25: "#B9620A", 0.50: "#843F06"},
        "GLOW": 0.0, "BACKDROP_GLOW": False, "DEMO_FC": "#FCECEC", "FOLDER": "figures_print",
    },
}
COHORT_NAME = {"HIGH_SENSITIVITY": "High sensitivity", "MODERATE_SENSITIVITY": "Moderate sensitivity",
               "NO_DETECTABLE_RESPONSE": "No detectable response", "INSUFFICIENT_HISTORY": "Insufficient history",
               "INVERSE_RESPONSE": "Inverse response"}
COHORT_ORDER = ["HIGH_SENSITIVITY", "MODERATE_SENSITIVITY", "NO_DETECTABLE_RESPONSE", "INSUFFICIENT_HISTORY"]
EXPOSED, PLACEBO = "WEB3_CRYPTO", "GENERAL_B2B"
FIG_W, FIG_H, DPI = 10.0, 6.6, 200
Z90 = 1.6449                      # 90 percent band half-width in standard errors
RUNWAY_FLOOR = 6                  # must equal the floor used in script 04 (checked against its metadata)
BTC_MOVE = 0.10                   # the "+10% Bitcoin day" used in figure 1: a simple return of +10%
DASH = (0, (4, 2.7))
# Text sizes (points). GitHub shows a README image about 880 px wide, i.e. 44% of the 2,000 px file,
# so 10 pt on this 10-inch canvas lands at about 12 px on screen. Nothing readable is set below 9 pt.
T_TICK, T_LABEL, T_LEGEND, T_NOTE, T_CAT = 10, 10, 10, 9.6, 10.5
T_FOOT = 9.4


def apply_theme(name: str) -> None:
    """Switch every colour used by the drawing helpers (they read these module names when called)."""
    g = globals()
    g.update(THEMES[name])
    g["THEME"] = name
    g["COHORT_COLOR"] = {"HIGH_SENSITIVITY": g["INDIGO_HI"], "MODERATE_SENSITIVITY": g["INDIGO_LO"], "NO_DETECTABLE_RESPONSE": g["SLATE"],
                         "INSUFFICIENT_HISTORY": g["SLATE"]}
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Segoe UI", "Inter", "Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
                         "axes.unicode_minus": False, "figure.facecolor": g["FIG_BG"], "axes.facecolor": "none", "hatch.linewidth": 0.9})


apply_theme("dark")


# ----------------------------------------------------------------------------
# LOADING AND GUARDS
# ----------------------------------------------------------------------------
NEEDED = ["04_distributed_lag_profile.csv", "06_lag_summary.csv", "07_impulse_response.csv", "09_cohort_holdout_response.csv",
          "10_event_study_summary.csv", "13_revenue_exposure.csv", "00_run_metadata.json", "22_scenario_summary.csv",
          "23_worst_windows_monthly.csv", "25_robustness.csv", "26_allocation_curve.csv", "27_runway_run_metadata.json"]


def load_results(demo: bool):
    res = (DATA_DIR / "raw" / "demo_results") if demo else (REPO_ROOT / "results")
    missing = [n for n in NEEDED if not (res / n).exists()]
    if missing:
        script = "03_lag_diagnostics.py" if any(n[:2] < "20" for n in missing) else "04_runway_stress_test.py"
        raise SystemExit(f"Missing in {res.relative_to(REPO_ROOT).as_posix()}/: {', '.join(missing[:3])}. Run scripts/{script} first.")
    m3 = json.loads((res / "00_run_metadata.json").read_text(encoding="utf-8"))
    m4 = json.loads((res / "27_runway_run_metadata.json").read_text(encoding="utf-8"))
    if not demo:
        for name, m in (("03", m3), ("04", m4)):
            if m.get("mode") != "full":
                raise SystemExit(f"Script {name} results come from a '{m.get('mode')}' run. Re-run script {name} as a full real run.")
            if m.get("btc_origin") != "REAL_MARKET_DATA":
                raise SystemExit(f"Script {name} results were not produced on real BTC data.")
    if m4["settings"]["runway_floor_months"] != RUNWAY_FLOOR:
        raise SystemExit("The runway floor in script 04 differs from RUNWAY_FLOOR in this file. Make them equal.")
    d = {n.rsplit(".", 1)[0]: pd.read_csv(res / n) for n in NEEDED if n.endswith(".csv")}
    return d, m3, m4, res


# ----------------------------------------------------------------------------
# DRAWING HELPERS (the shared frame)
# ----------------------------------------------------------------------------
def _wrap(text: str, width: int) -> str:
    return "\n".join(textwrap.fill(p, width=width) for p in text.split("\n"))


def _rgb(h: str):
    return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])


def backdrop(fig, card_top: float, card_bottom: float) -> None:
    """Full-figure backdrop (soft glow in the dark theme) plus one rounded card behind the plot area."""
    ax = fig.add_axes([0, 0, 1, 1], zorder=-10)
    ax.axis("off")
    ny, nx = 240, 480
    yy, xx = np.linspace(0, 1, ny)[:, None], np.linspace(0, 1, nx)[None, :]
    img = np.ones((ny, nx, 3)) * _rgb(FIG_BG)
    if BACKDROP_GLOW:
        for cx, cy, rad, col, amt in ((0.10, 1.02, 0.80, "#26399A", 0.95), (0.95, 1.00, 0.70, "#3A2A86", 0.55)):
            g = np.clip(1 - np.hypot((xx - cx) * 1.25, (yy - cy) * 1.8) / rad, 0, 1) ** 2 * amt
            img = img * (1 - g[..., None]) + _rgb(col) * g[..., None]
    ax.imshow(img, extent=[0, 1, 0, 1], aspect="auto", origin="lower", zorder=0)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.add_patch(FancyBboxPatch((0.02, card_bottom), 0.96, card_top - card_bottom, boxstyle="round,pad=0,rounding_size=0.014",
                                mutation_aspect=FIG_W / FIG_H, fc=SURFACE, ec=TILE_EDGE, lw=1.0, zorder=1))


def new_fig(kicker: str, title: str, subtitle: str, footer: str, demo: bool, legend_items=None, nrows: int = 1, ncols: int = 1,
            top: float = 0.690, bottom: float = 0.185, left: float = 0.085, right: float = 0.965, width_ratios=None, free=(), **kw):
    """Build the figure frame: label, headline, subtitle, legend row, origin tag, footer. Returns (fig, axes)."""
    fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=DPI)
    fig.patch.set_facecolor(FIG_BG)
    backdrop(fig, card_top=0.724, card_bottom=0.094)
    fig.add_artist(Rectangle((0.035, 0.964), 0.026, 0.0062, transform=fig.transFigure, fc=INDIGO, ec="none"))
    fig.add_artist(Rectangle((0.0615, 0.964), 0.008, 0.0062, transform=fig.transFigure, fc=AMBER, ec="none"))
    fig.text(0.078, 0.967, kicker.upper(), fontsize=9, fontweight="bold", color=INK2, va="center", ha="left")
    if demo:
        tag, tc, fc, ec = "DEMO  ·  SYNTHETIC BTC  ·  NOT FOR PUBLICATION", CORAL, DEMO_FC, CORAL
    else:
        tag, tc, fc, ec = "REAL BTC PRICES  ·  SYNTHETIC CUSTOMER LEDGER", INK2, TILE, TILE_EDGE
    fig.text(0.965, 0.967, tag, fontsize=8.2, fontweight="bold", color=tc, va="center", ha="right",
             bbox={"boxstyle": "round,pad=0.45,rounding_size=0.8", "fc": fc, "ec": ec, "lw": 0.8})
    fig.text(0.035, 0.934, title, fontsize=min(18.5, 1250 / max(len(title), 1)), fontweight="bold", color=INK, va="top", ha="left")
    sub_txt, sub_size = _wrap(subtitle, 104), 10.6
    if sub_txt.count("\n") > 1:                       # safety net: never let a subtitle run into the legend row
        sub_txt, sub_size = _wrap(subtitle, 115), 9.8
    if sub_txt.count("\n") > 1:
        sub_txt, sub_size = _wrap(subtitle, 124), 9.2
    fig.text(0.035, 0.868, sub_txt, fontsize=sub_size, color=INK2, va="top", ha="left", linespacing=1.42)
    if legend_items:
        legend_row(fig, legend_items, y=0.762)
    fig.text(0.035, 0.078, _wrap(footer, 120), fontsize=T_FOOT, color=FOOT, va="top", ha="left", linespacing=1.4)
    fig.text(0.965, 0.078, "Dgs-analytics", fontsize=8.8, fontweight="bold", color=INK2, va="top", ha="right")
    gs = fig.add_gridspec(nrows, ncols, left=left, right=right, top=top, bottom=bottom, wspace=0.30, hspace=0.45, width_ratios=width_ratios)
    share_x, share_y = kw.pop("sharex", False), kw.pop("sharey", False)
    grid = np.empty((nrows, ncols), dtype=object)
    for i in range(nrows):
        for j in range(ncols):
            first = grid[0, 0]
            shared = first is not None and (i * ncols + j) not in free
            grid[i, j] = fig.add_subplot(gs[i, j], sharex=first if (share_x and shared) else None,
                                         sharey=first if (share_y and shared) else None)
    axes = grid.item() if grid.size == 1 else (grid.ravel() if nrows == 1 or ncols == 1 else grid)
    return fig, axes


def legend_row(fig, items, y: float = 0.762, x0: float = 0.035) -> None:
    """One tidy legend line under the subtitle. items: (kind, colour, label); kind in line, dash, dotted, bar, hatch."""
    renderer = fig.canvas.get_renderer()
    width_px = fig.get_figwidth() * fig.dpi
    x = x0
    for kind, color, label in items:
        if kind in ("bar", "hatch"):
            sw = 0.014
            fig.add_artist(Rectangle((x, y - 0.0105), sw, 0.021, transform=fig.transFigure, fc=FIG_BG if kind == "hatch" else color,
                                     ec=color if kind == "hatch" else "none", hatch="////" if kind == "hatch" else None, lw=0.8))
        else:
            sw = 0.028
            style_ = {"line": "-", "dash": DASH, "dotted": (0, (1, 2))}[kind]
            fig.add_artist(Line2D([x, x + sw], [y, y], transform=fig.transFigure, color=color, linewidth=2.4, linestyle=style_, solid_capstyle="round",
                                  marker="o" if kind == "dotted" else None, markevery=[0, 1] if kind == "dotted" else None, markersize=5,
                                  markeredgecolor=SURFACE, markeredgewidth=1.0))
        t = fig.text(x + sw + 0.008, y, label, fontsize=T_LEGEND, color=INK2, va="center", ha="left")
        x += sw + 0.008 + t.get_window_extent(renderer).width / width_px + 0.024


def style(ax, grid_axis: str = "y", zero_line: bool = True) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(BASELINE)
    ax.spines["bottom"].set_linewidth(0.9)
    ax.tick_params(colors=INK2, length=0, labelsize=T_TICK, pad=5)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.8, linestyle="-")
    ax.set_axisbelow(True)
    if zero_line:
        (ax.axhline if grid_axis == "y" else ax.axvline)(0, color=BASELINE, linewidth=1.0, zorder=1)


def axis_labels(ax, x=None, y=None, size=T_LABEL) -> None:
    if x:
        ax.set_xlabel(x, fontsize=size, color=INK2, labelpad=7)
    if y:
        ax.set_ylabel(y, fontsize=size, color=INK2, labelpad=8)


def line(ax, x, y, color, lo=None, hi=None, end_dot=True, width=2.5, band_alpha=None):
    effects = [pe.Stroke(linewidth=width + 5.5, foreground=color, alpha=GLOW), pe.Normal()] if GLOW > 0 else []
    ax.plot(x, y, color=color, linewidth=width, solid_capstyle="round", solid_joinstyle="round", zorder=3, path_effects=effects)
    if lo is not None:
        ax.fill_between(x, lo, hi, color=color, alpha=band_alpha if band_alpha is not None else (0.18 if GLOW > 0 else 0.14), linewidth=0, zorder=2)
    if end_dot:
        ax.plot([x[-1]], [y[-1]], marker="o", markersize=8, color=color, markeredgecolor=SURFACE, markeredgewidth=2, zorder=4, linestyle="none", clip_on=False)


def dot(ax, x, y, color, size=9):
    ax.plot([x], [y], marker="o", markersize=size, color=color, markeredgecolor=SURFACE, markeredgewidth=2, zorder=5, linestyle="none", clip_on=False)


def pill(ax, x, y, text, ha="left", va="center", color=None, edge=None, weight="normal", size=T_NOTE + 0.4, arrow_to=None):
    """A small rounded label with an optional hairline pointing at a data point."""
    kw = {"bbox": {"boxstyle": "round,pad=0.42,rounding_size=0.7", "fc": TILE, "ec": edge or TILE_EDGE, "lw": 0.9}, "fontsize": size, "color": color or INK,
          "ha": ha, "va": va, "fontweight": weight, "zorder": 6}
    if arrow_to is not None:
        ax.annotate(text, xy=arrow_to, xytext=(x, y), textcoords="data", arrowprops={"arrowstyle": "-", "color": INK2, "linewidth": 0.9, "shrinkA": 0, "shrinkB": 5}, **kw)
    else:
        ax.text(x, y, text, **kw)


def tile(ax, x, y, w, h, accent, big, small, big_size=24):
    """A stat tile in axes coordinates (0..1): accent bar, big number, short explanation."""
    fig = ax.figure
    pos = ax.get_position()
    ax_w, ax_h = pos.width * fig.get_figwidth(), pos.height * fig.get_figheight()
    r = 0.06                                           # corner radius in inches
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r / ax_w}", mutation_aspect=ax_w / ax_h,
                                fc=TILE, ec=TILE_EDGE, lw=1.0, transform=ax.transAxes, clip_on=False, zorder=1))
    ax.add_patch(Rectangle((x + 0.035 * w, y + 0.12 * h), 0.016 * w, 0.76 * h, fc=accent, ec="none", transform=ax.transAxes, clip_on=False, zorder=2))
    ax.text(x + 0.11 * w, y + 0.67 * h, big, fontsize=big_size, fontweight="bold", color=INK, va="center", ha="left", transform=ax.transAxes, zorder=3)
    ax.text(x + 0.11 * w, y + 0.30 * h, small, fontsize=9.4, color=INK2, va="center", ha="left", linespacing=1.4, transform=ax.transAxes, zorder=3)


def rbar(ax, x0, x1, y, h, color, hatched=False):
    """A horizontal bar with softly rounded ends. Axis limits must be set before calling."""
    left, w = min(x0, x1), abs(x1 - x0)
    if w <= 0:
        return
    (xa, xb), (ya, yb) = ax.get_xlim(), ax.get_ylim()
    xr, yr = abs(xb - xa), abs(yb - ya)
    pos = ax.get_position()
    axw, axh = pos.width * FIG_W, pos.height * FIG_H
    rad = min(0.045, 0.5 * h / yr * axh, 0.5 * w / xr * axw)            # inches
    kw = {"fc": SURFACE, "ec": SLATE, "hatch": "////", "lw": 0.9} if hatched else {"fc": color, "ec": "none"}
    ax.add_patch(FancyBboxPatch((left, y - h / 2), w, h, boxstyle=f"round,pad=0,rounding_size={rad / axw * xr}",
                                mutation_aspect=(yr / axh) / (xr / axw), zorder=3, **kw))


def save_png(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, facecolor=FIG_BG, metadata={"Software": None})
    plt.close(fig)


def save_csv(df: pd.DataFrame, path: Path, digits: int = 4) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.round(digits).to_csv(path, index=False)


def src_note(demo: bool, btc_origin: str, extra: str = "", script: str = "03_lag_diagnostics.py") -> str:
    btc = "SYNTHETIC demo BTC (pipeline test only)" if (demo or btc_origin != "REAL_MARKET_DATA") else "real BTC-USD closes (Yahoo Finance)"
    return f"Source: {btc}; customer ledger SYNTHETIC; method: scripts/{script}." + (("\n" + extra) if extra else "")


def pct_from_log(x):
    """Log-spend response per unit log return, turned into % change in spend after a +10% simple Bitcoin return."""
    return (np.exp(np.log(1.0 + BTC_MOVE) * np.asarray(x, float)) - 1.0) * 100.0


# ----------------------------------------------------------------------------
# FIGURE 1: SPEND RESPONSE TO A +10% BTC DAY
# ----------------------------------------------------------------------------
def fig1(d, ctx):
    ir = d["07_impulse_response"]
    w, b = (ir[ir.vertical == v].sort_values("horizon_days") for v in (EXPOSED, PLACEBO))
    out = pd.DataFrame({"horizon_days": w.horizon_days.to_numpy(),
                        "crypto_customers_pct": pct_from_log(w.response_level), "crypto_customers_lo90": pct_from_log(w.ci90_lo), "crypto_customers_hi90": pct_from_log(w.ci90_hi),
                        "general_b2b_pct": pct_from_log(b.response_level), "general_b2b_lo90": pct_from_log(b.ci90_lo), "general_b2b_hi90": pct_from_log(b.ci90_hi)})
    peak = out.loc[out.crypto_customers_pct.abs().idxmax()]
    # The placebo is not perfectly flat: say so on the figure whenever its day-1 band excludes zero.
    p1 = out[out.horizon_days == 1]
    placebo_note = ""
    if len(p1) and (float(p1.general_b2b_hi90.iloc[0]) < 0 or float(p1.general_b2b_lo90.iloc[0]) > 0):
        placebo_note = (f"Placebo day 1: {float(p1.general_b2b_pct.iloc[0]):+.1f}% (90% band {float(p1.general_b2b_lo90.iloc[0]):.1f}% to "
                        f"{float(p1.general_b2b_hi90.iloc[0]):.1f}%), part of the near-miss behind mark V2_placebo_clean.")
    fig, ax = new_fig("Fig 1  ·  Recovery check: lag structure",
                      f"Recovered: crypto-customer spend peaks {int(peak.horizon_days)} days after a Bitcoin move",
                      f"Change in daily spend after a +{BTC_MOVE * 100:.0f}% Bitcoin day, with 90% bands. The crypto channel is planted in the synthetic ledger, "
                      "so this tests whether the method finds it. General B2B is the placebo and should stay near zero.",
                      src_note(ctx["demo"], ctx["btc_origin"], extra=placebo_note), ctx["demo"],
                      legend_items=[("line", INDIGO, "Crypto customers (exposed)"), ("line", SLATE, "General B2B (placebo)")])
    style(ax)
    x = out.horizon_days.to_numpy()
    line(ax, x, out.general_b2b_pct.to_numpy(), SLATE, lo=out.general_b2b_lo90.to_numpy(), hi=out.general_b2b_hi90.to_numpy())
    line(ax, x, out.crypto_customers_pct.to_numpy(), INDIGO, lo=out.crypto_customers_lo90.to_numpy(), hi=out.crypto_customers_hi90.to_numpy())
    dot(ax, peak.horizon_days, peak.crypto_customers_pct, INDIGO, size=10)
    top = float(max(out.crypto_customers_hi90.max(), out.general_b2b_hi90.max()))
    low = float(min(out.crypto_customers_lo90.min(), out.general_b2b_lo90.min(), 0))
    ax.set_ylim(low - 0.06 * (top - low), top + 0.10 * (top - low))
    pill(ax, peak.horizon_days + 2.4, float(peak.crypto_customers_pct) + 0.08 * (top - low), f"Peak {peak.crypto_customers_pct:+.1f}% at day {int(peak.horizon_days)}",
         weight="bold", arrow_to=(peak.horizon_days, peak.crypto_customers_pct))
    axis_labels(ax, "Days since the Bitcoin move", "Change in daily spend (%)")
    ax.set_xlim(-0.25, x.max() + 0.25)
    ax.set_xticks(range(0, int(x.max()) + 1, 2))
    return fig, {"fig1_spend_response.csv": out}


# ----------------------------------------------------------------------------
# FIGURE 2: EVENT STUDY AROUND BTC CRASH DAYS
# ----------------------------------------------------------------------------
def event_frame(es, scope, gtype, names):
    sub = es[(es.event_scope == scope) & (es.group_type == gtype)]
    frames = {}
    for n in names:
        s = sub[sub.group_name == n].sort_values("day_offset")
        se = np.sqrt(s.var_rel_change / s.n_events)
        frames[n] = pd.DataFrame({"day_offset": s.day_offset.to_numpy(), "pct": 100 * s.mean_rel_change.to_numpy(),
                                  "lo90": 100 * (s.mean_rel_change - Z90 * se).to_numpy(), "hi90": 100 * (s.mean_rel_change + Z90 * se).to_numpy(),
                                  "n_events": s.n_events.to_numpy()})
    return frames


def window_mean(fr, lo=3, hi=7) -> float:
    return float(fr[(fr.day_offset >= lo) & (fr.day_offset <= hi)].pct.mean())


def fig2(d, ctx):
    es = d["10_event_study_summary"]
    v = event_frame(es, "ALL_EVENTS", "CUSTOMER_VERTICAL", [EXPOSED, PLACEBO])
    n_all = int(v[EXPOSED].n_events.max())
    n_hold = int(es[es.event_scope == "HOLDOUT_EVENTS"].n_events.max()) if (es.event_scope == "HOLDOUT_EVENTS").any() else 0
    a = pd.DataFrame({"day_offset": v[EXPOSED].day_offset, "crypto_customers_pct": v[EXPOSED].pct, "crypto_customers_lo90": v[EXPOSED].lo90,
                      "crypto_customers_hi90": v[EXPOSED].hi90, "general_b2b_pct": v[PLACEBO].pct, "general_b2b_lo90": v[PLACEBO].lo90,
                      "general_b2b_hi90": v[PLACEBO].hi90, "n_events": v[EXPOSED].n_events})
    m_ex, m_pl = window_mean(v[EXPOSED]), window_mean(v[PLACEBO])
    fig, axes = new_fig("Fig 2  ·  Recovery check: event study",
                        (f"Recovered: crypto spend averages {m_ex:+.1f}% on days 3 to 7 after a crash" if m_ex < 0
                         else f"Crypto spend averages {m_ex:+.1f}% on days 3 to 7 after a crash"),
                        f"Average change in daily spend against the 14 days before {n_all} Bitcoin crash days, with 90% bands. The response is planted in the "
                        "synthetic ledger, so this is a recovery check, not a market finding.",
                        src_note(ctx["demo"], ctx["btc_origin"], "Crash day: BTC daily log return of -6% or worse, at least 14 days apart. Windows overlap the realised BTC path."),
                        ctx["demo"], legend_items=[("line", INDIGO, "Crypto customers (exposed)"), ("line", SLATE, "General B2B (placebo)"),
                                                   ("dash", INK2, "Crash day (day 0)")],
                        ncols=2, width_ratios=[2.0, 1.15])
    ax, side = axes
    style(ax)
    ax.axvspan(3, 7, color=INDIGO, alpha=0.11 if GLOW > 0 else 0.08, linewidth=0, zorder=1)
    for fr, col in ((v[PLACEBO], SLATE), (v[EXPOSED], INDIGO)):
        line(ax, fr.day_offset.to_numpy(), fr.pct.to_numpy(), col, lo=fr.lo90.to_numpy(), hi=fr.hi90.to_numpy())
    ax.axvline(0, color=INK2, linewidth=1.5, linestyle=DASH, zorder=2.5)
    lo = float(min(v[EXPOSED].lo90.min(), v[PLACEBO].lo90.min()))
    hi = float(max(v[EXPOSED].hi90.max(), v[PLACEBO].hi90.max()))
    ax.set_ylim(lo - 0.05 * (hi - lo), hi + 0.12 * (hi - lo))
    ax.text(5, ax.get_ylim()[1] - 0.02 * (hi - lo), "days 3 to 7", fontsize=T_NOTE, color=INK2, ha="center", va="top")
    x0, x1 = int(v[EXPOSED].day_offset.min()), int(v[EXPOSED].day_offset.max())
    ax.set_xlim(x0 - 0.3, x1 + 0.3)
    ax.set_xticks(range(x0, x1 + 1, 7))
    axis_labels(ax, "Days from the crash day", "Change in daily spend (%)")
    side.axis("off")
    side.set_xlim(0, 1)
    side.set_ylim(0, 1)
    tile(side, 0.0, 0.665, 1.0, 0.31, INDIGO, f"{m_ex:+.1f}%", f"Crypto customers, average\nof days 3 to 7 ({n_all} crashes)")
    tile(side, 0.0, 0.325, 1.0, 0.31, SLATE, f"{m_pl:+.1f}%", "General B2B (placebo), same\nwindow: " + ("it barely moves" if abs(m_pl) < 1.0 else "it moves too"))
    side.text(0.02, 0.27, _wrap(f"Cohort-level crash studies are too thin to read: only {n_hold} crash days fall in the out-of-sample period. "
                                "Cohort evidence is Fig 3.", 33), fontsize=T_NOTE, color=INK2, va="top", ha="left", linespacing=1.45)
    return fig, {"fig2_event_study.csv": a}


# ----------------------------------------------------------------------------
# FIGURE 3: BEHAVIORAL COHORTS, RESPONSE AND COVERAGE
# ----------------------------------------------------------------------------
def hbar(ax, labels, values, colors, fmt, err=None, hatched=(), headroom=1.2):
    y = np.arange(len(labels))
    errs = err if err is not None else [0.0] * len(values)
    top = max(v + e for v, e in zip(values, errs))
    ax.set_xlim(0, top * headroom)
    ax.set_ylim(len(labels) - 0.5, -0.5)
    for i, (v, c) in enumerate(zip(values, colors)):
        rbar(ax, 0, v, i, 0.52, c, hatched=i in hatched)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=T_CAT, color=INK, linespacing=1.35)
    pad = 0.025 * max(top, 1e-9)
    for i, (v, e) in enumerate(zip(values, errs)):
        ax.text(v + e + pad, i, fmt(v, i), va="center", ha="left", fontsize=T_CAT, fontweight="bold", color=INK)
    if err is not None:
        ax.errorbar(values, y, xerr=err, fmt="none", ecolor=INK2, elinewidth=1.2, capsize=3, zorder=4)


def fig3(d, ctx):
    co = d["09_cohort_holdout_response"].set_index("cohort").reindex(COHORT_ORDER)
    ex = d["13_revenue_exposure"]
    ex = ex[ex.group_type == "BEHAVIORAL_COHORT"].set_index("group_name")
    exo = ex.reindex(COHORT_ORDER)
    a = pd.DataFrame({"cohort": [COHORT_NAME[c] for c in COHORT_ORDER], "holdout_days": co.n_days.to_numpy(), "mean_accounts_per_day": co.mean_accounts.to_numpy(),
                      "long_run_effect": co.long_run_sum.to_numpy(), "se": co.long_run_sum_se.to_numpy(),
                      "lo90": (co.long_run_sum - Z90 * co.long_run_sum_se).to_numpy(), "hi90": (co.long_run_sum + Z90 * co.long_run_sum_se).to_numpy()})
    b = pd.DataFrame({"cohort": [COHORT_NAME[c] for c in COHORT_ORDER], "accounts_billed": exo.accounts_billed.to_numpy(),
                      "trailing_revenue_usd": exo.trailing_revenue_usd.to_numpy(), "revenue_share_pct": 100 * exo.revenue_share.to_numpy()})
    resp_share = 100 * float(exo.loc[["HIGH_SENSITIVITY", "MODERATE_SENSITIVITY"], "revenue_share"].sum())
    unscored_share = 100 * float(exo.loc["INSUFFICIENT_HISTORY", "revenue_share"])
    other_share = 100 * float(ex.loc[[i for i in ex.index if i not in COHORT_ORDER], "revenue_share"].sum()) if len(ex.index.difference(COHORT_ORDER)) else 0.0
    fig, axes = new_fig("Fig 3  ·  Behavioral cohorts",
                        f"Only {resp_share:.0f}% of revenue sits in cohorts scored as responsive; {unscored_share:.0f}% could not be scored",
                        "Left: long-run response on out-of-sample days (90% whiskers) and the accounts per day behind it. Right: share of trailing 90-day revenue. "
                        "Accounts that joined after the scoring cut-off cannot be scored.",
                        src_note(ctx["demo"], ctx["btc_origin"], "Insufficient-history accounts mix exposed and other customers."
                                 + (f" Not drawn: inverse responders ({other_share:.1f}% of revenue)." if other_share >= 0.05 else "")),
                        ctx["demo"], legend_items=[("bar", INDIGO_HI, "High sensitivity"), ("bar", INDIGO_LO, "Moderate sensitivity"),
                                                   ("bar", SLATE, "No detectable response"), ("hatch", SLATE, "Not scored")],
                        ncols=2, left=0.255, top=0.640)
    colors = [COHORT_COLOR[c] for c in COHORT_ORDER]
    labels = [f"{COHORT_NAME[c]}\n~{m:.0f} accounts per day" for c, m in zip(COHORT_ORDER, co.mean_accounts.to_numpy())]
    for ax in axes:
        style(ax, grid_axis="x", zero_line=False)
        ax.axvline(0, color=BASELINE, linewidth=1.0, zorder=1)
    hbar(axes[0], labels, a.long_run_effect.to_numpy(), colors, lambda v, i: f"{v:.2f}", err=(Z90 * co.long_run_sum_se).to_numpy(), hatched=(3,))
    axis_labels(axes[0], "Long-run response (log spend per unit log return)", size=T_LABEL - 0.4)
    accounts = exo.accounts_billed.to_numpy()
    hbar(axes[1], labels, b.revenue_share_pct.to_numpy(), colors, lambda v, i: f"{v:.0f}%  ·  {int(accounts[i])} accounts", hatched=(3,), headroom=2.05)
    axis_labels(axes[1], "Share of trailing revenue (%)")
    axes[1].set_xticks(range(0, int(np.ceil(b.revenue_share_pct.max() / 20.0) * 20) + 1, 20))
    axes[1].set_yticklabels([])
    axes[0].set_title("Response on holdout days", fontsize=T_CAT + 0.5, fontweight="bold", color=INK, loc="left", pad=10)
    axes[1].set_title("Revenue coverage and billing accounts", fontsize=T_CAT + 0.5, fontweight="bold", color=INK, loc="left", pad=10)
    fig.subplots_adjust(wspace=0.10)
    return fig, {"fig3a_cohort_response.csv": a, "fig3b_cohort_revenue_coverage.csv": b}


# ----------------------------------------------------------------------------
# FIGURE 4: HOW MUCH BTC CAN THE RESERVE HOLD
# ----------------------------------------------------------------------------
def fig4(d, ctx):
    cv = d["26_allocation_curve"]
    rb = d["25_robustness"]
    tol = ctx["m4"]["settings"]["added_breach_tolerance"] * 100
    p = rb[(rb.channel_form == "ASSUMED_PERSISTENT") & (rb.channel_strength == "GAMMA_0.25")].sort_values("allocation")
    out = pd.DataFrame({"allocation_pct": 100 * cv.allocation, "added_breach_all_windows_pct": 100 * cv.breach_added_share_all,
                        "added_breach_bear_windows_pct": 100 * cv.breach_added_share_bear, "any_breach_all_windows_pct": 100 * cv.breach_share_all,
                        "tolerance_pct": tol})
    out["assumed_persistent_channel_added_breach_pct"] = out.allocation_pct.map(dict(zip((100 * p.allocation).round(4), 100 * p.breach_added_share_all)))
    ok = cv[cv.within_tolerance]
    limit = float(ok.allocation.max()) * 100 if len(ok) else float("nan")
    zero_ok = cv[cv.breach_added_share_all <= 1e-12]
    zero_limit = float(zero_ok.allocation.max()) * 100 if len(zero_ok) else float("nan")
    title = (f"In this model: no added breach up to {zero_limit:.0f}% Bitcoin, tolerable up to {limit:.0f}%"
             if not (np.isnan(limit) or np.isnan(zero_limit)) else "How much Bitcoin can the reserve hold before runway breaks?")
    fig, ax = new_fig("Fig 4  ·  Model output: allocation limit", title,
                      f"Share of replayed 12-month Bitcoin windows where the allocation ADDS a breach (runway under {RUNWAY_FLOOR} months or reserve gone). "
                      "Cost, starting runway and floor are assumptions: read the shape, not the exact limit.",
                      src_note(ctx["demo"], ctx["btc_origin"], "The dotted series is an ASSUMED alternative, not an estimate.", "04_runway_stress_test.py"),
                      ctx["demo"], legend_items=[("line", INK, "All windows"), ("line", CORAL, "Bear windows (12-month BTC return of -25% or worse)"),
                                                 ("dotted", TEAL, "Assumed persistent channel")])
    style(ax)
    x = out.allocation_pct.to_numpy()
    ymax = float(max(out.added_breach_bear_windows_pct.max(), out.added_breach_all_windows_pct.max(), tol * 1.5)) * 1.22
    ax.set_xlim(-0.8, x.max() + 1.0)
    ax.set_ylim(0, ymax)
    ax.axhspan(0, tol, color=INK, alpha=0.06, linewidth=0, zorder=1)
    ax.axhline(tol, color=INK2, linewidth=1.5, linestyle=DASH, zorder=2.5)
    ax.text(0.8, tol + 0.012 * ymax, f"{tol:.0f}% tolerance", fontsize=T_NOTE, color=INK2, ha="left", va="bottom", fontweight="bold")
    line(ax, x, out.added_breach_bear_windows_pct.to_numpy(), CORAL)
    line(ax, x, out.added_breach_all_windows_pct.to_numpy(), INK)
    pp = out.dropna(subset=["assumed_persistent_channel_added_breach_pct"])
    ax.plot(pp.allocation_pct, pp.assumed_persistent_channel_added_breach_pct, color=TEAL, linewidth=2.4, linestyle=(0, (1, 2)), marker="o", markersize=8,
            markeredgecolor=SURFACE, markeredgewidth=2, zorder=3, solid_capstyle="round", dash_capstyle="round")
    for lim, text, ypos, side in ((zero_limit, f"No added breach up to {zero_limit:.0f}%", 0.93, "left"), (limit, f"Within tolerance up to {limit:.0f}%", 0.79, "right")):
        if np.isnan(lim):
            continue
        yl = float(out.loc[out.allocation_pct.round(4) == round(lim, 4), "added_breach_all_windows_pct"].iloc[0])
        ax.plot([lim, lim], [yl, ymax * ypos], color=INK2, linewidth=1.0, zorder=2.4)
        dot(ax, lim, yl, INK)
        pill(ax, lim + (0.6 if side == "left" else -0.6), ymax * ypos, text, ha=side, weight="bold")
    ax.text(0.012, 0.60, _wrap(f"Only about {ctx['indep']:.0f} independent\n12-month periods stand\nbehind these limits.", 26), transform=ax.transAxes, fontsize=T_NOTE,
            color=INK2, va="top", ha="left", linespacing=1.45,
            bbox={"boxstyle": "round,pad=0.5,rounding_size=0.7", "fc": TILE, "ec": TILE_EDGE, "lw": 0.9})
    axis_labels(ax, "Share of reserve held in Bitcoin (%)", "Windows with an added breach (%)")
    ax.set_xticks(range(0, int(x.max()) + 1, 10))
    return fig, {"fig4_allocation_curve.csv": out}


# ----------------------------------------------------------------------------
# FIGURE 5: WHERE THE RUNWAY LOSS COMES FROM
# ----------------------------------------------------------------------------
def fig5(d, ctx):
    sm = d["22_scenario_summary"]
    sm = sm[sm.regime.isin(["BEAR", "SIDEWAYS", "BULL"])]
    out = pd.DataFrame({"regime": sm.regime.to_numpy(), "allocation_pct": 100 * sm.allocation.to_numpy(), "n_windows": sm.n_windows.to_numpy(),
                        "treasury_effect_months": sm.median_runway_effect_treasury.to_numpy(), "revenue_effect_months": sm.median_runway_effect_revenue.to_numpy(),
                        "interaction_months": sm.median_runway_effect_interaction.to_numpy()})
    sub = out[out.allocation_pct.round(4) == 25.0].copy()
    sub["regime"] = pd.Categorical(sub.regime, ["BEAR", "SIDEWAYS", "BULL"], ordered=True)
    sub = sub.sort_values("regime")
    inter = float(sub.interaction_months.abs().max())
    tv, rv = sub.treasury_effect_months.to_numpy(), sub.revenue_effect_months.to_numpy()
    dominant = bool(np.all(np.abs(tv) > np.abs(rv)))
    ratio = np.abs(tv) / np.maximum(np.abs(rv), 1e-9)
    narrow = ""
    if dominant and ratio.min() < 3:
        k = int(np.argmin(ratio))
        narrow = f" In {str(sub.regime.astype(str).iloc[k]).lower()} markets the gap is narrow ({tv[k]:+.2f} against {rv[k]:+.2f})."
    title = "Bitcoin in the reserve moves runway more than lost revenue" if dominant else "Where the runway effect comes from: reserve or revenue"
    fig, ax = new_fig("Fig 5  ·  Model output: runway attribution", title,
                      "Median effect on month-12 runway of holding 25% of the reserve in Bitcoin, by source and market type." + narrow
                      + f" Interaction (max {inter:.2f} months) is not drawn.",
                      src_note(ctx["demo"], ctx["btc_origin"], "If customers followed the price level instead of recent returns, the revenue bars would be larger (Fig 4).", "04_runway_stress_test.py"),
                      ctx["demo"], legend_items=[("bar", AMBER, "Reserve held in Bitcoin"), ("bar", TEAL, "Crypto-customer revenue")], left=0.19)
    style(ax, grid_axis="x", zero_line=False)
    ax.axvline(0, color=BASELINE, linewidth=1.1, zorder=1)
    y = np.arange(len(sub))
    h, gap = 0.30, 0.02
    lo, hi = min(tv.min(), rv.min(), 0), max(tv.max(), rv.max(), 0)
    span = hi - lo
    ax.set_xlim(lo - 0.12 * span, hi + 0.12 * span)
    ax.set_ylim(len(sub) - 0.5, -0.5)
    for i, (t, r) in enumerate(zip(tv, rv)):
        rbar(ax, 0, t, i - h / 2 - gap, h, AMBER)
        rbar(ax, 0, r, i + h / 2 + gap, h, TEAL)
        for yy, v in ((i - h / 2 - gap, t), (i + h / 2 + gap, r)):
            ax.text(v + (0.012 * span if v >= 0 else -0.012 * span), yy, f"{v:+.2f}", va="center", ha="left" if v >= 0 else "right", fontsize=T_CAT,
                    fontweight="bold", color=INK, zorder=5)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{r.capitalize()} markets\n{int(n)} windows" for r, n in zip(sub.regime.astype(str), sub.n_windows)], fontsize=T_CAT, color=INK, linespacing=1.5)
    axis_labels(ax, "Median effect on month-12 runway (months)")
    return fig, {"fig5_runway_loss_sources.csv": out, "fig5_runway_loss_sources_25pct.csv": sub.assign(regime=sub.regime.astype(str))}


# ----------------------------------------------------------------------------
# FIGURE 6: THE FIVE WORST SEPARATE 12-MONTH WINDOWS
# ----------------------------------------------------------------------------
def fig6(d, ctx):
    wm = d["23_worst_windows_monthly"].copy()
    wm["allocation_pct"] = 100 * wm.allocation
    wm["window_label"] = "Window " + wm.window_rank.astype(str) + ": starts " + wm.start_date + ", BTC " + (100 * wm.btc_window_return).round(0).astype(int).astype(str) + "%"
    long = wm[["window_rank", "window_label", "start_date", "btc_window_return", "allocation_pct", "month", "runway_months", "reserve_usd", "btc_price_rel"]]
    w1 = long[long.window_rank == 1].pivot(index="month", columns="allocation_pct", values="runway_months")
    w1.columns = [f"runway_months_alloc_{int(c)}pct" for c in w1.columns]
    w1 = w1.reset_index()
    allocs = sorted(long.allocation_pct.unique())
    a_max = max(allocs)
    mins = long[long.allocation_pct == a_max].groupby("window_rank").runway_months.min()
    worst_rank = int(mins.idxmin())
    worst_val = float(mins.min())
    base_val = float(long[(long.allocation_pct == 0) & (long.window_rank == worst_rank)].runway_months.min())
    n_below = int((mins < RUNWAY_FLOOR).sum())
    fig, axes = new_fig("Fig 6  ·  Model output: stress windows",
                        f"At {a_max:.0f}% in Bitcoin, {n_below} of the 5 worst Bitcoin years breach the {RUNWAY_FLOOR}-month floor"
                        if n_below else f"At {a_max:.0f}% in Bitcoin, none of the 5 worst Bitcoin years breaches the {RUNWAY_FLOOR}-month floor",
                        "Runway at each month-end by share of reserve in Bitcoin. Each panel replays one real 12-month window (the five worst that do not overlap) "
                        f"for an illustrative company. The dot marks the lowest point at {a_max:.0f}%.",
                        src_note(ctx["demo"], ctx["btc_origin"], f"Operating cost ({ctx['m4']['settings']['opex_multiple']:g}x revenue), starting runway "
                                 f"({ctx['m4']['settings']['start_runway_months']:g} months) and the floor are ILLUSTRATIVE ASSUMPTIONS.", "04_runway_stress_test.py"),
                        ctx["demo"], nrows=2, ncols=3, sharex=True, sharey=True, top=0.640, bottom=0.185, free=(5,),
                        legend_items=[("line", SLATE, "No Bitcoin")] + [("line", AMBER_RAMP[round(a / 100, 2)], f"{a:.0f}% in Bitcoin" if a == 5 else f"{a:.0f}%")
                                                                  for a in allocs if a > 0] + [("dash", CORAL, f"{RUNWAY_FLOOR}-month floor")])
    fig.subplots_adjust(wspace=0.14, hspace=0.76, left=0.075)
    flat = axes.ravel()
    ymax = float(long.runway_months.max()) * 1.06
    for i in range(5):
        ax = flat[i]
        style(ax, zero_line=False)
        sub = long[long.window_rank == i + 1]
        ax.axhline(RUNWAY_FLOOR, color=CORAL, linewidth=1.6, linestyle=DASH, zorder=2.5)
        for a in allocs:
            s = sub[sub.allocation_pct == a].sort_values("month")
            col = SLATE if a == 0 else AMBER_RAMP[round(a / 100, 2)]
            ax.plot(s.month, s.runway_months, color=col, linewidth=2.6 if a == a_max else 1.8, solid_capstyle="round", zorder=3 + (a == a_max))
        top_line = sub[sub.allocation_pct == a_max].sort_values("month")
        k = top_line.runway_months.idxmin()
        low_v = float(top_line.loc[k, "runway_months"])
        dot(ax, top_line.loc[k, "month"], low_v, CORAL if low_v < RUNWAY_FLOOR else AMBER_RAMP[round(a_max / 100, 2)], size=8.5)
        first = sub.iloc[0]
        ax.text(0, 1.20, f"Window {i + 1}  ·  from {first.start_date}", transform=ax.transAxes, fontsize=T_CAT, fontweight="bold", color=INK, ha="left", va="bottom")
        ax.text(0, 1.04, f"Bitcoin {100 * first.btc_window_return:+.0f}%  ·  low {low_v:.1f} months", transform=ax.transAxes, fontsize=T_NOTE, color=INK2, ha="left", va="bottom")
        ax.set_ylim(0, ymax)
        ax.set_xticks([0, 3, 6, 9, 12])
        if i % 3 == 0:
            axis_labels(ax, y="Runway (months)", size=T_NOTE)
        if i >= 2:
            ax.set_xlabel("Month", fontsize=T_NOTE, color=INK2, labelpad=5)
        ax.tick_params(labelbottom=(i >= 2))
    lax = flat[5]
    lax.axis("off")
    lax.set_xlim(0, 1)
    lax.set_ylim(0, 1)
    tile(lax, 0.0, 0.04, 1.0, 0.92, CORAL if worst_val < RUNWAY_FLOOR else AMBER, f"{worst_val:.1f} months",
         f"Window {worst_rank} at {a_max:.0f}% in Bitcoin.\nWith no Bitcoin: {base_val:.1f} months.", big_size=22)
    # One row per window and month, one column per allocation, plus the floor: the file the interactive chart uses
    grid = long.assign(col=long.allocation_pct.map(lambda a: f"runway_months_alloc_{int(a)}pct")).pivot_table(
        index=["window_rank", "window_label", "month"], columns="col", values="runway_months").reset_index()
    grid.columns.name = None
    grid = grid[["window_label", "month"] + [f"runway_months_alloc_{int(a)}pct" for a in allocs]].copy()
    grid["runway_floor_months"] = RUNWAY_FLOOR
    return fig, {"fig6_worst_windows_long.csv": long, "fig6_worst_window_1_wide.csv": w1, "fig6_worst_windows_by_window.csv": grid}


# ----------------------------------------------------------------------------
# MAIN
# ----------------------------------------------------------------------------
def main() -> None:
    p = argparse.ArgumentParser(description="Build Flourish CSVs and static PNG figures from the result files.")
    p.add_argument("--demo", action="store_true", help="Use the demo results (synthetic BTC). Writes to a git-ignored folder.")
    p.add_argument("--theme", choices=["dark", "light", "both"], default="dark", help="dark = default look, light = optional paper look, both = draw both.")
    args = p.parse_args()
    d, m3, m4, res = load_results(args.demo)
    base = (res / "visuals") if args.demo else (REPO_ROOT / "visuals")
    flourish_dir = base / "flourish"
    if args.demo:
        print("*** DEMO MODE: BTC is synthetic. These figures must never be published. ***")
    ctx = {"demo": args.demo, "btc_origin": str(m3.get("btc_origin")), "m4": m4,
           "indep": float(pd.read_csv(res / "20_runway_inputs.csv").set_index("input").loc["independent_windows_approx", "value"])}
    builders = [("fig1_spend_response_to_btc.png", fig1), ("fig2_event_study.png", fig2), ("fig3_cohorts.png", fig3),
                ("fig4_allocation_limit.png", fig4), ("fig5_runway_loss_sources.png", fig5), ("fig6_worst_windows.png", fig6)]
    themes = ["dark", "light"] if args.theme == "both" else [args.theme]
    written, csv_done = [], False
    for theme in themes:
        apply_theme(theme)
        fig_dir = base / THEMES[theme]["FOLDER"]
        for png, build in builders:
            fig, csvs = build(d, ctx)
            save_png(fig, fig_dir / png)
            written.append(f"{THEMES[theme]['FOLDER']}/{png}")
            if not csv_done:
                for name, df in csvs.items():
                    save_csv(df, flourish_dir / name)
                    written.append(f"flourish/{name}")
        csv_done = True
    print(f"Wrote {len(written)} files to {base.relative_to(REPO_ROOT).as_posix()}/:")
    for n in written:
        print("  " + n)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
