import argparse
import os
import time
from collections import defaultdict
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

def get_with_visible_backoff(url: str, params: dict, max_tries: int = 5) -> dict:
    for attempt in range(1, max_tries + 1):
        resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code in (429, 500, 502, 503, 504):
            wait = int(resp.headers.get("Retry-After", 2 ** attempt))
            tqdm.write(f"OpenAlex rate limit ({resp.status_code}); waiting {wait}s (attempt {attempt}/{max_tries})...")
            time.sleep(wait)
            continue
        resp.raise_for_status()
    raise RuntimeError(f"Failed after {max_tries} attempts: {url}")

def fetch_batch_prehire_metrics(author_ids: list[str], cutoff_year: int) -> dict[str, dict]:
    """
    Fetches pre-hire works for up to 25 authors in a single paginated OpenAlex query
    (author.id:ID1|ID2|...,publication_year:<cutoff_year), cutting API calls by ~95%.
    """
    clean_ids = [aid.split("/")[-1] for aid in author_ids]
    target_set = set(clean_ids)
    works_by_author = defaultdict(list)

    id_filter = "|".join(clean_ids)
    works_url = f"{OA_BASE}/works"
    cursor = "*"

    while cursor:
        params = {
            "filter": f"author.id:{id_filter},publication_year:<{cutoff_year}",
            "per-page": 200,
            "cursor": cursor,
        }
        if API_KEY:
            params["api_key"] = API_KEY

        payload = get_with_visible_backoff(works_url, params)
        for w in payload.get("results", []):
            for auth in w.get("authorships", []):
                aid = ((auth.get("author") or {}).get("id") or "").split("/")[-1]
                if aid in target_set:
                    works_by_author[aid].append(w)

        cursor = payload.get("meta", {}).get("next_cursor")
        time.sleep(0.15)

    results = {}
    for cid in clean_ids:
        works = works_by_author[cid]
        articles = [w for w in works if w.get("type") in ("article", "preprint")]
        books = [w for w in works if w.get("type") in ("book", "book-chapter", "monograph")]
        solo_works = sum(1 for w in works if len(w.get("authorships", [])) == 1)
        first_author_works = sum(
            1 for w in works
            if any(
                a.get("author_position") == "first"
                and ((a.get("author") or {}).get("id") or "").endswith(cid)
                for a in w.get("authorships", [])
            )
        )
        total_citations = sum(w.get("cited_by_count") or 0 for w in works)
        grants_linked = sum(len(w.get("grants") or []) for w in works)

        results[cid] = {
            "openalex_id": cid,
            "cutoff_year": cutoff_year,
            "prehire_total_works": len(works),
            "prehire_articles": len(articles),
            "prehire_books_chapters": len(books),
            "prehire_solo_works": solo_works,
            "prehire_first_author_works": first_author_works,
            "prehire_citations": total_citations,
            "prehire_grants_linked": grants_linked,
        }
    return results

def build_merit_table(force: bool = False, batch_size: int = 25) -> pd.DataFrame:
    out_path = PROCESSED_DIR / "openalex_prehire_merit.parquet"
    if out_path.exists() and not force:
        print(f"Skipping pre-hire merit fetch: {out_path} already exists (use --force to refresh).")
        return pd.read_parquet(out_path)

    verified_path = PROCESSED_DIR / "openalex_verified_cohort.parquet"
    discovered_path = PROCESSED_DIR / "openalex_discovered_cohort.parquet"
    cohort_path = verified_path if verified_path.exists() else discovered_path
    print(f"Loading cohort from {cohort_path} ...")

    cohort_df = pd.read_parquet(cohort_path)
    if "discipline" not in cohort_df.columns:
        cohort_df["discipline"] = "Sociology_PoliSci"

    if "hire_year_final" in cohort_df.columns:
        cohort_df["target_cutoff_year"] = cohort_df["hire_year_final"].astype(int)
    elif "inferred_hire_year" in cohort_df.columns:
        cohort_df["target_cutoff_year"] = cohort_df["inferred_hire_year"].astype(int)
    else:
        cohort_df["target_cutoff_year"] = 2024

    # Exclude pre-2019 senior hires caught via ORCID historical employment
    cohort_df = cohort_df[cohort_df["target_cutoff_year"] >= 2019].copy()

    # Build batches grouped by cutoff_year
    batches = []
    for cutoff_yr, grp in cohort_df.groupby("target_cutoff_year"):
        ids = grp["openalex_id"].unique().tolist()
        for i in range(0, len(ids), batch_size):
            batches.append((int(cutoff_yr), ids[i : i + batch_size]))

    metrics_cache = {}
    for cutoff_yr, id_batch in tqdm(batches, desc="Fetching pre-hire batches", unit="batch"):
        batch_res = fetch_batch_prehire_metrics(id_batch, cutoff_yr)
        for cid, m in batch_res.items():
            metrics_cache[(cid, cutoff_yr)] = m

    rows = []
    for row in cohort_df.itertuples(index=False):
        m = metrics_cache[(row.openalex_id, int(row.target_cutoff_year))].copy()
        m["discipline"] = row.discipline
        rows.append(m)

    merit_df = pd.DataFrame(rows).drop_duplicates(subset=["openalex_id", "discipline"])

    for col in ["prehire_articles", "prehire_books_chapters", "prehire_citations", "prehire_grants_linked"]:
        grp = merit_df.groupby(["discipline", "cutoff_year"])[col]
        merit_df[f"{col}_z"] = (merit_df[col] - grp.transform("mean")) / grp.transform("std").replace(0, 1)

    merged = (
        cohort_df.merge(merit_df, on=["openalex_id", "discipline"], how="left")
        .drop_duplicates(subset=["openalex_id", "discipline"])
    )
    merged.to_parquet(out_path, index=False)
    print(f"Saved {len(merged):,} merged cohort + pre-hire merit records -> {out_path}")
    return merged

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Rebuild merit table from OpenAlex")
    args = parser.parse_args()
    build_merit_table(force=args.force)
