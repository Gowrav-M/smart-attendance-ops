---
name: academic-shortage-advisor
description: "Analyze VTU attendance shortages (75% condonation and 85% eligibility thresholds), calculate exact recovery classes needed, and track detention risk."
version: 1.0.0
author: MIT Thandavapura & Nous Hermes
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [vtu, shortage, attendance-math, detention-risk, academic-advisory]
---

# Academic Shortage Advisor Skill

Use this skill when analyzing student attendance shortages under Visvesvaraya Technological University (VTU) guidelines, identifying students at risk of semester detention, or calculating recovery trajectories.

## VTU Regulatory Model

Under VTU regulations for semester exams:
- **Standard Requirement:** $\ge 85.0\%$ overall attendance (`ELIGIBLE`).
- **Medical / Institutional Condonation Window:** $75.0\% - 84.9\%$ (`CONDONATION_REQUIRED` - requires Principal/Dean approval and medical certificates).
- **Critical Shortage / Detention:** $< 75.0\%$ (`CRITICAL_SHORTAGE` - student cannot sit for external university exams).

## Core Directives

1. **Invoke Shortage Tool:**
   Call `academic_operations.get_student_shortage_analysis(course_code, student_id, threshold_percentage)`.

2. **For Individual Student Inquiries:**
   Provide the exact statutory recovery math:
   - Total conducted classes and classes attended.
   - Current attendance percentage.
   - **Consecutive Recovery Classes Required ($x$):**
     $$x = \max\left(0, \left\lceil \frac{P \cdot T - A}{1 - P} \right\rceil\right)$$
     where $P = \text{target percentage}$ (e.g. 0.75 or 0.85), $T = \text{total conducted}$, $A = \text{attended}$.
   - **Maximum Missable Classes ($m$):**
     $$m = \max\left(0, \left\lfloor \frac{A}{P} - T \right\rfloor\right)$$
   - Clear advice on whether condonation paperwork is needed.

3. **For Course Roster Summaries:**
   - Present a ranked table of students at risk, sorted from most severe deficit to borderline.
   - Highlight those who can realistically recover before the semester deadline.
