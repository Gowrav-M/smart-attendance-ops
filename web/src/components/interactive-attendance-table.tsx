"use client";

import React, { useState, useEffect, useMemo } from "react";
import cohortData from "@/lib/authoritative-cohort.json";
import {
  Search,
  ArrowUpDown,
  ArrowUp,
  ArrowDown,
  ShieldAlert,
  CheckCircle2,
  AlertTriangle,
  Download,
  Copy,
  Check,
  ChevronLeft,
  ChevronRight,
  Filter,
} from "lucide-react";

export interface AttendanceStudent {
  usn: string;
  name: string;
  email?: string;
  attended: number;
  conducted: number;
  percentage: number;
  status: "COMPLIANT" | "CONDONATION" | "CRITICAL_SHORTAGE" | string;
  classes_needed_for_75?: number;
  subject_code?: string;
}

interface InteractiveAttendanceTableProps {
  students: AttendanceStudent[];
  courseCode?: string;
  courseName?: string;
  section?: string;
  totalConducted?: number;
  compact?: boolean;
}

export function InteractiveAttendanceTable({
  students = [],
  courseCode = "BAI515A",
  courseName = "Unix System Programming",
  section = "5A",
  totalConducted = 48,
  compact = false,
}: InteractiveAttendanceTableProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [sortField, setSortField] = useState<"name" | "usn" | "percentage" | "attended">("percentage");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("asc");
  const [currentPage, setCurrentPage] = useState(1);
  const [copiedUsn, setCopiedUsn] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<"FULL_COHORT" | "AI_FOCUS">("FULL_COHORT");
  const [fetchedCohort, setFetchedCohort] = useState<AttendanceStudent[]>([]);
  const pageSize = compact ? 8 : 12;

  // Authoritative full 64-student cohort fetcher from backend endpoint
  useEffect(() => {
    let active = true;
    async function loadFullCohort() {
      try {
        const res = await fetch(`/api/v1/hermes/historical/students?section=${encodeURIComponent(section)}`);
        if (res.ok) {
          const data = await res.json();
          if (Array.isArray(data.students) && data.students.length > 0 && active) {
            setFetchedCohort(data.students as unknown as AttendanceStudent[]);
            return;
          }
        }
      } catch {
        // Fallback to local authoritative cohort JSON
      }
      if (active && cohortData && Array.isArray(cohortData.students)) {
        setFetchedCohort(cohortData.students as unknown as AttendanceStudent[]);
      }
    }
    loadFullCohort();
    return () => {
      active = false;
    };
  }, [section]);

  const sourceDataset = useMemo(() => {
    if (viewMode === "AI_FOCUS" && students && students.length > 0) {
      return students;
    }
    if (fetchedCohort && fetchedCohort.length > 0) {
      return fetchedCohort;
    }
    if (students && students.length > 0) {
      return students;
    }
    return (cohortData?.students || []) as unknown as AttendanceStudent[];
  }, [viewMode, students, fetchedCohort]);

  // Normalize student objects across diverse MCP tool return schemas
  const normalizedStudents: AttendanceStudent[] = useMemo(() => {
    return ((sourceDataset as unknown as Array<Record<string, unknown>>) || []).map((raw, index: number) => {
      const usn = String(raw.usn || raw.student_id || `STU-${index + 1}`).trim();
      const name = String(raw.name || raw.student_name || "Student").trim();
      const pct = Number(
        raw.percentage ??
        raw.attendance_percentage ??
        raw.current_percentage ??
        0
      );
      const attended = Number(raw.attended ?? raw.total_attended ?? 0);
      const conducted = Number(raw.conducted ?? raw.total_conducted ?? totalConducted ?? 48);
      let status = raw.status as string | undefined;
      if (!status) {
        if (pct < 75.0) status = "CRITICAL_SHORTAGE";
        else if (pct < 85.0) status = "CONDONATION";
        else status = "COMPLIANT";
      }
      const classes_needed = Number(
        raw.classes_needed_for_75 ??
        raw.classes_needed ??
        raw.consecutive_needed_to_reach_target ??
        (pct < 75.0 ? Math.max(1, Math.ceil((0.75 * conducted - attended) / 0.25)) : 0)
      );
      const email = typeof raw.email === "string" && raw.email ? raw.email : `${usn.toLowerCase()}@gmail.com`;
      const subjectCode = typeof raw.subject_code === "string" && raw.subject_code ? raw.subject_code : courseCode;

      return {
        usn,
        name,
        email,
        attended,
        conducted,
        percentage: Number.isFinite(pct) ? pct : 0,
        status,
        classes_needed_for_75: classes_needed,
        subject_code: subjectCode,
      };
    });
  }, [sourceDataset, totalConducted, courseCode]);

  // Filter & Search
  const filteredStudents = useMemo(() => {
    return normalizedStudents.filter((s) => {
      const q = searchQuery.toLowerCase().trim();
      const matchSearch =
        !q ||
        s.name.toLowerCase().includes(q) ||
        s.usn.toLowerCase().includes(q);

      const matchStatus =
        statusFilter === "ALL" ||
        (statusFilter === "CRITICAL" && (s.percentage < 75.0 || s.status === "CRITICAL_SHORTAGE")) ||
        (statusFilter === "CONDONATION" && (s.percentage >= 75.0 && s.percentage < 85.0 || s.status === "CONDONATION")) ||
        (statusFilter === "COMPLIANT" && (s.percentage >= 85.0 || s.status === "COMPLIANT"));

      return matchSearch && matchStatus;
    });
  }, [normalizedStudents, searchQuery, statusFilter]);

  // Sort
  const sortedStudents = useMemo(() => {
    return [...filteredStudents].sort((a, b) => {
      let comparison = 0;
      if (sortField === "name") {
        comparison = a.name.localeCompare(b.name);
      } else if (sortField === "usn") {
        comparison = a.usn.localeCompare(b.usn);
      } else if (sortField === "percentage") {
        comparison = a.percentage - b.percentage;
      } else if (sortField === "attended") {
        comparison = a.attended - b.attended;
      }
      return sortOrder === "asc" ? comparison : -comparison;
    });
  }, [filteredStudents, sortField, sortOrder]);

  // Pagination
  const totalPages = Math.ceil(sortedStudents.length / pageSize) || 1;
  const paginatedStudents = useMemo(() => {
    const start = (currentPage - 1) * pageSize;
    return sortedStudents.slice(start, start + pageSize);
  }, [sortedStudents, currentPage, pageSize]);

  const handleSort = (field: "name" | "usn" | "percentage" | "attended") => {
    if (sortField === field) {
      setSortOrder(sortOrder === "asc" ? "desc" : "asc");
    } else {
      setSortField(field);
      setSortOrder(field === "percentage" ? "asc" : "desc");
    }
    setCurrentPage(1);
  };

  const copyToClipboard = (usn: string) => {
    navigator.clipboard.writeText(usn);
    setCopiedUsn(usn);
    setTimeout(() => setCopiedUsn(null), 1500);
  };

  const exportCSV = () => {
    const headers = ["USN", "Name", "Email", "Attended", "Conducted", "Percentage", "Status", "Classes Needed For 75%"];
    const rows = sortedStudents.map((s) => [
      s.usn,
      `"${s.name}"`,
      s.email || `${s.usn.toLowerCase()}@gmail.com`,
      s.attended,
      s.conducted || totalConducted,
      `${s.percentage.toFixed(2)}%`,
      s.status,
      s.classes_needed_for_75 || 0,
    ]);
    const csvContent = [headers.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.setAttribute("href", url);
    link.setAttribute("download", `${courseCode}_Section${section}_Attendance.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  // Metrics summary
  const compliantCount = normalizedStudents.filter((s) => s.percentage >= 85.0).length;
  const condonationCount = normalizedStudents.filter((s) => s.percentage >= 75.0 && s.percentage < 85.0).length;
  const criticalCount = normalizedStudents.filter((s) => s.percentage < 75.0).length;

  return (
    <div className="w-full rounded-[24px] border border-white/10 bg-[#16161A] shadow-md overflow-hidden text-xs text-slate-200">
      {/* Header bar */}
      <div className="p-3.5 sm:p-4 bg-white/[0.03] border-b border-white/10 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-0.5 rounded-full font-mono font-bold text-[10px] bg-[#FCE77A] text-[#2E2502]">
              {courseCode}
            </span>
            <span className="font-semibold text-sm text-white">
              {courseName}
            </span>
            <span className="px-2 py-0.5 rounded-full text-[10px] bg-white/10 font-bold text-slate-300">
              Sec {section}
            </span>
          </div>
          <div className="flex items-center gap-3 mt-1.5 text-[11px] text-slate-400">
            <span>{normalizedStudents.length} Total Enrolled</span>
            <span>•</span>
            <span className="text-[#B0C58A] font-bold">{compliantCount} Compliant (&ge;85%)</span>
            <span>•</span>
            <span className="text-[#FCE77A] font-bold">{condonationCount} Condonation</span>
            <span>•</span>
            <span className="text-[#FFCCD8] font-bold">{criticalCount} Critical (&lt;75%)</span>
          </div>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-auto shrink-0">
          {students && students.length > 0 && students.length < (fetchedCohort.length || 64) && (
            <div className="inline-flex items-center bg-white/[0.04] border border-white/10 p-0.5 rounded-lg text-xs">
              <button
                type="button"
                onClick={() => {
                  setViewMode("FULL_COHORT");
                  setCurrentPage(1);
                }}
                className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition-all ${
                  viewMode === "FULL_COHORT"
                    ? "bg-emerald-500 text-slate-950 font-bold shadow-xs"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                All 64 Cohort
              </button>
              <button
                type="button"
                onClick={() => {
                  setViewMode("AI_FOCUS");
                  setCurrentPage(1);
                }}
                className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition-all ${
                  viewMode === "AI_FOCUS"
                    ? "bg-emerald-500 text-slate-950 font-bold shadow-xs"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                AI Focus ({students.length})
              </button>
            </div>
          )}

          <button
            onClick={exportCSV}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-white/10 bg-white/[0.06] hover:bg-white/[0.12] text-slate-200 font-medium transition-colors cursor-pointer text-xs shadow-2xs"
            title="Export cohort attendance to CSV"
          >
            <Download className="w-3.5 h-3.5 text-slate-400" />
            <span>Export CSV</span>
          </button>
        </div>
      </div>

      {/* Search & Filter Toolbar */}
      <div className="p-3 bg-[#18181D] border-b border-white/10 flex flex-col sm:flex-row items-center gap-2.5">
        <div className="relative flex-1 w-full">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            placeholder="Search by student name or USN (e.g. 4MN24CI014)..."
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setCurrentPage(1);
            }}
            className="w-full pl-8 pr-3 py-1.5 rounded-lg border border-white/10 bg-white/[0.04] focus:bg-white/[0.08] focus:outline-none focus:ring-1 focus:ring-emerald-500/50 text-xs text-white placeholder-slate-500"
          />
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto shrink-0">
          <div className="flex items-center gap-1.5 bg-white/[0.04] border border-white/10 rounded-lg px-2.5 py-1 text-xs">
            <Filter className="w-3 h-3 text-slate-400" />
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setCurrentPage(1);
              }}
              className="bg-slate-900 text-xs text-slate-200 focus:outline-none cursor-pointer font-medium"
            >
              <option value="ALL">All Categories ({normalizedStudents.length})</option>
              <option value="CRITICAL">Critical Shortage &lt;75% ({criticalCount})</option>
              <option value="CONDONATION">Condonation 75–84.9% ({condonationCount})</option>
              <option value="COMPLIANT">Compliant &ge;85% ({compliantCount})</option>
            </select>
          </div>
        </div>
      </div>

      {/* Interactive Table Container */}
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="bg-white/[0.02] border-b border-white/10 text-[10px] uppercase font-bold text-slate-400 tracking-wider select-none">
              <th className="py-2.5 px-3.5 w-12 text-center">#</th>
              <th
                onClick={() => handleSort("usn")}
                className="py-2.5 px-3 cursor-pointer hover:text-white transition-colors"
              >
                <div className="flex items-center gap-1">
                  <span>USN</span>
                  {sortField === "usn" ? (
                    sortOrder === "asc" ? <ArrowUp className="w-3 h-3 text-emerald-400" /> : <ArrowDown className="w-3 h-3 text-emerald-400" />
                  ) : (
                    <ArrowUpDown className="w-2.5 h-2.5 opacity-40" />
                  )}
                </div>
              </th>
              <th
                onClick={() => handleSort("name")}
                className="py-2.5 px-3 cursor-pointer hover:text-white transition-colors"
              >
                <div className="flex items-center gap-1">
                  <span>Student Name</span>
                  {sortField === "name" ? (
                    sortOrder === "asc" ? <ArrowUp className="w-3 h-3 text-emerald-400" /> : <ArrowDown className="w-3 h-3 text-emerald-400" />
                  ) : (
                    <ArrowUpDown className="w-2.5 h-2.5 opacity-40" />
                  )}
                </div>
              </th>
              <th
                onClick={() => handleSort("attended")}
                className="py-2.5 px-3 text-center cursor-pointer hover:text-white transition-colors"
              >
                <div className="flex items-center justify-center gap-1">
                  <span>Attended / Conducted</span>
                  {sortField === "attended" ? (
                    sortOrder === "asc" ? <ArrowUp className="w-3 h-3 text-emerald-400" /> : <ArrowDown className="w-3 h-3 text-emerald-400" />
                  ) : (
                    <ArrowUpDown className="w-2.5 h-2.5 opacity-40" />
                  )}
                </div>
              </th>
              <th
                onClick={() => handleSort("percentage")}
                className="py-2.5 px-3 text-right cursor-pointer hover:text-white transition-colors"
              >
                <div className="flex items-center justify-end gap-1">
                  <span>VTU %</span>
                  {sortField === "percentage" ? (
                    sortOrder === "asc" ? <ArrowUp className="w-3 h-3 text-emerald-400" /> : <ArrowDown className="w-3 h-3 text-emerald-400" />
                  ) : (
                    <ArrowUpDown className="w-2.5 h-2.5 opacity-40" />
                  )}
                </div>
              </th>
              <th className="py-2.5 px-3.5 text-center">Status / Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.05]">
            {paginatedStudents.length === 0 ? (
              <tr>
                <td colSpan={6} className="py-8 text-center text-slate-500 bg-transparent">
                  No student records matched &quot;{searchQuery}&quot; in the selected filter.
                </td>
              </tr>
            ) : (
              paginatedStudents.map((s, idx) => {
                const globalIndex = (currentPage - 1) * pageSize + idx + 1;
                const isCritical = s.percentage < 75.0;
                const isCondonation = s.percentage >= 75.0 && s.percentage < 85.0;

                return (
                  <tr
                    key={s.usn}
                    className={`transition-colors hover:bg-white/[0.03] ${
                      isCritical
                        ? "bg-rose-950/20"
                        : idx % 2 === 1
                        ? "bg-white/[0.01]"
                        : "bg-transparent"
                    }`}
                  >
                    <td className="py-2.5 px-3.5 text-center text-slate-500 font-mono text-[11px]">
                      {globalIndex}
                    </td>

                    <td className="py-2.5 px-3">
                      <div className="flex items-center gap-1.5 font-mono font-semibold text-white">
                        <span>{s.usn}</span>
                        <button
                          onClick={() => copyToClipboard(s.usn)}
                          className="text-slate-400 hover:text-white p-0.5 rounded transition-colors cursor-pointer"
                          title="Copy USN"
                        >
                          {copiedUsn === s.usn ? (
                            <Check className="w-3 h-3 text-emerald-400" />
                          ) : (
                            <Copy className="w-3 h-3 opacity-60" />
                          )}
                        </button>
                      </div>
                    </td>

                    <td className="py-2.5 px-3">
                      <div className="font-medium text-slate-200">{s.name}</div>
                      {s.email && (
                        <div className="text-[10px] text-slate-400 font-mono">{s.email}</div>
                      )}
                    </td>

                    <td className="py-2.5 px-3 text-center">
                      <span className="font-mono font-semibold text-white">{s.attended}</span>
                      <span className="text-slate-500 font-mono text-[11px]"> / {s.conducted || totalConducted}</span>
                    </td>

                    <td className="py-2.5 px-3 text-right">
                      <span
                        className={`font-mono font-bold text-xs ${
                          isCritical
                            ? "text-rose-400"
                            : isCondonation
                            ? "text-amber-400"
                            : "text-emerald-400"
                        }`}
                      >
                        {s.percentage.toFixed(2)}%
                      </span>
                    </td>

                    <td className="py-2.5 px-3.5 text-center">
                      {isCritical ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-500/15 text-rose-400 border border-rose-500/30">
                          <ShieldAlert className="w-3 h-3 text-rose-400" />
                          Detention Risk ({s.classes_needed_for_75 || 1}+ needed)
                        </span>
                      ) : isCondonation ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-500/15 text-amber-400 border border-amber-500/30">
                          <AlertTriangle className="w-3 h-3 text-amber-400" />
                          Condonation Band
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                          <CheckCircle2 className="w-3 h-3 text-emerald-400" />
                          {s.percentage === 100.0 ? "Exemplary 100%" : "Compliant"}
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination Footer */}
      <div className="p-3 bg-[#18181D] border-t border-white/10 flex items-center justify-between text-xs text-slate-400">
        <div>
          Showing{" "}
          <strong className="text-white">
            {sortedStudents.length === 0 ? 0 : (currentPage - 1) * pageSize + 1}
          </strong>{" "}
          to{" "}
          <strong className="text-white">
            {Math.min(currentPage * pageSize, sortedStudents.length)}
          </strong>{" "}
          of <strong className="text-white">{sortedStudents.length}</strong> matching students
        </div>

        {totalPages > 1 && (
          <div className="flex items-center gap-1.5">
            <button
              onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
              disabled={currentPage === 1}
              className="p-1 rounded-md border border-white/10 bg-white/[0.04] hover:bg-white/[0.08] disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
              title="Previous Page"
            >
              <ChevronLeft className="w-3.5 h-3.5 text-white" />
            </button>
            <span className="px-2 font-mono text-[11px] text-white">
              {currentPage} / {totalPages}
            </span>
            <button
              onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
              disabled={currentPage === totalPages}
              className="p-1 rounded-md border border-white/10 bg-white/[0.04] hover:bg-white/[0.08] disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
              title="Next Page"
            >
              <ChevronRight className="w-3.5 h-3.5 text-white" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
