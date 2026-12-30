from pathlib import Path
import matplotlib.pyplot as plt
import pandas as pd
from scipy import stats

PROCESSED_DIR = Path("data/processed")
REPORTS_DIR = Path("reports")
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "figure.dpi": 150,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "font.size": 10,
})

def _run_group_audit(df: pd.DataFrame, group_col: str, label: str, out_csv: str) -> pd.DataFrame:
    metrics = [
        "prehire_total_works",
        "prehire_articles",
        "prehire_books_chapters",
        "prehire_solo_works",
        "prehire_first_author_works",
        "prehire_citations",
        "prehire_grants_linked",
    ]
    placed = df[df[group_col] == True]
    unplaced = df[df[group_col] == False]

    summary_rows = []
    for m in metrics:
        _, p_val = stats.mannwhitneyu(placed[m], unplaced[m], alternative="two-sided")
        summary_rows.append({
            "metric": m,
            f"placed_mean (n={len(placed)})": round(placed[m].mean(), 2),
            "placed_median": round(placed[m].median(), 2),
            f"unplaced_mean (n={len(unplaced)})": round(unplaced[m].mean(), 2),
            "unplaced_median": round(unplaced[m].median(), 2),
            "mann_whitney_p": round(p_val, 4),
        })

    audit_df = pd.DataFrame(summary_rows)
    audit_df.to_csv(REPORTS_DIR / out_csv, index=False)
    print(f"\n=== {label} ===")
    print(audit_df.to_string(index=False))
    return audit_df

def audit_openalex_cohort() -> pd.DataFrame:
    """
    Compares pre-hire merit metrics across:
      1. Broad University Transitions (faculty + postdocs)
      2. ORCID-Verified Tenure-Track Assistant Professor Hires
    """
    df = pd.read_parquet(PROCESSED_DIR / "openalex_prehire_merit.parquet")
    placed_col = "transitioned_to_university" if "transitioned_to_university" in df.columns else "transitioned_to_new_inst"

    audit_df = _run_group_audit(
        df,
        group_col=placed_col,
        label="Full-Cohort Pre-Hire Merit: University Move vs. No Move",
        out_csv="cohort_merit_placement_audit.csv",
    )

    if "verified_tt_hire" in df.columns and df["verified_tt_hire"].sum() > 0:
        _run_group_audit(
            df,
            group_col="verified_tt_hire",
            label="ORCID-Verified Assistant Professor Hires vs. Rest of Cohort",
            out_csv="orcid_verified_tt_hire_audit.csv",
        )

    # Plot 1: Pre-hire output distribution by university transition status
    placed = df[df[placed_col] == True]
    unplaced = df[df[placed_col] == False]

    fig, axes = plt.subplots(1, 3, figsize=(12, 4))
    plot_cols = [
        ("prehire_articles", "Pre-Hire Articles"),
        ("prehire_first_author_works", "Pre-Hire First-Author Works"),
        ("prehire_citations", "Pre-Hire Citations"),
    ]
    for ax, (col, title) in zip(axes, plot_cols):
        data = [unplaced[col].dropna(), placed[col].dropna()]
        ax.boxplot(data, tick_labels=[f"No Univ. Move\n(n={len(unplaced)})", f"Moved Univ.\n(n={len(placed)})"], showfliers=False)
        ax.set_title(title)
        ax.grid(axis="y", alpha=0.3)

    fig.suptitle("Early-Career OpenAlex Cohort: Pre-Hire Output by Transition Status", y=1.02)
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / "fig1_cohort_prehire_merit.png", bbox_inches="tight")
    plt.close(fig)

    # Plot 4: Discipline-level breakdown of pre-hire articles
    if "discipline" in df.columns and df["discipline"].nunique() > 1:
        disc_summary = (
            df.groupby(["discipline", placed_col])["prehire_articles"]
            .mean()
            .unstack(fill_value=0)
        )
        fig, ax = plt.subplots(figsize=(9, 4.5))
        disc_summary.plot(kind="bar", ax=ax, color=["#8C969E", "#2B5C8F"], width=0.65)
        ax.set_ylabel("Mean Pre-Hire Articles")
        ax.set_title("Mean Pre-Hire Articles by Discipline & Placement Status")
        ax.legend(["No University Move", "Moved University"], frameon=False)
        plt.xticks(rotation=20, ha="right")
        fig.tight_layout()
        fig.savefig(REPORTS_DIR / "fig4_merit_by_discipline.png", bbox_inches="tight")
        plt.close(fig)

    return audit_df

def plot_stocks_vs_flows_2023() -> None:
    dom_df = pd.read_parquet(PROCESSED_DIR / "panel_domestic_shares_pct_2023.parquet")

    cols_to_plot = [
        "R1_Full_Prof_Stock",
        "R1_Asst_Prof_Stock",
        "R1_New_Instr_Hires",
        "PhD_Pool_Sociology",
        "PhD_Pool_Political_Science_and_Government",
        "PhD_Pool_Economics",
        "PhD_Pool_Computer_Science",
        "PhD_Pool_Linguistics",
        "PhD_Pool_History",
        "PhD_Pool_Philosophy",
        "PhD_Pool_English_Language_and_Literature"
    ]
    labels = [
        "R1 Full Prof\n(Legacy Stock)",
        "R1 Asst Prof\n(Junior Stock)",
        "R1 New Hires\n(2023 Flow)",
        "Sociology\nPh.D. Pool",
        "PoliSci\nPh.D. Pool",
        "Economics\nPh.D. Pool",
        "Comp. Sci.\nPh.D. Pool",
        "Linguistics\nPh.D. Pool",
        "History\nPh.D. Pool",
        "Philosophy\nPh.D. Pool",
        "English\nPh.D. Pool"
    ]

    # Include all 7 domestic categories so every bar sums to 100%
    dom_df.loc["indigenous_pacific"] = (
        dom_df.loc["american_indian_alaska_native"]
        + dom_df.loc["native_hawaiian_pacific_islander"]
    )

    groups = ["white", "asian", "hispanic_latino", "black_african_american", "two_or_more_races", "indigenous_pacific"]
    colors = ["#4C78A8", "#F58518", "#54A24B", "#E45756", "#B279A2", "#72B7B2"]
    group_names = ["White", "Asian", "Hispanic/Latino", "Black", "Two or More", "AIAN / NHPI"]

    sub = dom_df.loc[groups, cols_to_plot]

    fig, ax = plt.subplots(figsize=(13.5, 5.5))
    bottom = pd.Series(0.0, index=cols_to_plot)

    for grp, color, gname in zip(groups, colors, group_names):
        vals = sub.loc[grp]
        ax.bar(labels, vals, bottom=bottom, label=gname, color=color, width=0.62)
        bottom += vals

    ax.set_ylabel("Domestic Share (% Known Race U.S. Citizens/Residents)")
    ax.set_title("2023 U.S. R1 Faculty Stocks vs. New Hiring Flows vs. Discipline Ph.D. Supply")
    ax.legend(bbox_to_anchor=(1.01, 1), loc="upper left", frameon=False)
    ax.set_ylim(0, 102)
    ax.tick_params(axis="x", labelsize=9)
    plt.xticks(rotation=32, ha="right", rotation_mode="anchor")
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / "fig2_stocks_vs_flows_2023.png", bbox_inches="tight")
    plt.close(fig)

def plot_multiyear_trends() -> None:
    multi_path = PROCESSED_DIR / "multiyear_r1_stocks_flows.parquet"
    if not multi_path.exists():
        print("Skipping multi-year plot (run src/05_fetch_multiyear_ipeds.py first).")
        return

    df = pd.read_parquet(multi_path)
    target_groups = [
        ("black_african_american", "Black / African American"),
        ("hispanic_latino", "Hispanic / Latino"),
        ("asian", "Asian"),
        ("white", "White"),
    ]
    series_styles = {
        "R1_New_Instr_Hires": ("R1 New Hires (Flow)", "-", "o"),
        "PhD_Pool_Sociology": ("Sociology Ph.D. Pool", "--", "s"),
        "R1_Asst_Prof_Stock": ("R1 Asst Prof (Stock)", "-.", "^"),
        "R1_Full_Prof_Stock": ("R1 Full Prof (Stock)", ":", "d"),
    }

    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5), sharex=True)
    for ax, (grp, title) in zip(axes.flat, target_groups):
        sub = df[df["race_group"] == grp]
        for s_key, (s_label, ls, marker) in series_styles.items():
            s_data = sub[sub["series"] == s_key].sort_values("year")
            ax.plot(s_data["year"], s_data["domestic_share_pct"], linestyle=ls, marker=marker, label=s_label)
        ax.set_title(title)
        ax.set_ylabel("Domestic Share (%)")
        ax.grid(True, alpha=0.3)

    axes[0, 1].legend(bbox_to_anchor=(1.02, 1), loc="upper left", frameon=False)
    fig.suptitle("R1 Faculty Stocks vs. Hiring Flows vs. Sociology Ph.D. Supply (2016–2023)", y=1.01)
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / "fig3_multiyear_stocks_flows_2016_2023.png", bbox_inches="tight")
    plt.close(fig)

def plot_hired_only_top50_rho() -> None:
    """
    Plots Spearman correlations (rho) between pre-hire output and hiring department
    prestige among Top-50 hires only (flipped so positive = higher prestige / closer to #1).
    """
    csv_path = REPORTS_DIR / "wsj_hired_only_top50_by_discipline.csv"
    if not csv_path.exists():
        print("Skipping Fig 5 (run src/08_replicate_wsj_hired_only_by_discipline.py first).")
        return

    df = pd.read_csv(csv_path).copy()
    # Flip sign from rank number (#1 = best) to prestige direction (+ = higher prestige)
    df["articles_vs_prestige_rho"] = -df["articles_vs_rank_rho"]
    df["solo_vs_prestige_rho"] = -df["solo_vs_rank_rho"]
    df = df.sort_values("articles_vs_prestige_rho")

    labels = [f"{d.replace('_', ' ')} (n={n})" for d, n in zip(df["discipline"], df["n_top50_hires"])]

    y = range(len(df))
    fig, ax = plt.subplots(figsize=(9.8, 4.8))

    ax.axvline(0, color="#333333", linestyle="--", linewidth=1, alpha=0.7)
    ax.barh([i - 0.17 for i in y], df["articles_vs_prestige_rho"], height=0.32, label="Pre-Hire Articles vs. Dept Prestige", color="#4C78A8")
    ax.barh([i + 0.17 for i in y], df["solo_vs_prestige_rho"], height=0.32, label="Pre-Hire Solo Works vs. Dept Prestige", color="#F58518")

    ax.set_yticks(list(y))
    ax.set_yticklabels(labels)
    ax.set_xlim(-0.42, 0.42)
    ax.set_xlabel("Spearman Correlation (ρ) with Hiring Dept Prestige\n(← Negative = More Output → Lower Prestige | Positive = More Output → Higher Prestige →)")
    ax.set_title("Hired-Only Top-50 Sample: Pre-Hire Output vs. Placement Prestige Across 7 Fields", pad=28)
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2)
    ax.grid(axis="x", alpha=0.3)

    fig.tight_layout()
    fig.savefig(REPORTS_DIR / "fig5_hired_only_top50_rho.png", bbox_inches="tight")
    plt.close(fig)

def plot_cohort_urm_placement() -> None:
    """
    Plots ORCID-verified tenure-track placement rates comparing Ph.D. departments with
    above-median vs. below-median underrepresented minority (URM) graduation shares.
    """
    csv_path = REPORTS_DIR / "cohort_ipeds_demographic_exposure.csv"
    if not csv_path.exists():
        print("Skipping Fig 6 (run src/09_join_cohort_ipeds_demographics.py first).")
        return

    df = pd.read_csv(csv_path).sort_values("discipline")
    labels = [f"{d.replace('_', ' ')}\n(n={n})" for d, n in zip(df["discipline"], df["n_candidates"])]

    x = range(len(df))
    width = 0.36

    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    ax.bar([i - width / 2 for i in x], df["tt_hire_rate_high_urm_pct"], width=width, label="Above-Median URM Ph.D. Cohort", color="#2B5C8F")
    ax.bar([i + width / 2 for i in x], df["tt_hire_rate_low_urm_pct"], width=width, label="Below-Median URM Ph.D. Cohort", color="#8C969E")

    ax.set_xticks(list(x))
    ax.set_xticklabels(labels)
    ax.set_ylabel("ORCID-Verified Tenure-Track Placement Rate (%)")
    ax.set_title("Tenure-Track Placement Rate by Ph.D. Department URM Share (2019–2023 Cohorts)", pad=26)
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2)
    ax.grid(axis="y", alpha=0.3)

    fig.tight_layout()
    fig.savefig(REPORTS_DIR / "fig6_cohort_urm_placement.png", bbox_inches="tight")
    plt.close(fig)

if __name__ == "__main__":
    audit_openalex_cohort()
    plot_stocks_vs_flows_2023()
    plot_multiyear_trends()
    plot_hired_only_top50_rho()
    plot_cohort_urm_placement()
    print(f"\nSaved audit tables and charts to {REPORTS_DIR}/")
