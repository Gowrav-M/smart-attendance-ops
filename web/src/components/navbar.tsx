"use client";

import React, { useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { usePathname, useRouter } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import { useAuth } from "@/lib/auth-context";
import {
  GraduationCap,
  BookOpen,
  ShieldCheck,
  LogOut,
  Menu,
  X,
  LogIn,
  Calculator,
  Cpu,
} from "lucide-react";
import Avatar from "@/components/ui/components-primitives-avatar";
import { DynamicIslandNav, ISLAND_SPRING } from "@/components/dynamic-island";
import { PwaInstallButton } from "@/components/pwa-install";

export function Navbar() {
  const { user, role, isCloudConnected, signOut } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const isFacultyOrAdmin = Boolean(
    user && ["FACULTY", "HOD", "DEAN", "ADMIN", "SYSTEM"].includes(user.role)
  );

  const navLinks = [
    { name: "Student Portal", href: "/student", icon: GraduationCap, roles: ["STUDENT"] },
    { name: "Faculty Portal", href: "/faculty", icon: BookOpen, roles: ["FACULTY", "HOD", "DEAN"] },
    { name: "Admin Portal", href: "/admin", icon: ShieldCheck, roles: ["ADMIN", "SYSTEM"] },
  ];

  // Option A Strict Isolation: when signed out, expose zero role-locked portal links.
  const visiblePortalLinks = role ? navLinks.filter((item) => item.roles.includes(role)) : [];

  const handleOpenAssistant = () => {
    if (pathname === "/faculty" || pathname === "/admin") {
      window.dispatchEvent(new CustomEvent("open-hermes-assistant"));
    } else {
      router.push("/faculty/assistant");
    }
    setMobileMenuOpen(false);
  };

  const isWidePortal = Boolean(
    pathname?.startsWith("/faculty") || pathname?.startsWith("/student") || pathname?.startsWith("/admin")
  );
  const showNavbarAssistantPill =
    isFacultyOrAdmin && pathname !== "/faculty" && pathname !== "/admin";

  return (
    <header className="sticky top-0 z-50 w-full bg-[#F7F3EB]/92 backdrop-blur-xl border-b border-[#EAE2D3]/90 transition-colors">
      <div className={`${isWidePortal ? "max-w-[1600px]" : "max-w-7xl"} mx-auto px-4 sm:px-6 lg:px-8 py-2.5 sm:py-3 flex items-center justify-between gap-2`}>
        {/* Brand Identity */}
        <Link href="/" className="flex items-center space-x-2.5 group shrink-0">
          <Image
            src="/icons/icon-192.png"
            alt="Smart Attendance logo"
            width={34}
            height={34}
            className="w-8 h-8 sm:w-[34px] sm:h-[34px] rounded-[10px] shadow-sm transition-transform group-hover:scale-105"
          />
          <div>
            <span className="font-display font-bold text-sm sm:text-[15px] tracking-tight block leading-none text-[#18181B]">
              Smart Attendance
            </span>
            <span className="text-[10px] font-mono text-[#736E65] font-semibold tracking-wider uppercase">
              VTU 2022 &bull; MITT
            </span>
          </div>
        </Link>

        {/* Center Morphing Dynamic Island (Desktop / Tablet) */}
        <DynamicIslandNav user={user} role={role} isCloudConnected={isCloudConnected} />

        {/* Right Actions (Desktop) */}
        <div className="hidden md:flex items-center space-x-2.5 shrink-0">
          <PwaInstallButton label="Install App" />

          {showNavbarAssistantPill && (
            <button
              type="button"
              onClick={handleOpenAssistant}
              className="flex items-center space-x-2 px-3.5 py-1.5 rounded-full text-xs font-semibold bg-white hover:bg-stone-50 text-[#18181B] shadow-sm active:scale-[0.98] transition-all border border-[#EAE5DC] cursor-pointer"
              title="Open Attendance Intelligence Assistant"
              aria-label="Open Attendance Intelligence Assistant"
            >
              <Avatar size="sm" shape="circle" color="blue" blinking={true} className="!size-4" />
              <span className="font-semibold text-[#18181B]">Attendance Intelligence</span>
              <span className="w-1.5 h-1.5 rounded-full bg-[#10B981] shadow-[0_0_6px_rgba(16,185,129,0.8)]" />
            </button>
          )}

          {user ? (
            <div className="flex items-center space-x-2.5 text-xs bg-white border border-[#EAE5DC] rounded-full pl-2 pr-3 py-1 shadow-sm">
              <div className="w-7 h-7 rounded-full bg-[#F3D66B] text-[#2B2305] font-bold flex items-center justify-center text-xs uppercase shadow-sm">
                {user.fullName ? user.fullName[0] : "U"}
              </div>
              <div className="text-left">
                <div className="font-bold text-[#18181B] flex items-center space-x-1.5">
                  <span className="max-w-[120px] truncate">{user.fullName}</span>
                  <span className="px-1.5 py-0.2 rounded-full text-[9px] font-bold bg-[#EFF7EB] text-[#224A16] border border-[#D5EBCB]">
                    {user.role}
                  </span>
                </div>
                <div className="text-[10px] text-[#736E65] font-mono tabular-metrics">
                  {user.usn || user.employeeCode || user.email}
                </div>
              </div>
              <button
                type="button"
                onClick={() => signOut()}
                className="p-1.5 text-[#736E65] hover:text-rose-600 rounded-full hover:bg-black/5 transition-colors"
                title="Sign Out"
                aria-label="Sign out"
              >
                <LogOut className="w-3.5 h-3.5" />
              </button>
            </div>
          ) : (
            pathname !== "/login" && pathname !== "/admin/login" && (
              <Link
                href="/login"
                className="flex items-center space-x-1.5 px-4 py-2 rounded-full text-xs font-bold bg-[#111113] text-white hover:bg-[#27272A] shadow-sm transition-all active:scale-[0.98]"
              >
                <LogIn className="w-3.5 h-3.5" />
                <span>Sign In</span>
              </Link>
            )
          )}
        </div>

        {/* Mobile Compact Dynamic Island Controls */}
        <div className="flex md:hidden items-center gap-1.5">
          <PwaInstallButton
            label="App"
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full text-[11px] font-bold bg-[#F3D66B] text-[#2B2305] border border-[#DFBF51] shadow-sm min-h-[36px] cursor-pointer"
          />
          {showNavbarAssistantPill ? (
            <button
              type="button"
              onClick={handleOpenAssistant}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-[11px] font-bold bg-white text-[#18181B] border border-[#EAE5DC] shadow-sm min-h-[36px]"
              aria-label="Open Attendance Intelligence"
            >
              <Avatar size="sm" shape="circle" color="blue" blinking={true} className="!size-4" />
              <span>AI</span>
            </button>
          ) : !user && pathname !== "/login" && pathname !== "/admin/login" ? (
            <Link
              href="/login"
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-[11px] font-bold bg-[#111113] text-white shadow-sm min-h-[36px]"
            >
              <LogIn className="w-3 h-3" />
              <span>Sign In</span>
            </Link>
          ) : null}

          <button
            type="button"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={mobileMenuOpen}
            className="w-9 h-9 inline-flex items-center justify-center text-[#18181B] rounded-full bg-white/80 border border-[#EAE5DC] hover:bg-white transition-colors"
          >
            {mobileMenuOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Mobile Spring Navigation Sheet */}
      <AnimatePresence>
        {mobileMenuOpen && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={ISLAND_SPRING}
            className="md:hidden overflow-hidden bg-[#FAF5EC] border-t border-[#EAE5DC] shadow-lg"
          >
            <div className="px-4 py-4 space-y-3">
              {/* Live Cloud Status Bar inside Mobile Sheet */}
              <div className="flex items-center justify-between px-3.5 py-2 rounded-full bg-[#111113] text-white text-[11px] font-semibold">
                <span className="flex items-center gap-2">
                  <span
                    className={`w-2 h-2 rounded-full ${
                      isCloudConnected ? "bg-[#10B981]" : "bg-[#F59E0B]"
                    }`}
                  />
                  <span>{isCloudConnected ? "Academic Cloud Live" : "Connecting Cloud..."}</span>
                </span>
                <span className="font-mono text-white/65 text-[10px]">VTU 2022 • CS-502</span>
              </div>

              <div className="space-y-1.5">
                {visiblePortalLinks.length > 0 ? (
                  visiblePortalLinks.map((item) => {
                    const Icon = item.icon;
                    const isActive = (pathname || "").startsWith(item.href);
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={() => setMobileMenuOpen(false)}
                        className={`flex items-center space-x-3 px-4 py-3 rounded-2xl text-xs font-semibold min-h-[44px] ${
                          isActive
                            ? "bg-white text-[#18181B] font-bold shadow-sm border border-[#EAE5DC]"
                            : "text-[#57534E] hover:bg-white/60"
                        }`}
                      >
                        <Icon className="w-4 h-4" />
                        <span>{item.name}</span>
                      </Link>
                    );
                  })
                ) : (
                  pathname === "/" && (
                    <>
                      <a
                        href="#why-smart-attendance"
                        onClick={() => setMobileMenuOpen(false)}
                        className="flex items-center space-x-3 px-4 py-3 rounded-2xl text-xs font-semibold text-[#57534E] hover:bg-white/60 min-h-[44px]"
                      >
                        <Cpu className="w-4 h-4" />
                        <span>How It Helps</span>
                      </a>
                      <a
                        href="#workspace-preview"
                        onClick={() => setMobileMenuOpen(false)}
                        className="flex items-center space-x-3 px-4 py-3 rounded-2xl text-xs font-semibold text-[#57534E] hover:bg-white/60 min-h-[44px]"
                      >
                        <BookOpen className="w-4 h-4" />
                        <span>Workspace Preview</span>
                      </a>
                      <a
                        href="#calculator"
                        onClick={() => setMobileMenuOpen(false)}
                        className="flex items-center space-x-3 px-4 py-3 rounded-2xl text-xs font-semibold text-[#18181B] bg-white/80 border border-[#EAE5DC] min-h-[44px]"
                      >
                        <Calculator className="w-4 h-4" />
                        <span>85% Attendance Checker</span>
                      </a>
                    </>
                  )
                )}

                <PwaInstallButton
                  label="Install App on This Device"
                  onAfterClick={() => setMobileMenuOpen(false)}
                  className="w-full flex items-center justify-center gap-2 px-4 py-3 rounded-2xl text-xs font-bold bg-[#F3D66B] text-[#2B2305] border border-[#DFBF51] min-h-[44px] cursor-pointer"
                />

                {showNavbarAssistantPill && (
                  <button
                    type="button"
                    onClick={handleOpenAssistant}
                    className="w-full flex items-center space-x-3 px-4 py-3 rounded-2xl text-xs font-bold text-[#18181B] bg-white border border-[#EAE5DC] min-h-[44px]"
                  >
                    <Avatar size="sm" shape="circle" color="blue" blinking={true} className="!size-4" />
                    <span>Open Attendance Intelligence</span>
                  </button>
                )}
              </div>

              {user ? (
                <div className="pt-3 border-t border-[#EAE5DC] flex items-center justify-between gap-2">
                  <div className="text-xs text-[#18181B] min-w-0">
                    <div className="font-bold truncate">{user.fullName}</div>
                    <div className="text-[10px] font-mono text-[#736E65]">{user.role}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      signOut();
                      setMobileMenuOpen(false);
                    }}
                    className="text-xs text-rose-700 font-semibold px-3.5 py-2 rounded-full bg-rose-50 border border-rose-200 min-h-[38px]"
                  >
                    Sign Out
                  </button>
                </div>
              ) : pathname !== "/login" && pathname !== "/admin/login" ? (
                <Link
                  href="/login"
                  onClick={() => setMobileMenuOpen(false)}
                  className="w-full flex items-center justify-center gap-2 px-4 py-3 rounded-full text-xs font-bold bg-[#111113] text-white min-h-[44px]"
                >
                  <LogIn className="w-4 h-4" />
                  <span>Sign In with Institutional Account</span>
                </Link>
              ) : null}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
