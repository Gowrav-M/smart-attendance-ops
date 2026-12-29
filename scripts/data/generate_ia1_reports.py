"""
Phase 5.6 Comprehensive IA-1 Attendance & Shortage Report Generator.
Generates:
1. reports/MIT_5th_Sem_IA1_Complete_Attendance.xlsx (Multi-tab Excel register)
2. reports/MIT_5th_Sem_IA1_Shortage_Report.xlsx (Formatted Shortage lists)
3. reports/MIT_5th_Sem_IA1_Student_Summaries.json (Machine-readable JSON roster)
4. reports/MIT_5th_Sem_IA1_Attendance_Shortage_Notice.pdf (Official ReportLab institutional notice)
"""

from __future__ import annotations
import json
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

from app.services.hermes.mcp_server import do_get_ia_attendance_report

REPORTS_DIR = Path("reports")
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

def generate_all_ia1_reports():
    data = do_get_ia_attendance_report("1st IA")
    assert "error" not in data, f"Error generating IA report: {data}"

    print(f"Loaded IA-1 data: {data['total_students']} students across {data['total_subjects']} subjects.")

    # 1. Generate JSON Summary
    json_path = REPORTS_DIR / "MIT_5th_Sem_IA1_Student_Summaries.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    print(f"Generated JSON Roster at: {json_path}")

    # Styles for Excel
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1F497D", end_color="1F497D", fill_type="solid")
    sub_fill = PatternFill(start_color="DCE6F1", end_color="DCE6F1", fill_type="solid")
    crit_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid") # Light red
    warn_fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid") # Light yellow
    good_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid") # Light green
    bold_font = Font(name="Calibri", size=10, bold=True)
    normal_font = Font(name="Calibri", size=10)
    thin_border = Border(
        left=Side(style='thin', color='D9D9D9'),
        right=Side(style='thin', color='D9D9D9'),
        top=Side(style='thin', color='D9D9D9'),
        bottom=Side(style='thin', color='D9D9D9')
    )

    # 2. Complete Multi-Tab Attendance Register
    wb_complete = openpyxl.Workbook()
    ws_main = wb_complete.active
    ws_main.title = "IA1_Complete_Register"

    # Title block
    ws_main.merge_cells("A1:V1")
    ws_main["A1"] = "MAHARAJA INSTITUTE OF TECHNOLOGY THANDAVAPURA"
    ws_main["A1"].font = Font(name="Calibri", size=14, bold=True, color="1F497D")
    ws_main["A1"].alignment = Alignment(horizontal="center")

    ws_main.merge_cells("A2:V2")
    ws_main["A2"] = "DEPARTMENT OF COMPUTER SCIENCE AND ENGINEERING (AI & ML) — 5th SEMESTER"
    ws_main["A2"].font = Font(name="Calibri", size=11, bold=True)
    ws_main["A2"].alignment = Alignment(horizontal="center")

    ws_main.merge_cells("A3:V3")
    ws_main["A3"] = "OFFICIAL 1st IA CUMULATIVE ATTENDANCE REGISTER (106 TOTAL CONDUCTED SESSIONS)"
    ws_main["A3"].font = Font(name="Calibri", size=11, italic=True)
    ws_main["A3"].alignment = Alignment(horizontal="center")

    # Column Headers (Row 5)
    headers = ["SL NO.", "USN", "STUDENT NAME"]
    sub_headers = ["", "", ""]
    
    for s in data["subject_summaries"]:
        headers.extend([f"{s['original_subject_code']}\n({s['classes_conducted']} Classes)", "", ""])
        sub_headers.extend(["Attended", "Not Attended", "%"])

    headers.extend(["OVERALL SUMMARY", "", "", "VTU 22OB4 ELIGIBILITY"])
    sub_headers.extend(["Total Attended", "Total Not Attended", "Overall %", "Shortage Status"])

    ws_main.append([]) # Row 4 blank
    ws_main.append(headers) # Row 5
    ws_main.append(sub_headers) # Row 6

    # Style header rows
    for col_idx in range(1, len(headers) + 1):
        c5 = ws_main.cell(5, col_idx)
        c6 = ws_main.cell(6, col_idx)
        c5.font = header_font
        c5.fill = header_fill
        c5.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c6.font = Font(name="Calibri", size=9, bold=True, color="1F497D")
        c6.fill = sub_fill
        c6.alignment = Alignment(horizontal="center", vertical="center")

    # Populate Student Rows
    for idx, st in enumerate(data["student_summaries"], start=1):
        row_vals = [idx, st["usn"], st["name"]]
        
        for s in data["subject_summaries"]:
            s_rec = st["subjects"].get(s["subject_code"], {})
            att = s_rec.get("attended", 0)
            not_att = s_rec.get("not_attended", 0)
            pct = s_rec.get("percentage", 0.0)
            row_vals.extend([att, not_att, pct])

        elig = "ELIGIBLE (>=85%)"
        if st["has_critical_shortage"]:
            elig = "CRITICAL (<75%)"
        elif st["has_warning_shortage"]:
            elig = "WARNING (75-85%)"

        row_vals.extend([st["total_attended"], st["total_not_attended"], st["overall_percentage"], elig])
        ws_main.append(row_vals)

        current_row = 6 + idx
        for c_idx in range(1, len(row_vals) + 1):
            cell = ws_main.cell(current_row, c_idx)
            cell.font = normal_font
            cell.border = thin_border
            if c_idx in (1, 2):
                cell.alignment = Alignment(horizontal="center")
            elif c_idx == 3:
                cell.alignment = Alignment(horizontal="left")
            else:
                cell.alignment = Alignment(horizontal="center")

        # Color overall percentage
        pct_cell = ws_main.cell(current_row, len(row_vals) - 1)
        elig_cell = ws_main.cell(current_row, len(row_vals))
        if st["has_critical_shortage"]:
            pct_cell.fill = crit_fill
            elig_cell.fill = crit_fill
            elig_cell.font = bold_font
        elif st["has_warning_shortage"]:
            pct_cell.fill = warn_fill
            elig_cell.fill = warn_fill
        else:
            pct_cell.fill = good_fill

    # Adjust column widths
    for col in ws_main.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = openpyxl.utils.get_column_letter(col[0].column)
        ws_main.column_dimensions[col_letter].width = max(max_len + 3, 10)

    # Tab 2: Subject Summaries & Shortage Breakdown
    ws_sub = wb_complete.create_sheet(title="Subject_Summaries")
    ws_sub.append(["Subject Code", "Original Code", "Full Subject Name", "Conducted", "Average %", "Critical Shortages (<75%)", "Warning Shortages (75-85%)", "Total Shortage Count"])
    for cell in ws_sub[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    for s in data["subject_summaries"]:
        ws_sub.append([
            s["subject_code"],
            s["original_subject_code"],
            s["subject_name"],
            s["classes_conducted"],
            s["average_attendance_percentage"],
            s["critical_shortage_count"],
            s["warning_shortage_count"],
            s["total_shortage_count"],
        ])

    complete_xlsx_path = REPORTS_DIR / "MIT_5th_Sem_IA1_Complete_Attendance.xlsx"
    wb_complete.save(complete_xlsx_path)
    print(f"Generated Complete Attendance Register at: {complete_xlsx_path}")

    # 3. Formatted Shortage-Only Excel Report
    wb_shortage = openpyxl.Workbook()
    ws_short = wb_shortage.active
    ws_short.title = "IA1_Shortage_Lists"

    ws_short.merge_cells("A1:G1")
    ws_short["A1"] = "MIT THANDAVAPURA — CSE (AI&ML) 5th SEMESTER"
    ws_short["A1"].font = Font(name="Calibri", size=14, bold=True, color="C00000")
    ws_short["A1"].alignment = Alignment(horizontal="center")

    ws_short.merge_cells("A2:G2")
    ws_short["A2"] = "1st IA OFFICIAL ATTENDANCE SHORTAGE NOTICE (<85% THRESHOLD)"
    ws_short["A2"].font = Font(name="Calibri", size=11, bold=True)
    ws_short["A2"].alignment = Alignment(horizontal="center")

    ws_short.append([])
    ws_short.append(["Category", "USN", "Student Name", "Subject Code", "Subject Name", "Attended / Conducted", "Attendance %"])
    for cell in ws_short[4]:
        cell.font = header_font
        cell.fill = PatternFill(start_color="C00000", end_color="C00000", fill_type="solid")
        cell.alignment = Alignment(horizontal="center")

    # Add Critical Shortage Section
    for s in data["subject_summaries"]:
        for st in s["critical_shortage_students"]:
            ws_short.append([
                "CRITICAL (<75%)",
                st["usn"],
                st["name"],
                s["subject_code"],
                s["subject_name"],
                f"{st['attended']} / {st['conducted']}",
                f"{st['percentage']}%",
            ])
            r_idx = ws_short.max_row
            for c in range(1, 8):
                ws_short.cell(r_idx, c).fill = crit_fill
                ws_short.cell(r_idx, c).border = thin_border

    # Add Warning Shortage Section
    for s in data["subject_summaries"]:
        for st in s["warning_shortage_students"]:
            ws_short.append([
                "WARNING (75-85%)",
                st["usn"],
                st["name"],
                s["subject_code"],
                s["subject_name"],
                f"{st['attended']} / {st['conducted']}",
                f"{st['percentage']}%",
            ])
            r_idx = ws_short.max_row
            for c in range(1, 8):
                ws_short.cell(r_idx, c).fill = warn_fill
                ws_short.cell(r_idx, c).border = thin_border

    shortage_xlsx_path = REPORTS_DIR / "MIT_5th_Sem_IA1_Shortage_Report.xlsx"
    wb_shortage.save(shortage_xlsx_path)
    print(f"Generated Shortage Report at: {shortage_xlsx_path}")

    # 4. Generate Institutional PDF Shortage Notice
    pdf_path = REPORTS_DIR / "MIT_5th_Sem_IA1_Attendance_Shortage_Notice.pdf"
    doc = SimpleDocTemplate(str(pdf_path), pagesize=letter, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontSize=15,
        leading=18,
        alignment=1, # Center
        textColor=colors.HexColor('#1F497D')
    )
    subtitle_style = ParagraphStyle(
        'DocSub',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        alignment=1,
        textColor=colors.HexColor('#333333')
    )
    notice_style = ParagraphStyle(
        'DocNotice',
        parent=styles['Heading2'],
        fontSize=12,
        leading=15,
        alignment=1,
        textColor=colors.HexColor('#C00000')
    )
    cell_style = ParagraphStyle('Cell', parent=styles['Normal'], fontSize=8, leading=10)
    crit_cell_style = ParagraphStyle('CritCell', parent=styles['Normal'], fontSize=8, leading=10, textColor=colors.HexColor('#9C0006'))

    elements = []
    elements.append(Paragraph("MAHARAJA INSTITUTE OF TECHNOLOGY THANDAVAPURA", title_style))
    elements.append(Paragraph("Department of Computer Science & Engineering (Artificial Intelligence & Machine Learning)", subtitle_style))
    elements.append(Spacer(1, 8))
    elements.append(Paragraph("<b>CIRCULAR: 1st INTERNAL ASSESSMENT ATTENDANCE SHORTAGE LIST</b>", notice_style))
    elements.append(Spacer(1, 6))
    elements.append(Paragraph("As per Visvesvaraya Technological University (VTU) Regulations Clauses 22OB4.1 to 22OB4.4, students having attendance below 85% in theory courses are listed below. Students with attendance below 75% are in <b>Critical Shortage</b> status.", subtitle_style))
    elements.append(Spacer(1, 10))

    # Summary Stats Table
    summary_data = [
        ["Total Enrolled Students", "Total Lectures Conducted", "Warning Band (75-85%)", "Critical Shortage (<75%)"],
        [str(data['total_students']), str(data['total_classes_conducted']), f"{data['unique_students_in_any_shortage'] - data['unique_students_in_critical_shortage']} Students", f"{data['unique_students_in_critical_shortage']} Students"]
    ]
    t_summary = Table(summary_data, colWidths=[130, 130, 140, 140])
    t_summary.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1F497D')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,-1), 9),
        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
        ('TOPPADDING', (0,0), (-1,-1), 5),
        ('BACKGROUND', (0,1), (-1,1), colors.HexColor('#F2F2F2')),
        ('GRID', (0,0), (-1,-1), 1, colors.HexColor('#B0C4DE'))
    ]))
    elements.append(t_summary)
    elements.append(Spacer(1, 14))

    # Critical Shortage Students Table
    elements.append(Paragraph("<b>1. CRITICAL DETENTION RISK STUDENTS (&lt; 75% IN ONE OR MORE SUBJECTS)</b>", ParagraphStyle('H3', parent=styles['Heading3'], fontSize=10, textColor=colors.HexColor('#9C0006'))))
    elements.append(Spacer(1, 4))

    crit_table_data = [["USN", "Student Name", "Subject", "Conducted", "Attended", "Not Attended", "Percentage", "Status"]]
    for s in data["subject_summaries"]:
        for st in s["critical_shortage_students"]:
            crit_table_data.append([
                st["usn"],
                st["name"],
                s["original_subject_code"],
                str(st["conducted"]),
                str(st["attended"]),
                str(st["not_attended"]),
                f"{st['percentage']}%",
                "CRITICAL (<75%)"
            ])

    t_crit = Table(crit_table_data, colWidths=[70, 130, 95, 50, 45, 50, 50, 50])
    t_crit.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#9C0006')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,-1), 7.5),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.HexColor('#FFECEC'), colors.whitesmoke]),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#D99B9B')),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
        ('TOPPADDING', (0,0), (-1,-1), 3),
    ]))
    elements.append(t_crit)
    elements.append(Spacer(1, 20))

    # Signature Block
    sig_data = [
        ["Prof. Sandhya R\nClass Teacher", "Prof. Mamatha N B\nFaculty In-Charge (USP)", "Head of Department\nCSE (AI & ML)", "Principal\nMIT Thandavapura"]
    ]
    t_sig = Table(sig_data, colWidths=[135, 135, 135, 135])
    t_sig.setStyle(TableStyle([
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('FONTNAME', (0,0), (-1,-1), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,-1), 8),
        ('TOPPADDING', (0,0), (-1,-1), 20),
    ]))
    elements.append(t_sig)

    doc.build(elements)
    print(f"Generated Institutional PDF Notice at: {pdf_path}")

    return {
        "complete_excel": str(complete_xlsx_path),
        "shortage_excel": str(shortage_xlsx_path),
        "json_roster": str(json_path),
        "pdf_notice": str(pdf_path),
    }

if __name__ == "__main__":
    generate_all_ia1_reports()
