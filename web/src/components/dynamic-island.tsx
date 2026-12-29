"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import {
  GraduationCap,
  BookOpen,
  ShieldCheck,
  Calculator,
  Cpu,
  Wifi,
  WifiOff,
  Sparkles,
  ChevronDown,
} from "lucide-react";
import { UserProfile, UserRole } from "@/lib/types";

export const ISLAND_SPRING = {
  type: "spring" as const,
  stiffness: 420,
  damping: 32,
  mass: 0.82,
};

export interface DynamicIslandActivityDetail {
  label: string;
  detail?: string;
  tone?: "emerald" | "amber" | "rose" | "sky";
  durationMs?: number;
}

export function emitDynamicIslandActivity(detail: DynamicIslandActivityDetail) {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("dynamic-island-activity", { detail }));
  }
}

interface DynamicIslandNavProps {
  user: UserProfile | null;
  role: UserRole | null;
  isCloudConnected: boolean;
}

const PORTAL_BY_ROLE: Record<string, { name: string; href: string; badge: string }> = {
  STUDENT: { name: "Student Portal", href: "/student", badge: "Student" },
  FACULTY: { name: "Faculty Portal", href: "/faculty", badge: "Faculty" },
  HOD: { name: "Faculty Portal", href: "/faculty", badge: "Faculty" },
  DEAN: { name: "Faculty Portal", href: "/faculty", badge: "Faculty" },
  ADMIN: { name: "Admin Portal", href: "/admin", badge: "Registrar" },
  SYSTEM: { name: "Admin Portal", href: "/admin", badge: "System" },
};

function renderPortalIcon(href: string) {
  if (href === "/student") return <GraduationCap className="w-3.5 h-3.5" />;
  if (href === "/faculty") return <BookOpen className="w-3.5 h-3.5" />;
  return <ShieldCheck className="w-3.5 h-3.5" />;
}

const TONE_DOT: Record<string, string> = {
  emerald: "bg-[#10B981] shadow-[0_0_10px_rgba(16,185,129,0.85)]",
  amber: "bg-[#F59E0B] shadow-[0_0_10px_rgba(245,158,11,0.85)]",
  rose: "bg-[#F43F5E] shadow-[0_0_10px_rgba(244,63,94,0.85)]",
  sky: "bg-[#38BDF8] shadow-[0_0_10px_rgba(56,189,248,0.85)]",
};

export function DynamicIslandNav({ user, role, isCloudConnected }: DynamicIslandNavProps) {
  const pathname = usePathname();
  const [activity, setActivity] = useState<DynamicIslandActivityDetail | null>(null);
  const [isExpanded, setIsExpanded] = useState(false);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | null = null;
    const handler = (event: Event) => {
      const custom = event as CustomEvent<DynamicIslandActivityDetail>;
      if (!custom.detail?.label) return;
      setActivity(custom.detail);
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => setActivity(null), custom.detail.durationMs ?? 3800);
    };
    window.addEventListener("dynamic-island-activity", handler);
    return () => {
      window.removeEventListener("dynamic-island-activity", handler);
      if (timer) clearTimeout(timer);
    };
  }, []);

  const permittedPortal = role ? PORTAL_BY_ROLE[role] : null;
  const onPortalPage = permittedPortal ? (pathname || "").startsWith(permittedPortal.href) : false;

  return (
    <motion.div
      layout
      transition={ISLAND_SPRING}
      onMouseLeave={() => setIsExpanded(false)}
      className="relative hidden md:flex items-center"
    >
      <motion.div
        layout
        transition={ISLAND_SPRING}
        className="dynamic-island-pill flex items-center gap-1.5 px-2 py-1.5 min-h-[40px]"
      >
        {/* Live Telemetry / Activity State */}
        <AnimatePresence mode="wait" initial={false}>
          {activity ? (
            <motion.div
              key={`activity-${activity.label}`}
              initial={{ opacity: 0, scale: 0.94 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.94 }}
              transition={ISLAND_SPRING}
              className="flex items-center gap-2 px-3 py-1 text-xs font-medium text-white whitespace-nowrap"
            >
              <span className={`w-2 h-2 rounded-full ${TONE_DOT[activity.tone || "emerald"]}`} />
              <span className="font-semibold tracking-tight">{activity.label}</span>
              {activity.detail && (
                <span className="text-[11px] font-mono text-white/65 border-l border-white/15 pl-2">
                  {activity.detail}
                </span>
              )}
            </motion.div>
          ) : user && permittedPortal ? (
            <motion.div
              key={`auth-island-${permittedPortal.href}`}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="flex items-center gap-1.5"
            >
              <Link
                href={permittedPortal.href}
                className={`relative flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-semibold transition-colors ${
                  onPortalPage ? "text-[#111113]" : "text-white/85 hover:text-white"
                }`}
              >
                {onPortalPage && (
                  <motion.span
                    layoutId="island-active-pill"
                    transition={ISLAND_SPRING}
                    className="absolute inset-0 rounded-full bg-white shadow-sm"
                  />
                )}
                <span className="relative z-10 flex items-center gap-2">
                  {renderPortalIcon(permittedPortal.href)}
                  <span>{permittedPortal.name}</span>
                </span>
              </Link>

              <span className="h-4 w-px bg-white/15" aria-hidden="true" />

              <button
                type="button"
                onClick={() => setIsExpanded((prev) => !prev)}
                aria-expanded={isExpanded}
                aria-label="Toggle live platform telemetry details"
                className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium text-white/80 hover:text-white hover:bg-white/10 transition-colors"
              >
                <span
                  className={`w-2 h-2 rounded-full ${
                    isCloudConnected ? TONE_DOT.emerald : TONE_DOT.amber
                  }`}
                />
                <span className="tabular-metrics">
                  {isCloudConnected ? "Cloud Live" : "Syncing"}
                </span>
                <ChevronDown
                  className={`w-3 h-3 text-white/50 transition-transform duration-200 ${
                    isExpanded ? "rotate-180" : ""
                  }`}
                />
              </button>
            </motion.div>
          ) : (
            <motion.div
              key="public-island"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="flex items-center gap-1"
            >
              {/* Signed-out island shows cloud heartbeat + safe section jumps ONLY (strict portal isolation) */}
              <button
                type="button"
                onClick={() => setIsExpanded((prev) => !prev)}
                aria-expanded={isExpanded}
                className="flex items-center gap-2 px-3 py-1 rounded-full text-[11px] font-semibold text-white/90 hover:bg-white/10 transition-colors"
              >
                <span
                  className={`w-2 h-2 rounded-full ${
                    isCloudConnected ? TONE_DOT.emerald : TONE_DOT.amber
                  }`}
                />
                <span>{isCloudConnected ? "Live" : "Syncing"}</span>
              </button>

              {pathname === "/" && (
                <>
                  <span className="h-3.5 w-px bg-white/15" aria-hidden="true" />
                  <a
                    href="#why-smart-attendance"
                    className="flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-semibold text-white/75 hover:text-white hover:bg-white/10 transition-colors"
                  >
                    <Cpu className="w-3 h-3" />
                    <span>Why Smart Attendance</span>
                  </a>
                  <a
                    href="#calculator"
                    className="flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-semibold text-white/75 hover:text-white hover:bg-white/10 transition-colors"
                  >
                    <Calculator className="w-3 h-3" />
                    <span>85% Checker</span>
                  </a>
                </>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </motion.div>

      {/* Expandable Now-Bar / Dynamic Island Telemetry Popover */}
      <AnimatePresence>
        {isExpanded && !activity && (
          <motion.div
            initial={{ opacity: 0, y: 6, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 4, scale: 0.97 }}
            transition={ISLAND_SPRING}
            className="absolute top-[calc(100%+10px)] left-1/2 -translate-x-1/2 w-80 dynamic-island p-4 text-xs shadow-2xl z-50"
          >
            <div className="flex items-center justify-between pb-3 border-b border-white/10">
              <div className="flex items-center gap-2">
                {isCloudConnected ? (
                  <Wifi className="w-3.5 h-3.5 text-[#10B981]" />
                ) : (
                  <WifiOff className="w-3.5 h-3.5 text-[#F59E0B]" />
                )}
                <span className="font-bold text-white tracking-tight">
                  {isCloudConnected ? "Supabase Cloud Synced" : "Reconnecting Cloud"}
                </span>
              </div>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-white/10 text-white/80">
                CS-502 • VTU 2022
              </span>
            </div>

            <div className="pt-3 space-y-2 text-[11px] text-white/75 leading-relaxed">
              {user && permittedPortal ? (
                <div className="flex items-center justify-between">
                  <span>Signed Role Lock</span>
                  <span className="font-mono font-bold text-white">
                    {permittedPortal.badge} ({user.role})
                  </span>
                </div>
              ) : (
                <div className="flex items-start gap-2">
                  <Sparkles className="w-3.5 h-3.5 text-[#FCE77A] shrink-0 mt-0.5" />
                  <span>
                    Strict role isolation is active. Sign in with your institutional Google account to unlock your Student, Faculty, or Registrar workspace.
                  </span>
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}
