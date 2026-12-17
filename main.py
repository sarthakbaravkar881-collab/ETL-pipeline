from extract import extract
from transform import transform
from load import load

print("=== AQI ETL Pipeline Started ===")

raw = extract()
print("Extracted rows:", len(raw))

dim_location, dim_datetime, fact_pollutant, fact_aqi = transform(raw)

load(dim_location, dim_datetime, fact_pollutant, fact_aqi)

print("=== Pipeline Finished ===")