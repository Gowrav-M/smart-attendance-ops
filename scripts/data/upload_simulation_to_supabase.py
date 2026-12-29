import json
import os
import sys
import httpx
from dotenv import load_dotenv

load_dotenv(".env.local")
load_dotenv("web/.env.local")

SUPABASE_URL = os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")

assert SUPABASE_URL and SUPABASE_KEY, "Missing Supabase URL or Key"

auth_token = SUPABASE_KEY
if os.environ.get("SUPABASE_AUTH_EMAIL") and os.environ.get("SUPABASE_AUTH_PASSWORD") and not os.environ.get("SUPABASE_SERVICE_ROLE_KEY"):
    login_res = httpx.post(
        f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers={"apikey": SUPABASE_KEY, "Content-Type": "application/json"},
        json={"email": os.environ["SUPABASE_AUTH_EMAIL"], "password": os.environ["SUPABASE_AUTH_PASSWORD"]},
        timeout=15.0,
    )
    login_res.raise_for_status()
    auth_token = login_res.json()["access_token"]

headers = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {auth_token}",
    "Content-Type": "application/json",
    "Prefer": "resolution=merge-duplicates"
}

with open("web/src/lib/demo-simulation-data.json", "r", encoding="utf-8") as f:
    data = json.load(f)

sessions = data["sessions"]
raw_sessions = []
for s in sessions:
    raw_sessions.append({
        "session_id": s["session_id"],
        "session_date": s["session_date"],
        "start_time": s["start_time"],
        "end_time": s["end_time"],
        "offering_id": s["offering_id"],
        "subject_code": s["subject_code"],
        "subject_name": s["subject_name"],
        "faculty_name": s["faculty_name"],
        "faculty_initials": s["faculty_initials"],
        "section_name": s["section_name"],
        "academic_year": s["academic_year"],
        "provenance": s["provenance"],
        "created_at": s["created_at"],
    })

# Flatten attendance records
attendance = []
for sess_id, recs in data["attendance_by_session"].items():
    attendance.extend(recs)

print(f"Total sessions to upload: {len(raw_sessions)}")
print(f"Total attendance records to upload: {len(attendance)}")

client = httpx.Client(timeout=45.0)

# 1. Clear previous simulation records
print("[1/3] Clearing previous demo records in Supabase...")
r1 = client.delete(f"{SUPABASE_URL}/rest/v1/demo_simulated_attendance?provenance=eq.DEMO_SIMULATED", headers=headers)
r2 = client.delete(f"{SUPABASE_URL}/rest/v1/demo_simulated_sessions?provenance=eq.DEMO_SIMULATED", headers=headers)
print(f"  Deleted: att={r1.status_code}, sess={r2.status_code}")
if r1.status_code not in (200, 204) or r2.status_code not in (200, 204):
    print("  Error clearing Supabase simulation tables:", r1.text[:200], r2.text[:200])
    sys.exit(1)

# 2. Upload sessions
print("[2/3] Uploading sessions...")
r_sess = client.post(f"{SUPABASE_URL}/rest/v1/demo_simulated_sessions", headers=headers, json=raw_sessions)
print(f"  Sessions status: {r_sess.status_code}")
if r_sess.status_code not in (200, 201):
    print("  Error:", r_sess.text[:200])
    sys.exit(1)

# 3. Upload attendance in chunks of 500
print(f"[3/3] Uploading {len(attendance)} attendance records in chunks...")
chunk_size = 500
total_chunks = (len(attendance) + chunk_size - 1) // chunk_size

for idx in range(total_chunks):
    chunk = attendance[idx * chunk_size:(idx + 1) * chunk_size]
    r_att = client.post(f"{SUPABASE_URL}/rest/v1/demo_simulated_attendance", headers=headers, json=chunk)
    if r_att.status_code not in (200, 201):
        print(f"  Chunk {idx+1}/{total_chunks} failed: {r_att.status_code} - {r_att.text[:200]}")
        sys.exit(1)
    else:
        print(f"  Chunk {idx+1}/{total_chunks} uploaded successfully ({len(chunk)} rows).")

client.close()
print("\n[COMPLETE] Demo simulation uploaded to Supabase Cloud.")
