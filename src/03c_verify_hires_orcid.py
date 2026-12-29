import argparse
import os
import time
from pathlib import Path
import pandas as pd
import requests
from tqdm import tqdm

RAW_DIR = Path("data/raw")
PROCESSED_DIR = Path("data/processed")
RAW_DIR.mkdir(parents=True, exist_ok=True)

OA_HOST = "api.openalex.org"
OA_BASE = f"https://{OA_HOST}"
ORCID_HOST = "pub.orcid.org"
ORCID_BASE = f"https://{ORCID_HOST}/v3.0"

API_KEY = os.getenv("OPENALEX_API_KEY", "").strip()
OA_HEADERS = {"User-Agent": "mailto:academic-hiring-replication@example.org"}
ORCID_HEADERS = {"Accept": "application/json"}

TENURE_TRACK_KEYWORDS = (
    "assistant professor",
    "asst professor",
    "asst. professor",
    "tenure-track",
    "tenure track",
)

def fetch_orcid_for_openalex(openalex_id: str) -> str | None:
    params = {"api_key": API_KEY} if API_KEY else {}
    resp = requests.get(f"{OA_BASE}/authors/{openalex_id}", params=params, headers=OA_HEADERS, timeout=20)
    if resp.status_code != 200:
        return None
    orcid_url = resp.json().get("orcid")
    return orcid_url.split("/")[-1] if orcid_url else None

def fetch_verified_asst_prof_hire(orcid_id: str) -> dict:
    """
    Queries ORCID public employment records for an explicit Assistant Professor start year.
    """
    try:
        resp = requests.get(f"{ORCID_BASE}/{orcid_id}/employments", headers=ORCID_HEADERS, timeout=20)
    except requests.RequestException:
        return {"verified_tt_hire": False, "verified_hire_year": None, "verified_employer": None, "verified_role": None}

    if resp.status_code != 200:
        return {"verified_tt_hire": False, "verified_hire_year": None, "verified_employer": None, "verified_role": None}

    groups = resp.json().get("affiliation-group") or []
    matches = []
    for grp in groups:
        for summary in (grp.get("summaries") or []):
            emp = summary.get("employment-summary") or {}
            role = (emp.get("role-title") or "").strip()
            role_lower = role.lower()
            if any(k in role_lower for k in TENURE_TRACK_KEYWORDS):
                start_year = ((emp.get("start-date") or {}).get("year") or {}).get("value")
                org_name = (emp.get("organization") or {}).get("name")
                if start_year:
                    matches.append({
                        "verified_hire_year": int(start_year),
                        "verified_employer": org_name,
                        "verified_role": role,
                    })

    if not matches:
        return {"verified_tt_hire": False, "verified_hire_year": None, "verified_employer": None, "verified_role": None}

    earliest = sorted(matches, key=lambda x: x["verified_hire_year"])[0]
    return {"verified_tt_hire": True, **earliest}

def verify_cohort_hires(force: bool = False) -> pd.DataFrame:
    out_path = PROCESSED_DIR / "openalex_verified_cohort.parquet"
    cache_path = RAW_DIR / "orcid_employment_cache.parquet"

    if out_path.exists() and not force:
        print(f"Skipping ORCID hire verification: {out_path} already exists (use --force to refresh).")
        return pd.read_parquet(out_path)

    cohort_path = PROCESSED_DIR / "openalex_discovered_cohort.parquet"
    df = pd.read_parquet(cohort_path)

    # Load incremental ORCID cache if available
    emp_cache = {}
    if cache_path.exists():
        cached_df = pd.read_parquet(cache_path)
        for r in cached_df.to_dict(orient="records"):
            emp_cache[r["openalex_id"]] = r

    has_pre_orcid = "orcid" in df.columns
    unique_scholars = df[["openalex_id", "orcid"]].drop_duplicates("openalex_id") if has_pre_orcid else df[["openalex_id"]].drop_duplicates("openalex_id")

    for idx, row in enumerate(
        tqdm(unique_scholars.itertuples(index=False), total=len(unique_scholars), desc="Verifying hires via ORCID", unit="scholar"),
        start=1,
    ):
        aid = row.openalex_id
        if aid in emp_cache:
            continue

        orcid = row.orcid if has_pre_orcid else fetch_orcid_for_openalex(aid)
        if pd.notna(orcid) and orcid:
            info = fetch_verified_asst_prof_hire(str(orcid))
            time.sleep(0.08)
        else:
            orcid = None
            info = {"verified_tt_hire": False, "verified_hire_year": None, "verified_employer": None, "verified_role": None}

        info["openalex_id"] = aid
        info["orcid"] = orcid
        emp_cache[aid] = info

        if idx % 100 == 0:
            pd.DataFrame(list(emp_cache.values())).to_parquet(cache_path, index=False)

    pd.DataFrame(list(emp_cache.values())).to_parquet(cache_path, index=False)

    ver_df = pd.DataFrame(list(emp_cache.values()))
    base_df = df.drop(columns=["orcid"]) if has_pre_orcid else df
    merged = base_df.merge(ver_df, on="openalex_id", how="left")
    merged["hire_year_final"] = merged["verified_hire_year"].fillna(merged["inferred_hire_year"]).astype(int)

    merged.to_parquet(out_path, index=False)

    n_orcid = merged["orcid"].notna().sum()
    n_verified = merged["verified_tt_hire"].sum()
    print(f"\nMatched {n_orcid}/{len(merged)} scholars to ORCID; found {n_verified} verified Assistant Professor hires -> {out_path}")
    return merged

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Rebuild verified cohort (uses incremental ORCID cache)")
    args = parser.parse_args()
    verify_cohort_hires(force=args.force)
