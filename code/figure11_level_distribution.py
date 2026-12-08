import argparse
import re
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from plot_shared_config import (
    CAPACITIES, INK, LEVELS, LEVELS_BELOW, MUTED, OUT_DIR, RUBRIC_OFFSET, RUBRIC_V5_NAMES, STAGES,
    VERTICAL_SHEET, evaluator_columns, label_ink, latest_summary,
)

HUMAN = re.compile(r"H\d+")
AVERAGE = "human_average"
TITLE = "Figure 11. Averaged appropriation levels of participants before and after the workshops"
CAPTION = ("Share of interviews at each level by capacity, human evaluators' average rounded (halves down); "
           "left bar pre, right bar post-workshop")
LEGEND_TITLE = "Appropriation level of the capacity"
STYLES = {lv: (RUBRIC_V5_NAMES[lv], color) for lv, (_, color) in LEVELS.items()}
BELOW = list(LEVELS_BELOW)
ABOVE = [lv for lv in sorted(LEVELS) if lv not in LEVELS_BELOW]
OFFSET = 0.19
WIDTH = 0.34
MIN_LABEL = 8
TICK_STEP = 20
WIDTH_CM, HEADER_CM, PLOT_CM, BOTTOM_CM = 16, 0.25, 4.5, 1.35
LEFT = 0.13
MARGIN_CM = 0.05
CM = 1 / 2.54
FONT, SMALL, TITLE_FONT = 6.5, 5.5, 8


def round_half_down(values: pd.Series) -> pd.Series:
    return np.ceil(values - 0.5).astype(int)


def load(path: Path) -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_excel(path, sheet_name=VERTICAL_SHEET)
    if AVERAGE not in df.columns:
        raise SystemExit(f"{path.name}: no '{AVERAGE}' column; rerun data_compile_ratings.py")
    df = df[df["capacidad"].isin(CAPACITIES) & df["momento"].isin(STAGES)]
    humans = [c for c in evaluator_columns(df) if HUMAN.fullmatch(c) and df[c].notna().any()]
    ratings = (df[["capacidad", "momento", AVERAGE]].rename(columns={AVERAGE: "average"})
               .dropna(subset=["average"]).reset_index(drop=True))
    if ratings.empty:
        raise SystemExit(f"{path.name}: no human evaluator has rated an interview")
    off_scale = sorted(set(ratings["average"][(ratings["average"] < 1) | (ratings["average"] > 5)]))
    if off_scale:
        raise ValueError(f"{path.name}: averages {off_scale} are outside the rubric's 1-5 scale")
    ratings["level"] = round_half_down(ratings["average"]) - RUBRIC_OFFSET
    return ratings, humans


def draw_bar(ax: plt.Axes, x: float, shares: pd.Series) -> None:
    for direction, levels in ((-1, BELOW), (1, ABOVE)):
        edge = 0.0
        for level in levels:
            share = float(shares.get(level, 0))
            if share == 0:
                continue
            color = STYLES[level][1]
            ax.bar(x, direction * share, WIDTH, bottom=edge, color=color, edgecolor="white", linewidth=0.6, zorder=3)
            if share >= MIN_LABEL:
                ax.text(x, edge + direction * share / 2, f"{int(share + 0.5)}%", ha="center", va="center",
                        fontsize=SMALL, color=label_ink(color), zorder=4)
            edge += direction * share


def plot(ratings: pd.DataFrame, humans: list[str], summary: Path) -> None:
    caps = list(CAPACITIES)
    counts = (ratings.groupby(["capacidad", "momento", "level"]).size().unstack("level", fill_value=0)
              .reindex(columns=sorted(LEVELS), fill_value=0))
    shares = counts.div(counts.sum(axis=1), axis=0) * 100
    height_cm = HEADER_CM + PLOT_CM + BOTTOM_CM

    fig, ax = plt.subplots(figsize=(WIDTH_CM * CM, height_cm * CM), facecolor="white")
    ax.set_facecolor("white")
    for i, cap in enumerate(caps):
        for stage, sign in zip(STAGES, (-1, 1)):
            if (cap, stage) in shares.index:
                draw_bar(ax, i + sign * OFFSET, shares.loc[(cap, stage)])

    ymax = TICK_STEP * -(-max(shares[ABOVE].sum(axis=1).max(), shares[BELOW].sum(axis=1).max()) // TICK_STEP)
    ax.set_ylim(-ymax, ymax)
    ticks = range(-int(ymax), int(ymax) + 1, TICK_STEP)
    ax.set_yticks(ticks, [f"{abs(t)}%" for t in ticks])
    ax.set_xticks(range(len(caps)), list(CAPACITIES.values()))
    ax.set_xlim(-0.6, len(caps) - 0.4)
    ax.yaxis.grid(True, zorder=0, linewidth=0.5)
    ax.axhline(0, color=MUTED, linewidth=0.7, zorder=5)
    ax.tick_params(axis="x", labelsize=FONT, labelcolor=INK, pad=2)
    ax.tick_params(axis="y", labelsize=FONT, pad=2)

    fig.subplots_adjust(left=LEFT, top=1 - HEADER_CM / height_cm, bottom=BOTTOM_CM / height_cm)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    left = min(t.get_window_extent(renderer).x0 for t in ax.get_yticklabels())
    x = MARGIN_CM / WIDTH_CM
    fig.subplots_adjust(left=LEFT - fig.transFigure.inverted().transform((left, 0))[0] + x, right=1 - x)

    fig.legend(
        [plt.Rectangle((0, 0), 1, 1, color=STYLES[lv][1]) for lv in sorted(LEVELS)],
        [STYLES[lv][0] for lv in sorted(LEVELS)],
        title=LEGEND_TITLE, ncol=len(LEVELS), bbox_to_anchor=(x, 0.06 / height_cm),
        loc="lower left", fontsize=SMALL, title_fontsize=SMALL, alignment="left", handlelength=1.0,
        handleheight=0.8, handletextpad=0.5, columnspacing=0.9, borderaxespad=0, borderpad=0,
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"figure11_level_distribution_{summary.name.split('_', 1)[0]}.png"
    fig.savefig(out, facecolor="white")
    plt.close(fig)

    print(f"average of human evaluators {', '.join(humans)}, rounded half down: interviews per capacity, moment and level")
    table = counts.rename(columns={lv: STYLES[lv][0] for lv in LEVELS})
    print(table.assign(total=table.sum(axis=1)).to_string())
    halves = ratings["average"].mod(1).eq(0.5)
    print(f"\nexact halves rounded down: {int(halves.sum())} of {len(ratings)} interview-capacity averages")
    print(f"\n{TITLE}\n{CAPTION}")
    print("->", out.relative_to(OUT_DIR.parent.parent).as_posix(), f"({WIDTH_CM} x {height_cm:g} cm)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Figure 11: level distribution. Pre- and post-workshop appropriation levels by capacity, averaged over the human evaluators.')
    parser.add_argument("--date", help="YYYYMMDD of the ratings summary to draw (default: the newest)")
    args = parser.parse_args()
    summary = latest_summary(args.date)
    plot(*load(summary), summary)
