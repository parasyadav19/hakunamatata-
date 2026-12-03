from datetime import date

from apscheduler.schedulers.background import BackgroundScheduler

from app.db import is_holiday
from app.services.attendance_reports import create_monthly_excel_file
from app.services.gsheet import do_gsheet_sync


def auto_export_job():
    today = date.today()
    if today.weekday() == 6:  # Sunday
        return
    if is_holiday(today):
        return
    create_monthly_excel_file(today.year, today.month)
    do_gsheet_sync()


def start_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler()
    scheduler.add_job(auto_export_job, "cron", hour=10, minute=16)
    scheduler.start()
    return scheduler