import openpyxl, re

wb = openpyxl.load_workbook(r'D:\downloads\5th sem attendence shortage.xlsx', data_only=True)
ws = wb['Sheet2']

subjects = []
for c in range(4, 16, 2):
    raw_sub = ws.cell(2, c).value.replace('\n', ' / ')
    raw_cls = ws.cell(3, c).value
    m = re.search(r'\((\s*\d+)\)', str(raw_cls))
    conducted = int(m.group(1)) if m else 0
    subjects.append({'code': raw_sub, 'col': c, 'conducted': conducted})

subj_stats = {s['code']: {'conducted': s['conducted'], 'below_85': [], 'below_75': [], 'total_att': 0} for s in subjects}
students_shortage_count = {}

for r in range(4, 68):
    usn = str(ws.cell(r, 2).value).strip()
    name = str(ws.cell(r, 3).value).strip()
    students_shortage_count[usn] = {'name': name, 'shortages_85': [], 'shortages_75': []}
    
    for s in subjects:
        att = ws.cell(r, s['col']).value
        pct = float(ws.cell(r, s['col']+1).value or 0)
        subj_stats[s['code']]['total_att'] += (att or 0)
        
        if pct < 75.0:
            subj_stats[s['code']]['below_75'].append((usn, name, att, pct))
            students_shortage_count[usn]['shortages_75'].append((s['code'], pct))
        elif pct < 85.0:
            subj_stats[s['code']]['below_85'].append((usn, name, att, pct))
            students_shortage_count[usn]['shortages_85'].append((s['code'], pct))

print('=== 1st IA ATTENDANCE AUDIT (Sheet2) ===')
for code, data in subj_stats.items():
    avg_att = data['total_att'] / (64 * data['conducted']) * 100
    b75 = len(data['below_75'])
    b85 = len(data['below_85'])
    tot = b75 + b85
    print(f"{code} (Conducted: {data['conducted']}):")
    print(f"   Average Attendance: {avg_att:.2f}%")
    print(f"   Critical Shortage (<75%): {b75} students")
    print(f"   Warning Shortage (75-84.9%): {b85} students")
    print(f"   Total Below 85%: {tot} students")

students_any_shortage = [u for u, d in students_shortage_count.items() if d['shortages_75'] or d['shortages_85']]
students_crit_shortage = [u for u, d in students_shortage_count.items() if d['shortages_75']]
print(f"\nTotal unique students with ANY shortage (<85% in at least 1 subject): {len(students_any_shortage)} / 64")
print(f"Total unique students with CRITICAL shortage (<75% in at least 1 subject): {len(students_crit_shortage)} / 64")

print('\n--- Students with Critical Shortage (<75%) in at least 1 subject ---')
for usn, d in students_shortage_count.items():
    if d['shortages_75']:
        print(f"{usn} - {d['name']}:")
        for s, pct in d['shortages_75']:
            print(f"   CRITICAL (<75%): {s} -> {pct}%")
        for s, pct in d['shortages_85']:
            print(f"   WARNING (75-85%):  {s} -> {pct}%")
