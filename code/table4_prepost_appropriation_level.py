import argparse
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Border, Font, Side

from plot_shared_config import CAPACITIES, ROOT, STAGES, TABLES_DIR, VERTICAL_SHEET, latest_summary

AVERAGE = "human_average"
CAPS = list(CAPACITIES)
LABELS = {
    "nbs_definition": "Understand nature-based solutions",
    "climate_hazard": "Understand climate hazards",
    "local_hazard": "Identify local hazards",
    "identify_landslide": "Know early landslide signs",
    "functions_vegetation": "Identify functions of vegetation",
    "biobased_materials": "Recognise biobased materials",
    "community_participation": "Recognise community participation"
}
TOTAL = "All capacities"
HEADER = ["Capacity", "Pre", "Post", "Change", "Fell / Same / Rose"]


def pid(x) -> str:
    return str(int(float(x))).zfill(3)


def load_levels(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=VERTICAL_SHEET, dtype={"participante": str})
    if AVERAGE not in df.columns:
        raise SystemExit(f"{path.name}: no '{AVERAGE}' column; rerun data_compile_ratings.py")
    df = df[df["capacidad"].isin(CAPS) & df["momento"].isin(STAGES)].copy()
    df["participante"] = df["participante"].map(pid)
    levels = df.pivot(index=["participante", "capacidad"], columns="momento", values=AVERAGE)
    incomplete = levels[levels[["pre", "post"]].isna().any(axis=1)]
    if len(incomplete):
        print(f"Warning: {len(incomplete)} participant x capacity pairs without pre or post (left out)")
    return levels[["pre", "post"]].dropna()


def build_table(levels: pd.DataFrame) -> pd.DataFrame:
    change = (levels["post"] - levels["pre"]).round(4)
    rows = []
    present = set(levels.index.get_level_values("capacidad"))
    for cap in (c for c in CAPS if c in present):  # matrix order, not alphabetical
        grp = levels.xs(cap, level="capacidad", drop_level=False)
        d = change.loc[grp.index]
        rows.append({
            "Capacity": LABELS.get(cap, cap),
            "Pre": grp["pre"].mean(),
            "Post": grp["post"].mean(),
            "Change": grp["post"].mean() - grp["pre"].mean(),
            "Fell": int((d < 0).sum()), "Same": int((d == 0).sum()), "Rose": int((d > 0).sum()),
        })
    table = pd.DataFrame(rows)
    table.loc[len(table)] = {
        "Capacity": TOTAL, "Pre": levels["pre"].mean(), "Post": levels["post"].mean(),
        "Change": levels["post"].mean() - levels["pre"].mean(),
    }
    return table.astype({"Fell": "Int64", "Same": "Int64", "Rose": "Int64"})


def write(table: pd.DataFrame, n: int, summary: Path, out: Path) -> None:
    caption = (f"Table 4. Mean appropriation level before and after the workshops, by capacity "
               f"(n = {n} participants)")
    notes = pd.DataFrame({"Note": [
        f"Level = '{AVERAGE}' (mean of the human evaluators per interview and capacity), not rounded.",
        "Pre / Post = mean level across participants; Change = Post - Pre.",
        "Fell / Same / Rose = participants whose level was lower / equal / higher after the workshops.",
        f"{TOTAL} = mean over every participant x capacity.",
        "Scale: 1 Absence, 2 Awareness, 3 Competence, 4 Expertise, 5 Leadership.",
        f"Source: {summary.name}",
    ]})

    out.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(out, engine="openpyxl") as xl:
        notes.to_excel(xl, sheet_name="notes", index=False)
        ws = xl.book.create_sheet("table4", 0)
        thin = Side(style="thin", color="000000")
        box = Border(left=thin, right=thin, top=thin, bottom=thin)

        ws.append(HEADER)
        for _, r in table.iterrows():
            counts = "–" if pd.isna(r["Fell"]) else f"{int(r['Fell'])} / {int(r['Same'])} / {int(r['Rose'])}"
            ws.append([r["Capacity"], r["Pre"], r["Post"], r["Change"], counts])
        ws.append([caption])
        last = ws.max_row
        ws.merge_cells(start_row=last, start_column=1, end_row=last, end_column=len(HEADER))

        for row in ws.iter_rows(min_row=1, max_row=last, max_col=len(HEADER)):
            for cell in row:
                cell.border = box
                cell.font = Font(name="Calibri", size=11)
                if cell.column > 1:
                    cell.alignment = Alignment(horizontal="center", vertical="center")
        for cell in ws[1]:
            cell.font = Font(name="Calibri", size=11, bold=True)
        for r in range(2, last):
            ws.cell(r, 2).number_format = ws.cell(r, 3).number_format = "0.00"
            ws.cell(r, 4).number_format = "+0.00;-0.00;0.00"
        cap_cell = ws.cell(last, 1)
        cap_cell.font = Font(name="Calibri", size=11, italic=True)
        cap_cell.alignment = Alignment(horizontal="center", vertical="center")

        for letter, w in {"A": 38, "B": 10, "C": 10, "D": 10, "E": 20}.items():
            ws.column_dimensions[letter].width = w
        for cell in xl.sheets["notes"][1]:
            cell.font = Font(bold=True)
        xl.sheets["notes"].column_dimensions["A"].width = 100



def main(date: str | None) -> None:
    summary = latest_summary(date)
    levels = load_levels(summary)
    n = levels.index.get_level_values("participante").nunique()
    table = build_table(levels)
    out = TABLES_DIR / f"table4_prepost_appropriation_level_{summary.name.split('_', 1)[0]}.xlsx"
    write(table, n, summary, out)

    print(table.round(2).to_string(index=False))
    print(f"\nn = {n} participants")
    print("->", out.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Table 4: mean appropriation level before and after the workshops, by capacity.')
    parser.add_argument("--date", help="YYYYMMDD of the ratings summary to use (default: the newest)")
    main(parser.parse_args().date)
