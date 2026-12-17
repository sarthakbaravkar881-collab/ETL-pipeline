import os
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()


def get_db_engine():
    db_url = os.getenv("DB_URL")
    if not db_url:
        raise ValueError("DB_URL is not set in environment or .env file.")
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    return create_engine(db_url)


engine = get_db_engine()


def only_new(df, existing, keys):
    """Return only unique rows of df that are NOT already in the database."""
    if df.empty:
        return df.copy()

    df_unique = df.drop_duplicates(subset=keys).copy()
    if existing.empty:
        return df_unique

    existing_keys = existing[keys].drop_duplicates()
    merged = df_unique.merge(
        existing_keys, on=keys, how="left", indicator=True
    )
    return merged[merged["_merge"] == "left_only"].drop(columns="_merge")


def attach_location_id(fact_df, loc_lookup, name):
    """Attach location_id via natural keys and fail loudly if any rows do not match."""
    if fact_df.empty:
        return fact_df.copy()

    join_cols = ["state", "city", "station"]
    merged = fact_df.merge(loc_lookup, on=join_cols, how="left")
    unmatched = merged["location_id"].isna().sum()
    if unmatched > 0:
        raise ValueError(
            f"{name}: {unmatched} rows could not be matched to dim_location."
        )

    merged["location_id"] = merged["location_id"].astype("int64")
    return merged.drop(columns=join_cols)


def load(dim_location, dim_datetime, fact_pollutant, fact_aqi):
    print("--- Loading Data into PostgreSQL ---")

    # STEP 1: Load dimensions FIRST
    existing_loc = pd.read_sql(
        "SELECT state, city, station FROM dim_location", con=engine
    )
    new_loc = only_new(dim_location, existing_loc, ["state", "city", "station"])
    if not new_loc.empty:
        new_loc.to_sql("dim_location", con=engine, if_exists="append", index=False)
    print(f"[+] dim_location: {len(new_loc)} new rows")

    existing_dt = pd.read_sql(
        "SELECT datetime_id FROM dim_datetime", con=engine
    )
    new_dt = only_new(dim_datetime, existing_dt, ["datetime_id"])
    if not new_dt.empty:
        new_dt.to_sql("dim_datetime", con=engine, if_exists="append", index=False)
    print(f"[+] dim_datetime: {len(new_dt)} new rows")

    # STEP 2: Get location_id (made by the database) and attach it to the facts
    loc_lookup = pd.read_sql(
        "SELECT location_id, state, city, station FROM dim_location", con=engine
    )
    fact_aqi_mapped = attach_location_id(fact_aqi, loc_lookup, "fact_aqi")
    fact_pollutant_mapped = attach_location_id(
        fact_pollutant, loc_lookup, "fact_pollutant"
    )

    # STEP 3: Load facts (only new rows)
    existing_aqi = pd.read_sql(
        "SELECT location_id, datetime_id FROM fact_aqi", con=engine
    )
    new_aqi = only_new(
        fact_aqi_mapped, existing_aqi, ["location_id", "datetime_id"]
    )
    if not new_aqi.empty:
        new_aqi.to_sql("fact_aqi", con=engine, if_exists="append", index=False)
    print(f"[+] fact_aqi: {len(new_aqi)} new rows")

    existing_pol = pd.read_sql(
        "SELECT location_id, datetime_id, pollutant_name FROM fact_pollutant",
        con=engine,
    )
    new_pol = only_new(
        fact_pollutant_mapped,
        existing_pol,
        ["location_id", "datetime_id", "pollutant_name"],
    )
    if not new_pol.empty:
        new_pol.to_sql("fact_pollutant", con=engine, if_exists="append", index=False)
    print(f"[+] fact_pollutant: {len(new_pol)} new rows")

    print("[+] Load complete!")