"use client";

import React from "react";
import { motion } from "framer-motion";
import { cn } from "@/lib/utils";

const DIGITS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9];

function DigitColumn({ digit }: { digit: number }) {
  return (
    <span className="relative inline-block h-[1.1em] w-[0.62em] overflow-hidden align-top">
      <motion.span
        animate={{ y: `-${digit * 10}%` }}
        transition={{ type: "spring", stiffness: 320, damping: 30, mass: 0.7 }}
        className="flex flex-col leading-[1.1em]"
      >
        {DIGITS.map((d) => (
          <span key={d} className="block h-[1.1em] leading-[1.1em] text-center">
            {d}
          </span>
        ))}
      </motion.span>
    </span>
  );
}

interface SlidingNumberProps {
  value: number;
  decimals?: number;
  prefix?: string;
  suffix?: string;
  className?: string;
}

/**
 * Vertically rolling numeric ticker with fixed tabular-nums spacing
 * inspired by Motion Primitives / 21st.dev SlidingNumber.
 */
export function SlidingNumber({
  value,
  decimals = 0,
  prefix = "",
  suffix = "",
  className,
}: SlidingNumberProps) {
  const safeVal = Number.isFinite(value) ? value : 0;
  const formatted = safeVal.toFixed(decimals);
  const chars = formatted.split("");

  return (
    <span
      className={cn(
        "inline-flex items-baseline font-mono tabular-metrics leading-[1.1em]",
        className
      )}
    >
      {prefix && <span>{prefix}</span>}
      {chars.map((char, idx) => {
        if (char >= "0" && char <= "9") {
          return <DigitColumn key={`${idx}-digit`} digit={Number(char)} />;
        }
        return (
          <span key={`${idx}-${char}`} className="inline-block leading-[1.1em]">
            {char}
          </span>
        );
      })}
      {suffix && <span>{suffix}</span>}
    </span>
  );
}
