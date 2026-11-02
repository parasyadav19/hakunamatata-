import os
os.environ["DEEPFACE_HOME"] = os.getcwd()

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import shutil, json, math, calendar, re
from db import save_student, mark_attendance_db, init_db, get_db, is_holiday, add_holiday, remove_holiday, get_holidays
from face_engine import register_face, recognize_face
import psycopg.rows
from datetime import datetime, time, date
import pandas as pd
from apscheduler.schedulers.background import BackgroundScheduler
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

COLLEGE_LAT = 23.3538
COLLEGE_LON = 77.4851
ALLOWED_RADIUS_METERS = 2000
CUTOFF_TIME = time(10, 15, 0)
SHEET_ID = "1vWAS67vpNvTmG5ilMwrsHW4_eGnCEdH8EhrvmHjZbZ0"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

def calculate_distance(lat1, lon1, lat2, lon2):
    R = 6371000
    phi1 = math.radians(lat1); phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1); dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

def is_inside_geofence(lat, lon):
    d = calculate_distance(lat, lon, COLLEGE_LAT, COLLEGE_LON)
    return d <= ALLOWED_RADIUS_METERS, d

def is_before_cutoff():
    now = datetime.now().time()
    return now <= CUTOFF_TIME, now

# ===== FINAL FIXED MATRIX - NUMERIC SORT =====
def generate_monthly_matrix(y, m):
    conn = get_db()
    try:
        with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
            # FIX ORDER: attendance pehle, fir students - warna FK error
            try:
                cur.execute("UPDATE attendance SET rollno = REPLACE(UPPER(TRIM(rollno)), 'O508', '0508') WHERE UPPER(TRIM(rollno)) LIKE '%O508%'")
                cur.execute("UPDATE students SET rollno = REPLACE(UPPER(TRIM(rollno)), 'O508', '0508') WHERE UPPER(TRIM(rollno)) LIKE '%O508%'")
                conn.commit()
            except Exception as e:
                conn.rollback()
                print(f"Cleanup failed: {e}")

            cur.execute("SELECT rollno, name, branch FROM students")
            raw_students = cur.fetchall()

            cleaned = []
            for s in raw_students:
                roll = str(s['rollno']).strip().upper().replace('O508','0508').replace(' ', '')
                cleaned.append({'emp_id': roll, 'emp_name': s['name'], 'branch': s['branch']})

            def num_key(x):
                match = re.search(r'(\d+)$', x['emp_id'])
                return int(match.group(1)) if match else 999999
            students = sorted(cleaned, key=num_key)

            cur.execute("SELECT rollno, EXTRACT(DAY FROM date) as day FROM attendance WHERE EXTRACT(YEAR FROM date)=%s AND EXTRACT(MONTH FROM date)=%s", (y, m))
            att_raw = cur.fetchall()
            cur.execute("SELECT EXTRACT(DAY FROM date) as day FROM holidays WHERE EXTRACT(YEAR FROM date)=%s AND EXTRACT(MONTH FROM date)=%s", (y, m))
            holi = cur.fetchall()
    finally:
        conn.close()

    present_map = {}
    for r in att_raw:
        r_roll = str(r['rollno']).strip().upper().replace('O508','0508').replace(' ', '')
        present_map[(r_roll, int(r['day']))] = True

    holi_days = {int(r['day']) for r in holi}
    days_in_month = calendar.monthrange(y, m)[1]
    month_name = calendar.month_name[m]

    type_of_day, day_names = [], []
    for d in range(1, days_in_month+1):
        dt = date(y, m, d)
        type_of_day.append("H" if (d in holi_days or dt.weekday()==6) else "W")
        day_names.append(dt.strftime("%a"))

    rows = []
    rows.append(["Year", f"{y}", "", "Date"] + list(range(1, days_in_month+1)))
    rows.append(["Month", month_name, "", "Type of Day"] + type_of_day)
    rows.append(["enroll no", "students Name", "Branch", "Month"] + day_names)

    daily_count = [0]*days_in_month
    for stu in students:
        r = [stu['emp_id'], stu['emp_name'], stu['branch'], month_name]
        for d in range(1, days_in_month+1):
            dt = date(y, m, d)
            if d in holi_days or dt.weekday()==6:
                r.append("H")
            elif (stu['emp_id'], d) in present_map:
                r.append("P"); daily_count[d-1]+=1
            else:
                r.append("" if dt > date.today() else "A")
        rows.append(r)
    rows.append(["", "Daily Attendance", "", ""] + daily_count)
    return rows

def create_monthly_excel_file(y, m):
    rows = generate_monthly_matrix(y, m)
    os.makedirs("daily_reports", exist_ok=True)
    path = f"daily_reports/Employee_Attendance_{calendar.month_name[m]}_{y}.xlsx"
    pd.DataFrame(rows).to_excel(path, index=False, header=False)
    return path

def do_gsheet_sync():
    try:
        creds_json = os.environ.get("GOOGLE_CREDS_JSON") or os.environ.get("GOOGLE_CREDENTIALS")
        if not creds_json: return False
        info = json.loads(creds_json)
        creds = Credentials.from_service_account_info(info, scopes=SCOPES)
        service = build("sheets", "v4", credentials=creds)
        today = date.today()
        matrix = generate_monthly_matrix(today.year, today.month)
        service.spreadsheets().values().update(spreadsheetId=SHEET_ID, range="Sheet1!A1", valueInputOption="USER_ENTERED", body={"values": matrix}).execute()
        print(f"GSHEET SYNC OK: {today.month}/{today.year}")
        return True
    except Exception as e:
        print(f"GSHEET SYNC FAILED: {e}"); return False

def auto_export_job():
    today = date.today()
    if today.weekday()==6: return
    if is_holiday(today): return
    create_monthly_excel_file(today.year, today.month)
    do_gsheet_sync()

scheduler = BackgroundScheduler()
scheduler.add_job(auto_export_job, 'cron', hour=10, minute=16)
scheduler.start()

@app.on_event("startup")
def startup(): init_db()

@app.post("/register")
async def register(rollno: str = Form(...), name: str = Form(...), role: str = Form(...), branch: str = Form(...), year: str = Form(...), photo: UploadFile = File(...)):
    rollno = rollno.strip().upper().replace('O508','0508').replace(' ', '')
    conn = get_db()
    try:
        with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
            cur.execute("SELECT rollno FROM students WHERE TRIM(UPPER(rollno))=%s", (rollno,))
            if cur.fetchone(): return {"error": f"Already Registered! {rollno}"}
    finally: conn.close()
    os.makedirs("temp", exist_ok=True)
    path = f"temp/{rollno}.jpg"
    with open(path, "wb") as f: shutil.copyfileobj(photo.file, f)
    if not save_student(rollno, name, role, branch, year): return {"error": f"Already Registered! {rollno}"}
    register_face(path, rollno)
    return {"rollno": rollno, "status": "Registered"}

@app.post("/mark-attendance")
async def mark_attendance(file: UploadFile = File(...), latitude: float = Form(...), longitude: float = Form(...)):
    if latitude==0 or longitude==0: return {"status": "Invalid Location", "message": "GPS nahi mila"}
    today = date.today()
    if today.weekday()==6: return {"status": "Holiday", "message": "Sunday - College Closed"}
    hr = is_holiday(today)
    if hr: return {"status": "Holiday", "message": f"College Holiday: {hr}"}
    before, curr = is_before_cutoff()
    if not before: return {"status": "Closed", "message": f"Final Closed after 10:15 AM. Time {curr.strftime('%H:%M:%S')} - Marked Absent"}
    inside, dist = is_inside_geofence(latitude, longitude)
    if not inside: return {"status": "Out of Range", "message": f"Distance: {int(dist)}m"}
    os.makedirs("temp", exist_ok=True)
    path = "temp/check.jpg"
    with open(path, "wb") as f: shutil.copyfileobj(file.file, f)
    result = recognize_face(path)
    if not result: return {"error": "Face not recognized"}
    conn = get_db()
    try:
        with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
            cur.execute("SELECT * FROM students WHERE TRIM(UPPER(rollno))=%s", (result.strip().upper().replace('O508','0508'),))
            student = cur.fetchone()
    finally: conn.close()
    if not student: return {"error": "Student not in DB"}
    success = mark_attendance_db(result, latitude, longitude, dist)
    if not success: return {"status": "Already Marked", "rollno": result, "name": student['name']}
    try: do_gsheet_sync()
    except: pass
    return {"status": "Present", "rollno": result, "name": student['name']}

@app.get("/check-distance")
async def check_distance(latitude: float, longitude: float):
    d = calculate_distance(latitude, longitude, COLLEGE_LAT, COLLEGE_LON)
    return {"distance_meters": int(d), "inside": d <= ALLOWED_RADIUS_METERS}

@app.get("/export-excel")
def export_excel():
    today = date.today()
    fp = create_monthly_excel_file(today.year, today.month)
    return FileResponse(fp, filename=f"Employee_Attendance_{today.month}_{today.year}.xlsx")

@app.get("/export-excel/{date_str}")
def export_excel_by_date(date_str: str):
    try: target = datetime.strptime(date_str, "%Y-%m-%d").date()
    except: return {"error": "Date YYYY-MM-DD me bhejo"}
    fp = create_monthly_excel_file(target.year, target.month)
    return FileResponse(fp, filename=f"Employee_Attendance_{target.month}_{target.year}.xlsx")

@app.get("/absent-list")
def absent_list():
    today = date.today()
    conn = get_db()
    try:
        with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
            cur.execute("SELECT rollno, name FROM students")
            raw = cur.fetchall()
            cleaned = []
            for r in raw:
                roll = str(r['rollno']).strip().upper().replace('O508','0508')
                cleaned.append({'rollno': roll, 'name': r['name']})
            def num_key(x):
                m = re.search(r'(\d+)$', x['rollno'])
                return int(m.group(1)) if m else 999999
            cleaned_sorted = sorted(cleaned, key=num_key)
            cur.execute("SELECT rollno FROM attendance WHERE date = %s", (today,))
            present = {str(r['rollno']).strip().upper().replace('O508','0508') for r in cur.fetchall()}
    finally: conn.close()
    absent = [s for s in cleaned_sorted if s['rollno'] not in present]
    return {"date": str(today), "total": len(cleaned_sorted), "present": len(present), "absent": len(absent), "absent_list": absent}

@app.get("/attendance-summary")
def summary(): return absent_list()

@app.get("/fix-rollnos")
def fix_rollnos():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            # CRITICAL FIX: attendance FIRST
            cur.execute("UPDATE attendance SET rollno = REPLACE(UPPER(TRIM(rollno)), 'O508', '0508') WHERE UPPER(TRIM(rollno)) LIKE '%O508%'")
            cur.execute("UPDATE students SET rollno = REPLACE(UPPER(TRIM(rollno)), 'O508', '0508') WHERE UPPER(TRIM(rollno)) LIKE '%O508%'")
            conn.commit()
            return {"status": "Fixed O508 -> 0508 in students & attendance"}
    except Exception as e:
        conn.rollback()
        return {"error": str(e)}
    finally:
        conn.close()

@app.get("/sync-gsheet")
def sync_gsheet():
    return {"status": "Sheet Updated - Monthly Format Sorted"} if do_gsheet_sync() else {"error": "Sync failed"}

@app.post("/admin/mark-holiday")
def admin_mark_holiday(date_str: str = Form(...), reason: str = Form(...)):
    try: d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except: return {"error": "Date YYYY-MM-DD me bhejo"}
    add_holiday(d, reason); do_gsheet_sync()
    return {"status": f"{d} Holiday Marked", "reason": reason}

@app.delete("/admin/remove-holiday")
def admin_remove_holiday(date_str: str):
    try: d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except: return {"error": "Date YYYY-MM-DD me bhejo"}
    removed = remove_holiday(d); do_gsheet_sync()
    return {"status": "Removed" if removed else "Not found"}

@app.get("/admin/holidays")
def admin_get_holidays():
    rows = get_holidays()
    return {"holidays": [{"date": str(r[0]), "reason": r[1]} for r in rows]}

@app.get("/")
def root():
    return {"msg": "Smart Attendance Monthly Running", "cutoff": "10:15 AM FINAL", "sorted": "Numeric 1002,1008,1022,1033..."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))