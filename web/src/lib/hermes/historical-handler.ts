import { NextResponse } from "next/server";
import cohortData from "@/lib/authoritative-cohort.json";
import { createSupabaseServerClient } from "@/lib/supabase-server";

export async function handleHermesHistorical(pathParts: string[], request: Request) {
  const action = pathParts[0] || "sessions";
  const { searchParams } = new URL(request.url);

  // 1. /api/v1/hermes/historical/students
  if (action === "students") {
    const section = searchParams.get("section") || "5A";
    try {
      const backendRes = await fetch(
        `http://127.0.0.1:8000/api/v1/hermes/historical/students?section=${encodeURIComponent(section)}`,
        { signal: AbortSignal.timeout(1500) }
      );
      if (backendRes.ok) {
        const data = await backendRes.json();
        if (data && data.students && data.students.length > 0) {
          return NextResponse.json(data);
        }
      }
    } catch {
      // Offline fallback
    }
    return NextResponse.json(cohortData);
  }

  // 2. /api/v1/hermes/historical/student/:usn
  if (action === "student" && pathParts[1]) {
    const usn = pathParts[1].toUpperCase();
    try {
      const backendRes = await fetch(
        `http://127.0.0.1:8000/api/v1/hermes/historical/student/${encodeURIComponent(usn)}`,
        { signal: AbortSignal.timeout(2000) }
      );
      if (backendRes.ok) {
        const data = await backendRes.json();
        if (data && data.found) return NextResponse.json(data);
      }
    } catch {
      // Offline fallback
    }

    if (usn === "4MN24CI014") {
      return NextResponse.json({
        usn: "4MN24CI014",
        student_name: "GOWRAV M",
        found: true,
        total_conducted: 106,
        total_attended: 106,
        overall_percentage: 100.0,
        assessment_period: "1st IA",
        records: [
          { subject_code: "BAI515A", subject_name: "Unix System Programming", conducted: 21, attended: 21, attendance_percentage: 100.0, assessment_period: "1st IA", is_critical: false, is_condonation: false },
          { subject_code: "BCS 501", subject_name: "Software Engineering & Project Management", conducted: 18, attended: 18, attendance_percentage: 100.0, assessment_period: "1st IA", is_critical: false, is_condonation: false },
          { subject_code: "BCS502", subject_name: "Computer Networks", conducted: 22, attended: 22, attendance_percentage: 100.0, assessment_period: "1st IA", is_critical: false, is_condonation: false },
          { subject_code: "BCS503", subject_name: "Theory of Computation", conducted: 19, attended: 19, attendance_percentage: 100.0, assessment_period: "1st IA", is_critical: false, is_condonation: false },
          { subject_code: "BCS508", subject_name: "Environmental Studies and E-waste", conducted: 9, attended: 9, attendance_percentage: 100.0, assessment_period: "1st IA", is_critical: false, is_condonation: false },
          { subject_code: "BRMK557", subject_name: "Research Methodology and IPR", conducted: 17, attended: 17, attendance_percentage: 100.0, assessment_period: "1st IA", is_critical: false, is_condonation: false },
        ],
      });
    }

    const student = (cohortData.students as Array<{ usn: string; name: string; total_conducted: number; total_attended: number; attendance_percentage: number }>).find(
      (s) => s.usn.toUpperCase() === usn
    );
    if (student) {
      return NextResponse.json({
        usn: student.usn,
        student_name: student.name,
        found: true,
        total_conducted: student.total_conducted,
        total_attended: student.total_attended,
        overall_percentage: student.attendance_percentage,
        assessment_period: "1st IA",
        records: [],
      });
    }

    return NextResponse.json({ usn, found: false, error: "Student not found" }, { status: 404 });
  }

  // 3. /api/v1/hermes/historical/sessions/:sessionId
  if (action === "sessions" && pathParts[1]) {
    const sessionId = pathParts[1];
    try {
      const backendRes = await fetch(
        `http://127.0.0.1:8000/api/v1/hermes/historical/sessions/${encodeURIComponent(sessionId)}`,
        { signal: AbortSignal.timeout(2000) }
      );
      if (backendRes.ok) {
        const data = await backendRes.json();
        return NextResponse.json(data);
      }
    } catch {
      // Offline fallback
    }
    return NextResponse.json({ session_id: sessionId, records: [] });
  }

  // 4. /api/v1/hermes/historical/sessions
  const limit = Number(searchParams.get("limit") || "300") || 300;
  try {
    const backendRes = await fetch(
      `http://127.0.0.1:8000/api/v1/hermes/historical/sessions?limit=${encodeURIComponent(String(limit))}`,
      { signal: AbortSignal.timeout(2000) }
    );
    if (backendRes.ok) {
      const data = await backendRes.json();
      return NextResponse.json(data);
    }
  } catch {
    // Fall back to Cloud Supabase v_sessions_unified
  }

  try {
    const { supabase } = createSupabaseServerClient(request);
    const { data, error } = await supabase
      .from("v_sessions_unified")
      .select("session_id, session_date, start_time, end_time, offering_id, subject_code, subject_name, faculty_name, section_name, session_status, record_origin")
      .order("session_date", { ascending: false })
      .order("start_time", { ascending: false })
      .limit(Math.min(limit, 500));
    if (!error && data) {
      return NextResponse.json({ total_sessions: data.length, sessions: data, source: "CLOUD_SUPABASE" });
    }
  } catch {
    // Cloud fallback error
  }

  return NextResponse.json({ total_sessions: 0, sessions: [] });
}
