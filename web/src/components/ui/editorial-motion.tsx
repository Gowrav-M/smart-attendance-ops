"use client";

import React, { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  CheckCircle2,
  Clock,
  Sparkles,
  FileText,
  CalendarDays,
  Send,
} from "lucide-react";

export const EDITORIAL_SPRING = {
  type: "spring" as const,
  stiffness: 120,
  damping: 20,
  mass: 0.9,
};

export function EditorialReveal({
  children,
  delay = 0,
  className = "",
}: {
  children: React.ReactNode;
  delay?: number;
  className?: string;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 18 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.18 }}
      transition={{ ...EDITORIAL_SPRING, delay }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

/**
 * Isolated perpetual gentle float frame (GPU transform-only, memoized to prevent parent re-renders).
 */
export const GentleFloatFrame = React.memo(function GentleFloatFrame({
  children,
  className = "",
  amplitude = 5,
  duration = 5.4,
}: {
  children: React.ReactNode;
  className?: string;
  amplitude?: number;
  duration?: number;
}) {
  return (
    <motion.div
      animate={{ y: [-amplitude, amplitude, -amplitude] }}
      transition={{ duration, repeat: Infinity, ease: "easeInOut" }}
      whileHover={{ scale: 1.015, transition: EDITORIAL_SPRING }}
      className={className}
    >
      {children}
    </motion.div>
  );
});

/**
 * Preview Card 1: Animated Student Segmented Attendance Ring.
 */
export const AnimatedScorePreviewCard = React.memo(function AnimatedScorePreviewCard() {
  const [pct, setPct] = useState(92);

  useEffect(() => {
    const sequence = [92, 95, 89, 94];
    let idx = 0;
    const id = setInterval(() => {
      idx = (idx + 1) % sequence.length;
      setPct(sequence[idx]);
    }, 3200);
    return () => clearInterval(id);
  }, []);

  const radius = 36;
  const circ = 2 * Math.PI * radius;
  const segSpan = circ / 4;
  const gap = 8;
  const maxArc = segSpan - gap;
  const totalFill = (pct / 100) * (maxArc * 4);

  const arcs = [
    { color: "#F3D66B", rotate: -86 },
    { color: "#C3D28E", rotate: 4 },
    { color: "#F4B8DA", rotate: 94 },
    { color: "#A7C7EA", rotate: 184 },
  ];

  return (
    <div className="rounded-[24px] bg-white border border-[#EAE2D3] p-5 shadow-[0_14px_34px_-14px_rgba(20,20,22,0.08)] flex items-center justify-between gap-4">
      <div className="relative w-24 h-24 shrink-0 flex items-center justify-center">
        <svg viewBox="0 0 92 92" className="w-full h-full overflow-visible" aria-hidden="true">
          {arcs.map((seg, i) => (
            <circle
              key={`t-${i}`}
              cx={46}
              cy={46}
              r={radius}
              fill="none"
              stroke="#EFEAE0"
              strokeWidth={10}
              strokeDasharray={`${maxArc} ${circ}`}
              strokeLinecap="round"
              transform={`rotate(${seg.rotate} 46 46)`}
            />
          ))}
          {arcs.map((seg, i) => {
            const fill = Math.max(0, Math.min(maxArc, totalFill - i * maxArc));
            if (fill <= 0.5) return null;
            return (
              <circle
                key={`f-${i}`}
                cx={46}
                cy={46}
                r={radius}
                fill="none"
                stroke={seg.color}
                strokeWidth={10}
                strokeDasharray={`${fill} ${circ}`}
                strokeLinecap="round"
                transform={`rotate(${seg.rotate} 46 46)`}
                className="transition-all duration-700 ease-out"
              />
            );
          })}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-lg font-bold text-[#141416] tabular-metrics">{pct}%</span>
        </div>
      </div>

      <div className="min-w-0 space-y-2 flex-1">
        <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#EFF7EB] text-[#224A16] text-[10px] font-bold">
          <CheckCircle2 className="w-3 h-3" />
          <span>Above 85% Target</span>
        </div>
        <div className="text-sm font-bold text-[#141416] leading-snug">
          Clear across 8 semester subjects
        </div>
        <div className="text-xs text-[#6E685F]">
          Safe buffer updated automatically after every lecture
        </div>
      </div>
    </div>
  );
});

const MINI_DAYS = [
  {
    key: "Mon",
    classes: [
      { time: "08:30", title: "Research Methodology", room: "Room 502", status: "Present" },
      { time: "09:30", title: "Software Engineering", room: "Room 502", status: "Present" },
    ],
  },
  {
    key: "Tue",
    classes: [
      { time: "09:30", title: "Computer Networks", room: "Room 502", status: "Present" },
      { time: "11:00", title: "Theory of Computation", room: "Room 502", status: "Next" },
    ],
  },
  {
    key: "Wed",
    classes: [
      { time: "10:15", title: "Unix Programming", room: "Room 502", status: "Present" },
      { time: "14:00", title: "Data Visualization Lab", room: "Lab B", status: "Upcoming" },
    ],
  },
] as const;

/**
 * Preview Card 2: Interactive Compact Day Timetable Switcher.
 */
export const AnimatedTimetableCard = React.memo(function AnimatedTimetableCard() {
  const [dayIdx, setDayIdx] = useState(0);
  const current = MINI_DAYS[dayIdx];

  return (
    <div className="rounded-[24px] bg-white border border-[#EAE2D3] p-5 shadow-[0_14px_34px_-14px_rgba(20,20,22,0.08)] space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#141416]">
          <CalendarDays className="w-3.5 h-3.5 text-[#694E0B]" />
          Today&apos;s Classes
        </span>
        <div className="inline-flex items-center p-0.5 rounded-full bg-[#F7F3EB] border border-[#EAE2D3]">
          {MINI_DAYS.map((d, i) => (
            <button
              key={d.key}
              type="button"
              onClick={() => setDayIdx(i)}
              className={`relative px-2.5 py-1 rounded-full text-[10px] font-bold transition-colors cursor-pointer ${
                dayIdx === i ? "text-[#141416]" : "text-[#736E65] hover:text-[#141416]"
              }`}
            >
              {dayIdx === i && (
                <motion.span
                  layoutId="landing-day-chip"
                  transition={EDITORIAL_SPRING}
                  className="absolute inset-0 rounded-full bg-[#F3D66B] shadow-2xs"
                />
              )}
              <span className="relative z-10">{d.key}</span>
            </button>
          ))}
        </div>
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={current.key}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={EDITORIAL_SPRING}
          className="space-y-2"
        >
          {current.classes.map((c) => (
            <div
              key={c.title}
              className="flex items-center justify-between gap-2 rounded-2xl bg-[#FAF7F2] border border-[#EAE2D3] px-3 py-2.5 text-xs"
            >
              <div className="min-w-0">
                <div className="font-bold text-[#141416] truncate">{c.title}</div>
                <div className="text-[11px] text-[#736E65] flex items-center gap-1.5 mt-0.5">
                  <Clock className="w-3 h-3" />
                  <span>{c.time}</span>
                  <span>&bull;</span>
                  <span>{c.room}</span>
                </div>
              </div>
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-bold shrink-0 ${
                  c.status === "Present"
                    ? "bg-[#EFF7EB] text-[#224A16]"
                    : "bg-[#FEF8E8] text-[#694E0B]"
                }`}
              >
                {c.status}
              </span>
            </div>
          ))}
        </motion.div>
      </AnimatePresence>
    </div>
  );
});

const LEAVE_STATES = [
  { label: "Submitted", note: "Medical certificate attached · Computer Networks", tone: "bg-[#FEF8E8] text-[#694E0B]" },
  { label: "Faculty Reviewing", note: "Prof. Sandhya R notified in portal & email", tone: "bg-[#EFF5FB] text-[#1C3E6B]" },
  { label: "Approved", note: "Attendance updated automatically to Excused", tone: "bg-[#EFF7EB] text-[#224A16]" },
] as const;

/**
 * Preview Card 3: Smooth Leave Request Lifecycle Card.
 */
export const AnimatedLeaveFlowCard = React.memo(function AnimatedLeaveFlowCard() {
  const [step, setStep] = useState(0);

  useEffect(() => {
    const id = setInterval(() => {
      setStep((prev) => (prev + 1) % LEAVE_STATES.length);
    }, 2800);
    return () => clearInterval(id);
  }, []);

  const current = LEAVE_STATES[step];

  return (
    <div className="rounded-[24px] bg-white border border-[#EAE2D3] p-5 shadow-[0_14px_34px_-14px_rgba(20,20,22,0.08)] space-y-3">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#141416]">
          <Send className="w-3.5 h-3.5 text-[#7A1F45]" />
          Medical &amp; Duty Leave
        </span>
        <span className="text-[10px] font-semibold text-[#736E65]">One-tap follow up</span>
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={current.label}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={EDITORIAL_SPRING}
          className="rounded-2xl bg-[#FAF7F2] border border-[#EAE2D3] p-3.5 space-y-1.5"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-[#141416]">Aarav Nair &bull; Sem 5A</span>
            <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold ${current.tone}`}>
              {current.label}
            </span>
          </div>
          <p className="text-xs text-[#6E685F]">{current.note}</p>
        </motion.div>
      </AnimatePresence>

      <div className="flex items-center gap-1.5 pt-0.5">
        {LEAVE_STATES.map((s, idx) => (
          <span
            key={s.label}
            className={`h-1.5 rounded-full transition-all duration-300 ${
              idx === step ? "w-6 bg-[#141416]" : "w-1.5 bg-[#DFD5C3]"
            }`}
          />
        ))}
      </div>
    </div>
  );
});

const ASSISTANT_PROMPTS = [
  {
    q: "Who needs help reaching 85% in Computer Networks?",
    a: "4 students are between 78% and 84%. PDF summary is ready to share.",
  },
  {
    q: "Did Ananya Sharma send a medical note for Tuesday?",
    a: "Yes, leave email matched and ready for your one-tap approval.",
  },
] as const;

/**
 * Preview Card 4: Clean Human Assistant Question & Answer Card.
 */
export const AnimatedAssistantPromptCard = React.memo(function AnimatedAssistantPromptCard() {
  const [idx, setIdx] = useState(0);

  useEffect(() => {
    const id = setInterval(() => {
      setIdx((p) => (p + 1) % ASSISTANT_PROMPTS.length);
    }, 3600);
    return () => clearInterval(id);
  }, []);

  const item = ASSISTANT_PROMPTS[idx];

  return (
    <div className="rounded-[24px] bg-white border border-[#EAE2D3] p-5 shadow-[0_14px_34px_-14px_rgba(20,20,22,0.08)] space-y-3">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#141416]">
          <Sparkles className="w-3.5 h-3.5 text-[#694E0B]" />
          Faculty Assistant
        </span>
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#FCE77A]/60 text-[10px] font-bold text-[#2E2502]">
          <FileText className="w-3 h-3" />
          PDF Ready
        </span>
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={item.q}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={EDITORIAL_SPRING}
          className="space-y-2"
        >
          <div className="rounded-2xl rounded-br-sm bg-[#141416] text-white px-3.5 py-2 text-xs font-medium ml-6">
            &ldquo;{item.q}&rdquo;
          </div>
          <div className="rounded-2xl rounded-bl-sm bg-[#FAF7F2] border border-[#EAE2D3] text-[#463F34] px-3.5 py-2 text-xs">
            {item.a}
          </div>
        </motion.div>
      </AnimatePresence>
    </div>
  );
});
