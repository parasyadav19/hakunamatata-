from datetime import datetime, date

from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.services.attendance_reports import build_absent_list, create_monthly_excel_file
from app.services.gsheet import do_gsheet_sync

router = APIRouter()


@router.get("/export-excel")
def export_excel():
    today = date.today()
    fp = create_monthly_excel_file(today.year, today.month)
    return FileResponse(fp, filename=f"Employee_Attendance_{today.month}_{today.year}.xlsx")


@router.get("/export-excel/{date_str}")
def export_excel_by_date(date_str: str):
    try:
        target = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return {"error": "Date YYYY-MM-DD me bhejo"}
    fp = create_monthly_excel_file(target.year, target.month)
    return FileResponse(fp, filename=f"Employee_Attendance_{target.month}_{target.year}.xlsx")


@router.get("/absent-list")
def absent_list():
    return build_absent_list()


@router.get("/attendance-summary")
def summary():
    return build_absent_list()


@router.get("/sync-gsheet")
def sync_gsheet():
    if do_gsheet_sync():
        return {"status": "Sheet Updated - Monthly Format Sorted"}
    return {"error": "Sync failed"}