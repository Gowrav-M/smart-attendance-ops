"""
Synchronize Authoritative Attendance from Supabase Cloud to Local SQLite Cache
Maharaja Institute of Technology Thandavapura - Smart Attendance Platform

Ensures Supabase remains the authoritative source of truth while providing
an idempotent, audited local cache for offline/low-latency Hermes MCP execution.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
import httpx
from dotenv import load_dotenv

load_dotenv("web/.env.local")
load_dotenv(".env")

SUPABASE_URL = os.environ.get("NEXT_PUBLIC_SUPABASE_URL", "https://ncltsecnaxetotcjuddj.supabase.co")
ANON_KEY = os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY", "")
DB_PATH = "data/attendance.db"

def sync_cache() -> dict[str, int]:
    print("=== Syncing Authoritative Supabase Attendance to Local SQLite Cache ===")
    
    # 1. Authenticate with Supabase to get authorization
    client = httpx.Client(timeout=20.0)
    auth_resp = client.post(
        f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers={"apikey": ANON_KEY, "Content-Type": "application/json"},
        json={"email": "registrar@institution.edu.in", "password": "AdminPass123!"}
    )
    if auth_resp.status_code != 200:
        raise RuntimeError(f"Failed to authenticate with Supabase: {auth_resp.status_code} - {auth_resp.text}")
    
    token = auth_resp.json()["access_token"]
    headers = {"apikey": ANON_KEY, "Authorization": f"Bearer {token}"}
    
    # 2. Fetch all live lecture sessions
    sess_resp = client.get(
        f"{SUPABASE_URL}/rest/v1/lecture_sessions?select=*,course_offerings(offering_id,section_id,subjects(code,name),academic_years(year_label),class_sections(name)),users!actual_faculty_id(full_name)&order=session_date.asc",
        headers=headers
    )
    if sess_resp.status_code != 200:
        # Fallback to direct joins if user relation syntax differs
        sess_resp = client.get(f"{SUPABASE_URL}/rest/v1/lecture_sessions?select=*&order=session_date.asc", headers=headers)
        live_sessions = sess_resp.json()
        
        # Enrich manually
        co_resp = client.get(f"{SUPABASE_URL}/rest/v1/course_offerings?select=offering_id,subject_id,section_id,academic_year_id", headers=headers)
        co_map = {c["offering_id"]: c for c in co_resp.json()}
        
        sub_resp = client.get(f"{SUPABASE_URL}/rest/v1/subjects?select=subject_id,code,name", headers=headers)
        sub_map = {s["subject_id"]: s for s in sub_resp.json()}
        
        u_resp = client.get(f"{SUPABASE_URL}/rest/v1/users?select=user_id,full_name", headers=headers)
        u_map = {u["user_id"]: u["full_name"] for u in u_resp.json()}
        
        for s in live_sessions:
            co = co_map.get(s["offering_id"], {})
            sub = sub_map.get(co.get("subject_id"), {})
            s["subject_code"] = sub.get("code", "")
            s["subject_name"] = sub.get("name", "")
            s["faculty_name"] = u_map.get(s.get("actual_faculty_id"), "Faculty")
            s["section_name"] = "5A"
            s["academic_year"] = "2026-27"
    else:
        live_sessions = []
        for s in sess_resp.json():
            co = s.get("course_offerings") or {}
            sub = co.get("subjects") or {}
            u = s.get("users") or {}
            sec = co.get("class_sections") or {}
            ay = co.get("academic_years") or {}
            s["subject_code"] = sub.get("code", "")
            s["subject_name"] = sub.get("name", "")
            s["faculty_name"] = u.get("full_name", "Faculty")
            s["section_name"] = sec.get("name", "5A")
            s["academic_year"] = ay.get("year_label", "2026-27")
            live_sessions.append(s)

    # 3. Fetch all live final attendance records
    rec_resp = client.get(f"{SUPABASE_URL}/rest/v1/final_attendance_records?select=*", headers=headers)
    live_records = rec_resp.json()
    
    # Fetch students and users for live records
    st_resp = client.get(f"{SUPABASE_URL}/rest/v1/students?select=student_id,usn", headers=headers)
    st_map = {st["student_id"]: st["usn"] for st in st_resp.json()}
    
    u_resp = client.get(f"{SUPABASE_URL}/rest/v1/users?select=user_id,full_name", headers=headers)
    u_map = {u["user_id"]: u["full_name"] for u in u_resp.json()}
    
    for r in live_records:
        r["student_usn"] = st_map.get(r["student_id"], "")
        r["student_name"] = u_map.get(r["student_id"], "")

    client.close()

    # 4. Upsert into SQLite cache
    now_iso = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        c = conn.cursor()
        
        # Upsert live sessions
        sess_count = 0
        for s in live_sessions:
            c.execute("""
                INSERT INTO lecture_sessions (
                    session_id, slot_id, offering_id, classroom_id, session_date,
                    scheduled_start, scheduled_end, status, actual_faculty_id,
                    created_at, target_batch, subject_code, subject_name,
                    faculty_name, section_name, academic_year
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    status = excluded.status,
                    scheduled_start = excluded.scheduled_start,
                    scheduled_end = excluded.scheduled_end,
                    subject_code = excluded.subject_code,
                    subject_name = excluded.subject_name,
                    faculty_name = excluded.faculty_name
            """, (
                s["session_id"], s.get("slot_id"), s.get("offering_id"), s.get("classroom_id"),
                s["session_date"], s["scheduled_start"], s["scheduled_end"], s["status"],
                s.get("actual_faculty_id"), s["created_at"], s.get("target_batch"),
                s.get("subject_code"), s.get("subject_name"), s.get("faculty_name"),
                s.get("section_name", "5A"), s.get("academic_year", "2026-27")
            ))
            sess_count += 1
            
        # Upsert live records
        rec_count = 0
        for r in live_records:
            c.execute("""
                INSERT INTO final_attendance_records (
                    record_id, session_id, student_id, status, verification_method,
                    verified_at, finalized_by, finalized_at, client_event_id,
                    device_id, sync_status, conflict_flag, conflict_details,
                    captured_at, received_at, student_usn, student_name
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(record_id) DO UPDATE SET
                    status = excluded.status,
                    verified_at = excluded.verified_at,
                    student_usn = excluded.student_usn,
                    student_name = excluded.student_name
            """, (
                r["record_id"], r["session_id"], r["student_id"], r["status"],
                r["verification_method"], r["verified_at"], r.get("finalized_by"),
                r.get("finalized_at"), r.get("client_event_id"), r.get("device_id"),
                r.get("sync_status", "SYNCED"), 1 if r.get("conflict_flag") else 0,
                str(r.get("conflict_details") or ""), r.get("captured_at"),
                r.get("received_at"), r.get("student_usn"), r.get("student_name")
            ))
            rec_count += 1
            
        # Create unified SQLite views
        c.execute("""
        CREATE VIEW IF NOT EXISTS v_sessions_unified AS
        SELECT 
            session_id,
            session_date,
            start_time,
            end_time,
            offering_id,
            subject_code,
            subject_name,
            faculty_name,
            faculty_initials,
            section_name,
            academic_year,
            'COMPLETED' as session_status,
            'HISTORICAL_DATASET' as record_origin,
            created_at
        FROM demo_simulated_sessions

        UNION ALL

        SELECT 
            session_id,
            session_date,
            time(scheduled_start) as start_time,
            time(scheduled_end) as end_time,
            offering_id,
            subject_code,
            subject_name,
            faculty_name,
            NULL as faculty_initials,
            section_name,
            academic_year,
            status as session_status,
            'LIVE_ATTENDANCE' as record_origin,
            created_at
        FROM lecture_sessions;
        """)

        c.execute("""
        CREATE VIEW IF NOT EXISTS v_attendance_unified AS
        WITH combined_records AS (
          SELECT 
            far.record_id,
            far.session_id,
            ls.session_date,
            time(ls.scheduled_start) as start_time,
            time(ls.scheduled_end) as end_time,
            ls.offering_id,
            ls.subject_code,
            ls.subject_name,
            ls.section_name,
            far.student_id,
            far.student_usn,
            far.student_name,
            CASE
              WHEN UPPER(far.status) = 'PRESENT' THEN 'PRESENT'
              WHEN UPPER(far.status) = 'LATE' THEN 'LATE'
              WHEN UPPER(far.status) IN ('ABSENT', 'ABSENT_UNEXCUSED') THEN 'ABSENT'
              WHEN UPPER(far.status) = 'EXCUSED' THEN 'EXCUSED'
              WHEN UPPER(far.status) = 'CONFLICT_REVIEW' THEN 'CONFLICT_REVIEW'
              ELSE far.status
            END as normalized_status,
            far.status as raw_status,
            far.verified_at as check_in_time,
            far.verification_method,
            NULL as confidence_score,
            'LIVE_ATTENDANCE' as record_origin,
            far.verified_at as created_at,
            1 as precedence_rank
          FROM final_attendance_records far
          JOIN lecture_sessions ls ON far.session_id = ls.session_id

          UNION ALL

          SELECT 
            d.record_id,
            d.session_id,
            s.session_date,
            s.start_time,
            s.end_time,
            s.offering_id,
            s.subject_code,
            s.subject_name,
            s.section_name,
            d.student_id,
            d.usn as student_usn,
            d.student_name,
            CASE
              WHEN UPPER(d.status) = 'PRESENT' THEN 'PRESENT'
              WHEN UPPER(d.status) = 'LATE' THEN 'LATE'
              WHEN UPPER(d.status) IN ('ABSENT', 'ABSENT_UNEXCUSED') THEN 'ABSENT'
              WHEN UPPER(d.status) = 'EXCUSED' THEN 'EXCUSED'
              WHEN UPPER(d.status) = 'CONFLICT_REVIEW' THEN 'CONFLICT_REVIEW'
              ELSE d.status
            END as normalized_status,
            d.status as raw_status,
            d.check_in_time,
            d.verification_method,
            d.confidence_score,
            'HISTORICAL_DATASET' as record_origin,
            d.created_at,
            2 as precedence_rank
          FROM demo_simulated_attendance d
          JOIN demo_simulated_sessions s ON d.session_id = s.session_id
        ),
        deduped AS (
          SELECT *,
            ROW_NUMBER() OVER (
              PARTITION BY student_usn, session_date, start_time, end_time, offering_id, section_name
              ORDER BY precedence_rank ASC
            ) as rn
          FROM combined_records
        )
        SELECT 
          record_id,
          session_id,
          session_date,
          start_time,
          end_time,
          offering_id,
          subject_code,
          subject_name,
          section_name,
          student_id,
          student_usn,
          student_name,
          normalized_status,
          raw_status,
          check_in_time,
          verification_method,
          confidence_score,
          record_origin,
          created_at
        FROM deduped
        WHERE rn = 1;
        """)

        # Record last sync audit
        c.execute("""
            INSERT INTO attendance_cache_metadata (key, value, last_synced_at)
            VALUES ('sync_status', 'SUCCESS', ?)
            ON CONFLICT(key) DO UPDATE SET
                value = 'SUCCESS',
                last_synced_at = excluded.last_synced_at
        """, (now_iso,))
        
        c.execute("""
            INSERT INTO attendance_cache_metadata (key, value, last_synced_at)
            VALUES ('synced_counts', ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                last_synced_at = excluded.last_synced_at
        """, (f"sessions:{sess_count},records:{rec_count}", now_iso))
        
        conn.commit()

    print(f"[OK] Cache synced: {sess_count} live sessions, {rec_count} live records.")
    return {"sessions": sess_count, "records": rec_count}

if __name__ == "__main__":
    sync_cache()
