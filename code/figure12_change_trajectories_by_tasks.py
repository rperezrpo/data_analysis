import argparse
import re
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon

from plot_shared_config import (
    CAPACITIES, INK, MUTED, OUT_DIR, ROOT, RUBRIC_V5_NAMES, STAGES, VERTICAL_SHEET, evaluator_columns,
    latest_summary, TIME, GRID
)

HUMAN = re.compile(r"H\d+")
TASKS_FILE = ROOT / "data" / "raw" / "participants_summary_tasks.xlsx"
TASKS = {
    "participated_building": "Construction",
    "participated_planting": "Planting",
    "participated_logistics": "Logistics",
}
LINE_W = 0.5
DOT_AREA = 3
WEDGE_MAX = 10
WEDGE_CM, WEDGE_PAD_CM = 1.6, 0.15
WEDGE_LABELS = ("Fewer participants", "More participants")
LEGEND_TITLES = ("Participated in the task", "Line thickness and dot size, quantity of participants")

GROUPS = {"no": ("No", TIME["pre"][1]), "yes": ("Yes", TIME["post"][1])}

BLOCK_GAP = 0.6
WIDTH_CM, HEIGHT_CM, TOP_CM, BOTTOM_CM = 16, 11.6, 0.1, 2.0
GROUP_TITLE_CM = 0.75
ROW_TITLE_CM = 0.12
N_OFFSET_CM = -0.12
ROW_GAP = 0.2
LEGEND_GAP_CM = 0.5
LEFT = 0.13
MARGIN_CM = 0.05
CM = 1 / 2.54
FONT, SMALL, TICK, TITLE_FONT = 6.5, 5.5, 6.5, 8


def pid(x) -> str:
    return str(int(float(x))).zfill(3)


def load(path: Path) -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_excel(path, sheet_name=VERTICAL_SHEET, dtype={"participante": str})
    df = df[df["capacidad"].isin(CAPACITIES)]
    humans = [c for c in evaluator_columns(df) if HUMAN.fullmatch(c) and df[c].notna().any()]
    if not humans:
        raise SystemExit(f"{path.name}: no human evaluator has rated an interview")
    long = df.melt(id_vars=["capacidad", "participante", "momento"], value_vars=humans, var_name="evaluator",
                   value_name="level").dropna(subset=["level"])
    off_scale = sorted(set(long["level"]) - set(range(1, 6)))
    if off_scale:
        raise ValueError(f"{path.name}: levels {off_scale} are outside the rubric's 1-5 scale")
    mean = long.groupby(["capacidad", "participante", "momento"])["level"].mean()
    rounded = np.ceil(mean - 0.5).astype(int).rename("level").reset_index()
    pairs = (rounded.pivot(index=["capacidad", "participante"], columns="momento", values="level")
             .reindex(columns=list(STAGES)).dropna().astype(int).rename_axis(columns=None).reset_index())
    pairs["participante"] = pairs["participante"].map(pid)

    tasks = pd.read_excel(TASKS_FILE)
    tasks["participante"] = tasks["ID"].map(pid)
    tasks = tasks[["participante", *TASKS]]
    for col in TASKS:
        tasks[col] = tasks[col].astype(str).str.strip().str.lower()
        unknown = sorted(set(tasks[col]) - set(GROUPS))
        if unknown:
            raise ValueError(f"{TASKS_FILE.name}, {col}: values {unknown} are not yes/no")
    only_one = sorted(set(pairs["participante"]) ^ set(tasks["participante"]))
    if only_one:
        print(f"Warning: participants in only one of the two files (left out): {only_one}")
    return pairs.merge(tasks, on="participante", how="inner"), humans


def output_path(summary: Path) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUT_DIR / f"figure12_change_trajectories_by_tasks_{summary.name.split('_', 1)[0]}.png"


def draw_panel(ax: plt.Axes, pairs: pd.DataFrame, color: str) -> None:
    paths = pairs.groupby(["pre", "post"]).size()
    for (pre, post), n in paths.sort_values(ascending=False).items():
        ax.plot([0, 1], [pre, post], color=color, linewidth=LINE_W * n,
                solid_capstyle="round", alpha=0.9, zorder=3)
    for x, stage, ha, offset in zip((0, 1), STAGES, ("right", "left"), (-0.3, 0.3)):
        for level, n in pairs[stage].value_counts().items():
            ax.scatter(x, level, s=DOT_AREA * n, color=MUTED, edgecolor="white", linewidth=0.4, zorder=4)
            ax.text(x + offset, level, str(n), ha=ha, va="center", fontsize=SMALL, color=MUTED)


def plot(data: pd.DataFrame, humans: list[str], summary: Path) -> None:
    caps = list(CAPACITIES)
    groups = list(GROUPS)
    ratios = ([1] * len(caps) + [BLOCK_GAP]) * len(groups)
    fig = plt.figure(figsize=(WIDTH_CM * CM, HEIGHT_CM * CM), facecolor="white")
    grid = fig.add_gridspec(len(TASKS), len(ratios) - 1, width_ratios=ratios[:-1], wspace=0, hspace=ROW_GAP)
    step = len(caps) + 1
    axes = np.empty((len(TASKS), len(groups) * len(caps)), dtype=object)
    for r, task in enumerate(TASKS):
        for g, group in enumerate(groups):
            for c, cap in enumerate(caps):
                ax = fig.add_subplot(grid[r, g * step + c], sharey=axes[0, 0])
                axes[r, g * len(caps) + c] = ax
                ax.set_facecolor("white")
                label, color = GROUPS[group]
                subset = data[(data["capacidad"] == cap) & (data[task] == group)]
                draw_panel(ax, subset, color)
                ax.set_xlim(-1.0, 2.0)
                ax.set_xticks([])
                ax.yaxis.grid(True, zorder=0, linewidth=0.5)
                ax.tick_params(axis="y", labelsize=TICK, pad=2)
                if c or g:
                    ax.tick_params(axis="y", labelleft=False)
    axes[0, 0].set_ylim(0.5, 5.5)
    axes[0, 0].set_yticks(range(1, 6), [RUBRIC_V5_NAMES[lv - 1] for lv in range(1, 6)])

    fig.subplots_adjust(left=LEFT, top=1 - (TOP_CM + GROUP_TITLE_CM) / HEIGHT_CM, bottom=BOTTOM_CM / HEIGHT_CM)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    left = min(t.get_window_extent(renderer).x0 for t in axes[0, 0].get_yticklabels())
    x = MARGIN_CM / WIDTH_CM
    fig.subplots_adjust(left=LEFT - fig.transFigure.inverted().transform((left, 0))[0] + x, right=1 - x)
    for ax, cap in zip(axes[-1], caps * len(groups)):
        box = ax.get_position()
        fig.text((box.x0 + box.x1) / 2, box.y0 - 0.05 / HEIGHT_CM, CAPACITIES[cap], ha="center", va="top",
                 rotation=90, multialignment="right", fontsize=FONT, color=INK, linespacing=1.1)

    people = data.drop_duplicates("participante")
    for r, (row, (task, name)) in enumerate(zip(axes, TASKS.items())):
        counts = people[task].value_counts()
        y = row[0].get_position().y1 + ROW_TITLE_CM / HEIGHT_CM
        title = fig.text(x, y, name, ha="left", va="bottom", fontsize=FONT, fontweight="bold", color=INK)
        if r:
            box = fig.transFigure.inverted().transform(title.get_window_extent(renderer))
            y_line = (box[0, 1] + box[1, 1]) / 2
            fig.add_artist(Line2D([row[0].get_position().x0, row[-1].get_position().x1], [y_line, y_line],
                                  transform=fig.transFigure, color=MUTED, linewidth=0.4, linestyle=(0, (4, 4))))
        for g, (group, (label, color)) in enumerate(GROUPS.items()):
            first, last = row[g * len(caps)].get_position(), row[(g + 1) * len(caps) - 1].get_position()
            centre = (first.x0 + last.x1) / 2
            fig.text(centre, row[0].get_position().y1 + N_OFFSET_CM / HEIGHT_CM, f"n = {counts.get(group, 0)}",
                     ha="center", va="bottom", fontsize=SMALL, color=color)
            if r == 0:
                fig.text(centre, y + 0.35 / HEIGHT_CM, label, ha="center", va="bottom", fontsize=TITLE_FONT,
                         color=color, fontweight="bold")

    style = dict(loc="lower left", fontsize=SMALL, title_fontsize=SMALL, alignment="left", handlelength=1.4,
                 handletextpad=0.6, columnspacing=0.9, borderaxespad=0, borderpad=0)
    kinds = fig.legend(
        [Line2D([], [], color=color, linewidth=2.5, solid_capstyle="round") for _, color in GROUPS.values()],
        [label for label, _ in GROUPS.values()],
        title=LEGEND_TITLES[0], bbox_to_anchor=(x, 0.06 / HEIGHT_CM), ncol=len(GROUPS), **style,
    )
    fig.canvas.draw()
    kinds.get_title().set_color(INK)
    to_fig = fig.transFigure.inverted()
    x_next = to_fig.transform((kinds.get_window_extent(renderer).x1, 0))[0] + LEGEND_GAP_CM / WIDTH_CM
    title_box = to_fig.transform(kinds.get_title().get_window_extent(renderer))
    row_box = to_fig.transform(kinds.get_texts()[0].get_window_extent(renderer))
    y_row = (row_box[0, 1] + row_box[1, 1]) / 2
    fig.text(x_next, title_box[0, 1], LEGEND_TITLES[1], ha="left", va="bottom", fontsize=SMALL, color=INK)
    fewer = fig.text(x_next, y_row, WEDGE_LABELS[0], ha="left", va="center", fontsize=SMALL, color=MUTED)
    pad = WEDGE_PAD_CM / WIDTH_CM

    def dot(x_left: float, n: int) -> float:
        size = np.sqrt(DOT_AREA * n)
        radius = size / 2 / 72 / (WIDTH_CM * CM)
        fig.add_artist(Line2D([x_left + radius], [y_row], marker="o", markersize=size, color=MUTED,
                              markeredgecolor="white", markeredgewidth=0.4, transform=fig.transFigure))
        return x_left + 2 * radius

    x0 = dot(to_fig.transform(fewer.get_window_extent(renderer))[1, 0] + pad, 1) + pad
    x1 = x0 + WEDGE_CM / WIDTH_CM
    half = LINE_W * WEDGE_MAX / 72 / (HEIGHT_CM * CM) / 2
    fig.add_artist(Polygon([(x0, y_row), (x1, y_row + half), (x1, y_row - half)], closed=True,
                           transform=fig.transFigure, facecolor=MUTED, edgecolor="none"))
    x_more = dot(x1 + pad, WEDGE_MAX) + pad
    fig.text(x_more, y_row, WEDGE_LABELS[1], ha="left", va="center", fontsize=SMALL, color=MUTED)

    out = output_path(summary)
    fig.savefig(out, facecolor="white")
    plt.close(fig)

    print(f"rounded mean of human evaluators {', '.join(humans)}")
    for task, name in TASKS.items():
        change = data.assign(change=data["post"] - data["pre"])
        print(f"\n{name}: mean change (post - pre) per capacity, by participation")
        print(change.pivot_table(index=task, columns="capacidad", values="change", aggfunc="mean")
              .reindex(columns=caps).round(2).to_string())
    print("->", out.relative_to(OUT_DIR.parent.parent).as_posix(), f"({WIDTH_CM} x {HEIGHT_CM} cm)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Figure 12: averaged change trajectories by task performed during the workshops.')
    parser.add_argument("--date", help="YYYYMMDD of the ratings summary to draw (default: the newest)")
    args = parser.parse_args()
    summary = latest_summary(args.date)
    plot(*load(summary), summary)
