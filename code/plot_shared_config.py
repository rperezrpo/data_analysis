import argparse
import re
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.colors import to_rgb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PROCESSED_DIR = ROOT / "data" / "processed"
TABLES_DIR = ROOT / "results" / "tables"
OUT_DIR = ROOT / "results" / "figures"
SOURCE_DIR = HERE / "source"
SEARCH_DIRS = (PROCESSED_DIR, TABLES_DIR, SOURCE_DIR, SOURCE_DIR / "overall", HERE)

SUMMARY_NAME = "ratings_summary.xlsx"
RELIABILITY_NAME = "reliability_results.xlsx"
DATE_PREFIX = re.compile(r"(\d{8})_(.+)")

VERTICAL_SHEET = "results_vertical"
RUBRIC_OFFSET = 1
EVALUATOR_COLUMN = re.compile(r"[HA]\d+|evaluador.*", re.IGNORECASE)
PANEL_COLUMN = "panel"


LEVELS = {
    0: ("Lacks", "#b0aea6"),
    1: ("Weak", "#CC79A7"),
    2: ("Basic", "#E69F00"),
    3: ("Moderate", "#009E73"),
    4: ("Strong", "#56B4E9"),
}

TIME = {
    "pre": ("Pre-workshop", "#CC79A7"),
    "post": ("Post-workshop", "#009E73"),
}

RUBRIC_V5_NAMES = {0: "Absence", 1: "Awareness", 2: "Competence", 3: "Expertise", 4: "Leadership"}
FOUR_LEVELS = (1, 2, 3, 4)
FIVE_LEVELS = (0, 1, 2, 3, 4)
LEVELS_BELOW = (1, 0)


@dataclass(frozen=True)
class Workbook:
    file: str
    title: str
    suffix: str
    levels: tuple[int, ...]
    evaluator: str | None = None
    sheet: str | None = None
    offset: int = 0
    names: dict[int, str] | None = None

    @property
    def path(self) -> Path:
        return locate(self.file)

    @property
    def level_styles(self) -> dict[int, tuple[str, str]]:
        return {lv: ((self.names or {}).get(lv, label), color) for lv, (label, color) in LEVELS.items()}


VERTICAL_VERSIONS = ("v3.3", "v4.1")
WORKBOOKS = [
    Workbook("overall_results_v1.xlsx", "Human assessment", "", FOUR_LEVELS),
    Workbook("overall_results_LLM.xlsx", "LLM-as-judge assessment", "_LLM", FOUR_LEVELS),
    Workbook("overall_results_LLM_v2.xlsx", "LLM-as-judge assessment (v2)", "_LLM_v2", FIVE_LEVELS),
]
for v in VERTICAL_VERSIONS:
    WORKBOOKS.append(Workbook(f"results_{v}.xlsx", f"Human assessment ({v})", f"_{v}_H1", FIVE_LEVELS, "H1"))
    WORKBOOKS += [
        Workbook(f"results_{v}.xlsx", f"LLM-as-judge assessment, agent {a} ({v})", f"_{v}_{a}", FIVE_LEVELS, a)
        for a in ("A1", "A2", "A3", "A4")
    ]
    WORKBOOKS.append(Workbook(
        f"results_{v}.xlsx", f"LLM panel consensus: low median of A1–A4 ({v})", f"_{v}_{PANEL_COLUMN}", FIVE_LEVELS, PANEL_COLUMN,
    ))
WORKBOOKS += [
    Workbook("results_v6.1.xlsx", "LLM-as-judge assessment, reviewer (v6.1)", "_v6.1_reviewer", FIVE_LEVELS,
             sheet="Revisor", offset=RUBRIC_OFFSET, names=RUBRIC_V5_NAMES),
    Workbook("results_v6.1.xlsx", "LLM panel consensus: median of A1–A4 (v6.1)", "_v6.1_median", FIVE_LEVELS,
             sheet="Mediana A1-A4", offset=RUBRIC_OFFSET, names=RUBRIC_V5_NAMES),
]

CAPACITIES = {
    "nbs_definition": "NbS\ndefinition",
    "climate_hazard": "Climate\nhazard",
    "local_hazard": "Local\nhazard",
    "identify_landslide": "Identify\nlandslide",
    "functions_vegetation": "Functions of\nvegetation",
    "biobased_materials": "Benefits of\nbio-based",
    "community_participation": "Community\nparticipation",
}
ALIASES = {"sbn_definition": "nbs_definition", "benefits_biobased": "biobased_materials"}
STAGES = ("pre", "post")

LEGEND_TITLE = "Appropriation level of the capacity"

_CHANGE_COLORS = {
    -4: "#7a2c0e", -3: "#7a2c0e", -2: "#b3441a", -1: "#eb6834",
    0: "#b0aea6",
    1: "#86b6ef", 2: "#3987e5", 3: "#1c5cab", 4: "#0d366b",
}


def _change_label(change: int) -> str:
    if change == 0:
        return "No change"
    sign = "+" if change > 0 else "−"
    return f"{sign}{abs(change)} level{'s' if abs(change) > 1 else ''}"


CHANGES = {change: (_change_label(change), color) for change, color in _CHANGE_COLORS.items()}

INK = "#0b0b0b"
MUTED = "#52514e"
GRID = "#e1e0d9"

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 9,
    "text.color": INK,
    "axes.labelcolor": MUTED,
    "xtick.labelcolor": MUTED,
    "ytick.labelcolor": MUTED,
    "legend.labelcolor": MUTED,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "axes.spines.bottom": False,
    "axes.axisbelow": True,
    "xtick.bottom": False,
    "ytick.left": False,
    "legend.frameon": False,
    "savefig.dpi": 300,
})


def dated_files(name: str, folder: Path = PROCESSED_DIR) -> dict[str, Path]:
    found = {}
    for path in sorted(folder.glob(f"*_{name}")):
        match = DATE_PREFIX.fullmatch(path.name)
        if match and match.group(2) == name:
            found[match.group(1)] = path
    return found


def dated(name: str, folder: Path = PROCESSED_DIR, date: str | None = None) -> Path:
    found = dated_files(name, folder)
    if date:
        if date not in found:
            raise SystemExit(f"No {date}_{name} in {folder}. Available dates: {', '.join(found) or 'none'}")
        return found[date]
    if not found:
        raise SystemExit(f"No YYYYMMDD_{name} in {folder}; run the data_*.py scripts first")
    return found[max(found)]


def latest_summary(date: str | None = None) -> Path:
    return dated(SUMMARY_NAME, PROCESSED_DIR, date)


def latest_reliability(date: str | None = None) -> Path:
    return dated(RELIABILITY_NAME, TABLES_DIR, date)


def run_date(path: Path) -> str | None:
    match = DATE_PREFIX.fullmatch(Path(path).name)
    return f"{match.group(1)[:4]}-{match.group(1)[4:6]}-{match.group(1)[6:]}" if match else None


def locate(file: str | Path) -> Path:
    file = Path(file)
    if file.exists():
        return file
    for d in SEARCH_DIRS:
        if (d / file.name).exists():
            return d / file.name
    for d in SEARCH_DIRS:
        found = dated_files(file.name, d) if d.is_dir() else {}
        if found:
            return found[max(found)]
    raise SystemExit(f"{file.name} not found in {', '.join(str(d) for d in SEARCH_DIRS)}")


def is_vertical(path: Path) -> bool:
    return VERTICAL_SHEET in pd.ExcelFile(path).sheet_names


def evaluator_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if EVALUATOR_COLUMN.fullmatch(str(c))]


def low_median(row: pd.Series) -> float:
    values = row.dropna().sort_values()
    return values.iloc[(len(values) - 1) // 2] if len(values) else float("nan")


def read_vertical(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=VERTICAL_SHEET, dtype={"participante": str, "codigo": str})
    evaluators = evaluator_columns(df)
    df[evaluators] = df[evaluators].apply(pd.to_numeric) - RUBRIC_OFFSET
    agents = [c for c in evaluators if re.fullmatch(r"A\d+", str(c))]
    if agents:
        df[PANEL_COLUMN] = df[agents].apply(low_median, axis=1)
    return df


def resolve(name: str) -> list[Workbook]:
    spec, sep, evaluator = name.rpartition(":")
    if not sep or not spec or re.search(r"[\\/]", evaluator):
        spec, evaluator = name, ""
    file, stem = Path(spec).name, Path(spec).stem
    registered = [wb for wb in WORKBOOKS if wb.file == file and evaluator in ("", wb.evaluator)]
    if registered:
        return registered
    path = locate(spec)
    if not is_vertical(path):
        return [Workbook(str(path), stem, f"_{stem}", FIVE_LEVELS)]
    if evaluator:
        columns = [evaluator]
    else:
        sheet = pd.read_excel(path, sheet_name=VERTICAL_SHEET)
        columns = [c for c in evaluator_columns(sheet) if sheet[c].notna().any()]
    return [vertical_workbook(path, ev) for ev in columns]


def vertical_workbook(path: Path, evaluator: str) -> Workbook:
    when = run_date(path)
    if not when:
        return Workbook(str(path), f"{path.stem}, {evaluator}", f"_{path.stem}_{evaluator}", FIVE_LEVELS, evaluator)
    tag = path.name.split("_", 1)[0]
    if re.fullmatch(r"A\d+", evaluator):
        who = f"LLM-as-judge assessment, agent {evaluator}"
    elif evaluator == PANEL_COLUMN:
        who = "LLM panel consensus: low median of the agents"
    else:
        who = f"Human assessment, evaluator {evaluator}"
    return Workbook(str(path), f"{who} (ratings of {when})", f"_{tag}_{evaluator}", FIVE_LEVELS, evaluator)


def default_workbooks(date: str | None = None) -> list[Workbook]:
    return resolve(str(latest_summary(date)))


def workbooks_from_cli(description: str) -> tuple[list[Workbook], bool]:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("workbooks", nargs="*",
                        help="workbook.xlsx[:evaluator] (default: every evaluator of the ratings summary)")
    parser.add_argument("--date", help=f"YYYYMMDD of the {SUMMARY_NAME} to draw (default: the newest)")
    args = parser.parse_args()
    if args.workbooks:
        if args.date:
            parser.error("give either workbooks or --date, not both")
        return [wb for name in args.workbooks for wb in resolve(name)], True
    return default_workbooks(args.date), False


def _horizontal_scores(path: Path, sheet: str | None = None, offset: int = 0) -> pd.DataFrame:
    sheets = pd.ExcelFile(path).sheet_names
    sheet = sheet or ("horizontal" if "horizontal" in sheets else sheets[0])
    raw = pd.read_excel(path, sheet_name=sheet, header=None)
    header = raw.index[raw.eq("id").any(axis=1)][0]
    df = raw.iloc[header + 1:].set_axis(raw.iloc[header], axis=1)
    df = df.rename(columns=lambda c: next(
        (c.replace(old, new) for old, new in ALIASES.items() if str(c).endswith(old)), c
    ))
    return pd.concat(
        pd.DataFrame({
            "id": df["id"],
            "capacity": cap,
            "pre": pd.to_numeric(df[f"pre_{cap}"]) - offset,
            "post": pd.to_numeric(df[f"post_{cap}"]) - offset,
        })
        for cap in CAPACITIES
    ).reset_index(drop=True)


def _vertical_scores(path: Path, evaluator: str) -> pd.DataFrame:
    df = read_vertical(path)
    df = df[df["capacidad"].isin(CAPACITIES)]
    wide = df.pivot(index=["participante", "capacidad"], columns="momento", values=evaluator)
    return (
        wide.reindex(columns=list(STAGES)).rename_axis(columns=None).reset_index()
        .rename(columns={"participante": "id", "capacidad": "capacity"})
    )


def load_scores(wb: Workbook) -> pd.DataFrame:
    scores = (
        _vertical_scores(wb.path, wb.evaluator) if wb.evaluator
        else _horizontal_scores(wb.path, wb.sheet, wb.offset)
    )

    values = scores[list(STAGES)].stack()
    off_scale = sorted(set(values) - set(wb.levels))
    if off_scale:
        raise ValueError(f"{wb.file}: scores {off_scale} are outside its scale {wb.levels}")
    scores["change"] = scores["post"] - scores["pre"]
    return scores


def load_paired(wb: Workbook) -> pd.DataFrame:
    paired = load_scores(wb).dropna(subset=["pre", "post"])
    return paired.astype({"pre": int, "post": int, "change": int}).reset_index(drop=True)


def label_ink(fill: str) -> str:
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in to_rgb(fill))
    return "white" if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.25 else INK


def draw_diverging_bar(ax: plt.Axes, x: float, row: pd.Series, below, above, styles, width: float) -> None:
    total = row.sum()
    for direction, categories in ((-1, below), (1, above)):
        edge = 0
        for category in categories:
            n = int(row.get(category, 0))
            if n == 0:
                continue
            color = styles[category][1]
            ax.bar(x, direction * n, width, bottom=edge, color=color, edgecolor="white", linewidth=1.5, zorder=3)
            ax.text(
                x, edge + direction * n / 2, f"{int(100 * n / total + 0.5)}%",
                ha="center", va="center", color=label_ink(color), zorder=4,
            )
            edge += direction * n


def style_count_axis(ax: plt.Axes, ymax: int) -> None:
    ax.set_ylim(-ymax - 0.5, ymax + 0.5)
    ticks = range(-ymax, ymax + 1, 4)
    ax.set_yticks(ticks, [abs(t) for t in ticks])
    ax.set_ylabel("Participants", fontsize=10)
    ax.set_xticks([])
    ax.set_xlim(-0.6, len(CAPACITIES) - 0.4)
    ax.yaxis.grid(True, zorder=0)
    ax.axhline(0, color=MUTED, linewidth=1.0, zorder=5)
    for i, label in enumerate(CAPACITIES.values()):
        ax.text(i, -0.03, label, ha="center", va="top", fontsize=10, transform=ax.get_xaxis_transform())


def swatch_legend(ax: plt.Axes, styles, categories, title: str) -> None:
    ax.legend(
        [plt.Rectangle((0, 0), 1, 1, color=styles[c][1]) for c in categories],
        [styles[c][0] for c in categories],
        title=title, loc="lower left", bbox_to_anchor=(0, 1.02), ncol=len(categories),
        handlelength=1.2, handleheight=1.0, columnspacing=1.6, alignment="left",
    )


def add_header(fig: plt.Figure, title: str, subtitle: str, x: float = 0.07) -> None:
    fig.text(x, 0.965, title, ha="left", va="top", fontsize=15, fontweight="bold")
    fig.text(x, 0.92, subtitle, ha="left", va="top", fontsize=10, color=MUTED)


def save(fig: plt.Figure, name: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_DIR / name)
    plt.close(fig)
    print(f"-> {OUT_DIR.relative_to(ROOT).as_posix()}/{name}")
