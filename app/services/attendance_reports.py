import calendar
from datetime import date

import pandas as pd
from psycopg.rows import dict_row

from app.config import REPORT_DIR
from app.db import db_cursor, fix_o508_rollnos
from app.utils.rollno import normalize_rollno, rollno_sort_key


def _fetch_month_data(y, m):
    with db_cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT rollno, name, branch FROM students")
        students_raw = cur.fetchall()
        cur.execute(
            "SELECT rollno, EXTRACT(DAY FROM date) AS day FROM attendance "
            "WHERE EXTRACT(YEAR FROM date)=%s AND EXTRACT(MONTH FROM date)=%s",
            (y, m),
        )
        att_raw = cur.fetchall()
        cur.execute(
            "SELECT EXTRACT(DAY FROM date) AS day FROM holidays "
            "WHERE EXTRACT(YEAR FROM date)=%s AND EXTRACT(MONTH FROM date)=%s",
            (y, m),
        )
        holi_raw = cur.fetchall()
    return students_raw, att_raw, holi_raw


def generate_monthly_matrix(y, m):
    try:
        fix_o508_rollnos()
    except Exception as e:
        print(f"Cleanup failed: {e}")

    students_raw, att_raw, holi_raw = _fetch_month_data(y, m)

    students = sorted(
        (
            {"emp_id": normalize_rollno(s["rollno"]), "emp_name": s["name"], "branch": s["branch"]}
            for s in students_raw
        ),
        key=lambda x: rollno_sort_key(x["emp_id"]),
    )
    present_map = {(normalize_rollno(r["rollno"]), int(r["day"])) for r in att_raw}
    holi_days = {int(r["day"]) for r in holi_raw}

    days_in_month = calendar.monthrange(y, m)[1]
    month_name = calendar.month_name[m]

    type_of_day, day_names = [], []
    for d in range(1, days_in_month + 1):
        dt = date(y, m, d)
        type_of_day.append("H" if (d in holi_days or dt.weekday() == 6) else "W")
        day_names.append(dt.strftime("%a"))

    rows = [
        ["Year", f"{y}", "", "Date"] + list(range(1, days_in_month + 1)),
        ["Month", month_name, "", "Type of Day"] + type_of_day,
        ["enroll no", "students Name", "Branch", "Month"] + day_names,
    ]

    daily_count = [0] * days_in_month
    today = date.today()
    for stu in students:
        r = [stu["emp_id"], stu["emp_name"], stu["branch"], month_name]
        for d in range(1, days_in_month + 1):
            dt = date(y, m, d)
            if d in holi_days or dt.weekday() == 6:
                r.append("H")
            elif (stu["emp_id"], d) in present_map:
                r.append("P")
                daily_count[d - 1] += 1
            else:
                r.append("" if dt > today else "A")
        rows.append(r)

    rows.append(["", "Daily Attendance", "", ""] + daily_count)
    return rows


def create_monthly_excel_file(y, m) -> str:
    rows = generate_monthly_matrix(y, m)
    REPORT_DIR.mkdir(exist_ok=True)
    path = REPORT_DIR / f"Employee_Attendance_{calendar.month_name[m]}_{y}.xlsx"
    pd.DataFrame(rows).to_excel(path, index=False, header=False)
    return str(path)


def build_absent_list():
    today = date.today()
    with db_cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT rollno, name FROM students")
        students = sorted(
            ({"rollno": normalize_rollno(r["rollno"]), "name": r["name"]} for r in cur.fetchall()),
            key=lambda x: rollno_sort_key(x["rollno"]),
        )
        cur.execute("SELECT rollno FROM attendance WHERE date = %s", (today,))
        present = {normalize_rollno(r["rollno"]) for r in cur.fetchall()}

    absent = [s for s in students if s["rollno"] not in present]
    return {
        "date": str(today),
        "total": len(students),
        "present": len(present),
        "absent": len(absent),
        "absent_list": absent,
    }