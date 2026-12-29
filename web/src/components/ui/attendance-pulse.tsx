"use client";

import React, { useMemo, useState } from "react";
import { TrendingUp, Flame, ShieldCheck, Clock, Calendar } from "lucide-react";
import { cn } from "@/lib/utils";
import { SubjectAttendance } from "@/lib/types";

export interface PulseSessionDot {
  sessionId: string;
  date: string;
  subjectCode: string;
  status: "PRESENT" | "ABSENT" | "EXCUSED" | "PENDING" | "CONFLICT_REVIEW";
  checkInTime?: string | null;
}

export interface AttendancePulseProps {
  totalAttended: number;
  totalConducted: number;
  overallPercentage: number | null;
  activeIsoDate: string;
  onSelectDate: (isoDate: string) => void;
  sessionDots?: PulseSessionDot[];
  subjects?: SubjectAttendance[];
  className?: string;
}

interface WeeklyPoint {
  week: string;
  attended: number;
  conducted: number;
  rate: number;
  label: string;
}

interface AcademicDayItem {
  isoDate: string;
  dayNum: number;
  weekday: string;
  sessions: number;
  presentCount: number;
  hasAbsence: boolean;
}

const WEEKDAY_SHORT = ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"];

function formatWeekKey(dateStr: string): { key: string; sortVal: number; label: string } {
  const parsed = new Date(`${dateStr}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) {
    return { key: dateStr, sortVal: 0, label: dateStr };
  }
  const day = parsed.getDay();
  const mondayDiff = day === 0 ? -6 : 1 - day;
  const monday = new Date(parsed);
  monday.setDate(parsed.getDate() + mondayDiff);
  const sunday = new Date(monday);
  sunday.setDate(monday.getDate() + 5);

  const fmt = (d: Date) =>
    d.toLocaleDateString("en-US", { month: "short", day: "2-digit" });

  const key = monday.toISOString().slice(0, 10);
  return { key, sortVal: monday.getTime(), label: `${fmt(monday)} - ${fmt(sunday)}` };
}

export function AttendancePulse({
  totalAttended,
  totalConducted,
  overallPercentage,
  activeIsoDate,
  onSelectDate,
  sessionDots = [],
  subjects = [],
  className,
}: AttendancePulseProps) {
  const [hoveredWeek, setHoveredWeek] = useState<WeeklyPoint | null>(null);

  const weeklyData: WeeklyPoint[] = useMemo(() => {
    if (sessionDots.length === 0) return [];
    const grouped = new Map<string, { sortVal: number; label: string; attended: number; conducted: number }>();

    for (const dot of sessionDots) {
      if (!dot.date) continue;
      const wk = formatWeekKey(dot.date);
      const entry = grouped.get(wk.key) || { sortVal: wk.sortVal, label: wk.label, attended: 0, conducted: 0 };
      entry.conducted += 1;
      if (dot.status === "PRESENT" || dot.status === "EXCUSED") {
        entry.attended += 1;
      }
      grouped.set(wk.key, entry);
    }

    return Array.from(grouped.values())
      .sort((a, b) => a.sortVal - b.sortVal)
      .slice(-12)
      .map((item, idx) => ({
        week: `W${idx + 1}`,
        attended: item.attended,
        conducted: item.conducted,
        rate: item.conducted > 0 ? Math.round((item.attended / item.conducted) * 100) : 0,
        label: item.label,
      }));
  }, [sessionDots]);

  const recentAcademicDays: AcademicDayItem[] = useMemo(() => {
    const byDate = new Map<string, { total: number; present: number; absent: number }>();
    for (const dot of sessionDots) {
      if (!dot.date) continue;
      const cur = byDate.get(dot.date) || { total: 0, present: 0, absent: 0 };
      cur.total += 1;
      if (dot.status === "PRESENT" || dot.status === "EXCUSED") cur.present += 1;
      else if (dot.status === "ABSENT") cur.absent += 1;
      byDate.set(dot.date, cur);
    }

    return Array.from(byDate.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .slice(-12)
      .map(([isoDate, counts]) => {
        const dt = new Date(`${isoDate}T00:00:00`);
        return {
          isoDate,
          dayNum: dt.getDate(),
          weekday: WEEKDAY_SHORT[dt.getDay()] || "Day",
          sessions: counts.total,
          presentCount: counts.present,
          hasAbsence: counts.absent > 0,
        };
      });
  }, [sessionDots]);

  // Real trailing consecutive presence streak from chronological records
  const currentStreak = useMemo(() => {
    const ordered = [...sessionDots].sort((a, b) => a.date.localeCompare(b.date));
    let streak = 0;
    for (let i = ordered.length - 1; i >= 0; i--) {
      if (ordered[i].status === "PRESENT" || ordered[i].status === "EXCUSED") {
        streak++;
      } else if (ordered[i].status === "ABSENT") {
        break;
      }
    }
    return streak;
  }, [sessionDots]);

  // Real average check-in time if recorded timestamps exist
  const avgScanLabel = useMemo(() => {
    const minutesList: number[] = [];
    for (const dot of sessionDots) {
      if (!dot.checkInTime) continue;
      const dt = new Date(dot.checkInTime);
      if (Number.isNaN(dt.getTime())) continue;
      minutesList.push(dt.getHours() * 60 + dt.getMinutes());
    }
    if (minutesList.length === 0) return "Synced today";
    const avgMin = Math.round(minutesList.reduce((a, b) => a + b, 0) / minutesList.length);
    const h24 = Math.floor(avgMin / 60);
    const m = avgMin % 60;
    const period = h24 >= 12 ? "PM" : "AM";
    const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
    return `${String(h12).padStart(2, "0")}:${String(m).padStart(2, "0")} ${period} avg`;
  }, [sessionDots]);

  // Real VTU safe margin / recovery count
  const safeMarginLabel = useMemo(() => {
    if (totalConducted <= 0) return "No classes yet";
    const pct = (totalAttended / totalConducted) * 100;
    if (pct >= 85.0) {
      const missable = Math.max(0, Math.floor(totalAttended / 0.85 - totalConducted));
      return `${missable} class${missable === 1 ? "" : "es"} buffer`;
    }
    const needed = Math.max(1, Math.ceil((0.85 * totalConducted - totalAttended) / 0.15));
    return `Need +${needed} for 85%`;
  }, [totalAttended, totalConducted]);

  const width = 580;
  const height = 90;
  const paddingX = 24;
  const paddingY = 16;

  const points = useMemo(() => {
    if (weeklyData.length === 0) return [];
    return weeklyData.map((item, idx) => {
      const denom = Math.max(1, weeklyData.length - 1);
      const x =
        weeklyData.length === 1
          ? width / 2
          : paddingX + (idx / denom) * (width - 2 * paddingX);
      // Scale Y strictly by real weekly attendance percentage (50%-100% band)
      const clampedRate = Math.max(50, Math.min(100, item.rate));
      const normalizedY = 1 - (clampedRate - 50) / 50;
      const y = paddingY + normalizedY * (height - 2 * paddingY);
      return { x, y, item };
    });
  }, [weeklyData]);

  const pathD = useMemo(() => {
    if (points.length === 0) return "";
    if (points.length === 1) return `M ${points[0].x - 20} ${points[0].y} L ${points[0].x + 20} ${points[0].y}`;
    let d = `M ${points[0].x} ${points[0].y}`;
    for (let i = 0; i < points.length - 1; i++) {
      const p0 = points[i === 0 ? 0 : i - 1];
      const p1 = points[i];
      const p2 = points[i + 1];
      const p3 = points[i + 2] || p2;

      const cp1x = p1.x + (p2.x - p0.x) / 6;
      const cp1y = p1.y + (p2.y - p0.y) / 6;
      const cp2x = p2.x - (p3.x - p1.x) / 6;
      const cp2y = p2.y - (p3.y - p1.y) / 6;

      d += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
    }
    return d;
  }, [points]);

  const areaD = useMemo(() => {
    if (!pathD || points.length < 2) return "";
    const last = points[points.length - 1];
    const first = points[0];
    return `${pathD} L ${last.x} ${height} L ${first.x} ${height} Z`;
  }, [pathD, points]);

  return (
    <div className={cn("space-y-4 tabular-metrics", className)}>
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-white/10">
        <div className="flex items-center space-x-2">
          <div className="w-7 h-7 rounded-full bg-white/10 flex items-center justify-center text-[#FFC837] shadow-xs">
            <TrendingUp className="w-3.5 h-3.5" />
          </div>
          <div>
            <div className="text-xs font-bold text-white flex items-center gap-1.5">
              <span>Weekly Trend</span>
              <span className="w-1.5 h-1.5 rounded-full bg-[#10B981]" />
            </div>
            <p className="text-[10px] text-white/55">
              Attendance consistency across recent weeks
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
          <div className="flex items-center space-x-1 px-2.5 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-300">
            <Flame className="w-3 h-3 text-[#FFC837]" />
            <span className="font-bold">{currentStreak} streak</span>
          </div>
          <div className="hidden sm:flex items-center space-x-1 px-2.5 py-1 rounded-full bg-white/5 border border-white/10 text-white/80">
            <Clock className="w-3 h-3 text-[#60A5FA]" />
            <span>{avgScanLabel}</span>
          </div>
          <div className="flex items-center space-x-1 px-2.5 py-1 rounded-full bg-white/5 border border-white/10 text-[#FFC837]">
            <ShieldCheck className="w-3 h-3" />
            <span>{safeMarginLabel}</span>
          </div>
        </div>
      </div>

      {/* Live Weekly Compliance Spline */}
      <div className="relative rounded-2xl bg-white/[0.02] border border-white/5 p-3 overflow-hidden">
        <div className="flex items-center justify-between text-[10px] text-white/45 mb-1 font-mono">
          <span>{weeklyData.length > 0 ? `LAST ${weeklyData.length} WEEKS` : "NO SESSIONS"}</span>
          <span className="text-emerald-400 font-bold">
            {overallPercentage !== null ? `${overallPercentage}% overall` : "No data yet"}
          </span>
        </div>

        {points.length > 0 ? (
          <svg
            viewBox={`0 0 ${width} ${height}`}
            className="w-full h-20 sm:h-24 overflow-visible"
            preserveAspectRatio="none"
          >
            <defs>
              <linearGradient id="intellyPulseGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#FFC837" stopOpacity="0.35" />
                <stop offset="50%" stopColor="#10B981" stopOpacity="0.15" />
                <stop offset="100%" stopColor="#10B981" stopOpacity="0.0" />
              </linearGradient>
              <linearGradient id="intellyStrokeGradient" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#FFC837" />
                <stop offset="60%" stopColor="#34D399" />
                <stop offset="100%" stopColor="#6EE7B7" />
              </linearGradient>
            </defs>

            {areaD && <path d={areaD} fill="url(#intellyPulseGradient)" />}
            <path d={pathD} fill="none" stroke="url(#intellyStrokeGradient)" strokeWidth="2.5" strokeLinecap="round" />

            {points.map((pt, i) => {
              const isHovered = hoveredWeek?.week === pt.item.week;
              const isLatest = i === points.length - 1;

              return (
                <g key={pt.item.week} className="cursor-pointer">
                  <circle
                    cx={pt.x}
                    cy={pt.y}
                    r={isHovered ? 5 : isLatest ? 4 : 3}
                    className={cn(
                      "transition-all duration-200",
                      isLatest
                        ? "fill-[#FFC837] stroke-white stroke-2"
                        : isHovered
                        ? "fill-white stroke-[#10B981] stroke-2"
                        : "fill-emerald-400"
                    )}
                    onMouseEnter={() => setHoveredWeek(pt.item)}
                    onMouseLeave={() => setHoveredWeek(null)}
                  />
                </g>
              );
            })}
          </svg>
        ) : (
          <div className="h-20 flex items-center justify-center text-xs text-white/45 font-mono">
            No conducted sessions recorded for this filter yet.
          </div>
        )}

        <div className="mt-1 pt-2 border-t border-white/5 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono min-h-[24px]">
          {hoveredWeek ? (
            <div className="flex items-center space-x-2 text-[#FFC837]">
              <span className="font-bold">{hoveredWeek.week} ({hoveredWeek.label}):</span>
              <span>{hoveredWeek.attended} of {hoveredWeek.conducted} classes</span>
              <span>&bull;</span>
              <span className="text-emerald-400 font-bold">{hoveredWeek.rate}%</span>
            </div>
          ) : (
            <div className="text-white/45 text-[10px]">
              Tap a date below to view its schedule.
            </div>
          )}
          <span className="text-[10px] text-white/55">
            Total: <strong className="text-white">{totalConducted}</strong> &bull; {subjects.length} subjects
          </span>
        </div>
      </div>

      {/* Live Recent Instructional Day Strip */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-[11px]">
          <span className="text-white/75 font-semibold flex items-center gap-1.5">
            <Calendar className="w-3.5 h-3.5 text-[#FFC837]" />
            <span>Recent Class Days</span>
          </span>
          <span className="text-[10px] text-white/45 font-mono">
            Last {recentAcademicDays.length} days
          </span>
        </div>

        {recentAcademicDays.length > 0 ? (
          <div className="grid grid-cols-6 sm:grid-cols-12 gap-1.5">
            {recentAcademicDays.map((d) => {
              const isSelected = d.isoDate === activeIsoDate;
              return (
                <button
                  key={d.isoDate}
                  type="button"
                  onClick={() => onSelectDate(d.isoDate)}
                  className={cn(
                    "p-2 rounded-2xl border text-center transition-all duration-200 flex flex-col items-center justify-between gap-1 cursor-pointer min-h-[54px]",
                    isSelected
                      ? "bg-[#FFC837] border-[#FFC837] text-[#18181B] shadow-md font-bold"
                      : "bg-white/[0.04] border-white/10 text-white/80 hover:bg-white/10 hover:border-white/20"
                  )}
                  title={`${d.isoDate}: ${d.presentCount}/${d.sessions} Present`}
                >
                  <span className={cn("text-[9px] uppercase font-mono", isSelected ? "text-[#18181B]/75" : "text-white/45")}>
                    {d.weekday}
                  </span>
                  <span className="text-xs font-bold">{d.dayNum}</span>
                  <div className="flex items-center space-x-0.5">
                    <span
                      className={cn(
                        "w-1.5 h-1.5 rounded-full",
                        isSelected
                          ? "bg-[#18181B]"
                          : d.hasAbsence
                          ? "bg-amber-400"
                          : "bg-emerald-400"
                      )}
                    />
                    <span className={cn("text-[9px] font-mono", isSelected ? "text-[#18181B]" : "text-white/45")}>
                      {d.presentCount}/{d.sessions}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="text-[11px] font-mono text-white/45 py-2">
            No instructional day entries recorded yet.
          </div>
        )}
      </div>
    </div>
  );
}
