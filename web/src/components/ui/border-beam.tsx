"use client";

import React, { useId } from "react";
import { motion } from "framer-motion";
import { cn } from "@/lib/utils";

interface BorderBeamProps {
  className?: string;
  duration?: number;
  borderWidth?: number;
  radius?: number;
  colorFrom?: string;
  colorMid?: string;
  colorTo?: string;
}

/**
 * Pure SVG perimeter border beam (`fill="none"`).
 * Guarantees zero interior gradient bleed across rounded dark cards in all browsers.
 */
export function BorderBeam({
  className,
  duration = 9,
  borderWidth = 1.75,
  radius = 30,
  colorFrom = "#FCE77A",
  colorMid = "#B0C58A",
  colorTo = "#A2BDDB",
}: BorderBeamProps) {
  const gradId = useId();

  return (
    <svg
      aria-hidden="true"
      className={cn("pointer-events-none absolute inset-0 h-full w-full z-20", className)}
      xmlns="http://www.w3.org/2000/svg"
    >
      <defs>
        <linearGradient id={gradId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor={colorFrom} stopOpacity="0" />
          <stop offset="35%" stopColor={colorFrom} stopOpacity="0.95" />
          <stop offset="70%" stopColor={colorMid} stopOpacity="0.95" />
          <stop offset="100%" stopColor={colorTo} stopOpacity="0.85" />
        </linearGradient>
      </defs>
      <motion.rect
        x={borderWidth / 2}
        y={borderWidth / 2}
        width={`calc(100% - ${borderWidth}px)`}
        height={`calc(100% - ${borderWidth}px)`}
        rx={radius}
        ry={radius}
        fill="none"
        stroke={`url(#${gradId})`}
        strokeWidth={borderWidth}
        strokeLinecap="round"
        pathLength={100}
        strokeDasharray="24 76"
        initial={{ strokeDashoffset: 0 }}
        animate={{ strokeDashoffset: -100 }}
        transition={{ duration, ease: "linear", repeat: Infinity }}
      />
    </svg>
  );
}
