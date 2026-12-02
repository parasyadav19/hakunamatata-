import shutil

from fastapi import APIRouter, File, Form, UploadFile

from app.config import TEMP_DIR
from app.db import find_student, save_student
from app.face_engine import register_face
from app.utils.rollno import normalize_rollno

router = APIRouter()


@router.post("/register")
async def register(
    rollno: str = Form(...),
    name: str = Form(...),
    role: str = Form(...),
    branch: str = Form(...),
    year: str = Form(...),
    photo: UploadFile = File(...),
):
    rollno = normalize_rollno(rollno)
    if find_student(rollno):
        return {"error": f"Already Registered! {rollno}"}

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    path = TEMP_DIR / f"{rollno}.jpg"
    with open(path, "wb") as f:
        shutil.copyfileobj(photo.file, f)

    if not save_student(rollno, name, role, branch, year):
        return {"error": f"Already Registered! {rollno}"}

    register_face(str(path), rollno)
    return {"rollno": rollno, "status": "Registered"}