"use client";

import React from "react";
import Link from "next/link";
import {
  Compass,
  BookOpen,
  ShieldCheck,
  LogIn,
  Home,
  ArrowRight,
  GraduationCap,
  Users,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { UserProfile } from "@/lib/types";

export default function NotFound() {
  let user: UserProfile | null = null;
  let isAdmin = false;
  let userRole = "";
  try {
    const auth = useAuth();
    user = auth?.user || null;
    userRole = (auth?.role || auth?.user?.role || "").toLowerCase();
    isAdmin = userRole === "admin" || userRole === "superadmin";
  } catch {
    user = null;
    isAdmin = false;
    userRole = "";
  }

  return (
    <div className="max-w-4xl w-full mx-auto px-4 sm:px-6 py-12 sm:py-20 flex flex-col items-center justify-center text-center">
      {/* Institutional Academic Badge */}
      <div className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-white border border-[#EAE5DC] text-[11px] font-semibold text-[#78716C] mb-6 shadow-2xs">
        <Compass className="w-3.5 h-3.5 text-[#224A16]" />
        <span>HTTP 404 &bull; Academic Route Recovery</span>
      </div>

      {/* Heading */}
      <h1 className="text-4xl sm:text-5xl font-black text-[#1C1917] tracking-tight">
        Page Not Located
      </h1>

      <p className="mt-3.5 max-w-lg text-sm sm:text-base text-[#57534E] leading-relaxed">
        The requested URL, lecture session, or registry path could not be found within the
        MIT Thandavapura Department of CSE (AI & ML) Smart Attendance platform.
      </p>

      {/* Institutional Recovery Cards */}
      <div className="mt-10 grid grid-cols-1 sm:grid-cols-3 gap-4 w-full text-left">
        {/* Card 1: Faculty Portal */}
        <Link
          href="/faculty"
          className="group p-5 rounded-2xl bg-white border border-[#EAE5DC] hover:border-[#1C1917] shadow-xs hover:shadow-md transition-all flex flex-col justify-between"
        >
          <div>
            <div className="w-10 h-10 rounded-xl bg-[#EFF7EB] text-[#224A16] flex items-center justify-center mb-3.5 group-hover:scale-105 transition-transform">
              <BookOpen className="w-5 h-5" />
            </div>
            <h2 className="font-bold text-sm text-[#1C1917] group-hover:text-[#224A16] transition-colors">
              Faculty Portal
            </h2>
            <p className="text-[11px] text-[#78716C] mt-1.5 leading-normal">
              Live attendance records, student shortage reports, and Academic AI Agent.
            </p>
          </div>
          <div className="mt-4 flex items-center gap-1 text-xs font-semibold text-[#224A16] pt-2 border-t border-[#FAF8F5]">
            <span>Open Portal</span>
            <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-1 transition-transform" />
          </div>
        </Link>

        {/* Card 2: Admin Portal (Visible only to authorized Administrators) OR Student Portal */}
        {isAdmin ? (
          <Link
            href="/admin"
            className="group p-5 rounded-2xl bg-white border border-[#EAE5DC] hover:border-[#1C1917] shadow-xs hover:shadow-md transition-all flex flex-col justify-between"
          >
            <div>
              <div className="w-10 h-10 rounded-xl bg-[#F5F2EB] text-[#1C1917] flex items-center justify-center mb-3.5 group-hover:scale-105 transition-transform">
                <ShieldCheck className="w-5 h-5" />
              </div>
              <h2 className="font-bold text-sm text-[#1C1917] group-hover:text-[#224A16] transition-colors">
                Admin Integrations
              </h2>
              <p className="text-[11px] text-[#78716C] mt-1.5 leading-normal">
                OpenAI Codex model management, biometric hardware nodes, and audit logs.
              </p>
            </div>
            <div className="mt-4 flex items-center gap-1 text-xs font-semibold text-[#1C1917] pt-2 border-t border-[#FAF8F5]">
              <span>Open Hub</span>
              <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-1 transition-transform" />
            </div>
          </Link>
        ) : (
          <Link
            href="/student"
            className="group p-5 rounded-2xl bg-white border border-[#EAE5DC] hover:border-[#1C1917] shadow-xs hover:shadow-md transition-all flex flex-col justify-between"
          >
            <div>
              <div className="w-10 h-10 rounded-xl bg-[#FAF8F5] text-[#224A16] flex items-center justify-center mb-3.5 group-hover:scale-105 transition-transform">
                <GraduationCap className="w-5 h-5" />
              </div>
              <h2 className="font-bold text-sm text-[#1C1917] group-hover:text-[#224A16] transition-colors">
                Student Portal
              </h2>
              <p className="text-[11px] text-[#78716C] mt-1.5 leading-normal">
                Check subject-wise attendance percentages, IA marks, and VTU compliance status.
              </p>
            </div>
            <div className="mt-4 flex items-center gap-1 text-xs font-semibold text-[#224A16] pt-2 border-t border-[#FAF8F5]">
              <span>View Attendance</span>
              <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-1 transition-transform" />
            </div>
          </Link>
        )}

        {/* Card 3: Portal Sign In / Account Status */}
        <Link
          href={user ? "/faculty" : "/login"}
          className="group p-5 rounded-2xl bg-white border border-[#EAE5DC] hover:border-[#1C1917] shadow-xs hover:shadow-md transition-all flex flex-col justify-between"
        >
          <div>
            <div className="w-10 h-10 rounded-xl bg-[#FAF8F5] text-[#57534E] flex items-center justify-center mb-3.5 group-hover:scale-105 transition-transform">
              {user ? <Users className="w-5 h-5" /> : <LogIn className="w-5 h-5" />}
            </div>
            <h2 className="font-bold text-sm text-[#1C1917] group-hover:text-[#224A16] transition-colors">
              {user ? "Institutional Directory" : "Portal Sign In"}
            </h2>
            <p className="text-[11px] text-[#78716C] mt-1.5 leading-normal">
              {user
                ? `Signed in as ${user.fullName || user.email} (${userRole || "User"}).`
                : "Authenticate with your institutional Google Workspace account."}
            </p>
          </div>
          <div className="mt-4 flex items-center gap-1 text-xs font-semibold text-[#57534E] pt-2 border-t border-[#FAF8F5]">
            <span>{user ? "Browse Directory" : "Go to Sign In"}</span>
            <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-1 transition-transform" />
          </div>
        </Link>
      </div>

      {/* Back to Home Button */}
      <div className="mt-10">
        <Link
          href="/"
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full border border-[#EAE5DC] bg-white text-xs font-semibold text-[#1C1917] hover:bg-[#FAF8F5] shadow-xs transition-colors"
        >
          <Home className="w-4 h-4 text-[#78716C]" />
          <span>Return to Institutional Homepage</span>
        </Link>
      </div>
    </div>
  );
}
