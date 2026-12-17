import os
import time

import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("DATA_GOV_API_KEY")
URL = "https://api.data.gov.in/resource/3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69"
HEADERS = {"User-Agent": "Mozilla/5.0"}

PAGE_SIZE = 100   # rows per request (page size, NOT the total)
MAX_ROWS = 300    # keep small while testing; set to None to fetch everything

RETRIES = 3       # how many times to retry a failed request
PAUSE = 1         # seconds to wait between requests


def fetch_page(offset):
    """Fetch one page of records, retrying if the request fails."""
    params = {
        "api-key": API_KEY,
        "format": "json",
        "limit": PAGE_SIZE,
        "offset": offset,
    }
    for attempt in range(1, RETRIES + 1):
        try:
            response = requests.get(URL, params=params, headers=HEADERS, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"Attempt {attempt}/{RETRIES} failed at offset {offset}: {e}")
            time.sleep(2 * attempt)
    raise RuntimeError(f"Could not fetch data at offset {offset} after {RETRIES} tries")


def extract():
    records = []
    offset = 0

    while True:
        data = fetch_page(offset)
        page = data.get("records", [])

        if not page:
            break

        records.extend(page)
        print(f"Fetched {len(records)} rows so far (total available: {data.get('total')})")

        if len(page) < PAGE_SIZE:
            break
        if MAX_ROWS and len(records) >= MAX_ROWS:
            records = records[:MAX_ROWS]
            break

        offset += PAGE_SIZE
        time.sleep(PAUSE)

    df = pd.DataFrame(records)

    # keep a raw copy before any cleaning
    os.makedirs("data", exist_ok=True)
    df.to_csv("data/raw_aqi.csv", index=False)

    return df


if __name__ == "__main__":
    df = extract()
    print(df.shape)
    print(df.head())
    print(df.columns.tolist())