"use client";

import React, { useEffect, useState } from "react";
import { Loader2, AlertTriangle } from "lucide-react";
import { supabase } from "@/lib/supabase";

export interface CrudStudent {
  studentId: string;
  usn: string;
  fullName: string;
  email: string;
  departmentCode: string;
  departmentName: string;
  semester: number;
  loginActive?: boolean;
  biometricEnrolled: boolean;
  enrolledPosesCount?: number;
}

export interface CrudFaculty {
  facultyId: string;
  employeeCode: string;
  fullName: string;
  email: string;
  departmentCode: string;
  designation: string;
  loginActive?: boolean;
  googleWorkspaceEmail?: string | null;
}

export interface CrudOffering {
  offeringId: string;
  subjectId: string;
  subjectCode: string;
  subjectName: string;
  credits: number;
  minAttendance: number;
  departmentCode: string;
  sectionId: string;
  sectionName: string;
  semester: number;
  facultyId: string;
  facultyName: string;
}

export interface CrudTimetableSlot {
  slotId: string;
  offeringId: string;
  classroomId: string;
  subjectCode: string;
  subjectName: string;
  classroom: string;
  dayOfWeek: number;
  startTime: string;
  endTime: string;
}

export interface SectionOption {
  sectionId: string;
  name: string;
  semester: number;
}

export interface ClassroomOption {
  classroomId: string;
  roomNumber: string;
  building: string;
}

export interface CrudLectureSession {
  sessionId: string;
  slotId?: string | null;
  isManual: boolean;
  offeringId: string;
  subjectCode: string;
  subjectName: string;
  sectionName: string;
  facultyId: string;
  facultyName: string;
  classroomId: string;
  roomNumber: string;
  sessionDate: string;
  scheduledStart: string;
  scheduledEnd: string;
  status: string;
  makeupForSessionId?: string | null;
}

export async function invokeIdentityAdmin(body: Record<string, unknown>) {
  const { data, error } = await supabase.functions.invoke("identity-admin", { body });
  if (error) {
    let detailedMsg = error.message || "Admin operation failed.";
    const ctx = (error as unknown as { context?: Response }).context;
    if (ctx && typeof ctx.clone === "function") {
      try {
        const parsed = (await ctx.clone().json()) as { error?: string; detail?: string };
        if (parsed?.error || parsed?.detail) {
          detailedMsg = parsed.error || parsed.detail || detailedMsg;
        }
      } catch {
        // Fallback to original message if response is not JSON
      }
    }
    throw new Error(detailedMsg);
  }
  if (data?.error) {
    throw new Error(String(data.error));
  }
  return data;
}

function AdminModalShell({
  title,
  subtitle,
  onClose,
  errorMsg,
  successMsg,
  children,
}: {
  title: string;
  subtitle: string;
  onClose: () => void;
  errorMsg: string | null;
  successMsg: string | null;
  children: React.ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm animate-fade-in">
      <div className="bg-white border border-[#EAE5DC] rounded-[32px] p-6 sm:p-8 max-w-md w-full space-y-5 shadow-2xl animate-scale-up max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between border-b border-[#EAE5DC] pb-4">
          <div>
            <h3 className="text-xl font-bold text-[#1C1917]">{title}</h3>
            <p className="text-xs text-[#736E65] mt-0.5">{subtitle}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 rounded-full bg-[#FAF8F5] border border-[#EAE5DC] flex items-center justify-center text-[#736E65] hover:text-[#1C1917]"
          >
            &times;
          </button>
        </div>

        {successMsg && (
          <div className="p-3.5 rounded-xl bg-[#EFF7EB] border border-[#D5EBCB] text-xs font-bold text-[#224A16]">
            {successMsg}
          </div>
        )}
        {errorMsg && (
          <div className="p-3.5 rounded-xl bg-[#FDF0F4] border border-[#F8D0DE] text-xs font-bold text-[#7A1F45]">
            {errorMsg}
          </div>
        )}

        {children}
      </div>
    </div>
  );
}

const INPUT_CLASS =
  "w-full px-4 py-2.5 rounded-xl border border-[#EAE5DC] bg-[#FAF8F5] text-xs font-medium text-[#1C1917] focus:outline-none focus:ring-2 focus:ring-[#18181B]";

export function StudentFormModal({
  isOpen,
  initialStudent,
  onClose,
  onSaved,
}: {
  isOpen: boolean;
  initialStudent: CrudStudent | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const isEdit = Boolean(initialStudent);
  const [usn, setUsn] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [semester, setSemester] = useState(5);
  const [password, setPassword] = useState("");
  const [loginActive, setLoginActive] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    setUsn(initialStudent?.usn || "");
    setFullName(initialStudent?.fullName || "");
    setEmail(initialStudent?.email || "");
    setSemester(initialStudent?.semester || 5);
    setPassword("");
    setLoginActive(initialStudent?.loginActive !== false);
  }, [isOpen, initialStudent]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const cleanUsn = usn.toUpperCase().trim();
      await invokeIdentityAdmin(
        isEdit
          ? {
              action: "update_student",
              studentId: initialStudent!.studentId,
              usn: cleanUsn,
              fullName: fullName.trim(),
              email: email.toLowerCase().trim(),
              semester,
              isActive: loginActive,
              ...(password.trim() ? { password: password.trim() } : {}),
            }
          : {
              action: "create_student",
              usn: cleanUsn,
              fullName: fullName.trim(),
              email: email.toLowerCase().trim(),
              semester,
              ...(password.trim() ? { password: password.trim() } : {}),
            }
      );
      setSuccessMsg(isEdit ? `Updated student ${cleanUsn} details & login email.` : `Added student ${cleanUsn}.`);
      await onSaved();
      setTimeout(onClose, 900);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save student.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AdminModalShell
      title={isEdit ? "Edit Student" : "Add Student"}
      subtitle={isEdit ? "Update student details, email, login status, or password" : "Create a new student account and enroll in Section 5A"}
      onClose={onClose}
      errorMsg={errorMsg}
      successMsg={successMsg}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">USN</label>
          <input type="text" placeholder="e.g. 4MN24CI065" value={usn} onChange={(e) => setUsn(e.target.value)} className={INPUT_CLASS} required />
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">Full Name</label>
          <input type="text" placeholder="e.g. Rahul Sharma" value={fullName} onChange={(e) => setFullName(e.target.value)} className={INPUT_CLASS} required />
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">Email Address</label>
          <input type="email" placeholder="student@gmail.com" value={email} onChange={(e) => setEmail(e.target.value)} className={INPUT_CLASS} required />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Semester</label>
            <select value={semester} onChange={(e) => setSemester(Number(e.target.value))} className={INPUT_CLASS}>
              {[1, 2, 3, 4, 5, 6, 7, 8].map((sem) => (
                <option key={sem} value={sem}>
                  Semester {sem}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">{isEdit ? "New Password (Optional)" : "Password (Optional)"}</label>
            <input type="password" placeholder="Min 6 chars" value={password} onChange={(e) => setPassword(e.target.value)} className={INPUT_CLASS} />
          </div>
        </div>
        {isEdit && (
          <label className="flex items-center gap-2.5 p-3 rounded-xl bg-[#FAF8F5] border border-[#EAE5DC] text-xs font-semibold text-[#1C1917] cursor-pointer">
            <input type="checkbox" checked={loginActive} onChange={(e) => setLoginActive(e.target.checked)} className="rounded" />
            <span>Portal Login Enabled</span>
          </label>
        )}
        <div className="pt-2 flex justify-end space-x-3">
          <button type="button" onClick={onClose} className="px-5 py-2.5 rounded-full text-xs font-bold text-[#736E65] hover:bg-black/5">
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center space-x-2 px-6 py-2.5 rounded-full text-xs font-bold bg-[#18181B] text-white hover:bg-[#27272A] disabled:opacity-50"
          >
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>{isEdit ? "Save Changes" : "Add Student"}</span>
          </button>
        </div>
      </form>
    </AdminModalShell>
  );
}

export function FacultyFormModal({
  isOpen,
  initialFaculty,
  onClose,
  onSaved,
}: {
  isOpen: boolean;
  initialFaculty: CrudFaculty | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const isEdit = Boolean(initialFaculty);
  const [employeeCode, setEmployeeCode] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [designation, setDesignation] = useState("Assistant Professor");
  const [password, setPassword] = useState("");
  const [loginActive, setLoginActive] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    setEmployeeCode(initialFaculty?.employeeCode || "");
    setFullName(initialFaculty?.fullName || "");
    setEmail(initialFaculty?.email || "");
    setDesignation(initialFaculty?.designation || "Assistant Professor");
    setPassword("");
    setLoginActive(initialFaculty ? initialFaculty.loginActive !== false : true);
  }, [isOpen, initialFaculty]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const cleanCode = employeeCode.toUpperCase().trim();
      await invokeIdentityAdmin(
        isEdit
          ? {
              action: "update_faculty",
              facultyId: initialFaculty!.facultyId,
              employeeCode: cleanCode,
              fullName: fullName.trim(),
              email: email.toLowerCase().trim(),
              designation,
              isActive: loginActive,
              ...(password.trim() ? { password: password.trim() } : {}),
            }
          : {
              action: "create_faculty",
              employeeCode: cleanCode,
              fullName: fullName.trim(),
              email: email.toLowerCase().trim(),
              designation,
              ...(password.trim() ? { password: password.trim() } : {}),
            }
      );
      setSuccessMsg(isEdit ? `Updated faculty ${fullName.trim()} successfully.` : `Added faculty ${fullName.trim()}.`);
      await onSaved();
      setTimeout(onClose, 900);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save faculty.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AdminModalShell
      title={isEdit ? "Edit Faculty" : "Add Faculty"}
      subtitle={isEdit ? "Update faculty profile, email, portal login status, or password" : "Create a new faculty account and assign department access"}
      onClose={onClose}
      errorMsg={errorMsg}
      successMsg={successMsg}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">Employee Code</label>
          <input type="text" placeholder="e.g. FAC009" value={employeeCode} onChange={(e) => setEmployeeCode(e.target.value)} className={INPUT_CLASS} required />
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">Full Name</label>
          <input type="text" placeholder="e.g. Dr. Ramesh Kumar" value={fullName} onChange={(e) => setFullName(e.target.value)} className={INPUT_CLASS} required />
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">Email Address</label>
          <input type="email" placeholder="faculty@institution.edu.in" value={email} onChange={(e) => setEmail(e.target.value)} className={INPUT_CLASS} required />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Designation</label>
            <select value={designation} onChange={(e) => setDesignation(e.target.value)} className={INPUT_CLASS}>
              <option value="Assistant Professor">Assistant Professor</option>
              <option value="Associate Professor">Associate Professor</option>
              <option value="Professor">Professor</option>
              <option value="Professor & HOD">Professor &amp; HOD</option>
              <option value="Dean of Academics">Dean of Academics</option>
            </select>
          </div>
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">{isEdit ? "New Password (Optional)" : "Password (Optional)"}</label>
            <input type="password" placeholder="Min 6 chars" value={password} onChange={(e) => setPassword(e.target.value)} className={INPUT_CLASS} />
          </div>
        </div>
        {isEdit && (
          <label className="flex items-center gap-2.5 p-3 rounded-xl bg-[#FAF8F5] border border-[#EAE5DC] text-xs font-semibold text-[#1C1917] cursor-pointer">
            <input type="checkbox" checked={loginActive} onChange={(e) => setLoginActive(e.target.checked)} className="rounded" />
            <span>Allow Portal Login</span>
          </label>
        )}
        <div className="pt-2 flex justify-end space-x-3">
          <button type="button" onClick={onClose} className="px-5 py-2.5 rounded-full text-xs font-bold text-[#736E65] hover:bg-black/5">
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center space-x-2 px-6 py-2.5 rounded-full text-xs font-bold bg-[#18181B] text-white hover:bg-[#27272A] disabled:opacity-50"
          >
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>{isEdit ? "Save Changes" : "Add Faculty"}</span>
          </button>
        </div>
      </form>
    </AdminModalShell>
  );
}

export function SubjectFormModal({
  isOpen,
  initialSubject,
  facultyList,
  sections,
  onClose,
  onSaved,
}: {
  isOpen: boolean;
  initialSubject: CrudOffering | null;
  facultyList: CrudFaculty[];
  sections: SectionOption[];
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const isEdit = Boolean(initialSubject);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [credits, setCredits] = useState(3);
  const [minAttendance, setMinAttendance] = useState(85);
  const [facultyId, setFacultyId] = useState("");
  const [sectionId, setSectionId] = useState("");
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    setCode(initialSubject?.subjectCode || "");
    setName(initialSubject?.subjectName || "");
    setCredits(initialSubject?.credits || 3);
    setMinAttendance(initialSubject?.minAttendance ?? 85);
    setFacultyId(initialSubject?.facultyId || facultyList[0]?.facultyId || "");
    setSectionId(initialSubject?.sectionId || sections[0]?.sectionId || "");
  }, [isOpen, initialSubject, facultyList, sections]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const cleanCode = code.toUpperCase().trim();
      await invokeIdentityAdmin(
        isEdit
          ? {
              action: "update_subject_offering",
              offeringId: initialSubject!.offeringId,
              code: cleanCode,
              name: name.trim(),
              credits,
              minAttendance,
              facultyId,
              sectionId,
            }
          : {
              action: "create_subject_offering",
              code: cleanCode,
              name: name.trim(),
              credits,
              minAttendance,
              facultyId,
              sectionId,
            }
      );
      setSuccessMsg(isEdit ? `Updated subject ${cleanCode}.` : `Added subject ${cleanCode}.`);
      await onSaved();
      setTimeout(onClose, 900);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save subject.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AdminModalShell
      title={isEdit ? "Edit Subject" : "Add Subject"}
      subtitle="Manage subject code, credits, VTU attendance minimum, and assigned faculty"
      onClose={onClose}
      errorMsg={errorMsg}
      successMsg={successMsg}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Subject Code</label>
            <input type="text" placeholder="e.g. BCS504" value={code} onChange={(e) => setCode(e.target.value)} className={INPUT_CLASS} required />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Credits</label>
            <input type="number" min={1} max={10} value={credits} onChange={(e) => setCredits(Number(e.target.value))} className={INPUT_CLASS} required />
          </div>
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">Subject Name</label>
          <input type="text" placeholder="e.g. Artificial Intelligence" value={name} onChange={(e) => setName(e.target.value)} className={INPUT_CLASS} required />
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">Assigned Faculty</label>
          <select value={facultyId} onChange={(e) => setFacultyId(e.target.value)} className={INPUT_CLASS} required>
            {facultyList.map((f) => (
              <option key={f.facultyId} value={f.facultyId}>
                {f.fullName} ({f.employeeCode})
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Section</label>
            <select value={sectionId} onChange={(e) => setSectionId(e.target.value)} className={INPUT_CLASS} required>
              {sections.map((s) => (
                <option key={s.sectionId} value={s.sectionId}>
                  Section {s.name} (Sem {s.semester})
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Min Attendance %</label>
            <input
              type="number"
              min={50}
              max={100}
              value={minAttendance}
              onChange={(e) => setMinAttendance(Number(e.target.value))}
              className={INPUT_CLASS}
              required
            />
          </div>
        </div>
        <div className="pt-2 flex justify-end space-x-3">
          <button type="button" onClick={onClose} className="px-5 py-2.5 rounded-full text-xs font-bold text-[#736E65] hover:bg-black/5">
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center space-x-2 px-6 py-2.5 rounded-full text-xs font-bold bg-[#18181B] text-white hover:bg-[#27272A] disabled:opacity-50"
          >
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>{isEdit ? "Save Subject" : "Add Subject"}</span>
          </button>
        </div>
      </form>
    </AdminModalShell>
  );
}

export function TimetableFormModal({
  isOpen,
  initialSlot,
  offerings,
  classrooms,
  onClose,
  onSaved,
}: {
  isOpen: boolean;
  initialSlot: CrudTimetableSlot | null;
  offerings: CrudOffering[];
  classrooms: ClassroomOption[];
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const isEdit = Boolean(initialSlot);
  const [offeringId, setOfferingId] = useState("");
  const [classroomId, setClassroomId] = useState("");
  const [dayOfWeek, setDayOfWeek] = useState(1);
  const [startTime, setStartTime] = useState("08:30");
  const [endTime, setEndTime] = useState("09:30");
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    setOfferingId(initialSlot?.offeringId || offerings[0]?.offeringId || "");
    setClassroomId(initialSlot?.classroomId || classrooms[0]?.classroomId || "");
    setDayOfWeek(initialSlot?.dayOfWeek || 1);
    setStartTime(initialSlot?.startTime || "08:30");
    setEndTime(initialSlot?.endTime || "09:30");
  }, [isOpen, initialSlot, offerings, classrooms]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await invokeIdentityAdmin(
        isEdit
          ? {
              action: "update_timetable_slot",
              slotId: initialSlot!.slotId,
              offeringId,
              classroomId,
              dayOfWeek,
              startTime,
              endTime,
            }
          : {
              action: "create_timetable_slot",
              offeringId,
              classroomId,
              dayOfWeek,
              startTime,
              endTime,
            }
      );
      setSuccessMsg(isEdit ? "Updated timetable slot." : "Added timetable slot.");
      await onSaved();
      setTimeout(onClose, 900);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save timetable slot.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AdminModalShell
      title={isEdit ? "Edit Time Slot" : "Add Time Slot"}
      subtitle="Assign a subject, classroom, day, and lecture timing"
      onClose={onClose}
      errorMsg={errorMsg}
      successMsg={successMsg}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">Subject</label>
          <select value={offeringId} onChange={(e) => setOfferingId(e.target.value)} className={INPUT_CLASS} required>
            {offerings.map((o) => (
              <option key={o.offeringId} value={o.offeringId}>
                {o.subjectCode} — {o.subjectName}
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Day</label>
            <select value={dayOfWeek} onChange={(e) => setDayOfWeek(Number(e.target.value))} className={INPUT_CLASS}>
              {[
                [1, "Monday"],
                [2, "Tuesday"],
                [3, "Wednesday"],
                [4, "Thursday"],
                [5, "Friday"],
                [6, "Saturday"],
              ].map(([val, lbl]) => (
                <option key={val} value={val}>
                  {lbl}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Classroom</label>
            <select value={classroomId} onChange={(e) => setClassroomId(e.target.value)} className={INPUT_CLASS} required>
              {classrooms.map((c) => (
                <option key={c.classroomId} value={c.classroomId}>
                  {c.roomNumber} ({c.building})
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Start Time</label>
            <input type="time" value={startTime} onChange={(e) => setStartTime(e.target.value)} className={INPUT_CLASS} required />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">End Time</label>
            <input type="time" value={endTime} onChange={(e) => setEndTime(e.target.value)} className={INPUT_CLASS} required />
          </div>
        </div>
        <div className="pt-2 flex justify-end space-x-3">
          <button type="button" onClick={onClose} className="px-5 py-2.5 rounded-full text-xs font-bold text-[#736E65] hover:bg-black/5">
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center space-x-2 px-6 py-2.5 rounded-full text-xs font-bold bg-[#18181B] text-white hover:bg-[#27272A] disabled:opacity-50"
          >
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>{isEdit ? "Save Slot" : "Add Slot"}</span>
          </button>
        </div>
      </form>
    </AdminModalShell>
  );
}

export type RemoveTarget =
  | { kind: "student"; item: CrudStudent }
  | { kind: "faculty"; item: CrudFaculty }
  | { kind: "subject"; item: CrudOffering }
  | { kind: "slot"; item: CrudTimetableSlot }
  | { kind: "session"; item: CrudLectureSession };

export function ConfirmRemoveModal({
  target,
  facultyList,
  offerings,
  onClose,
  onRemoved,
}: {
  target: RemoveTarget | null;
  facultyList: CrudFaculty[];
  offerings: CrudOffering[];
  onClose: () => void;
  onRemoved: () => Promise<void>;
}) {
  const [replacementFacultyId, setReplacementFacultyId] = useState("");
  const [removing, setRemoving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [forceAttendanceCancel, setForceAttendanceCancel] = useState(false);

  const facultySubjectsCount =
    target?.kind === "faculty" ? offerings.filter((o) => o.facultyId === target.item.facultyId).length : 0;
  const otherFaculty =
    target?.kind === "faculty" ? facultyList.filter((f) => f.facultyId !== target.item.facultyId) : [];

  useEffect(() => {
    setErrorMsg(null);
    setForceAttendanceCancel(false);
    setReplacementFacultyId(otherFaculty[0]?.facultyId || "");
  }, [target]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!target) return null;

  const label =
    target.kind === "student"
      ? `${target.item.fullName} (${target.item.usn})`
      : target.kind === "faculty"
        ? `${target.item.fullName} (${target.item.employeeCode})`
        : target.kind === "subject"
          ? `${target.item.subjectCode} — ${target.item.subjectName}`
          : target.kind === "session"
            ? `${target.item.subjectCode} (${target.item.sessionDate})`
            : `${target.item.subjectCode} (${target.item.startTime} - ${target.item.endTime})`;

  const handleConfirm = async () => {
    setRemoving(true);
    setErrorMsg(null);
    try {
      if (target.kind === "student") {
        await invokeIdentityAdmin({ action: "remove_student", studentId: target.item.studentId });
      } else if (target.kind === "faculty") {
        await invokeIdentityAdmin({
          action: "remove_faculty",
          facultyId: target.item.facultyId,
          ...(facultySubjectsCount > 0 ? { replacementFacultyId } : {}),
        });
      } else if (target.kind === "subject") {
        await invokeIdentityAdmin({ action: "remove_subject_offering", offeringId: target.item.offeringId });
      } else if (target.kind === "session") {
        await invokeIdentityAdmin({
          action: "cancel_lecture_session",
          sessionId: target.item.sessionId,
          confirmWithAttendance: forceAttendanceCancel,
        });
        await fetch("/api/v1/kiosk/refresh", { method: "POST" }).catch(() => {});
      } else {
        await invokeIdentityAdmin({ action: "remove_timetable_slot", slotId: target.item.slotId });
      }
      await onRemoved();
      onClose();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Removal failed.";
      if (target.kind === "session" && msg.toLowerCase().includes("confirm")) {
        setForceAttendanceCancel(true);
      }
      setErrorMsg(msg);
    } finally {
      setRemoving(false);
    }
  };

  return (
    <AdminModalShell
      title={
        target.kind === "session"
          ? "Cancel Class Session"
          : `Remove ${target.kind === "slot" ? "Time Slot" : target.kind.charAt(0).toUpperCase() + target.kind.slice(1)}`
      }
      subtitle="Safe removal — past attendance logs are preserved."
      onClose={onClose}
      errorMsg={errorMsg}
      successMsg={null}
    >
      <div className="space-y-4">
        <div className="p-4 rounded-2xl bg-[#FEF8E8] border border-[#F6E7B0] text-xs text-[#694E0B] flex items-start gap-2.5">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          <div>
            Are you sure you want to {target.kind === "session" ? "cancel" : "remove"} <strong className="text-[#1C1917]">{label}</strong>?{" "}
            {target.kind === "session"
              ? "The session will be marked CANCELLED and excluded from the live Kiosk schedule."
              : "It will be removed from active schedules and lists while keeping existing attendance records safe."}
          </div>
        </div>

        {target.kind === "faculty" && facultySubjectsCount > 0 && (
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">
              Reassign {facultySubjectsCount} Active Subject{facultySubjectsCount > 1 ? "s" : ""} To:
            </label>
            <select
              value={replacementFacultyId}
              onChange={(e) => setReplacementFacultyId(e.target.value)}
              className={INPUT_CLASS}
              required
            >
              {otherFaculty.map((f) => (
                <option key={f.facultyId} value={f.facultyId}>
                  {f.fullName} ({f.employeeCode})
                </option>
              ))}
            </select>
          </div>
        )}

        <div className="pt-2 flex justify-end space-x-3">
          <button type="button" onClick={onClose} className="px-5 py-2.5 rounded-full text-xs font-bold text-[#736E65] hover:bg-black/5">
            Cancel
          </button>
          <button
            type="button"
            disabled={removing || (target.kind === "faculty" && facultySubjectsCount > 0 && !replacementFacultyId)}
            onClick={handleConfirm}
            className="inline-flex items-center space-x-2 px-6 py-2.5 rounded-full text-xs font-bold bg-[#991B1B] text-white hover:bg-[#7F1D1D] disabled:opacity-50"
          >
            {removing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>Confirm Remove</span>
          </button>
        </div>
      </div>
    </AdminModalShell>
  );
}

export function AdminAccountModal({
  isOpen,
  userId,
  initialName,
  initialEmail,
  onClose,
  onSaved,
}: {
  isOpen: boolean;
  userId: string;
  initialName: string;
  initialEmail: string;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    setFullName(initialName);
    setEmail(initialEmail);
    setPassword("");
  }, [isOpen, initialName, initialEmail]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await invokeIdentityAdmin({
        action: "update_user_account",
        userId,
        fullName: fullName.trim(),
        email: email.toLowerCase().trim(),
        ...(password.trim() ? { password: password.trim() } : {}),
      });
      setSuccessMsg("Admin account settings saved.");
      await onSaved();
      setTimeout(onClose, 900);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to update account.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AdminModalShell
      title="Admin Account Settings"
      subtitle="Edit registered Admin name, login email, or password"
      onClose={onClose}
      errorMsg={errorMsg}
      successMsg={successMsg}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">Full Name</label>
          <input type="text" value={fullName} onChange={(e) => setFullName(e.target.value)} className={INPUT_CLASS} required />
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">Login Email</label>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className={INPUT_CLASS} required />
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">New Password (Optional)</label>
          <input type="password" placeholder="Leave blank to keep current password" value={password} onChange={(e) => setPassword(e.target.value)} className={INPUT_CLASS} />
        </div>
        <div className="pt-2 flex justify-end space-x-3">
          <button type="button" onClick={onClose} className="px-5 py-2.5 rounded-full text-xs font-bold text-[#736E65] hover:bg-black/5">
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center space-x-2 px-6 py-2.5 rounded-full text-xs font-bold bg-[#18181B] text-white hover:bg-[#27272A] disabled:opacity-50"
          >
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>Save Account</span>
          </button>
        </div>
      </form>
    </AdminModalShell>
  );
}

function getTodayIstStr(): string {
  return new Date(Date.now() + 5.5 * 3600 * 1000).toISOString().slice(0, 10);
}

function getIstHmOffset(offsetMinutes = 0): string {
  return new Date(Date.now() + 5.5 * 3600 * 1000 + offsetMinutes * 60000).toISOString().slice(11, 16);
}

function isoToIstHm(iso: string | undefined, fallback: string): string {
  if (!iso) return fallback;
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return fallback;
  return new Date(parsed.getTime() + 5.5 * 3600 * 1000).toISOString().slice(11, 16);
}

export function ClassSessionFormModal({
  isOpen,
  initialSession,
  offerings,
  facultyList,
  classrooms,
  defaultOfferingId,
  onClose,
  onSaved,
}: {
  isOpen: boolean;
  initialSession: CrudLectureSession | null;
  offerings: CrudOffering[];
  facultyList: CrudFaculty[];
  classrooms: ClassroomOption[];
  defaultOfferingId?: string;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const isEdit = Boolean(initialSession);
  const [offeringId, setOfferingId] = useState("");
  const [facultyId, setFacultyId] = useState("");
  const [classroomId, setClassroomId] = useState("");
  const [sessionDate, setSessionDate] = useState(getTodayIstStr());
  const [startTime, setStartTime] = useState("09:30");
  const [endTime, setEndTime] = useState("10:30");
  const [statusVal, setStatusVal] = useState("IN_PROGRESS");
  const [replaceConflicting, setReplaceConflicting] = useState(true);
  const [allowParallel, setAllowParallel] = useState(false);
  const [switchKioskNow, setSwitchKioskNow] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    const chosenOffId = initialSession?.offeringId || defaultOfferingId || offerings[0]?.offeringId || "";
    const chosenOff = offerings.find((o) => o.offeringId === chosenOffId) || offerings[0];
    setOfferingId(chosenOffId);
    setFacultyId(initialSession?.facultyId || chosenOff?.facultyId || facultyList[0]?.facultyId || "");
    setClassroomId(initialSession?.classroomId || classrooms[0]?.classroomId || "");
    setSessionDate(initialSession?.sessionDate || getTodayIstStr());
    setStartTime(initialSession ? isoToIstHm(initialSession.scheduledStart, "09:30") : getIstHmOffset(0));
    setEndTime(initialSession ? isoToIstHm(initialSession.scheduledEnd, "10:30") : getIstHmOffset(60));
    setStatusVal(initialSession?.status || "IN_PROGRESS");
    setReplaceConflicting(true);
    setAllowParallel(false);
    setSwitchKioskNow(!isEdit);
  }, [isOpen, initialSession, offerings, facultyList, classrooms, defaultOfferingId, isEdit]);

  if (!isOpen) return null;

  const handleOfferingChange = (newOffId: string) => {
    setOfferingId(newOffId);
    if (!isEdit) {
      const off = offerings.find((o) => o.offeringId === newOffId);
      if (off?.facultyId) {
        setFacultyId(off.facultyId);
      }
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const result = (await invokeIdentityAdmin(
        isEdit
          ? {
              action: "update_lecture_session",
              sessionId: initialSession!.sessionId,
              offeringId,
              facultyId: facultyId || undefined,
              classroomId: classroomId || undefined,
              sessionDate,
              startTime,
              endTime,
              status: statusVal,
            }
          : {
              action: "schedule_lecture_session",
              offeringId,
              facultyId: facultyId || undefined,
              classroomId: classroomId || undefined,
              sessionDate,
              startTime,
              endTime,
              replaceConflicting,
              allowParallel,
            }
      )) as { session_id?: string };

      const selectedOffering = offerings.find((o) => o.offeringId === offeringId);
      const selectedFaculty = facultyList.find((f) => f.facultyId === facultyId);
      const targetSid = result?.session_id || initialSession?.sessionId;

      if (switchKioskNow && selectedOffering?.subjectCode) {
        await fetch("/api/v1/kiosk/subject", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            subject_code: selectedOffering.subjectCode,
            session_id: targetSid,
            faculty_name: selectedFaculty?.fullName || selectedOffering.facultyName,
            start_time: `${startTime}:00`,
            end_time: `${endTime}:00`,
          }),
        }).catch(() => {});
      } else {
        await fetch("/api/v1/kiosk/refresh", { method: "POST" }).catch(() => {});
      }

      setSuccessMsg(
        isEdit
          ? "Updated class session & synced Kiosk."
          : switchKioskNow
            ? "Scheduled class & switched live Kiosk to it."
            : "Scheduled class session."
      );
      await onSaved();
      setTimeout(onClose, 900);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save class session.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AdminModalShell
      title={isEdit ? "Edit / Substitute Class" : "Add Extra or Weekend Class"}
      subtitle="Schedule a class for any date (including Sat/Sun), substitute taking faculty, or switch Kiosk live"
      onClose={onClose}
      errorMsg={errorMsg}
      successMsg={successMsg}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-[#1C1917]">Subject</label>
          <select value={offeringId} onChange={(e) => handleOfferingChange(e.target.value)} className={INPUT_CLASS} required>
            {offerings.map((o) => (
              <option key={o.offeringId} value={o.offeringId}>
                {o.subjectCode} — {o.subjectName}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Faculty Taking Class</label>
            <select value={facultyId} onChange={(e) => setFacultyId(e.target.value)} className={INPUT_CLASS}>
              {facultyList.map((f) => (
                <option key={f.facultyId} value={f.facultyId}>
                  {f.fullName} ({f.employeeCode})
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Date (Weekdays or Weekend)</label>
            <input type="date" value={sessionDate} onChange={(e) => setSessionDate(e.target.value)} className={INPUT_CLASS} required />
          </div>
        </div>

        <div className="grid grid-cols-3 gap-3">
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Start</label>
            <input type="time" value={startTime} onChange={(e) => setStartTime(e.target.value)} className={INPUT_CLASS} required />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">End</label>
            <input type="time" value={endTime} onChange={(e) => setEndTime(e.target.value)} className={INPUT_CLASS} required />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Room</label>
            <select value={classroomId} onChange={(e) => setClassroomId(e.target.value)} className={INPUT_CLASS}>
              {classrooms.map((c) => (
                <option key={c.classroomId} value={c.classroomId}>
                  {c.roomNumber}
                </option>
              ))}
            </select>
          </div>
        </div>

        {isEdit && (
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-[#1C1917]">Session Status</label>
            <select value={statusVal} onChange={(e) => setStatusVal(e.target.value)} className={INPUT_CLASS}>
              <option value="IN_PROGRESS">IN_PROGRESS (Live Now)</option>
              <option value="SCHEDULED">SCHEDULED (Upcoming)</option>
              <option value="COMPLETED">COMPLETED (Finished)</option>
            </select>
          </div>
        )}

        {!isEdit && (
          <div className="p-3.5 rounded-2xl bg-[#FAF8F5] border border-[#EAE5DC] space-y-2 text-xs">
            <label className="flex items-center space-x-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={replaceConflicting && !allowParallel}
                onChange={(e) => {
                  setReplaceConflicting(e.target.checked);
                  if (e.target.checked) setAllowParallel(false);
                }}
                className="rounded border-stone-300"
              />
              <span className="font-semibold text-[#1C1917]">Replace conflicting timetable class in same time slot</span>
            </label>
            <label className="flex items-center space-x-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={allowParallel}
                onChange={(e) => setAllowParallel(e.target.checked)}
                className="rounded border-stone-300"
              />
              <span className="text-[#736E65]">Keep both (parallel batch / lab session)</span>
            </label>
          </div>
        )}

        <label className="flex items-center space-x-2.5 px-3.5 py-2.5 rounded-2xl bg-[#EFF7EB] border border-[#D5EBCB] text-xs cursor-pointer">
          <input
            type="checkbox"
            checked={switchKioskNow}
            onChange={(e) => setSwitchKioskNow(e.target.checked)}
            className="rounded border-emerald-400"
          />
          <span className="font-bold text-[#224A16]">Activate &amp; lock live Biometric Kiosk to this class immediately</span>
        </label>

        <div className="pt-2 flex justify-end space-x-3">
          <button type="button" onClick={onClose} className="px-5 py-2.5 rounded-full text-xs font-bold text-[#736E65] hover:bg-black/5">
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center space-x-2 px-6 py-2.5 rounded-full text-xs font-bold bg-[#18181B] text-white hover:bg-[#27272A] disabled:opacity-50"
          >
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>{isEdit ? "Save Changes" : "Schedule Class"}</span>
          </button>
        </div>
      </form>
    </AdminModalShell>
  );
}
