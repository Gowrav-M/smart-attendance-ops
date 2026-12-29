"use client";

import React, { useState, useEffect, useCallback, useMemo } from "react";
import { type DateRange } from "react-day-picker";
import CustomRangeSelectDemo from "@/components/ui/calendar-range-select";
import { AttendancePulse, type PulseSessionDot } from "@/components/ui/attendance-pulse";
import { AttendanceScoreRing } from "@/components/ui/attendance-score-ring";
import { useAuth } from "@/lib/auth-context";
import { ProtectedRoute } from "@/components/protected-route";
import { EvidenceAttachmentViewer, EvidenceFilePickerPreview } from "@/components/evidence-attachment";
import { supabase } from "@/lib/supabase";
import { useSupabaseRealtime } from "@/lib/use-supabase-realtime";
import { computeVtuAttendance } from "@/lib/vtu";
import { deriveUsnFromEmail } from "@/lib/vtu-usn";
import { getCurrentISTDate } from "@/lib/timetable-detector";
import {
  CANONICAL_OFFICIAL_FACULTY,
  fetchLiveScheduleCatalog,
  formatLocalIsoDate,
  mergeScheduleForDate,
  type LiveScheduleCatalog,
  type StudentDotLike,
} from "@/lib/schedule-utils";
import { SubjectAttendance, CorrectionRequest, TimetableSlot } from "@/lib/types";
import {
  Clock,
  AlertTriangle,
  CheckCircle2,
  Send,
  PlusCircle,
  ShieldAlert,
  Info,
  Loader2,
  TrendingUp,
  Filter,
  User,
  BookOpen,
  CalendarDays,
  Plus,
} from "lucide-react";

interface AttendanceDot extends PulseSessionDot {
  offeringId: string;
  subjectName: string;
  startTime?: string;
  endTime?: string;
  method?: string;
  isFuture?: boolean;
  checkOutTime?: string | null;
  isCheckedOut?: boolean;
  exitCount?: number;
  stayDurationMinutes?: number | null;
}

const PASTEL_THEMES = [
  {
    bg: "bento-card-yellow",
    border: "border-[#E2C048]/60",
    text: "text-[#2B2305]",
    badge: "bg-white/75 text-[#2B2305] border border-[#2B2305]/10",
    progress: "bg-[#2B2305]",
    accent: "text-[#2B2305]/80",
  },
  {
    bg: "bento-card-rose",
    border: "border-[#E89FC7]/60",
    text: "text-[#3E172E]",
    badge: "bg-white/75 text-[#3E172E] border border-[#3E172E]/10",
    progress: "bg-[#3E172E]",
    accent: "text-[#3E172E]/80",
  },
  {
    bg: "bento-card-sage",
    border: "border-[#ADBF76]/60",
    text: "text-[#212B10]",
    badge: "bg-white/75 text-[#212B10] border border-[#212B10]/10",
    progress: "bg-[#212B10]",
    accent: "text-[#212B10]/80",
  },
  {
    bg: "bento-card-sky",
    border: "border-[#91B4DE]/60",
    text: "text-[#13263A]",
    badge: "bg-white/75 text-[#13263A] border border-[#13263A]/10",
    progress: "bg-[#13263A]",
    accent: "text-[#13263A]/80",
  },
];

interface TimelineDayGroup {
  isoDate: string;
  label: string;
  slots: TimetableSlot[];
  presentCount: number;
  absentCount: number;
  excusedCount: number;
}

function StudentPortalContent() {
  const { user } = useAuth();
  const [subjects, setSubjects] = useState<SubjectAttendance[]>([]);
  const [timetable, setTimetable] = useState<TimetableSlot[]>([]);
  const [disputes, setDisputes] = useState<CorrectionRequest[]>([]);
  const [sessionDots, setSessionDots] = useState<AttendanceDot[]>([]);
  const [sessionsList, setSessionsList] = useState<
    Array<{ session_id: string; session_date: string; subject_code: string; subject_name: string; offering_id: string }>
  >([]);
  const [isLoadingData, setIsLoadingData] = useState(true);
  const [isDisputeModalOpen, setIsDisputeModalOpen] = useState(false);

  // Q1 Option B Course Filter & Chronological Sorting
  const [selectedCourseFilter, setSelectedCourseFilter] = useState<string>("ALL");

  // Form state for dispute request
  const [selectedSessionId, setSelectedSessionId] = useState("");
  const [claimedStatus, setClaimedStatus] = useState<"PRESENT" | "EXCUSED">("PRESENT");
  const [reason, setReason] = useState("");
  const [evidenceFile, setEvidenceFile] = useState<File | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitSuccess, setSubmitSuccess] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  // Real IST calendar date state (auto-refreshes every minute so upcoming/live transitions happen cleanly)
  const [istToday, setIstToday] = useState<Date>(() => getCurrentISTDate());
  useEffect(() => {
    const timer = window.setInterval(() => {
      setIstToday(getCurrentISTDate());
    }, 60_000);
    return () => window.clearInterval(timer);
  }, []);

  const istTodayIso = useMemo(() => formatLocalIsoDate(istToday), [istToday]);

  const [selectedDate, setSelectedDate] = useState<Date | undefined>(() => getCurrentISTDate());
  const [selectedRange, setSelectedRange] = useState<DateRange | undefined>(undefined);
  const [calendarMode, setCalendarMode] = useState<"single" | "range">("single");
  const [scheduleCatalog, setScheduleCatalog] = useState<LiveScheduleCatalog>({
    slotsByIsoDow: null,
    datedByDate: {},
    cancelledByDate: {},
  });

  const toLocalIsoDate = formatLocalIsoDate;

  const selectedIsoDate = useMemo(() => {
    return formatLocalIsoDate(selectedDate || istToday);
  }, [selectedDate, istToday]);

  const buildSlotsForDate = useCallback(
    (dt: Date): TimetableSlot[] => {
      const merged = mergeScheduleForDate({
        targetDate: dt,
        istNow: istToday,
        catalog: scheduleCatalog,
        studentDots: sessionDots as StudentDotLike[],
      });

      return merged.map((m) => {
        const dot = m.studentDot as AttendanceDot | undefined;
        const markedStatus = dot && dot.status !== "PENDING" ? dot.status : undefined;

        return {
          id: m.key,
          subjectCode: m.subjectCode,
          subjectName: m.subjectName,
          facultyName: m.facultyName,
          classroom: m.classroom,
          startTime: m.startTime,
          endTime: m.endTime,
          dayOfWeek: m.dayOfWeek,
          status: m.slotStatus,
          attendanceMarked: markedStatus,
          checkInTime: dot?.checkInTime,
          checkOutTime: dot?.checkOutTime,
          isCheckedOut: dot?.isCheckedOut,
          exitCount: dot?.exitCount,
          stayDurationMinutes: dot?.stayDurationMinutes,
        };
      });
    },
    [istToday, sessionDots, scheduleCatalog]
  );

  useEffect(() => {
    const dt = selectedDate || istToday;
    setTimetable(buildSlotsForDate(dt));
  }, [selectedDate, istToday, buildSlotsForDate]);

  const rangeDayGroups = useMemo<TimelineDayGroup[]>(() => {
    if (calendarMode !== "range" || !selectedRange?.from) return [];
    const startRaw = selectedRange.from;
    const endRaw = selectedRange.to || selectedRange.from;
    const start = new Date(startRaw.getFullYear(), startRaw.getMonth(), startRaw.getDate());
    const end = new Date(endRaw.getFullYear(), endRaw.getMonth(), endRaw.getDate());
    if (end < start) return [];

    const groups: TimelineDayGroup[] = [];
    const cursor = new Date(start);
    let safety = 0;
    while (cursor <= end && safety < 62) {
      const slots = buildSlotsForDate(cursor);
      if (slots.length > 0) {
        groups.push({
          isoDate: toLocalIsoDate(cursor),
          label: cursor.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" }),
          slots,
          presentCount: slots.filter((s) => s.attendanceMarked === "PRESENT" || s.attendanceMarked === "LATE").length,
          absentCount: slots.filter((s) => s.attendanceMarked === "ABSENT").length,
          excusedCount: slots.filter((s) => s.attendanceMarked === "EXCUSED").length,
        });
      }
      cursor.setDate(cursor.getDate() + 1);
      safety += 1;
    }
    return groups;
  }, [calendarMode, selectedRange, buildSlotsForDate, toLocalIsoDate]);

  const rangeStats = useMemo(() => {
    if (calendarMode !== "range" || !selectedRange?.from) {
      return { totalDays: 0, totalClasses: 0, present: 0, absent: 0, excused: 0 };
    }
    const fromDt = new Date(
      selectedRange.from.getFullYear(),
      selectedRange.from.getMonth(),
      selectedRange.from.getDate()
    );
    const toBase = selectedRange.to || selectedRange.from;
    const toDt = new Date(toBase.getFullYear(), toBase.getMonth(), toBase.getDate());
    const totalDays = Math.max(1, Math.round((toDt.getTime() - fromDt.getTime()) / 86400000) + 1);
    return {
      totalDays,
      totalClasses: rangeDayGroups.reduce((acc, g) => acc + g.slots.length, 0),
      present: rangeDayGroups.reduce((acc, g) => acc + g.presentCount, 0),
      absent: rangeDayGroups.reduce((acc, g) => acc + g.absentCount, 0),
      excused: rangeDayGroups.reduce((acc, g) => acc + g.excusedCount, 0),
    };
  }, [calendarMode, selectedRange, rangeDayGroups]);

  const loadStudentData = useCallback(async () => {
    if (!user) return;
    setIsLoadingData(true);

    try {
      const studentUsn = user?.usn || (user?.email ? deriveUsnFromEmail(user.email) : null);
      if (!studentUsn) {
        setSubjects([]);
        setSessionsList([]);
        setSessionDots([]);
        setIsLoadingData(false);
        return;
      }

      // 1. Fetch pending dispute requests for status mapping
      const { data: disputeData } = await supabase
        .from("student_correction_requests")
        .select(`
          request_id,
          session_id,
          claimed_status,
          reason,
          evidence_attachment_url,
          status,
          adjudication_notes,
          created_at,
          lecture_sessions (
            session_date,
            course_offerings (
              subjects (code, name)
            )
          ),
          faculty:adjudicated_by (
            users (full_name)
          )
        `)
        .eq("student_id", user.id)
        .order("created_at", { ascending: false });

      const pendingDisputeSessions = new Set<string>();
      if (disputeData) {
        disputeData.forEach((d) => {
          if (d.status === "PENDING") {
            pendingDisputeSessions.add(d.session_id);
          }
        });
      }

      // 2. Fetch authoritative unified simulation & timetable attendance records
      let unifiedData: {
        total_conducted: number;
        total_attended: number;
        overall_percentage: number;
        vtu_eligibility: string;
        subject_breakdown: Array<{
          course_code: string;
          course_name: string;
          faculty: string;
          conducted: number;
          attended: number;
          percentage: number;
        }>;
        timeline: Array<{
          record_id: string;
          session_id: string;
          date: string;
          start_time: string;
          end_time: string;
          subject_code: string;
          subject_name: string;
          faculty_name: string;
          status: string;
          check_in_time?: string | null;
          check_out_time?: string | null;
          is_checked_out?: boolean;
          exit_count?: number;
          stay_duration_minutes?: number | null;
          verification_method: string | null;
        }>;
      } | null = null;

      try {
        await supabase.rpc("sync_and_finalize_live_sessions").then(() => {}, () => {});
        const simRes = await fetch(`/api/v1/hermes/simulation/students/${encodeURIComponent(studentUsn)}`, {
          cache: "no-store",
        });
        if (simRes.ok) {
          unifiedData = await simRes.json();
        }
      } catch (simErr) {
        console.warn("Unified student attendance fetch notice:", simErr);
      }

      const sessList: Array<{
        session_id: string;
        session_date: string;
        subject_code: string;
        subject_name: string;
        offering_id: string;
      }> = [];

      const dots: AttendanceDot[] = [];
      const today = istTodayIso;

      if (unifiedData && Array.isArray(unifiedData.timeline) && unifiedData.timeline.length > 0) {
        for (const sess of unifiedData.timeline) {
          const rawCode = sess.subject_code || "CS000";
          const displayCode =
            rawCode === "BCS 503-CN" ? "BCS502" : rawCode === "BCS 503-ToC" ? "BCS503" : rawCode;

          sessList.push({
            session_id: sess.session_id,
            session_date: sess.date,
            subject_code: displayCode,
            subject_name: sess.subject_name || "Lecture Session",
            offering_id: displayCode,
          });

          const isFuture = sess.date > today;
          if (!isFuture) {
            const hasPendingDispute = pendingDisputeSessions.has(sess.session_id);
            let dotStatus: "PRESENT" | "ABSENT" | "EXCUSED" | "PENDING" | "CONFLICT_REVIEW" = "ABSENT";

            if (hasPendingDispute) {
              dotStatus = "PENDING";
            } else if (sess.status === "PRESENT" || sess.status === "LATE") {
              dotStatus = "PRESENT";
            } else if (sess.status === "EXCUSED") {
              dotStatus = "EXCUSED";
            } else if (sess.status === "CONFLICT_REVIEW") {
              dotStatus = "CONFLICT_REVIEW";
            } else {
              dotStatus = "ABSENT";
            }

            dots.push({
              sessionId: sess.session_id,
              offeringId: displayCode,
              date: sess.date,
              startTime: sess.start_time ? String(sess.start_time).slice(0, 5) : undefined,
              endTime: sess.end_time ? String(sess.end_time).slice(0, 5) : undefined,
              subjectCode: displayCode,
              subjectName: sess.subject_name,
              status: dotStatus,
              checkInTime: sess.check_in_time,
              checkOutTime: sess.check_out_time || null,
              isCheckedOut: Boolean(sess.is_checked_out),
              exitCount: Number(sess.exit_count || 0),
              stayDurationMinutes: sess.stay_duration_minutes ?? null,
              method: dotStatus === "PRESENT" ? "Classroom Face Check-In" : undefined,
              isFuture: false,
            });
          }
        }
      }

      setSessionsList(sessList);
      setSessionDots(dots);
      if (!selectedSessionId && sessList.length > 0) {
        setSelectedSessionId(sessList[sessList.length - 1].session_id);
      }

      // Load active subjects & live timetable catalog (slots + dated extra/cancelled classes)
      const [{ data: liveOfferings }, catalog] = await Promise.all([
        supabase
          .from("course_offerings")
          .select(`
            offering_id,
            is_fixture,
            subjects (code, name, credits, min_attendance_percentage, is_active, is_fixture),
            faculty:faculty!course_offerings_primary_faculty_id_fkey (users (full_name))
          `)
          .eq("is_active", true)
          .eq("is_fixture", false),
        fetchLiveScheduleCatalog(supabase),
      ]);

      setScheduleCatalog(catalog);

      const canonicalSubjectsMap = new Map<string, {
        code: string;
        name: string;
        faculty: string;
        credits: number;
        minAttendance: number;
        conducted: number;
        attended: number;
      }>();

      if (liveOfferings && liveOfferings.length > 0) {
        for (const row of liveOfferings) {
          const sub = row.subjects as unknown as {
            code: string;
            name: string;
            credits?: number;
            min_attendance_percentage?: number;
            is_active?: boolean;
            is_fixture?: boolean;
          } | null;
          if (!sub || sub.is_fixture || sub.is_active === false) continue;
          const fac = row.faculty as unknown as { users?: { full_name?: string } | null } | null;
          const rawCode = sub.code || "SUB";
          if (rawCode.startsWith("21CS")) continue;
          const normCode = rawCode === "BCS 503-CN" ? "BCS502" : rawCode === "BCS 503-ToC" ? "BCS503" : rawCode;
          canonicalSubjectsMap.set(normCode, {
            code: normCode,
            name: sub.name || normCode,
            faculty: fac?.users?.full_name || CANONICAL_OFFICIAL_FACULTY[normCode] || "Department Faculty",
            credits: Number(sub.credits ?? 3),
            minAttendance: Number(sub.min_attendance_percentage ?? 85),
            conducted: 0,
            attended: 0,
          });
        }
      } else {
        for (const [code, facName] of Object.entries(CANONICAL_OFFICIAL_FACULTY)) {
          if (!["21CS51", "21CS52", "BCS 503-CN", "BCS503CN", "BCS 503-ToC", "BCS503TOC", "BCS501", "BCS 502", "BCS 503", "BAIL504", "PTT"].includes(code)) {
            canonicalSubjectsMap.set(code, {
              code,
              name: code,
              faculty: facName,
              credits: 3,
              minAttendance: 85,
              conducted: 0,
              attended: 0,
            });
          }
        }
      }

      if (unifiedData && Array.isArray(unifiedData.subject_breakdown)) {
        for (const item of unifiedData.subject_breakdown) {
          const rawCode = item.course_code;
          const normCode = rawCode === "BCS 503-CN" ? "BCS502" : rawCode === "BCS 503-ToC" ? "BCS503" : rawCode;
          const found = canonicalSubjectsMap.get(normCode);
          if (!found) {
            // Skip subjects removed/deactivated by Admin unless they exist in active offerings
            continue;
          }
          // Accumulate additively so aliases combine rather than overwrite
          found.conducted += item.conducted;
          found.attended += item.attended;
        }
      }

      const computedSubjects: SubjectAttendance[] = [];
      canonicalSubjectsMap.forEach((val, key) => {
        const threshold = (val.minAttendance || 85) / 100;
        const vtuMath = computeVtuAttendance(val.conducted, val.attended, threshold);
        computedSubjects.push({
          subjectId: key,
          code: val.code,
          name: val.name,
          facultyName: val.faculty,
          credits: val.credits,
          totalConducted: val.conducted,
          attended: val.attended,
          absent: Math.max(0, val.conducted - val.attended),
          currentPercentage: vtuMath.currentPercentage,
          targetPercentage: val.minAttendance || 85.0,
          consecutiveNeeded: vtuMath.consecutiveNeeded,
          maximumMissable: vtuMath.maximumMissable,
          isCompliant: vtuMath.isCompliant,
          statusLabel: val.conducted === 0 ? "NOT_CONDUCTED" : vtuMath.statusLabel,
          examinationEligibility: val.conducted === 0 ? "NOT_YET_CONDUCTED" : vtuMath.examinationEligibility,
          percentageDisplay: val.conducted === 0 ? "N/A" : vtuMath.percentageDisplay,
          excusedPending: 0,
          excusedApproved: 0,
          conflictReview: 0,
        });
      });

      setSubjects(computedSubjects);

      // 3. Map Disputes
      if (disputeData) {
        const mappedDisputes: CorrectionRequest[] = disputeData.map((d) => {
          const sess = d.lecture_sessions as unknown as {
            session_date: string;
            course_offerings: { subjects: { code: string; name: string } | null } | null;
          } | null;
          const fac = d.faculty as unknown as { users: { full_name: string } | null } | null;

          return {
            id: d.request_id,
            sessionId: d.session_id,
            subjectCode: sess?.course_offerings?.subjects?.code || "SUB",
            subjectName: sess?.course_offerings?.subjects?.name || "Subject",
            sessionDate: sess?.session_date || "2026-11-01",
            claimedStatus: d.claimed_status,
            reason: d.reason,
            evidenceUrl: d.evidence_attachment_url,
            status: d.status,
            adjudicatedBy: fac?.users?.full_name || undefined,
            adjudicationNotes: d.adjudication_notes || undefined,
            createdAt: d.created_at,
          };
        });
        setDisputes(mappedDisputes);
      }
    } catch (err) {
      console.error("Failed to load student data:", err);
    } finally {
      setIsLoadingData(false);
    }
  }, [user, selectedSessionId, istTodayIso]);

  useEffect(() => {
    loadStudentData();
  }, [loadStudentData]);

  const realtimeStatus = useSupabaseRealtime({
    channelName: `student-portal-realtime-${user?.id || "anon"}`,
    tables: ["final_attendance_records", "student_correction_requests", "lecture_sessions", "attendance_conflicts", "subjects", "course_offerings", "timetable_slots"],
    enabled: Boolean(user?.id),
    onEvent: () => {
      void loadStudentData();
    },
  });

  // Filtered dots based on course selection (Option B)
  const filteredDots = useMemo(() => {
    if (selectedCourseFilter === "ALL") {
      return sessionDots;
    }
    return sessionDots.filter(
      (d) => d.offeringId === selectedCourseFilter || d.subjectCode === selectedCourseFilter
    );
  }, [sessionDots, selectedCourseFilter]);

  // Overall metrics across active conducted courses or selected course
  const activeSubject = useMemo(() => {
    if (selectedCourseFilter === "ALL") return null;
    return subjects.find(
      (s) => s.subjectId === selectedCourseFilter || s.code === selectedCourseFilter
    );
  }, [subjects, selectedCourseFilter]);

  const totalConducted = activeSubject
    ? activeSubject.totalConducted
    : subjects.reduce((sum, s) => sum + s.totalConducted, 0);

  const totalAttended = activeSubject
    ? activeSubject.attended
    : subjects.reduce((sum, s) => sum + s.attended, 0);

  const overallPercentage =
    totalConducted > 0 ? Number(((totalAttended / totalConducted) * 100).toFixed(1)) : null;

  const isOverallCompliant = overallPercentage !== null ? overallPercentage >= 85.0 : null;

  // Filtered dot counts (always matches the timeline dots exactly)
  const presentCount = filteredDots.filter((d) => d.status === "PRESENT").length;
  const absentCount = filteredDots.filter((d) => d.status === "ABSENT").length;
  const excusedCount = filteredDots.filter((d) => d.status === "EXCUSED").length;
  const pendingCount = filteredDots.filter((d) => d.status === "PENDING").length;
  const conflictCount = filteredDots.filter((d) => d.status === "CONFLICT_REVIEW").length;

  // Handle dispute submission to Supabase
  const handleDisputeSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reason.trim() || !user) return;

    let targetSessionId = selectedSessionId;
    if (!targetSessionId && sessionsList.length > 0) {
      targetSessionId = sessionsList[0].session_id;
    }

    if (targetSessionId) {
      // Ensure selected ID exists in live lecture_sessions (historical demo rows do not satisfy FK)
      const { data: validSess } = await supabase
        .from("lecture_sessions")
        .select("session_id")
        .eq("session_id", targetSessionId)
        .maybeSingle();
      if (!validSess) {
        const picked = sessionsList.find((s) => s.session_id === targetSessionId);
        let fallbackQuery = supabase.from("lecture_sessions").select("session_id").order("session_date", { ascending: false }).limit(1);
        if (picked?.offering_id && /^[0-9a-f-]{36}$/i.test(picked.offering_id)) {
          fallbackQuery = supabase
            .from("lecture_sessions")
            .select("session_id")
            .eq("offering_id", picked.offering_id)
            .order("session_date", { ascending: false })
            .limit(1);
        }
        const { data: fallbackSess } = await fallbackQuery.maybeSingle();
        targetSessionId = fallbackSess?.session_id || "";
      }
    }

    if (!targetSessionId) {
      const { data: sess } = await supabase
        .from("lecture_sessions")
        .select("session_id")
        .order("session_date", { ascending: false })
        .limit(1)
        .maybeSingle();
      if (sess) targetSessionId = sess.session_id;
    }

    if (!targetSessionId) {
      setSubmitError("No live conducted lecture sessions available to dispute yet. Try again after Kiosk attendance sync.");
      return;
    }

    // Client-side idempotency check
    const isAlreadyPending = disputes.some(
      (d) => d.sessionId === targetSessionId && d.status === "PENDING"
    );
    if (isAlreadyPending) {
      setSubmitError("A correction request for this lecture session is already pending faculty review.");
      return;
    }

    setIsSubmitting(true);
    setSubmitError(null);
    setSubmitSuccess(false);

    try {
      let evidenceUrl: string | undefined = undefined;

      if (evidenceFile) {
        const filePath = `${user.id}/${Date.now()}_${evidenceFile.name.replace(/[^a-zA-Z0-9._-]/g, "_")}`;
        const { error: uploadError } = await supabase.storage
          .from("dispute-evidence")
          .upload(filePath, evidenceFile, {
            contentType: evidenceFile.type || "application/octet-stream",
            upsert: false,
          });

        if (uploadError) {
          throw new Error(`Attachment upload failed: ${uploadError.message}`);
        }
        evidenceUrl = filePath;
      }

      const { error: insertError } = await supabase.from("student_correction_requests").insert({
        student_id: user.id,
        session_id: targetSessionId,
        claimed_status: claimedStatus,
        reason: reason.trim(),
        evidence_attachment_url: evidenceUrl || null,
        status: "PENDING",
      });

      if (insertError) {
        if (insertError.code === "23505" || insertError.message.includes("unique")) {
          throw new Error("A correction request for this session is already pending faculty adjudication.");
        }
        throw new Error(insertError.message);
      }

      setSubmitSuccess(true);
      setReason("");
      setEvidenceFile(null);
      await loadStudentData();
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Failed to submit correction request.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const greetingPrefix = useMemo(() => {
    const hr = new Date().getHours();
    if (hr < 12) return "Good morning,";
    if (hr < 17) return "Good afternoon,";
    return "Good evening,";
  }, []);

  const overallBuffer = useMemo(() => {
    if (totalConducted <= 0) return null;
    if ((overallPercentage ?? 0) >= 85.0) {
      return Math.max(0, Math.floor(totalAttended / 0.85 - totalConducted));
    }
    return -Math.max(1, Math.ceil((0.85 * totalConducted - totalAttended) / 0.15));
  }, [totalAttended, totalConducted, overallPercentage]);

  return (
    <div id="student-overview" className="w-full max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 pt-4 pb-28 lg:py-8">
      {/* Compact Intelly App Header (Clean Greeting + 1-line Identity, Zero Clutter) */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 sm:pb-6">
        <div className="min-w-0">
          <div className="flex items-center gap-2 text-xs text-[#6E685F] font-medium mb-1">
            <span className="font-mono font-bold text-[#141416]">{user?.usn || "Student"}</span>
            <span>&bull;</span>
            <span className="truncate">Sem {user?.semester || 5} {user?.section || "5A"}</span>
            <span className="inline-flex items-center gap-1 ml-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#EFF7EB] text-[#224A16]">
              <span className={`w-1.5 h-1.5 rounded-full ${realtimeStatus === "LIVE" ? "bg-[#10B981]" : "bg-amber-500"}`} />
              {realtimeStatus === "LIVE" ? "Live" : "Syncing"}
            </span>
          </div>

          <h1 className="font-display text-[28px] sm:text-4xl lg:text-[42px] font-bold text-[#141416] tracking-[-0.03em] leading-[1.1]">
            {greetingPrefix}{" "}
            <span className="font-serif italic font-normal text-[#463F34]">
              {user?.fullName || "Student"}
            </span>
          </h1>
        </div>

        <div className="hidden sm:flex items-center gap-2.5 shrink-0">
          <button
            onClick={() => setIsDisputeModalOpen(true)}
            className="inline-flex items-center justify-center space-x-2 px-5 py-2.5 rounded-full text-xs font-bold bg-[#141416] hover:bg-[#1F1F24] text-white shadow-sm transition-all hover:scale-[1.02] min-h-[42px] cursor-pointer"
          >
            <PlusCircle className="w-4 h-4 text-[#F4B8DA]" />
            <span>Request Correction</span>
          </button>
        </div>
      </div>

      {/* Main Grid: Left Area (Score Ring + Subject Cards) + Right Rail (Schedule) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 lg:gap-8 items-start">
        {/* ============================================================== */}
        {/* LEFT / MAIN COLUMN (lg:col-span-8)                             */}
        {/* ============================================================== */}
        <div className="lg:col-span-8 space-y-5 sm:space-y-7">
          {/* FOCAL CARD 1: Intelly Segmented Score Ring & Quick Breakdown */}
          <div className="bg-white border border-[#EAE2D3] rounded-[28px] sm:rounded-[32px] p-5 sm:p-7 shadow-xs space-y-6">
            {/* Compact Top Row: Filter Dropdown + Single VTU Target Chip */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center space-x-2 bg-[#FAF7F2] border border-[#EAE2D3] rounded-full px-3.5 py-1.5 text-xs">
                <Filter className="w-3.5 h-3.5 text-[#736E65]" />
                <select
                  aria-label="Filter attendance by subject"
                  value={selectedCourseFilter}
                  onChange={(e) => setSelectedCourseFilter(e.target.value)}
                  className="bg-transparent text-[#141416] font-bold text-xs focus:outline-none cursor-pointer max-w-[200px] sm:max-w-xs truncate"
                >
                  <option value="ALL">All Subjects ({subjects.length})</option>
                  {subjects.map((sub) => (
                    <option key={sub.subjectId} value={sub.subjectId}>
                      {sub.code} &middot; {sub.name}
                    </option>
                  ))}
                </select>
              </div>

              <span className="text-[11px] font-semibold text-[#6E685F] px-3 py-1 rounded-full bg-[#FAF7F2] border border-[#EAE2D3]">
                85% Minimum Required
              </span>
            </div>

            {/* Ring Hero + Clean 4-Stat Tiles */}
            <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
              <div className="md:col-span-5 flex justify-center">
                <AttendanceScoreRing
                  percentage={overallPercentage}
                  attended={totalAttended}
                  conducted={totalConducted}
                  isCompliant={isOverallCompliant}
                  target={85}
                />
              </div>

              <div className="md:col-span-7 space-y-3.5">
                <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-2 gap-2.5 text-left">
                  <div className="rounded-2xl bg-[#FEF8E8] border border-[#F6E7B0] p-3.5">
                    <div className="text-[11px] font-semibold text-[#694E0B]">Present</div>
                    <div className="text-2xl font-bold text-[#2B2305] tabular-metrics mt-0.5">
                      {presentCount}
                    </div>
                  </div>
                  <div className="rounded-2xl bg-[#FDF0F4] border border-[#F8D0DE] p-3.5">
                    <div className="text-[11px] font-semibold text-[#7A1F45]">Absent</div>
                    <div className="text-2xl font-bold text-[#3E172E] tabular-metrics mt-0.5">
                      {absentCount}
                    </div>
                  </div>
                  <div className="rounded-2xl bg-[#EFF5FB] border border-[#D4E4F5] p-3.5">
                    <div className="text-[11px] font-semibold text-[#1C3E6B]">Excused / OD</div>
                    <div className="text-2xl font-bold text-[#13263A] tabular-metrics mt-0.5">
                      {excusedCount}
                    </div>
                  </div>
                  <div className="rounded-2xl bg-[#EFF7EB] border border-[#D5EBCB] p-3.5">
                    <div className="text-[11px] font-semibold text-[#224A16]">Pending Fixes</div>
                    <div className="text-2xl font-bold text-[#212B10] tabular-metrics mt-0.5">
                      {pendingCount + conflictCount}
                    </div>
                  </div>
                </div>

                {/* Human One-Line Standing Note (Replaces giant algebra box) */}
                <div className="rounded-2xl bg-[#FAF7F2] border border-[#EAE2D3] px-4 py-3 flex items-center gap-3 text-xs text-[#463F34]">
                  <div className="w-8 h-8 rounded-full bg-white border border-[#EAE2D3] flex items-center justify-center shrink-0">
                    {isOverallCompliant === false ? (
                      <AlertTriangle className="w-4 h-4 text-amber-600" />
                    ) : (
                      <CheckCircle2 className="w-4 h-4 text-emerald-700" />
                    )}
                  </div>
                  <div className="leading-snug font-medium">
                    {overallBuffer === null ? (
                      "Your overall standing will appear once classes are logged."
                    ) : overallBuffer >= 0 ? (
                      <>
                        You have a safe buffer of <strong>{overallBuffer} classes</strong> above the 85% VTU requirement.
                      </>
                    ) : (
                      <>
                        Attend the next <strong>{Math.abs(overallBuffer)} classes in a row</strong> to get back to 85%.
                      </>
                    )}
                  </div>
                </div>
              </div>
            </div>

            {/* Compact Dark Trend Strip (Clean Weekly Velocity + Day Selector) */}
            <div className="rounded-[24px] bg-[#141416] text-white p-4 sm:p-5 border border-white/10">
              <AttendancePulse
                totalAttended={totalAttended}
                totalConducted={totalConducted}
                overallPercentage={overallPercentage}
                activeIsoDate={selectedIsoDate}
                onSelectDate={(isoDate) => {
                  const parsed = new Date(`${isoDate}T00:00:00`);
                  if (!Number.isNaN(parsed.getTime())) {
                    setSelectedDate(parsed);
                    setCalendarMode("single");
                  }
                }}
                sessionDots={filteredDots}
                subjects={subjects}
              />
            </div>
          </div>

          {/* Subject-Wise Bento Cards Grid (Intelly Matte Pastel System) */}
          <div id="student-subjects" className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 px-1">
              <h2 className="font-display text-xl sm:text-2xl font-bold text-[#141416] flex items-center space-x-2">
                <span>Your Subjects</span>
                <span className="text-xs font-semibold text-[#6E685F]">
                  ({subjects.length})
                </span>
              </h2>
              <span className="text-xs font-medium text-[#6E685F]">Sem 5 &bull; CSE (AI &amp; ML)</span>
            </div>

            {isLoadingData ? (
              <div className="p-12 text-center text-[#736E65] flex flex-col items-center justify-center space-y-3 bg-white border border-[#EAE5DC] rounded-3xl">
                <Loader2 className="w-6 h-6 animate-spin text-[#18181B]" />
                <p className="text-xs font-medium">Loading your attendance...</p>
              </div>
            ) : subjects.length === 0 ? (
              <div className="p-12 text-center text-xs text-[#736E65] bg-white border border-[#EAE5DC] rounded-3xl">
                No subjects found for this semester.
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 sm:gap-5">
                {subjects.map((sub, idx) => {
                  const theme = PASTEL_THEMES[idx % PASTEL_THEMES.length];
                  const statusLabel =
                    sub.totalConducted === 0
                      ? "Not Started"
                      : sub.isCompliant
                      ? "Eligible"
                      : (sub.currentPercentage ?? 0) >= 75
                      ? "Low"
                      : "Shortage";

                  return (
                    <div
                      key={sub.subjectId}
                      className={`${theme.bg} ${theme.border} border rounded-[26px] p-5 sm:p-6 space-y-4 shadow-xs transition-all duration-300 hover:shadow-md hover:-translate-y-0.5 flex flex-col justify-between`}
                    >
                      <div className="space-y-1.5">
                        <div className="flex items-center justify-between">
                          <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-extrabold font-mono ${theme.badge}`}>
                            {sub.code}
                          </span>
                          <span className={`text-[11px] font-bold ${sub.totalConducted === 0 ? "text-[#1C1917]/50" : "text-[#1C1917]/75"}`}>
                            {statusLabel}
                          </span>
                        </div>

                        <h3 className="text-[15px] sm:text-base font-bold text-[#1C1917] leading-snug line-clamp-2 pt-0.5">
                          {sub.name}
                        </h3>
                        <div className="text-xs text-[#1C1917]/65">{sub.facultyName}</div>
                      </div>

                      {/* Percentage & Progress Bar */}
                      <div className="space-y-2">
                        <div className="flex items-baseline justify-between">
                          <span className="text-xs font-medium text-[#1C1917]/65">
                            {sub.attended} / {sub.totalConducted} classes
                          </span>
                          <span className="text-2xl font-bold text-[#1C1917] tabular-metrics">
                            {sub.currentPercentage !== null ? `${sub.currentPercentage}%` : "—"}
                          </span>
                        </div>

                        <div className="w-full h-2.5 bg-black/10 rounded-full overflow-hidden">
                          <div
                            className={`h-full rounded-full transition-all duration-500 ${theme.progress}`}
                            style={{ width: `${sub.currentPercentage !== null ? Math.min(sub.currentPercentage, 100) : 0}%` }}
                          />
                        </div>
                      </div>

                      {/* Clean Human Advice */}
                      <div className="pt-2.5 border-t border-black/10 text-xs">
                        {sub.totalConducted === 0 ? (
                          <div className="flex items-center space-x-1.5 text-[#1C1917]/60 font-medium">
                            <Info className="w-3.5 h-3.5 shrink-0" />
                            <span>Classes haven&apos;t started yet.</span>
                          </div>
                        ) : sub.isCompliant ? (
                          <div className="flex items-center space-x-1.5 text-emerald-900 font-semibold">
                            <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                            <span>
                              Safe to miss up to <strong>{sub.maximumMissable}</strong> more {sub.maximumMissable === 1 ? "class" : "classes"}.
                            </span>
                          </div>
                        ) : (
                          <div className="flex items-start space-x-1.5 text-amber-950 font-semibold">
                            <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                            <span>
                              Attend the next <strong>{sub.consecutiveNeeded}</strong> {sub.consecutiveNeeded === 1 ? "class" : "classes"} in a row.
                            </span>
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Student Correction Requests History */}
          <div id="student-disputes" className="bg-white border border-[#EAE2D3] rounded-[28px] sm:rounded-[32px] p-5 sm:p-7 space-y-4 shadow-hairline">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#EAE2D3] pb-3.5">
              <div>
                <h2 className="font-display text-lg sm:text-xl font-bold text-[#141416] flex items-center space-x-2">
                  <ShieldAlert className="w-4 h-4 text-[#141416]" />
                  <span>Correction Requests</span>
                </h2>
                <p className="text-xs text-[#6E685F] mt-0.5">Missing check-ins &amp; medical leave status</p>
              </div>
              <span className="text-xs font-bold px-3 py-1 bg-[#F7F3EB] text-[#141416] rounded-full border border-[#EAE2D3]">
                {disputes.length} {disputes.length === 1 ? "Request" : "Requests"}
              </span>
            </div>

            {disputes.length === 0 ? (
              <div className="py-7 text-center text-xs text-[#736E65] bg-[#FAF8F5] rounded-2xl border border-[#EAE5DC]">
                No requests yet. Tap + at the bottom if a class mark looks wrong.
              </div>
            ) : (
              <div className="space-y-3">
                {disputes.map((disp) => (
                  <div
                    key={disp.id}
                    className="p-4 rounded-2xl bg-[#FAF8F5] border border-[#EAE5DC] flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center space-x-2">
                        <span className="font-bold font-mono text-[#1C1917]">{disp.subjectCode}</span>
                        <span className="text-[#736E65]">&bull;</span>
                        <span className="text-[#736E65]">{disp.sessionDate}</span>
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#EBF3FC] text-[#1C3E6B]">
                          {disp.claimedStatus === "EXCUSED" ? "Medical / OD" : "Present"}
                        </span>
                      </div>
                      <div className="text-[#1C1917] font-medium">{disp.reason}</div>
                      <EvidenceAttachmentViewer storagePathOrUrl={disp.evidenceUrl} />
                      {disp.adjudicationNotes && (
                        <div className="text-[11px] text-[#736E65] italic">
                          Faculty note: {disp.adjudicationNotes}
                        </div>
                      )}
                    </div>

                    <span
                      className={`px-3 py-1 rounded-full text-[10px] font-bold uppercase tracking-wider self-start sm:self-auto ${
                        disp.status === "APPROVED"
                          ? "bg-[#EFF7EB] text-[#224A16] border border-[#D5EBCB]"
                          : disp.status === "REJECTED"
                          ? "bg-[#FDF0F4] text-[#7A1F45] border border-[#F8D0DE]"
                          : "bg-[#FEF8E8] text-[#694E0B] border border-[#F6E7B0]"
                      }`}
                    >
                      {disp.status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* ============================================================== */}
        {/* RIGHT COLUMN: SCHEDULE RAIL                                    */}
        {/* ============================================================== */}
        <div id="student-schedule" className="lg:col-span-4 space-y-5">
          {/* Animated Range Selection Calendar */}
          <CustomRangeSelectDemo
            allowModeSwitch={true}
            mode={calendarMode}
            onModeChange={(nextMode) => {
              setCalendarMode(nextMode);
            }}
            selectedDate={selectedDate}
            onDateSelect={(d) => {
              if (d) {
                setSelectedDate(d);
              }
            }}
            selectedRange={selectedRange}
            onRangeSelect={(range) => {
              setSelectedRange(range);
              if (range?.to) {
                setSelectedDate(range.to);
              } else if (range?.from) {
                setSelectedDate(range.from);
              }
            }}
            defaultMonth={selectedDate || istToday}
          />

          {/* Schedule Rail synced against real unified records */}
          <div className="bg-white border border-[#EAE5DC] rounded-[28px] p-5 sm:p-6 space-y-4 shadow-xs">
            <div className="flex items-center justify-between border-b border-[#EAE5DC] pb-3 gap-2">
              <div>
                <h3 className="text-sm font-bold text-[#1C1917] flex items-center space-x-2">
                  <Clock className="w-4 h-4 text-[#18181B] shrink-0" />
                  <span>
                    {calendarMode === "range"
                      ? selectedRange?.from && selectedRange?.to
                        ? toLocalIsoDate(selectedRange.from) === toLocalIsoDate(selectedRange.to)
                          ? `Classes • ${selectedRange.from.toLocaleDateString("en-US", { month: "short", day: "numeric" })}`
                          : `Classes • ${selectedRange.from.toLocaleDateString("en-US", { month: "short", day: "numeric" })} – ${selectedRange.to.toLocaleDateString("en-US", { month: "short", day: "numeric" })}`
                        : selectedRange?.from
                        ? `Classes • From ${selectedRange.from.toLocaleDateString("en-US", { month: "short", day: "numeric" })}`
                        : "Classes • Select Date Range"
                      : selectedIsoDate === istTodayIso
                      ? "Today's Classes"
                      : `Classes • ${(selectedDate || istToday).toLocaleDateString("en-US", { month: "short", day: "numeric" })}`}
                  </span>
                </h3>
                <p className="text-[11px] text-[#736E65]">
                  {calendarMode === "range"
                    ? selectedRange?.from
                      ? `${rangeStats.totalClasses} classes • ${rangeStats.present} Present${rangeStats.absent > 0 ? ` • ${rangeStats.absent} Absent` : ""}${rangeStats.excused > 0 ? ` • ${rangeStats.excused} Excused` : ""}`
                      : "Tap start and end dates on calendar"
                    : "Timetable & check-in status"}
                </p>
              </div>
              <span className="text-[10px] font-bold px-2.5 py-0.5 bg-[#EFF7EB] text-[#224A16] rounded-full border border-[#D5EBCB] shrink-0">
                {calendarMode === "range"
                  ? selectedRange?.from && selectedRange?.to
                    ? `${rangeStats.totalDays}d Range`
                    : selectedRange?.from
                    ? "Pick end"
                    : "Range"
                  : selectedIsoDate === istTodayIso
                  ? "Today"
                  : selectedIsoDate < istTodayIso
                  ? "Past"
                  : "Upcoming"}
              </span>
            </div>

            {(() => {
              const renderTimelineSlotCard = (slot: TimetableSlot, sIdx: number, slotDateIso: string) => {
                const isPresent = slot.attendanceMarked === "PRESENT" || slot.attendanceMarked === "LATE";
                const isExcused = slot.attendanceMarked === "EXCUSED";
                const isAbsent = slot.attendanceMarked === "ABSENT";

                return (
                  <div key={slot.id + sIdx} className="relative group">
                    {/* Timeline Dot Chip */}
                    <div
                      className={`absolute -left-6 top-1 w-5 h-5 rounded-full border-2 border-white flex items-center justify-center shadow-xs ${
                        isPresent || isExcused
                          ? "bg-[#FFC837]"
                          : isAbsent
                          ? "bg-[#374151]"
                          : slot.status === "IN_PROGRESS"
                          ? "bg-[#22C55E]"
                          : slot.status === "SCHEDULED"
                          ? "bg-[#93C5FD]"
                          : "bg-[#EAE5DC]"
                      }`}
                    >
                      <span className="w-1.5 h-1.5 rounded-full bg-white" />
                    </div>

                    {/* Event Card */}
                    <div className="bg-[#FAF8F5] border border-[#EAE5DC] rounded-2xl p-3.5 space-y-1.5 hover:border-[#18181B]/20 transition-all">
                      <div className="flex items-center justify-between">
                        <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-white border border-[#EAE5DC] text-[#1C1917]">
                          {slot.startTime} - {slot.endTime}
                        </span>
                        {isPresent && !slot.isCheckedOut && (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#EFF7EB] text-[#224A16] border border-[#D5EBCB]">
                            Present
                          </span>
                        )}
                        {isExcused && (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#EFF6FF] text-[#1E3A8A] border border-[#BFDBFE]">
                            Excused
                          </span>
                        )}
                        {slot.isCheckedOut && !isAbsent && !isExcused && (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#FEF8E8] text-[#854D0E] border border-[#F3D66B]">
                            Checked Out ({slot.exitCount || 1}x)
                          </span>
                        )}
                        {slot.attendanceMarked === "CONFLICT_REVIEW" && (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#FEF8E8] text-[#9A3412] border border-[#FDBA74]">
                            Early Exit Review
                          </span>
                        )}
                        {isAbsent && (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#FDF0F4] text-[#7A1F45] border border-[#F8D0DE]">
                            Absent{(slot.exitCount ?? 0) > 2 ? " (>2 Exits)" : ""}
                          </span>
                        )}
                        {!slot.attendanceMarked && (
                          slot.status === "IN_PROGRESS" ? (
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#18181B] text-[#FCE77A] border border-[#18181B]">
                              Live Now
                            </span>
                          ) : slot.status === "SCHEDULED" || slotDateIso > istTodayIso ? (
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#EBF3FC] text-[#1C3E6B] border border-[#BFDBFE]">
                              Upcoming
                            </span>
                          ) : (
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-white text-[#736E65] border border-[#EAE5DC]">
                              Not Logged
                            </span>
                          )
                        )}
                      </div>

                      <div>
                        <div className="font-bold text-xs text-[#1C1917] leading-tight">
                          {slot.subjectName}
                        </div>
                        <div className="text-[11px] text-[#736E65] mt-0.5 flex items-center gap-1">
                          <span className="font-mono text-[#18181B] font-bold">{slot.subjectCode}</span>
                          <span>&bull;</span>
                          <span>{slot.classroom}</span>
                        </div>
                      </div>

                      <div className="text-[10px] text-[#736E65] pt-1 border-t border-[#EAE5DC] flex flex-wrap items-center justify-between gap-1">
                        <span className="inline-flex items-center gap-1">
                          <User className="w-3 h-3 text-[#8C8881]" />
                          <span>{slot.facultyName}</span>
                        </span>
                        {(slot.checkInTime || slot.checkOutTime) && (
                          <span className="font-mono text-[10px] text-[#463F34]">
                            {slot.checkInTime
                              ? `In ${new Date(slot.checkInTime).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" })}`
                              : ""}
                            {slot.checkOutTime
                              ? ` • Out ${new Date(slot.checkOutTime).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" })}`
                              : ""}
                            {slot.stayDurationMinutes != null ? ` (${Math.round(slot.stayDurationMinutes)}m)` : ""}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                );
              };

              if (calendarMode === "range") {
                if (!selectedRange?.from) {
                  return (
                    <div className="bg-[#FAF8F5] border border-[#EAE5DC] rounded-2xl p-6 text-center text-xs text-[#736E65]">
                      Tap a start date and end date on the calendar above to filter your timeline.
                    </div>
                  );
                }
                if (rangeDayGroups.length === 0) {
                  return (
                    <div className="bg-[#FAF8F5] border border-[#EAE5DC] rounded-2xl p-6 text-center text-xs text-[#736E65]">
                      No classes scheduled in this date range.
                    </div>
                  );
                }
                return (
                  <div className="max-h-[600px] overflow-y-auto pr-1.5 space-y-5">
                    {rangeDayGroups.map((dayGroup) => (
                      <div key={dayGroup.isoDate} className="space-y-2.5">
                        <div className="sticky top-0 z-10 bg-white/95 backdrop-blur-xs py-1 flex items-center justify-between border-b border-[#EAE5DC]">
                          <div className="flex items-center gap-2">
                            <span className="text-[11px] font-bold text-[#1C1917]">{dayGroup.label}</span>
                            <span className="text-[9px] font-bold px-2 py-0.5 rounded-full bg-[#FAF8F5] text-[#736E65] border border-[#EAE5DC]">
                              {dayGroup.isoDate === istTodayIso
                                ? "Today"
                                : dayGroup.isoDate < istTodayIso
                                ? "Past"
                                : "Upcoming"}
                            </span>
                          </div>
                          <span className="text-[10px] font-semibold text-[#736E65]">
                            {dayGroup.presentCount > 0 ? `${dayGroup.presentCount}P` : ""}
                            {dayGroup.presentCount > 0 && dayGroup.absentCount > 0 ? " · " : ""}
                            {dayGroup.absentCount > 0 ? `${dayGroup.absentCount}A` : ""}
                            {dayGroup.presentCount === 0 && dayGroup.absentCount === 0 ? `${dayGroup.slots.length} cls` : ""}
                          </span>
                        </div>
                        <div className="relative pl-6 space-y-3 before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-[#EAE5DC]">
                          {dayGroup.slots.map((slot, sIdx) => renderTimelineSlotCard(slot, sIdx, dayGroup.isoDate))}
                        </div>
                      </div>
                    ))}
                  </div>
                );
              }

              if (timetable.length === 0) {
                return (
                  <div className="bg-[#FAF8F5] border border-[#EAE5DC] rounded-2xl p-6 text-center text-xs text-[#736E65]">
                    No classes scheduled for this day.
                  </div>
                );
              }

              return (
                <div className="relative pl-6 space-y-4 before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-[#EAE5DC]">
                  {timetable.map((slot, sIdx) => renderTimelineSlotCard(slot, sIdx, selectedIsoDate))}
                </div>
              );
            })()}
          </div>

          {/* Clean Help Note */}
          <div className="bg-[#FAF8F5] border border-[#EAE5DC] rounded-[24px] p-4 sm:p-5 space-y-1.5 text-xs text-[#736E65]">
            <div className="font-bold text-[#1C1917] flex items-center gap-1.5">
              <Info className="w-4 h-4 text-[#18181B]" />
              <span>Need a correction?</span>
            </div>
            <p className="leading-relaxed text-[11px]">
              Attendance updates right after classroom check-in. If you missed a scan or had medical leave, submit a quick request for your faculty to review.
            </p>
          </div>
        </div>
      </div>

      {/* DISPUTE SUBMISSION MODAL */}
      {isDisputeModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm animate-fade-in">
          <div className="bg-white border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 max-w-lg w-full space-y-5 shadow-2xl animate-scale-up">
            <div className="flex items-center justify-between border-b border-[#EAE5DC] pb-4">
              <div>
                <h3 className="text-lg sm:text-xl font-bold text-[#1C1917]">Request Attendance Fix</h3>
                <p className="text-xs text-[#736E65] mt-0.5">Sent directly to your subject faculty</p>
              </div>
              <button
                onClick={() => {
                  setIsDisputeModalOpen(false);
                  setSubmitError(null);
                  setSubmitSuccess(false);
                }}
                className="w-8 h-8 rounded-full bg-[#FAF8F5] border border-[#EAE5DC] flex items-center justify-center text-[#736E65] hover:text-[#1C1917]"
              >
                &times;
              </button>
            </div>

            {submitSuccess ? (
              <div className="p-6 rounded-2xl bg-[#EFF7EB] border border-[#D5EBCB] text-center space-y-3">
                <CheckCircle2 className="w-8 h-8 text-[#224A16] mx-auto" />
                <div className="text-sm font-bold text-[#224A16]">Request Sent</div>
                <p className="text-xs text-[#224A16]/80 leading-relaxed">
                  Your faculty will review it shortly. You can track the status in Requests below.
                </p>
                <button
                  type="button"
                  onClick={() => {
                    setIsDisputeModalOpen(false);
                    setSubmitSuccess(false);
                  }}
                  className="px-4 py-2 rounded-full text-xs font-bold bg-[#18181B] text-white"
                >
                  Done
                </button>
              </div>
            ) : (
              <form onSubmit={handleDisputeSubmit} className="space-y-4">
                {submitError && (
                  <div className="p-3 rounded-xl bg-[#FDF0F4] border border-[#F8D0DE] text-xs text-[#7A1F45]">
                    {submitError}
                  </div>
                )}

                {/* Session Selector */}
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-[#1C1917]">Which class?</label>
                  <select
                    value={selectedSessionId}
                    onChange={(e) => setSelectedSessionId(e.target.value)}
                    className="w-full px-4 py-2.5 rounded-xl border border-[#EAE5DC] bg-[#FAF8F5] text-xs font-medium text-[#1C1917] focus:outline-none focus:ring-2 focus:ring-[#18181B]"
                  >
                    {sessionsList.map((s) => (
                      <option key={s.session_id} value={s.session_id}>
                        {s.subject_code} - {s.subject_name} ({s.session_date})
                      </option>
                    ))}
                  </select>
                </div>

                {/* Claimed Status */}
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-[#1C1917]">What should it be?</label>
                  <div className="grid grid-cols-2 gap-3">
                    <button
                      type="button"
                      onClick={() => setClaimedStatus("PRESENT")}
                      className={`p-3 rounded-xl text-xs font-bold border transition-all text-center ${
                        claimedStatus === "PRESENT"
                          ? "bg-[#18181B] text-white border-[#18181B]"
                          : "bg-[#FAF8F5] text-[#736E65] border-[#EAE5DC]"
                      }`}
                    >
                      I Was Present
                    </button>
                    <button
                      type="button"
                      onClick={() => setClaimedStatus("EXCUSED")}
                      className={`p-3 rounded-xl text-xs font-bold border transition-all text-center ${
                        claimedStatus === "EXCUSED"
                          ? "bg-[#18181B] text-white border-[#18181B]"
                          : "bg-[#FAF8F5] text-[#736E65] border-[#EAE5DC]"
                      }`}
                    >
                      Medical / Duty Leave
                    </button>
                  </div>
                </div>

                {/* Reason */}
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-[#1C1917]">Reason</label>
                  <textarea
                    rows={3}
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder="Briefly explain (e.g., attended class but missed check-in, or attached medical note)..."
                    className="w-full px-4 py-2.5 rounded-xl border border-[#EAE5DC] bg-[#FAF8F5] text-xs font-medium text-[#1C1917] focus:outline-none focus:ring-2 focus:ring-[#18181B]"
                    required
                  />
                </div>

                {/* Evidence Upload */}
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-[#1C1917]">
                    Attachment <span className="text-[#8C8881] font-normal">(Any format: Image, PDF, Document)</span>
                  </label>
                  <input
                    type="file"
                    accept="image/*,.pdf,.doc,.docx,.txt,.csv,.xlsx,.ppt,.pptx,*/*"
                    onChange={(e) => setEvidenceFile(e.target.files?.[0] || null)}
                    className="w-full text-xs text-[#736E65] file:mr-3 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-xs file:font-bold file:bg-[#18181B] file:text-white hover:file:bg-[#27272A]"
                  />
                  <EvidenceFilePickerPreview
                    file={evidenceFile}
                    onClear={() => setEvidenceFile(null)}
                  />
                </div>

                <div className="pt-2 flex justify-end space-x-3">
                  <button
                    type="button"
                    onClick={() => setIsDisputeModalOpen(false)}
                    className="px-5 py-2.5 rounded-full text-xs font-bold text-[#736E65] hover:bg-black/5"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isSubmitting}
                    className="inline-flex items-center space-x-2 px-6 py-2.5 rounded-full text-xs font-bold bg-[#18181B] text-white hover:bg-[#27272A] disabled:opacity-50"
                  >
                    {isSubmitting ? (
                      <>
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        <span>Sending...</span>
                      </>
                    ) : (
                      <>
                        <Send className="w-3.5 h-3.5 text-[#FFC837]" />
                        <span>Send Request</span>
                      </>
                    )}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
      {/* Floating Intelly Mobile Bottom Dock (Obsidian Capsule + Blossom Pink Quick Action) */}
      <nav
        aria-label="Mobile quick navigation"
        className="lg:hidden fixed bottom-4 inset-x-4 z-40 pointer-events-none flex justify-center"
      >
        <div className="pointer-events-auto w-full max-w-sm rounded-full bg-[#141416]/95 backdrop-blur-xl border border-white/15 shadow-2xl px-3 py-2 flex items-center justify-around text-white/75">
          <a
            href="#student-overview"
            className="flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full hover:text-white transition-colors min-w-[52px]"
          >
            <TrendingUp className="w-4 h-4 text-[#F3D66B]" />
            <span className="text-[10px] font-semibold">Overview</span>
          </a>
          <a
            href="#student-subjects"
            className="flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full hover:text-white transition-colors min-w-[52px]"
          >
            <BookOpen className="w-4 h-4 text-[#C3D28E]" />
            <span className="text-[10px] font-semibold">Subjects</span>
          </a>
          <button
            type="button"
            onClick={() => setIsDisputeModalOpen(true)}
            aria-label="Request attendance fix"
            className="w-11 h-11 rounded-full bg-[#F4B8DA] hover:bg-[#F7C5E1] active:scale-95 text-[#3E172E] shadow-lg flex items-center justify-center transition-all border-2 border-[#141416] cursor-pointer"
          >
            <Plus className="w-5 h-5 stroke-[2.5]" />
          </button>
          <a
            href="#student-schedule"
            className="flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full hover:text-white transition-colors min-w-[52px]"
          >
            <CalendarDays className="w-4 h-4 text-[#A7C7EA]" />
            <span className="text-[10px] font-semibold">Classes</span>
          </a>
          <a
            href="#student-disputes"
            className="flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full hover:text-white transition-colors min-w-[52px]"
          >
            <ShieldAlert className="w-4 h-4 text-[#F4B8DA]" />
            <span className="text-[10px] font-semibold">Requests</span>
          </a>
        </div>
      </nav>
    </div>
  );
}

export default function StudentPortalPage() {
  return (
    <ProtectedRoute allowedRoles={["STUDENT"]}>
      <StudentPortalContent />
    </ProtectedRoute>
  );
}
