import io
import sys
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup

PAGE_URL = (
    "https://www.transit.dot.gov/ntd/data-product/monthly-module-adjusted-data-release"
)
OUT_DIR = Path("data/dashboard_data")
PARQUET_PATH = OUT_DIR / "monthly_ridership_sheet2.parquet"
SOURCE_PATH = OUT_DIR / "source_url.txt"  # remembers the last file processed

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
}


def find_xlsx_url() -> str:
    resp = requests.get(PAGE_URL, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    links = [
        urljoin(PAGE_URL, a["href"])
        for a in soup.find_all("a", href=True)
        if a["href"].lower().split("?")[0].endswith(".xlsx")
    ]
    if not links:
        sys.exit("No .xlsx link found on the page; the layout may have changed.")
    return links[0]


def clean_for_parquet(df: pd.DataFrame) -> pd.DataFrame:
    # Parquet needs string column names
    df.columns = [str(c) for c in df.columns]
    # Mixed-type object columns (e.g. numbers + text notes) break pyarrow,
    # so coerce those to strings.
    for col in df.select_dtypes(include="object").columns:
        df[col] = df[col].map(lambda v: v if pd.isna(v) else str(v))
    return df


def main():
    OUT_DIR.mkdir(exist_ok=True)
    url = find_xlsx_url()
    print(f"Latest file: {url}")

    if (
        SOURCE_PATH.exists()
        and SOURCE_PATH.read_text().strip() == url
        and PARQUET_PATH.exists()
    ):
        print("File unchanged since last run; nothing to do.")
        return

    resp = requests.get(url, headers=HEADERS, timeout=300)
    resp.raise_for_status()

    # sheet_name=1 -> second sheet (0-indexed)
    df = pd.read_excel(io.BytesIO(resp.content), sheet_name=1, engine="openpyxl")
    df = clean_for_parquet(df)
    df.to_parquet(PARQUET_PATH, index=False, engine="pyarrow")
    SOURCE_PATH.write_text(url + "\n")

    print(f"Saved {len(df):,} rows x {df.shape[1]} cols to {PARQUET_PATH}")


if __name__ == "__main__":
    main()
