import os
from pathlib import Path
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=env_path)

API_KEY = os.getenv("DATA_GOV_API_KEY")
DB_URL = os.getenv("DB_URL")

if not API_KEY:
    raise ValueError("Missing required environment variable: DATA_GOV_API_KEY")
if not DB_URL:
    raise ValueError("Missing required environment variable: DB_URL")