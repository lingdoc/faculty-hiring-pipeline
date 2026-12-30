import difflib
import json
import re
from pathlib import Path
import pandas as pd
from scipy import stats

RAW_DIR = Path("data/raw")
PROCESSED_DIR = Path("data/processed")
REPORTS_DIR = Path("reports")
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

OA_DISC_TO_CIPS = {
    "Sociology_PoliSci": ["45.1101", "45.1001"],
    "Economics": ["45.0601"],
    "Psychology": ["42.0101"],
    "Computer_Science": ["11.0701"],
    "Biology": ["26.0101"],
    "Linguistics": ["16.0102"],
    "History": ["54.0101"],
    "Philosophy": ["38.0101"],
    "Literature": ["23.0101"],
}

# Common shorthand names in Wapman/OpenAlex -> official IPEDS instnm
INST_ALIASES = {
    "harvard": "Harvard University",
    "stanford": "Stanford University",
    "princeton": "Princeton University",
    "mit": "Massachusetts Institute of Technology",
    "uc berkeley": "University of California-Berkeley",
    "ucla": "University of California-Los Angeles",
    "ucsd": "University of California-San Diego",
    "uc davis": "University of California-Davis",
    "uc irvine": "University of California-Irvine",
    "uc santa barbara": "University of California-Santa Barbara",
    "university of michigan": "University of Michigan-Ann Arbor",
    "columbia": "Columbia University in the City of New York",
    "university of wisconsin-madison": "University of Wisconsin-Madison",
    "university of illinois urbana-champaign": "University of Illinois Urbana-Champaign",
    "uiuc": "University of Illinois Urbana-Champaign",
    "ut austin": "The University of Texas at Austin",
    "university of texas at austin": "The University of Texas at Austin",
    "unc chapel hill": "University of North Carolina at Chapel Hill",
    "upenn": "University of Pennsylvania",
    "university of pennsylvania": "University of Pennsylvania",
    "nyu": "New York University",
    "new york university": "New York University",
    "usc": "University of Southern California",
    "ohio state": "Ohio State University-Main Campus",
    "penn state": "Pennsylvania State University-Main Campus",
    "indiana university": "Indiana University-Bloomington",
    "university of minnesota": "University of Minnesota-Twin Cities",
    "university of washington": "University of Washington-Seattle Campus",
    "university of maryland": "University of Maryland-College Park",
    "rutgers": "Rutgers University-New Brunswick",
    "texas a&m": "Texas A & M University-College Station",
    "purdue": "Purdue University-Main Campus",
}

def normalize_name(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", " ", s.lower()).strip()

EXPANDED_ALIASES = {
    **INST_ALIASES,
    "yale": "Yale University",
    "duke": "Duke University",
    "cornell": "Cornell University",
    "brown": "Brown University",
    "dartmouth": "Dartmouth College",
    "northwestern": "Northwestern University",
    "university of chicago": "University of Chicago",
    "uchicago": "University of Chicago",
    "johns hopkins": "Johns Hopkins University",
    "caltech": "California Institute of Technology",
    "california institute of technology": "California Institute of Technology",
    "georgia tech": "Georgia Institute of Technology-Main Campus",
    "georgia institute of technology": "Georgia Institute of Technology-Main Campus",
    "carnegie mellon": "Carnegie Mellon University",
    "cmu": "Carnegie Mellon University",
    "washington university in st. louis": "Washington University in St Louis",
    "washu": "Washington University in St Louis",
    "university of virginia": "University of Virginia-Main Campus",
    "uva": "University of Virginia-Main Campus",
    "vanderbilt": "Vanderbilt University",
    "rice": "Rice University",
    "emory": "Emory University",
    "georgetown": "Georgetown University",
    "boston university": "Boston University",
    "northeastern": "Northeastern University",
    "tufts": "Tufts University",
    "university of rochester": "University of Rochester",
    "university of pittsburgh": "University of Pittsburgh-Pittsburgh Campus",
    "michigan state": "Michigan State University",
    "university of florida": "University of Florida",
    "university of arizona": "University of Arizona",
    "arizona state": "Arizona State University Campus Immersion",
    "university of colorado boulder": "University of Colorado Boulder",
    "cu boulder": "University of Colorado Boulder",
    "university of utah": "The University of Utah",
    "university of iowa": "University of Iowa",
    "university of massachusetts amherst": "University of Massachusetts-Amherst",
    "umass amherst": "University of Massachusetts-Amherst",
    "stony brook": "Stony Brook University",
    "suny stony brook": "Stony Brook University",
    "university at buffalo": "University at Buffalo",
    "cuny graduate center": "CUNY Graduate School and University Center",
    "uc santa cruz": "University of California-Santa Cruz",
    "uc riverside": "University of California-Riverside",
    "university of oregon": "University of Oregon",
    "university of notre dame": "University of Notre Dame",
    "florida state": "Florida State University",
    "uc san diego": "University of California-San Diego",
    "uconn": "University of Connecticut",
    "unc": "University of North Carolina at Chapel Hill",
    "uw": "University of Washington-Seattle Campus",
}

def build_inst_to_unitid_map(hd_df: pd.DataFrame, seed_names: list[str]) -> dict[str, int]:
    """
    Matches seed university names from OpenAlex/Wapman to IPEDS unitid codes using:
      1. Curated alias dictionary (EXPANDED_ALIASES)
      2. Exact case-insensitive IPEDS instnm match
      3. Normalized substring / Jaccard word overlap + difflib fallback
    """
    hd_4yr = hd_df[hd_df["iclevel"] == 1].copy() if "iclevel" in hd_df.columns else hd_df.copy()
    exact_lookup = {row.instnm.lower(): int(row.unitid) for row in hd_4yr.itertuples(index=False)}
    norm_lookup = {normalize_name(row.instnm): int(row.unitid) for row in hd_4yr.itertuples(index=False)}
    all_norm_names = list(norm_lookup.keys())

    matched = {}
    for name in seed_names:
        low = name.lower().strip()
        if low in EXPANDED_ALIASES and EXPANDED_ALIASES[low].lower() in exact_lookup:
            matched[name] = exact_lookup[EXPANDED_ALIASES[low].lower()]
            continue
        if low in exact_lookup:
            matched[name] = exact_lookup[low]
            continue

        norm = normalize_name(name)
        if norm in norm_lookup:
            matched[name] = norm_lookup[norm]
            continue

        # Check prefix/substring match (e.g., "University of Florida" -> "university of florida")
        prefix_hits = [k for k in all_norm_names if k.startswith(norm + " ") or norm.startswith(k + " ")]
        if len(prefix_hits) == 1:
            matched[name] = norm_lookup[prefix_hits[0]]
            continue

        close = difflib.get_close_matches(norm, all_norm_names, n=1, cutoff=0.72)
        if close:
            matched[name] = norm_lookup[close[0]]

    unmatched = [n for n in seed_names if n not in matched]
    print(f"Matched {len(matched)}/{len(seed_names)} seed universities to IPEDS unitid codes.")
    if unmatched:
        print(f"Unmatched ({len(unmatched)}): {unmatched}")

    return matched

def load_multiyear_dept_phd_demographics(years: range = range(2019, 2024)) -> pd.DataFrame:
    """
    Aggregates 2019-2023 IPEDS Ph.D. completions by (unitid, discipline) and computes
    self-reported domestic race shares + international Ph.D. share.
    """
    dfs = []
    for yr in years:
        p = PROCESSED_DIR / f"ipeds_phd_pool_{yr}.parquet"
        if p.exists():
            dfs.append(pd.read_parquet(p))
    if not dfs:
        raise FileNotFoundError("No ipeds_phd_pool_*.parquet files found. Run step 02/05 first.")

    phds = pd.concat(dfs, ignore_index=True)

    # Map CIP codes back to OpenAlex discipline buckets
    cip_to_oa = {}
    for oa_disc, cips in OA_DISC_TO_CIPS.items():
        for c in cips:
            cip_to_oa[c] = oa_disc

    phds["oa_discipline"] = phds["cipcode"].map(cip_to_oa)
    phds = phds.dropna(subset=["oa_discipline"]).copy()

    race_pairs = {
        "aian": ("caianm", "caianw"),
        "asian": ("casiam", "casiaw"),
        "black": ("cbkaam", "cbkaaw"),
        "hispanic": ("chispm", "chispw"),
        "nhpi": ("cnhpim", "cnhpiw"),
        "white": ("cwhitm", "cwhitw"),
        "two_or_more": ("c2morm", "c2morw"),
        "nonresident": ("cnralm", "cnralw"),
    }

    for grp, (m_col, w_col) in race_pairs.items():
        phds[grp] = phds[m_col].fillna(0) + phds[w_col].fillna(0)

    agg_cols = list(race_pairs.keys())
    dept = phds.groupby(["unitid", "oa_discipline"], as_index=False)[agg_cols].sum()

    dom_cols = ["aian", "asian", "black", "hispanic", "nhpi", "white", "two_or_more"]
    dept["dept_dom_known_phds_19_23"] = dept[dom_cols].sum(axis=1)
    dept["dept_total_phds_19_23"] = dept["dept_dom_known_phds_19_23"] + dept["nonresident"]

    # Keep departments with at least 5 domestic known-race Ph.D.s over 2019-2023 for stable shares
    dept = dept[dept["dept_dom_known_phds_19_23"] >= 5].copy()

    dept["dept_urm_share_pct"] = (
        (dept["black"] + dept["hispanic"] + dept["aian"] + dept["nhpi"])
        / dept["dept_dom_known_phds_19_23"]
        * 100
    ).round(2)
    dept["dept_black_share_pct"] = (dept["black"] / dept["dept_dom_known_phds_19_23"] * 100).round(2)
    dept["dept_hispanic_share_pct"] = (dept["hispanic"] / dept["dept_dom_known_phds_19_23"] * 100).round(2)
    dept["dept_asian_share_pct"] = (dept["asian"] / dept["dept_dom_known_phds_19_23"] * 100).round(2)
    dept["dept_white_share_pct"] = (dept["white"] / dept["dept_dom_known_phds_19_23"] * 100).round(2)
    dept["dept_intl_share_pct"] = (dept["nonresident"] / dept["dept_total_phds_19_23"] * 100).round(2)

    return dept[[
        "unitid",
        "oa_discipline",
        "dept_total_phds_19_23",
        "dept_dom_known_phds_19_23",
        "dept_urm_share_pct",
        "dept_black_share_pct",
        "dept_hispanic_share_pct",
        "dept_asian_share_pct",
        "dept_white_share_pct",
        "dept_intl_share_pct",
    ]]

def run_cohort_ipeds_join() -> pd.DataFrame:
    cohort = pd.read_parquet(PROCESSED_DIR / "openalex_prehire_merit.parquet")
    hd = pd.read_parquet(PROCESSED_DIR / "ipeds_directory_2023.parquet")

    # Recover seed_institution_name if running on an older cached cohort without that column
    if "seed_institution_name" not in cohort.columns:
        cache_file = RAW_DIR / "wapman_openalex_inst_cache.json"
        if cache_file.exists():
            id_to_name = {v: k for k, v in json.loads(cache_file.read_text()).items() if v}
            cohort["seed_institution_name"] = cohort["seed_institution_id"].map(id_to_name)
        else:
            raise ValueError("seed_institution_name missing; re-run 03b_discover_cohort_openalex.py.")

    seed_names = sorted(cohort["seed_institution_name"].dropna().unique().tolist())
    name_to_unitid = build_inst_to_unitid_map(hd, seed_names)
    print(f"Matched {len(name_to_unitid)}/{len(seed_names)} seed universities to IPEDS unitid codes.")

    cohort["unitid"] = cohort["seed_institution_name"].map(name_to_unitid)
    dept_demo = load_multiyear_dept_phd_demographics()

    joined = cohort.merge(
        dept_demo,
        left_on=["unitid", "discipline"],
        right_on=["unitid", "oa_discipline"],
        how="inner",
    )
    out_parquet = PROCESSED_DIR / "cohort_with_ipeds_demographics.parquet"
    joined.to_parquet(out_parquet, index=False)
    print(f"Joined {len(joined):,}/{len(cohort):,} candidate records to department IPEDS demographics -> {out_parquet}")

    # Compare outcomes across top vs. bottom half of department URM share within each discipline
    joined["high_urm_cohort"] = joined["dept_urm_share_pct"] >= joined.groupby("discipline")["dept_urm_share_pct"].transform("median")

    rows = []
    for disc, grp in joined.groupby("discipline"):
        if len(grp) < 30:
            continue
        r_tt, p_tt = stats.spearmanr(grp["dept_urm_share_pct"], grp["verified_tt_hire"].astype(int))
        r_move, p_move = stats.spearmanr(grp["dept_urm_share_pct"], grp["transitioned_to_university"].astype(int))
        r_art, p_art = stats.spearmanr(grp["dept_urm_share_pct"], grp["prehire_articles"])

        hi = grp[grp["high_urm_cohort"] == True]
        lo = grp[grp["high_urm_cohort"] == False]

        rows.append({
            "discipline": disc,
            "n_candidates": len(grp),
            "median_dept_urm_pct": round(grp["dept_urm_share_pct"].median(), 1),
            "tt_hire_rate_high_urm_pct": round(hi["verified_tt_hire"].mean() * 100, 1),
            "tt_hire_rate_low_urm_pct": round(lo["verified_tt_hire"].mean() * 100, 1),
            "urm_vs_tt_hire_rho": round(r_tt, 3),
            "urm_vs_tt_hire_p": round(p_tt, 4),
            "urm_vs_articles_rho": round(r_art, 3),
            "urm_vs_articles_p": round(p_art, 4),
        })

    audit_df = pd.DataFrame(rows).sort_values("discipline")
    audit_csv = REPORTS_DIR / "cohort_ipeds_demographic_exposure.csv"
    audit_df.to_csv(audit_csv, index=False)

    print("\n=== Department-Cohort IPEDS URM Share vs. Placement Rate & Output ===")
    print(audit_df.to_string(index=False))
    return joined

if __name__ == "__main__":
    run_cohort_ipeds_join()
