"use client";

import React, { useState, useEffect, useCallback } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ISLAND_SPRING } from "@/components/dynamic-island";
import { useAuth } from "@/lib/auth-context";
import { ProtectedRoute } from "@/components/protected-route";
import { supabase } from "@/lib/supabase";
import {
  connectGoogleWorkspaceOAuth,
  fetchGoogleWorkspaceStatuses,
} from "@/lib/google-workspace-oauth";
import { AttendanceStatus, formatDepartmentLabel, formatDepartmentName } from "@/lib/types";
import {
  ShieldCheck,
  AlertTriangle,
  History,
  Loader2,
  FileCheck2,
  Cpu,
  GraduationCap,
  Users,
  BookOpen,
  Calendar,
  PlusCircle,
  Fingerprint,
  Sparkles,
  Camera,
  Pencil,
  Trash2,
  Search,
  Clock,
  RefreshCw,
  Radio,
  Plus,
  ChevronRight,
} from "lucide-react";
import { AdminIntegrationsHub } from "@/components/admin-integrations-hub";
import { HermesAssistantDrawer } from "@/components/hermes-assistant-drawer";
import { BiometricEnrollmentModal, StudentBiometricInfo } from "@/components/biometric-enrollment-modal";
import { useSupabaseRealtime } from "@/lib/use-supabase-realtime";
import {
  StudentFormModal,
  FacultyFormModal,
  SubjectFormModal,
  TimetableFormModal,
  ClassSessionFormModal,
  ConfirmRemoveModal,
  AdminAccountModal,
  invokeIdentityAdmin,
  type CrudStudent,
  type CrudFaculty,
  type CrudOffering,
  type CrudTimetableSlot,
  type CrudLectureSession,
  type SectionOption,
  type ClassroomOption,
  type RemoveTarget,
} from "@/components/admin-crud-modals";

interface ConflictRow {
  id: string;
  sessionId: string;
  studentId: string;
  studentUsn: string;
  studentName: string;
  subjectCode: string;
  subjectName: string;
  sessionDate: string;
  existingRecordId?: string;
  incomingEventId: string;
  incomingStatus: AttendanceStatus;
  existingStatus: AttendanceStatus;
  conflictReason: string;
  status: string;
  createdAt: string;
  isFixture?: boolean;
}

interface ProposalRow {
  id: string;
  sessionId: string;
  studentId: string;
  studentUsn: string;
  studentName: string;
  facultyName: string;
  subjectCode: string;
  subjectName: string;
  sessionDate: string;
  currentStatus: AttendanceStatus;
  proposedStatus: AttendanceStatus;
  reason: string;
  status: string;
  createdAt: string;
  isFixture?: boolean;
}

interface DeviceRow {
  deviceId: string;
  hardwareUuid: string;
  deviceType: string;
  status: string;
  lastHeartbeat?: string;
  registeredAt: string;
}

interface AuditRow {
  id: string;
  action: string;
  target: string;
  actor: string;
  timestamp: string;
  payloadStr: string;
}

type StudentRow = CrudStudent;
type FacultyRow = CrudFaculty;
type CourseOfferingRow = CrudOffering;
type TimetableSlotRow = CrudTimetableSlot;

type AdminTab =
  | "QUARANTINE"
  | "STUDENTS"
  | "FACULTY"
  | "CURRICULUM"
  | "TIMETABLE"
  | "CLASSES"
  | "DEVICES"
  | "AUDIT"
  | "INTEGRATIONS";

function AdminPortalContent() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState<AdminTab>("QUARANTINE");

  // High typography KPI state
  const [totalSessions, setTotalSessions] = useState<number>(0);
  const [liveCompliancePct, setLiveCompliancePct] = useState<number>(100.0);
  const [telemetryStats, setTelemetryStats] = useState<{
    cohort_enrolled: number;
    compliant_count: number;
    condonation_count: number;
    shortage_count: number;
    overall_attendance_pct: number;
    verified_sessions_count: number;
    biometrics_enrolled_count: number;
  } | null>(null);

  // Entities
  const [conflicts, setConflicts] = useState<ConflictRow[]>([]);
  const [proposals, setProposals] = useState<ProposalRow[]>([]);
  const [devices, setDevices] = useState<DeviceRow[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditRow[]>([]);
  const [students, setStudents] = useState<StudentRow[]>([]);
  const [facultyMembers, setFacultyMembers] = useState<FacultyRow[]>([]);
  const [courseOfferings, setCourseOfferings] = useState<CourseOfferingRow[]>([]);
  const [timetableSlots, setTimetableSlots] = useState<TimetableSlotRow[]>([]);
  const [sections, setSections] = useState<SectionOption[]>([]);
  const [classrooms, setClassrooms] = useState<ClassroomOption[]>([]);

  const [isLoading, setIsLoading] = useState(true);
  const [resolutionNotes, setResolutionNotes] = useState<Record<string, string>>({});
  const [isProcessing, setIsProcessing] = useState<string | null>(null);
  const [studentSearch, setStudentSearch] = useState("");
  const [mobileDockMenuOpen, setMobileDockMenuOpen] = useState(false);

  // Modal Dialogs
  const [studentModalOpen, setStudentModalOpen] = useState(false);
  const [editingStudent, setEditingStudent] = useState<StudentRow | null>(null);
  const [enrollModalOpen, setEnrollModalOpen] = useState(false);
  const [targetEnrollStudent, setTargetEnrollStudent] = useState<StudentBiometricInfo | null>(null);

  const [facultyModalOpen, setFacultyModalOpen] = useState(false);
  const [editingFaculty, setEditingFaculty] = useState<FacultyRow | null>(null);

  const [subjectModalOpen, setSubjectModalOpen] = useState(false);
  const [editingSubject, setEditingSubject] = useState<CourseOfferingRow | null>(null);

  const [timetableModalOpen, setTimetableModalOpen] = useState(false);
  const [editingSlot, setEditingSlot] = useState<TimetableSlotRow | null>(null);
  const [lectureSessions, setLectureSessions] = useState<CrudLectureSession[]>([]);
  const [classDateFilter, setClassDateFilter] = useState<string>("");
  const [classModalOpen, setClassModalOpen] = useState(false);
  const [editingSession, setEditingSession] = useState<CrudLectureSession | null>(null);
  const [kioskState, setKioskState] = useState<{
    mode: string;
    isStandby: boolean;
    selectedCode: string;
    activeSubjectCode: string | null;
    activeSubjectName: string;
    facultyName: string;
  } | null>(null);
  const [isSwitchingKiosk, setIsSwitchingKiosk] = useState(false);

  const [removeTarget, setRemoveTarget] = useState<RemoveTarget | null>(null);
  const [adminAccountModalOpen, setAdminAccountModalOpen] = useState(false);

  const loadAdminData = useCallback(async () => {
    setIsLoading(true);
    try {
      await supabase.rpc("sync_and_finalize_live_sessions").then(() => {}, () => {});
      // 1. Total counts + live cohort telemetry RPC
      const [sessRes, attRes, telRes] = await Promise.all([
        supabase.from("lecture_sessions").select("session_id", { count: "exact", head: true }),
        supabase.from("final_attendance_records").select("status"),
        supabase.rpc("get_public_platform_telemetry"),
      ]);

      setTotalSessions(sessRes.count || 0);
      if (!telRes.error && telRes.data) {
        setTelemetryStats(telRes.data);
      }

      if (attRes.data && attRes.data.length > 0) {
        const presentCount = attRes.data.filter((r) => r.status === "PRESENT" || r.status === "EXCUSED").length;
        setLiveCompliancePct(Number(((presentCount / attRes.data.length) * 100).toFixed(1)));
      } else {
        setLiveCompliancePct(100.0);
      }

      // 2. Fetch Quarantined Conflicts
      const { data: confData } = await supabase
        .from("attendance_conflicts")
        .select(`
          conflict_id,
          session_id,
          student_id,
          existing_record_id,
          incoming_event_id,
          incoming_payload,
          conflict_reason,
          resolution_status,
          created_at,
          students (usn, users (full_name, is_active)),
          lecture_sessions (
            session_date,
            course_offerings (
              subjects (code, name)
            )
          )
        `)
        .order("created_at", { ascending: false });

      if (confData) {
        const mappedConflicts: ConflictRow[] = confData.map((c) => {
          const stu = c.students as unknown as { usn: string; users: { full_name: string; is_active: boolean } | null } | null;
          const sess = c.lecture_sessions as unknown as {
            session_date: string;
            course_offerings: { subjects: { code: string; name: string } | null } | null;
          } | null;
          const incPayload = (c.incoming_payload || {}) as Record<string, unknown>;
          const isFixture = !stu?.users?.is_active || (stu?.users?.full_name?.includes("[FIXTURE]") ?? false);

          return {
            id: c.conflict_id,
            sessionId: c.session_id,
            studentId: c.student_id,
            studentUsn: stu?.usn || "N/A",
            studentName: stu?.users?.full_name || "Student",
            subjectCode: sess?.course_offerings?.subjects?.code || "SUB",
            subjectName: sess?.course_offerings?.subjects?.name || "Lecture Session",
            sessionDate: sess?.session_date || "2026-11-01",
            existingRecordId: c.existing_record_id || undefined,
            incomingEventId: c.incoming_event_id,
            incomingStatus: (incPayload.status || "PRESENT") as AttendanceStatus,
            existingStatus: "CONFLICT_REVIEW",
            conflictReason: c.conflict_reason,
            status: c.resolution_status,
            createdAt: c.created_at,
            isFixture,
          };
        });
        setConflicts(mappedConflicts);
      }

      // 3. Fetch Faculty Correction Proposals
      const { data: propData } = await supabase
        .from("attendance_correction_proposals")
        .select(`
          proposal_id,
          session_id,
          student_id,
          proposed_by_faculty_id,
          proposed_status,
          current_status,
          reason,
          status,
          created_at,
          students (usn, users (full_name, is_active)),
          faculty (users (full_name)),
          lecture_sessions (
            session_date,
            course_offerings (
              subjects (code, name)
            )
          )
        `)
        .order("created_at", { ascending: false });

      if (propData) {
        const mappedProps: ProposalRow[] = propData.map((p) => {
          const stu = p.students as unknown as { usn: string; users: { full_name: string; is_active: boolean } | null } | null;
          const fac = p.faculty as unknown as { users: { full_name: string } | null } | null;
          const sess = p.lecture_sessions as unknown as {
            session_date: string;
            course_offerings: { subjects: { code: string; name: string } | null } | null;
          } | null;
          const isFixture = !stu?.users?.is_active || (stu?.users?.full_name?.includes("[FIXTURE]") ?? false);

          return {
            id: p.proposal_id,
            sessionId: p.session_id,
            studentId: p.student_id,
            studentUsn: stu?.usn || "N/A",
            studentName: stu?.users?.full_name || "Student",
            facultyName: fac?.users?.full_name || "Course Instructor",
            subjectCode: sess?.course_offerings?.subjects?.code || "SUB",
            subjectName: sess?.course_offerings?.subjects?.name || "Subject",
            sessionDate: sess?.session_date || "2026-11-01",
            currentStatus: p.current_status,
            proposedStatus: p.proposed_status,
            reason: p.reason,
            status: p.status,
            createdAt: p.created_at,
            isFixture,
          };
        });
        setProposals(mappedProps);
      }

      // 4. Fetch Registered Edge Devices
      const { data: devData } = await supabase
        .from("device_registrations")
        .select("device_id, hardware_uuid, device_type, status, last_heartbeat, registered_at")
        .order("registered_at", { ascending: false });

      if (devData) {
        setDevices(
          devData.map((d) => ({
            deviceId: d.device_id,
            hardwareUuid: d.hardware_uuid,
            deviceType: d.device_type,
            status: d.status,
            lastHeartbeat: d.last_heartbeat || undefined,
            registeredAt: d.registered_at,
          }))
        );
      }

      // 5. Fetch Full Student Roster & Authoritative Biometric Enrollment Status
      const { data: bioData } = await supabase
        .from("student_biometrics")
        .select("usn, enrolled_poses_count, is_active");

      const bioMap = new Map<string, { enrolled: boolean; poses: number }>();
      if (bioData) {
        for (const b of bioData) {
          if (b.is_active !== false) {
            bioMap.set(b.usn.toUpperCase(), {
              enrolled: true,
              poses: b.enrolled_poses_count || 8,
            });
          }
        }
      }

      const { data: stuData } = await supabase
        .from("students")
        .select(`
          student_id,
          usn,
          current_semester,
          is_active,
          users (full_name, email, is_active, login_enabled),
          departments (code, name)
        `)
        .order("usn", { ascending: true });

      const dbStudentMap = new Map<string, StudentRow>();
      if (stuData) {
        for (const s of stuData) {
          const u = s.users as unknown as {
            full_name: string;
            email: string;
            is_active?: boolean;
            login_enabled?: boolean;
          } | null;
          const dep = s.departments as unknown as { code: string; name: string } | null;
          const upperUsn = (s.usn || "").toUpperCase();
          // Exclude removed students (students.is_active === false) and legacy test fixtures while keeping login-disabled students visible
          if (
            !upperUsn ||
            (s as { is_active?: boolean }).is_active === false ||
            upperUsn.startsWith("1MS21CS") ||
            ["K.VENKATESH", "REGISTRAR", "SARAH.JENKINS"].includes(upperUsn) ||
            (u?.full_name || "").includes("[FIXTURE]")
          ) {
            continue;
          }
          const bioInfo = bioMap.get(upperUsn);
          dbStudentMap.set(upperUsn, {
            studentId: s.student_id,
            usn: s.usn,
            fullName: u?.full_name || "Student",
            email: u?.email || `${s.usn.toLowerCase()}@institution.edu.in`,
            departmentCode: formatDepartmentLabel(dep?.code),
            departmentName: formatDepartmentName(dep?.name),
            semester: s.current_semester || 5,
            loginActive: u?.login_enabled !== false && u?.is_active !== false,
            biometricEnrolled: bioInfo?.enrolled ?? false,
            enrolledPosesCount: bioInfo?.poses ?? 0,
          });
        }
      }

      const finalStudents = Array.from(dbStudentMap.values()).sort((a, b) =>
        a.usn.localeCompare(b.usn)
      );
      setStudents(finalStudents);

      // 6. Fetch Active Faculty Directory (excluding synthetic test fixtures)
      const { data: facListData } = await supabase
        .from("faculty")
        .select(`
          faculty_id,
          employee_code,
          designation,
          is_active,
          users (full_name, email, is_active, login_enabled),
          departments (code)
        `)
        .order("employee_code", { ascending: true });

      if (facListData) {
        const wsStatuses = await fetchGoogleWorkspaceStatuses().catch(() => []);
        const wsMap = new Map(wsStatuses.map((s) => [s.faculty_user_id, s]));
        const filteredFaculty: FacultyRow[] = [];
        for (const f of facListData) {
          if ((f as { is_active?: boolean }).is_active === false) continue;
          const u = f.users as unknown as { full_name: string; email: string; is_active?: boolean; login_enabled?: boolean } | null;
          const dep = f.departments as unknown as { code: string } | null;
          const empCode = (f.employee_code || "").toUpperCase();
          const empEmail = (u?.email || "").toLowerCase();
          if (
            ["FAC-CSE-042", "FAC-CSE-088"].includes(empCode) ||
            ["sarah.jenkins@institution.edu.in", "k.venkatesh@institution.edu.in"].includes(empEmail)
          ) {
            continue;
          }
          const resolvedDesignation =
            empCode === "FAC-SNC" && !String(f.designation || "").toUpperCase().includes("HOD")
              ? "Professor & HOD"
              : f.designation;
          filteredFaculty.push({
            facultyId: f.faculty_id,
            employeeCode: f.employee_code,
            fullName: u?.full_name || "Faculty",
            email: u?.email || "faculty@institution.edu.in",
            departmentCode: formatDepartmentLabel(dep?.code),
            designation: resolvedDesignation,
            loginActive: u?.login_enabled !== false && u?.is_active !== false,
            googleWorkspaceEmail: wsMap.get(f.faculty_id)?.google_email || null,
          });
        }
        setFacultyMembers(filteredFaculty);
      }

      // 7. Fetch Active Course Offerings & Reference Sections/Classrooms
      const [{ data: offData }, { data: secData }, { data: roomData }] = await Promise.all([
        supabase
          .from("course_offerings")
          .select(`
            offering_id,
            subject_id,
            section_id,
            primary_faculty_id,
            is_fixture,
            subjects (code, name, credits, min_attendance_percentage, is_active, is_fixture, departments (code)),
            class_sections (name, semester),
            faculty:faculty!course_offerings_primary_faculty_id_fkey (users (full_name))
          `)
          .eq("is_active", true)
          .eq("is_fixture", false),
        supabase.from("class_sections").select("section_id, name, semester").order("name", { ascending: true }),
        supabase.from("classrooms").select("classroom_id, room_number, building").eq("is_active", true).order("room_number", { ascending: true }),
      ]);

      if (secData) {
        setSections(secData.map((s) => ({ sectionId: s.section_id, name: s.name, semester: s.semester })));
      }
      if (roomData) {
        setClassrooms(roomData.map((r) => ({ classroomId: r.classroom_id, roomNumber: r.room_number, building: r.building })));
      }

      const activeOfferingIds = new Set<string>();
      if (offData) {
        const cleanOfferings: CourseOfferingRow[] = [];
        for (const o of offData) {
          const sub = o.subjects as unknown as {
            code: string;
            name: string;
            credits?: number;
            min_attendance_percentage?: number;
            is_active?: boolean;
            is_fixture?: boolean;
            departments?: { code: string } | null;
          } | null;
          if (!sub || sub.is_fixture || sub.is_active === false) continue;
          const sec = o.class_sections as unknown as { name: string; semester: number } | null;
          const fac = o.faculty as unknown as { users: { full_name: string } | null } | null;
          const rawCode = sub.code || "CS000";
          if (rawCode.startsWith("21CS")) continue;
          const displayCode = rawCode === "BCS 503-CN" ? "BCS502" : rawCode === "BCS 503-ToC" ? "BCS503" : rawCode;
          activeOfferingIds.add(o.offering_id);
          cleanOfferings.push({
            offeringId: o.offering_id,
            subjectId: o.subject_id,
            subjectCode: displayCode,
            subjectName: sub.name || "Subject",
            credits: Number(sub.credits ?? 3),
            minAttendance: Number(sub.min_attendance_percentage ?? 85),
            departmentCode: formatDepartmentLabel(sub.departments?.code),
            sectionId: o.section_id,
            sectionName: sec?.name || "5A",
            semester: sec?.semester || 5,
            facultyId: o.primary_faculty_id,
            facultyName: fac?.users?.full_name || "Official Faculty",
          });
        }
        cleanOfferings.sort((a, b) => a.subjectCode.localeCompare(b.subjectCode));
        setCourseOfferings(cleanOfferings);
      }

      // 8. Fetch Active Timetable Slots
      const { data: ttData } = await supabase
        .from("timetable_slots")
        .select(`
          slot_id,
          offering_id,
          classroom_id,
          day_of_week,
          start_time,
          end_time,
          course_offerings (
            is_active,
            subjects (code, name)
          ),
          classrooms (room_number, building)
        `)
        .eq("is_active", true)
        .order("day_of_week", { ascending: true })
        .order("start_time", { ascending: true });

      if (ttData) {
        setTimetableSlots(
          ttData
            .filter((t) => {
              const off = t.course_offerings as unknown as { is_active?: boolean } | null;
              return off?.is_active !== false && (activeOfferingIds.size === 0 || activeOfferingIds.has(t.offering_id));
            })
            .map((t) => {
              const off = t.course_offerings as unknown as { subjects: { code: string; name: string } | null } | null;
              const room = t.classrooms as unknown as { room_number: string; building: string } | null;
              const rawCode = off?.subjects?.code || "SUB";
              const displayCode = rawCode === "BCS 503-CN" ? "BCS502" : rawCode === "BCS 503-ToC" ? "BCS503" : rawCode;
              return {
                slotId: t.slot_id,
                offeringId: t.offering_id,
                classroomId: t.classroom_id,
                subjectCode: displayCode,
                subjectName: off?.subjects?.name || "Course Session",
                classroom: `${room?.room_number || "CS-502"} (${room?.building || "Turing Academic Block"})`,
                dayOfWeek: t.day_of_week,
                startTime: t.start_time?.slice(0, 5) || "08:30",
                endTime: t.end_time?.slice(0, 5) || "09:30",
              };
            })
        );
      }

      // 10. Fetch Audit Ledger
      const { data: auditData } = await supabase
        .from("audit_ledger")
        .select(`
          audit_id,
          action_type,
          target_entity,
          target_id,
          payload,
          created_at,
          users (full_name)
        `)
        .order("created_at", { ascending: false })
        .limit(25);

      if (auditData) {
        setAuditLogs(
          auditData.map((a) => {
            const u = a.users as unknown as { full_name: string } | null;
            return {
              id: a.audit_id,
              action: a.action_type,
              target: `${a.target_entity} (${a.target_id || "N/A"})`,
              actor: u?.full_name || "Institutional Admin",
              timestamp: a.created_at,
              payloadStr: JSON.stringify(a.payload || {}),
            };
          })
        );
      }

      // 11. Fetch Dated Class Sessions & Live Kiosk Status
      const [sessListRes, kioskRes] = await Promise.all([
        invokeIdentityAdmin({ action: "list_lecture_sessions", limit: 60 }).catch(() => ({ sessions: [] })),
        fetch("/api/v1/kiosk/subjects").then((r) => (r.ok ? r.json() : null)).catch(() => null),
      ]);
      if (Array.isArray(sessListRes?.sessions)) {
        setLectureSessions(sessListRes.sessions as CrudLectureSession[]);
      }
      if (kioskRes?.active_session) {
        setKioskState({
          mode: String(kioskRes.mode || "AUTO"),
          isStandby: Boolean(kioskRes.is_standby || kioskRes.active_session?.is_standby),
          selectedCode: String(kioskRes.selected_subject_code || "AUTO"),
          activeSubjectCode: kioskRes.active_session.subject_code || null,
          activeSubjectName: kioskRes.active_session.subject_name || "No Active Class Scheduled",
          facultyName: kioskRes.active_session.faculty_name || "---",
        });
      }
    } catch (e) {
      console.error("Admin data loading failed:", e);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAdminData();
  }, [loadAdminData]);

  const realtimeStatus = useSupabaseRealtime({
    channelName: "admin-ops-realtime",
    tables: [
      "final_attendance_records",
      "lecture_sessions",
      "attendance_conflicts",
      "attendance_correction_proposals",
      "student_correction_requests",
      "device_registrations",
      "student_biometrics",
      "students",
      "faculty",
      "subjects",
      "course_offerings",
      "timetable_slots",
    ],
    onEvent: () => {
      void loadAdminData();
    },
  });

  // Resolve attendance conflict
  const handleResolveConflict = async (
    conflict: ConflictRow,
    action: "RESOLVED_ACCEPTED_EDGE" | "RESOLVED_KEPT_EXISTING"
  ) => {
    if (!user) return;
    setIsProcessing(conflict.id);

    try {
      const note =
        resolutionNotes[conflict.id] ||
        (action === "RESOLVED_ACCEPTED_EDGE"
          ? "Accepted edge biometric event after administrative reconciliation."
          : "Retained authoritative course registry state.");

      if (action === "RESOLVED_ACCEPTED_EDGE") {
        await supabase
          .from("final_attendance_records")
          .update({
            status: conflict.incomingStatus,
            conflict_flag: false,
            verified_at: new Date().toISOString(),
            finalized_by: user.id,
          })
          .eq("session_id", conflict.sessionId)
          .eq("student_id", conflict.studentId);
      } else {
        await supabase
          .from("final_attendance_records")
          .update({
            conflict_flag: false,
            finalized_by: user.id,
          })
          .eq("session_id", conflict.sessionId)
          .eq("student_id", conflict.studentId);
      }

      await supabase
        .from("attendance_conflicts")
        .update({
          resolution_status: action,
          resolved_by: user.id,
          resolution_notes: note,
          resolved_at: new Date().toISOString(),
        })
        .eq("conflict_id", conflict.id);

      await supabase.from("audit_ledger").insert({
        actor_id: user.id,
        action_type: action,
        target_entity: "attendance_conflicts",
        target_id: conflict.id,
        payload: {
          session_id: conflict.sessionId,
          student_id: conflict.studentId,
          resolution_notes: note,
        },
      });

      await loadAdminData();
    } catch (err) {
      console.error("Conflict resolution failed:", err);
    } finally {
      setIsProcessing(null);
    }
  };

  // Review & Approve Faculty Correction Proposal via Stored Procedure
  const handleApproveProposal = async (proposal: ProposalRow) => {
    if (!user) return;
    setIsProcessing(proposal.id);

    try {
      const note = resolutionNotes[proposal.id] || "Approved by institutional academic administrator.";
      const { data, error } = await supabase.rpc("approve_attendance_correction_proposal", {
        p_proposal_id: proposal.id,
        p_notes: note,
      });

      if (error) {
        throw new Error(error.message);
      }

      console.log("Proposal approved:", data);
      await loadAdminData();
    } catch (err) {
      console.error("Proposal approval failed:", err);
    } finally {
      setIsProcessing(null);
    }
  };

  const handleRejectProposal = async (proposal: ProposalRow) => {
    if (!user) return;
    setIsProcessing(proposal.id);

    try {
      const note = resolutionNotes[proposal.id] || "Rejected: Insufficient physical attendance justification.";
      await supabase
        .from("attendance_correction_proposals")
        .update({
          status: "REJECTED",
          reviewed_by: user.id,
          review_notes: note,
          reviewed_at: new Date().toISOString(),
        })
        .eq("proposal_id", proposal.id);

      await loadAdminData();
    } catch (err) {
      console.error("Proposal rejection failed:", err);
    } finally {
      setIsProcessing(null);
    }
  };

  const filteredStudents = students.filter((s) => {
    const q = studentSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      s.usn.toLowerCase().includes(q) ||
      s.fullName.toLowerCase().includes(q) ||
      s.email.toLowerCase().includes(q)
    );
  });

  const operationalConflicts = conflicts.filter((c) => !c.isFixture);
  const fixtureConflicts = conflicts.filter((c) => c.isFixture);
  const pendingConflicts = operationalConflicts.filter((c) => c.status === "PENDING_HUMAN_REVIEW");

  const operationalProposals = proposals.filter((p) => !p.isFixture);
  const fixtureProposals = proposals.filter((p) => p.isFixture);
  const pendingProposals = operationalProposals.filter((p) => p.status === "PENDING");

  return (
    <div className="w-full max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 pt-6 pb-28 sm:pt-8 lg:pb-8 space-y-6 sm:space-y-8">
      {/* Admin Profile Header Bento Card (Intelly Typography & Color System) */}
      <div className="bg-white border border-[#EAE2D3] rounded-[28px] sm:rounded-[32px] p-5 sm:p-8 flex flex-col lg:flex-row items-start lg:items-center justify-between gap-5 shadow-hairline">
        <div className="flex items-center space-x-4 sm:space-x-5">
          <div className="w-14 h-14 sm:w-16 sm:h-16 rounded-[20px] sm:rounded-[22px] bg-[#A7C7EA]/45 border border-[#91B4DE]/60 flex items-center justify-center text-[#13263A] font-bold text-2xl shadow-inner shrink-0">
            <ShieldCheck className="w-7 h-7 sm:w-8 sm:h-8" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2 sm:gap-2.5">
              <h1 className="font-display text-2xl sm:text-3xl lg:text-4xl font-bold text-[#141416] tracking-tight">
                {user?.fullName && user.fullName !== "Prof. R. Ramanathan" ? user.fullName : "Admin"}{" "}
                <span className="font-serif italic font-normal text-[#463F34]">Dashboard</span>
              </h1>
              <span className="px-3 py-1 rounded-full text-[11px] font-bold bg-[#F4B8DA]/45 text-[#3E172E] border border-[#E89FC7]/60">
                Department Portal &bull; {user?.role || "ADMIN"}
              </span>
            </div>
            <p className="text-xs sm:text-sm text-[#6E685F] mt-1.5 flex flex-wrap items-center gap-1.5 font-medium">
              <span>Smart Attendance System</span>
              <span className="text-[#D1C9BD]">&bull;</span>
              <span>Dept. of CSE (AI &amp; ML)</span>
              <span className="text-[#D1C9BD]">&bull;</span>
              <span className="font-medium text-[#141416]">Cloud Sync Active</span>
            </p>
          </div>
        </div>

        {/* Admin Account & Live Gateway Telemetry Controls */}
        <div className="flex flex-wrap items-center gap-3 self-stretch lg:self-auto">
          <button
            type="button"
            onClick={() => setAdminAccountModalOpen(true)}
            className="inline-flex items-center space-x-2 px-4 py-2.5 rounded-full text-xs font-bold bg-white hover:bg-[#FAF8F5] text-[#141416] border border-[#EAE2D3] shadow-hairline transition-colors cursor-pointer"
          >
            <Pencil className="w-3.5 h-3.5 text-[#141416]" />
            <span>Admin Account</span>
          </button>

          <div className="flex items-center space-x-3 bg-[#F7F3EB] border border-[#EAE2D3] px-4 py-2.5 rounded-full shadow-hairline">
            <div className="relative flex h-2.5 w-2.5 shrink-0">
              <span
                className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${
                  realtimeStatus === "LIVE" ? "bg-[#10B981]" : "bg-amber-400"
                }`}
              ></span>
              <span
                className={`relative inline-flex rounded-full h-2.5 w-2.5 ${
                  realtimeStatus === "LIVE" ? "bg-[#059669]" : "bg-amber-500"
                }`}
              ></span>
            </div>
            <div className="text-xs">
              <div className="text-[#6E685F] font-semibold text-[9px] uppercase tracking-wider">
                System {realtimeStatus} &bull; Edge Gateway
              </div>
              <div className="text-[#141416] font-bold">Encrypted &amp; Verified</div>
            </div>
          </div>
        </div>
      </div>

      {/* Institutional KPI Strip — 4 Signature Intelly Pastel Bento Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        {/* Metric 1: Total Students (Botanical Sage #C3D28E) */}
        <div className="bento-card-sage p-4 sm:p-6 space-y-2 relative overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-1">
            <span className="text-[10px] text-[#212B10]/85 uppercase font-bold tracking-wider">Total Students</span>
            <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-white/70 text-[#212B10]">
              Section 5A
            </span>
          </div>
          <div className="text-3xl sm:text-4xl lg:text-5xl font-light tracking-tight text-[#212B10] font-mono tabular-metrics">
            {students.length}
          </div>
          <div className="text-[11px] text-[#212B10]/80 font-medium pt-0.5">
            Enrolled Students &bull; CSE (AI &amp; ML)
          </div>
        </div>

        {/* Metric 2: Registered Accounts (Butter Yellow #F3D66B) */}
        <div className="bento-card-yellow p-4 sm:p-6 space-y-2 relative overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-1">
            <span className="text-[10px] text-[#2B2305]/85 uppercase font-bold tracking-wider">Registered Users</span>
            <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-white/75 text-[#2B2305]">
              Active Logins
            </span>
          </div>
          <div className="text-3xl sm:text-4xl lg:text-5xl font-light tracking-tight text-[#2B2305] font-mono tabular-metrics">
            {students.length}
          </div>
          <div className="text-[11px] text-[#2B2305]/80 font-medium pt-0.5">
            {students.length} Students &bull; {facultyMembers.length} Faculty
          </div>
        </div>

        {/* Metric 3: Conducted Classes (Powdery Sky #A7C7EA) */}
        <div className="bento-card-sky p-4 sm:p-6 space-y-2 relative overflow-hidden tabular-metrics">
          <div className="flex flex-wrap items-center justify-between gap-1">
            <span className="text-[10px] text-[#13263A]/85 uppercase font-bold tracking-wider">Conducted Classes</span>
            <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-white/75 text-[#13263A]">
              {totalSessions} Recorded
            </span>
          </div>
          <div className="text-3xl sm:text-4xl lg:text-5xl font-light tracking-tight text-[#13263A] font-mono">
            {telemetryStats?.verified_sessions_count ?? totalSessions}
          </div>
          <div className="text-[11px] text-[#13263A]/80 font-medium pt-0.5">
            {students.filter((s) => s.biometricEnrolled).length} Face Profiles Enrolled
          </div>
        </div>

        {/* Metric 4: Overall VTU Compliance (Blossom Pink #F4B8DA) */}
        <div className="bento-card-rose p-4 sm:p-6 space-y-2 relative overflow-hidden tabular-metrics">
          <div className="flex flex-wrap items-center justify-between gap-1">
            <span className="text-[10px] text-[#3E172E]/85 uppercase font-bold tracking-wider">85% VTU Rule</span>
            <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-white/75 text-[#3E172E]">
              {telemetryStats ? `${telemetryStats.compliant_count}/${telemetryStats.cohort_enrolled} Eligible` : "Computing..."}
            </span>
          </div>
          <div className="text-3xl sm:text-4xl lg:text-5xl font-light tracking-tight text-[#3E172E] font-mono">
            {telemetryStats ? `${telemetryStats.overall_attendance_pct}%` : `${liveCompliancePct}%`}
          </div>
          <div className="text-[11px] text-[#3E172E]/80 font-medium pt-0.5">
            {telemetryStats
              ? `${telemetryStats.condonation_count} Condonation • ${telemetryStats.shortage_count} Shortage`
              : `Live compliance: ${liveCompliancePct}%`}
          </div>
        </div>
      </div>

      {/* Segmented Admin Module Pill Tabs (Mobile Horizontal Scroll + Obsidian Active Pill) */}
      <div className="flex items-center space-x-2 overflow-x-auto pb-2 scrollbar-none -mx-1 px-1">
        <button
          onClick={() => setActiveTab("QUARANTINE")}
          className={`flex items-center space-x-2 px-4 sm:px-5 py-2.5 min-h-[42px] rounded-full text-xs font-bold transition-all shrink-0 cursor-pointer ${
            activeTab === "QUARANTINE"
              ? "bg-[#141416] text-white shadow-sm"
              : "bg-white text-[#6E685F] border border-[#EAE2D3] hover:text-[#141416]"
          }`}
        >
          <AlertTriangle className="w-3.5 h-3.5 text-[#F3D66B]" />
          <span>Pending Reviews ({pendingConflicts.length + pendingProposals.length})</span>
        </button>

        <button
          onClick={() => setActiveTab("STUDENTS")}
          className={`flex items-center space-x-2 px-4 sm:px-5 py-2.5 min-h-[42px] rounded-full text-xs font-bold transition-all shrink-0 cursor-pointer ${
            activeTab === "STUDENTS"
              ? "bg-[#141416] text-white shadow-sm"
              : "bg-white text-[#6E685F] border border-[#EAE2D3] hover:text-[#141416]"
          }`}
        >
          <GraduationCap className="w-3.5 h-3.5" />
          <span>
            Students ({students.filter((s) => s.biometricEnrolled).length}/{students.length})
          </span>
        </button>

        <button
          onClick={() => setActiveTab("FACULTY")}
          className={`flex items-center space-x-2 px-4 sm:px-5 py-2.5 min-h-[42px] rounded-full text-xs font-bold transition-all shrink-0 cursor-pointer ${
            activeTab === "FACULTY"
              ? "bg-[#141416] text-white shadow-sm"
              : "bg-white text-[#6E685F] border border-[#EAE2D3] hover:text-[#141416]"
          }`}
        >
          <Users className="w-3.5 h-3.5" />
          <span>Faculty ({facultyMembers.length})</span>
        </button>

        <button
          onClick={() => setActiveTab("CURRICULUM")}
          className={`flex items-center space-x-2 px-4 sm:px-5 py-2.5 min-h-[42px] rounded-full text-xs font-bold transition-all shrink-0 cursor-pointer ${
            activeTab === "CURRICULUM"
              ? "bg-[#141416] text-white shadow-sm"
              : "bg-white text-[#6E685F] border border-[#EAE2D3] hover:text-[#141416]"
          }`}
        >
          <BookOpen className="w-3.5 h-3.5" />
          <span>Subjects ({courseOfferings.length})</span>
        </button>

        <button
          onClick={() => setActiveTab("TIMETABLE")}
          className={`flex items-center space-x-2 px-4 sm:px-5 py-2.5 min-h-[42px] rounded-full text-xs font-bold transition-all shrink-0 cursor-pointer ${
            activeTab === "TIMETABLE"
              ? "bg-[#141416] text-white shadow-sm"
              : "bg-white text-[#6E685F] border border-[#EAE2D3] hover:text-[#141416]"
          }`}
        >
          <Calendar className="w-3.5 h-3.5" />
          <span>Timetable ({timetableSlots.length})</span>
        </button>

        <button
          onClick={() => setActiveTab("CLASSES")}
          className={`flex items-center space-x-2 px-4 sm:px-5 py-2.5 min-h-[42px] rounded-full text-xs font-bold transition-all shrink-0 cursor-pointer ${
            activeTab === "CLASSES"
              ? "bg-[#141416] text-white shadow-sm"
              : "bg-white text-[#6E685F] border border-[#EAE2D3] hover:text-[#141416]"
          }`}
        >
          <Clock className="w-3.5 h-3.5" />
          <span>Classes &amp; Kiosk ({lectureSessions.length})</span>
        </button>

        <button
          onClick={() => setActiveTab("DEVICES")}
          className={`flex items-center space-x-2 px-4 sm:px-5 py-2.5 min-h-[42px] rounded-full text-xs font-bold transition-all shrink-0 cursor-pointer ${
            activeTab === "DEVICES"
              ? "bg-[#141416] text-white shadow-sm"
              : "bg-white text-[#6E685F] border border-[#EAE2D3] hover:text-[#141416]"
          }`}
        >
          <Cpu className="w-3.5 h-3.5" />
          <span>Kiosk Devices ({devices.length})</span>
        </button>

        <button
          onClick={() => setActiveTab("AUDIT")}
          className={`flex items-center space-x-2 px-4 sm:px-5 py-2.5 min-h-[42px] rounded-full text-xs font-bold transition-all shrink-0 cursor-pointer ${
            activeTab === "AUDIT"
              ? "bg-[#141416] text-white shadow-sm"
              : "bg-white text-[#6E685F] border border-[#EAE2D3] hover:text-[#141416]"
          }`}
        >
          <History className="w-3.5 h-3.5" />
          <span>Activity Logs</span>
        </button>

        <button
          onClick={() => setActiveTab("INTEGRATIONS")}
          className={`flex items-center space-x-2 px-4 sm:px-5 py-2.5 min-h-[42px] rounded-full text-xs font-bold transition-all shrink-0 cursor-pointer ${
            activeTab === "INTEGRATIONS"
              ? "bg-[#141416] text-white shadow-sm"
              : "bg-white text-[#6E685F] border border-[#EAE2D3] hover:text-[#141416]"
          }`}
        >
          <Sparkles className="w-3.5 h-3.5 text-[#F4B8DA]" />
          <span>AI Agent &amp; Integrations</span>
        </button>
      </div>

      {/* ========================================================================= */}
      {/* TAB 1: QUARANTINE & CORRECTION PROPOSALS                                  */}
      {/* ========================================================================= */}
      {activeTab === "QUARANTINE" && (
        <div className="space-y-8">
          {/* Conflict Quarantine Reconciliation Section (High-Contrast Focus Card matching Image 2/3) */}
          <div className="bg-[#141416] text-white border border-white/10 rounded-[32px] p-6 sm:p-8 space-y-6 shadow-xl relative overflow-hidden">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-white/10 pb-5">
              <div>
                <h2 className="text-xl font-bold text-white flex items-center space-x-2.5 tracking-tight">
                  <AlertTriangle className="w-5 h-5 text-[#FFC837]" />
                  <span>Non-Destructive Conflict Quarantine Queue (CONFLICT_REVIEW)</span>
                </h2>
                <p className="text-xs text-white/60 mt-1 max-w-3xl leading-relaxed">
                  Events where offline classroom kiosk synchronization collided with existing cloud entries. Zero
                  last-write-wins: records are quarantined immutably pending administrative decision.
                </p>
              </div>
              <span className="px-3.5 py-1.5 rounded-full text-xs font-bold bg-[#FFC837]/20 text-[#FFC837] border border-[#FFC837]/40 shrink-0 self-start sm:self-auto">
                {pendingConflicts.length} Pending Actions
              </span>
            </div>

            {isLoading ? (
              <div className="p-12 text-center text-white/60 flex flex-col items-center justify-center space-y-3">
                <Loader2 className="w-7 h-7 animate-spin text-[#FFC837]" />
                <p className="text-xs font-medium">Loading quarantined conflicts from Supabase...</p>
              </div>
            ) : operationalConflicts.length === 0 ? (
              <div className="text-center py-10 text-white/40 text-xs font-medium bg-white/[0.02] border border-white/5 rounded-2xl">
                No active operational attendance conflicts currently recorded. System is in perfect consensus.
              </div>
            ) : (
              <div className="space-y-4">
                {operationalConflicts.map((item) => {
                  const isPending = item.status === "PENDING_HUMAN_REVIEW";

                  return (
                    <div
                      key={item.id}
                      className="bg-white/[0.04] border border-white/10 rounded-2xl p-5 space-y-4 text-xs backdrop-blur-sm"
                    >
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-white/10 pb-3">
                        <div className="flex flex-wrap items-center gap-3">
                          <span className="font-mono font-bold text-sm text-[#FFC837]">{item.studentUsn}</span>
                          <span className="text-white font-bold">{item.studentName}</span>
                          <span className="text-white/40 font-mono text-[11px]">
                            ({item.subjectCode} - {item.subjectName})
                          </span>
                        </div>
                        <span
                          className={`px-3 py-1 rounded-full text-[10px] font-bold uppercase tracking-wider ${
                            isPending
                              ? "bg-[#FFC837]/20 text-[#FFC837] border border-[#FFC837]/30 animate-pulse"
                              : "bg-emerald-500/20 text-emerald-400 border border-emerald-500/30"
                          }`}
                        >
                          {item.status.replace(/_/g, " ")}
                        </span>
                      </div>

                      {/* Conflict Comparison Matrix */}
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div className="p-3.5 rounded-xl bg-black/40 border border-white/10 space-y-1">
                          <div className="text-[10px] uppercase font-bold text-white/50">Cloud State (Pre-Sync)</div>
                          <div className="text-sm font-bold text-rose-400">Status: {item.existingStatus}</div>
                          <div className="text-[11px] text-white/40 font-mono">Record ID: {item.existingRecordId || "N/A"}</div>
                        </div>

                        <div className="p-3.5 rounded-xl bg-black/40 border border-white/10 space-y-1">
                          <div className="text-[10px] uppercase font-bold text-white/50">Incoming Edge Kiosk Event</div>
                          <div className="text-sm font-bold text-emerald-400">
                            Status: {item.incomingStatus} (Biometric Match)
                          </div>
                          <div className="text-[11px] text-white/40 font-mono">Event ID: {item.incomingEventId}</div>
                        </div>
                      </div>

                      <div className="p-3 rounded-xl bg-black/30 border border-white/5 text-white/80 text-[11px]">
                        <strong className="text-white">Collision Reason:</strong> {item.conflictReason}
                      </div>

                      {isPending && (
                        <div className="pt-2 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 border-t border-white/10">
                          <input
                            type="text"
                            placeholder="Reconciliation rationale for audit log..."
                            value={resolutionNotes[item.id] || ""}
                            onChange={(e) =>
                              setResolutionNotes({ ...resolutionNotes, [item.id]: e.target.value })
                            }
                            className="bg-black/50 border border-white/10 rounded-xl px-3.5 py-2 text-xs text-white placeholder-white/40 focus:outline-none focus:border-[#FFC837]"
                          />
                          <div className="flex items-center space-x-2 shrink-0">
                            <button
                              onClick={() => handleResolveConflict(item, "RESOLVED_KEPT_EXISTING")}
                              disabled={isProcessing === item.id}
                              className="px-4 py-2 rounded-full text-xs font-bold bg-white/10 hover:bg-white/20 text-white transition-all disabled:opacity-50"
                            >
                              Retain Cloud State
                            </button>
                            <button
                              onClick={() => handleResolveConflict(item, "RESOLVED_ACCEPTED_EDGE")}
                              disabled={isProcessing === item.id}
                              className="px-4 py-2 rounded-full text-xs font-bold bg-[#FFC837] hover:bg-[#FFB703] text-black transition-all disabled:opacity-50 flex items-center space-x-1.5"
                            >
                              {isProcessing === item.id && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                              <span>Accept Edge Biometric</span>
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Faculty Attendance Correction Proposals Review */}
          <div className="bg-white border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 space-y-6 shadow-xs">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#EAE5DC] pb-4">
              <div>
                <h2 className="text-xl font-bold text-[#1C1917] flex items-center space-x-2.5 tracking-tight">
                  <FileCheck2 className="w-5 h-5 text-[#224A16]" />
                  <span>Faculty Correction Proposals Awaiting Administrative Authorization</span>
                </h2>
                <p className="text-xs text-[#736E65] mt-1 leading-relaxed">
                  Authorized via PostgreSQL stored procedure <code className="font-mono bg-[#F3EFE7] px-1 py-0.5 rounded text-[#1C1917]">approve_attendance_correction_proposal</code>.
                </p>
              </div>
              <span className="px-3.5 py-1.5 rounded-full text-xs font-bold bg-[#EFF7EB] text-[#224A16] border border-[#D5EBCB]">
                {pendingProposals.length} Pending Approval
              </span>
            </div>

            {operationalProposals.length === 0 ? (
              <div className="py-8 text-center text-xs text-[#736E65] bg-[#FAF8F5] rounded-2xl border border-[#EAE5DC]">
                No operational faculty correction proposals submitted.
              </div>
            ) : (
              <div className="space-y-4">
                {operationalProposals.map((prop) => {
                  const isPending = prop.status === "PENDING";

                  return (
                    <div
                      key={prop.id}
                      className="bg-[#FAF8F5] border border-[#EAE5DC] rounded-2xl p-5 space-y-3.5 text-xs"
                    >
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-[#EAE5DC] pb-2.5">
                        <div className="flex flex-wrap items-center gap-3">
                          <span className="font-bold text-sm text-[#1C1917]">{prop.studentName}</span>
                          <span className="font-mono font-bold text-xs px-2 py-0.5 bg-white rounded-full border border-[#EAE5DC] text-[#1C1917]">
                            {prop.studentUsn}
                          </span>
                          <span className="text-[#736E65]">
                            Instructor: <strong>{prop.facultyName}</strong> ({prop.subjectCode})
                          </span>
                        </div>
                        <span
                          className={`px-3 py-1 rounded-full text-[10px] font-bold uppercase tracking-wider ${
                            isPending
                              ? "bg-[#FEF8E8] text-[#694E0B] border border-[#F6E7B0]"
                              : prop.status === "APPROVED"
                              ? "bg-[#EFF7EB] text-[#224A16] border border-[#D5EBCB]"
                              : "bg-[#FDF0F4] text-[#7A1F45] border border-[#F8D0DE]"
                          }`}
                        >
                          {prop.status}
                        </span>
                      </div>

                      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                        <div className="p-3 rounded-xl bg-white border border-[#EAE5DC]">
                          <span className="text-[10px] text-[#736E65] uppercase font-bold block">Status Transition</span>
                          <span className="font-mono font-bold text-xs text-[#1C1917]">
                            {prop.currentStatus} &rarr; {prop.proposedStatus}
                          </span>
                        </div>
                        <div className="md:col-span-2 p-3 rounded-xl bg-white border border-[#EAE5DC]">
                          <span className="text-[10px] text-[#736E65] uppercase font-bold block">Faculty Rationale</span>
                          <span className="text-xs text-[#1C1917] font-medium">{prop.reason}</span>
                        </div>
                      </div>

                      {isPending && (
                        <div className="pt-2 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 border-t border-[#EAE5DC]">
                          <input
                            type="text"
                            placeholder="Registrar authorization notes..."
                            value={resolutionNotes[prop.id] || ""}
                            onChange={(e) =>
                              setResolutionNotes({ ...resolutionNotes, [prop.id]: e.target.value })
                            }
                            className="bg-white border border-[#EAE5DC] rounded-xl px-3.5 py-2 text-xs text-[#1C1917] focus:outline-none focus:ring-2 focus:ring-[#18181B]"
                          />
                          <div className="flex items-center space-x-2 shrink-0">
                            <button
                              onClick={() => handleRejectProposal(prop)}
                              disabled={isProcessing === prop.id}
                              className="px-4 py-2 rounded-full text-xs font-bold bg-[#FDF0F4] text-[#7A1F45] border border-[#F8D0DE] hover:bg-[#F8D0DE]"
                            >
                              Reject
                            </button>
                            <button
                              onClick={() => handleApproveProposal(prop)}
                              disabled={isProcessing === prop.id}
                              className="px-4 py-2 rounded-full text-xs font-bold bg-[#18181B] text-white hover:bg-[#27272A] flex items-center space-x-1.5"
                            >
                              {isProcessing === prop.id && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                              <span>Authorize Stored Procedure</span>
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Test Fixture Operational Isolation & Historical Audit Card */}
          {(fixtureConflicts.length > 0 || fixtureProposals.length > 0) && (
            <div className="bg-[#FAF8F5] border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#EAE5DC] pb-4">
                <div>
                  <h3 className="text-lg font-bold text-[#1C1917] tracking-tight flex items-center space-x-2">
                    <ShieldCheck className="w-5 h-5 text-[#8A857A]" />
                    <span>Test Fixture & Inactive Disputes (Audit Archive)</span>
                  </h3>
                  <p className="text-xs text-[#736E65] mt-1 max-w-2xl">
                    Historical conflicts and proposals belonging to synthetic test fixtures (e.g. 1MS21CS001). Excluded from live operational queues while preserving immutable academic history.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="px-3 py-1 rounded-full text-xs font-bold bg-white text-[#44403C] border border-[#EAE5DC]">
                    {fixtureConflicts.length} Fixture Conflicts
                  </span>
                  <span className="px-3 py-1 rounded-full text-xs font-bold bg-white text-[#44403C] border border-[#EAE5DC]">
                    {fixtureProposals.length} Fixture Proposals
                  </span>
                </div>
              </div>

              <div className="space-y-3">
                {fixtureConflicts.slice(0, 3).map((fc) => (
                  <div key={fc.id} className="bg-white p-3.5 rounded-xl border border-[#EAE5DC] flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
                    <div className="flex items-center space-x-2 font-mono">
                      <span className="px-2 py-0.5 bg-[#FAF8F5] text-[#8A857A] rounded text-[11px] font-bold">[FIXTURE ARCHIVE]</span>
                      <span className="font-bold text-[#1C1917]">{fc.studentUsn}</span>
                      <span className="text-[#736E65]">({fc.subjectCode})</span>
                    </div>
                    <span className="text-[11px] font-mono text-[#8A857A]">{fc.conflictReason}</span>
                  </div>
                ))}
                {fixtureConflicts.length > 3 && (
                  <p className="text-[11px] text-[#8A857A] italic text-center pt-1">
                    + {fixtureConflicts.length - 3} more fixture conflicts safely archived and preserved in audit ledger.
                  </p>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 2: STUDENTS & FACE PROFILES                                           */}
      {/* ========================================================================= */}
      {activeTab === "STUDENTS" && (
        <div className="bg-white border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 space-y-6 shadow-xs">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#EAE5DC] pb-4">
            <div>
              <h2 className="text-xl font-bold text-[#1C1917] flex items-center space-x-2">
                <GraduationCap className="w-5 h-5 text-[#18181B]" />
                <span>Students &amp; Face Profiles</span>
              </h2>
              <p className="text-xs text-[#736E65] mt-0.5">
                Add students, edit names or emails, enroll face profiles, or remove accounts
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-[#736E65] absolute left-3.5 top-3 pointer-events-none" />
                <input
                  type="text"
                  placeholder="Search USN, name, or email..."
                  value={studentSearch}
                  onChange={(e) => setStudentSearch(e.target.value)}
                  className="pl-9 pr-3.5 py-2 rounded-full border border-[#EAE5DC] bg-[#FAF8F5] text-xs text-[#1C1917] focus:outline-none focus:ring-2 focus:ring-[#18181B]"
                />
              </div>
              <button
                onClick={() => {
                  setTargetEnrollStudent(null);
                  setEnrollModalOpen(true);
                }}
                className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-full text-xs font-bold bg-[#FFC837] hover:bg-[#FFB703] text-black shadow-xs self-start sm:self-auto transition-transform active:scale-95"
              >
                <Camera className="w-4 h-4 text-black" />
                <span>Enroll Face</span>
              </button>
              <button
                onClick={() => {
                  setEditingStudent(null);
                  setStudentModalOpen(true);
                }}
                className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-full text-xs font-bold bg-[#18181B] hover:bg-[#27272A] text-white shadow-xs self-start sm:self-auto"
              >
                <PlusCircle className="w-4 h-4 text-[#FFC837]" />
                <span>Add Student</span>
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#FAF8F5] text-[#736E65] uppercase text-[10px] tracking-wider border-b border-[#EAE5DC]">
                <tr>
                  <th className="py-3 px-4 font-bold">USN</th>
                  <th className="py-3 px-4 font-bold">Student Name</th>
                  <th className="py-3 px-4 font-bold">Email Address</th>
                  <th className="py-3 px-4 font-bold">Department</th>
                  <th className="py-3 px-4 font-bold">Semester</th>
                  <th className="py-3 px-4 font-bold">Face &amp; Login Status</th>
                  <th className="py-3 px-4 font-bold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F3EFE7]">
                {filteredStudents.map((stu) => {
                  const isEnrolled = stu.biometricEnrolled;
                  const poses = stu.enrolledPosesCount || 8;
                  const isGowrav = stu.usn === "4MN24CI014";
                  return (
                    <tr key={stu.studentId} className="hover:bg-[#FAF8F5]/80 transition-colors">
                      <td className="py-3 px-4 font-mono font-bold text-[#1C1917]">{stu.usn}</td>
                      <td className="py-3 px-4 font-bold text-[#1C1917]">{stu.fullName}</td>
                      <td className="py-3 px-4 text-[#736E65] font-mono">{stu.email}</td>
                      <td className="py-3 px-4 font-medium text-[#1C1917]">{stu.departmentCode}</td>
                      <td className="py-3 px-4 font-mono text-[#736E65]">Sem {stu.semester}</td>
                      <td className="py-3 px-4">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {isEnrolled ? (
                            <span className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-[#EFF7EB] text-[#224A16] border border-[#D5EBCB]">
                              <Fingerprint className="w-3 h-3" />
                              <span>Enrolled ({poses} Poses)</span>
                            </span>
                          ) : (
                            <span className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-[#FEF8E8] text-[#694E0B] border border-[#F6E7B0]">
                              <span>Not Enrolled</span>
                            </span>
                          )}
                          {stu.loginActive === false && (
                            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#FDF0F4] text-[#7A1F45] border border-[#F8D0DE]">
                              Login Disabled
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="py-3 px-4 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            onClick={() => {
                              setEditingStudent(stu);
                              setStudentModalOpen(true);
                            }}
                            title="Edit student details & email"
                            className="px-2.5 py-1 rounded-lg text-[11px] font-bold bg-white hover:bg-[#FAF8F5] text-[#1C1917] border border-[#EAE5DC] transition-colors inline-flex items-center gap-1"
                          >
                            <Pencil className="w-3 h-3" />
                            <span>Edit</span>
                          </button>
                          <button
                            onClick={() => {
                              setTargetEnrollStudent({
                                usn: stu.usn,
                                name: stu.fullName,
                                email: stu.email,
                                department: stu.departmentCode,
                                section: "5A",
                                semester: stu.semester,
                                biometric_enrolled: isEnrolled,
                                enrolled_poses_count: poses,
                                is_gowrav: isGowrav,
                              });
                              setEnrollModalOpen(true);
                            }}
                            className="px-2.5 py-1 rounded-lg text-[11px] font-bold bg-[#F3EFE7] hover:bg-[#EAE5DC] text-[#1C1917] border border-[#EAE5DC] transition-colors inline-flex items-center gap-1"
                          >
                            <Camera className="w-3 h-3" />
                            <span>{isEnrolled ? "Face" : "Capture"}</span>
                          </button>
                          <button
                            onClick={() => setRemoveTarget({ kind: "student", item: stu })}
                            title="Remove student"
                            className="px-2 py-1 rounded-lg text-[11px] font-bold bg-[#FDF0F4] hover:bg-[#F8D0DE] text-[#7A1F45] border border-[#F8D0DE] transition-colors inline-flex items-center"
                          >
                            <Trash2 className="w-3 h-3" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 3: FACULTY                                                            */}
      {/* ========================================================================= */}
      {activeTab === "FACULTY" && (
        <div className="bg-white border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 space-y-6 shadow-xs">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#EAE5DC] pb-4">
            <div>
              <h2 className="text-xl font-bold text-[#1C1917] flex items-center space-x-2">
                <Users className="w-5 h-5 text-[#18181B]" />
                <span>Faculty Members</span>
              </h2>
              <p className="text-xs text-[#736E65] mt-0.5">Add faculty, update emails or designations, or remove members safely</p>
            </div>
            <button
              onClick={() => {
                setEditingFaculty(null);
                setFacultyModalOpen(true);
              }}
              className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-full text-xs font-bold bg-[#18181B] hover:bg-[#27272A] text-white shadow-xs self-start sm:self-auto"
            >
              <PlusCircle className="w-4 h-4 text-[#FFC837]" />
              <span>Add Faculty</span>
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#FAF8F5] text-[#736E65] uppercase text-[10px] tracking-wider border-b border-[#EAE5DC]">
                <tr>
                  <th className="py-3 px-4 font-bold">Employee Code</th>
                  <th className="py-3 px-4 font-bold">Faculty Name</th>
                  <th className="py-3 px-4 font-bold">Email</th>
                  <th className="py-3 px-4 font-bold">Department</th>
                  <th className="py-3 px-4 font-bold">Designation</th>
                  <th className="py-3 px-4 font-bold">Status</th>
                  <th className="py-3 px-4 font-bold">Google Workspace</th>
                  <th className="py-3 px-4 font-bold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F3EFE7]">
                {facultyMembers.map((fac) => (
                  <tr key={fac.facultyId} className="hover:bg-[#FAF8F5]/80 transition-colors">
                    <td className="py-3 px-4 font-mono font-bold text-[#1C1917]">{fac.employeeCode}</td>
                    <td className="py-3 px-4 font-bold text-[#1C1917]">{fac.fullName}</td>
                    <td className="py-3 px-4 text-[#736E65] font-mono">{fac.email}</td>
                    <td className="py-3 px-4 font-medium text-[#1C1917]">{fac.departmentCode}</td>
                    <td className="py-3 px-4 text-[#736E65]">{fac.designation}</td>
                    <td className="py-3 px-4">
                      {fac.loginActive !== false ? (
                        <span className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-[#EFF7EB] text-[#224A16] border border-[#D5EBCB]">
                          Login Active
                        </span>
                      ) : (
                        <span className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-[#FEF8E8] text-[#694E0B] border border-[#F6E7B0]">
                          Login Disabled
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <div className="inline-flex items-center gap-2">
                        {fac.googleWorkspaceEmail ? (
                          <span
                            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-[#EFF7EB] text-[#224A16] border border-[#D5EBCB]"
                            title={`Connected: ${fac.googleWorkspaceEmail}`}
                          >
                            <span className="w-1.5 h-1.5 rounded-full bg-emerald-600" />
                            Connected
                          </span>
                        ) : (
                          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#FAF8F5] text-[#736E65] border border-[#EAE5DC]">
                            Central Dept
                          </span>
                        )}
                        <button
                          type="button"
                          onClick={() => void connectGoogleWorkspaceOAuth("/admin", fac.email)}
                          title={
                            fac.googleWorkspaceEmail
                              ? `Reconnect Google Workspace (${fac.googleWorkspaceEmail})`
                              : `Connect ${fac.fullName}'s Google Workspace (${fac.email})`
                          }
                          className="px-2.5 py-1 rounded-lg text-[11px] font-bold bg-white hover:bg-[#FAF8F5] text-[#1C1917] border border-[#EAE5DC] transition-colors inline-flex items-center gap-1.5 cursor-pointer"
                        >
                          <svg className="w-3 h-3 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
                            <path fill="#4285F4" d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z" />
                            <path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z" />
                            <path fill="#FBBC05" d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z" />
                            <path fill="#EA4335" d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z" />
                          </svg>
                          <span>{fac.googleWorkspaceEmail ? "Reconnect" : "Connect Google"}</span>
                        </button>
                      </div>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => {
                            setEditingFaculty(fac);
                            setFacultyModalOpen(true);
                          }}
                          title="Edit faculty details & email"
                          className="px-2.5 py-1 rounded-lg text-[11px] font-bold bg-white hover:bg-[#FAF8F5] text-[#1C1917] border border-[#EAE5DC] transition-colors inline-flex items-center gap-1"
                        >
                          <Pencil className="w-3 h-3" />
                          <span>Edit</span>
                        </button>
                        <button
                          onClick={() => setRemoveTarget({ kind: "faculty", item: fac })}
                          title="Remove faculty member"
                          className="px-2 py-1 rounded-lg text-[11px] font-bold bg-[#FDF0F4] hover:bg-[#F8D0DE] text-[#7A1F45] border border-[#F8D0DE] transition-colors inline-flex items-center"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 4: SUBJECTS & FACULTY ASSIGNMENT                                      */}
      {/* ========================================================================= */}
      {activeTab === "CURRICULUM" && (
        <div className="grid grid-cols-1 gap-8">
          <div className="bg-white border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 space-y-4 shadow-xs">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#EAE5DC] pb-3">
              <div>
                <h3 className="font-bold text-base text-[#1C1917]">Subjects &amp; Faculty Assignment</h3>
                <p className="text-[11px] text-[#736E65] mt-0.5">Add subjects, edit assigned teachers or credits, or remove inactive courses</p>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs font-mono font-bold text-[#736E65]">{courseOfferings.length} Subjects</span>
                <button
                  onClick={() => {
                    setEditingSubject(null);
                    setSubjectModalOpen(true);
                  }}
                  className="inline-flex items-center space-x-2 px-5 py-2 rounded-full text-xs font-bold bg-[#18181B] hover:bg-[#27272A] text-white shadow-xs"
                >
                  <PlusCircle className="w-4 h-4 text-[#FFC837]" />
                  <span>Add Subject</span>
                </button>
              </div>
            </div>
            <div className="space-y-3">
              {courseOfferings.map((co) => (
                <div key={co.offeringId} className="p-4 rounded-2xl bg-[#FAF8F5] border border-[#EAE5DC] flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
                  <div>
                    <div className="font-bold text-[#1C1917] flex flex-wrap items-center gap-2">
                      <span className="font-mono bg-white px-2 py-0.5 rounded border border-[#EAE5DC]">{co.subjectCode}</span>
                      <span>{co.subjectName}</span>
                    </div>
                    <div className="text-[11px] text-[#736E65] mt-1.5">
                      Section {co.sectionName} (Semester {co.semester}) &bull; Faculty: {co.facultyName} &bull; Credits: {co.credits} &bull; Min Attendance: {co.minAttendance}% &bull; Dept: {co.departmentCode}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 self-start sm:self-center shrink-0">
                    <button
                      onClick={() => {
                        setEditingSubject(co);
                        setSubjectModalOpen(true);
                      }}
                      className="px-3 py-1.5 rounded-lg text-[11px] font-bold bg-white hover:bg-[#F3EFE7] text-[#1C1917] border border-[#EAE5DC] transition-colors inline-flex items-center gap-1"
                    >
                      <Pencil className="w-3 h-3" />
                      <span>Edit</span>
                    </button>
                    <button
                      onClick={() => setRemoveTarget({ kind: "subject", item: co })}
                      className="px-3 py-1.5 rounded-lg text-[11px] font-bold bg-[#FDF0F4] hover:bg-[#F8D0DE] text-[#7A1F45] border border-[#F8D0DE] transition-colors inline-flex items-center gap-1"
                    >
                      <Trash2 className="w-3 h-3" />
                      <span>Remove</span>
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 5: CLASS TIMETABLE                                                    */}
      {/* ========================================================================= */}
      {activeTab === "TIMETABLE" && (
        <div className="bg-white border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 space-y-6 shadow-xs">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#EAE5DC] pb-4">
            <div>
              <h2 className="text-xl font-bold text-[#1C1917] flex items-center space-x-2">
                <Calendar className="w-5 h-5 text-[#18181B]" />
                <span>Class Timetable</span>
              </h2>
              <p className="text-xs text-[#736E65] mt-0.5">Manage weekly classroom schedules and lecture time slots</p>
            </div>
            <button
              onClick={() => {
                setEditingSlot(null);
                setTimetableModalOpen(true);
              }}
              className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-full text-xs font-bold bg-[#18181B] hover:bg-[#27272A] text-white shadow-xs self-start sm:self-auto"
            >
              <PlusCircle className="w-4 h-4 text-[#FFC837]" />
              <span>Add Time Slot</span>
            </button>
          </div>

          {timetableSlots.length === 0 ? (
            <div className="p-8 text-center rounded-2xl bg-[#FAF8F5] border border-dashed border-[#EAE5DC] text-xs text-[#736E65] space-y-1">
              <Calendar className="w-8 h-8 text-[#736E65]/50 mx-auto mb-2" />
              <p className="font-bold text-[#1C1917]">No active timetable slots configured</p>
              <p>Click &ldquo;Add Time Slot&rdquo; above to schedule recurring lectures.</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {timetableSlots.map((slot) => {
                const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
                const dayLabel = days[(slot.dayOfWeek - 1) % 7] || "Day";

                return (
                  <div key={slot.slotId} className="p-5 rounded-2xl bg-[#FAF8F5] border border-[#EAE5DC] space-y-2.5 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-bold px-2.5 py-0.5 rounded-full bg-white border border-[#EAE5DC] text-[#1C1917]">
                        {dayLabel} &bull; {slot.startTime} - {slot.endTime}
                      </span>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#EBF3FC] text-[#1C3E6B]">
                        {slot.classroom}
                      </span>
                    </div>
                    <div className="font-bold text-sm text-[#1C1917]">{slot.subjectName}</div>
                    <div className="flex items-center justify-between pt-1">
                      <span className="text-[11px] font-mono text-[#736E65]">{slot.subjectCode}</span>
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => {
                            setEditingSlot(slot);
                            setTimetableModalOpen(true);
                          }}
                          className="px-2.5 py-1 rounded-lg text-[10px] font-bold bg-white hover:bg-[#F3EFE7] text-[#1C1917] border border-[#EAE5DC]"
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => setRemoveTarget({ kind: "slot", item: slot })}
                          className="px-2 py-1 rounded-lg text-[10px] font-bold bg-[#FDF0F4] hover:bg-[#F8D0DE] text-[#7A1F45] border border-[#F8D0DE]"
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 5B: DATED CLASSES, SUBSTITUTIONS & LIVE KIOSK CONTROL                 */}
      {/* ========================================================================= */}
      {activeTab === "CLASSES" && (
        <div className="space-y-6">
          {/* Live Kiosk Status & Instant Switch Banner */}
          <div className="bg-white border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 shadow-xs space-y-4">
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center space-x-2">
                  <Radio className={`w-4 h-4 ${kioskState?.isStandby ? "text-amber-500" : "text-emerald-600 animate-pulse"}`} />
                  <span className="text-[11px] font-bold uppercase tracking-wider text-[#736E65]">
                    Classroom Biometric Kiosk Live State ({kioskState?.mode || "AUTO"})
                  </span>
                </div>
                <h3 className="text-lg font-bold text-[#1C1917]">
                  {kioskState?.isStandby || !kioskState?.activeSubjectCode
                    ? "Standby Mode — No Active Class Scheduled (Face Preview Only)"
                    : `${kioskState.activeSubjectCode} — ${kioskState.activeSubjectName} (${kioskState.facultyName})`}
                </h3>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={kioskState?.selectedCode || "AUTO"}
                  disabled={isSwitchingKiosk}
                  onChange={async (e) => {
                    const code = e.target.value;
                    setIsSwitchingKiosk(true);
                    await fetch("/api/v1/kiosk/subject", {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({ subject_code: code }),
                    }).catch(() => {});
                    await loadAdminData();
                    setIsSwitchingKiosk(false);
                  }}
                  className="px-4 py-2 rounded-full bg-[#FAF8F5] border border-[#EAE5DC] text-xs font-bold text-[#1C1917]"
                >
                  <option value="AUTO">Auto (Live Schedule)</option>
                  <option value="STANDBY">Standby (Preview Only)</option>
                  {courseOfferings.map((o) => (
                    <option key={o.offeringId} value={o.subjectCode}>
                      Lock: {o.subjectCode} — {o.subjectName}
                    </option>
                  ))}
                </select>
                <button
                  onClick={async () => {
                    setIsSwitchingKiosk(true);
                    await fetch("/api/v1/kiosk/refresh", { method: "POST" }).catch(() => {});
                    await loadAdminData();
                    setIsSwitchingKiosk(false);
                  }}
                  disabled={isSwitchingKiosk}
                  className="inline-flex items-center space-x-1.5 px-4 py-2 rounded-full text-xs font-bold bg-[#FAF8F5] hover:bg-[#F1ECE2] text-[#1C1917] border border-[#EAE5DC]"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${isSwitchingKiosk ? "animate-spin" : ""}`} />
                  <span>Sync</span>
                </button>
              </div>
            </div>
          </div>

          {/* Dated Classes / Weekend & Extra Sessions List */}
          <div className="bg-white border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 space-y-6 shadow-xs">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#EAE5DC] pb-4">
              <div>
                <h2 className="text-xl font-bold text-[#1C1917] flex items-center space-x-2">
                  <Clock className="w-5 h-5 text-[#18181B]" />
                  <span>Scheduled &amp; Extra Classes</span>
                </h2>
                <p className="text-xs text-[#736E65] mt-0.5">
                  Add weekend/Saturday classes, substitute taking faculty, or switch Kiosk live anytime
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="date"
                  value={classDateFilter}
                  onChange={(e) => setClassDateFilter(e.target.value)}
                  className="px-3.5 py-2 rounded-full bg-[#FAF8F5] border border-[#EAE5DC] text-xs font-semibold text-[#1C1917]"
                  title="Filter by date"
                />
                {classDateFilter && (
                  <button
                    onClick={() => setClassDateFilter("")}
                    className="px-3 py-2 rounded-full text-xs font-bold text-[#736E65] hover:bg-black/5"
                  >
                    Clear
                  </button>
                )}
                <button
                  onClick={() => {
                    setEditingSession(null);
                    setClassModalOpen(true);
                  }}
                  className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-full text-xs font-bold bg-[#18181B] hover:bg-[#27272A] text-white shadow-xs"
                >
                  <PlusCircle className="w-4 h-4 text-[#FFC837]" />
                  <span>Add / Substitute Class</span>
                </button>
              </div>
            </div>

            {lectureSessions.filter((s) => !classDateFilter || s.sessionDate === classDateFilter).length === 0 ? (
              <div className="p-8 text-center rounded-2xl bg-[#FAF8F5] border border-dashed border-[#EAE5DC] text-xs text-[#736E65] space-y-1">
                <Clock className="w-8 h-8 text-[#736E65]/50 mx-auto mb-2" />
                <p className="font-bold text-[#1C1917]">No classes found for this filter</p>
                <p>Click &ldquo;Add / Substitute Class&rdquo; to schedule a weekend, extra, or replacement lecture.</p>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {lectureSessions
                  .filter((s) => !classDateFilter || s.sessionDate === classDateFilter)
                  .map((sess) => {
                    const startHm = new Date(new Date(sess.scheduledStart).getTime() + 5.5 * 3600 * 1000).toISOString().slice(11, 16);
                    const endHm = new Date(new Date(sess.scheduledEnd).getTime() + 5.5 * 3600 * 1000).toISOString().slice(11, 16);
                    return (
                      <div key={sess.sessionId} className="p-5 rounded-2xl bg-[#FAF8F5] border border-[#EAE5DC] space-y-2.5 text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-bold px-2.5 py-0.5 rounded-full bg-white border border-[#EAE5DC] text-[#1C1917]">
                            {sess.sessionDate} &bull; {startHm}–{endHm}
                          </span>
                          <span
                            className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                              sess.status === "IN_PROGRESS"
                                ? "bg-[#EFF7EB] text-[#224A16]"
                                : sess.status === "SCHEDULED"
                                  ? "bg-[#EBF3FC] text-[#1C3E6B]"
                                  : "bg-stone-200/70 text-stone-700"
                            }`}
                          >
                            {sess.status}
                          </span>
                        </div>
                        <div className="font-bold text-sm text-[#1C1917]">
                          {sess.subjectCode} &bull; {sess.subjectName}
                        </div>
                        <div className="text-[11px] text-[#736E65] flex items-center justify-between gap-2">
                          <span>Faculty: <strong className="text-[#1C1917]">{sess.facultyName}</strong></span>
                          {sess.isManual && (
                            <span className="px-2 py-0.5 rounded-full bg-[#FEF8E8] text-[#694E0B] border border-[#F6E7B0] font-bold text-[10px]">
                              EXTRA / CUSTOM
                            </span>
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5 pt-1">
                          <button
                            onClick={async () => {
                              setIsSwitchingKiosk(true);
                              await fetch("/api/v1/kiosk/subject", {
                                method: "POST",
                                headers: { "Content-Type": "application/json" },
                                body: JSON.stringify({
                                  subject_code: sess.subjectCode,
                                  session_id: sess.sessionId,
                                  faculty_name: sess.facultyName,
                                }),
                              }).catch(() => {});
                              await loadAdminData();
                              setIsSwitchingKiosk(false);
                            }}
                            className="px-2.5 py-1 rounded-lg text-[10px] font-bold bg-[#EFF7EB] hover:bg-[#DEF0D6] text-[#224A16] border border-[#D5EBCB]"
                          >
                            Use on Kiosk
                          </button>
                          <button
                            onClick={() => {
                              setEditingSession(sess);
                              setClassModalOpen(true);
                            }}
                            className="px-2.5 py-1 rounded-lg text-[10px] font-bold bg-white hover:bg-[#F3EFE7] text-[#1C1917] border border-[#EAE5DC]"
                          >
                            Edit / Sub
                          </button>
                          <button
                            onClick={() => setRemoveTarget({ kind: "session", item: sess })}
                            className="px-2 py-1 rounded-lg text-[10px] font-bold bg-[#FDF0F4] hover:bg-[#F8D0DE] text-[#7A1F45] border border-[#F8D0DE]"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    );
                  })}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 6: EDGE KIOSK HARDWARE FLEET                                          */}
      {/* ========================================================================= */}
      {activeTab === "DEVICES" && (
        <div className="bg-white border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 space-y-6 shadow-xs">
          <div className="flex items-center justify-between border-b border-[#EAE5DC] pb-4">
            <div>
              <h2 className="text-xl font-bold text-[#1C1917] flex items-center space-x-2">
                <Cpu className="w-5 h-5 text-[#18181B]" />
                <span>Registered Classroom Edge Kiosk Fleet</span>
              </h2>
              <p className="text-xs text-[#736E65] mt-0.5">
                Physical Edge Gateways running local YuNet + SFace biometric feature extraction
              </p>
            </div>
            <span className="px-3.5 py-1.5 rounded-full text-xs font-bold bg-[#EFF7EB] text-[#224A16] border border-[#D5EBCB]">
              {devices.filter((d) => d.status === "ACTIVE").length} Online Nodes
            </span>
          </div>

          <div className="space-y-4">
            {devices.map((dev) => (
              <div
                key={dev.deviceId}
                className="p-5 rounded-2xl bg-[#FAF8F5] border border-[#EAE5DC] flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-xs"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse" />
                    <span className="font-mono font-bold text-sm text-[#1C1917]">{dev.hardwareUuid}</span>
                    <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-white border border-[#EAE5DC] text-[#1C1917]">
                      {dev.deviceType.replace("_", " ")}
                    </span>
                    {(dev.hardwareUuid === "dev-sim-laptop-gateway-001" || dev.deviceType === "SYNTHETIC_SIMULATOR") && (
                      <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-[#FEF8E8] text-[#694E0B] border border-[#F6E7B0]">
                        LIVE EDGE KIOSK
                      </span>
                    )}
                  </div>
                  <div className="text-[#736E65] text-[11px]">
                    Last Heartbeat: <span className="font-mono">{dev.lastHeartbeat || "Active just now"}</span> &bull;
                    Registered: {dev.registeredAt.split("T")[0]}
                  </div>
                </div>

                <div className="flex items-center space-x-2">
                  <span className="px-3 py-1 rounded-full text-[10px] font-bold bg-[#EFF7EB] text-[#224A16] border border-[#D5EBCB]">
                    Status: {dev.status}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 7: AUTHORITATIVE AUDIT LEDGER                                         */}
      {/* ========================================================================= */}
      {activeTab === "AUDIT" && (
        <div className="bg-white border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 space-y-6 shadow-xs">
          <div className="flex items-center justify-between border-b border-[#EAE5DC] pb-4">
            <div>
              <h2 className="text-xl font-bold text-[#1C1917] flex items-center space-x-2">
                <History className="w-5 h-5 text-[#18181B]" />
                <span>Authoritative Institutional Audit Ledger</span>
              </h2>
              <p className="text-xs text-[#736E65] mt-0.5">
                Immutable record of administrative reconciliations, stored procedure approvals, and role actions
              </p>
            </div>
            <span className="text-xs font-mono font-bold text-[#736E65]">{auditLogs.length} Recent Log Entries</span>
          </div>

          <div className="space-y-3">
            {auditLogs.map((log) => (
              <div key={log.id} className="p-4 rounded-2xl bg-[#FAF8F5] border border-[#EAE5DC] space-y-1.5 text-xs">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 text-[#736E65]">
                  <div className="flex items-center space-x-2">
                    <span className="font-bold text-[#1C1917] font-mono uppercase bg-white px-2 py-0.5 rounded border border-[#EAE5DC]">
                      {log.action}
                    </span>
                    <span>&bull;</span>
                    <span className="font-semibold text-[#1C1917]">{log.actor}</span>
                  </div>
                  <span className="text-[11px] font-mono">{log.timestamp}</span>
                </div>
                <div className="text-[#1C1917] font-medium">Target: {log.target}</div>
                <div className="font-mono text-[10px] text-[#736E65] bg-white p-2 rounded-xl border border-[#EAE5DC] overflow-x-auto">
                  {log.payloadStr}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 8: INSTITUTIONAL AI & HERMES INTEGRATIONS HUB                        */}
      {/* ========================================================================= */}
      {activeTab === "INTEGRATIONS" && <AdminIntegrationsHub />}

      <StudentFormModal
        isOpen={studentModalOpen}
        initialStudent={editingStudent}
        onClose={() => {
          setStudentModalOpen(false);
          setEditingStudent(null);
        }}
        onSaved={loadAdminData}
      />

      <FacultyFormModal
        isOpen={facultyModalOpen}
        initialFaculty={editingFaculty}
        onClose={() => {
          setFacultyModalOpen(false);
          setEditingFaculty(null);
        }}
        onSaved={loadAdminData}
      />

      <SubjectFormModal
        isOpen={subjectModalOpen}
        initialSubject={editingSubject}
        facultyList={facultyMembers}
        sections={sections}
        onClose={() => {
          setSubjectModalOpen(false);
          setEditingSubject(null);
        }}
        onSaved={loadAdminData}
      />

      <TimetableFormModal
        isOpen={timetableModalOpen}
        initialSlot={editingSlot}
        offerings={courseOfferings}
        classrooms={classrooms}
        onClose={() => {
          setTimetableModalOpen(false);
          setEditingSlot(null);
        }}
        onSaved={loadAdminData}
      />

      <ClassSessionFormModal
        isOpen={classModalOpen}
        initialSession={editingSession}
        offerings={courseOfferings}
        facultyList={facultyMembers}
        classrooms={classrooms}
        onClose={() => {
          setClassModalOpen(false);
          setEditingSession(null);
        }}
        onSaved={loadAdminData}
      />

      <ConfirmRemoveModal
        target={removeTarget}
        facultyList={facultyMembers}
        offerings={courseOfferings}
        onClose={() => setRemoveTarget(null)}
        onRemoved={loadAdminData}
      />

      {user && (
        <AdminAccountModal
          isOpen={adminAccountModalOpen}
          userId={user.id}
          initialName={user.fullName || "Admin"}
          initialEmail={user.email || ""}
          onClose={() => setAdminAccountModalOpen(false)}
          onSaved={loadAdminData}
        />
      )}

      {/* Biometric Face Enrollment Modal */}
      <BiometricEnrollmentModal
        isOpen={enrollModalOpen}
        onClose={() => setEnrollModalOpen(false)}
        initialStudent={targetEnrollStudent}
        operatorId={user?.email || "admin@mit.edu"}
        operatorRole="ADMIN"
        onEnrollmentSuccess={() => {
          loadAdminData();
        }}
      />

      {/* Persistent Academic & Institutional AI Assistant Drawer (Hermes) */}
      <HermesAssistantDrawer
        currentFacultyId={user?.id || "admin"}
        currentFacultyName={user?.fullName && user.fullName !== "Prof. R. Ramanathan" ? user.fullName : "Admin"}
        callerEmail={user?.email}
        userRole="ADMIN"
        activeCourseCode="INSTITUTIONAL"
      />

      {/* Floating Intelly Mobile Bottom Dock (Obsidian Capsule + Blossom Pink Quick Action) */}
      <nav
        aria-label="Admin mobile navigation"
        className="lg:hidden fixed bottom-4 inset-x-4 z-40 pointer-events-none flex flex-col items-center gap-2.5"
      >
        <AnimatePresence>
          {mobileDockMenuOpen && (
            <motion.div
              initial={{ opacity: 0, y: 12, scale: 0.94 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10, scale: 0.95 }}
              transition={ISLAND_SPRING}
              className="pointer-events-auto w-full max-w-[232px] rounded-[24px] bg-[#141416]/95 backdrop-blur-xl border border-white/15 shadow-2xl p-2 flex flex-col gap-1 text-white"
            >
              <button
                type="button"
                onClick={() => {
                  setMobileDockMenuOpen(false);
                  setTargetEnrollStudent(null);
                  setEnrollModalOpen(true);
                }}
                className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-2xl hover:bg-white/10 transition-colors text-xs font-semibold cursor-pointer"
              >
                <span className="flex items-center gap-2.5">
                  <Camera className="w-4 h-4 text-[#F3D66B]" />
                  <span>Enroll Face</span>
                </span>
                <ChevronRight className="w-3.5 h-3.5 text-white/50" />
              </button>
              <button
                type="button"
                onClick={() => {
                  setMobileDockMenuOpen(false);
                  setEditingStudent(null);
                  setStudentModalOpen(true);
                }}
                className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-2xl hover:bg-white/10 transition-colors text-xs font-semibold cursor-pointer"
              >
                <span className="flex items-center gap-2.5">
                  <GraduationCap className="w-4 h-4 text-[#C3D28E]" />
                  <span>Add Student</span>
                </span>
                <ChevronRight className="w-3.5 h-3.5 text-white/50" />
              </button>
              <button
                type="button"
                onClick={() => {
                  setMobileDockMenuOpen(false);
                  setEditingSession(null);
                  setClassModalOpen(true);
                }}
                className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-2xl hover:bg-white/10 transition-colors text-xs font-semibold cursor-pointer"
              >
                <span className="flex items-center gap-2.5">
                  <Calendar className="w-4 h-4 text-[#A7C7EA]" />
                  <span>Schedule Class</span>
                </span>
                <ChevronRight className="w-3.5 h-3.5 text-white/50" />
              </button>
            </motion.div>
          )}
        </AnimatePresence>

        <div className="pointer-events-auto w-full max-w-sm rounded-full bg-[#141416]/95 backdrop-blur-xl border border-white/15 shadow-2xl px-3 py-2 flex items-center justify-around text-white/75">
          <button
            type="button"
            onClick={() => {
              setActiveTab("QUARANTINE");
              setMobileDockMenuOpen(false);
            }}
            className={`relative flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full transition-colors min-w-[54px] cursor-pointer ${
              activeTab === "QUARANTINE" ? "text-white" : "hover:text-white"
            }`}
          >
            <AlertTriangle className="w-4 h-4 text-[#F3D66B]" />
            <span className="text-[10px] font-semibold">Reviews</span>
            {activeTab === "QUARANTINE" && (
              <motion.span
                layoutId="admin-dock-dot"
                transition={ISLAND_SPRING}
                className="w-1 h-1 rounded-full bg-[#F3D66B] mt-0.5"
              />
            )}
          </button>

          <button
            type="button"
            onClick={() => {
              setActiveTab("STUDENTS");
              setMobileDockMenuOpen(false);
            }}
            className={`relative flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full transition-colors min-w-[54px] cursor-pointer ${
              activeTab === "STUDENTS" ? "text-white" : "hover:text-white"
            }`}
          >
            <GraduationCap className="w-4 h-4 text-[#C3D28E]" />
            <span className="text-[10px] font-semibold">Students</span>
            {activeTab === "STUDENTS" && (
              <motion.span
                layoutId="admin-dock-dot"
                transition={ISLAND_SPRING}
                className="w-1 h-1 rounded-full bg-[#C3D28E] mt-0.5"
              />
            )}
          </button>

          <button
            type="button"
            onClick={() => setMobileDockMenuOpen((prev) => !prev)}
            aria-label={mobileDockMenuOpen ? "Close quick actions" : "Open quick actions"}
            aria-expanded={mobileDockMenuOpen}
            className="w-11 h-11 rounded-full bg-[#F4B8DA] hover:bg-[#F7C5E1] active:scale-95 text-[#3E172E] shadow-lg flex items-center justify-center transition-all border-2 border-[#141416] cursor-pointer"
          >
            <motion.span
              animate={{ rotate: mobileDockMenuOpen ? 45 : 0 }}
              transition={ISLAND_SPRING}
              className="flex items-center justify-center"
            >
              <Plus className="w-5 h-5 stroke-[2.5]" />
            </motion.span>
          </button>

          <button
            type="button"
            onClick={() => {
              setActiveTab("CLASSES");
              setMobileDockMenuOpen(false);
            }}
            className={`relative flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full transition-colors min-w-[54px] cursor-pointer ${
              activeTab === "CLASSES" ? "text-white" : "hover:text-white"
            }`}
          >
            <Calendar className="w-4 h-4 text-[#A7C7EA]" />
            <span className="text-[10px] font-semibold">Classes</span>
            {activeTab === "CLASSES" && (
              <motion.span
                layoutId="admin-dock-dot"
                transition={ISLAND_SPRING}
                className="w-1 h-1 rounded-full bg-[#A7C7EA] mt-0.5"
              />
            )}
          </button>

          <button
            type="button"
            onClick={() => {
              setActiveTab("INTEGRATIONS");
              setMobileDockMenuOpen(false);
            }}
            className={`relative flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full transition-colors min-w-[54px] cursor-pointer ${
              activeTab === "INTEGRATIONS" ? "text-white" : "hover:text-white"
            }`}
          >
            <Cpu className="w-4 h-4 text-[#F4B8DA]" />
            <span className="text-[10px] font-semibold">AI Hub</span>
            {activeTab === "INTEGRATIONS" && (
              <motion.span
                layoutId="admin-dock-dot"
                transition={ISLAND_SPRING}
                className="w-1 h-1 rounded-full bg-[#F4B8DA] mt-0.5"
              />
            )}
          </button>
        </div>
      </nav>
    </div>
  );
}

export default function AdminPortalPage() {
  return (
    <ProtectedRoute allowedRoles={["ADMIN", "SYSTEM"]}>
      <AdminPortalContent />
    </ProtectedRoute>
  );
}
