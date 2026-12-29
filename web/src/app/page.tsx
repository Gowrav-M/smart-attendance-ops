"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { motion } from "framer-motion";
import { useAuth } from "@/lib/auth-context";
import { supabase } from "@/lib/supabase";
import { ArrowRight, Calculator } from "lucide-react";
import {
  VtuSimulatorStudio,
  RoleCommandDock,
} from "@/components/ui/bento-showcase";
import {
  EDITORIAL_SPRING,
  EditorialReveal,
  GentleFloatFrame,
  AnimatedScorePreviewCard,
  AnimatedTimetableCard,
  AnimatedLeaveFlowCard,
  AnimatedAssistantPromptCard,
} from "@/components/ui/editorial-motion";

interface PublicTelemetry {
  cohort_enrolled: number;
  compliant_count: number;
  overall_attendance_pct: number;
  verified_sessions_count: number;
  active_subjects_count: number;
  timetable_slots_count: number;
}

const STORY_ROWS = [
  {
    id: "check-in",
    title: "Check in simply by walking in",
    body: "Morning lectures start on time—without passing paper sheets around the room or spending ten minutes reading out names.",
    cta: "Explore Student View",
    ctaHref: "/login?redirect=%2Fstudent",
    image: "/illustrations/story-checkin.png",
    imageAlt: "Student walking smoothly into classroom past tablet stand",
    imageBg: "bg-[#F3D66B]",
    reverse: false,
  },
  {
    id: "standing",
    title: "Always know your 85% standing",
    body: "See each subject's percentage clearly, know exactly how many classes you can safely skip, and send medical leave notes in two taps.",
    cta: "Try 85% Checker",
    ctaHref: "#calculator",
    image: "/illustrations/story-eligibility.png",
    imageAlt: "Calm student seated at sunlit desk reviewing progress chart",
    imageBg: "bg-[#A7C7EA]",
    reverse: true,
  },
  {
    id: "faculty",
    title: "Hours saved for faculty every week",
    body: "Weekly timetables update automatically, student requests stay organized in one tidy inbox, and shortage PDFs are ready whenever needed.",
    cta: "Explore Faculty View",
    ctaHref: "/login?redirect=%2Ffaculty",
    image: "/illustrations/story-faculty.png",
    imageAlt: "Professor enjoying morning coffee at organized laptop desk",
    imageBg: "bg-[#C3D28E]",
    reverse: false,
  },
] as const;

export default function HomePage() {
  const { user, role } = useAuth();
  const [telemetry, setTelemetry] = useState<PublicTelemetry | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const hash = window.location.hash || "";
    const search = window.location.search || "";
    if (hash.includes("access_token=") || search.includes("code=")) {
      window.location.replace(`/auth/callback${search}${hash}`);
    }
  }, []);

  useEffect(() => {
    let active = true;
    async function loadTelemetry() {
      const { data, error } = await supabase.rpc("get_public_platform_telemetry");
      if (!error && data && active) {
        setTelemetry(data as PublicTelemetry);
      }
    }
    loadTelemetry();
    return () => {
      active = false;
    };
  }, []);

  const getPortalPath = () => {
    if (!role) return "/login";
    if (role === "STUDENT") return "/student";
    if (role === "FACULTY" || role === "HOD" || role === "DEAN") return "/faculty";
    return "/admin";
  };

  const cohortCount = telemetry?.cohort_enrolled ?? 64;
  const compliantCount = telemetry?.compliant_count ?? 57;
  const overallPct = telemetry?.overall_attendance_pct ?? 92.5;
  const activeSubjectsCount = telemetry?.active_subjects_count ?? 8;
  const slotCount = telemetry?.timetable_slots_count ?? 21;

  return (
    <div className="relative overflow-x-clip text-[#141416] bg-[#FAF7F2]">
      {/* =================================================================== */}
      {/* BAND 1: CLEAN ASYMMETRIC EDITORIAL HERO + ANIMATED CAMPUS SHELF    */}
      {/* =================================================================== */}
      <section className="relative pt-8 pb-12 sm:pt-14 sm:pb-16 lg:min-h-[calc(100dvh-160px)] flex items-center">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 w-full grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 items-center">
          {/* Left Editorial Column */}
          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={EDITORIAL_SPRING}
            className="lg:col-span-5 space-y-5 sm:space-y-6"
          >
            <h1 className="font-display text-[36px] sm:text-5xl lg:text-[54px] font-bold tracking-[-0.032em] text-[#141416] leading-[1.06]">
              Classroom attendance,{" "}
              <span className="font-serif italic font-normal text-[#463F34]">
                without the paperwork.
              </span>
            </h1>

            <p className="text-[15px] sm:text-base text-[#524C44] leading-relaxed max-w-[44ch]">
              Simple walk-in check-ins, clear 85% VTU tracking, and organized class schedules for students and faculty.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link
                href={user ? getPortalPath() : "/login"}
                className="inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-full font-bold text-xs bg-[#F3D66B] hover:bg-[#EED05B] active:scale-[0.98] text-[#2B2305] border border-[#DFBF51] shadow-sm transition-all min-h-[44px] w-full sm:w-auto"
              >
                <span>{user ? `Open ${role} Portal` : "Get Started"}</span>
                <ArrowRight className="w-4 h-4" />
              </Link>

              <a
                href="#calculator"
                className="inline-flex items-center justify-center gap-2 px-5 py-3.5 rounded-full font-semibold text-xs bg-white hover:bg-[#FAF0D2]/40 active:scale-[0.98] text-[#141416] border border-[#EAE2D3] transition-all min-h-[44px] w-full sm:w-auto"
              >
                <Calculator className="w-3.5 h-3.5 text-[#524C44]" />
                <span>Try 85% Checker</span>
              </a>
            </div>
          </motion.div>

          {/* Right Custom Campus Illustration */}
          <motion.div
            initial={{ opacity: 0, scale: 0.97 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ ...EDITORIAL_SPRING, delay: 0.08 }}
            className="lg:col-span-7"
          >
            <GentleFloatFrame amplitude={5} duration={6}>
              <div className="relative rounded-[32px] overflow-hidden bg-[#FAF7F2]">
                <Image
                  src="/illustrations/hero-campus.png"
                  alt="Illustrated campus shelves with classrooms, library books, laptops, and students"
                  width={1200}
                  height={896}
                  priority
                  className="w-full h-auto object-contain rounded-[28px]"
                />
              </div>
            </GentleFloatFrame>
          </motion.div>
        </div>
      </section>

      {/* =================================================================== */}
      {/* BAND 2: QUIET CAMPUS OVERVIEW STRIP                                 */}
      {/* =================================================================== */}
      <section className="border-y border-[#EAE2D3]/90 bg-white/75">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-5 flex flex-wrap items-center justify-between gap-4 text-xs text-[#6E685F] font-medium">
          <span className="font-semibold text-[#141416]">
            Built for VTU 2022 Scheme &bull; Dept. of CSE (AI &amp; ML)
          </span>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 tabular-metrics">
            <span>{cohortCount} Students</span>
            <span>{activeSubjectsCount} Semester Subjects</span>
            <span>{overallPct.toFixed(1)}% Cohort Average</span>
            <span className="text-[#224A16] font-semibold">85% Target Tracked</span>
          </div>
        </div>
      </section>

      {/* =================================================================== */}
      {/* BAND 3: WARM BUTTER-CREAM ZIG-ZAG STORY SECTION                     */}
      {/* =================================================================== */}
      <section
        id="why-smart-attendance"
        className="bg-[#FAF0D2]/85 border-b border-[#EAE2D3] py-16 sm:py-24 scroll-mt-20"
      >
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 space-y-14 sm:space-y-20">
          <EditorialReveal className="text-center max-w-2xl mx-auto space-y-2">
            <h2 className="font-display text-3xl sm:text-4xl font-bold tracking-[-0.028em] text-[#141416]">
              Why campuses choose{" "}
              <span className="font-serif italic font-normal text-[#463F34]">
                Smart Attendance
              </span>
            </h2>
            <p className="text-sm sm:text-base text-[#524C44]">
              Designed around everyday college routines for both students and teachers.
            </p>
          </EditorialReveal>

          <div className="space-y-16 sm:space-y-20">
            {STORY_ROWS.map((row, idx) => (
              <EditorialReveal key={row.id} delay={idx * 0.05}>
                <div className="grid grid-cols-1 md:grid-cols-12 gap-8 md:gap-12 items-center">
                  {/* Text Side */}
                  <div
                    className={`md:col-span-5 space-y-4 ${
                      row.reverse ? "md:order-2" : "md:order-1"
                    }`}
                  >
                    <h3 className="font-display text-2xl sm:text-[28px] font-bold tracking-[-0.025em] text-[#141416] leading-tight">
                      {row.title}
                    </h3>
                    <p className="text-sm sm:text-[15px] text-[#524C44] leading-relaxed">
                      {row.body}
                    </p>
                    <div className="pt-1">
                      <Link
                        href={row.ctaHref}
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-bold bg-white hover:bg-[#FAF7F2] text-[#141416] border border-[#E5D7AE] shadow-2xs transition-colors"
                      >
                        <span>{row.cta}</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                    </div>
                  </div>

                  {/* Illustration Side */}
                  <div
                    className={`md:col-span-7 ${
                      row.reverse ? "md:order-1" : "md:order-2"
                    }`}
                  >
                    <GentleFloatFrame amplitude={4} duration={5.2 + idx * 0.6}>
                      <div
                        className={`rounded-[28px] overflow-hidden border border-black/10 shadow-[0_20px_44px_-16px_rgba(20,20,22,0.14)] ${row.imageBg}`}
                      >
                        <Image
                          src={row.image}
                          alt={row.imageAlt}
                          width={1200}
                          height={896}
                          className="w-full h-auto object-cover"
                        />
                      </div>
                    </GentleFloatFrame>
                  </div>
                </div>
              </EditorialReveal>
            ))}
          </div>
        </div>
      </section>

      {/* =================================================================== */}
      {/* BAND 4: INTERACTIVE WORKSPACE PREVIEW (2x2 ANIMATED CARDS)          */}
      {/* =================================================================== */}
      <section
        id="workspace-preview"
        className="bg-white/80 border-b border-[#EAE2D3] py-16 sm:py-24 scroll-mt-20"
      >
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
          <EditorialReveal className="text-center max-w-2xl mx-auto space-y-2">
            <h2 className="font-display text-3xl sm:text-4xl font-bold tracking-[-0.028em] text-[#141416]">
              Manage classes and eligibility{" "}
              <span className="font-serif italic font-normal text-[#463F34]">
                from one calm dashboard
              </span>
            </h2>
            <p className="text-sm sm:text-base text-[#6E685F]">
              Everything stays organized automatically—from daily check-ins to leave approvals.
            </p>
          </EditorialReveal>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
            <EditorialReveal delay={0.02} className="space-y-3">
              <div className="rounded-[28px] bg-[#E8F1FB] border border-[#CFE0F5] p-5 sm:p-6">
                <AnimatedScorePreviewCard />
              </div>
              <div className="px-2 space-y-1">
                <h3 className="font-display text-base font-bold text-[#141416]">
                  Live Attendance Ring
                </h3>
                <p className="text-xs sm:text-sm text-[#6E685F]">
                  See your overall percentage, class totals, and safe missable count right away.
                </p>
              </div>
            </EditorialReveal>

            <EditorialReveal delay={0.08} className="space-y-3">
              <div className="rounded-[28px] bg-[#FAF0D2] border border-[#ECDBA9] p-5 sm:p-6">
                <AnimatedTimetableCard />
              </div>
              <div className="px-2 space-y-1">
                <h3 className="font-display text-base font-bold text-[#141416]">
                  Daily Class Schedule
                </h3>
                <p className="text-xs sm:text-sm text-[#6E685F]">
                  View today&apos;s periods and check-in status side by side without guessing.
                </p>
              </div>
            </EditorialReveal>

            <EditorialReveal delay={0.12} className="space-y-3">
              <div className="rounded-[28px] bg-[#FCEAF3] border border-[#F3D1E2] p-5 sm:p-6">
                <AnimatedLeaveFlowCard />
              </div>
              <div className="px-2 space-y-1">
                <h3 className="font-display text-base font-bold text-[#141416]">
                  One-Tap Leave &amp; Corrections
                </h3>
                <p className="text-xs sm:text-sm text-[#6E685F]">
                  Attach medical certificates or request an attendance fix directly for faculty approval.
                </p>
              </div>
            </EditorialReveal>

            <EditorialReveal delay={0.16} className="space-y-3">
              <div className="rounded-[28px] bg-[#EEF4E1] border border-[#D4E2B8] p-5 sm:p-6">
                <AnimatedAssistantPromptCard />
              </div>
              <div className="px-2 space-y-1">
                <h3 className="font-display text-base font-bold text-[#141416]">
                  Helpful Teaching Assistant
                </h3>
                <p className="text-xs sm:text-sm text-[#6E685F]">
                  Ask plain questions, check student leave emails, and download clean PDF summaries.
                </p>
              </div>
            </EditorialReveal>
          </div>
        </div>
      </section>

      {/* =================================================================== */}
      {/* BAND 5: INTERACTIVE 85% CHECKER & PORTAL SWITCHER                   */}
      {/* =================================================================== */}
      <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-14 sm:py-20 space-y-14 sm:space-y-20">
        <VtuSimulatorStudio />
        <RoleCommandDock
          role={role}
          cohortCount={cohortCount}
          slotCount={slotCount}
        />
      </div>

      {/* =================================================================== */}
      {/* BAND 6: PANORAMIC CAMPUS SKYLINE + FINAL CTA                        */}
      {/* =================================================================== */}
      <section className="pt-4 pb-16 sm:pb-24">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 space-y-8 text-center">
          <EditorialReveal>
            <div className="max-w-4xl mx-auto">
              <Image
                src="/illustrations/campus-skyline.png"
                alt="Illustrated university campus buildings and trees"
                width={1376}
                height={404}
                className="w-full h-auto object-contain"
              />
            </div>
          </EditorialReveal>

          <EditorialReveal delay={0.06} className="max-w-xl mx-auto space-y-4">
            <h2 className="font-display text-3xl sm:text-4xl font-bold tracking-[-0.028em] text-[#141416]">
              Ready to get started?
            </h2>
            <p className="text-sm sm:text-base text-[#524C44]">
              Sign in with your MIT Thandavapura account to open your Student, Faculty, or Admin portal.
            </p>
            <div className="pt-2 flex flex-col sm:flex-row items-center justify-center gap-3">
              <Link
                href={user ? getPortalPath() : "/login"}
                className="inline-flex items-center justify-center gap-2 px-7 py-3.5 rounded-full font-bold text-xs bg-[#F3D66B] hover:bg-[#EED05B] active:scale-[0.98] text-[#2B2305] border border-[#DFBF51] shadow-sm transition-all min-h-[44px] w-full sm:w-auto"
              >
                <span>{user ? `Open ${role} Portal` : "Sign In Now"}</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
              <span className="text-xs text-[#736E65]">
                {compliantCount} of {cohortCount} students currently above 85%
              </span>
            </div>
          </EditorialReveal>
        </div>
      </section>
    </div>
  );
}
