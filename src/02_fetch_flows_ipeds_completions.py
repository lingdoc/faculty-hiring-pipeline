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

TARGET_CIPS = {
    "45.1101": "Sociology",
    "45.1001": "Political Science and Government",
    "45.0601": "Economics, General",
    "42.0101": "Psychology, General",
    "11.0701": "Computer Science",
    "26.0101": "Biology/Biological Sciences, General",
    "16.0102": "Linguistics",
    "54.0101": "History, General",
    "38.0101": "Philosophy",
    "23.0101": "English Language and Literature, General",
}

def fetch_phd_hiring_pool(year: int = 2023, cip_map: dict = TARGET_CIPS, force: bool = False) -> pd.DataFrame:
    """
    Extracts research doctorate recipients (awlevel == 17) across target disciplines
    from cached or freshly downloaded IPEDS Completions (C{year}_A).
    """
    out_path = PROCESSED_DIR / f"ipeds_phd_pool_{year}.parquet"
    if out_path.exists() and not force:
        print(f"Skipping Ph.D. pool extraction: {out_path} already exists (use --force to refresh).")
        return pd.read_parquet(out_path)

    file_code = f"C{year}_A"
    zip_path = RAW_DIR / f"{file_code}.zip"

    if zip_path.exists() and not force:
        print(f"Using cached {zip_path} ...")
        raw_bytes = zip_path.read_bytes()
    else:
        url = f"https://{BASE_HOST}{BASE_PATH}/{file_code}.zip"
        print(f"Fetching {url} ...")
        resp = requests.get(url, headers=HEADERS, timeout=90)
        resp.raise_for_status()
        raw_bytes = resp.content
        zip_path.write_bytes(raw_bytes)

    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        target_csv = sorted(csv_names, key=lambda s: ("_rv" not in s.lower(), s))[0]
        print(f"Extracting {target_csv} ...")
        with zf.open(target_csv) as f:
            df = pd.read_csv(f, dtype={"CIPCODE": str, "cipcode": str}, encoding="latin1", low_memory=False)

    df.columns = [c.strip().lower() for c in df.columns]
    df["cipcode"] = df["cipcode"].str.strip()

    phd_df = df[
        (df["awlevel"] == 17)
        & (df["majornum"] == 1)
        & (df["cipcode"].isin(cip_map.keys()))
    ].copy()

    phd_df["discipline"] = phd_df["cipcode"].map(cip_map)
    phd_df["year"] = year

    phd_df.to_parquet(out_path, index=False)
    print(f"Saved {len(phd_df):,} Ph.D. cohort rows -> {out_path}")
    return phd_df

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, default=2023)
    parser.add_argument("--force", action="store_true", help="Re-download and overwrite cached files")
    args = parser.parse_args()
    fetch_phd_hiring_pool(year=args.year, force=args.force)
