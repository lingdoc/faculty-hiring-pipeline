from pathlib import Path
import pandas as pd
from scipy import stats

PROCESSED_DIR = Path("data/processed")
REPORTS_DIR = Path("reports")

SEED_WAPMAN_NAMES = {
    "I136199984": "Harvard",
    "I95457486": "UC Berkeley",
    "I27837315": "University of Michigan",
    "I20089843": "Princeton",
    "I97018004": "Stanford",
}

def compare_methodologies() -> None:
    """
    Demonstrates collider/survivorship distortion by comparing:
      1. Expanded Full Cohort (Placed + Unplaced, discipline-normalized composite merit)
      2. Broad University Transitions (Faculty + Postdocs)
      3. ORCID-Verified Tenure-Track Assistant Professor Hires
    Also integrates Wapman et al. (v2026.08) department prestige & production context.
    """
    df = pd.read_parquet(PROCESSED_DIR / "openalex_prehire_merit.parquet")
    placed_col = "transitioned_to_university" if "transitioned_to_university" in df.columns else "transitioned_to_new_inst"

    # Normalize first-author works within discipline to match articles_z and citations_z
    grp = df.groupby("discipline")["prehire_first_author_works"]
    df["prehire_first_author_z"] = (df["prehire_first_author_works"] - grp.transform("mean")) / grp.transform("std").replace(0, 1)

    df["composite_merit_z"] = (
        df["prehire_articles_z"].fillna(0)
        + df["prehire_citations_z"].fillna(0)
        + df["prehire_first_author_z"].fillna(0)
    ) / 3.0

    subsets = [
        ("1. Expanded Full Cohort (All Candidates)", df),
        ("2. Broad University Transitions (Faculty + Postdocs)", df[df[placed_col] == True]),
    ]
    if "verified_tt_hire" in df.columns and df["verified_tt_hire"].sum() >= 3:
        subsets.append(("3. ORCID-Verified Tenure-Track Hires Only", df[df["verified_tt_hire"] == True]))

    rows = []
    for label, sub in subsets:
        r_val, _ = stats.pearsonr(sub["prehire_articles"], sub["composite_merit_z"]) if len(sub) >= 3 else (float("nan"), float("nan"))
        rows.append({
            "design": label,
            "n_candidates": len(sub),
            "mean_articles": round(sub["prehire_articles"].mean(), 2),
            "median_articles": round(sub["prehire_articles"].median(), 2),
            "std_articles": round(sub["prehire_articles"].std(), 2),
            "articles_vs_composite_r": round(r_val, 3),
        })

    summary = pd.DataFrame(rows)
    summary.to_csv(REPORTS_DIR / "methodology_comparison_summary.csv", index=False)
    print("\n=== Methodological Comparison: Full Cohort vs. Restricted Hired-Only Samples ===")
    print(summary.to_string(index=False))

    # Summarize Wapman et al. prestige & production concentration for the 5 seed universities
    wapman_path = PROCESSED_DIR / "wapman_institution_stats.parquet"
    if wapman_path.exists():
        w_df = pd.read_parquet(wapman_path)
        seed_names = set(SEED_WAPMAN_NAMES.values())
        w_seed = w_df[
            (w_df["InstitutionName"].isin(seed_names))
            & (w_df["TaxonomyValue"].isin(["Sociology", "Political Science", "Economics", "Psychology", "Computer Science", "Biological Sciences", "Linguistics", "History", "Philosophy", "English"]))
        ].copy()
        if not w_seed.empty:
            cols = [c for c in ["TaxonomyValue", "InstitutionName", "OrdinalPrestigeRank", "ProductionRank", "NonAttritedFaculty"] if c in w_seed.columns]
            w_summary = w_seed[cols].sort_values(["TaxonomyValue", "OrdinalPrestigeRank"])
            w_summary.to_csv(REPORTS_DIR / "wapman_seed_department_prestige.csv", index=False)
            print("\n=== Wapman et al. (v2026.08) Prestige & Production Ranks for Seed Departments ===")
            print(w_summary.to_string(index=False))

if __name__ == "__main__":
    compare_methodologies()
