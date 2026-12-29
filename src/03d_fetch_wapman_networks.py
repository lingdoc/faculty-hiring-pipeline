import argparse
import io
import zipfile
from pathlib import Path
import pandas as pd
import requests

RAW_DIR = Path("data/raw/wapman")
PROCESSED_DIR = Path("data/processed")
RAW_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

ZENODO_HOST = "zenodo.org"
ZENODO_PATH = "/records/22099839/files/us-faculty-hiring-networks-v2026.08.zip"

def fetch_wapman_dataset(force: bool = False) -> dict[str, pd.DataFrame]:
    """
    Downloads and extracts the v2026.08 release of Wapman et al. (Nature 2022 / updated Aug 2026)
    covering 295,089 U.S. tenure-track faculty across 122 academic networks.
    """
    target_files = {
        "institution_stats": "institution-stats.csv",
        "edge_lists": "edge-lists.csv",
        "network_stats": "stats.csv",
    }

    all_exist = all((PROCESSED_DIR / f"wapman_{k}.parquet").exists() for k in target_files)
    if all_exist and not force:
        print("Skipping Wapman et al. fetch: processed Parquet files already exist (use --force to refresh).")
        return {k: pd.read_parquet(PROCESSED_DIR / f"wapman_{k}.parquet") for k in target_files}

    zip_path = RAW_DIR / "us-faculty-hiring-networks-v2026.08.zip"
    if zip_path.exists() and not force:
        print(f"Using cached {zip_path} ...")
        raw_bytes = zip_path.read_bytes()
    else:
        url = f"https://{ZENODO_HOST}{ZENODO_PATH}"
        print(f"Fetching {url} ...")
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        raw_bytes = resp.content
        zip_path.write_bytes(raw_bytes)

    tables = {}
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        names = zf.namelist()
        for key, csv_suffix in target_files.items():
            matched = next((n for n in names if n.endswith(f"/{csv_suffix}")), None)
            if not matched:
                raise FileNotFoundError(f"Could not find {csv_suffix} inside Wapman archive: {names}")
            print(f"Extracting {matched} ...")
            with zf.open(matched) as f:
                df = pd.read_csv(f, low_memory=False)
            out_path = PROCESSED_DIR / f"wapman_{key}.parquet"
            df.to_parquet(out_path, index=False)
            tables[key] = df
            print(f"Saved {len(df):,} rows -> {out_path}")

    # Sanity preview: Top 10 Sociology departments by OrdinalPrestigeRank
    inst_df = tables["institution_stats"]
    if "TaxonomyValue" in inst_df.columns and "OrdinalPrestigeRank" in inst_df.columns:
        soc = inst_df[inst_df["TaxonomyValue"] == "Sociology"].sort_values("OrdinalPrestigeRank").head(10)
        if not soc.empty:
            cols = [c for c in ["OrdinalPrestigeRank", "InstitutionName", "ProductionRank", "NonAttritedFaculty", "AttritedFaculty"] if c in soc.columns]
            print("\n=== Wapman et al. Top 10 Sociology Departments by Prestige Rank ===")
            print(soc[cols].to_string(index=False))

    return tables

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Re-download Wapman et al. archive from Zenodo")
    args = parser.parse_args()
    fetch_wapman_dataset(force=args.force)
