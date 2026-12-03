from datetime import datetime

from fastapi import APIRouter, Form

from app.db import add_holiday, fix_o508_rollnos, get_holidays, remove_holiday
from app.services.gsheet import do_gsheet_sync

router = APIRouter()


@router.get("/fix-rollnos")
def fix_rollnos():
    try:
        fix_o508_rollnos()
        return {"status": "Fixed O508 -> 0508 in students & attendance"}
    except Exception as e:
        return {"error": str(e)}


@router.post("/admin/mark-holiday")
def admin_mark_holiday(date_str: str = Form(...), reason: str = Form(...)):
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return {"error": "Date YYYY-MM-DD me bhejo"}
    add_holiday(d, reason)
    do_gsheet_sync()
    return {"status": f"{d} Holiday Marked", "reason": reason}


@router.delete("/admin/remove-holiday")
def admin_remove_holiday(date_str: str):
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return {"error": "Date YYYY-MM-DD me bhejo"}
    removed = remove_holiday(d)
    do_gsheet_sync()
    return {"status": "Removed" if removed else "Not found"}


@router.get("/admin/holidays")
def admin_get_holidays():
    rows = get_holidays()
    return {"holidays": [{"date": str(r[0]), "reason": r[1]} for r in rows]}