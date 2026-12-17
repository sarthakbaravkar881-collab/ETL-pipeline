import pandas as pd

# CPCB breakpoints: (conc_low, conc_high, index_low, index_high)
BREAKPOINTS = {
    "PM2.5": [(0, 30, 0, 50), (31, 60, 51, 100), (61, 90, 101, 200),
              (91, 120, 201, 300), (121, 250, 301, 400), (251, 500, 401, 500)],
    "PM10":  [(0, 50, 0, 50), (51, 100, 51, 100), (101, 250, 101, 200),
              (251, 350, 201, 300), (351, 430, 301, 400), (431, 800, 401, 500)],
    "NO2":   [(0, 40, 0, 50), (41, 80, 51, 100), (81, 180, 101, 200),
              (181, 280, 201, 300), (281, 400, 301, 400), (401, 800, 401, 500)],
    "OZONE": [(0, 50, 0, 50), (51, 100, 51, 100), (101, 168, 101, 200),
              (169, 208, 201, 300), (209, 748, 301, 400), (749, 1000, 401, 500)],
    "CO":    [(0, 1, 0, 50), (1.1, 2, 51, 100), (2.1, 10, 101, 200),
              (10.1, 17, 201, 300), (17.1, 34, 301, 400), (34.1, 50, 401, 500)],
    "SO2":   [(0, 40, 0, 50), (41, 80, 51, 100), (81, 380, 101, 200),
              (381, 800, 201, 300), (801, 1600, 301, 400), (1601, 2400, 401, 500)],
    "NH3":   [(0, 200, 0, 50), (201, 400, 51, 100), (401, 800, 101, 200),
              (801, 1200, 201, 300), (1201, 1800, 301, 400), (1801, 2400, 401, 500)],
}

NEEDED_COLUMNS = ["state", "city", "station", "last_update",
                  "pollutant_id", "pollutant_avg"]


def sub_index(pollutant, conc):
    """Convert one pollutant value into its CPCB sub-index (0-500)."""
    bands = BREAKPOINTS.get(pollutant)
    if bands is None or pd.isna(conc):
        return None
    for c_lo, c_hi, i_lo, i_hi in bands:
        if conc <= c_hi:
            conc = max(conc, c_lo)
            return round((i_hi - i_lo) / (c_hi - c_lo) * (conc - c_lo) + i_lo)
    return 500


def aqi_category(aqi):
    """Convert an AQI number into the CPCB category name."""
    if aqi <= 50:
        return "Good"
    elif aqi <= 100:
        return "Satisfactory"
    elif aqi <= 200:
        return "Moderate"
    elif aqi <= 300:
        return "Poor"
    elif aqi <= 400:
        return "Very Poor"
    return "Severe"


def transform(raw_df):
    print("--- Transforming Data ---")

    # 0. Make the API column names match our code
    #    (rename skips any name that is not found, so this is safe)
    raw_df = raw_df.rename(columns={
        "min_value": "pollutant_min",
        "max_value": "pollutant_max",
        "avg_value": "pollutant_avg",
    })

    # Stop early with a clear message if a column is still missing
    missing = [c for c in NEEDED_COLUMNS if c not in raw_df.columns]
    if missing:
        raise KeyError(
            f"Missing columns: {missing}. Columns we received: {raw_df.columns.tolist()}"
        )

    # 1. Keep only the columns we need
    df = raw_df[NEEDED_COLUMNS].copy()

    # 2. Clean text columns
    for col in ["state", "city"]:
        df[col] = df[col].str.strip().str.replace("_", " ").str.title()
    df["station"] = df["station"].str.strip()
    df["pollutant_id"] = df["pollutant_id"].str.strip().str.upper()

    # 3. Fix data types ("NA" becomes NaN)
    df["pollutant_avg"] = pd.to_numeric(df["pollutant_avg"], errors="coerce")

    df["last_update"] = pd.to_datetime(
        df["last_update"], format="%d-%m-%Y %H:%M:%S", errors="coerce"
    )
    # If the date format was different, every value becomes NaT, so try again
    if df["last_update"].isna().all():
        df["last_update"] = pd.to_datetime(
            raw_df["last_update"], dayfirst=True, errors="coerce"
        )

    # 4. Remove missing and impossible values (Practical 9: dropna)
    before = len(df)
    df = df.dropna(subset=["pollutant_avg", "last_update"])
    df = df[df["pollutant_avg"] >= 0]
    print(f"[+] Removed {before - len(df)} bad rows (missing or negative values)")

    # 5. Round time to the hour and build the datetime key
    df["reading_time"] = df["last_update"].dt.floor("h")
    df["datetime_id"] = df["reading_time"].dt.strftime("%Y%m%d%H").astype("int64")

    # 6. Remove duplicates
    df = df.drop_duplicates(
        subset=["state", "city", "station", "datetime_id", "pollutant_id"]
    )

    # 7. Calculate the sub-index for every pollutant row
    df["sub_index"] = df.apply(
        lambda row: sub_index(row["pollutant_id"], row["pollutant_avg"]), axis=1
    )
    df["sub_index"] = pd.to_numeric(df["sub_index"], errors="coerce")
    df = df.dropna(subset=["sub_index"])
    df["sub_index"] = df["sub_index"].astype(int)

    # 8. Build the Star Schema tables (Practical 10)

    # Dimension: location
    dim_location = df[["state", "city", "station"]].drop_duplicates()

    # Dimension: datetime
    dim_datetime = df[["datetime_id", "reading_time"]].drop_duplicates()
    dim_datetime["year"] = dim_datetime["reading_time"].dt.year
    dim_datetime["month"] = dim_datetime["reading_time"].dt.month
    dim_datetime["day"] = dim_datetime["reading_time"].dt.day
    dim_datetime["hour"] = dim_datetime["reading_time"].dt.hour

    # Fact: pollutant level
    fact_pollutant = df[["state", "city", "station", "datetime_id",
                         "pollutant_id", "pollutant_avg", "sub_index"]].rename(
        columns={"pollutant_id": "pollutant_name"}
    )

    # Fact: AQI per station per hour = highest sub-index of that station
    keys = ["state", "city", "station", "datetime_id"]
    top_rows = df.groupby(keys)["sub_index"].idxmax()
    fact_aqi = df.loc[top_rows, keys + ["pollutant_id", "sub_index"]].rename(
        columns={"pollutant_id": "main_pollutant", "sub_index": "aqi"}
    )
    fact_aqi["category"] = fact_aqi["aqi"].apply(aqi_category)

    print(f"[+] dim_location: {len(dim_location)} rows")
    print(f"[+] dim_datetime: {len(dim_datetime)} rows")
    print(f"[+] fact_pollutant: {len(fact_pollutant)} rows")
    print(f"[+] fact_aqi: {len(fact_aqi)} rows")

    return dim_location, dim_datetime, fact_pollutant, fact_aqi