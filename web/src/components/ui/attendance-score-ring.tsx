"use client";

import React from "react";

interface AttendanceScoreRingProps {
  percentage: number | null;
  attended: number;
  conducted: number;
  isCompliant: boolean | null;
  target?: number;
}

const SEGMENTS = [
  { color: "#F3D66B", rotate: -86 },  // Top-right butter yellow
  { color: "#C3D28E", rotate: 4 },    // Bottom-right sage green
  { color: "#F4B8DA", rotate: 94 },   // Bottom-left blossom pink
  { color: "#A7C7EA", rotate: 184 },  // Top-left sky blue
] as const;

/**
 * Intelly-inspired segmented pastel attendance ring gauge.
 * Visually summarizes overall attendance ratio cleanly above the fold on mobile and desktop.
 */
export function AttendanceScoreRing({
  percentage,
  attended,
  conducted,
  isCompliant,
  target = 85,
}: AttendanceScoreRingProps) {
  const size = 216;
  const strokeWidth = 22;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  // 4 segments around 360deg with clean gaps between pastel arcs
  const segmentSpan = circumference / 4;
  const gap = 22;
  const maxArc = segmentSpan - gap;

  const pct = percentage !== null ? Math.max(0, Math.min(100, percentage)) : 0;
  // Distribute percentage smoothly across the 4 Intelly pastel arcs
  const filledTotalArc = (pct / 100) * (maxArc * 4);

  const badgeTone =
    isCompliant === null
      ? "bg-[#F2ECE0] text-[#524C44]"
      : isCompliant
      ? "bg-[#EFF7EB] text-[#224A16] border border-[#D5EBCB]"
      : pct >= 75
      ? "bg-[#FEF8E8] text-[#694E0B] border border-[#F6E7B0]"
      : "bg-[#FDF0F4] text-[#7A1F45] border border-[#F8D0DE]";

  const statusText =
    isCompliant === null
      ? "Not Started"
      : isCompliant
      ? `Above ${target}% VTU Target`
      : pct >= 75
      ? "Condonation Range"
      : "Below 75% Requirement";

  return (
    <div className="flex flex-col items-center justify-center select-none">
      <div className="relative w-[200px] h-[200px] sm:w-[216px] sm:h-[216px] flex items-center justify-center">
        <svg
          viewBox={`0 0 ${size} ${size}`}
          className="w-full h-full overflow-visible"
          role="img"
          aria-label={
            percentage !== null
              ? `Overall attendance ${percentage} percent (${attended} of ${conducted} classes)`
              : "No conducted classes yet"
          }
        >
          {/* Base soft tracks for each of the 4 pastel arcs */}
          {SEGMENTS.map((seg, idx) => (
            <circle
              key={`track-${idx}`}
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke="#EFEAE0"
              strokeWidth={strokeWidth}
              strokeDasharray={`${maxArc} ${circumference}`}
              strokeLinecap="round"
              transform={`rotate(${seg.rotate} ${size / 2} ${size / 2})`}
            />
          ))}

          {/* Active pastel filled arcs */}
          {percentage !== null &&
            SEGMENTS.map((seg, idx) => {
              const segStart = idx * maxArc;
              const segFill = Math.max(0, Math.min(maxArc, filledTotalArc - segStart));
              if (segFill <= 0.5) return null;
              return (
                <circle
                  key={`fill-${idx}`}
                  cx={size / 2}
                  cy={size / 2}
                  r={radius}
                  fill="none"
                  stroke={seg.color}
                  strokeWidth={strokeWidth}
                  strokeDasharray={`${segFill} ${circumference}`}
                  strokeLinecap="round"
                  transform={`rotate(${seg.rotate} ${size / 2} ${size / 2})`}
                  className="transition-all duration-700 ease-out"
                />
              );
            })}
        </svg>

        {/* Center Intelly Typography */}
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center px-6">
          <span className="text-[11px] font-medium text-[#736E65]">Attendance</span>
          <div className="text-[40px] sm:text-[44px] font-bold tracking-[-0.04em] text-[#141416] leading-none my-0.5 tabular-metrics">
            {percentage !== null ? `${percentage}%` : "N/A"}
          </div>
          <span className="text-[11px] font-medium text-[#6E685F] tabular-metrics">
            {conducted > 0 ? `${attended} of ${conducted} classes` : "No classes yet"}
          </span>
        </div>
      </div>

      <span className={`mt-2 px-3 py-1 rounded-full text-[11px] font-bold ${badgeTone}`}>
        {statusText}
      </span>
    </div>
  );
}
