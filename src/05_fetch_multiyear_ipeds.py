import argparse
from importlib import import_module
from pathlib import Path
import pandas as pd

s01 = import_module("01_fetch_stocks_ipeds")
s02 = import_module("02_fetch_flows_ipeds_completions")
s04 = import_module("04_build_cohort_panel")

PROCESSED_DIR = Path("data/processed")
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_YEARS = list(range(2016, 2024))

def filter_instructional_hires(hires_df: pd.DataFrame) -> pd.DataFrame:
    """
    Handles IPEDS New Hires schema variations across 2016-2023:
    - 'nhcat' / 'snhcat' == 21 (Instructional staff)
    - 'occcat' / 'staffcat' == 200 or 210 (Instructional staff)
    """
    for col in ("nhcat", "snhcat"):
        if col in hires_df.columns:
            if 21 in hires_df[col].values:
                return hires_df[hires_df[col] == 21]
            if 20 in hires_df[col].values:
                return hires_df[hires_df[col] == 20]
    for col in ("occcat", "staffcat"):
        if col in hires_df.columns:
            instr_codes = [c for c in (210, 200, 21) if c in hires_df[col].values]
            if instr_codes:
                return hires_df[hires_df[col] == instr_codes[0]]
    return hires_df

def build_multiyear_panel(years: list[int] = DEFAULT_YEARS, force: bool = False) -> pd.DataFrame:
    """
    Pulls IPEDS R1 faculty stocks, new instructional hires, and Sociology/PoliSci/Econ/CS
    Ph.D. graduation pools across multiple years and outputs a tidy long-format panel.
    """
    out_path = PROCESSED_DIR / "multiyear_r1_stocks_flows.parquet"
    if out_path.exists() and not force:
        print(f"Skipping multi-year build: {out_path} already exists (use --force to refresh).")
        return pd.read_parquet(out_path)

    hd_2023 = pd.read_parquet(PROCESSED_DIR / "ipeds_directory_2023.parquet")
    r1_unitids = set(hd_2023.loc[hd_2023["c21basic"] == 15, "unitid"])

    all_rows = []
    for yr in years:
        print(f"\n--- Processing IPEDS Year {yr} ---")
        stocks = s01.download_and_extract_ipeds_zip(f"S{yr}_IS", force=force)
        hires = s01.download_and_extract_ipeds_zip(f"S{yr}_NH", force=force)
        phds = s02.fetch_phd_hiring_pool(year=yr, force=force)

        stocks_r1 = stocks[stocks["unitid"].isin(r1_unitids)]
        if "sisstat" in stocks_r1.columns and 10 in stocks_r1["sisstat"].values:
            stocks_r1 = stocks_r1[stocks_r1["sisstat"] == 10]

        hires_r1 = filter_instructional_hires(hires[hires["unitid"].isin(r1_unitids)])

        series_map = {
            "R1_Full_Prof_Stock": s04.summarize_ipeds_race(stocks_r1[stocks_r1["arank"] == 1], "hr"),
            "R1_Asst_Prof_Stock": s04.summarize_ipeds_race(stocks_r1[stocks_r1["arank"] == 3], "hr"),
            "R1_New_Instr_Hires": s04.summarize_ipeds_race(hires_r1, "hr"),
            "PhD_Pool_Sociology": s04.summarize_ipeds_race(phds[phds["cipcode"] == "45.1101"], "c"),
            "PhD_Pool_PoliSci": s04.summarize_ipeds_race(phds[phds["cipcode"] == "45.1001"], "c"),
            "PhD_Pool_Economics": s04.summarize_ipeds_race(phds[phds["cipcode"] == "45.0601"], "c"),
            "PhD_Pool_CS": s04.summarize_ipeds_race(phds[phds["cipcode"] == "11.0701"], "c"),
            "PhD_Pool_Linguistics": s04.summarize_ipeds_race(phds[phds["cipcode"] == "16.0102"], "c"),
            "PhD_Pool_History": s04.summarize_ipeds_race(phds[phds["cipcode"] == "54.0101"], "c"),
            "PhD_Pool_Philosophy": s04.summarize_ipeds_race(phds[phds["cipcode"] == "38.0101"], "c"),
            "PhD_Pool_English": s04.summarize_ipeds_race(phds[phds["cipcode"] == "23.0101"], "c"),
        }

        counts_df = pd.DataFrame(series_map)
        dom_counts = counts_df.loc[s04.DOMESTIC_GROUPS]
        dom_pct = dom_counts.div(dom_counts.sum(axis=0), axis=1).mul(100)

        for metric_name in dom_pct.columns:
            for race_group in dom_pct.index:
                all_rows.append({
                    "year": yr,
                    "series": metric_name,
                    "race_group": race_group,
                    "count": int(dom_counts.loc[race_group, metric_name]),
                    "domestic_share_pct": round(float(dom_pct.loc[race_group, metric_name]), 2),
                })

    panel_df = pd.DataFrame(all_rows)
    panel_df.to_parquet(out_path, index=False)
    print(f"\nSaved {len(panel_df):,} multi-year panel rows -> {out_path}")
    return panel_df

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    build_multiyear_panel(force=args.force)
