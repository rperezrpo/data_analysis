import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from plot_shared_config import CAPACITIES, ROOT, STAGES, TABLES_DIR, VERTICAL_SHEET, latest_summary

AVERAGE = "human_average"
TASKS_FILE = ROOT / "data" / "raw" / "participants_summary_tasks.xlsx"
CAPS = list(CAPACITIES)
VALUE_COLUMNS = [*CAPS, "All"]
TOP_CODED = {"Days assisted": 3}
LAST_ATTRIBUTES = ["participated_logistics"]


def pid(x) -> str:
    return str(int(float(x))).zfill(3)


def round_half_down(values: pd.Series) -> pd.Series:
    return np.ceil(values - 0.5).astype(int)


def load_change(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=VERTICAL_SHEET, dtype={"participante": str})
    if AVERAGE not in df.columns:
        raise SystemExit(f"{path.name}: no '{AVERAGE}' column; rerun data_compile_ratings.py")
    df = df[df["capacidad"].isin(CAPS) & df["momento"].isin(STAGES)].copy()
    df["participante"] = df["participante"].map(pid)
    df["level"] = round_half_down(df[AVERAGE])
    levels = df.pivot(index=["participante", "capacidad"], columns="momento", values="level")
    change = (levels["post"] - levels["pre"]).unstack("capacidad")[CAPS]
    change["All"] = change[CAPS].mean(axis=1)
    return change


def load_attributes() -> pd.DataFrame:
    attrs = pd.read_excel(TASKS_FILE)
    attrs["ID"] = attrs["ID"].map(pid)
    attrs = attrs.set_index("ID")
    for col in attrs.columns:
        if attrs[col].dtype == object:
            attrs[col] = attrs[col].astype(str).str.strip()
            if set(attrs[col].str.lower()) <= {"yes", "no"}:
                attrs[col] = attrs[col].str.lower()
    for col, top in TOP_CODED.items():
        days = attrs[col].astype(int)
        attrs[col] = days.astype(str).where(days < top, f"{top}+")
    return attrs


def build_matrix(data: pd.DataFrame, attributes: list[str]) -> pd.DataFrame:
    rows = []
    for col in attributes:
        for value, group in data.groupby(col, sort=True):
            row: dict = {"Attribute": col, "Value": value, "n": len(group)}
            row.update(group[VALUE_COLUMNS].mean().to_dict())
            row["Participants"] = ", ".join(group.index)
            rows.append(row)
    return pd.DataFrame(rows)


def write(matrix: pd.DataFrame, per_participant: pd.DataFrame, summary: Path, out: Path) -> None:
    notes = pd.DataFrame({"Note": [
        "Cell = mean change in capacity level (post - pre) of the participants in that row.",
        f"Level = '{AVERAGE}' (mean of the human evaluators), rounded to nearest level, halves rounded down.",
        "All = each participant's mean change across the seven capacities, averaged within the row.",
        *[f"{col}: values of {top} or more pooled into '{top}+'." for col, top in TOP_CODED.items()],
        "Scale: 1 Absence, 2 Awareness, 3 Competence, 4 Expertise, 5 Leadership.",
        f"Sources: {summary.name}; {TASKS_FILE.name}",
    ]})
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with pd.ExcelWriter(out, engine="openpyxl") as xl:
            matrix.to_excel(xl, sheet_name="matrix", index=False)
            per_participant.to_excel(xl, sheet_name="per_participant", index=False)
            notes.to_excel(xl, sheet_name="notes", index=False)

            ws = xl.sheets["matrix"]
            header = [c.value for c in ws[1]]
            first = header.index(CAPS[0]) + 1
            last = header.index("All") + 1
            for r in range(2, ws.max_row + 1):
                for c in range(first, last + 1):
                    ws.cell(r, c).number_format = "+0.00;-0.00;0.00"
            rng = f"{get_column_letter(first)}2:{get_column_letter(last)}{ws.max_row}"
            ws.conditional_formatting.add(rng, ColorScaleRule(
                start_type="num", start_value=-1, start_color="F8696B",
                mid_type="num", mid_value=0, mid_color="FFFFFF",
                end_type="num", end_value=2, end_color="63BE7B"))
            for cell in ws[1]:
                cell.font = Font(bold=True)
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            for letter, w in {"A": 24, "B": 10, "C": 5}.items():
                ws.column_dimensions[letter].width = w
            for c in range(first, last + 1):
                ws.column_dimensions[get_column_letter(c)].width = 14
            ws.column_dimensions[get_column_letter(last + 1)].width = 45
            ws.freeze_panes = ws.cell(2, first)

            for name in ("per_participant", "notes"):
                for cell in xl.sheets[name][1]:
                    cell.font = Font(bold=True)
            xl.sheets["notes"].column_dimensions["A"].width = 100
    except PermissionError:
        raise SystemExit(f"Cannot write {out.relative_to(ROOT).as_posix()}: it is open in another "
                         "program (Excel?). Close it and run the script again.")


def main(date: str | None) -> None:
    summary = latest_summary(date)
    change = load_change(summary)
    attrs = load_attributes()
    only_one = sorted(set(attrs.index) ^ set(change.index))
    if only_one:
        print(f"Warning: participants in only one of the two files (left out): {only_one}")
    data = attrs.join(change, how="inner")
    data.index.name = "ID"

    order = [c for c in attrs.columns if c not in LAST_ATTRIBUTES] + [c for c in LAST_ATTRIBUTES if c in attrs]
    matrix = build_matrix(data, order)
    out = TABLES_DIR / f"table5_learning_by_tasks_{summary.name.split('_', 1)[0]}.xlsx"
    write(matrix, data.reset_index(), summary, out)

    print(matrix.drop(columns="Participants").round(2).to_string(index=False))
    print(f"\n{len(matrix)} rows x {len(VALUE_COLUMNS)} value columns, {len(data)} participants")
    print("->", out.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Table 5: learning by tasks. Mean change in appropriation level (post - pre) by task performed during the workshops.')
    parser.add_argument("--date", help="YYYYMMDD of the ratings summary to use (default: the newest)")
    main(parser.parse_args().date)
