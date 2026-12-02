import json
import os
from datetime import date

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from app.config import SCOPES, SHEET_ID, SHEET_RANGE
from app.services.attendance_reports import generate_monthly_matrix


def do_gsheet_sync() -> bool:
    try:
        creds_json = os.environ.get("GOOGLE_CREDS_JSON") or os.environ.get("GOOGLE_CREDENTIALS")
        if not creds_json:
            return False
        info = json.loads(creds_json)
        creds = Credentials.from_service_account_info(info, scopes=SCOPES)
        service = build("sheets", "v4", credentials=creds)
        today = date.today()
        matrix = generate_monthly_matrix(today.year, today.month)
        service.spreadsheets().values().update(
            spreadsheetId=SHEET_ID,
            range=SHEET_RANGE,
            valueInputOption="USER_ENTERED",
            body={"values": matrix},
        ).execute()
        print(f"GSHEET SYNC OK: {today.month}/{today.year}")
        return True
    except Exception as e:
        print(f"GSHEET SYNC FAILED: {e}")
        return False