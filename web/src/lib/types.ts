export type UserRole = "STUDENT" | "FACULTY" | "ADMIN" | "HOD" | "DEAN" | "SYSTEM";

export type AttendanceStatus = "PRESENT" | "ABSENT" | "LATE" | "EXCUSED" | "CONFLICT_REVIEW";

export interface UserProfile {
  id: string;
  email: string;
  fullName: string;
  role: UserRole;
  usn?: string;
  employeeCode?: string;
  departmentCode: string;
  departmentName: string;
  semester?: number;
  section?: string;
}

export interface SubjectAttendance {
  subjectId: string;
  code: string;
  name: string;
  credits: number;
  totalConducted: number;
  attended: number;
  absent: number;
  currentPercentage: number | null;
  targetPercentage: number;
  isCompliant: boolean | null;
  consecutiveNeeded: number;
  maximumMissable: number;
  statusLabel: "COMPLIANT" | "BORDERLINE" | "SHORTAGE_CRITICAL" | "NOT_CONDUCTED";
  facultyName: string;
  examinationEligibility?: "ELIGIBLE" | "CONDONATION_REQUIRED" | "CRITICAL_SHORTAGE" | "NOT_YET_CONDUCTED";
  percentageDisplay?: string;
  excusedPending?: number;
  excusedApproved?: number;
  conflictReview?: number;
}

export interface TimetableSlot {
  id: string;
  subjectCode: string;
  subjectName: string;
  facultyName: string;
  classroom: string;
  startTime: string;
  endTime: string;
  dayOfWeek: number;
  status?: "SCHEDULED" | "IN_PROGRESS" | "COMPLETED";
  attendanceMarked?: AttendanceStatus;
  checkInTime?: string | null;
  checkOutTime?: string | null;
  isCheckedOut?: boolean;
  exitCount?: number;
  stayDurationMinutes?: number | null;
}

export interface CorrectionRequest {
  id: string;
  sessionId: string;
  subjectCode: string;
  subjectName: string;
  sessionDate: string;
  claimedStatus: AttendanceStatus;
  reason: string;
  evidenceUrl?: string;
  status: "PENDING" | "APPROVED" | "REJECTED";
  adjudicatedBy?: string;
  adjudicationNotes?: string;
  createdAt: string;
}

export interface AttendanceConflictItem {
  id: string;
  sessionId: string;
  studentId: string;
  studentUsn: string;
  studentName: string;
  subjectCode: string;
  subjectName: string;
  existingStatus: AttendanceStatus;
  incomingStatus: AttendanceStatus;
  existingRecordId?: string;
  incomingEventId: string;
  conflictReason: string;
  status: "PENDING_HUMAN_REVIEW" | "RESOLVED_ACCEPTED_EDGE" | "RESOLVED_KEPT_EXISTING";
  createdAt: string;
}

/** Normalizes legacy CSE department codes to the canonical CSE (AI & ML) label. */
export function formatDepartmentLabel(raw?: string | null): string {
  const trimmed = (raw || "").trim();
  const up = trimmed.toUpperCase();
  if (
    !trimmed ||
    up === "CSE" ||
    up === "CSE-AIML" ||
    up === "CSE (AIML)" ||
    up === "CSE(AIML)" ||
    up === "CSE(AI&ML)" ||
    up === "CSE (AI&ML)" ||
    up === "CSE(AI & ML)" ||
    up === "CSE (AI & ML)" ||
    up === "COMPUTER SCIENCE AND ENGINEERING" ||
    up === "COMPUTER SCIENCE & ENGINEERING" ||
    up === "COMPUTER SCIENCE & ENGINEERING (AIML)" ||
    up === "COMPUTER SCIENCE & ENGINEERING (AI & ML)" ||
    up === "CSE (ARTIFICIAL INTELLIGENCE & MACHINE LEARNING)"
  ) {
    return "CSE (AI & ML)";
  }
  return trimmed;
}

/** Normalizes legacy CSE full department names to Computer Science & Engineering (AI & ML). */
export function formatDepartmentName(raw?: string | null): string {
  const trimmed = (raw || "").trim();
  const up = trimmed.toUpperCase();
  if (
    !trimmed ||
    up === "CSE" ||
    up === "CSE-AIML" ||
    up === "CSE (AIML)" ||
    up === "CSE(AIML)" ||
    up === "CSE (AI & ML)" ||
    up === "CSE(AI & ML)" ||
    up === "COMPUTER SCIENCE AND ENGINEERING" ||
    up === "COMPUTER SCIENCE & ENGINEERING" ||
    up === "COMPUTER SCIENCE (AI & ML)" ||
    up === "COMPUTER SCIENCE & ENGINEERING (AIML)" ||
    up === "COMPUTER SCIENCE & ENGINEERING (AI & ML)"
  ) {
    return "Computer Science & Engineering (AI & ML)";
  }
  return trimmed;
}
