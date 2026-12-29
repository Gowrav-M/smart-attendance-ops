"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  ScanFace,
  HardDrive,
  Cpu,
  Database,
  Sparkles,
  FileText,
  Mail,
  ShieldCheck,
  BookOpen,
  GraduationCap,
  ArrowRight,
  Lock,
  CheckCircle2,
  AlertTriangle,
} from "lucide-react";
import {
  AreaChart,
  Area,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  RadialBarChart,
  RadialBar,
  PolarAngleAxis,
} from "recharts";
import { AnimatedBeam } from "@/components/ui/animated-beam";
import { BorderBeam } from "@/components/ui/border-beam";
import { SlidingNumber } from "@/components/ui/sliding-number";
import { VtuSlider } from "@/components/ui/vtu-slider";
import { ISLAND_SPRING } from "@/components/dynamic-island";
import type { UserRole } from "@/lib/types";

interface BentoShowcaseProps {
  cohortCount: number;
  compliantCount: number;
  overallPct: number;
  verifiedSessions: number;
  conflictsCount: number;
  activeSubjectsCount?: number;
  slotCount: number;
}

const ATTENDANCE_TREND = [
  { month: "Sep", rate: 89.4 },
  { month: "Oct W2", rate: 87.8 },
  { month: "Oct W4", rate: 90.2 },
  { month: "Nov W2", rate: 88.9 },
  { month: "Nov W4", rate: 91.5 },
  { month: "Dec", rate: 92.3 },
];

const HERMES_SCENARIOS = [
  {
    id: "absentees",
    label: "Leave Check",
    prompt: "Who missed ToC yesterday and did anyone send a leave email?",
    tools: ["Class Roster", "Faculty Gmail"],
    summary: "Absentees listed · 1 leave email matched",
    artifact: "ToC_Absentees.pdf",
  },
  {
    id: "shortage",
    label: "Shortage PDF",
    prompt: "Send me Section 5A's 85% shortage list as a PDF",
    tools: ["Semester Totals", "Report Builder"],
    summary: "All 5th Sem subjects checked cleanly",
    artifact: "Section5A_Shortage.pdf",
  },
] as const;

export function ArchitectureBentoSection({
  cohortCount,
  compliantCount,
  overallPct,
  verifiedSessions,
  conflictsCount,
  activeSubjectsCount = 11,
}: Omit<BentoShowcaseProps, "slotCount">) {
  const beamContainerRef = useRef<HTMLDivElement>(null);
  const kioskRef = useRef<HTMLDivElement>(null);
  const walRef = useRef<HTMLDivElement>(null);
  const mcpHubRef = useRef<HTMLDivElement>(null);
  const cloudRef = useRef<HTMLDivElement>(null);

  const [hermesScenarioIdx, setHermesScenarioIdx] = useState(0);
  const [conflictSimulated, setConflictSimulated] = useState(true);
  const [chartMounted, setChartMounted] = useState(false);

  useEffect(() => {
    setChartMounted(true);
  }, []);

  const trendSeries = [
    ...ATTENDANCE_TREND.slice(0, -1),
    { month: "Dec", rate: Number(overallPct.toFixed(1)) },
  ];
  const scenario = HERMES_SCENARIOS[hermesScenarioIdx];

  return (
    <section id="architecture" className="space-y-6 scroll-mt-24">
      {/* Compact Editorial Section Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2 pb-1">
        <div>
          <span className="text-[11px] font-mono uppercase tracking-[0.16em] text-[#736E65] font-semibold">
            How It Helps Campus
          </span>
          <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-[-0.025em] text-[#111113] mt-1">
            Built for real classrooms,{" "}
            <span className="font-serif italic font-normal text-[#4B4439]">
              not paper registers
            </span>
          </h2>
        </div>
        <span className="text-xs font-mono text-[#736E65] tabular-metrics">
          0 Photos Saved &bull; {activeSubjectsCount} Subjects &bull; Clear Audit History
        </span>
      </div>

      {/* Tailark Features-8 Style Asymmetric Bento Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        {/* Card 1 (7 cols): Interactive Check-In Pipeline */}
        <motion.div
          whileHover={{ y: -2 }}
          transition={ISLAND_SPRING}
          className="lg:col-span-7 bento-satin-shell bento-tint-yellow rounded-[28px] p-6 sm:p-7 flex flex-col justify-between gap-6"
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <span className="inline-flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-[#2E2502]/10 text-[#2E2502] font-bold">
                Doorway Check-In
              </span>
              <h3 className="font-display text-lg sm:text-xl font-bold tracking-tight text-[#1A1604] mt-2">
                Fast Face Recognition &amp; Offline Backup
              </h3>
              <p className="text-xs sm:text-[13px] text-[#4C421C] mt-1 max-w-[46ch]">
                Checks students in right at the classroom door—even if campus Wi-Fi drops, marks queue safely until online.
              </p>
            </div>
            <div className="px-3 py-1.5 rounded-2xl bg-[#111113] text-white font-mono text-[11px] font-bold shadow-hairline">
              &lt; 1s Check-In
            </div>
          </div>

          {/* Animated Flow Nodes */}
          <div
            ref={beamContainerRef}
            className="relative rounded-2xl bg-white/80 border border-[#E5CFA0]/70 px-4 py-6 sm:px-6 sm:py-7 overflow-hidden"
          >
            <div className="relative z-10 flex items-center justify-between gap-2">
              <div className="flex flex-col gap-5">
                <div
                  ref={kioskRef}
                  className="flex items-center gap-2 px-3 py-2 rounded-xl bg-white border border-[#E6DEC8] shadow-hairline"
                >
                  <span className="w-7 h-7 rounded-lg bg-[#F3D66B] text-[#2B2305] flex items-center justify-center shrink-0">
                    <ScanFace className="w-4 h-4" />
                  </span>
                  <div className="hidden sm:block">
                    <div className="text-[11px] font-bold text-[#141416] leading-tight">Room Camera</div>
                    <div className="text-[9.5px] font-mono text-[#6E685F]">No photos kept</div>
                  </div>
                </div>

                <div
                  ref={walRef}
                  className="flex items-center gap-2 px-3 py-2 rounded-xl bg-white border border-[#EAE2D3] shadow-hairline"
                >
                  <span className="w-7 h-7 rounded-lg bg-[#F2ECE0] text-[#141416] flex items-center justify-center shrink-0">
                    <HardDrive className="w-4 h-4" />
                  </span>
                  <div className="hidden sm:block">
                    <div className="text-[11px] font-bold text-[#141416] leading-tight">Local Backup</div>
                    <div className="text-[9.5px] font-mono text-[#6E685F]">Offline Queue</div>
                  </div>
                </div>
              </div>

              <div
                ref={mcpHubRef}
                className="flex flex-col items-center gap-1.5 px-4 py-3 rounded-2xl bg-[#141416] text-white shadow-lg border border-white/15"
              >
                <Cpu className="w-5 h-5 text-[#F3D66B]" />
                <span className="text-[11px] font-mono font-bold tracking-tight">Safety Check</span>
                <span className="text-[9px] font-mono text-white/60">Verified Sync</span>
              </div>

              <div
                ref={cloudRef}
                className="flex items-center gap-2 px-3 py-2.5 rounded-xl bg-white border border-[#EAE2D3] shadow-hairline"
              >
                <span className="w-7 h-7 rounded-lg bg-[#C3D28E]/45 text-[#212B10] flex items-center justify-center shrink-0">
                  <Database className="w-4 h-4" />
                </span>
                <div className="hidden sm:block">
                  <div className="text-[11px] font-bold text-[#111113] leading-tight">Live Portal</div>
                  <div className="text-[9.5px] font-mono text-[#736E65]">Student &amp; Staff</div>
                </div>
              </div>
            </div>

            <AnimatedBeam
              containerRef={beamContainerRef}
              fromRef={kioskRef}
              toRef={mcpHubRef}
              curvature={-28}
              gradientStartColor="#D99B00"
              gradientStopColor="#111113"
            />
            <AnimatedBeam
              containerRef={beamContainerRef}
              fromRef={walRef}
              toRef={mcpHubRef}
              curvature={28}
              gradientStartColor="#3B5F86"
              gradientStopColor="#111113"
            />
            <AnimatedBeam
              containerRef={beamContainerRef}
              fromRef={mcpHubRef}
              toRef={cloudRef}
              curvature={0}
              gradientStartColor="#5F733C"
              gradientStopColor="#10B981"
            />
          </div>
        </motion.div>

        {/* Card 2 (5 cols): Recharts Semester Attendance Pulse + SlidingNumber */}
        <motion.div
          whileHover={{ y: -2 }}
          transition={ISLAND_SPRING}
          className="lg:col-span-5 bento-satin-shell bento-tint-sage rounded-[28px] p-6 sm:p-7 flex flex-col justify-between gap-4"
        >
          <div className="flex items-start justify-between gap-2">
            <div>
              <span className="inline-flex items-center text-[10px] font-mono uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-[#1E2810]/10 text-[#1E2810] font-bold">
                Cohort Pulse
              </span>
              <div className="flex items-baseline gap-2.5 mt-2">
                <SlidingNumber
                  value={overallPct}
                  decimals={1}
                  suffix="%"
                  className="text-3xl sm:text-4xl font-black tracking-tight text-[#1E2810]"
                />
                <span className="text-xs font-mono font-semibold text-[#4E612E]">
                  across {verifiedSessions} sessions
                </span>
              </div>
            </div>
            <span className="px-2.5 py-1 rounded-full bg-[#1E2810] text-white text-[10px] font-mono font-bold tabular-metrics whitespace-nowrap">
              {compliantCount}/{cohortCount} &ge;85%
            </span>
          </div>

          <div className="h-[156px] w-full min-w-0 rounded-2xl bg-white/80 border border-[#C7D7A9]/70 px-2 pt-3 pb-1">
            {chartMounted ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trendSeries} margin={{ top: 8, right: 12, left: 12, bottom: 0 }}>
                  <defs>
                    <linearGradient id="sagePulseFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#5F733C" stopOpacity={0.34} />
                      <stop offset="95%" stopColor="#5F733C" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <XAxis
                    dataKey="month"
                    tick={{ fill: "#6B7259", fontSize: 10, fontFamily: "monospace" }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis hide domain={[82, 95]} />
                  <Tooltip
                    formatter={(val) => [`${Number(val ?? 0).toFixed(1)}%`, "Cohort Rate"]}
                    contentStyle={{
                      backgroundColor: "#111113",
                      border: "1px solid rgba(255,255,255,0.12)",
                      borderRadius: "12px",
                      color: "#FFFFFF",
                      fontSize: "11px",
                    }}
                  />
                  <ReferenceLine
                    y={85}
                    stroke="#A16207"
                    strokeDasharray="4 4"
                    label={{
                      value: "85% Gate",
                      position: "insideTopLeft",
                      fill: "#854D0E",
                      fontSize: 9,
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="rate"
                    stroke="#3F5222"
                    strokeWidth={2.5}
                    dot={{ r: 3, fill: "#3F5222", stroke: "#FFFFFF", strokeWidth: 1.5 }}
                    fill="url(#sagePulseFill)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full w-full flex items-center justify-center text-xs font-mono text-[#5F733C]">
                Loading semester curve...
              </div>
            )}
          </div>
        </motion.div>

        {/* Card 3 (5 cols): Interactive Faculty Assistant Showcase */}
        <motion.div
          whileHover={{ y: -2 }}
          transition={ISLAND_SPRING}
          className="lg:col-span-5 bento-satin-shell bento-tint-sky rounded-[28px] p-6 sm:p-7 flex flex-col justify-between gap-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-[#122336]/10 text-[#122336] font-bold shrink-0">
              <Sparkles className="w-3 h-3" />
              Faculty Assistant
            </span>
            <div className="inline-flex rounded-full bg-white/80 border border-[#C6D6E8] p-0.5 shrink-0">
              {HERMES_SCENARIOS.map((sc, idx) => (
                <button
                  key={sc.id}
                  type="button"
                  onClick={() => setHermesScenarioIdx(idx)}
                  className={`px-2.5 py-1 rounded-full text-[10px] font-semibold transition-colors cursor-pointer whitespace-nowrap ${
                    idx === hermesScenarioIdx
                      ? "bg-[#111113] text-white"
                      : "text-[#3B5F86] hover:text-[#122336]"
                  }`}
                >
                  {sc.label}
                </button>
              ))}
            </div>
          </div>

          <AnimatePresence mode="wait">
            <motion.div
              key={scenario.id}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={ISLAND_SPRING}
              className="rounded-2xl bg-white/85 border border-[#C6D6E8]/80 p-4 space-y-3"
            >
              <div className="text-[11px] font-mono bg-[#111113] text-[#FCE77A] px-3 py-2 rounded-xl">
                &ldquo;{scenario.prompt}&rdquo;
              </div>
              <div className="flex flex-wrap gap-1.5">
                {scenario.tools.map((tool) => (
                  <span
                    key={tool}
                    className="px-2 py-0.5 rounded-full bg-[#EFF5FB] border border-[#C6D6E8] text-[10px] font-mono text-[#122336]"
                  >
                    {tool}
                  </span>
                ))}
              </div>
              <div className="flex items-center justify-between gap-2 pt-1 border-t border-[#E4EDF6] text-[11px]">
                <span className="font-medium text-[#122336] truncate">{scenario.summary}</span>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#FCE77A] text-[#2E2502] font-mono text-[10px] font-bold shrink-0">
                  <FileText className="w-3 h-3" />
                  {scenario.artifact}
                </span>
              </div>
            </motion.div>
          </AnimatePresence>

          <div className="flex items-center justify-between text-[11px] font-medium text-[#2A425D]">
            <span className="inline-flex items-center gap-1.5">
              <Mail className="w-3.5 h-3.5" />
              Matches leave emails &amp; prepares reports for faculty approval
            </span>
          </div>
        </motion.div>

        {/* Card 4 (7 cols): Conflict Safeguard */}
        <motion.div
          whileHover={{ y: -2 }}
          transition={ISLAND_SPRING}
          className="lg:col-span-7 bento-satin-shell bento-tint-rose rounded-[28px] p-6 sm:p-7 flex flex-col justify-between gap-5"
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <span className="inline-flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-[#3B1724]/10 text-[#3B1724] font-bold">
                Safe Record Protection
              </span>
              <h3 className="font-display text-lg sm:text-xl font-bold tracking-tight text-[#2B0E18] mt-2">
                No Accidental Attendance Overwrites
              </h3>
            </div>

            <div className="inline-flex rounded-full bg-white/85 border border-[#EAB8C7] p-0.5">
              <button
                type="button"
                onClick={() => setConflictSimulated(false)}
                className={`px-3 py-1 rounded-full text-[10.5px] font-semibold transition-colors cursor-pointer ${
                  !conflictSimulated ? "bg-[#111113] text-white" : "text-[#6E3648]"
                }`}
              >
                Normal Sync
              </button>
              <button
                type="button"
                onClick={() => setConflictSimulated(true)}
                className={`px-3 py-1 rounded-full text-[10.5px] font-semibold transition-colors cursor-pointer ${
                  conflictSimulated ? "bg-[#111113] text-white" : "text-[#6E3648]"
                }`}
              >
                Conflict Held
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="rounded-2xl bg-white/90 border border-[#EAB8C7]/80 p-3.5 space-y-1.5">
              <div className="flex items-center justify-between text-[10px] font-mono uppercase text-[#6E3648]">
                <span>Teacher&apos;s Saved Mark</span>
                <CheckCircle2 className="w-3.5 h-3.5 text-[#5F733C]" />
              </div>
              <div className="text-sm font-bold text-[#111113]">Class Attendance List</div>
              <div className="text-[11px] font-mono text-[#5F733C] font-semibold">
                Protected &bull; Never silently replaced
              </div>
            </div>

            <div className="rounded-2xl bg-white/90 border border-[#EAB8C7]/80 p-3.5 space-y-1.5">
              <div className="flex items-center justify-between text-[10px] font-mono uppercase text-[#6E3648]">
                <span>Delayed Door Scan</span>
                {conflictSimulated ? (
                  <AlertTriangle className="w-3.5 h-3.5 text-[#BE123C]" />
                ) : (
                  <CheckCircle2 className="w-3.5 h-3.5 text-[#5F733C]" />
                )}
              </div>
              <div className="text-sm font-bold text-[#111113]">
                {conflictSimulated ? "Held for Faculty Approval" : "Verified & Saved"}
              </div>
              <div className="text-[11px] font-mono text-[#6E3648]">
                {conflictSimulated
                  ? `${conflictsCount} conflicting marks set aside safely`
                  : "Updated cleanly with full history"}
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </section>
  );
}

export function VtuSimulatorStudio() {
  const [attendedClasses, setAttendedClasses] = useState<number>(38);
  const [totalClasses, setTotalClasses] = useState<number>(45);
  const [gaugeMounted, setGaugeMounted] = useState(false);

  useEffect(() => {
    setGaugeMounted(true);
  }, []);

  const currentPercentage = totalClasses > 0 ? (attendedClasses / totalClasses) * 100 : 0;
  const neededClasses = Math.max(0, Math.ceil((0.85 * totalClasses - attendedClasses) / 0.15));

  const bandTone: "emerald" | "amber" | "rose" =
    currentPercentage >= 85 ? "emerald" : currentPercentage >= 75 ? "amber" : "rose";

  const statusMeta =
    bandTone === "emerald"
      ? { label: "Eligible (85%+)", badge: "bg-[#B0C58A] text-[#1E2810]", fill: "#B0C58A", text: "text-[#B0C58A]" }
      : bandTone === "amber"
      ? { label: "Borderline (75-84.9%)", badge: "bg-[#FCE77A] text-[#2E2502]", fill: "#FCE77A", text: "text-[#FCE77A]" }
      : { label: "Shortage (<75%)", badge: "bg-[#FFCCD8] text-[#3B1724]", fill: "#FFCCD8", text: "text-[#FFCCD8]" };

  const radialData = [{ name: "Rate", value: Math.min(100, Number(currentPercentage.toFixed(1))), fill: statusMeta.fill }];

  return (
    <section
      id="calculator"
      className="bento-satin-shell rounded-[32px] p-6 sm:p-10 scroll-mt-24"
    >
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
        {/* Left Controls */}
        <div className="lg:col-span-6 space-y-5">
          <div>
            <span className="text-[11px] font-mono uppercase tracking-[0.16em] text-[#736E65] font-semibold">
              85% Attendance Checker
            </span>
            <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-[-0.025em] text-[#111113] mt-1">
              Check your{" "}
              <span className="font-serif italic font-normal text-[#4B4439]">85% target</span>{" "}
              live
            </h2>
          </div>

          <div className="flex flex-wrap gap-2">
            {[
              { label: "Clear (41/45)", t: 45, p: 41 },
              { label: "Borderline (36/45)", t: 45, p: 36 },
              { label: "Shortage (30/45)", t: 45, p: 30 },
            ].map((preset) => (
              <button
                key={preset.label}
                type="button"
                onClick={() => {
                  setTotalClasses(preset.t);
                  setAttendedClasses(preset.p);
                }}
                className="px-3 py-1.5 rounded-full text-[11px] font-semibold bg-[#FAF5EC] hover:bg-[#F2EADF] border border-[#E5DCCD] text-[#111113] transition-colors cursor-pointer"
              >
                {preset.label}
              </button>
            ))}
          </div>

          <div className="space-y-4 pt-1">
            <div>
              <div className="flex justify-between text-xs font-semibold text-[#111113] mb-1">
                <span>Classes Conducted</span>
                <SlidingNumber value={totalClasses} className="font-bold text-sm" />
              </div>
              <VtuSlider
                aria-label="Total Lectures Conducted"
                min={20}
                max={80}
                step={1}
                value={[totalClasses]}
                onValueChange={([newTot]) => {
                  setTotalClasses(newTot);
                  if (attendedClasses > newTot) setAttendedClasses(newTot);
                }}
                tone="obsidian"
              />
            </div>

            <div>
              <div className="flex justify-between text-xs font-semibold text-[#111113] mb-1">
                <span>Classes Attended</span>
                <SlidingNumber value={attendedClasses} className="font-bold text-sm" />
              </div>
              <VtuSlider
                aria-label="Classes Attended"
                min={10}
                max={totalClasses}
                step={1}
                value={[attendedClasses]}
                onValueChange={([newAtt]) => setAttendedClasses(newAtt)}
                tone={bandTone}
              />
            </div>
          </div>
        </div>

        {/* Right Obsidian Result Stage with Recharts Gauge + BorderBeam */}
        <div className="lg:col-span-6 relative dynamic-island !rounded-[28px] p-6 sm:p-7 overflow-hidden">
          <BorderBeam duration={11} borderWidth={1.75} radius={27} />
          <div className="relative z-10 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-white/10 pb-3">
              <span className="text-[10.5px] font-mono uppercase tracking-wider text-white/60 whitespace-nowrap">
                Your Result
              </span>
              <span className={`px-3 py-1 rounded-full text-xs font-bold whitespace-nowrap ${statusMeta.badge}`}>
                {statusMeta.label}
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-12 gap-4 items-center">
              <div className="sm:col-span-5 h-[144px] flex items-center justify-center relative">
                {gaugeMounted ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <RadialBarChart
                      innerRadius="72%"
                      outerRadius="100%"
                      data={radialData}
                      startAngle={210}
                      endAngle={-30}
                    >
                      <PolarAngleAxis type="number" domain={[0, 100]} angleAxisId={0} tick={false} />
                      <RadialBar
                        background={{ fill: "rgba(255,255,255,0.08)" }}
                        dataKey="value"
                        cornerRadius={12}
                      />
                    </RadialBarChart>
                  </ResponsiveContainer>
                ) : null}
                <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                  <SlidingNumber
                    value={currentPercentage}
                    decimals={1}
                    suffix="%"
                    className={`text-2xl font-black ${statusMeta.text}`}
                  />
                  <span className="text-[9.5px] font-mono text-white/50 uppercase">Target 85%</span>
                </div>
              </div>

              <div className="sm:col-span-7 space-y-3">
                <div className="rounded-2xl bg-white/[0.06] border border-white/10 p-3.5">
                  <div className="text-[10px] font-mono text-white/55 uppercase">
                    Classes Needed In A Row
                  </div>
                  <div className="flex items-baseline gap-2 mt-1">
                    <SlidingNumber
                      value={neededClasses}
                      prefix={neededClasses > 0 ? "+" : ""}
                      className="text-3xl font-black text-white"
                    />
                    <span className="text-xs text-white/65 font-medium">
                      {neededClasses === 1 ? "class" : "classes"}
                    </span>
                  </div>
                </div>

                <p className="text-[11px] font-mono text-white/70 leading-relaxed">
                  {neededClasses > 0
                    ? `Attend the next ${neededClasses} ${neededClasses === 1 ? "class" : "classes"} without missing to reach 85%.`
                    : "You clear the 85% VTU mark safely."}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

interface RoleCommandDockProps {
  role: UserRole | null;
  cohortCount: number;
  slotCount: number;
}

export function RoleCommandDock({ role, cohortCount, slotCount }: RoleCommandDockProps) {
  const [selectedRoleKey, setSelectedRoleKey] = useState<"FACULTY" | "STUDENT" | "ADMIN">("FACULTY");

  const roles = {
    FACULTY: {
      id: "FACULTY" as const,
      tab: "Faculty",
      title: "Faculty Workspace",
      eyebrow: "For Teachers",
      summary: "View live class lists, review student requests, and ask the assistant to pull attendance reports.",
      chips: ["Class Lists", "Leave & Dispute Review", "Teaching Assistant"],
      icon: BookOpen,
      accentBg: "bg-[#F3D66B] text-[#2B2305]",
      tintClass: "bento-tint-yellow",
      href: role === "FACULTY" || role === "HOD" || role === "DEAN" ? "/faculty" : "/login?redirect=%2Ffaculty",
      cta: role === "FACULTY" || role === "HOD" || role === "DEAN" ? "Open Faculty Portal" : "Faculty Sign-In",
    },
    STUDENT: {
      id: "STUDENT" as const,
      tab: "Student",
      title: "Student Attendance Portal",
      eyebrow: "For Students",
      summary: "See subject percentages, how many classes you can miss, and send correction requests in seconds.",
      chips: ["Subject Percentages", "85% Safe Buffer", "Correction Requests"],
      icon: GraduationCap,
      accentBg: "bg-[#A7C7EA] text-[#13263A]",
      tintClass: "bento-tint-sky",
      href: role === "STUDENT" ? "/student" : "/login?redirect=%2Fstudent",
      cta: role === "STUDENT" ? "Open Student Portal" : "Student Sign-In",
    },
    ADMIN: {
      id: "ADMIN" as const,
      tab: "Admin",
      title: "Registrar & Admin Desk",
      eyebrow: "For Department Admin",
      summary: `Manage ${cohortCount} students, ${slotCount} weekly class slots, and attendance audit history.`,
      chips: [`${cohortCount} Students`, `${slotCount} Class Slots`, "Audit History"],
      icon: ShieldCheck,
      accentBg: "bg-[#F4B8DA] text-[#3E172E]",
      tintClass: "bento-tint-rose",
      href: role === "ADMIN" || role === "SYSTEM" ? "/admin" : "/admin/login?redirect=%2Fadmin",
      cta: role === "ADMIN" || role === "SYSTEM" ? "Open Admin Portal" : "Admin Sign-In",
    },
  };

  const active = roles[selectedRoleKey];
  const Icon = active.icon;

  return (
    <section className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <span className="text-[11px] font-mono uppercase tracking-[0.16em] text-[#736E65] font-semibold">
            Role-Based Access
          </span>
          <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-[-0.025em] text-[#111113] mt-1">
            One platform,{" "}
            <span className="font-serif italic font-normal text-[#4B4439]">
              three dedicated portals
            </span>
          </h2>
        </div>

        {/* Motion Primitives Dock-inspired Segmented Switcher */}
        <div className="inline-flex items-center p-1 rounded-full bg-[#111113] text-white shadow-md w-fit">
          {(["FACULTY", "STUDENT", "ADMIN"] as const).map((k) => {
            const isSelected = k === selectedRoleKey;
            const ItemIcon = roles[k].icon;
            return (
              <button
                key={k}
                type="button"
                onClick={() => setSelectedRoleKey(k)}
                className={`relative flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-semibold transition-colors cursor-pointer ${
                  isSelected ? "text-[#111113]" : "text-white/75 hover:text-white"
                }`}
              >
                {isSelected && (
                  <motion.span
                    layoutId="role-dock-pill"
                    transition={ISLAND_SPRING}
                    className="absolute inset-0 rounded-full bg-white shadow-sm"
                  />
                )}
                <ItemIcon className="w-3.5 h-3.5 relative z-10" />
                <span className="relative z-10">{roles[k].tab}</span>
              </button>
            );
          })}
        </div>
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={active.id}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -8 }}
          transition={ISLAND_SPRING}
          className={`bento-satin-shell ${active.tintClass} rounded-[28px] p-6 sm:p-8 flex flex-col lg:flex-row lg:items-center justify-between gap-6`}
        >
          <div className="flex items-start gap-4 max-w-2xl">
            <div className={`w-12 h-12 rounded-2xl flex items-center justify-center shrink-0 shadow-sm ${active.accentBg}`}>
              <Icon className="w-6 h-6" />
            </div>
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-[10px] font-mono uppercase tracking-wider text-[#736E65] font-bold">
                <Lock className="w-3 h-3" />
                <span>{active.eyebrow}</span>
              </div>
              <h3 className="font-display text-xl sm:text-2xl font-bold tracking-tight text-[#111113]">
                {active.title}
              </h3>
              <p className="text-xs sm:text-sm text-[#4B463F] font-medium">{active.summary}</p>
              <div className="flex flex-wrap gap-2 pt-1">
                {active.chips.map((chip) => (
                  <span
                    key={chip}
                    className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-white/85 border border-[#E6DEC8] text-[#111113]"
                  >
                    {chip}
                  </span>
                ))}
              </div>
            </div>
          </div>

          <Link
            href={active.href}
            className="dynamic-island-pill inline-flex items-center justify-center gap-2.5 px-6 py-3.5 text-xs font-bold shrink-0 cursor-pointer"
          >
            <span>{active.cta}</span>
            <ArrowRight className="w-4 h-4 text-[#FCE77A]" />
          </Link>
        </motion.div>
      </AnimatePresence>
    </section>
  );
}
