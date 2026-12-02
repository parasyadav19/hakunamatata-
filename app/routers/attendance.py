import shutil
from datetime import date

from fastapi import APIRouter, File, Form, UploadFile
from app.db import find_student, is_holiday, mark_attendance_db
from app.face_engine import recognize_face
from app.services.gsheet import do_gsheet_sync
from app.utils.cutoff import is_before_cutoff
from app.utils.geo import calculate_distance, is_inside_geofence
from app.config import ALLOWED_RADIUS_METERS, COLLEGE_LAT, COLLEGE_LON, TEMP_DIR


router = APIRouter()


@router.post("/mark-attendance")
async def mark_attendance(
    file: UploadFile = File(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
):
    if latitude == 0 or longitude == 0:
        return {"status": "Invalid Location", "message": "GPS nahi mila"}

    today = date.today()
    if today.weekday() == 6:
        return {"status": "Holiday", "message": "Sunday - College Closed"}

    holiday_reason = is_holiday(today)
    if holiday_reason:
        return {"status": "Holiday", "message": f"College Holiday: {holiday_reason}"}

    before, curr = is_before_cutoff()
    if not before:
        return {
            "status": "Closed",
            "message": f"Final Closed after 10:15 AM. Time {curr.strftime('%H:%M:%S')} - Marked Absent",
        }

    inside, dist = is_inside_geofence(latitude, longitude)
    if not inside:
        return {"status": "Out of Range", "message": f"Distance: {int(dist)}m"}

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    path = TEMP_DIR / "check.jpg"
    with open(path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    result = recognize_face(str(path))
    if not result:
        return {"error": "Face not recognized"}

    student = find_student(result)
    if not student:
        return {"error": "Student not in DB"}

    if not mark_attendance_db(result, latitude, longitude, dist):
        return {"status": "Already Marked", "rollno": result, "name": student["name"]}

    try:
        do_gsheet_sync()
    except Exception:
        pass
    return {"status": "Present", "rollno": result, "name": student["name"]}


@router.get("/check-distance")
async def check_distance(latitude: float, longitude: float):
    d = calculate_distance(latitude, longitude, COLLEGE_LAT, COLLEGE_LON)
    return {"distance_meters": int(d), "inside": d <= ALLOWED_RADIUS_METERS}