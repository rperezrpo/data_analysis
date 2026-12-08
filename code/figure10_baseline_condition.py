import argparse
import re
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from plot_shared_config import (
    CAPACITIES, INK, MUTED, OUT_DIR, RUBRIC_V5_NAMES, STAGES, TIME, VERTICAL_SHEET, evaluator_columns,
    latest_summary,
)

HUMAN = re.compile(r"H\d+")
TITLE = "Figure 10. Distribution of appropriation levels of participants before and after the workshops"
CAPTION = "Median and quartiles of the pre- and post-workshop levels by capacity, as rated by the human evaluators"
LEGEND_TITLE = "Moment of assessment"
OFFSET = 0.19
WIDTH = 0.28
WIDTH_CM, HEADER_CM, PLOT_CM, BOTTOM_CM = 16, 0.15, 3.5, 1.35
LEFT = 0.13
MARGIN_CM = 0.05
CM = 1 / 2.54
FONT, SMALL, TITLE_FONT = 6.5, 5.5, 8


def load(path: Path) -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_excel(path, sheet_name=VERTICAL_SHEET)
    df = df[df["momento"].isin(STAGES) & df["capacidad"].isin(CAPACITIES)]
    humans = [c for c in evaluator_columns(df) if HUMAN.fullmatch(c) and df[c].notna().any()]
    if not humans:
        raise SystemExit(f"{path.name}: no human evaluator has rated an interview")
    long = df.melt(id_vars=["capacidad", "momento", "transcripcion"], value_vars=humans, var_name="evaluator",
                   value_name="level").dropna(subset=["level"])
    off_scale = sorted(set(long["level"]) - set(range(1, 6)))
    if off_scale:
        raise ValueError(f"{path.name}: levels {off_scale} are outside the rubric's 1-5 scale")
    return long, humans


def draw_boxes(ax: plt.Axes, data: list, positions: list[float], color: str) -> None:
    bp = ax.boxplot(
        data, positions=positions, widths=WIDTH, patch_artist=True, whis=1.5, zorder=3, manage_ticks=False,
        boxprops=dict(facecolor=color, edgecolor=color, linewidth=0.8),
        medianprops=dict(color=INK, linewidth=1.4, solid_capstyle="butt", zorder=5),
        whiskerprops=dict(color=MUTED, linewidth=0.7), capprops=dict(color=MUTED, linewidth=0.7),
        flierprops=dict(marker="o", markersize=2.5, markerfacecolor=color,
                        markeredgecolor="white", markeredgewidth=0.4),
    )
    for values, med in zip(data, bp["medians"]):
        x0, x1 = med.get_xdata()[:2]
        med.set_xdata([x0 - 0.03, x1 + 0.03])
        q1, q3 = pd.Series(values).quantile([0.25, 0.75])
        if q1 == q3:
            med.set(color=color, linewidth=3)


def plot(df: pd.DataFrame, humans: list[str], summary: Path) -> None:
    caps = list(CAPACITIES)
    height_cm = HEADER_CM + PLOT_CM + BOTTOM_CM

    fig, ax = plt.subplots(figsize=(WIDTH_CM * CM, height_cm * CM), facecolor="white")
    ax.set_facecolor("white")
    for stage, shift in zip(STAGES, (-OFFSET, OFFSET)):
        data = [df.query("capacidad == @cap and momento == @stage")["level"].values for cap in caps]
        draw_boxes(ax, data, [i + shift for i in range(len(caps))], TIME[stage][1])
    ax.set_xticks(range(len(caps)), list(CAPACITIES.values()))
    ax.set_xlim(-0.6, len(caps) - 0.4)
    ax.set_ylim(0.5, 5.5)
    ax.set_yticks(range(1, 6), [RUBRIC_V5_NAMES[lv - 1] for lv in range(1, 6)])
    ax.yaxis.grid(True, zorder=0, linewidth=0.5)
    ax.tick_params(axis="x", labelsize=FONT, labelcolor=INK, pad=2)
    ax.tick_params(axis="y", labelsize=FONT, pad=2)

    fig.subplots_adjust(left=LEFT, top=1 - HEADER_CM / height_cm, bottom=BOTTOM_CM / height_cm)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    left = min(t.get_window_extent(renderer).x0 for t in ax.get_yticklabels())
    x = MARGIN_CM / WIDTH_CM
    fig.subplots_adjust(left=LEFT - fig.transFigure.inverted().transform((left, 0))[0] + x, right=1 - x)
    fig.legend(
        [plt.Rectangle((0, 0), 1, 1, color=TIME[s][1]) for s in STAGES], [TIME[s][0] for s in STAGES],
        title=LEGEND_TITLE, title_fontsize=SMALL, alignment="left",
        ncol=len(STAGES), bbox_to_anchor=(x, 0.06 / height_cm), loc="lower left", fontsize=SMALL,
        handlelength=1.0, handleheight=0.8, handletextpad=0.5, columnspacing=0.9, borderaxespad=0, borderpad=0,
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"figure10_baseline_condition_{summary.name.split('_', 1)[0]}.png"
    fig.savefig(out, facecolor="white")
    plt.close(fig)

    print(f"human evaluators {', '.join(humans)}: Q1/median/Q3 (n), pre | post")
    for cap in caps:
        cells = []
        for stage in STAGES:
            s = df.query("capacidad == @cap and momento == @stage")["level"].describe()
            cells.append(f"{s['25%']:.2f}/{s['50%']:.1f}/{s['75%']:.2f} ({int(s['count'])})")
        print(f"{cap:24s} {' | '.join(cells)}")
    print(f"\n{TITLE}\n{CAPTION}")
    print("->", out.relative_to(OUT_DIR.parent.parent).as_posix(), f"({WIDTH_CM} x {height_cm:g} cm)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Figure 10: baseline and posterior condition.')
    parser.add_argument("--date", help="YYYYMMDD of the ratings summary to draw (default: the newest)")
    args = parser.parse_args()
    summary = latest_summary(args.date)
    plot(*load(summary), summary)
