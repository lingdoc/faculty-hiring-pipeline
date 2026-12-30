from pathlib import Path
import pandas as pd
from scipy import stats

PROCESSED_DIR = Path("data/processed")
REPORTS_DIR = Path("reports")
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

WAPMAN_TAXONOMY_MAP = {
    "Sociology_PoliSci": "Sociology",
    "Economics": "Economics",
    "Psychology": "Psychology",
    "Computer_Science": "Computer Science",
    "Biology": "Biological Sciences",
    "Linguistics": "Linguistics",
    "History": "History",
    "Philosophy": "Philosophy",
    "Literature": "English",
}

def replicate_hired_only_design() -> pd.DataFrame:
    """
    Replicates the WSJ / Savolainen & McCaffree structural design across all 9 disciplines:
      1. Restricts strictly to HIRED candidates (ORCID-verified Assistant Professors + university moves).
      2. Joins Wapman et al. OrdinalPrestigeRank for the hiring university (lower rank = higher prestige).
      3. Tests whether raw pre-hire article counts (their narrow merit metric) correlate with
         landing a job at a higher-prestige department within each discipline.
    """
    df = pd.read_parquet(PROCESSED_DIR / "openalex_prehire_merit.parquet")
    wapman = pd.read_parquet(PROCESSED_DIR / "wapman_institution_stats.parquet")

    # Build lookup: (TaxonomyValue, InstitutionName) -> OrdinalPrestigeRank
    prestige_lookup = {}
    for row in wapman.itertuples(index=False):
        if pd.notna(row.OrdinalPrestigeRank):
            prestige_lookup[(row.TaxonomyValue, row.InstitutionName.lower())] = float(row.OrdinalPrestigeRank)

    # Filter to hired candidates only (mirroring their hired-only sample selection)
    hired = df[df["transitioned_to_university"] == True].copy()

    def match_hiring_prestige(row) -> float | None:
        tax = WAPMAN_TAXONOMY_MAP.get(row.discipline, row.discipline)
        # Prefer ORCID verified employer if available, otherwise first OpenAlex university move
        candidates = []
        if pd.notna(row.verified_employer) and row.verified_employer:
            candidates.append(str(row.verified_employer).lower())
        if pd.notna(row.new_universities) and row.new_universities:
            candidates.extend(u.strip().lower() for u in str(row.new_universities).split(";"))

        for emp in candidates:
            for (t_val, inst_name), rank in prestige_lookup.items():
                if t_val == tax and (inst_name in emp or emp in inst_name):
                    return rank
        return None

    hired["hiring_dept_prestige_rank"] = hired.apply(match_hiring_prestige, axis=1)

    # Restrict to hires placed at Top-50 ranked departments (OrdinalPrestigeRank <= 50)
    top50_hires = hired[hired["hiring_dept_prestige_rank"] <= 50].copy()

    rows = []
    for disc, grp in top50_hires.groupby("discipline"):
        if len(grp) < 10:
            continue
        # Negative correlation means MORE articles -> BETTER (numerically smaller) prestige rank
        r_art, p_art = stats.spearmanr(grp["prehire_articles"], grp["hiring_dept_prestige_rank"])
        r_solo, p_solo = stats.spearmanr(grp["prehire_solo_works"], grp["hiring_dept_prestige_rank"])

        rows.append({
            "discipline": disc,
            "n_top50_hires": len(grp),
            "median_prehire_articles": round(grp["prehire_articles"].median(), 1),
            "median_hiring_rank": round(grp["hiring_dept_prestige_rank"].median(), 1),
            "articles_vs_rank_rho": round(r_art, 3),
            "articles_vs_rank_p": round(p_art, 4),
            "solo_vs_rank_rho": round(r_solo, 3),
            "solo_vs_rank_p": round(p_solo, 4),
        })

    out_df = pd.DataFrame(rows).sort_values("discipline")
    out_path = REPORTS_DIR / "wsj_hired_only_top50_by_discipline.csv"
    out_df.to_csv(out_path, index=False)

    print("\n=== Hired-Only Top-50 Design Across Disciplines (Pre-Hire Output vs. Hiring Dept Prestige Rank) ===")
    print("(Note: Negative rho = more publications associated with higher-prestige placement)")
    print(out_df.to_string(index=False))
    return out_df

if __name__ == "__main__":
    replicate_hired_only_design()
