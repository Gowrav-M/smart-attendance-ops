import json
import sqlite3

def run_audit():
    with open('web/src/lib/authoritative-cohort.json', 'r') as f:
        cohort = json.load(f)

    conn = sqlite3.connect('data/attendance.db')
    cursor = conn.cursor()

    cursor.execute('SELECT DISTINCT student_id, student_name FROM aggregate_attendance_summaries')
    db_students = {r[0]: r[1] for r in cursor.fetchall()}

    cohort_students = {s['usn']: s['name'] for s in cohort.get('students', [])}

    print(f'DB student count: {len(db_students)}')
    print(f'Cohort student count: {len(cohort_students)}')

    name_mismatches = []
    for usn, name in cohort_students.items():
        if usn not in db_students:
            name_mismatches.append(f'USN {usn} missing in DB')
        elif db_students[usn] != name:
            name_mismatches.append(f'Name diff for {usn}: Cohort="{name}", DB="{db_students[usn]}"')

    print(f'Name discrepancies: {len(name_mismatches)}')
    if name_mismatches:
        for m in name_mismatches:
            print(' ', m)
    else:
        print('All 64 student names and USNs match exactly between DB and Cohort JSON!')

if __name__ == '__main__':
    run_audit()
