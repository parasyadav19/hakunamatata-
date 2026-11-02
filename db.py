from datetime import date
import os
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

def get_db():
    return psycopg.connect(**DB_CONFIG)

def init_db():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS students (
                    rollno VARCHAR(50) PRIMARY KEY,
                    name VARCHAR(100),
                    role VARCHAR(20),
                    branch VARCHAR(50),
                    year VARCHAR(20)
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS attendance (
                    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    rollno VARCHAR(50) REFERENCES students(rollno),
                    date DATE NOT NULL,
                    time TIME NOT NULL,
                    status VARCHAR(20),
                    UNIQUE (rollno, date)
                )
            """)
            cur.execute("ALTER TABLE attendance ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION;")
            cur.execute("ALTER TABLE attendance ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION;")
            cur.execute("ALTER TABLE attendance ADD COLUMN IF NOT EXISTS distance_meters DOUBLE PRECISION;")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS holidays (
                    date DATE PRIMARY KEY,
                    reason TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # ===== FINAL FK FIX - CASCADE UPDATE =====
            # Purana FK hatao, naya CASCADE wala lagao
            try:
                cur.execute("""
                    DO $$
                    BEGIN
                        IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'attendance_rollno_fkey') THEN
                            ALTER TABLE attendance DROP CONSTRAINT attendance_rollno_fkey;
                        END IF;
                    END $$;
                """)
                cur.execute("""
                    ALTER TABLE attendance 
                    ADD CONSTRAINT attendance_rollno_fkey 
                    FOREIGN KEY (rollno) REFERENCES students(rollno) 
                    ON UPDATE CASCADE ON DELETE CASCADE
                """)
            except Exception as e:
                print(f"FK Cascade fix skipped: {e}")
                conn.rollback()

        conn.commit()
        print("Tables ready! FK CASCADE enabled")
    finally:
        conn.close()

def is_holiday(check_date):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT reason FROM holidays WHERE date = %s", (check_date,))
            row = cur.fetchone()
            return row[0] if row else None
    finally:
        conn.close()

def add_holiday(holiday_date, reason):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO holidays (date, reason) VALUES (%s, %s)
                ON CONFLICT (date) DO UPDATE SET reason = EXCLUDED.reason
            """, (holiday_date, reason))
        conn.commit()
        return True
    finally:
        conn.close()

def remove_holiday(holiday_date):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM holidays WHERE date = %s", (holiday_date,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()

def get_holidays():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT date, reason FROM holidays ORDER BY date DESC")
            return cur.fetchall()
    finally:
        conn.close()

def save_student(rollno, name, role, branch, year):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT rollno FROM students WHERE rollno = %s", (rollno,))
            if cur.fetchone():
                return False
            cur.execute("INSERT INTO students (rollno, name, role, branch, year) VALUES (%s, %s, %s, %s, %s)", (rollno, name, role, branch, year))
        conn.commit()
        return True
    finally:
        conn.close()

def mark_attendance_db(rollno, latitude=None, longitude=None, distance=None):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO attendance (rollno, date, time, status, latitude, longitude, distance_meters)
                VALUES (%s, CURRENT_DATE, LOCALTIME, 'Present', %s, %s, %s)
                ON CONFLICT (rollno, date) DO NOTHING RETURNING id
            """, (rollno, latitude, longitude, distance))
            saved = cur.fetchone()
        conn.commit()
        return True if saved else False
    finally:
        conn.close()

def get_todays_attendance_for_excel(target_date):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT a.rollno, s.name, s.branch, s.year, a.date, a.time, a.status
                FROM attendance a JOIN students s ON a.rollno = s.rollno
                WHERE a.date = %s ORDER BY a.time ASC
            """, (target_date,))
            columns = [desc.name for desc in cur.description]
            data = [dict(zip(columns, row)) for row in cur.fetchall()]
        return data
    finally:
        conn.close()