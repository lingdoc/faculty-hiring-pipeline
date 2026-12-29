import argparse
import json
import os
import time
from pathlib import Path
import pandas as pd
import requests
from tqdm import tqdm

RAW_DIR = Path("data/raw")
PROCESSED_DIR = Path("data/processed")
RAW_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

OA_HOST = "api.openalex.org"
OA_BASE = f"https://{OA_HOST}"
API_KEY = os.getenv("OPENALEX_API_KEY", "").strip()
HEADERS = {"User-Agent": "mailto:academic-hiring-replication@example.org"}

DISCIPLINE_SUBFIELDS = {
    "Sociology_PoliSci": "3312",   # Sociology and Political Science
    "Economics": "2002",           # Economics and Econometrics
    "Psychology": "3200",          # General Psychology
    "Computer_Science": "1706",    # Computer Science Applications
    "Biology": "1312",             # Molecular Biology / Biological Sciences
    "Linguistics": "1203",         # Language and Linguistics
    "History": "1202",             # History
    "Philosophy": "1211",          # Philosophy
    "Literature": "1208",          # Literature and Literary Theory
}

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

FALLBACK_INSTITUTIONS = {
    "Harvard University": "I136199984",
    "University of California, Berkeley": "I95457486",
    "University of Michigan": "I27837315",
    "Princeton University": "I20089843",
    "Stanford University": "I97018004",
}

def get_with_backoff(url: str, params: dict, max_tries: int = 5) -> dict:
    if API_KEY:
        params = {**params, "api_key": API_KEY}
    for attempt in range(1, max_tries + 1):
        resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code in (429, 500, 502, 503, 504):
            wait = int(resp.headers.get("Retry-After", 2 ** attempt))
            if wait > 120:
                raise RuntimeError(
                    f"OpenAlex daily anonymous credit limit reached (Retry-After={wait}s). "
                    "Set OPENALEX_API_KEY in your environment."
                )
            tqdm.write(f"OpenAlex rate limit ({resp.status_code}); waiting {wait}s...")
            time.sleep(wait)
            continue
        resp.raise_for_status()
    raise RuntimeError(f"Failed after {max_tries} attempts: {url}")

def get_top_seed_institutions(discipline: str, top_n: int = 25) -> dict[str, str]:
    """
    Selects the top_n Ph.D.-producing departments by ProductionRank from Wapman et al.
    and caches their resolved OpenAlex Institution IDs.
    """
    wapman_path = PROCESSED_DIR / "wapman_institution_stats.parquet"
    if not wapman_path.exists():
        return FALLBACK_INSTITUTIONS

    cache_file = RAW_DIR / "wapman_openalex_inst_cache.json"
    id_cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}

    w_df = pd.read_parquet(wapman_path)
    tax = WAPMAN_TAXONOMY_MAP.get(discipline, discipline)
    top_names = (
        w_df[w_df["TaxonomyValue"] == tax]
        .dropna(subset=["ProductionRank"])
        .sort_values("ProductionRank")
        .head(top_n)["InstitutionName"]
        .tolist()
    )

    resolved = {}
    updated = False
    for name in top_names:
        if name not in id_cache:
            payload = get_with_backoff(
                f"{OA_BASE}/institutions",
                {"search": name, "filter": "country_code:US,type:education", "per-page": 1},
            )
            results = payload.get("results", [])
            id_cache[name] = results[0]["id"].split("/")[-1] if results else None
            updated = True
            time.sleep(0.08)
        if id_cache[name]:
            resolved[name] = id_cache[name]

    if updated:
        cache_file.write_text(json.dumps(id_cache, indent=2))
    return resolved

def discover_cohort_from_works(
    institution_id: str,
    institution_name: str,
    discipline: str,
    subfield_id: str,
    pub_year_range: str = "2019-2023",
    max_works: int = 120,
) -> pd.DataFrame:
    clean_inst = institution_id.split("/")[-1]
    payload = get_with_backoff(
        f"{OA_BASE}/works",
        {
            "filter": (
                f"authorships.institutions.id:{clean_inst},"
                f"primary_topic.subfield.id:{subfield_id},"
                f"publication_year:{pub_year_range}"
            ),
            "per-page": min(max_works, 200),
        },
    )
    works = payload.get("results", [])

    candidate_ids = set()
    for w in works:
        for auth in w.get("authorships", []):
            inst_ids = [
                (i.get("id") or "").split("/")[-1]
                for i in (auth.get("institutions") or [])
            ]
            aid = ((auth.get("author") or {}).get("id") or "").split("/")[-1]
            if aid and clean_inst in inst_ids:
                candidate_ids.add(aid)

    if not candidate_ids:
        return pd.DataFrame()

    records = []
    id_list = sorted(candidate_ids)[:100]
    for i in range(0, len(id_list), 50):
        batch = "|".join(id_list[i : i + 50])
        a_payload = get_with_backoff(
            f"{OA_BASE}/authors",
            {"filter": f"ids.openalex:{batch}", "per-page": 50},
        )
        for a in a_payload.get("results", []):
            works_count = a.get("works_count") or 0
            if not (1 <= works_count <= 25):
                continue

            seed_years = []
            other_edu_affils = []
            for af in (a.get("affiliations") or []):
                inst = af.get("institution") or {}
                inst_id = (inst.get("id") or "").split("/")[-1]
                inst_type = inst.get("type") or ""
                years = sorted(af.get("years") or [])
                if not years:
                    continue
                if inst_id == clean_inst:
                    seed_years.extend(years)
                elif inst_type == "education":
                    other_edu_affils.append({
                        "inst_name": inst.get("display_name"),
                        "first_year": years[0],
                    })

            seed_start = min(seed_years) if seed_years else 2019
            post_phd_moves = [
                x for x in other_edu_affils
                if x["first_year"] > seed_start and x["first_year"] >= 2020
            ]
            inferred_hire_year = min(x["first_year"] for x in post_phd_moves) if post_phd_moves else 2024
            orcid_raw = a.get("orcid")
            clean_orcid = orcid_raw.split("/")[-1] if orcid_raw else None

            records.append({
                "openalex_id": (a.get("id") or "").split("/")[-1],
                "orcid": clean_orcid,
                "display_name": a.get("display_name"),
                "seed_institution_id": clean_inst,
                "seed_institution_name": institution_name,
                "discipline": discipline,
                "works_count": works_count,
                "cited_by_count": a.get("cited_by_count") or 0,
                "transitioned_to_university": len(post_phd_moves) > 0,
                "inferred_hire_year": inferred_hire_year,
                "new_universities": "; ".join(x["inst_name"] for x in post_phd_moves if x["inst_name"]),
            })
        time.sleep(0.08)

    return pd.DataFrame(records)

def run_discovery(top_n: int = 25, force: bool = False) -> pd.DataFrame:
    out_path = PROCESSED_DIR / "openalex_discovered_cohort.parquet"
    if out_path.exists() and not force:
        print(f"Skipping cohort discovery: {out_path} already exists (use --force to refresh).")
        return pd.read_parquet(out_path)

    tasks = []
    for disc, subfield_id in DISCIPLINE_SUBFIELDS.items():
        seeds = get_top_seed_institutions(disc, top_n=top_n)
        for inst_name, inst_id in seeds.items():
            tasks.append((disc, subfield_id, inst_name, inst_id))

    dfs = []
    for disc, subfield_id, inst_name, inst_id in tqdm(
        tasks, desc=f"Discovering top-{top_n} cohorts", unit="dept"
    ):
        df_inst = discover_cohort_from_works(
            inst_id, institution_name=inst_name, discipline=disc, subfield_id=subfield_id
        )
        dfs.append(df_inst)

    cohort_df = pd.concat(dfs, ignore_index=True).drop_duplicates(subset=["openalex_id", "discipline"])
    cohort_df.to_parquet(out_path, index=False)

    print(f"\nSaved {len(cohort_df):,} total multi-discipline cohort records -> {out_path}")
    print(cohort_df.groupby("discipline")["transitioned_to_university"].value_counts().unstack(fill_value=0))
    return cohort_df

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--top-n", type=int, default=25, help="Top N Ph.D.-producing departments per field from Wapman et al.")
    parser.add_argument("--force", action="store_true", help="Re-query OpenAlex and overwrite cached cohort")
    args = parser.parse_args()
    run_discovery(top_n=args.top_n, force=args.force)
