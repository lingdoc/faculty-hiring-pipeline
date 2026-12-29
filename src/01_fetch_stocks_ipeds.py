import argparse
import io
import zipfile
from pathlib import Path
import pandas as pd
import requests

RAW_DIR = Path("data/raw/ipeds")
PROCESSED_DIR = Path("data/processed")
RAW_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (academic-hiring-stocks-flows replication pipeline)"
}

BASE_HOST = "nces.ed.gov"
BASE_PATH = "/ipeds/datacenter/data"

def download_and_extract_ipeds_zip(file_code: str, force: bool = False) -> pd.DataFrame:
    """
    Loads an IPEDS ZIP from local cache if present (unless force=True),
    otherwise downloads from NCES and caches to data/raw/ipeds/.
    """
    zip_path = RAW_DIR / f"{file_code}.zip"

    if zip_path.exists() and not force:
        print(f"Using cached {zip_path} ...")
        raw_bytes = zip_path.read_bytes()
    else:
        url = f"https://{BASE_HOST}{BASE_PATH}/{file_code}.zip"
        print(f"Fetching {url} ...")
        resp = requests.get(url, headers=HEADERS, timeout=60)
        resp.raise_for_status()
        raw_bytes = resp.content
        zip_path.write_bytes(raw_bytes)

    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if not csv_names:
            raise FileNotFoundError(f"No CSV found inside {file_code}.zip")
        target_csv = sorted(csv_names, key=lambda s: ("_rv" not in s.lower(), s))[0]
        print(f"Extracting {target_csv} ...")
        with zf.open(target_csv) as f:
            df = pd.read_csv(f, encoding="latin1", low_memory=False)

    df.columns = [c.strip().lower() for c in df.columns]
    return df

def fetch_ipeds_stocks_and_hires(year: int = 2023, force: bool = False) -> None:
    datasets = {
        "faculty_stocks": f"S{year}_IS",
        "new_hires": f"S{year}_NH",
        "directory": f"HD{year}",
    }

    for label, code in datasets.items():
        out_path = PROCESSED_DIR / f"ipeds_{label}_{year}.parquet"
        if out_path.exists() and not force:
            print(f"Skipping {label}: {out_path} already exists (use --force to refresh).\n")
            continue

        df = download_and_extract_ipeds_zip(code, force=force)
        df.to_parquet(out_path, index=False)
        print(f"Saved {len(df):,} rows -> {out_path}\n")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, default=2023)
    parser.add_argument("--force", action="store_true", help="Re-download and overwrite cached files")
    args = parser.parse_args()
    fetch_ipeds_stocks_and_hires(year=args.year, force=args.force)
