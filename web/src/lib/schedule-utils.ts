import { SupabaseClient } from "@supabase/supabase-js";
import { getCurrentISTDate, TIMETABLE_SCHEDULE } from "./timetable-detector";

export const CANONICAL_OFFICIAL_FACULTY: Record<string, string> = {
  BAI515A: "Mamatha N B",
  "BCS 501": "Prof. Abhilash R",
  BCS501: "Prof. Abhilash R",
  BCS502: "Prof. Sandhya R",
  "BCS 502": "Prof. Sandhya R",
  "21CS52": "Prof. Sandhya R",
  "BCS 503-CN": "Prof. Sandhya R",
  BCS503CN: "Prof. Sandhya R",
  BCS503: "Prof. Shreenidhi N Koppal",
  "BCS 503": "Prof. Shreenidhi N Koppal",
  "21CS51": "Prof. Shreenidhi N Koppal",
  "BCS 503-ToC": "Prof. Shreenidhi N Koppal",
  BCS503TOC: "Prof. Shreenidhi N Koppal",
  BCS508: "Prof. Kusma R",
  BRMK557: "Prof. Gowthami CN",
  "BAIL 504": "Mr. Vinay Kumar V K",
  BAIL504: "Mr. Vinay Kumar V K",
  BAI586: "Prof. Abhilash R / Prof. Shreenidhi N Koppal",
  TRAIN501: "Prof. Shreenidhi N Koppal",
  PTT: "Prof. Shreenidhi N Koppal",
  BPEK559: "Dr. Sunil C",
  NPTEL501: "Prof. Gowthami CN",
};

export interface ScheduleTemplateSlot {
  slotId?: string;
  start: string;
  end: string;
  code: string;
  name: string;
  faculty: string;
  room: string;
}

export interface DatedLectureEntry {
  sessionId: string;
  slotId?: string | null;
  sessionDate: string;
  start: string;
  end: string;
  code: string;
  name: string;
  faculty: string;
  room: string;
  status: "SCHEDULED" | "IN_PROGRESS" | "COMPLETED" | "CANCELLED";
}

export interface LiveScheduleCatalog {
  slotsByIsoDow: Record<number, ScheduleTemplateSlot[]> | null;
  datedByDate: Record<string, DatedLectureEntry[]>;
  cancelledByDate: Record<string, DatedLectureEntry[]>;
}

export interface SimSessionLike {
  session_id: string;
  session_date: string;
  start_time: string;
  end_time: string;
  subject_code: string;
  subject_name: string;
  faculty_name: string;
  session_status?: string;
}

export interface StudentDotLike {
  sessionId: string;
  offeringId: string;
  date: string;
  startTime?: string;
  endTime?: string;
  subjectCode: string;
  subjectName: string;
  status: "PRESENT" | "ABSENT" | "EXCUSED" | "PENDING" | "CONFLICT_REVIEW";
  checkInTime?: string | null;
  checkOutTime?: string | null;
  isCheckedOut?: boolean;
  exitCount?: number;
  stayDurationMinutes?: number | null;
}

export type ScheduleItemPhase = "LIVE" | "CONDUCTED" | "UPCOMING" | "ENDED";

export interface MergedScheduleSlot {
  key: string;
  subjectCode: string;
  subjectName: string;
  facultyName: string;
  classroom: string;
  startTime: string;
  endTime: string;
  dayOfWeek: number;
  phase: ScheduleItemPhase;
  slotStatus: "SCHEDULED" | "IN_PROGRESS" | "COMPLETED";
  simSession?: SimSessionLike;
  studentDot?: StudentDotLike;
  datedSessionId?: string;
}

/** Normalize course aliases so DB variants match timetable slots consistently. */
export function canonicalSubjectDisplayCode(rawCode: string): string {
  const trimmed = (rawCode || "SUB").trim();
  if (trimmed === "BCS 503-CN") return "BCS502";
  if (trimmed === "BCS 503-ToC") return "BCS503";
  return trimmed;
}

/** Compact uppercase comparison key (strips whitespace). */
export function normalizeSubjectKey(code: string): string {
  return canonicalSubjectDisplayCode(code).replace(/\s+/g, "").toUpperCase();
}

export function resolveOfficialFacultyName(code: string, fallback?: string | null): string {
  if (fallback && fallback.trim()) return fallback.trim();
  const disp = canonicalSubjectDisplayCode(code);
  const norm = normalizeSubjectKey(code);
  return CANONICAL_OFFICIAL_FACULTY[disp] || CANONICAL_OFFICIAL_FACULTY[norm] || "Department Faculty";
}

/** Formats local-component fields of a `getCurrentISTDate()` Date as YYYY-MM-DD. */
export function formatLocalIsoDate(dt: Date): string {
  const y = dt.getFullYear();
  const m = String(dt.getMonth() + 1).padStart(2, "0");
  const d = String(dt.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

/** Extracts IST YYYY-MM-DD and HH:MM from a UTC/offset ISO timestamp safely. */
export function parseIstTimestampParts(ts?: string | null): { date: string; hm: string } | null {
  if (!ts) return null;
  const ms = Date.parse(ts);
  if (Number.isNaN(ms)) return null;
  const istShifted = new Date(ms + 5.5 * 3600 * 1000).toISOString();
  return {
    date: istShifted.slice(0, 10),
    hm: istShifted.slice(11, 16),
  };
}

/**
 * Loads active recurring `timetable_slots` and dated `lecture_sessions` from Supabase.
 * Avoids joining `users` directly when not needed so both Faculty and Student RLS allow all fields.
 */
export async function fetchLiveScheduleCatalog(
  supabase: SupabaseClient,
  fromDate = "2026-12-01"
): Promise<LiveScheduleCatalog> {
  const [slotsRes, sessionsRes] = await Promise.all([
    supabase
      .from("timetable_slots")
      .select(`
        slot_id,
        day_of_week,
        start_time,
        end_time,
        classrooms (room_number),
        course_offerings (
          is_active,
          is_fixture,
          subjects (code, name, is_active, is_fixture)
        )
      `)
      .eq("is_active", true)
      .order("start_time", { ascending: true }),
    supabase
      .from("lecture_sessions")
      .select(`
        session_id,
        slot_id,
        session_date,
        scheduled_start,
        scheduled_end,
        status,
        classrooms (room_number),
        course_offerings (
          is_active,
          is_fixture,
          subjects (code, name, is_active, is_fixture)
        )
      `)
      .gte("session_date", fromDate)
      .order("session_date", { ascending: true })
      .order("scheduled_start", { ascending: true }),
  ]);

  let slotsByIsoDow: Record<number, ScheduleTemplateSlot[]> | null = null;
  if (!slotsRes.error && Array.isArray(slotsRes.data) && slotsRes.data.length > 0) {
    const grouped: Record<number, ScheduleTemplateSlot[]> = {};
    for (const row of slotsRes.data) {
      const offRaw = row.course_offerings;
      const off = (Array.isArray(offRaw) ? offRaw[0] : offRaw) as {
        is_active?: boolean;
        is_fixture?: boolean;
        subjects?: { code?: string; name?: string; is_active?: boolean; is_fixture?: boolean } | null;
      } | null;
      const sub = off?.subjects ? (Array.isArray(off.subjects) ? off.subjects[0] : off.subjects) : null;
      if (!off || off.is_active === false || off.is_fixture || !sub || sub.is_active === false || sub.is_fixture) {
        continue;
      }
      const roomRaw = row.classrooms;
      const room = (Array.isArray(roomRaw) ? roomRaw[0] : roomRaw) as { room_number?: string } | null;
      const code = canonicalSubjectDisplayCode(sub.code || "SUB");
      const dow = Number(row.day_of_week);
      if (!grouped[dow]) grouped[dow] = [];
      grouped[dow].push({
        slotId: row.slot_id ? String(row.slot_id) : undefined,
        start: String(row.start_time || "08:30").slice(0, 5),
        end: String(row.end_time || "09:30").slice(0, 5),
        code,
        name: sub.name || code,
        faculty: resolveOfficialFacultyName(code),
        room: room?.room_number || "CS-502",
      });
    }
    if (Object.keys(grouped).length > 0) {
      slotsByIsoDow = grouped;
    }
  }

  const datedByDate: Record<string, DatedLectureEntry[]> = {};
  const cancelledByDate: Record<string, DatedLectureEntry[]> = {};

  if (!sessionsRes.error && Array.isArray(sessionsRes.data)) {
    for (const row of sessionsRes.data) {
      const offRaw = row.course_offerings;
      const off = (Array.isArray(offRaw) ? offRaw[0] : offRaw) as {
        is_fixture?: boolean;
        subjects?: { code?: string; name?: string; is_fixture?: boolean } | null;
      } | null;
      const sub = off?.subjects ? (Array.isArray(off.subjects) ? off.subjects[0] : off.subjects) : null;
      if (off?.is_fixture || sub?.is_fixture) continue;

      const roomRaw = row.classrooms;
      const room = (Array.isArray(roomRaw) ? roomRaw[0] : roomRaw) as { room_number?: string } | null;
      const startParts = parseIstTimestampParts(row.scheduled_start);
      const endParts = parseIstTimestampParts(row.scheduled_end);
      const sessionDate = String(row.session_date || startParts?.date || "").slice(0, 10);
      if (!sessionDate) continue;

      const code = canonicalSubjectDisplayCode(sub?.code || "SUB");
      const rawStatus = String(row.status || "SCHEDULED").toUpperCase();
      const status = (
        ["SCHEDULED", "IN_PROGRESS", "COMPLETED", "CANCELLED"].includes(rawStatus)
          ? rawStatus
          : "SCHEDULED"
      ) as DatedLectureEntry["status"];

      const entry: DatedLectureEntry = {
        sessionId: String(row.session_id),
        slotId: row.slot_id ? String(row.slot_id) : null,
        sessionDate,
        start: startParts?.hm || "08:30",
        end: endParts?.hm || "09:30",
        code,
        name: sub?.name || code,
        faculty: resolveOfficialFacultyName(code),
        room: room?.room_number || "CS-502",
        status,
      };

      if (status === "CANCELLED") {
        if (!cancelledByDate[sessionDate]) cancelledByDate[sessionDate] = [];
        cancelledByDate[sessionDate].push(entry);
      } else {
        if (!datedByDate[sessionDate]) datedByDate[sessionDate] = [];
        datedByDate[sessionDate].push(entry);
      }
    }
  }

  return { slotsByIsoDow, datedByDate, cancelledByDate };
}

function phasePriority(status: DatedLectureEntry["status"]): number {
  if (status === "COMPLETED") return 3;
  if (status === "IN_PROGRESS") return 2;
  if (status === "SCHEDULED") return 1;
  return 0;
}

function computeSlotPhase(params: {
  isoDate: string;
  istTodayIso: string;
  nowHm: string;
  startTime: string;
  endTime: string;
  dbStatus?: DatedLectureEntry["status"] | string;
  hasAttendanceOrSim: boolean;
}): { phase: ScheduleItemPhase; slotStatus: MergedScheduleSlot["slotStatus"] } {
  const { isoDate, istTodayIso, nowHm, startTime, endTime, dbStatus, hasAttendanceOrSim } = params;
  const isPastDay = isoDate < istTodayIso;
  const isToday = isoDate === istTodayIso;
  const isFutureDay = isoDate > istTodayIso;
  const isFutureWindow = isFutureDay || (isToday && nowHm < startTime);
  const isLiveWindow = isToday && nowHm >= startTime && nowHm < endTime;
  const isEndedWindow = isPastDay || (isToday && nowHm >= endTime);
  const normDb = (dbStatus || "").toUpperCase();

  if (normDb === "COMPLETED" || (hasAttendanceOrSim && isEndedWindow)) {
    return { phase: "CONDUCTED", slotStatus: "COMPLETED" };
  }
  if ((isLiveWindow && normDb !== "COMPLETED") || (isToday && normDb === "IN_PROGRESS" && nowHm < endTime)) {
    return { phase: "LIVE", slotStatus: "IN_PROGRESS" };
  }
  if (isFutureWindow || (normDb === "SCHEDULED" && !isEndedWindow)) {
    return { phase: "UPCOMING", slotStatus: "SCHEDULED" };
  }
  if (hasAttendanceOrSim) {
    return { phase: "CONDUCTED", slotStatus: "COMPLETED" };
  }
  return { phase: "ENDED", slotStatus: "COMPLETED" };
}

/**
 * Merges recurring timetable slots, dated `lecture_sessions` (upcoming extra/substitute classes
 * & cancelled slots), unified faculty session history, and student attendance dots for a single date.
 */
export function mergeScheduleForDate(options: {
  targetDate: Date;
  istNow?: Date;
  catalog: LiveScheduleCatalog;
  simSessions?: SimSessionLike[];
  studentDots?: StudentDotLike[];
}): MergedScheduleSlot[] {
  const { targetDate, catalog, simSessions = [], studentDots = [] } = options;
  const istNow = options.istNow ?? getCurrentISTDate();
  const istTodayIso = formatLocalIsoDate(istNow);
  const nowHm = `${String(istNow.getHours()).padStart(2, "0")}:${String(istNow.getMinutes()).padStart(2, "0")}`;
  const isoDate = formatLocalIsoDate(targetDate);
  const dayOfWeek = targetDate.getDay();
  const isoDow = dayOfWeek === 0 ? 7 : dayOfWeek;

  const recurringTemplates: ScheduleTemplateSlot[] = catalog.slotsByIsoDow
    ? catalog.slotsByIsoDow[isoDow] || []
    : (TIMETABLE_SCHEDULE[dayOfWeek] || []).map((t) => ({
        start: t.start,
        end: t.end,
        code: canonicalSubjectDisplayCode(t.code),
        name: t.name,
        faculty: t.faculty,
        room: "CS-502",
      }));

  // Prefer higher-precedence non-cancelled rows when duplicate rows share a start window
  const rawDated = [...(catalog.datedByDate[isoDate] || [])].sort(
    (a, b) => phasePriority(b.status) - phasePriority(a.status)
  );
  const cancelledList = catalog.cancelledByDate[isoDate] || [];
  const daySims = simSessions.filter((s) => s.session_date === isoDate);
  const dayDots = studentDots.filter((d) => d.date === isoDate);

  const usedDatedIds = new Set<string>();
  const usedSimIds = new Set<string>();
  const usedDotIds = new Set<string>();
  const merged: MergedScheduleSlot[] = [];

  for (let idx = 0; idx < recurringTemplates.length; idx++) {
    const tmpl = recurringTemplates[idx];
    const tmplNorm = normalizeSubjectKey(tmpl.code);

    // Match an active dated session on this slot/window (deduplicating repeated identical start slots)
    const datedMatches = rawDated.filter(
      (d) =>
        !usedDatedIds.has(d.sessionId) &&
        ((d.slotId && tmpl.slotId && d.slotId === tmpl.slotId) ||
          (d.start === tmpl.start && normalizeSubjectKey(d.code) === tmplNorm) ||
          d.start === tmpl.start)
    );
    const primaryDated = datedMatches[0];
    datedMatches.forEach((d) => usedDatedIds.add(d.sessionId));

    const effStart = primaryDated?.start || tmpl.start;
    const effEnd = primaryDated?.end || tmpl.end;
    const effCode = canonicalSubjectDisplayCode(primaryDated?.code || tmpl.code);
    const effNorm = normalizeSubjectKey(effCode);
    const effName = primaryDated?.name || tmpl.name;
    const effFaculty = resolveOfficialFacultyName(effCode, primaryDated?.faculty || tmpl.faculty);
    const effRoom = primaryDated?.room || tmpl.room || "CS-502";

    const isFutureWindow = isoDate > istTodayIso || (isoDate === istTodayIso && nowHm < effStart);

    // Match attendance history only for the same time slot (or subject when no start time exists & not future)
    const simMatch =
      daySims.find(
        (s) =>
          !usedSimIds.has(s.session_id) &&
          s.start_time.slice(0, 5) === effStart &&
          normalizeSubjectKey(s.subject_code) === effNorm
      ) ||
      daySims.find((s) => !usedSimIds.has(s.session_id) && s.start_time.slice(0, 5) === effStart) ||
      (!isFutureWindow
        ? daySims.find(
            (s) =>
              !usedSimIds.has(s.session_id) &&
              normalizeSubjectKey(s.subject_code) === effNorm &&
              !s.start_time
          )
        : undefined);
    if (simMatch) usedSimIds.add(simMatch.session_id);

    const dotMatch =
      dayDots.find(
        (d) =>
          !usedDotIds.has(d.sessionId) &&
          normalizeSubjectKey(d.subjectCode) === effNorm &&
          d.startTime === effStart
      ) ||
      (!isFutureWindow
        ? dayDots.find(
            (d) =>
              !usedDotIds.has(d.sessionId) &&
              normalizeSubjectKey(d.subjectCode) === effNorm &&
              !d.startTime
          )
        : undefined);
    if (dotMatch) usedDotIds.add(dotMatch.sessionId);

    // Skip template only if explicitly cancelled without an active replacement or attendance record
    const explicitlyCancelled =
      !primaryDated &&
      !simMatch &&
      !dotMatch &&
      cancelledList.some(
        (c) =>
          (c.slotId && tmpl.slotId && c.slotId === tmpl.slotId) ||
          (c.start === tmpl.start && normalizeSubjectKey(c.code) === tmplNorm)
      );
    if (explicitlyCancelled) continue;

    const { phase, slotStatus } = computeSlotPhase({
      isoDate,
      istTodayIso,
      nowHm,
      startTime: effStart,
      endTime: effEnd,
      dbStatus: primaryDated?.status || simMatch?.session_status,
      hasAttendanceOrSim: Boolean(simMatch || dotMatch),
    });

    merged.push({
      key: `tmpl-${isoDate}-${idx}-${effNorm}`,
      subjectCode: effCode,
      subjectName: effName,
      facultyName: simMatch?.faculty_name || effFaculty,
      classroom: effRoom,
      startTime: effStart,
      endTime: effEnd,
      dayOfWeek,
      phase,
      slotStatus,
      simSession: simMatch,
      studentDot: dotMatch,
      datedSessionId: primaryDated?.sessionId,
    });
  }

  // Append unclaimed dated classes (extra / weekend / make-up sessions added dynamically)
  for (const d of rawDated) {
    if (usedDatedIds.has(d.sessionId)) continue;
    // Skip duplicate copies of same course + start time already claimed above
    const alreadyCovered = merged.some(
      (m) => m.startTime === d.start && normalizeSubjectKey(m.subjectCode) === normalizeSubjectKey(d.code)
    );
    if (alreadyCovered) {
      usedDatedIds.add(d.sessionId);
      continue;
    }
    usedDatedIds.add(d.sessionId);

    const dNorm = normalizeSubjectKey(d.code);
    const isFutureWindow = isoDate > istTodayIso || (isoDate === istTodayIso && nowHm < d.start);

    const simMatch =
      daySims.find((s) => !usedSimIds.has(s.session_id) && s.session_id === d.sessionId) ||
      daySims.find(
        (s) =>
          !usedSimIds.has(s.session_id) &&
          s.start_time.slice(0, 5) === d.start &&
          normalizeSubjectKey(s.subject_code) === dNorm
      );
    if (simMatch) usedSimIds.add(simMatch.session_id);

    const dotMatch =
      dayDots.find((dot) => !usedDotIds.has(dot.sessionId) && dot.sessionId === d.sessionId) ||
      dayDots.find(
        (dot) =>
          !usedDotIds.has(dot.sessionId) &&
          normalizeSubjectKey(dot.subjectCode) === dNorm &&
          dot.startTime === d.start
      ) ||
      (!isFutureWindow
        ? dayDots.find(
            (dot) => !usedDotIds.has(dot.sessionId) && normalizeSubjectKey(dot.subjectCode) === dNorm && !dot.startTime
          )
        : undefined);
    if (dotMatch) usedDotIds.add(dotMatch.sessionId);

    const { phase, slotStatus } = computeSlotPhase({
      isoDate,
      istTodayIso,
      nowHm,
      startTime: d.start,
      endTime: d.end,
      dbStatus: d.status,
      hasAttendanceOrSim: Boolean(simMatch || dotMatch),
    });

    merged.push({
      key: `dated-${isoDate}-${d.sessionId}`,
      subjectCode: d.code,
      subjectName: d.name,
      facultyName: simMatch?.faculty_name || d.faculty,
      classroom: d.room,
      startTime: d.start,
      endTime: d.end,
      dayOfWeek,
      phase,
      slotStatus,
      simSession: simMatch,
      studentDot: dotMatch,
      datedSessionId: d.sessionId,
    });
  }

  // Append any remaining historical/unified simulation sessions or student dots outside weekday templates
  for (const s of daySims) {
    if (usedSimIds.has(s.session_id)) continue;
    usedSimIds.add(s.session_id);
    const startHm = s.start_time ? s.start_time.slice(0, 5) : "08:30";
    const endHm = s.end_time ? s.end_time.slice(0, 5) : "09:30";
    const sNorm = normalizeSubjectKey(s.subject_code);
    const dotMatch = dayDots.find(
      (dot) => !usedDotIds.has(dot.sessionId) && (dot.sessionId === s.session_id || normalizeSubjectKey(dot.subjectCode) === sNorm)
    );
    if (dotMatch) usedDotIds.add(dotMatch.sessionId);

    const { phase, slotStatus } = computeSlotPhase({
      isoDate,
      istTodayIso,
      nowHm,
      startTime: startHm,
      endTime: endHm,
      dbStatus: s.session_status,
      hasAttendanceOrSim: true,
    });

    merged.push({
      key: `sim-${isoDate}-${s.session_id}`,
      subjectCode: canonicalSubjectDisplayCode(s.subject_code),
      subjectName: s.subject_name,
      facultyName: resolveOfficialFacultyName(s.subject_code, s.faculty_name),
      classroom: "CS-502",
      startTime: startHm,
      endTime: endHm,
      dayOfWeek,
      phase,
      slotStatus,
      simSession: s,
      studentDot: dotMatch,
    });
  }

  for (let rIdx = 0; rIdx < dayDots.length; rIdx++) {
    const dot = dayDots[rIdx];
    if (usedDotIds.has(dot.sessionId)) continue;
    usedDotIds.add(dot.sessionId);

    const fallbackStart =
      dot.startTime ||
      (dot.checkInTime ? parseIstTimestampParts(dot.checkInTime)?.hm : undefined) ||
      "Extra";
    const fallbackEnd =
      dot.endTime ||
      (dot.checkOutTime ? parseIstTimestampParts(dot.checkOutTime)?.hm : undefined) ||
      "Session";

    merged.push({
      key: `extra-${isoDate}-${dot.sessionId || rIdx}`,
      subjectCode: canonicalSubjectDisplayCode(dot.subjectCode),
      subjectName: dot.subjectName,
      facultyName: resolveOfficialFacultyName(dot.subjectCode),
      classroom: "CS-502",
      startTime: fallbackStart,
      endTime: fallbackEnd,
      dayOfWeek,
      phase: "CONDUCTED",
      slotStatus: "COMPLETED",
      studentDot: dot,
    });
  }

  return merged.sort((a, b) => a.startTime.localeCompare(b.startTime));
}
