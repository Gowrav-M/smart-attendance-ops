import { NextResponse } from "next/server";
import { createSupabaseServerClient } from "@/lib/supabase-server";
import simulationData from "@/lib/demo-simulation-data.json";

let lastLiveSyncAt = 0;

async function ensureLiveSessionsSynced(supabase: ReturnType<typeof createSupabaseServerClient>["supabase"]) {
  const now = Date.now();
  if (now - lastLiveSyncAt < 15000) return;
  lastLiveSyncAt = now;
  try {
    await supabase.rpc("sync_and_finalize_live_sessions");
  } catch {
    // non-fatal if RPC is unavailable offline
  }
}

function resolveCanonicalFaculty(subjectCode: string, subjectName?: string | null): string {
  const code = (subjectCode || "").toUpperCase();
  const name = (subjectName || "").toUpperCase();
  if (code.includes("586") || name.includes("MINI PROJECT")) return "Prof. Abhilash R / Prof. Shreenidhi N Koppal";
  if (code.includes("504") || name.includes("DATA VISUALIZATION")) return "Mr. Vinay Kumar V K";
  if (code.includes("TRAIN") || code === "PTT" || name.includes("PLACEMENT")) return "Prof. Shreenidhi N Koppal";
  if (code.includes("559") || name.includes("MUSIC")) return "Dr. Sunil C";
  if (code.includes("NPTEL") || name.includes("NPTEL")) return "Prof. Gowthami CN";
  if (code.includes("501") || code.includes("SE") || name.includes("SOFTWARE ENGINEERING")) return "Prof. Abhilash R";
  if (code.includes("502") || code.includes("503-CN") || name.includes("COMPUTER NETWORK")) return "Prof. Sandhya R";
  if (code.includes("503") || code.includes("21CS51") || name.includes("THEORY OF COMPUTATION")) return "Prof. Shreenidhi N Koppal";
  if (code.includes("515") || name.includes("UNIX")) return "Mamatha N B";
  if (code.includes("508") || name.includes("ENVIRONMENTAL")) return "Prof. Kusma R";
  if (code.includes("557") || name.includes("RESEARCH METHODOLOGY")) return "Prof. Gowthami CN";
  return "Department Faculty";
}

export async function handleHermesSimulationApi(pathParts: string[], request: Request) {
  const { supabase } = createSupabaseServerClient(request);
  const action = pathParts[0] || "sessions";
  const { searchParams } = new URL(request.url);
  await ensureLiveSessionsSynced(supabase);

  // 1. /api/v1/hermes/simulation/sessions/:sessionId
  if (action === "sessions" && pathParts[1]) {
    const sessionId = pathParts[1];

    try {
      const { data: sessionData, error: sErr } = await supabase
        .from("v_sessions_unified")
        .select("*")
        .eq("session_id", sessionId)
        .single();

      if (!sErr && sessionData) {
        const [{ data: rosterData }, { data: allStudents }] = await Promise.all([
          supabase
            .from("v_attendance_unified")
            .select("record_id, student_id, student_usn, student_name, normalized_status, check_in_time, check_out_time, is_checked_out, exit_count, stay_duration_minutes, movement_events, verification_method, confidence_score")
            .eq("session_id", sessionId),
          supabase
            .from("students")
            .select("student_id, usn, is_active, users(full_name)")
            .eq("is_active", true)
            .order("usn", { ascending: true }),
        ]);

        const byUsn = new Map<string, {
          record_id: string;
          session_id: string;
          student_id: string;
          usn: string;
          student_name: string;
          status: string;
          check_in_time: string | null;
          check_out_time: string | null;
          is_checked_out: boolean;
          exit_count: number;
          stay_duration_minutes: number | null;
          movement_events: unknown[];
          verification_method: string | null;
          confidence_score: number | null;
        }>();

        for (const r of rosterData || []) {
          const usn = String(r.student_usn || "").toUpperCase();
          if (!usn || usn.startsWith("1MS") || String(r.student_name || "").includes("[FIXTURE]")) {
            continue;
          }
          byUsn.set(usn, {
            record_id: r.record_id,
            session_id: sessionId,
            student_id: r.student_id,
            usn,
            student_name: r.student_name || usn,
            status: r.normalized_status,
            check_in_time: r.check_in_time,
            check_out_time: r.check_out_time || null,
            is_checked_out: Boolean(r.is_checked_out),
            exit_count: Number(r.exit_count || 0),
            stay_duration_minutes: r.stay_duration_minutes !== null && r.stay_duration_minutes !== undefined ? Number(r.stay_duration_minutes) : null,
            movement_events: Array.isArray(r.movement_events) ? r.movement_events : [],
            verification_method: r.verification_method,
            confidence_score: r.confidence_score,
          });
        }

        for (const stu of allStudents || []) {
          const usn = String(stu.usn || "").toUpperCase();
          if (!usn || usn.startsWith("1MS21CS") || byUsn.has(usn)) continue;
          const uRel = (Array.isArray(stu.users) ? stu.users[0] : stu.users) as { full_name?: string } | null;
          byUsn.set(usn, {
            record_id: `unrecorded-${sessionId}-${stu.student_id}`,
            session_id: sessionId,
            student_id: stu.student_id,
            usn,
            student_name: uRel?.full_name || usn,
            status: "UNRECORDED",
            check_in_time: null,
            check_out_time: null,
            is_checked_out: false,
            exit_count: 0,
            stay_duration_minutes: null,
            movement_events: [],
            verification_method: null,
            confidence_score: null,
          });
        }

        const roster = Array.from(byUsn.values()).sort((a, b) => a.usn.localeCompare(b.usn));

        return NextResponse.json({
          provenance: "UNIFIED_ATTENDANCE_HISTORY",
          session: sessionData,
          roster,
        });
      }
    } catch {
      // fallback to bundled dataset
    }

    // Graceful fallback to bundled dataset
    const sessionMap = new Map<string, (typeof simulationData.sessions)[0]>();
    for (const s of simulationData.sessions) {
      sessionMap.set(s.session_id, s);
    }
    const session = sessionMap.get(sessionId);
    if (!session) {
      return NextResponse.json({ error: "Session not found", session_id: sessionId }, { status: 404 });
    }
    const attendanceMap = (simulationData.attendance_by_session as unknown) as Record<string, unknown[]>;
    const roster = attendanceMap[sessionId] || [];
    return NextResponse.json({
      provenance: "UNIFIED_ATTENDANCE_HISTORY",
      session,
      roster,
    });
  }

  // 2. /api/v1/hermes/simulation/sessions
  if (action === "sessions") {
    const subjectCode = searchParams.get("subject_code");
    const date = searchParams.get("date");
    const startDate = searchParams.get("start_date");
    const endDate = searchParams.get("end_date");
    const limitStr = searchParams.get("limit");
    const limit = limitStr ? parseInt(limitStr, 10) : 2000;

    try {
      let query = supabase
        .from("v_sessions_unified")
        .select("*")
        .neq("session_status", "CANCELLED")
        .order("session_date", { ascending: true })
        .order("start_time", { ascending: true });

      if (subjectCode && subjectCode !== "ALL") {
        query = query.ilike("subject_code", `%${subjectCode}%`);
      }

      if (date) {
        query = query.eq("session_date", date);
      } else {
        if (startDate) query = query.gte("session_date", startDate);
        if (endDate) query = query.lte("session_date", endDate);
      }

      const { data: dbSessions, error: qErr } = await query.limit(limit);

      if (!qErr && dbSessions && dbSessions.length > 0) {
        const maxDbDate = dbSessions.reduce(
          (max, s) => ((s.session_date || "") > max ? String(s.session_date) : max),
          ""
        );
        const existingIds = new Set(dbSessions.map((s) => s.session_id));
        let extraSessions = simulationData.sessions.filter(
          (s) => s.session_date <= "2026-11-30" && s.session_date > maxDbDate && !existingIds.has(s.session_id)
        );
        if (subjectCode && subjectCode !== "ALL") {
          extraSessions = extraSessions.filter(
            (s) =>
              s.subject_code.toUpperCase() === subjectCode.toUpperCase() ||
              s.subject_code.toUpperCase().includes(subjectCode.toUpperCase())
          );
        }
        if (date) {
          extraSessions = extraSessions.filter((s) => s.session_date === date);
        } else {
          if (startDate) extraSessions = extraSessions.filter((s) => s.session_date >= startDate);
          if (endDate) extraSessions = extraSessions.filter((s) => s.session_date <= endDate);
        }

        const combinedSessions = [...dbSessions, ...extraSessions].slice(0, limit);
        const breakdown: Record<string, number> = {};
        for (const s of combinedSessions) {
          const code = s.subject_code || "GENERAL";
          breakdown[code] = (breakdown[code] || 0) + 1;
        }

        return NextResponse.json({
          provenance: "UNIFIED_ATTENDANCE_HISTORY",
          total_matching: combinedSessions.length,
          total_sessions: combinedSessions.length,
          total_records: combinedSessions.length * 64,
          subject_breakdown: breakdown,
          sessions: combinedSessions,
        });
      }
    } catch {
      // fallback
    }

    // Fallback to bundled dataset
    let sessions = simulationData.sessions;
    if (subjectCode && subjectCode !== "ALL") {
      sessions = sessions.filter(
        (s) =>
          s.subject_code.toUpperCase() === subjectCode.toUpperCase() ||
          s.subject_code.toUpperCase().includes(subjectCode.toUpperCase())
      );
    }
    if (date) {
      sessions = sessions.filter((s) => s.session_date === date);
    } else {
      if (startDate) sessions = sessions.filter((s) => s.session_date >= startDate);
      if (endDate) sessions = sessions.filter((s) => s.session_date <= endDate);
    }

    return NextResponse.json({
      provenance: "UNIFIED_ATTENDANCE_HISTORY",
      total_matching: sessions.length,
      total_sessions: simulationData.total_sessions,
      total_records: simulationData.total_records,
      subject_breakdown: simulationData.subject_breakdown,
      sessions: sessions.slice(0, limit),
    });
  }

  // 3. /api/v1/hermes/simulation/students/:usn
  if (action === "students" && pathParts[1]) {
    const rawUsn = pathParts[1];
    const normalizedUsn = rawUsn.toUpperCase().trim();

    try {
      const [{ data: studentRecords, error: stErr }, { data: liveOfferings }] = await Promise.all([
        supabase
          .from("v_attendance_unified")
          .select("*")
          .eq("student_usn", normalizedUsn)
          .order("session_date", { ascending: true })
          .order("start_time", { ascending: true }),
        supabase
          .from("course_offerings")
          .select("is_fixture, subjects(code), faculty:faculty!course_offerings_primary_faculty_id_fkey(users(full_name))")
          .eq("is_active", true)
          .eq("is_fixture", false),
      ]);

      const dbFacultyByCode = new Map<string, string>();
      for (const row of liveOfferings || []) {
        const sub = (Array.isArray(row.subjects) ? row.subjects[0] : row.subjects) as { code?: string } | null;
        const fac = (Array.isArray(row.faculty) ? row.faculty[0] : row.faculty) as { users?: { full_name?: string } | null } | null;
        if (sub?.code && fac?.users?.full_name) {
          dbFacultyByCode.set(sub.code.replace(/\s+/g, "").toUpperCase(), fac.users.full_name);
        }
      }

      if (!stErr && studentRecords && studentRecords.length > 0) {
        let totalAttended = 0;
        const subjectStats: Record<
          string,
          { course_code: string; course_name: string; faculty: string; conducted: number; attended: number; percentage: number }
        > = {};

        const timeline = studentRecords.map((r, idx) => {
          const norm = String(r.normalized_status || "").toUpperCase();
          const isPresent = ["PRESENT", "LATE", "EXCUSED", "EXCUSED_MEDICAL", "EXCUSED_MEDICAL_OD", "EXCUSED_OD"].includes(norm);
          if (isPresent) totalAttended++;

          const subCode = r.subject_code || "GENERAL";
          const facultyName =
            dbFacultyByCode.get(subCode.replace(/\s+/g, "").toUpperCase()) ||
            resolveCanonicalFaculty(subCode, r.subject_name);
          if (!subjectStats[subCode]) {
            subjectStats[subCode] = {
              course_code: subCode,
              course_name: r.subject_name || subCode,
              faculty: facultyName,
              conducted: 0,
              attended: 0,
              percentage: 0,
            };
          }
          subjectStats[subCode].conducted++;
          if (isPresent) subjectStats[subCode].attended++;

          return {
            record_id: r.record_id || `rec-${r.session_id}-${idx}`,
            session_id: r.session_id,
            date: r.session_date,
            start_time: r.start_time,
            end_time: r.end_time,
            subject_code: subCode,
            subject_name: r.subject_name || "",
            faculty_name: facultyName,
            status: r.normalized_status,
            raw_status: r.raw_status,
            check_in_time: r.check_in_time,
            check_out_time: r.check_out_time || null,
            is_checked_out: Boolean(r.is_checked_out),
            exit_count: Number(r.exit_count || 0),
            stay_duration_minutes: r.stay_duration_minutes !== null && r.stay_duration_minutes !== undefined ? Number(r.stay_duration_minutes) : null,
            verification_method: r.verification_method || (isPresent ? "FACIAL_BIOMETRIC" : null),
            confidence_score: r.confidence_score,
            record_origin: r.record_origin,
          };
        });

        for (const code of Object.keys(subjectStats)) {
          const st = subjectStats[code];
          st.percentage = st.conducted > 0 ? Number(((st.attended / st.conducted) * 100).toFixed(2)) : 0;
        }

        const totalConducted = studentRecords.length;
        const overallPercentage = totalConducted > 0 ? Number(((totalAttended / totalConducted) * 100).toFixed(2)) : 0;
        let vtuEligibility = "CRITICAL_SHORTAGE (<75%)";
        if (overallPercentage >= 85.0) {
          vtuEligibility = "EXEMPLARY_COMPLIANT (>=85%)";
        } else if (overallPercentage >= 75.0) {
          vtuEligibility = "CONDONATION_ELIGIBLE (75-84.99%)";
        }

        const studentName = studentRecords[0]?.student_name || normalizedUsn;

        return NextResponse.json({
          provenance: "UNIFIED_ATTENDANCE_HISTORY",
          usn: normalizedUsn,
          student_name: studentName,
          total_conducted: totalConducted,
          total_attended: totalAttended,
          overall_percentage: overallPercentage,
          vtu_eligibility: vtuEligibility,
          subject_breakdown: Object.values(subjectStats),
          timeline,
        });
      }
    } catch {
      // fallback
    }

    // Fallback to simulationData
    const sessionMap = new Map<string, (typeof simulationData.sessions)[0]>();
    for (const s of simulationData.sessions) {
      sessionMap.set(s.session_id, s);
    }
    const studentMap = (simulationData.attendance_by_student as unknown) as Record<
      string,
      Array<{ session_id: string; status: string; check_in_time: string | null; confidence_score: number | null }>
    >;
    const records = studentMap[normalizedUsn];
    if (!records || records.length === 0) {
      return NextResponse.json({ error: "Student not found in unified records", usn: normalizedUsn }, { status: 404 });
    }

    let totalAttended = 0;
    const subjectStats: Record<string, { course_code: string; course_name: string; faculty: string; conducted: number; attended: number; percentage: number }> = {};

    const timeline = records.map((r, idx) => {
      const s = sessionMap.get(r.session_id);
      const isPresent = r.status === "PRESENT";
      if (isPresent) totalAttended++;

      const subCode = s ? s.subject_code : "UNKNOWN";
      if (!subjectStats[subCode]) {
        subjectStats[subCode] = {
          course_code: subCode,
          course_name: s ? s.subject_name : subCode,
          faculty: s ? s.faculty_name : "Department Faculty",
          conducted: 0,
          attended: 0,
          percentage: 0,
        };
      }
      subjectStats[subCode].conducted++;
      if (isPresent) subjectStats[subCode].attended++;

      return {
        record_id: `rec-${r.session_id}-${idx}`,
        session_id: r.session_id,
        date: s ? s.session_date : "",
        start_time: s ? s.start_time : "",
        end_time: s ? s.end_time : "",
        subject_code: subCode,
        subject_name: s ? s.subject_name : "",
        faculty_name: s ? s.faculty_name : "",
        status: r.status,
        check_in_time: r.check_in_time,
        verification_method: isPresent ? "FACIAL_BIOMETRIC" : null,
        confidence_score: r.confidence_score,
      };
    });

    for (const code of Object.keys(subjectStats)) {
      const st = subjectStats[code];
      st.percentage = st.conducted > 0 ? Number(((st.attended / st.conducted) * 100).toFixed(2)) : 0;
    }

    const totalConducted = records.length;
    const overallPercentage = totalConducted > 0 ? Number(((totalAttended / totalConducted) * 100).toFixed(2)) : 0;
    let vtuEligibility = "CRITICAL_SHORTAGE (<75%)";
    if (overallPercentage >= 85.0) {
      vtuEligibility = "EXEMPLARY_COMPLIANT (>=85%)";
    } else if (overallPercentage >= 75.0) {
      vtuEligibility = "CONDONATION_ELIGIBLE (75-84.99%)";
    }

    const firstSession = records[0] ? sessionMap.get(records[0].session_id) : null;
    const firstSessionAttendance = firstSession
      ? ((simulationData.attendance_by_session as unknown) as Record<string, Array<{ usn: string; student_name: string }>>)[firstSession.session_id]
      : [];
    const foundStudent = firstSessionAttendance?.find((item) => item.usn === normalizedUsn);
    const studentName = foundStudent?.student_name || "Gowrav M";

    return NextResponse.json({
      provenance: "UNIFIED_ATTENDANCE_HISTORY",
      usn: normalizedUsn,
      student_name: studentName,
      total_conducted: totalConducted,
      total_attended: totalAttended,
      overall_percentage: overallPercentage,
      vtu_eligibility: vtuEligibility,
      subject_breakdown: Object.values(subjectStats),
      timeline,
    });
  }

  // 4. /api/v1/hermes/simulation/export
  if (action === "export") {
    const sessionId = searchParams.get("session_id");
    const subjectCode = searchParams.get("subject_code");
    const date = searchParams.get("date");

    const csvRows: string[] = [
      `"PROVENANCE: UNIFIED_ATTENDANCE_HISTORY (Maharaja Institute of Technology Thandavapura - 5th Sem CSE (AI & ML) 5A)"`,
      `""`,
      `"Session ID","Date","Start Time","End Time","Subject Code","Subject Name","Faculty Name","USN","Student Name","Status","Check-In Time","Verification Method","Biometric Confidence","Record Origin"`,
    ];

    try {
      let query = supabase.from("v_attendance_unified").select("*");
      if (sessionId) query = query.eq("session_id", sessionId);
      if (subjectCode && subjectCode !== "ALL") query = query.ilike("subject_code", `%${subjectCode}%`);
      if (date) query = query.eq("session_date", date);

      const { data: recs, error: expErr } = await query
        .order("session_date", { ascending: true })
        .order("start_time", { ascending: true });

      if (!expErr && recs && recs.length > 0) {
        for (const r of recs) {
          csvRows.push(
            `"${r.session_id}","${r.session_date}","${r.start_time}","${r.end_time}","${r.subject_code || ""}","${r.subject_name || ""}","Department Faculty","${r.student_usn}","${r.student_name}","${r.normalized_status}","${r.check_in_time || "N/A"}","${r.verification_method || "N/A"}","${r.confidence_score !== null ? r.confidence_score : "N/A"}","${r.record_origin}"`
          );
        }

        const csvContent = csvRows.join("\r\n");
        const filename = sessionId ? `attendance_unified_${sessionId.slice(0, 8)}.csv` : `attendance_unified_history.csv`;

        return new NextResponse(csvContent, {
          status: 200,
          headers: {
            "Content-Type": "text/csv; charset=utf-8",
            "Content-Disposition": `attachment; filename="${filename}"`,
          },
        });
      }
    } catch {
      // fallback
    }

    // Fallback export
    const sessionMap = new Map<string, (typeof simulationData.sessions)[0]>();
    for (const s of simulationData.sessions) {
      sessionMap.set(s.session_id, s);
    }
    const attendanceMap = (simulationData.attendance_by_session as unknown) as Record<
      string,
      Array<{ usn: string; student_name: string; status: string; check_in_time: string | null; verification_method: string | null; confidence_score: number | null }>
    >;

    let targetSessions = simulationData.sessions;
    if (sessionId) {
      const single = sessionMap.get(sessionId);
      targetSessions = single ? [single] : [];
    } else {
      if (subjectCode && subjectCode !== "ALL") {
        targetSessions = targetSessions.filter((s) => s.subject_code.includes(subjectCode));
      }
      if (date) {
        targetSessions = targetSessions.filter((s) => s.session_date === date);
      }
    }

    for (const s of targetSessions) {
      const records = attendanceMap[s.session_id] || [];
      for (const r of records) {
        csvRows.push(
          `"${s.session_id}","${s.session_date}","${s.start_time}","${s.end_time}","${s.subject_code}","${s.subject_name}","${s.faculty_name}","${r.usn}","${r.student_name}","${r.status}","${r.check_in_time || "N/A"}","${r.verification_method || "N/A"}","${r.confidence_score !== null ? r.confidence_score : "N/A"}","HISTORICAL_DATASET"`
        );
      }
    }

    const csvContent = csvRows.join("\r\n");
    const filename = sessionId ? `attendance_unified_${sessionId.slice(0, 8)}.csv` : `attendance_unified_history.csv`;

    return new NextResponse(csvContent, {
      status: 200,
      headers: {
        "Content-Type": "text/csv; charset=utf-8",
        "Content-Disposition": `attachment; filename="${filename}"`,
      },
    });
  }

  return NextResponse.json({ error: "Invalid simulation action", action }, { status: 400 });
}
