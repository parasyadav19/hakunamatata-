import os
from datetime import time
from pathlib import Path

from dotenv import load_dotenv
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
FACE_DB = DATA_DIR / "face_db"
TEMP_DIR = DATA_DIR / "temp"
REPORT_DIR = DATA_DIR / "daily_reports"
load_dotenv()

# DeepFace reads this when it is imported. config must be imported before face_engine.
os.environ.setdefault("DEEPFACE_HOME", str(DATA_DIR / ".deepface"))

# College location. Set these in .env to change the location without editing code.
COLLEGE_LAT = float(os.getenv("COLLEGE_LAT", "23.3538"))
COLLEGE_LON = float(os.getenv("COLLEGE_LON", "77.4851"))
ALLOWED_RADIUS_METERS = float(os.getenv("ALLOWED_RADIUS_METERS", "20"))
CUTOFF_TIME = time(10, 15, 0)

SHEET_ID = "1vWAS67vpNvTmG5ilMwrsHW4_eGnCEdH8EhrvmHjZbZ0"
SHEET_RANGE = "Sheet1!A1"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]