"use client";

import React, { useState, useEffect, useCallback, useMemo } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import { useAuth } from "@/lib/auth-context";
import {
  connectGoogleWorkspaceOAuth,
  disconnectGoogleWorkspaceOAuth,
  fetchGoogleWorkspaceStatuses,
  type FacultyGoogleWorkspaceStatus,
} from "@/lib/google-workspace-oauth";
import { ProtectedRoute } from "@/components/protected-route";
import { EvidenceAttachmentViewer } from "@/components/evidence-attachment";
import { supabase } from "@/lib/supabase";
import { useSupabaseRealtime } from "@/lib/use-supabase-realtime";
import { AttendanceStatus } from "@/lib/types";
import { ISLAND_SPRING, emitDynamicIslandActivity } from "@/components/dynamic-island";
import {
  Users,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Filter,
  Loader2,
  Send,
  ChevronDown,
  Sparkles,
  Download,
  LayoutDashboard,
  ClipboardList,
  Scale,
  Camera,
  Bot,
  Search,
  ExternalLink,
  ChevronRight,
  Server,
  Calendar,
  Clock,
  Plus,
} from "lucide-react";
import { HermesAssistantDrawer } from "@/components/hermes-assistant-drawer";
import {
  ClassSessionFormModal,
  type ClassroomOption,
  type CrudFaculty,
  type CrudOffering,
} from "@/components/admin-crud-modals";
import Avatar from "@/components/ui/components-primitives-avatar";
import { detectActiveTimetableSlot, getCurrentISTDate, TimetableSlotInfo } from "@/lib/timetable-detector";
import {
  fetchLiveScheduleCatalog,
  formatLocalIsoDate,
  mergeScheduleForDate,
  type LiveScheduleCatalog,
} from "@/lib/schedule-utils";

const CANONICAL_COURSES = [
  { offering_id: "50000001-0000-0000-0000-000000000002", code: "BCS 501", rawCode: "BCS 501", name: "Software Engineering & Project Management", officialFaculty: "Prof. Abhilash R", facultyInitials: "AR", sectionName: "5A", sectionId: "432b2310-a3bd-42e0-bb85-d84631ba952b" },
  { offering_id: "50000001-0000-0000-0000-000000000001", code: "BAI515A", rawCode: "BAI515A", name: "Unix System Programming", officialFaculty: "Mamatha N B", facultyInitials: "MNB", sectionName: "5A", sectionId: "432b2310-a3bd-42e0-bb85-d84631ba952b" },
  { offering_id: "50000001-0000-0000-0000-000000000003", code: "BCS502", rawCode: "BCS502", name: "Computer Networks", officialFaculty: "Prof. Sandhya R", facultyInitials: "SR", sectionName: "5A", sectionId: "432b2310-a3bd-42e0-bb85-d84631ba952b" },
  { offering_id: "50000001-0000-0000-0000-000000000004", code: "BCS503", rawCode: "BCS503", name: "Theory of Computation", officialFaculty: "Prof. Shreenidhi N Koppal", facultyInitials: "SNK", sectionName: "5A", sectionId: "432b2310-a3bd-42e0-bb85-d84631ba952b" },
  { offering_id: "50000001-0000-0000-0000-000000000005", code: "BCS508", rawCode: "BCS508", name: "Environmental Studies and E-waste", officialFaculty: "Prof. Kusma R", facultyInitials: "KR", sectionName: "5A", sectionId: "432b2310-a3bd-42e0-bb85-d84631ba952b" },
  { offering_id: "50000001-0000-0000-0000-000000000006", code: "BRMK557", rawCode: "BRMK557", name: "Research Methodology and IPR", officialFaculty: "Prof. Gowthami CN", facultyInitials: "GCN", sectionName: "5A", sectionId: "432b2310-a3bd-42e0-bb85-d84631ba952b" },
  { offering_id: "50000001-0000-0000-0000-000000000007", code: "BAIL 504", rawCode: "BAIL 504", name: "Data Visualization Lab", officialFaculty: "Mr. Vinay Kumar V K", facultyInitials: "VK", sectionName: "5A", sectionId: "432b2310-a3bd-42e0-bb85-d84631ba952b" },
  { offering_id: "50000001-0000-0000-0000-000000000008", code: "BAI586", rawCode: "BAI586", name: "Mini Project", officialFaculty: "Prof. Abhilash R / Prof. Shreenidhi N Koppal", facultyInitials: "AR / SNK", sectionName: "5A", sectionId: "432b2310-a3bd-42e0-bb85-d84631ba952b" },
  { offering_id: "50000001-0000-0000-0000-000000000009", code: "TRAIN501", rawCode: "TRAIN501", name: "Placement and Training", officialFaculty: "Prof. Shreenidhi N Koppal", facultyInitials: "SNK", sectionName: "5A", sectionId: "432b2310-a3bd-42e0-bb85-d84631ba952b" },
  { offering_id: "50000001-0000-0000-0000-000000000010", code: "BPEK559", rawCode: "BPEK559", name: "MUSIC", officialFaculty: "Dr. Sunil C", facultyInitials: "SNC", sectionName: "5A", sectionId: "432b2310-a3bd-42e0-bb85-d84631ba952b" },
  { offering_id: "50000001-0000-0000-0000-000000000011", code: "NPTEL501", rawCode: "NPTEL501", name: "NPTEL VIDEOS", officialFaculty: "Prof. Gowthami CN", facultyInitials: "GCN", sectionName: "5A", sectionId: "432b2310-a3bd-42e0-bb85-d84631ba952b" },
];

interface EnrolledStudentRow {
  studentId: string;
  usn: string;
  fullName: string;
  status: AttendanceStatus | "UNRECORDED";
  verifiedAt?: string;
  verificationMethod?: string;
}

interface SimulationSessionItem {
  session_id: string;
  session_date: string;
  start_time: string;
  end_time: string;
  offering_id: string;
  subject_code: string;
  subject_name: string;
  faculty_name: string;
  faculty_initials: string;
  section_name: string;
  academic_year: string;
  provenance: string;
  total_enrolled: number;
  present_count: number;
  absent_count: number;
  compliance_pct: number;
  session_status?: string;
}

interface SimulationStudentRecord {
  record_id: string;
  session_id: string;
  student_id: string;
  usn: string;
  student_name: string;
  status: string;
  check_in_time: string | null;
  check_out_time?: string | null;
  is_checked_out?: boolean;
  exit_count?: number;
  stay_duration_minutes?: number | null;
  verification_method: string | null;
  confidence_score: number | null;
  provenance: string;
}

interface ProposalItem {
  id: string;
  sessionId: string;
  studentId: string;
  studentUsn: string;
  studentName: string;
  currentStatus: AttendanceStatus;
  proposedStatus: AttendanceStatus;
  reason: string;
  status: "PENDING" | "APPROVED" | "REJECTED";
  reviewNotes?: string;
  createdAt: string;
}

interface StudentDisputeItem {
  id: string;
  sessionId: string;
  studentId: string;
  studentUsn: string;
  studentName: string;
  sessionDate: string;
  claimedStatus: AttendanceStatus;
  reason: string;
  evidenceUrl?: string;
  status: "PENDING" | "APPROVED" | "REJECTED";
  adjudicationNotes?: string;
}

type FacultyWorkstationTab = "overview" | "roster" | "compliance" | "terminal" | "intelligence";

// Avatar colors inspired by Intelly pastel categories
const PASTEL_AVATAR_CLASSES = [
  "bg-[#F4B8DA] text-[#3E172E]", // Blossom Rose
  "bg-[#A7C7EA] text-[#13263A]", // Sky
  "bg-[#C3D28E] text-[#212B10]", // Sage
  "bg-[#F3D66B] text-[#2B2305]", // Butter Yellow
];

function FacultyPortalContent() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState<FacultyWorkstationTab>("overview");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");

  const [courses, setCourses] = useState<typeof CANONICAL_COURSES>([]);
  const [selectedOfferingId, setSelectedOfferingId] = useState<string>("");
  const [sessions, setSessions] = useState<Array<{ session_id: string; session_date: string; status: string }>>([]);
  const [selectedSessionId, setSelectedSessionId] = useState<string>("");
  const [roster, setRoster] = useState<EnrolledStudentRow[]>([]);
  const [proposals, setProposals] = useState<ProposalItem[]>([]);
  const [disputes, setDisputes] = useState<StudentDisputeItem[]>([]);
  const [filterShortageOnly, setFilterShortageOnly] = useState(false);

  // Source Mode Toggle: Live Cloud (Supabase) vs Complete Attendance History (Unified Layer)
  const [sourceMode, setSourceMode] = useState<"LIVE_CLOUD" | "UNIFIED_HISTORY">("UNIFIED_HISTORY");

  // Unified Attendance History & Today's Live Attendance State
  const [simulationSessions, setSimulationSessions] = useState<SimulationSessionItem[]>([]);
  const [selectedSimulationSessionId, setSelectedSimulationSessionId] = useState<string>("");
  const [selectedSimulationSubject, setSelectedSimulationSubject] = useState<string>("ALL");
  const [overviewStatusFilter, setOverviewStatusFilter] = useState<"ALL" | "ABSENT" | "PRESENT">("ALL");
  const [simulationRoster, setSimulationRoster] = useState<SimulationStudentRecord[]>([]);
  const [isLoadingSimulation, setIsLoadingSimulation] = useState(false);

  // Proposal Modal State
  const [proposalModalOpen, setProposalModalOpen] = useState(false);
  const [targetStudent, setTargetStudent] = useState<EnrolledStudentRow | null>(null);
  const [proposalSessionId, setProposalSessionId] = useState<string>("");
  const [proposedStatus, setProposedStatus] = useState<AttendanceStatus>("PRESENT");
  const [proposalReason, setProposalReason] = useState("");
  const [isSubmittingProposal, setIsSubmittingProposal] = useState(false);
  const [proposalSuccess, setProposalSuccess] = useState(false);
  const [proposalError, setProposalError] = useState<string | null>(null);

  // Adjudication / Direct Marking state
  const [adjudicationNote, setAdjudicationNote] = useState<Record<string, string>>({});
  const [isAdjudicating, setIsAdjudicating] = useState<string | null>(null);
  const [directMarkingKey, setDirectMarkingKey] = useState<string | null>(null);
  const [directMarkBanner, setDirectMarkBanner] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const [isFinalizingSession, setIsFinalizingSession] = useState(false);
  const [isHermesOpen, setIsHermesOpen] = useState(false);
  const [extraClassModalOpen, setExtraClassModalOpen] = useState(false);
  const [facultyOptions, setFacultyOptions] = useState<CrudFaculty[]>([]);
  const [classroomOptions, setClassroomOptions] = useState<ClassroomOption[]>([]);
  const [kioskBanner, setKioskBanner] = useState<{ subjectCode: string | null; isStandby: boolean } | null>(null);
  const [mobileDockMenuOpen, setMobileDockMenuOpen] = useState(false);

  const [timetableSlot, setTimetableSlot] = useState<TimetableSlotInfo | null>(null);
  const [biometricUsns, setBiometricUsns] = useState<Set<string>>(() => new Set());
  const [pendingConflictCount, setPendingConflictCount] = useState<number>(0);
  const [kioskDeviceStatus, setKioskDeviceStatus] = useState<{
    hardwareUuid: string;
    status: string;
    lastHeartbeat?: string;
  } | null>(null);
  const [cohortTelemetry, setCohortTelemetry] = useState<{
    cohort_enrolled: number;
    compliant_count: number;
    condonation_count: number;
    shortage_count: number;
    overall_attendance_pct: number;
    verified_sessions_count: number;
  } | null>(null);
  const [selectedOverviewDate, setSelectedOverviewDate] = useState<Date>(() => getCurrentISTDate());
  const [istNow, setIstNow] = useState<Date>(() => getCurrentISTDate());
  const [scheduleCatalog, setScheduleCatalog] = useState<LiveScheduleCatalog>({
    slotsByIsoDow: null,
    datedByDate: {},
    cancelledByDate: {},
  });

  useEffect(() => {
    const timer = window.setInterval(() => {
      setIstNow(getCurrentISTDate());
      setTimetableSlot(detectActiveTimetableSlot());
    }, 60_000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const slot = detectActiveTimetableSlot();
    setTimetableSlot(slot);
    setSelectedOfferingId((prev) => prev || slot.offeringId);
  }, []);

  const refreshFacultyClassMeta = useCallback(async () => {
    try {
      const [facRes, roomRes, kioskRes] = await Promise.all([
        supabase
          .from("faculty")
          .select("faculty_id, employee_code, designation, is_active, users!inner(full_name, email, is_active)")
          .eq("is_active", true),
        supabase.from("classrooms").select("classroom_id, room_number, building").eq("is_active", true),
        fetch("/api/v1/kiosk/subjects").then((r) => (r.ok ? r.json() : null)).catch(() => null),
      ]);
      if (facRes.data) {
        setFacultyOptions(
          facRes.data.map((f) => {
            const u = (Array.isArray(f.users) ? f.users[0] : f.users) as { full_name?: string; email?: string } | null;
            return {
              facultyId: f.faculty_id,
              employeeCode: f.employee_code || "FAC",
              fullName: u?.full_name || "Department Faculty",
              email: u?.email || "",
              departmentCode: "CSE (AI & ML)",
              designation: f.designation || "Faculty",
            };
          })
        );
      }
      if (roomRes.data) {
        setClassroomOptions(
          roomRes.data.map((r) => ({
            classroomId: r.classroom_id,
            roomNumber: r.room_number || "CS-502",
            building: r.building || "Turing Academic Block",
          }))
        );
      }
      if (kioskRes?.active_session) {
        setKioskBanner({
          subjectCode: kioskRes.active_session.subject_code || null,
          isStandby: Boolean(kioskRes.is_standby || kioskRes.active_session.is_standby),
        });
      }
    } catch {
      // Non-fatal metadata load
    }
  }, []);

  useEffect(() => {
    void refreshFacultyClassMeta();
  }, [refreshFacultyClassMeta]);

  // 1. Load Live Courses from Supabase (course_offerings + subjects + class_sections)
  const loadCourses = useCallback(async () => {
    try {
      await supabase.rpc("sync_and_finalize_live_sessions").then(() => {}, () => {});
      const { data, error } = await supabase
        .from("course_offerings")
        .select(`
          offering_id,
          section_id,
          is_fixture,
          subjects (code, name, is_active),
          class_sections (section_id, name),
          faculty:faculty!course_offerings_primary_faculty_id_fkey (users (full_name))
        `)
        .eq("is_active", true)
        .eq("is_fixture", false);

      if (error || !data || data.length === 0) {
        setCourses(CANONICAL_COURSES);
        return;
      }

      const mapped = data
        .filter((row) => !(row as { is_fixture?: boolean }).is_fixture)
        .filter((row) => {
          const sub = (Array.isArray(row.subjects) ? row.subjects[0] : row.subjects) as { is_active?: boolean } | null;
          return sub?.is_active !== false;
        })
        .map((row) => {
          const sub = (Array.isArray(row.subjects) ? row.subjects[0] : row.subjects) as { code?: string; name?: string } | null;
          const sec = (Array.isArray(row.class_sections) ? row.class_sections[0] : row.class_sections) as { section_id?: string; name?: string } | null;
          const fac = (Array.isArray(row.faculty) ? row.faculty[0] : row.faculty) as { users?: { full_name?: string } | null } | null;
          const code = sub?.code || "SUB";
          return {
            offering_id: row.offering_id,
            code,
            rawCode: code,
            name: sub?.name || "Course Offering",
            officialFaculty: fac?.users?.full_name || "Department Faculty",
            facultyInitials: (fac?.users?.full_name || "DF")
              .split(/\s+/)
              .map((p) => p[0])
              .join("")
              .slice(0, 3)
              .toUpperCase(),
            sectionName: sec?.name || "5A",
            sectionId: sec?.section_id || row.section_id || "432b2310-a3bd-42e0-bb85-d84631ba952b",
          };
        })
        .filter((c) => !c.code.toUpperCase().startsWith("1MS") && !c.name.toUpperCase().includes("FIXTURE"));

      setCourses(mapped.length > 0 ? mapped : CANONICAL_COURSES);
    } catch {
      setCourses(CANONICAL_COURSES);
    }
  }, []);

  // 2. Load Sessions for Selected Offering from real table lecture_sessions
  const loadSessions = useCallback(async (offeringId: string) => {
    if (!offeringId) return;
    try {
      const { data, error } = await supabase
        .from("lecture_sessions")
        .select("session_id, session_date, status")
        .eq("offering_id", offeringId)
        .order("session_date", { ascending: false });

      if (error) {
        setSessions([]);
        return;
      }
      setSessions(data || []);
      if (data && data.length > 0) {
        setSelectedSessionId((prev) => (prev && data.some((s) => s.session_id === prev) ? prev : data[0].session_id));
      } else {
        setSelectedSessionId("");
      }
    } catch {
      setSessions([]);
    }
  }, []);

  // 3. Load Live Roster (by section_id), Proposals (attendance_correction_proposals), and Disputes
  const loadRosterAndProposals = useCallback(async () => {
    if (!selectedOfferingId) return;

    try {
      const targetSectionId =
        courses.find((c) => c.offering_id === selectedOfferingId)?.sectionId ||
        "432b2310-a3bd-42e0-bb85-d84631ba952b";

      const { data: enrollments, error: enrollError } = await supabase
        .from("student_enrollments")
        .select(`
          student:students (
            student_id,
            usn,
            user:users (full_name)
          )
        `)
        .eq("section_id", targetSectionId);

      if (enrollError) throw enrollError;

      const recordsMap: Record<string, { status: AttendanceStatus; verifiedAt?: string; verificationMethod?: string }> = {};

      if (selectedSessionId) {
        const { data: records, error: recError } = await supabase
          .from("final_attendance_records")
          .select("student_id, status, verified_at, verification_method")
          .eq("session_id", selectedSessionId);

        if (!recError && records) {
          records.forEach((r) => {
            recordsMap[r.student_id] = {
              status: r.status as AttendanceStatus,
              verifiedAt: r.verified_at,
              verificationMethod: r.verification_method,
            };
          });
        }
      }

      const rows: EnrolledStudentRow[] = (enrollments || [])
        .map((e) => {
          const student = (Array.isArray(e.student) ? e.student[0] : e.student) as unknown as {
            student_id: string;
            usn: string;
            user: { full_name: string } | null;
          } | null;
          const profile = student?.user;
          const record = student ? recordsMap[student.student_id] : null;

          return {
            studentId: student?.student_id || "",
            usn: student?.usn || "N/A",
            fullName: profile?.full_name || "Unknown Student",
            status: record ? record.status : ("UNRECORDED" as AttendanceStatus),
            verifiedAt: record?.verifiedAt,
            verificationMethod: record?.verificationMethod,
          };
        })
        .filter(
          (row) =>
            !row.usn.toUpperCase().startsWith("1MS") &&
            !row.fullName.toUpperCase().includes("[FIXTURE]")
        );

      setRoster(rows);

      // Load course proposals & student disputes against real schema columns
      const { data: propData } = await supabase
        .from("attendance_correction_proposals")
        .select(`
          proposal_id, session_id, student_id, current_status, proposed_status, reason, status, review_notes, created_at,
          student:students (usn, user:users (full_name))
        `)
        .order("created_at", { ascending: false })
        .limit(20);

      if (propData) {
        setProposals(
          propData.map((p) => {
            const student = (Array.isArray(p.student) ? p.student[0] : p.student) as unknown as {
              usn: string;
              user: { full_name: string } | null;
            } | null;
            return {
              id: p.proposal_id,
              sessionId: p.session_id,
              studentId: p.student_id,
              studentUsn: student?.usn || "N/A",
              studentName: student?.user?.full_name || "Student",
              currentStatus: p.current_status as AttendanceStatus,
              proposedStatus: p.proposed_status as AttendanceStatus,
              reason: p.reason,
              status: p.status as "PENDING" | "APPROVED" | "REJECTED",
              reviewNotes: p.review_notes || undefined,
              createdAt: p.created_at,
            };
          })
        );
      }

      const { data: dispData } = await supabase
        .from("student_correction_requests")
        .select(`
          request_id, session_id, student_id, claimed_status, reason, evidence_attachment_url, status, adjudication_notes,
          session:lecture_sessions (session_date),
          student:students (usn, user:users (full_name))
        `)
        .order("created_at", { ascending: false })
        .limit(20);

      if (dispData) {
        setDisputes(
          dispData
            .map((d) => {
              const session = (Array.isArray(d.session) ? d.session[0] : d.session) as unknown as { session_date: string } | null;
              const student = (Array.isArray(d.student) ? d.student[0] : d.student) as unknown as {
                usn: string;
                user: { full_name: string } | null;
              } | null;
              return {
                id: d.request_id,
                sessionId: d.session_id,
                studentId: d.student_id,
                studentUsn: student?.usn || "N/A",
                studentName: student?.user?.full_name || "Student",
                sessionDate: session?.session_date || "N/A",
                claimedStatus: d.claimed_status as AttendanceStatus,
                reason: d.reason,
                evidenceUrl: d.evidence_attachment_url || undefined,
                status: d.status as "PENDING" | "APPROVED" | "REJECTED",
                adjudicationNotes: d.adjudication_notes || undefined,
              };
            })
            .filter(
              (d) =>
                d.status === "PENDING" &&
                !d.studentName.includes("[FIXTURE]") &&
                !d.studentUsn.startsWith("1MS21CS") &&
                !d.reason.includes("E2E Automated Test")
            )
        );
      }
    } catch (err) {
      console.error("Error loading roster:", err);
    }
  }, [selectedOfferingId, selectedSessionId, courses]);

  // 4. Load Unified Attendance History + Real Biometrics + Cohort Telemetry
  const loadSimulationData = useCallback(async () => {
    setIsLoadingSimulation(true);
    try {
      await supabase.rpc("sync_and_finalize_live_sessions").then(() => {}, () => {});
      const [simRes, bioRes, confRes, telRes, devRes, catalog] = await Promise.all([
        fetch("/api/v1/hermes/simulation/sessions?limit=2000", { cache: "no-store" }),
        supabase.from("student_biometrics").select("usn, is_active"),
        supabase
          .from("attendance_conflicts")
          .select("conflict_id", { count: "exact", head: true })
          .eq("resolution_status", "PENDING_HUMAN_REVIEW"),
        supabase.rpc("get_public_platform_telemetry"),
        supabase
          .from("device_registrations")
          .select("hardware_uuid, status, last_heartbeat")
          .order("last_heartbeat", { ascending: false })
          .limit(1)
          .maybeSingle(),
        fetchLiveScheduleCatalog(supabase),
      ]);
      setScheduleCatalog(catalog);

      if (simRes.ok) {
        const data = await simRes.json();
        const loadedSessions: SimulationSessionItem[] = (data.sessions || []).filter(
          (s: SimulationSessionItem) => s.session_id !== "60000001-0000-0000-0000-000000000002"
        );
        setSimulationSessions(loadedSessions);
        if (loadedSessions.length > 0) {
          const ist = getCurrentISTDate();
          const todayIso = `${ist.getFullYear()}-${String(ist.getMonth() + 1).padStart(2, "0")}-${String(ist.getDate()).padStart(2, "0")}`;
          const todayMatches = loadedSessions.filter((s) => s.session_date === todayIso);
          const defaultPick =
            todayMatches.length > 0
              ? todayMatches[todayMatches.length - 1]
              : loadedSessions[loadedSessions.length - 1];
          setSelectedSimulationSessionId((prev) =>
            prev && loadedSessions.some((s) => s.session_id === prev) ? prev : defaultPick.session_id
          );
        }
      }

      if (!bioRes.error && bioRes.data) {
        const enrolledSet = new Set<string>();
        bioRes.data.forEach((b) => {
          if (b.is_active !== false && b.usn) enrolledSet.add(b.usn.toUpperCase());
        });
        setBiometricUsns(enrolledSet);
      }

      setPendingConflictCount(confRes.count || 0);
      if (!telRes.error && telRes.data) {
        setCohortTelemetry(telRes.data);
      }
      if (!devRes.error && devRes.data) {
        setKioskDeviceStatus({
          hardwareUuid: devRes.data.hardware_uuid,
          status: devRes.data.status,
          lastHeartbeat: devRes.data.last_heartbeat || undefined,
        });
      }
    } catch (err) {
      console.error("Failed to load attendance records:", err);
    } finally {
      setIsLoadingSimulation(false);
    }
  }, []);

  // 5. Load Roster for Selected Session
  const loadSimulationRoster = useCallback(async (sessionId: string) => {
    if (!sessionId) return;
    setIsLoadingSimulation(true);
    try {
      const res = await fetch(`/api/v1/hermes/simulation/sessions/${encodeURIComponent(sessionId)}`);
      if (!res.ok) throw new Error("Failed to load session roster");
      const data = await res.json();
      setSimulationRoster(data.roster || []);
    } catch (err) {
      console.error("Failed to load roster records:", err);
    } finally {
      setIsLoadingSimulation(false);
    }
  }, []);

  useEffect(() => {
    loadCourses();
    loadSimulationData();
  }, [loadCourses, loadSimulationData]);

  useEffect(() => {
    if (selectedOfferingId) {
      loadSessions(selectedOfferingId);
    }
  }, [selectedOfferingId, loadSessions]);

  useEffect(() => {
    if (selectedOfferingId) {
      loadRosterAndProposals();
    }
  }, [selectedOfferingId, selectedSessionId, loadRosterAndProposals]);

  useEffect(() => {
    if (selectedSimulationSessionId && sourceMode === "UNIFIED_HISTORY") {
      loadSimulationRoster(selectedSimulationSessionId);
    }
  }, [selectedSimulationSessionId, sourceMode, loadSimulationRoster]);

  const realtimeStatus = useSupabaseRealtime({
    channelName: `faculty-workstation-${user?.id || "anon"}`,
    tables: [
      "final_attendance_records",
      "lecture_sessions",
      "attendance_conflicts",
      "attendance_correction_proposals",
      "student_correction_requests",
      "device_registrations",
      "student_biometrics",
      "subjects",
      "course_offerings",
      "timetable_slots",
      "students",
      "faculty",
    ],
    enabled: Boolean(user?.id),
    onEvent: () => {
      void loadCourses();
      void loadSimulationData();
      if (selectedOfferingId) {
        void loadSessions(selectedOfferingId);
        void loadRosterAndProposals();
      }
      if (selectedSimulationSessionId && sourceMode === "UNIFIED_HISTORY") {
        void loadSimulationRoster(selectedSimulationSessionId);
      }
    },
  });

  const [googleWorkspaceStatus, setGoogleWorkspaceStatus] = useState<FacultyGoogleWorkspaceStatus | null>(null);
  const [isConnectingGoogle, setIsConnectingGoogle] = useState(false);

  const refreshGoogleWorkspaceStatus = useCallback(async () => {
    if (!user?.id) return;
    const statuses = await fetchGoogleWorkspaceStatuses();
    const match = statuses.find((s) => s.faculty_user_id === user.id) || null;
    setGoogleWorkspaceStatus(match);
  }, [user?.id]);

  useEffect(() => {
    void refreshGoogleWorkspaceStatus();
  }, [refreshGoogleWorkspaceStatus]);

  // Handle Proposal Submission
  const handleOpenProposal = (student: EnrolledStudentRow, sessionIdOverride?: string) => {
    setTargetStudent(student);
    setProposalSessionId(sessionIdOverride || "");
    setProposedStatus(student.status === "PRESENT" ? "ABSENT" : "PRESENT");
    setProposalReason("");
    setProposalError(null);
    setProposalSuccess(false);
    setProposalModalOpen(true);
  };

  const handleSubmitProposal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetStudent || !user) return;

    const candidateSid =
      proposalSessionId ||
      (activeTab === "overview" || isSimulation ? selectedSimulationSessionId : selectedSessionId) ||
      selectedSessionId ||
      sessions[0]?.session_id;
    const targetSessionUuid = candidateSid;
    if (!targetSessionUuid) {
      setProposalError("No live lecture session selected in database. Switch to Active Terminal Slot or select an active lecture session.");
      return;
    }

    setIsSubmittingProposal(true);
    setProposalError(null);

    try {
      let resolvedStudentUuid = targetStudent.studentId;
      const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
        resolvedStudentUuid
      );

      if (!isUuid && targetStudent.usn) {
        const { data: stuRow } = await supabase
          .from("students")
          .select("student_id")
          .eq("usn", targetStudent.usn)
          .maybeSingle();
        if (stuRow?.student_id) {
          resolvedStudentUuid = stuRow.student_id;
        } else {
          throw new Error(`Student USN ${targetStudent.usn} has not been provisioned a cloud UUID yet.`);
        }
      }

      const { error: insertError } = await supabase.from("attendance_correction_proposals").insert({
        session_id: targetSessionUuid,
        student_id: resolvedStudentUuid,
        proposed_by_faculty_id: user.id,
        current_status: targetStudent.status === "UNRECORDED" ? "ABSENT" : targetStudent.status,
        proposed_status: proposedStatus,
        reason: proposalReason.trim(),
        status: "PENDING",
      });

      if (insertError) throw insertError;

      emitDynamicIslandActivity({
        label: "Proposal Submitted",
        detail: targetStudent.usn,
        tone: "emerald",
      });
      setProposalSuccess(true);
      await loadRosterAndProposals();
      setTimeout(() => {
        setProposalModalOpen(false);
      }, 1400);
    } catch (err: unknown) {
      setProposalError(err instanceof Error ? err.message : "Failed to submit correction proposal.");
    } finally {
      setIsSubmittingProposal(false);
    }
  };

  // Adjudicate Student Dispute Request
  const handleAdjudicateDispute = async (disputeId: string, action: "APPROVED" | "REJECTED") => {
    if (!user) return;
    setIsAdjudicating(disputeId);

    try {
      const notes =
        adjudicationNote[disputeId] ||
        (action === "APPROVED"
          ? "Approved by course instructor after classroom verification."
          : "Declined: Insufficient evidence of physical presence.");

      const dispute = disputes.find((d) => d.id === disputeId);

      const { error: updErr } = await supabase
        .from("student_correction_requests")
        .update({
          status: action,
          adjudicated_by: user.id,
          adjudication_notes: notes,
          updated_at: new Date().toISOString(),
        })
        .eq("request_id", disputeId);

      if (updErr) throw new Error(updErr.message);

      if (action === "APPROVED" && dispute) {
        const { error: rpcErr } = await supabase.rpc("faculty_mark_attendance", {
          p_session_id: dispute.sessionId,
          p_student_id: dispute.studentId,
          p_status: dispute.claimedStatus,
          p_notes: notes,
        });
        if (rpcErr) {
          await supabase.from("final_attendance_records").upsert(
            {
              session_id: dispute.sessionId,
              student_id: dispute.studentId,
              status: dispute.claimedStatus,
              verification_method: "TEACHER_MANUAL_OVERRIDE",
              verified_at: new Date().toISOString(),
              finalized_by: user.id,
              conflict_flag: false,
            },
            { onConflict: "session_id,student_id" }
          );
        }
      }

      await loadRosterAndProposals();
      await loadSimulationData();
      if (selectedSimulationSessionId) {
        await loadSimulationRoster(selectedSimulationSessionId);
      }
    } catch (err: unknown) {
      console.error("Adjudication failed:", err);
    } finally {
      setIsAdjudicating(null);
    }
  };

  // Direct 1-click Present / Absent / Excused toggle by Faculty/Admin
  const handleDirectMarkAttendance = async (
    sessionId: string,
    studentId: string,
    status: AttendanceStatus
  ) => {
    if (!user || !sessionId || !studentId) return;
    const key = `${sessionId}:${studentId}`;
    setDirectMarkingKey(key);
    setDirectMarkBanner(null);
    try {
      const { error: rpcErr } = await supabase.rpc("faculty_mark_attendance", {
        p_session_id: sessionId,
        p_student_id: studentId,
        p_status: status,
        p_notes: `Marked ${status} in Faculty Portal`,
      });
      if (rpcErr) {
        const { error: upErr } = await supabase.from("final_attendance_records").upsert(
          {
            session_id: sessionId,
            student_id: studentId,
            status,
            verification_method: "TEACHER_MANUAL_OVERRIDE",
            verified_at: new Date().toISOString(),
            finalized_by: user.id,
            sync_status: "SYNCED",
            conflict_flag: false,
          },
          { onConflict: "session_id,student_id" }
        );
        if (upErr) {
          throw new Error(rpcErr.message || upErr.message);
        }
      }
      setDirectMarkBanner({ tone: "ok", text: `Updated attendance to ${status}.` });
      await loadRosterAndProposals();
      await loadSimulationData();
      if (selectedSimulationSessionId) {
        await loadSimulationRoster(selectedSimulationSessionId);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to update attendance";
      console.error("Direct attendance update failed:", err);
      setDirectMarkBanner({ tone: "err", text: msg });
    } finally {
      setDirectMarkingKey(null);
    }
  };

  const handleFinalizeSession = async (sessionId: string) => {
    if (!sessionId) return;
    setIsFinalizingSession(true);
    try {
      await supabase.rpc("faculty_finalize_session", { p_session_id: sessionId });
      await loadSessions(selectedOfferingId);
      await loadRosterAndProposals();
      await loadSimulationData();
      if (selectedSimulationSessionId) {
        await loadSimulationRoster(selectedSimulationSessionId);
      }
    } catch (err) {
      console.error("Finalize session failed:", err);
    } finally {
      setIsFinalizingSession(false);
    }
  };

  const currentLiveSession = sessions.find((s) => s.session_id === selectedSessionId);
  const isSessionScheduled = !currentLiveSession || currentLiveSession.status === "SCHEDULED" || (!currentLiveSession.status && roster.filter((r) => r.status === "PRESENT").length === 0);
  const isSessionCompleted = currentLiveSession?.status === "COMPLETED";

  const presentCount = roster.filter((r) => r.status === "PRESENT").length;
  const absentCount = selectedSessionId
    ? isSessionCompleted
      ? roster.filter((r) => r.status === "ABSENT").length
      : 0
    : 0;

  const isSimulation = sourceMode === "UNIFIED_HISTORY";

  const selectedOverviewIso = useMemo(() => {
    return formatLocalIsoDate(selectedOverviewDate);
  }, [selectedOverviewDate]);

  const overviewDaySessions = useMemo(() => {
    return simulationSessions.filter((s) => s.session_date === selectedOverviewIso);
  }, [simulationSessions, selectedOverviewIso]);

  const overviewScheduleItems = useMemo(() => {
    return mergeScheduleForDate({
      targetDate: selectedOverviewDate,
      istNow,
      catalog: scheduleCatalog,
      simSessions: overviewDaySessions,
    });
  }, [selectedOverviewDate, istNow, scheduleCatalog, overviewDaySessions]);

  const simulationSubjects = ["ALL", ...Array.from(new Set(simulationSessions.map((s) => s.subject_code)))];
  const filteredSimulationSessions = selectedSimulationSubject === "ALL"
    ? simulationSessions
    : simulationSessions.filter((s) => s.subject_code === selectedSimulationSubject);
  const activeSimulationSession =
    overviewDaySessions.find((s) => s.session_id === selectedSimulationSessionId) ||
    overviewDaySessions[0] ||
    null;

  const currentCourse = courses.find((c) => c.offering_id === selectedOfferingId) || courses[0];

  const simulationPresentCount = simulationRoster.filter((r) => r.status === "PRESENT").length;
  const simulationAbsentCount = simulationRoster.filter((r) => r.status === "ABSENT").length;
  const simulationTotalCount =
    simulationRoster.length > 0 ? simulationRoster.length : (cohortTelemetry?.cohort_enrolled ?? 64);
  const cohortDefaultCompliance = cohortTelemetry
    ? `${cohortTelemetry.overall_attendance_pct}%`
    : "—";
  const simulationCompliance =
    simulationTotalCount > 0 && simulationRoster.length > 0
      ? `${((simulationPresentCount / simulationTotalCount) * 100).toFixed(1)}%`
      : cohortDefaultCompliance;

  const totalCountDisplay = isSimulation ? simulationTotalCount : roster.length;
  const attendedCountDisplay = isSimulation
    ? (selectedSimulationSessionId && simulationRoster.length > 0 ? simulationPresentCount : "—")
    : presentCount;
  const absentCountDisplay = isSimulation
    ? (selectedSimulationSessionId && simulationRoster.length > 0 ? simulationAbsentCount : "—")
    : (isSessionCompleted ? absentCount : 0);
  const liveCompliancePctStr =
    roster.length > 0 ? `${Math.round((presentCount / roster.length) * 100)}%` : "0%";
  const compliancePctDisplay = isSimulation
    ? (selectedSimulationSessionId && simulationRoster.length > 0 ? simulationCompliance : cohortDefaultCompliance)
    : (isSessionScheduled ? "Awaiting Capture" : liveCompliancePctStr);

  // Filtered Roster with Search Query
  const displayedSimulationRoster = useMemo(() => {
    let list = simulationRoster;
    if (filterShortageOnly) {
      list = list.filter((r) => r.status === "ABSENT");
    }
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase().trim();
      list = list.filter((r) => r.student_name.toLowerCase().includes(q) || r.usn.toLowerCase().includes(q));
    }
    return list;
  }, [simulationRoster, filterShortageOnly, searchQuery]);

  const displayedOverviewRoster = useMemo(() => {
    if (overviewDaySessions.length === 0) return [];
    let list = simulationRoster;
    if (overviewStatusFilter === "ABSENT") {
      list = list.filter((r) => r.status === "ABSENT");
    } else if (overviewStatusFilter === "PRESENT") {
      list = list.filter((r) => r.status === "PRESENT" || r.status === "LATE");
    }
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase().trim();
      list = list.filter((r) => r.student_name.toLowerCase().includes(q) || r.usn.toLowerCase().includes(q));
    }
    return list;
  }, [overviewDaySessions.length, simulationRoster, overviewStatusFilter, searchQuery]);

  return (
    <div className="w-full max-w-[1600px] mx-auto px-3 sm:px-6 lg:px-8 pt-4 pb-28 lg:py-6 text-[#141416]">
      <div className="flex flex-col lg:flex-row lg:items-start gap-5 lg:gap-6 relative">
        {/* ========================================================================= */}
        {/* LEFT OBSIDIAN SIDEBAR RAIL (Sticky Viewport-Fitted, Never Stretches)       */}
        {/* ========================================================================= */}
        <aside
          className={`w-full lg:w-72 lg:shrink-0 lg:sticky lg:top-[80px] lg:self-start lg:h-[calc(100dvh-104px)] lg:max-h-[760px] lg:overflow-y-auto scrollbar-none dynamic-island !rounded-[30px] p-5 flex flex-col justify-between gap-6 shadow-2xl z-30 ${
            sidebarOpen ? "flex" : "hidden lg:flex"
          }`}
        >
          <div className="space-y-6">
            {/* Faculty Profile Card Pill */}
            <div className="bg-white/10 border border-white/10 rounded-2xl p-4 space-y-2.5 shadow-sm">
              <div className="flex items-center space-x-3">
                <div className="w-11 h-11 rounded-2xl bg-[#F3D66B] text-[#2B2305] font-black flex items-center justify-center text-sm shadow-sm">
                  {user?.fullName ? user.fullName[0] : "A"}
                </div>
                <div className="overflow-hidden">
                  <div className="font-bold text-sm text-white truncate">
                    {user?.fullName || currentCourse?.officialFaculty || "Faculty Member"}
                  </div>
                  <div className="text-[11px] text-white/60 font-mono truncate">
                    {user?.employeeCode || "FAC-CSE-AIML"} &bull; 5th Sem
                  </div>
                </div>
              </div>

              <div className="pt-2 border-t border-white/10 flex items-center justify-between text-[11px]">
                <span className="text-white/60 font-medium">Scheme</span>
                <span className="font-bold text-[#212B10] bg-[#C3D28E] px-2 py-0.5 rounded-full text-[10px]">
                  VTU 2022
                </span>
              </div>
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-white/60 font-medium">Active Class</span>
                <span className="font-semibold text-white">
                  Section {currentCourse?.sectionName || "5A"} ({roster.length || cohortTelemetry?.cohort_enrolled || 64} Students)
                </span>
              </div>
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-white/60 font-medium">Realtime Sync</span>
                <span className="inline-flex items-center gap-1.5 font-bold text-[#B0C58A]">
                  <span className={`w-1.5 h-1.5 rounded-full ${realtimeStatus === "LIVE" ? "bg-[#B0C58A] animate-pulse" : "bg-amber-400"}`} />
                  {realtimeStatus}
                </span>
              </div>
            </div>

            <div className="mt-3 pt-3 border-t border-white/10 space-y-2">
              <div className="flex items-center justify-between text-[10.5px]">
                <span className="text-white/60 font-medium">Google Workspace</span>
                {googleWorkspaceStatus ? (
                  <span className="inline-flex items-center gap-1 font-bold text-emerald-400">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                    Connected
                  </span>
                ) : (
                  <span className="text-amber-300/80 font-semibold">Central Dept</span>
                )}
              </div>
              {googleWorkspaceStatus ? (
                <div className="space-y-1.5">
                  <p className="text-[10px] text-white/75 truncate font-mono" title={googleWorkspaceStatus.google_email}>
                    {googleWorkspaceStatus.google_email}
                  </p>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={isConnectingGoogle}
                      onClick={async () => {
                        setIsConnectingGoogle(true);
                        try {
                          await connectGoogleWorkspaceOAuth("/faculty", user?.email);
                        } finally {
                          setIsConnectingGoogle(false);
                        }
                      }}
                      className="flex-1 py-1.5 px-2 rounded-lg bg-white/10 hover:bg-white/15 text-white text-[10.5px] font-semibold transition cursor-pointer"
                    >
                      Reconnect
                    </button>
                    <button
                      type="button"
                      disabled={isConnectingGoogle}
                      onClick={async () => {
                        setIsConnectingGoogle(true);
                        try {
                          await disconnectGoogleWorkspaceOAuth();
                          setGoogleWorkspaceStatus(null);
                        } finally {
                          setIsConnectingGoogle(false);
                        }
                      }}
                      className="py-1.5 px-2 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 text-rose-300 text-[10.5px] font-semibold transition cursor-pointer"
                    >
                      Unlink
                    </button>
                  </div>
                </div>
              ) : (
                <button
                  type="button"
                  disabled={isConnectingGoogle}
                  onClick={async () => {
                    setIsConnectingGoogle(true);
                    try {
                      await connectGoogleWorkspaceOAuth("/faculty", user?.email);
                    } finally {
                      setIsConnectingGoogle(false);
                    }
                  }}
                  className="w-full py-2 px-2.5 rounded-xl bg-white text-[#141311] hover:bg-[#FAF8F5] text-[11px] font-bold flex items-center justify-center gap-2 transition cursor-pointer shadow-sm disabled:opacity-60"
                >
                  <svg className="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
                    <path fill="#4285F4" d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z" />
                    <path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z" />
                    <path fill="#FBBC05" d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z" />
                    <path fill="#EA4335" d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z" />
                  </svg>
                  <span>{isConnectingGoogle ? "Connecting..." : "Connect Google Workspace"}</span>
                </button>
              )}
            </div>

            {/* Workstation Navigation Tabs */}
            <nav className="space-y-1.5">
              <div className="text-[10px] font-bold text-white/40 uppercase tracking-wider px-3 mb-2">
                Workstation Tools
              </div>

              <button
                type="button"
                onClick={() => {
                  setActiveTab("overview");
                  setSidebarOpen(false);
                }}
                className={`w-full flex items-center justify-between px-4 py-2.5 rounded-2xl text-xs font-semibold transition-all cursor-pointer ${
                  activeTab === "overview"
                    ? "bg-white text-[#111113] font-bold shadow-md scale-101"
                    : "text-white/70 hover:text-white hover:bg-white/10"
                }`}
              >
                <div className="flex items-center space-x-2.5">
                  <LayoutDashboard className="w-4 h-4" />
                  <span>Overview</span>
                </div>
                <ChevronRight className={`w-3.5 h-3.5 transition-transform ${activeTab === "overview" ? "text-[#111113]" : "text-white/40"}`} />
              </button>

              <button
                type="button"
                onClick={() => {
                  setActiveTab("roster");
                  setSidebarOpen(false);
                }}
                className={`w-full flex items-center justify-between px-4 py-2.5 rounded-2xl text-xs font-semibold transition-all cursor-pointer ${
                  activeTab === "roster"
                    ? "bg-white text-[#111113] font-bold shadow-md scale-101"
                    : "text-white/70 hover:text-white hover:bg-white/10"
                }`}
              >
                <div className="flex items-center space-x-2.5">
                  <ClipboardList className="w-4 h-4" />
                  <span>Class Attendance</span>
                </div>
                <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full tabular-metrics ${activeTab === "roster" ? "bg-[#111113] text-white" : "bg-white/20 text-white"}`}>
                  {simulationSessions.length}
                </span>
              </button>

              <button
                type="button"
                onClick={() => {
                  setActiveTab("compliance");
                  setSidebarOpen(false);
                }}
                className={`w-full flex items-center justify-between px-4 py-2.5 rounded-2xl text-xs font-semibold transition-all cursor-pointer ${
                  activeTab === "compliance"
                    ? "bg-white text-[#111113] font-bold shadow-md scale-101"
                    : "text-white/70 hover:text-white hover:bg-white/10"
                }`}
              >
                <div className="flex items-center space-x-2.5">
                  <Scale className="w-4 h-4" />
                  <span>VTU Compliance</span>
                </div>
                <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${activeTab === "compliance" ? "bg-[#B0C58A] text-[#1E2810]" : "bg-[#FCE77A] text-[#2E2502]"}`}>
                  85%
                </span>
              </button>

              <button
                type="button"
                onClick={() => {
                  setActiveTab("terminal");
                  setSidebarOpen(false);
                }}
                className={`w-full flex items-center justify-between px-4 py-2.5 rounded-2xl text-xs font-semibold transition-all cursor-pointer ${
                  activeTab === "terminal"
                    ? "bg-white text-[#111113] font-bold shadow-md scale-101"
                    : "text-white/70 hover:text-white hover:bg-white/10"
                }`}
              >
                <div className="flex items-center space-x-2.5">
                  <Camera className="w-4 h-4" />
                  <span>Classroom Terminal</span>
                </div>
                <span className="w-2 h-2 rounded-full bg-[#B0C58A] shadow-[0_0_6px_rgba(176,197,138,0.8)]" />
              </button>

              <button
                type="button"
                onClick={() => {
                  setActiveTab("intelligence");
                  setSidebarOpen(false);
                }}
                className={`w-full flex items-center justify-between px-4 py-2.5 rounded-2xl text-xs font-semibold transition-all cursor-pointer ${
                  activeTab === "intelligence"
                    ? "bg-white text-[#111113] font-bold shadow-md scale-101"
                    : "text-white/70 hover:text-white hover:bg-white/10"
                }`}
              >
                <div className="flex items-center space-x-2.5">
                  <Bot className="w-4 h-4 text-[#FCE77A]" />
                  <span>AI Assistant</span>
                </div>
                <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${activeTab === "intelligence" ? "bg-[#FFCCD8] text-[#3B1724]" : "bg-white/10 text-white animate-pulse"}`}>
                  Active
                </span>
              </button>
            </nav>
          </div>

          {/* Sidebar Bottom: Quick Launch to Dedicated Fullscreen Assistant */}
          <div className="pt-6 border-t border-white/10 space-y-3">
            <Link
              href="/faculty/assistant"
              className="flex items-center justify-between w-full px-4 py-2.5 rounded-2xl bg-white/10 hover:bg-white/20 text-white text-xs font-semibold border border-white/10 transition-all shadow-xs group cursor-pointer"
            >
              <div className="flex items-center space-x-2">
                <Avatar size="sm" shape="circle" color="blue" blinking={true} className="!size-4" />
                <span>Fullscreen Assistant</span>
              </div>
              <ExternalLink className="w-3.5 h-3.5 text-white/50 group-hover:translate-x-0.5 transition-transform" />
            </Link>

            <div className="text-[10px] text-white/40 text-center font-mono">
              MITT &bull; Dept. of CSE (AI & ML) &bull; v2.4
            </div>
          </div>
        </aside>

        {/* ========================================================================= */}
        {/* MAIN WORKSTATION CANVAS (INTELLY STYLE)                                   */}
        {/* ========================================================================= */}
        <main className="flex-1 min-w-0 space-y-6">
          {/* Header Row: Intelly Editorial Greeting */}
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-2">
            <div>
              <h1 className="font-display text-2xl sm:text-3xl lg:text-[38px] font-bold tracking-[-0.028em] text-[#141416] leading-tight">
                Good morning,{" "}
                <span className="font-serif italic font-normal text-[#463F34]">
                  {user?.fullName || "Faculty"}
                </span>
              </h1>
              <p className="text-xs sm:text-sm text-[#6E685F] font-medium mt-1">
                {timetableSlot?.isLiveNow ? timetableSlot.statusDescription : "Section 5A • Sem 5 CSE (AI & ML)"} &bull; Room CS-502
              </p>
            </div>

            {/* Top Search Pill */}
            <div className="relative w-full md:w-64 shrink-0">
              <Search className="w-3.5 h-3.5 text-stone-400 absolute left-3.5 top-3 pointer-events-none" />
              <input
                type="text"
                placeholder="Search student name or USN..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full rounded-full bg-white border border-[#EAE2D3] pl-9 pr-4 py-2 text-xs font-medium text-[#141416] placeholder:text-stone-400 shadow-2xs focus:outline-none focus:ring-2 focus:ring-[#141416] min-h-[38px]"
              />
            </div>
          </div>

          {/* ======================================================================= */}
          {/* 4 SIGNATURE INTELLY NEO-BENTO METRIC CARDS                              */}
          {/* ======================================================================= */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
            {/* CARD 1: SUNNY GOLDEN OCHRE (#FCE77A) */}
            <div className="bento-card-yellow p-4 sm:p-5 relative overflow-hidden flex flex-col justify-between min-h-[126px] sm:min-h-[140px] group transition-transform hover:-translate-y-0.5">
              <div className="relative z-10">
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[10px] sm:text-[11px] font-black uppercase tracking-wider text-[#2E2502]/80">
                    Students
                  </span>
                  <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#2E2502]/10 text-[#2E2502]">
                    Sec 5A
                  </span>
                </div>
                <div className="text-2xl sm:text-4xl font-black tracking-tight text-[#2E2502] mt-2">
                  {totalCountDisplay} <span className="text-sm sm:text-lg font-bold">Total</span>
                </div>
              </div>

              {/* Decorative Bar Chart Accents */}
              <div className="flex items-end space-x-1.5 mt-3 pt-2 relative z-10">
                <div className="w-2 h-3.5 sm:w-2.5 sm:h-4 bg-[#2E2502]/30 rounded-t" />
                <div className="w-2 h-5 sm:w-2.5 sm:h-7 bg-[#2E2502]/50 rounded-t" />
                <div className="w-2 h-8 sm:w-2.5 sm:h-10 bg-[#2E2502] rounded-t" />
                <div className="w-2 h-4 sm:w-2.5 sm:h-5 bg-[#2E2502]/40 rounded-t" />
                <div className="w-2 h-6 sm:w-2.5 sm:h-8 bg-[#2E2502]/60 rounded-t" />
                <span className="text-[10px] font-bold text-[#2E2502]/80 ml-1.5 hidden sm:inline">Enrolled</span>
              </div>

              <div className="absolute -right-3 -top-3 w-16 h-16 rounded-full bg-[#2E2502]/5 pointer-events-none" />
            </div>

            {/* CARD 2: SOFT BLOSSOM ROSE (#FFCCD8) */}
            <div className="bento-card-rose p-4 sm:p-5 relative overflow-hidden flex flex-col justify-between min-h-[126px] sm:min-h-[140px] group transition-transform hover:-translate-y-0.5">
              <div className="relative z-10">
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[10px] sm:text-[11px] font-black uppercase tracking-wider text-[#3B1724]/80">
                    Present
                  </span>
                  <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#3B1724]/10 text-[#3B1724]">
                    Live
                  </span>
                </div>
                <div className="text-2xl sm:text-4xl font-black tracking-tight text-[#3B1724] mt-2">
                  {attendedCountDisplay} <span className="text-sm sm:text-lg font-bold">In Class</span>
                </div>
              </div>

              <div className="relative z-10 mt-3 pt-2 text-[10px] sm:text-[11px] font-semibold text-[#3B1724]/90 flex items-center justify-between gap-1">
                <span>{absentCountDisplay} absent</span>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-white/40 hidden sm:inline">
                  CS-502
                </span>
              </div>

              <div className="absolute -right-4 -bottom-4 w-20 h-20 rounded-full bg-[#3B1724]/5 pointer-events-none" />
            </div>

            {/* CARD 3: EARTHY SAGE GREEN (#B0C58A) */}
            <div className="bento-card-sage p-4 sm:p-5 relative overflow-hidden flex flex-col justify-between min-h-[126px] sm:min-h-[140px] group transition-transform hover:-translate-y-0.5">
              <div className="relative z-10">
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[10px] sm:text-[11px] font-black uppercase tracking-wider text-[#1E2810]/80">
                    VTU 85%
                  </span>
                  <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#1E2810]/10 text-[#1E2810]">
                    &ge; 85%
                  </span>
                </div>
                <div className="text-2xl sm:text-4xl font-black tracking-tight text-[#1E2810] mt-2">
                  {compliancePctDisplay}
                </div>
              </div>

              <div className="relative z-10 mt-3 pt-2 text-[10px] sm:text-[11px] font-semibold text-[#1E2810]/90 flex items-center justify-between tabular-metrics">
                <span className="truncate">
                  {cohortTelemetry
                    ? `${cohortTelemetry.compliant_count} clear • ${cohortTelemetry.condonation_count} low`
                    : "Class average"}
                </span>
              </div>

              <div className="absolute -right-3 -top-3 w-16 h-16 rounded-full bg-[#1E2810]/5 pointer-events-none" />
            </div>

            {/* CARD 4: PASTEL STEEL SKY BLUE (#A2BDDB) */}
            <div className="bento-card-sky p-4 sm:p-5 relative overflow-hidden flex flex-col justify-between min-h-[126px] sm:min-h-[140px] group transition-transform hover:-translate-y-0.5 tabular-metrics">
              <div className="relative z-10">
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[10px] sm:text-[11px] font-black uppercase tracking-wider text-[#122336]/80">
                    Door Camera
                  </span>
                  <span className="w-2.5 h-2.5 rounded-full bg-[#1E2810]" />
                </div>
                <div className="text-xl sm:text-3xl font-black tracking-tight text-[#122336] mt-2">
                  Ready
                </div>
              </div>

              <div className="relative z-10 mt-3 pt-2 text-[10px] sm:text-[11px] font-semibold text-[#122336]/90 flex items-center justify-between gap-1">
                <span className="hidden sm:inline">Room CS-502</span>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-white/40 truncate">
                  {pendingConflictCount} conflicts
                </span>
              </div>

              <div className="absolute -right-3 -top-3 w-16 h-16 rounded-full bg-[#122336]/5 pointer-events-none" />
            </div>
          </div>

          {/* ======================================================================= */}
          {/* TAB 1: OVERVIEW & TELEMETRY (SPLIT WITH RIGHT SCHEDULE COLUMN)          */}
          {/* ======================================================================= */}
          {activeTab === "overview" && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 animate-fade-in">
              {/* Left 2 Cols: Today's Live Class Attendance Directly on Overview */}
              <div className="lg:col-span-2 space-y-4">
                <div className="card-cream p-5 sm:p-6 space-y-4">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-[#EDE5D8]">
                    <div>
                      <h3 className="font-extrabold text-base sm:text-lg text-[#111113] flex items-center gap-2">
                        <ClipboardList className="w-5 h-5 text-stone-800" />
                        <span>
                          Today&apos;s Class Attendance &bull;{" "}
                          {selectedOverviewDate.toLocaleDateString("en-US", {
                            weekday: "short",
                            month: "short",
                            day: "numeric",
                          })}
                        </span>
                      </h3>
                      <p className="text-xs text-stone-500 mt-0.5 tabular-metrics">
                        {activeSimulationSession
                          ? `${activeSimulationSession.subject_code} (${activeSimulationSession.subject_name}) • ${activeSimulationSession.start_time.slice(0, 5)}–${activeSimulationSession.end_time.slice(0, 5)}`
                          : overviewDaySessions.length > 0
                          ? "Pick a conducted period below"
                          : "No classes conducted yet for this date"}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {activeSimulationSession && /^[0-9a-f]{8}-/i.test(activeSimulationSession.session_id) && activeSimulationSession.session_date >= "2026-12-01" && (
                        <button
                          type="button"
                          onClick={() => void handleFinalizeSession(activeSimulationSession.session_id)}
                          disabled={isFinalizingSession}
                          className="px-3 py-1.5 rounded-full text-xs font-bold bg-[#141416] text-white hover:bg-stone-800 disabled:opacity-50 cursor-pointer"
                          title="Mark remaining unmarked enrolled students as ABSENT"
                        >
                          {isFinalizingSession ? "Finalizing..." : "Finalize Period"}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => setActiveTab("roster")}
                        className="dynamic-island-pill px-3.5 py-1.5 text-xs font-bold flex items-center space-x-1.5 cursor-pointer"
                      >
                        <Download className="w-3.5 h-3.5 text-[#FCE77A]" />
                        <span>Full History &amp; CSV</span>
                      </button>
                    </div>
                  </div>

                  {/* Quick Clickable Period Pills for Selected Day (Zero Dropdown Hunting) */}
                  {overviewDaySessions.length > 0 && (
                    <div className="flex flex-wrap items-center gap-2">
                      {overviewDaySessions.map((sess) => {
                        const isPicked = sess.session_id === selectedSimulationSessionId;
                        return (
                          <button
                            key={sess.session_id}
                            type="button"
                            onClick={() => setSelectedSimulationSessionId(sess.session_id)}
                            className={`px-3 py-1.5 rounded-2xl text-xs font-bold border transition-all cursor-pointer ${
                              isPicked
                                ? "bg-[#141416] text-white border-[#141416] shadow-xs"
                                : "bg-[#FCFBF7] text-[#111113] border-[#EADBCA] hover:border-[#141416]"
                            }`}
                          >
                            <span className="font-mono">{sess.start_time.slice(0, 5)}</span>
                            <span className="mx-1.5 opacity-60">&bull;</span>
                            <span>{sess.subject_code}</span>
                          </button>
                        );
                      })}
                    </div>
                  )}

                  {/* Quick Present / Absent Filter Pills */}
                  {directMarkBanner && (
                    <div
                      className={`px-3.5 py-2 rounded-2xl text-xs font-bold border ${
                        directMarkBanner.tone === "ok"
                          ? "bg-[#EFF7EB] text-[#224A16] border-[#C9E2BF]"
                          : "bg-[#FFCCD8]/50 text-[#3B1724] border-[#F0A4B8]"
                      }`}
                    >
                      {directMarkBanner.text}
                    </div>
                  )}
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {(["ALL", "ABSENT", "PRESENT"] as const).map((mode) => {
                        const active = overviewStatusFilter === mode;
                        const label =
                          overviewDaySessions.length === 0
                            ? mode === "ALL"
                              ? "All (0)"
                              : mode === "ABSENT"
                              ? "Absent (0)"
                              : "Present (0)"
                            : mode === "ALL"
                            ? `All (${simulationRoster.length})`
                            : mode === "ABSENT"
                            ? `Absent (${simulationAbsentCount})`
                            : `Present (${simulationPresentCount})`;
                        return (
                          <button
                            key={mode}
                            type="button"
                            onClick={() => setOverviewStatusFilter(mode)}
                            className={`px-3 py-1.5 rounded-full text-xs font-bold border transition-all cursor-pointer ${
                              active
                                ? mode === "ABSENT"
                                  ? "bg-[#FFCCD8] text-[#3B1724] border-[#FFCCD8]"
                                  : mode === "PRESENT"
                                  ? "bg-[#B0C58A] text-[#1E2810] border-[#B0C58A]"
                                  : "bg-[#FCE77A] text-[#2E2502] border-[#FCE77A]"
                                : "bg-white text-stone-700 border-[#EADBCA] hover:bg-stone-50"
                            }`}
                          >
                            {label}
                          </button>
                        );
                      })}
                    </div>
                    <span className="text-[11px] font-semibold text-stone-500">
                      Showing {displayedOverviewRoster.length} student{displayedOverviewRoster.length === 1 ? "" : "s"}
                    </span>
                  </div>

                  {/* Direct Student List Capsules on Overview */}
                  <div className="space-y-2 max-h-[640px] overflow-y-auto pr-1">
                    {isLoadingSimulation && overviewDaySessions.length > 0 && simulationRoster.length === 0 ? (
                      <div className="p-12 text-center text-stone-500 flex flex-col items-center justify-center space-y-2">
                        <Loader2 className="w-6 h-6 animate-spin text-stone-800" />
                        <p className="text-xs font-bold">Loading today&apos;s live student attendance...</p>
                      </div>
                    ) : overviewDaySessions.length === 0 ? (
                      <div className="p-10 text-center text-stone-500 bg-[#FCFBF7] rounded-2xl border border-[#EDE5D8] space-y-2">
                        <Clock className="w-7 h-7 text-stone-400 mx-auto" />
                        <p className="font-bold text-[#111113] text-sm">
                          No conducted classes recorded on {selectedOverviewIso} yet
                        </p>
                        <p className="text-xs text-stone-500">
                          Click Tuesday Dec 1 or an earlier weekday in the calendar to view conducted classes, or use Biometric Check-in when a period begins.
                        </p>
                      </div>
                    ) : displayedOverviewRoster.length === 0 ? (
                      <div className="p-10 text-center text-stone-500 bg-[#FCFBF7] rounded-2xl border border-[#EDE5D8] space-y-1">
                        <Users className="w-7 h-7 text-stone-400 mx-auto" />
                        <p className="font-bold text-[#111113] text-sm">No students match the active filter</p>
                      </div>
                    ) : (
                      displayedOverviewRoster.map((student, idx) => {
                        const isPresent = student.status === "PRESENT" || student.status === "LATE";
                        const isExcused = student.status === "EXCUSED";
                        const isUnrecorded = student.status === "UNRECORDED";
                        const canDirectMark = Boolean(
                          student.session_id &&
                            /^[0-9a-f]{8}-/i.test(student.session_id) &&
                            student.student_id &&
                            /^[0-9a-f]{8}-/i.test(student.student_id)
                        );

                        return (
                          <div
                            key={student.record_id}
                            className="capsule-row px-3.5 py-2.5 !rounded-2xl md:!rounded-full flex flex-col md:flex-row md:items-center justify-between gap-2"
                          >
                            <div className="flex items-center space-x-2.5 min-w-0">
                              <div
                                className={`w-8 h-8 rounded-full flex items-center justify-center font-black text-xs shadow-xs shrink-0 ${PASTEL_AVATAR_CLASSES[idx % 4]}`}
                              >
                                {student.student_name ? student.student_name[0] : "S"}
                              </div>
                              <div className="min-w-0">
                                <div className="font-extrabold text-[13px] text-[#141416] flex items-center gap-1.5 min-w-0">
                                  <span className="truncate">{student.student_name}</span>
                                  <span className="font-mono text-[10px] px-2 py-0.5 rounded-full bg-stone-100 text-stone-700 font-semibold border border-[#EAE2D3] shrink-0">
                                    {student.usn}
                                  </span>
                                </div>
                                <div className="flex flex-wrap items-center gap-1 text-[10px] text-stone-500 mt-0.5 font-medium">
                                  <span className="px-1.5 py-0.5 rounded-full bg-[#EDE5D8]/55 text-stone-700 font-semibold">
                                    VTU 2022 Verified
                                  </span>
                                  {student.check_in_time && (isPresent || isExcused) && (
                                    <span className="px-1.5 py-0.5 rounded-full bg-[#C3D28E]/35 text-[#212B10] font-bold">
                                      In:{" "}
                                      {new Date(student.check_in_time).toLocaleTimeString("en-IN", {
                                        timeZone: "Asia/Kolkata",
                                        hour: "2-digit",
                                        minute: "2-digit",
                                      })}
                                    </span>
                                  )}
                                  {student.check_out_time && (
                                    <span className="px-1.5 py-0.5 rounded-full bg-[#FEF8E8] text-[#694E0B] border border-[#F3D66B]/60 font-bold">
                                      Out:{" "}
                                      {new Date(student.check_out_time).toLocaleTimeString("en-IN", {
                                        timeZone: "Asia/Kolkata",
                                        hour: "2-digit",
                                        minute: "2-digit",
                                      })}
                                      {student.stay_duration_minutes != null ? ` (${Math.round(student.stay_duration_minutes)}m)` : ""}
                                    </span>
                                  )}
                                  {(student.exit_count ?? 0) > 2 && (
                                    <span className="px-1.5 py-0.5 rounded-full bg-[#FFCCD8]/70 text-[#3B1724] font-bold">
                                      &gt;2 Exits
                                    </span>
                                  )}
                                  <span className="px-1.5 py-0.5 rounded-full bg-[#A7C7EA]/35 text-[#13263A] font-semibold">
                                    Timetable Slot
                                  </span>
                                </div>
                              </div>
                            </div>

                            <div className="flex flex-wrap md:flex-nowrap items-center gap-1.5 shrink-0 self-end md:self-center whitespace-nowrap">
                              {student.is_checked_out && student.status !== "ABSENT" && (
                                <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#FEF8E8] text-[#854D0E] border border-[#F3D66B]">
                                  Checked Out ({student.exit_count || 1}x)
                                </span>
                              )}
                              {student.status === "CONFLICT_REVIEW" && (
                                <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#FEF8E8] text-[#9A3412] border border-[#FDBA74]">
                                  Early Exit
                                </span>
                              )}
                              {canDirectMark ? (
                                <div className="inline-flex items-center rounded-full bg-[#FAF5EC] border border-[#EADBCA] p-0.5">
                                  {(["PRESENT", "ABSENT", "EXCUSED"] as AttendanceStatus[]).map((st) => {
                                    const isActive = student.status === st;
                                    const isBusy = directMarkingKey === `${student.session_id}:${student.student_id}`;
                                    const shortLabel = st === "PRESENT" ? "Present" : st === "ABSENT" ? "Absent" : "Excused";
                                    return (
                                      <button
                                        key={st}
                                        type="button"
                                        disabled={isBusy}
                                        onClick={() => void handleDirectMarkAttendance(student.session_id, student.student_id, st)}
                                        title={`Mark ${st}`}
                                        className={`px-2 py-0.5 rounded-full text-[11px] font-bold transition-colors cursor-pointer disabled:opacity-50 ${
                                          isActive
                                            ? st === "PRESENT"
                                              ? "bg-[#B0C58A] text-[#1E2810]"
                                              : st === "ABSENT"
                                              ? "bg-[#FFCCD8] text-[#3B1724]"
                                              : "bg-[#FCE77A] text-[#2E2502]"
                                            : "text-stone-600 hover:bg-white"
                                        }`}
                                      >
                                        {shortLabel}
                                      </button>
                                    );
                                  })}
                                </div>
                              ) : isPresent ? (
                                <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-[#B0C58A]/40 text-[#1E2810] border border-[#B0C58A]">
                                  <CheckCircle2 className="w-3 h-3" />
                                  <span>Present</span>
                                </span>
                              ) : isExcused ? (
                                <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-[#FCE77A]/60 text-[#2E2502] border border-[#E2C048]">
                                  <span>Excused</span>
                                </span>
                              ) : isUnrecorded ? (
                                <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-stone-100 text-stone-600 border border-stone-200">
                                  <span>Unmarked</span>
                                </span>
                              ) : (
                                <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-[#FFCCD8]/60 text-[#3B1724] border border-[#FFCCD8]">
                                  <XCircle className="w-3 h-3" />
                                  <span>Absent</span>
                                </span>
                              )}

                              {biometricUsns.has((student.usn || "").toUpperCase()) ? (
                                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-600" />
                                  <span>Enrolled</span>
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium text-stone-500 bg-stone-100 border border-stone-200">
                                  <span className="w-1.5 h-1.5 rounded-full bg-stone-400" />
                                  <span>Pending</span>
                                </span>
                              )}

                              <button
                                type="button"
                                onClick={() =>
                                  handleOpenProposal(
                                    {
                                      studentId: student.student_id,
                                      usn: student.usn,
                                      fullName: student.student_name,
                                      status: isPresent ? "PRESENT" : "ABSENT",
                                    },
                                    student.session_id
                                  )
                                }
                                className="dynamic-island-pill px-2.5 py-1 text-[10px] font-bold cursor-pointer"
                              >
                                Edit
                              </button>
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>
              </div>

              {/* Right 1 Col: Interactive Week Picker, Day Schedule & Subjects */}
              <div className="space-y-6">
                <div className="card-cream p-5 space-y-4">
                  <div className="flex items-center justify-between border-b border-[#EDE5D8] pb-3">
                    <span className="font-black text-sm text-[#111113] flex items-center space-x-1.5">
                      <Calendar className="w-4 h-4 text-stone-500" />
                      <span>
                        {selectedOverviewDate.toLocaleDateString("en-US", { month: "long", year: "numeric" })}
                      </span>
                    </span>
                    <span className="text-[11px] font-bold text-stone-500">Sec 5A</span>
                  </div>

                  {/* Interactive 7-Day Selector Around Selected IST Date */}
                  <div className="grid grid-cols-7 gap-1 text-center text-xs font-semibold tabular-metrics">
                    {Array.from({ length: 7 }).map((_, offsetIdx) => {
                      const istToday = getCurrentISTDate();
                      const dayOfWeek = istToday.getDay();
                      const mondayOffset = dayOfWeek === 0 ? -6 : 1 - dayOfWeek;
                      const dayDate = new Date(istToday);
                      dayDate.setDate(istToday.getDate() + mondayOffset + offsetIdx);
                      const isSelected = dayDate.toDateString() === selectedOverviewDate.toDateString();
                      const isToday = dayDate.toDateString() === istToday.toDateString();
                      const weekdayShort = ["SU", "MO", "TU", "WE", "TH", "FR", "SA"][dayDate.getDay()];

                      return (
                        <button
                          key={dayDate.toISOString()}
                          type="button"
                          onClick={() => {
                            setSelectedOverviewDate(dayDate);
                            const pickedIso = `${dayDate.getFullYear()}-${String(dayDate.getMonth() + 1).padStart(2, "0")}-${String(dayDate.getDate()).padStart(2, "0")}`;
                            const matching = simulationSessions.filter((s) => s.session_date === pickedIso);
                            if (matching.length > 0) {
                              setSelectedSimulationSessionId(matching[matching.length - 1].session_id);
                            }
                          }}
                          className={`p-1.5 rounded-2xl flex flex-col items-center gap-1 transition-all cursor-pointer ${
                            isSelected
                              ? "bg-[#111113] text-white font-black shadow-xs"
                              : isToday
                              ? "bg-[#FCE77A] text-[#2E2502] font-black"
                              : "text-stone-600 hover:bg-[#FAF5EC]"
                          }`}
                        >
                          <span className="text-[9px] opacity-70">{weekdayShort}</span>
                          <span>{dayDate.getDate()}</span>
                        </button>
                      );
                    })}
                  </div>

                  <button
                    type="button"
                    onClick={() => setActiveTab("roster")}
                    className="dynamic-island-pill w-full py-2.5 text-xs font-bold flex items-center justify-center space-x-1.5 cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Open Full Class Sheet</span>
                  </button>
                </div>

                {/* Live Selected-Weekday Lecture Schedule */}
                <div className="card-cream p-5 space-y-3">
                  <div className="flex items-center justify-between border-b border-[#EDE5D8] pb-2">
                    <span className="font-black text-xs uppercase tracking-wider text-[#111113] flex items-center space-x-1.5">
                      <Clock className="w-3.5 h-3.5 text-stone-500" />
                      <span>
                        {selectedOverviewDate.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" })} Schedule
                      </span>
                    </span>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#B0C58A] text-[#1E2810]">
                      Room CS-502
                    </span>
                  </div>

                  <div className="space-y-2 pt-1 tabular-metrics">
                    {overviewScheduleItems.length === 0 ? (
                      <div className="p-3 rounded-2xl bg-[#FCFBF7] border border-[#EADBCA] text-xs text-stone-500 text-center">
                        No scheduled classes for this date. Use &ldquo;Extra Class / Kiosk&rdquo; or Admin Timetable to add one.
                      </div>
                    ) : (
                      overviewScheduleItems.map((item, idx) => {
                        const badgeColors = ["#FCE77A", "#FFCCD8", "#A2BDDB", "#B0C58A"];
                        const simSession = item.simSession;
                        const isSelected = Boolean(simSession && simSession.session_id === selectedSimulationSessionId);

                        return (
                          <button
                            key={item.key}
                            type="button"
                            disabled={!simSession}
                            onClick={() => {
                              if (simSession) setSelectedSimulationSessionId(simSession.session_id);
                            }}
                            className={`w-full text-left p-2.5 rounded-2xl border flex items-center justify-between text-xs gap-2 transition-all ${
                              isSelected
                                ? "bg-[#FAF5EC] border-[#111113] cursor-pointer"
                                : simSession
                                ? "bg-[#FCFBF7] border-[#EADBCA] hover:border-[#111113] cursor-pointer"
                                : "bg-[#FCFBF7] border-[#EADBCA]"
                            }`}
                          >
                            <div className="flex items-center space-x-2 min-w-0">
                              <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: badgeColors[idx % 4] }} />
                              <div className="min-w-0">
                                <div className="font-bold text-[#111113] truncate">
                                  {item.subjectCode} {item.subjectName}
                                </div>
                                <div className="text-[10px] text-stone-500 truncate">
                                  {item.startTime} &ndash; {item.endTime} &bull; {item.facultyName}
                                </div>
                              </div>
                            </div>
                            <span
                              className={`text-[10px] font-bold px-2 py-0.5 rounded-full shrink-0 ${
                                item.phase === "LIVE"
                                  ? "bg-[#111113] text-[#FCE77A]"
                                  : item.phase === "CONDUCTED"
                                  ? "bg-[#B0C58A]/35 text-[#1E2810]"
                                  : item.phase === "UPCOMING"
                                  ? "bg-[#FCE77A]/55 text-[#2E2502]"
                                  : "bg-[#EDE5D8] text-stone-600"
                              }`}
                            >
                              {item.phase === "LIVE"
                                ? "Live Now"
                                : item.phase === "CONDUCTED"
                                ? "Conducted"
                                : item.phase === "UPCOMING"
                                ? "Upcoming"
                                : "Ended"}
                            </span>
                          </button>
                        );
                      })
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* ======================================================================= */}
          {/* TAB 2: SESSION ATTENDANCE ROSTER (INTELLY "PATIENT'S LIST" CAPSULES)     */}
          {/* ======================================================================= */}
          {activeTab === "roster" && (
            <div className="space-y-6 animate-fade-in">
              {/* Roster Controls Card */}
              <div className="card-cream p-6 space-y-5">
                <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4">
                  <div>
                    <h2 className="text-xl font-black text-[#111113] flex items-center space-x-2">
                      <ClipboardList className="w-5 h-5 text-stone-800" />
                      <span>Class Attendance Sheet</span>
                    </h2>
                    <p className="text-xs text-stone-500 mt-0.5 tabular-metrics">
                      {simulationSessions.length} classes &bull; 64 students &mdash; select any session to view or update attendance
                    </p>
                  </div>

                  {/* Mode Toggle & Export */}
                  <div className="flex flex-wrap items-center gap-2">
                    <div className="flex items-center bg-[#EDE5D8]/50 p-1 rounded-full border border-[#EADBCA]">
                      <button
                        type="button"
                        onClick={() => setSourceMode("UNIFIED_HISTORY")}
                        className={`px-3.5 py-1.5 rounded-full text-xs font-bold transition-all cursor-pointer tabular-metrics ${
                          sourceMode === "UNIFIED_HISTORY"
                            ? "bg-[#111113] text-white shadow-xs"
                            : "text-stone-600 hover:text-[#111113]"
                        }`}
                      >
                        Classroom Records ({simulationSessions.length})
                      </button>
                      <button
                        type="button"
                        onClick={() => setSourceMode("LIVE_CLOUD")}
                        className={`px-3.5 py-1.5 rounded-full text-xs font-bold transition-all cursor-pointer tabular-metrics ${
                          sourceMode === "LIVE_CLOUD"
                            ? "bg-[#111113] text-white shadow-xs"
                            : "text-stone-600 hover:text-[#111113]"
                        }`}
                      >
                        Active Terminal ({sessions.length})
                      </button>
                    </div>

                    <button
                      type="button"
                      onClick={() => setExtraClassModalOpen(true)}
                      className="dynamic-island-pill px-4 py-2 text-xs font-bold flex items-center space-x-1.5 cursor-pointer bg-[#141416] text-white"
                      title="Schedule an extra/weekend class or switch Kiosk to a subject"
                    >
                      <Plus className="w-3.5 h-3.5 text-[#FFC837]" />
                      <span>Extra Class / Kiosk</span>
                    </button>

                    {kioskBanner && (
                      <span
                        className={`px-3 py-1.5 rounded-full text-[11px] font-bold border ${
                          kioskBanner.isStandby
                            ? "bg-amber-50 text-amber-800 border-amber-200"
                            : "bg-emerald-50 text-emerald-800 border-emerald-200"
                        }`}
                      >
                        Kiosk: {kioskBanner.isStandby ? "Standby" : kioskBanner.subjectCode}
                      </span>
                    )}

                    <a
                      href={`/api/v1/hermes/simulation/export?session_id=${encodeURIComponent(selectedSimulationSessionId || "")}`}
                      download
                      className="dynamic-island-pill px-4 py-2 text-xs font-bold flex items-center space-x-1.5 cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" />
                      <span>Export CSV</span>
                    </a>
                  </div>
                </div>

                {/* Subject & Session Selectors */}
                {isSimulation ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 pt-3 border-t border-[#EDE5D8]">
                    <div className="space-y-1">
                      <label className="text-[10px] font-black text-stone-500 uppercase tracking-wider block">
                        Subject Code
                      </label>
                      <div className="relative">
                        <select
                          value={selectedSimulationSubject}
                          onChange={(e) => {
                            const newSub = e.target.value;
                            setSelectedSimulationSubject(newSub);
                            const matching = newSub === "ALL"
                              ? simulationSessions.filter((s) => s.session_id !== "60000001-0000-0000-0000-000000000002")
                              : simulationSessions.filter((s) => s.subject_code === newSub && s.session_id !== "60000001-0000-0000-0000-000000000002");
                            if (matching.length > 0) {
                              setSelectedSimulationSessionId(matching[matching.length - 1].session_id);
                            }
                          }}
                          className="appearance-none w-full bg-white border border-[#EADBCA] rounded-2xl px-4 py-2 text-xs font-bold text-[#111113] focus:outline-none focus:ring-2 focus:ring-[#111113] shadow-2xs cursor-pointer"
                        >
                          {simulationSubjects.map((sub) => (
                            <option key={sub} value={sub}>
                              {sub === "ALL" ? `All Subjects (${simulationSessions.length} Sessions)` : sub}
                            </option>
                          ))}
                        </select>
                        <ChevronDown className="w-4 h-4 text-stone-400 absolute right-3 top-2.5 pointer-events-none" />
                      </div>
                    </div>

                    <div className="space-y-1 sm:col-span-1 lg:col-span-2">
                      <label className="text-[10px] font-black text-stone-500 uppercase tracking-wider block">
                        Conducted Lecture Session
                      </label>
                      <div className="relative">
                        <select
                          value={selectedSimulationSessionId}
                          onChange={(e) => setSelectedSimulationSessionId(e.target.value)}
                          className="appearance-none w-full bg-white border border-[#EADBCA] rounded-2xl px-4 py-2 text-xs font-bold text-[#111113] focus:outline-none focus:ring-2 focus:ring-[#111113] shadow-2xs cursor-pointer truncate"
                        >
                          <option value="">-- Select a Conducted Lecture Session from {filteredSimulationSessions.length} Records --</option>
                          {filteredSimulationSessions.length === 0 ? (
                            <option value="">No recorded sessions found</option>
                          ) : (
                            filteredSimulationSessions
                              .filter((s) => s.session_id !== "60000001-0000-0000-0000-000000000002")
                              .map((s) => (
                                <option key={s.session_id} value={s.session_id}>
                                  {s.session_date} ({s.start_time.slice(0, 5)}–{s.end_time.slice(0, 5)}) &bull; {s.subject_code} &bull; {s.faculty_name}
                                </option>
                              ))
                          )}
                        </select>
                        <ChevronDown className="w-4 h-4 text-stone-400 absolute right-3 top-2.5 pointer-events-none" />
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 pt-3 border-t border-[#EDE5D8]">
                    <div className="space-y-1">
                      <label className="text-[10px] font-black text-stone-500 uppercase tracking-wider block">
                        Live Offering
                      </label>
                      <div className="relative">
                        <select
                          value={selectedOfferingId}
                          onChange={(e) => setSelectedOfferingId(e.target.value)}
                          className="appearance-none w-full bg-white border border-[#EADBCA] rounded-2xl px-4 py-2 text-xs font-bold text-[#111113] focus:outline-none focus:ring-2 focus:ring-[#111113] shadow-2xs cursor-pointer"
                        >
                          {(courses.length > 0 ? courses : CANONICAL_COURSES).map((c) => (
                            <option key={c.offering_id} value={c.offering_id}>
                              {c.code} &bull; {c.name}
                            </option>
                          ))}
                        </select>
                        <ChevronDown className="w-4 h-4 text-stone-400 absolute right-3 top-2.5 pointer-events-none" />
                      </div>
                    </div>

                    <div className="space-y-1 sm:col-span-1 lg:col-span-2">
                      <label className="text-[10px] font-black text-stone-500 uppercase tracking-wider block">
                        Live Cloud Lecture Session
                      </label>
                      <div className="flex flex-wrap items-center gap-2">
                        <div className="relative flex-1 min-w-[220px]">
                          <select
                            value={selectedSessionId}
                            onChange={(e) => setSelectedSessionId(e.target.value)}
                            className="appearance-none w-full bg-white border border-[#EADBCA] rounded-2xl px-4 py-2 text-xs font-bold text-[#111113] focus:outline-none focus:ring-2 focus:ring-[#111113] shadow-2xs cursor-pointer truncate"
                          >
                            {sessions.length === 0 ? (
                              <option value="">No live lecture sessions logged for this offering</option>
                            ) : (
                              sessions.map((s) => (
                                <option key={s.session_id} value={s.session_id}>
                                  {s.session_date} &bull; {s.status}
                                </option>
                              ))
                            )}
                          </select>
                          <ChevronDown className="w-4 h-4 text-stone-400 absolute right-3 top-2.5 pointer-events-none" />
                        </div>
                        {selectedSessionId && (
                          <button
                            type="button"
                            onClick={() => void handleFinalizeSession(selectedSessionId)}
                            disabled={isFinalizingSession}
                            className="px-3.5 py-2 rounded-2xl text-xs font-bold bg-[#141416] text-white hover:bg-stone-800 disabled:opacity-50 cursor-pointer shrink-0"
                            title="Mark all unmarked enrolled students in this period as ABSENT and finalize"
                          >
                            {isFinalizingSession ? "Finalizing..." : "Finalize Period"}
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                )}

                {/* Filter & Counter Bar */}
                <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 pt-2">
                  <div className="flex items-center space-x-2">
                    <button
                      type="button"
                      onClick={() => setFilterShortageOnly(!filterShortageOnly)}
                      className={`flex items-center space-x-1.5 px-4 py-1.5 rounded-full text-xs font-bold border transition-all cursor-pointer ${
                        filterShortageOnly
                          ? "bg-[#FFCCD8] text-[#3B1724] border-[#FFCCD8]"
                          : "bg-white text-stone-700 border-[#EADBCA] hover:bg-stone-50"
                      }`}
                    >
                      <Filter className="w-3.5 h-3.5" />
                      <span>{filterShortageOnly ? "Showing Absentees" : "Filter Absentees"}</span>
                    </button>

                    <span className="text-xs font-semibold text-stone-500">
                      Showing {displayedSimulationRoster.length} of {simulationRoster.length || 64} students
                    </span>
                  </div>

                  <div className="text-xs font-bold text-stone-600">
                    Active Session: <span className="font-mono text-[#111113]">{activeSimulationSession?.subject_code || "BCS 501"}</span>
                  </div>
                </div>
              </div>

              {/* Students Roster List */}
              {!isSimulation ? (
                <div className="space-y-2.5">
                  {roster.length === 0 ? (
                    <div className="card-cream p-12 text-center text-stone-500 space-y-2">
                      <Users className="w-8 h-8 text-stone-400 mx-auto" />
                      <p className="font-bold text-[#111113] text-sm">No provisioned students linked in this live offering section yet</p>
                      <p className="text-xs text-stone-500">Switch back to Classroom Records to inspect the full 64-student class list.</p>
                    </div>
                  ) : (
                    roster.map((student, idx) => (
                      <div key={student.studentId || idx} className="capsule-row p-4 md:p-3 md:px-5 flex flex-col md:flex-row md:items-center justify-between gap-3">
                        <div className="flex items-start md:items-center space-x-3.5 min-w-0">
                          <div className={`w-10 h-10 rounded-2xl md:rounded-full flex items-center justify-center font-black text-xs shadow-xs shrink-0 ${PASTEL_AVATAR_CLASSES[idx % 4]}`}>
                            {student.fullName ? student.fullName[0] : "S"}
                          </div>
                          <div className="min-w-0">
                            <div className="font-extrabold text-sm text-[#141416] flex flex-wrap items-center gap-2">
                              <span className="truncate">{student.fullName}</span>
                              <span className="font-mono text-xs px-2.5 py-0.5 rounded-full bg-stone-100 text-stone-700 font-semibold border border-[#EAE2D3]">
                                {student.usn}
                              </span>
                            </div>
                            <div className="text-[10px] text-stone-500 mt-1 font-medium">
                              {student.verificationMethod || "Live Session Terminal"}
                            </div>
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-2 self-end sm:self-center">
                          <span className="inline-flex items-center space-x-1.5 px-3 py-1 rounded-full text-xs font-bold bg-[#FAF5EC] text-[#111113] border border-[#EADBCA]">
                            {student.status}
                          </span>
                          {selectedSessionId && student.studentId && (
                            <div className="inline-flex items-center rounded-full bg-[#FAF5EC] border border-[#EADBCA] p-0.5">
                              {(["PRESENT", "ABSENT", "EXCUSED"] as AttendanceStatus[]).map((st) => {
                                const isActive = student.status === st;
                                const isBusy = directMarkingKey === `${selectedSessionId}:${student.studentId}`;
                                const shortLabel = st === "PRESENT" ? "Present" : st === "ABSENT" ? "Absent" : "Excused";
                                return (
                                  <button
                                    key={st}
                                    type="button"
                                    disabled={isBusy}
                                    onClick={() => void handleDirectMarkAttendance(selectedSessionId, student.studentId, st)}
                                    title={`Mark ${st}`}
                                    className={`px-2.5 py-1 rounded-full text-[11px] font-bold transition-colors cursor-pointer disabled:opacity-50 ${
                                      isActive
                                        ? st === "PRESENT"
                                          ? "bg-[#B0C58A] text-[#1E2810]"
                                          : st === "ABSENT"
                                          ? "bg-[#FFCCD8] text-[#3B1724]"
                                          : "bg-[#FCE77A] text-[#2E2502]"
                                        : "text-stone-600 hover:bg-white"
                                    }`}
                                  >
                                    {shortLabel}
                                  </button>
                                );
                              })}
                            </div>
                          )}
                          {biometricUsns.has((student.usn || "").toUpperCase()) ? (
                            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                              <span className="w-1.5 h-1.5 rounded-full bg-emerald-600" />
                              <span>Enrolled</span>
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium text-stone-500 bg-stone-100 border border-stone-200">
                              <span className="w-1.5 h-1.5 rounded-full bg-stone-400" />
                              <span>Pending</span>
                            </span>
                          )}
                          <button
                            type="button"
                            onClick={() => handleOpenProposal(student, selectedSessionId)}
                            className="dynamic-island-pill px-3.5 py-1.5 text-xs font-bold cursor-pointer"
                          >
                            Propose Edit
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              ) : (
                <div className="space-y-2.5">
                {isLoadingSimulation ? (
                  <div className="card-cream p-16 text-center text-stone-500 flex flex-col items-center justify-center space-y-3">
                    <Loader2 className="w-7 h-7 animate-spin text-stone-800" />
                    <p className="text-xs font-bold">Loading verified classroom records...</p>
                  </div>
                ) : !selectedSimulationSessionId ? (
                  <div className="card-cream p-12 text-center text-stone-500 space-y-4 rounded-3xl border border-[#EDE5D8] bg-white shadow-xs">
                    <div className="w-14 h-14 rounded-full bg-[#FAF5EC] border border-[#EADBCA] flex items-center justify-center mx-auto text-stone-700">
                      <ClipboardList className="w-7 h-7" />
                    </div>
                    <div>
                      <h3 className="font-extrabold text-[#111113] text-base">Pick a Class Session</h3>
                      <p className="text-xs text-stone-500 max-w-md mx-auto mt-1">
                        Choose a class from the list above to check who attended or suggest an attendance fix.
                      </p>
                    </div>
                    {filteredSimulationSessions.length > 0 && (
                      <button
                        type="button"
                        onClick={() => {
                          const valid = filteredSimulationSessions.filter((s) => s.session_id !== "60000001-0000-0000-0000-000000000002");
                          if (valid.length > 0) {
                            setSelectedSimulationSessionId(valid[valid.length - 1].session_id);
                          }
                        }}
                        className="dynamic-island-pill px-5 py-2.5 text-xs font-bold inline-flex items-center space-x-2 cursor-pointer shadow-md"
                      >
                        <Sparkles className="w-3.5 h-3.5 text-[#FCE77A]" />
                        <span>Open Latest Class ({selectedSimulationSubject})</span>
                      </button>
                    )}
                  </div>
                ) : displayedSimulationRoster.length === 0 ? (
                  <div className="card-cream p-12 text-center text-stone-500 space-y-2">
                    <Users className="w-8 h-8 text-stone-400 mx-auto" />
                    <p className="font-bold text-[#111113] text-sm">No student records match the active filter</p>
                    <p className="text-xs text-stone-500">Try adjusting your search query or reset the filter.</p>
                  </div>
                ) : (
                  displayedSimulationRoster.map((student, idx) => {
                    const isPresent = student.status === "PRESENT";
                    const canDirectMark = Boolean(
                      student.session_id &&
                      /^[0-9a-f]{8}-/i.test(student.session_id) &&
                      student.student_id &&
                      /^[0-9a-f]{8}-/i.test(student.student_id)
                    );

                    return (
                      <div
                        key={student.record_id}
                        className="capsule-row px-3.5 py-2.5 md:px-4 flex flex-col md:flex-row md:items-center justify-between gap-2.5 !rounded-2xl md:!rounded-full"
                      >
                        <div className="flex items-center space-x-3 min-w-0">
                          <div
                            className={`w-9 h-9 rounded-full flex items-center justify-center font-black text-xs shadow-xs shrink-0 ${PASTEL_AVATAR_CLASSES[idx % 4]}`}
                          >
                            {student.student_name ? student.student_name[0] : "S"}
                          </div>

                          <div className="min-w-0">
                            <div className="font-extrabold text-sm text-[#141416] flex flex-wrap items-center gap-1.5">
                              <span className="truncate">{student.student_name}</span>
                              <span className="font-mono text-[11px] px-2 py-0.5 rounded-full bg-stone-100 text-stone-700 font-semibold border border-[#EAE2D3]">
                                {student.usn}
                              </span>
                            </div>

                            <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-stone-500 mt-0.5 font-medium">
                              <span className="px-2 py-0.5 rounded-full bg-[#EDE5D8]/55 text-stone-700 font-bold">
                                VTU 2022
                              </span>
                              {student.check_in_time && isPresent && (
                                <span className="px-2 py-0.5 rounded-full bg-[#C3D28E]/35 text-[#212B10] font-bold">
                                  In: {new Date(student.check_in_time).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" })}
                                </span>
                              )}
                              {student.check_out_time && (
                                <span className="px-2 py-0.5 rounded-full bg-[#FEF8E8] text-[#694E0B] border border-[#F3D66B]/60 font-bold">
                                  Out: {new Date(student.check_out_time).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" })}
                                  {student.stay_duration_minutes != null ? ` (${Math.round(student.stay_duration_minutes)}m)` : ""}
                                </span>
                              )}
                              {(student.exit_count ?? 0) > 2 && (
                                <span className="px-2 py-0.5 rounded-full bg-[#FFCCD8]/70 text-[#3B1724] font-bold">
                                  &gt;2 Exits
                                </span>
                              )}
                              <span className="px-2 py-0.5 rounded-full bg-[#A7C7EA]/35 text-[#13263A] font-bold">
                                Timetable Slot
                              </span>
                            </div>
                          </div>
                        </div>

                        {/* Status / Toggle + Biometric + Compact Edit */}
                        <div className="flex flex-wrap md:flex-nowrap items-center gap-1.5 self-start md:self-center shrink-0 whitespace-nowrap">
                          {student.is_checked_out && student.status !== "ABSENT" && (
                            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#FEF8E8] text-[#854D0E] border border-[#F3D66B]">
                              Checked Out ({student.exit_count || 1}x)
                            </span>
                          )}
                          {student.status === "CONFLICT_REVIEW" && (
                            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#FEF8E8] text-[#9A3412] border border-[#FDBA74]">
                              Early Exit
                            </span>
                          )}
                          {canDirectMark ? (
                            <div className="inline-flex items-center rounded-full bg-[#FAF5EC] border border-[#EADBCA] p-0.5">
                              {(["PRESENT", "ABSENT", "EXCUSED"] as AttendanceStatus[]).map((st) => {
                                const isActive = student.status === st;
                                const isBusy = directMarkingKey === `${student.session_id}:${student.student_id}`;
                                const shortLabel = st === "PRESENT" ? "Present" : st === "ABSENT" ? "Absent" : "Excused";
                                return (
                                  <button
                                    key={st}
                                    type="button"
                                    disabled={isBusy}
                                    onClick={() => void handleDirectMarkAttendance(student.session_id, student.student_id, st)}
                                    title={`Mark ${st}`}
                                    className={`px-2.5 py-1 rounded-full text-[11px] font-bold transition-colors cursor-pointer disabled:opacity-50 ${
                                      isActive
                                        ? st === "PRESENT"
                                          ? "bg-[#B0C58A] text-[#1E2810]"
                                          : st === "ABSENT"
                                          ? "bg-[#FFCCD8] text-[#3B1724]"
                                          : "bg-[#FCE77A] text-[#2E2502]"
                                        : "text-stone-600 hover:bg-white"
                                    }`}
                                  >
                                    {shortLabel}
                                  </button>
                                );
                              })}
                            </div>
                          ) : isPresent ? (
                            <span className="inline-flex items-center space-x-1 px-3 py-1 rounded-full text-xs font-bold bg-[#B0C58A]/40 text-[#1E2810] border border-[#B0C58A]">
                              <CheckCircle2 className="w-3.5 h-3.5" />
                              <span>Present</span>
                            </span>
                          ) : (
                            <span className="inline-flex items-center space-x-1 px-3 py-1 rounded-full text-xs font-bold bg-[#FFCCD8]/60 text-[#3B1724] border border-[#FFCCD8]">
                              <XCircle className="w-3.5 h-3.5" />
                              <span>Absent</span>
                            </span>
                          )}

                          {biometricUsns.has((student.usn || "").toUpperCase()) ? (
                            <span
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200"
                              title="Biometric face profile active in Supabase student_biometrics"
                            >
                              <span className="w-1.5 h-1.5 rounded-full bg-emerald-600"></span>
                              <span>Enrolled</span>
                            </span>
                          ) : (
                            <span
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium text-stone-500 bg-stone-100 border border-stone-200"
                              title="Biometric enrollment pending Admin registration"
                            >
                              <span className="w-1.5 h-1.5 rounded-full bg-stone-400"></span>
                              <span>Pending</span>
                            </span>
                          )}

                          <button
                            type="button"
                            onClick={() =>
                              handleOpenProposal(
                                {
                                  studentId: student.student_id,
                                  usn: student.usn,
                                  fullName: student.student_name,
                                  status: isPresent ? "PRESENT" : "ABSENT",
                                },
                                student.session_id
                              )
                            }
                            className="dynamic-island-pill px-3 py-1 text-xs font-bold cursor-pointer"
                          >
                            Edit
                          </button>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
              )}
            </div>
          )}

          {/* ======================================================================= */}
          {/* TAB 3: VTU 2022 COMPLIANCE                                              */}
          {/* ======================================================================= */}
          {activeTab === "compliance" && (
            <div className="space-y-6 animate-fade-in">
              <div className="card-cream p-6 space-y-4">
                <div className="flex items-center space-x-3 pb-3 border-b border-[#EDE5D8]">
                  <div className="w-10 h-10 rounded-2xl bg-[#FCE77A] text-[#2E2502] flex items-center justify-center font-bold">
                    <Scale className="w-5 h-5" />
                  </div>
                  <div>
                    <h2 className="text-lg font-black text-[#111113]">
                      VTU 85% Attendance Rules
                    </h2>
                    <p className="text-xs text-stone-500">
                      Clear guidelines for exam eligibility and medical leave
                    </p>
                  </div>
                </div>

                {/* 3 Compliance Band Cards */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                  <div className="bento-card-sage p-4 space-y-1.5">
                    <div className="font-black text-[#1E2810] flex items-center space-x-1.5">
                      <CheckCircle2 className="w-4 h-4" />
                      <span>Eligible (85%+)</span>
                    </div>
                    <p className="text-[#1E2810]/80 text-[11px] leading-relaxed">
                      Cleared for semester exams with no extra paperwork needed.
                    </p>
                  </div>

                  <div className="bento-card-yellow p-4 space-y-1.5">
                    <div className="font-black text-[#2E2502] flex items-center space-x-1.5">
                      <AlertTriangle className="w-4 h-4" />
                      <span>Condonation (75% &ndash; 84.9%)</span>
                    </div>
                    <p className="text-[#2E2502]/80 text-[11px] leading-relaxed">
                      Requires Faculty or Admin approval with medical certificates or on-duty letters.
                    </p>
                  </div>

                  <div className="bento-card-rose p-4 space-y-1.5">
                    <div className="font-black text-[#3B1724] flex items-center space-x-1.5">
                      <XCircle className="w-4 h-4" />
                      <span>Shortage (&lt; 75%)</span>
                    </div>
                    <p className="text-[#3B1724]/80 text-[11px] leading-relaxed">
                      Not eligible for exams unless remaining classes bring the total back up.
                    </p>
                  </div>
                </div>
              </div>

              {/* Submitted Proposals & Disputes in Split Grid */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="card-cream p-6 space-y-4">
                  <div className="flex items-center justify-between border-b border-[#EDE5D8] pb-3">
                    <h3 className="font-extrabold text-sm text-[#111113] flex items-center space-x-2">
                      <Send className="w-4 h-4 text-stone-800" />
                      <span>Submitted Correction Proposals</span>
                    </h3>
                    <span className="text-xs font-black px-2.5 py-0.5 rounded-full bg-[#111113] text-white">
                      {proposals.length}
                    </span>
                  </div>

                  {proposals.length === 0 ? (
                    <div className="text-center py-8 text-xs text-stone-500 bg-[#FCFBF7] rounded-2xl border border-[#EDE5D8]">
                      No active correction proposals filed for this session.
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {proposals.map((p) => (
                        <div key={p.id} className="p-3.5 rounded-2xl bg-[#FCFBF7] border border-[#EADBCA] space-y-1.5 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-bold text-[#111113]">{p.studentName}</span>
                            <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-[#111113] text-white">
                              {p.status}
                            </span>
                          </div>
                          <div className="text-stone-500 text-[11px]">
                            Proposed: <span className="font-mono font-bold text-[#111113]">{p.currentStatus} &rarr; {p.proposedStatus}</span>
                          </div>
                          <div className="text-stone-600 text-[11px] font-medium">{p.reason}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="card-cream p-6 space-y-4">
                  <div className="flex items-center justify-between border-b border-[#EDE5D8] pb-3">
                    <h3 className="font-extrabold text-sm text-[#111113] flex items-center space-x-2">
                      <AlertTriangle className="w-4 h-4 text-[#FCE77A]" />
                      <span>Student Disputes Awaiting Review</span>
                    </h3>
                    <span className="text-xs font-black px-2.5 py-0.5 rounded-full bg-[#FFCCD8] text-[#3B1724]">
                      {disputes.filter((d) => d.status === "PENDING").length} Pending
                    </span>
                  </div>

                  {disputes.length === 0 ? (
                    <div className="text-center py-8 text-xs text-stone-500 bg-[#FCFBF7] rounded-2xl border border-[#EDE5D8]">
                      No student disputes filed for this lecture slot.
                    </div>
                  ) : (
                    <div className="space-y-4">
                      {disputes.map((d) => (
                        <div key={d.id} className="p-3.5 rounded-2xl bg-[#FCFBF7] border border-[#EADBCA] space-y-2 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-bold text-[#111113]">{d.studentName} ({d.studentUsn})</span>
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#A2BDDB]/40 text-[#122336]">
                              Claimed: {d.claimedStatus}
                            </span>
                          </div>
                          <p className="text-stone-600 text-[11px] leading-relaxed font-medium">{d.reason}</p>
                          <EvidenceAttachmentViewer storagePathOrUrl={d.evidenceUrl} />

                          {d.status === "PENDING" && (
                            <div className="space-y-2 pt-2 border-t border-[#EDE5D8]">
                              <input
                                type="text"
                                placeholder="Adjudication justification notes..."
                                value={adjudicationNote[d.id] || ""}
                                onChange={(e) =>
                                  setAdjudicationNote({ ...adjudicationNote, [d.id]: e.target.value })
                                }
                                className="w-full px-3 py-1.5 rounded-xl border border-[#EADBCA] bg-white text-xs font-medium text-[#111113] focus:outline-none focus:ring-2 focus:ring-[#111113]"
                              />
                              <div className="flex items-center justify-end space-x-2">
                                <button
                                  onClick={() => handleAdjudicateDispute(d.id, "REJECTED")}
                                  disabled={isAdjudicating === d.id}
                                  className="px-3 py-1 rounded-full text-[11px] font-bold text-[#3B1724] bg-[#FFCCD8] hover:bg-[#FFAEC0] cursor-pointer"
                                >
                                  Decline
                                </button>
                                <button
                                  onClick={() => handleAdjudicateDispute(d.id, "APPROVED")}
                                  disabled={isAdjudicating === d.id}
                                  className="dynamic-island-pill px-3 py-1 text-[11px] font-bold cursor-pointer"
                                >
                                  Approve Override
                                </button>
                              </div>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* ======================================================================= */}
          {/* TAB 4: CLASSROOM TERMINAL & HARDWARE                                    */}
          {/* ======================================================================= */}
          {activeTab === "terminal" && (
            <div className="space-y-6 animate-fade-in">
              <div className="card-cream p-6 space-y-6">
                <div className="flex items-center justify-between border-b border-[#EDE5D8] pb-4">
                  <div>
                    <h2 className="text-lg font-black text-[#111113] flex items-center space-x-2">
                      <Server className="w-5 h-5 text-stone-800" />
                      <span>Classroom Camera Status</span>
                    </h2>
                    <p className="text-xs text-stone-500">
                      Room CS-502 automatic face check-in station
                    </p>
                  </div>
                  <span
                    className={`px-3 py-1 rounded-full text-xs font-bold flex items-center space-x-1.5 ${
                      kioskDeviceStatus?.status === "ACTIVE"
                        ? "bg-[#B0C58A] text-[#1E2810]"
                        : "bg-stone-200 text-stone-700"
                    }`}
                  >
                    <span
                      className={`w-2 h-2 rounded-full ${
                        kioskDeviceStatus?.status === "ACTIVE" ? "bg-[#1E2810] animate-pulse" : "bg-stone-500"
                      }`}
                    />
                    <span>
                      {kioskDeviceStatus
                        ? kioskDeviceStatus.lastHeartbeat &&
                          Date.now() - new Date(kioskDeviceStatus.lastHeartbeat).getTime() < 180000
                          ? "Camera Online"
                          : `Camera Standby`
                        : `Live`}
                    </span>
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
                  <div className="p-4 rounded-2xl bg-[#FCFBF7] border border-[#EADBCA] space-y-2">
                    <div className="text-stone-400 font-bold uppercase text-[10px] tracking-wider">
                      Check-In Speed
                    </div>
                    <div className="text-sm font-black text-[#111113]">Instant Door Scan</div>
                    <div className="text-[11px] text-stone-500">Works in under a second</div>
                  </div>

                  <div className="p-4 rounded-2xl bg-[#FCFBF7] border border-[#EADBCA] space-y-2">
                    <div className="text-stone-400 font-bold uppercase text-[10px] tracking-wider">
                      Privacy
                    </div>
                    <div className="text-sm font-black text-[#111113]">No Photos Saved</div>
                    <div className="text-[11px] text-stone-500">Raw video never leaves classroom</div>
                  </div>

                  <div className="p-4 rounded-2xl bg-[#FCFBF7] border border-[#EADBCA] space-y-2">
                    <div className="text-stone-400 font-bold uppercase text-[10px] tracking-wider">
                      Conflict Guard
                    </div>
                    <div className="text-sm font-black text-[#111113]">Safe Records</div>
                    <div className="text-[11px] text-[#1E2810] font-bold tabular-metrics">
                      {pendingConflictCount} Waiting for Review
                    </div>
                  </div>
                </div>

                {/* Dark Terminal Panel Inside White Card */}
                <div className="dynamic-island !rounded-2xl p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono">
                    <span className="text-white/60">
                      {kioskDeviceStatus?.lastHeartbeat
                        ? `Last Check-In Ping: ${new Date(kioskDeviceStatus.lastHeartbeat).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })}`
                        : "Room CS-502 Camera Ready"}
                    </span>
                    <span className="text-[#B0C58A] font-bold">Room CS-502 &bull; {realtimeStatus}</span>
                  </div>
                  <p className="text-xs text-white/80 leading-relaxed font-sans">
                    The classroom camera runs automatically during scheduled periods and matches enrolled Section 5A students without storing raw images.
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* ======================================================================= */}
          {/* TAB 5: ATTENDANCE ASSISTANT                                             */}
          {/* ======================================================================= */}
          {activeTab === "intelligence" && (
            <div className="space-y-6 animate-fade-in">
              <div className="card-cream p-6 sm:p-8 space-y-6">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#EDE5D8] pb-6">
                  <div className="flex items-center space-x-3.5">
                    <Avatar size="md" shape="circle" color="blue" blinking={true} />
                    <div>
                      <h2 className="text-xl font-black text-[#111113] tracking-tight">
                        Attendance Assistant
                      </h2>
                      <p className="text-xs text-stone-500 mt-0.5">
                        Ask questions about students, check leave emails, and export PDF reports
                      </p>
                    </div>
                  </div>

                  <Link
                    href="/faculty/assistant"
                    className="dynamic-island-pill px-5 py-2.5 text-xs font-bold flex items-center space-x-2 shrink-0 cursor-pointer"
                  >
                    <span>Open Fullscreen Chat</span>
                    <ExternalLink className="w-3.5 h-3.5" />
                  </Link>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="p-5 rounded-2xl bg-[#FCFBF7] border border-[#EADBCA] space-y-2">
                    <div className="w-10 h-10 rounded-2xl bg-[#A2BDDB] text-[#122336] flex items-center justify-center font-bold">
                      <Bot className="w-5 h-5" />
                    </div>
                    <h3 className="font-extrabold text-sm text-[#111113]">Quick Student Lookups</h3>
                    <p className="text-xs text-stone-600 leading-relaxed">
                      Ask things like &quot;Check Gowrav M 4MN24CI014&quot;, &quot;Who is below 85% in BCS 501?&quot;, or &quot;Check leave emails&quot;.
                    </p>
                  </div>

                  <div className="p-5 rounded-2xl bg-[#FCFBF7] border border-[#EADBCA] space-y-2">
                    <div className="w-10 h-10 rounded-2xl bg-[#FCE77A] text-[#2E2502] flex items-center justify-center font-bold">
                      <Sparkles className="w-5 h-5" />
                    </div>
                    <h3 className="font-extrabold text-sm text-[#111113]">Live Room Snapshots</h3>
                    <p className="text-xs text-stone-600 leading-relaxed">
                      Take a quick classroom snapshot or verify who is present in Room CS-502 directly from chat.
                    </p>
                  </div>
                </div>

                <div className="p-5 rounded-2xl bg-gradient-to-r from-[#FAF5EC] to-white border border-[#EADBCA] flex flex-col sm:flex-row items-center justify-between gap-4">
                  <div>
                    <div className="font-extrabold text-xs text-[#111113]">Need a quick answer right here?</div>
                    <div className="text-[11px] text-stone-500">
                      Open the side chat panel without leaving your attendance list.
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={() => setIsHermesOpen(true)}
                    className="dynamic-island-pill px-4 py-2 text-xs font-bold cursor-pointer"
                  >
                    Open Floating Drawer
                  </button>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>

      {/* ========================================================================= */}
      {/* FORMAL CORRECTION PROPOSAL MODAL                                          */}
      {/* ========================================================================= */}
      <AnimatePresence>
        {proposalModalOpen && targetStudent && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.96, y: 10 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: 10 }}
              transition={ISLAND_SPRING}
              className="bg-white border border-[#EADBCA] rounded-[32px] p-6 sm:p-8 max-w-md w-full space-y-6 shadow-2xl text-[#111113]"
            >
            <div className="flex items-center justify-between border-b border-[#EDE5D8] pb-4">
              <div>
                <h3 className="text-lg font-black text-[#111113]">Formal Correction Proposal</h3>
                <p className="text-xs text-stone-500 mt-0.5">Submitted to Administrator for statutory audit approval</p>
              </div>
              <button
                onClick={() => setProposalModalOpen(false)}
                className="w-8 h-8 rounded-full bg-stone-100 flex items-center justify-center text-stone-600 hover:bg-stone-200 text-sm cursor-pointer"
              >
                &times;
              </button>
            </div>

            {proposalSuccess ? (
              <div className="p-6 rounded-2xl bg-[#B0C58A]/30 border border-[#B0C58A] text-center space-y-2">
                <CheckCircle2 className="w-8 h-8 text-[#1E2810] mx-auto" />
                <div className="text-sm font-bold text-[#1E2810]">Proposal Logged Successfully</div>
                <p className="text-xs text-[#1E2810]/80">
                  Routed to the Office of the Registrar for administrative authorization.
                </p>
              </div>
            ) : (
              <form onSubmit={handleSubmitProposal} className="space-y-4">
                {proposalError && (
                  <div className="p-3 rounded-xl bg-[#FFCCD8] text-[#3B1724] border border-[#FFCCD8] text-xs font-semibold">
                    {proposalError}
                  </div>
                )}

                <div className="p-3.5 rounded-2xl bg-stone-50 border border-[#EADBCA] text-xs space-y-1">
                  <div className="text-stone-600">Student: <strong className="text-[#111113]">{targetStudent.fullName}</strong></div>
                  <div className="text-stone-600">USN: <strong className="font-mono text-[#111113]">{targetStudent.usn}</strong></div>
                  <div className="text-stone-600">Current Status: <strong className="font-mono text-[#111113]">{targetStudent.status}</strong></div>
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-stone-700">Proposed Target Status</label>
                  <select
                    value={proposedStatus}
                    onChange={(e) => setProposedStatus(e.target.value as AttendanceStatus)}
                    className="w-full px-4 py-2.5 rounded-xl border border-[#EADBCA] bg-white text-xs font-semibold text-[#111113] focus:outline-none focus:ring-2 focus:ring-[#111113]"
                  >
                    <option value="PRESENT">PRESENT (Verified in Classroom)</option>
                    <option value="EXCUSED">EXCUSED (Official Representation)</option>
                    <option value="ABSENT">ABSENT (Absence Correction)</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-stone-700">Factual Justification for Audit Trail</label>
                  <textarea
                    rows={3}
                    value={proposalReason}
                    onChange={(e) => setProposalReason(e.target.value)}
                    placeholder="Specify physical verification rationale for registrar compliance..."
                    className="w-full px-4 py-2.5 rounded-xl border border-[#EADBCA] bg-white text-xs font-medium text-[#111113] focus:outline-none focus:ring-2 focus:ring-[#111113] placeholder-stone-400"
                    required
                  />
                </div>

                <div className="pt-2 flex justify-end space-x-3">
                  <button
                    type="button"
                    onClick={() => setProposalModalOpen(false)}
                    className="px-5 py-2.5 rounded-full text-xs font-semibold text-stone-500 hover:text-[#111113] cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isSubmittingProposal}
                    className="dynamic-island-pill px-6 py-2.5 text-xs font-bold disabled:opacity-50 flex items-center space-x-2 cursor-pointer"
                  >
                    {isSubmittingProposal ? (
                      <>
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        <span>Submitting...</span>
                      </>
                    ) : (
                      <>
                        <Send className="w-3.5 h-3.5" />
                        <span>Submit Proposal</span>
                      </>
                    )}
                  </button>
                </div>
              </form>
            )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Floating Hermes Drawer */}
      <HermesAssistantDrawer
        currentFacultyId={user?.employeeCode || user?.id || "faculty"}
        currentFacultyName={user?.fullName || "Faculty Coordinator"}
        callerEmail={user?.email}
        activeSessionId={selectedSimulationSessionId || selectedSessionId || ""}
        activeCourseCode={activeSimulationSession?.subject_code || currentCourse?.code || "BCS 501"}
        isOpen={isHermesOpen}
        onOpenChange={setIsHermesOpen}
      />

      <ClassSessionFormModal
        isOpen={extraClassModalOpen}
        initialSession={null}
        offerings={(courses.length > 0 ? courses : CANONICAL_COURSES).map(
          (c): CrudOffering => ({
            offeringId: c.offering_id,
            subjectId: c.offering_id,
            subjectCode: c.code,
            subjectName: c.name,
            credits: 3,
            minAttendance: 85,
            departmentCode: "CSE (AI & ML)",
            sectionId: c.sectionId,
            sectionName: c.sectionName,
            semester: 5,
            facultyId: facultyOptions.find((f) => f.fullName === c.officialFaculty)?.facultyId || facultyOptions[0]?.facultyId || "",
            facultyName: c.officialFaculty,
          })
        )}
        facultyList={
          facultyOptions.length > 0
            ? facultyOptions
            : [
                {
                  facultyId: user?.id || "",
                  employeeCode: user?.employeeCode || "FAC",
                  fullName: user?.fullName || "Faculty",
                  email: user?.email || "",
                  departmentCode: "CSE (AI & ML)",
                  designation: "Faculty",
                },
              ]
        }
        classrooms={classroomOptions}
        defaultOfferingId={selectedOfferingId}
        onClose={() => setExtraClassModalOpen(false)}
        onSaved={async () => {
          await Promise.all([
            loadCourses(),
            loadSessions(selectedOfferingId),
            loadSimulationData(),
            refreshFacultyClassMeta(),
          ]);
        }}
      />

      {/* Floating Intelly Mobile Bottom Dock (Obsidian Capsule + Blossom Pink Quick Action) */}
      <nav
        aria-label="Faculty mobile navigation"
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
                  setActiveTab("terminal");
                  setSidebarOpen(false);
                }}
                className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-2xl hover:bg-white/10 transition-colors text-xs font-semibold cursor-pointer"
              >
                <span className="flex items-center gap-2.5">
                  <Camera className="w-4 h-4 text-[#A7C7EA]" />
                  <span>Check Room Camera</span>
                </span>
                <ChevronRight className="w-3.5 h-3.5 text-white/50" />
              </button>
              <button
                type="button"
                onClick={() => {
                  setMobileDockMenuOpen(false);
                  setSidebarOpen((prev) => !prev);
                }}
                className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-2xl hover:bg-white/10 transition-colors text-xs font-semibold cursor-pointer"
              >
                <span className="flex items-center gap-2.5">
                  <Users className="w-4 h-4 text-[#C3D28E]" />
                  <span>{sidebarOpen ? "Hide Faculty Card" : "View Faculty Card"}</span>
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
              setActiveTab("overview");
              setSidebarOpen(false);
              setMobileDockMenuOpen(false);
            }}
            className={`relative flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full transition-colors min-w-[54px] cursor-pointer ${
              activeTab === "overview" ? "text-white" : "hover:text-white"
            }`}
          >
            <LayoutDashboard className="w-4 h-4 text-[#F3D66B]" />
            <span className="text-[10px] font-semibold">Overview</span>
            {activeTab === "overview" && (
              <motion.span
                layoutId="faculty-dock-dot"
                transition={ISLAND_SPRING}
                className="w-1 h-1 rounded-full bg-[#F3D66B] mt-0.5"
              />
            )}
          </button>

          <button
            type="button"
            onClick={() => {
              setActiveTab("roster");
              setSidebarOpen(false);
              setMobileDockMenuOpen(false);
            }}
            className={`relative flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full transition-colors min-w-[54px] cursor-pointer ${
              activeTab === "roster" ? "text-white" : "hover:text-white"
            }`}
          >
            <ClipboardList className="w-4 h-4 text-[#C3D28E]" />
            <span className="text-[10px] font-semibold">Classes</span>
            {activeTab === "roster" && (
              <motion.span
                layoutId="faculty-dock-dot"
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
              setActiveTab("compliance");
              setSidebarOpen(false);
              setMobileDockMenuOpen(false);
            }}
            className={`relative flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full transition-colors min-w-[54px] cursor-pointer ${
              activeTab === "compliance" ? "text-white" : "hover:text-white"
            }`}
          >
            <Scale className="w-4 h-4 text-[#A7C7EA]" />
            <span className="text-[10px] font-semibold">85% Rules</span>
            {activeTab === "compliance" && (
              <motion.span
                layoutId="faculty-dock-dot"
                transition={ISLAND_SPRING}
                className="w-1 h-1 rounded-full bg-[#A7C7EA] mt-0.5"
              />
            )}
          </button>

          <Link
            href="/faculty/assistant"
            onClick={() => setMobileDockMenuOpen(false)}
            className="relative flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-full transition-colors min-w-[54px] hover:text-white cursor-pointer"
          >
            <ExternalLink className="w-4 h-4 text-[#F4B8DA]" />
            <span className="text-[10px] font-semibold">Full AI</span>
          </Link>
        </div>
      </nav>
    </div>
  );
}

export default function FacultyPortalPage() {
  return (
    <ProtectedRoute allowedRoles={["FACULTY", "ADMIN"]}>
      <FacultyPortalContent />
    </ProtectedRoute>
  );
}
