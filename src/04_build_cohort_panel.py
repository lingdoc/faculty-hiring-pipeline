import argparse
from pathlib import Path
import pandas as pd

PROCESSED_DIR = Path("data/processed")

RACE_COLS = {
    "american_indian_alaska_native": ("hraianm", "hraianw", "caianm", "caianw"),
    "asian": ("hrasiam", "hrasiaw", "casiam", "casiaw"),
    "black_african_american": ("hrbkaam", "hrbkaaw", "cbkaam", "cbkaaw"),
    "hispanic_latino": ("hrhispm", "hrhispw", "chispm", "chispw"),
    "native_hawaiian_pacific_islander": ("hrnhpim", "hrnhpiw", "cnhpim", "cnhpiw"),
    "white": ("hrwhitm", "hrwhitw", "cwhitm", "cwhitw"),
    "two_or_more_races": ("hr2morm", "hr2morw", "c2morm", "c2morw"),
    "unknown_race": ("hrunknm", "hrunknw", "cunknm", "cunknw"),
    "nonresident_alien": ("hrnralm", "hrnralw", "cnralm", "cnralw"),
}

DOMESTIC_GROUPS = [
    "american_indian_alaska_native",
    "asian",
    "black_african_american",
    "hispanic_latino",
    "native_hawaiian_pacific_islander",
    "white",
    "two_or_more_races",
]

def summarize_ipeds_race(df: pd.DataFrame, prefix: str) -> pd.Series:
    totals = {}
    for group, cols in RACE_COLS.items():
        m_col, w_col = (cols[0], cols[1]) if prefix == "hr" else (cols[2], cols[3])
        m_sum = df[m_col].fillna(0).sum() if m_col in df.columns else 0
        w_sum = df[w_col].fillna(0).sum() if w_col in df.columns else 0
        totals[group] = int(m_sum + w_sum)
    return pd.Series(totals)

def build_stocks_vs_flows_summary(year: int = 2023) -> pd.DataFrame:
    hd = pd.read_parquet(PROCESSED_DIR / f"ipeds_directory_{year}.parquet")
    stocks = pd.read_parquet(PROCESSED_DIR / f"ipeds_faculty_stocks_{year}.parquet")
    hires = pd.read_parquet(PROCESSED_DIR / f"ipeds_new_hires_{year}.parquet")
    phds = pd.read_parquet(PROCESSED_DIR / f"ipeds_phd_pool_{year}.parquet")

    carnegie_col = next((c for c in ["c21basic", "c18basic", "carnegie"] if c in hd.columns), None)
    if carnegie_col:
        r1_unitids = set(hd.loc[hd[carnegie_col] == 15, "unitid"])
        print(f"Filtered to {len(r1_unitids)} R1 research universities ({carnegie_col} == 15)")
    else:
        r1_unitids = set(hd["unitid"])

    stocks_r1 = stocks[stocks["unitid"].isin(r1_unitids)]
    hires_r1 = hires[hires["unitid"].isin(r1_unitids)]

    # Prevent double-counting subtotals across tenure status
    if "sisstat" in stocks_r1.columns and 10 in stocks_r1["sisstat"].values:
        stocks_r1 = stocks_r1[stocks_r1["sisstat"] == 10]

    full_prof = stocks_r1[stocks_r1["arank"] == 1] if "arank" in stocks_r1.columns else stocks_r1
    asst_prof = stocks_r1[stocks_r1["arank"] == 3] if "arank" in stocks_r1.columns else stocks_r1
    instr_hires = hires_r1[hires_r1["nhcat"] == 21] if "nhcat" in hires_r1.columns else hires_r1

    summary_dict = {
        "R1_Full_Prof_Stock": summarize_ipeds_race(full_prof, "hr"),
        "R1_Asst_Prof_Stock": summarize_ipeds_race(asst_prof, "hr"),
        "R1_New_Instr_Hires": summarize_ipeds_race(instr_hires, "hr"),
    }

    for disc, grp in phds.groupby("discipline"):
        summary_dict[f"PhD_Pool_{disc.split(',')[0].replace(' ', '_')}"] = summarize_ipeds_race(grp, "c")

    counts_df = pd.DataFrame(summary_dict)
    pct_all_df = counts_df.div(counts_df.sum(axis=0), axis=1).mul(100).round(2)

    dom_counts = counts_df.loc[DOMESTIC_GROUPS]
    pct_dom_df = dom_counts.div(dom_counts.sum(axis=0), axis=1).mul(100).round(2)

    counts_df.to_parquet(PROCESSED_DIR / f"panel_counts_{year}.parquet")
    pct_all_df.to_parquet(PROCESSED_DIR / f"panel_shares_pct_{year}.parquet")
    pct_dom_df.to_parquet(PROCESSED_DIR / f"panel_domestic_shares_pct_{year}.parquet")

    print("\n=== All Faculty & Ph.D. Pool Shares (% Including International) ===")
    print(pct_all_df.to_string())
    print("\n=== Domestic-Only Shares (% Known Race U.S. Citizens/Residents) ===")
    print(pct_dom_df.to_string())
    return pct_all_df

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, default=2023)
    args = parser.parse_args()
    build_stocks_vs_flows_summary(year=args.year)
