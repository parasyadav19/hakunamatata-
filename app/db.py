from app.utils.rollno import normalize_rollno
from psycopg.rows import dict_row
import os
from contextlib import contextmanager

import psycopg
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("PGHOST"),
    "dbname": os.getenv("PGDATABASE"),
    "user": os.getenv("PGUSER"),
    "password": os.getenv("PGPASSWORD"),
    "sslmode": os.getenv("PGSSLMODE", "require"),
    "channel_binding": os.getenv("PGCHANNELBINDING", "prefer"),
}

ATTENDANCE_EXTRA_COLUMNS = [
    ("latitude", "DOUBLE PRECISION"),
    ("longitude", "DOUBLE PRECISION"),
    ("distance_meters", "DOUBLE PRECISION"),
]

CREATE_STUDENTS_SQL = """
    CREATE TABLE IF NOT EXISTS students (
        rollno VARCHAR(50) PRIMARY KEY,
        name VARCHAR(100),
        role VARCHAR(20),
        branch VARCHAR(50),
        year VARCHAR(20)
    )
"""

CREATE_ATTENDANCE_SQL = """
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        rollno VARCHAR(50) REFERENCES students(rollno),
        date DATE NOT NULL,
        time TIME NOT NULL,
        status VARCHAR(20),
        UNIQUE (rollno, date)
    )
"""

CREATE_HOLIDAYS_SQL = """
    CREATE TABLE IF NOT EXISTS holidays (
        date DATE PRIMARY KEY,
        reason TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
"""

DROP_OLD_FK_SQL = """
    DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'attendance_rollno_fkey') THEN
            ALTER TABLE attendance DROP CONSTRAINT attendance_rollno_fkey;
        END IF;
    END $$;
"""

ADD_CASCADE_FK_SQL = """
    ALTER TABLE attendance
    ADD CONSTRAINT attendance_rollno_fkey
    FOREIGN KEY (rollno) REFERENCES students(rollno)
    ON UPDATE CASCADE ON DELETE CASCADE
"""

@contextmanager
def db_cursor(commit=False, row_factory=None):
    conn = get_db()
    try:
        with conn.cursor(row_factory=row_factory) as cur:
            yield cur
        if commit:
            conn.commit()
    finally:
        conn.close()

def get_db():
    return psycopg.connect(**DB_CONFIG)


def init_db():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(CREATE_STUDENTS_SQL)
            cur.execute(CREATE_ATTENDANCE_SQL)
            for col, typ in ATTENDANCE_EXTRA_COLUMNS:
                cur.execute(f"ALTER TABLE attendance ADD COLUMN IF NOT EXISTS {col} {typ}")
            cur.execute(CREATE_HOLIDAYS_SQL)

            # Migration: replace the old FK with the CASCADE version.
            # A savepoint undoes only this step if it fails, not the whole init.
            try:
                with conn.transaction():
                    cur.execute(DROP_OLD_FK_SQL)
                    cur.execute(ADD_CASCADE_FK_SQL)
            except Exception as e:
                print(f"FK Cascade fix skipped: {e}")

        conn.commit()
        print("Tables ready! FK CASCADE enabled")
    finally:
        conn.close()


def is_holiday(check_date):
    with db_cursor() as cur:
        cur.execute("SELECT reason FROM holidays WHERE date = %s", (check_date,))
        row = cur.fetchone()
    return row[0] if row else None


def add_holiday(holiday_date, reason):
    with db_cursor(commit=True) as cur:
        cur.execute("""
            INSERT INTO holidays (date, reason) VALUES (%s, %s)
            ON CONFLICT (date) DO UPDATE SET reason = EXCLUDED.reason
        """, (holiday_date, reason))
    return True


def remove_holiday(holiday_date):
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM holidays WHERE date = %s", (holiday_date,))
        deleted = cur.rowcount > 0
    return deleted


def get_holidays():
    with db_cursor() as cur:
        cur.execute("SELECT date, reason FROM holidays ORDER BY date DESC")
        return cur.fetchall()


def save_student(rollno, name, role, branch, year):
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT rollno FROM students WHERE rollno = %s", (rollno,))
        if cur.fetchone():
            return False
        cur.execute(
            "INSERT INTO students (rollno, name, role, branch, year) VALUES (%s, %s, %s, %s, %s)",
            (rollno, name, role, branch, year),
        )
    return True


def mark_attendance_db(rollno, latitude=None, longitude=None, distance=None):
    with db_cursor(commit=True) as cur:
        cur.execute("""
            INSERT INTO attendance (rollno, date, time, status, latitude, longitude, distance_meters)
            VALUES (%s, CURRENT_DATE, LOCALTIME, 'Present', %s, %s, %s)
            ON CONFLICT (rollno, date) DO NOTHING RETURNING id
        """, (rollno, latitude, longitude, distance))
        saved = cur.fetchone()
    return bool(saved)


def get_todays_attendance_for_excel(target_date):
    with db_cursor() as cur:
        cur.execute("""
            SELECT a.rollno, s.name, s.branch, s.year, a.date, a.time, a.status
            FROM attendance a JOIN students s ON a.rollno = s.rollno
            WHERE a.date = %s ORDER BY a.time ASC
        """, (target_date,))
        columns = [desc.name for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


def fix_o508_rollnos():
    """Replace O508 with 0508 in students and attendance. Raises on failure."""
    with db_cursor(commit=True) as cur:
        # attendance first, so the FK does not block the update
        cur.execute(
            "UPDATE attendance SET rollno = REPLACE(UPPER(TRIM(rollno)), 'O508', '0508') "
            "WHERE UPPER(TRIM(rollno)) LIKE '%%O508%%'"
        )
        cur.execute(
            "UPDATE students SET rollno = REPLACE(UPPER(TRIM(rollno)), 'O508', '0508') "
            "WHERE UPPER(TRIM(rollno)) LIKE '%%O508%%'"
        )

def find_student(rollno):
    with db_cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT * FROM students WHERE TRIM(UPPER(rollno))=%s",
            (normalize_rollno(rollno),),
        )
        return cur.fetchone()