"use client";

import React, { useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  Eye,
  EyeOff,
  Loader2,
  AlertCircle,
  CheckCircle2,
  ShieldCheck,
  ArrowRight,
  Lock,
  Mail,
  ScanFace,
  GraduationCap,
  Radio,
} from "lucide-react";
import { BorderBeam } from "@/components/ui/border-beam";
import { ISLAND_SPRING } from "@/components/dynamic-island";

export type SignInAuthMode = "sso" | "admin";

export const GoogleIcon = () => (
  <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 shrink-0" viewBox="0 0 48 48" aria-hidden="true">
    <path
      fill="#FFC107"
      d="M43.611 20.083H42V20H24v8h11.303c-1.649 4.657-6.08 8-11.303 8-6.627 0-12-5.373-12-12s12-5.373 12-12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 12.955 4 4 12.955 4 24s8.955 20 20 20 20-8.955 20-20c0-2.641-.21-5.236-.611-7.743z"
    />
    <path
      fill="#FF3D00"
      d="M6.306 14.691l6.571 4.819C14.655 15.108 18.961 12 24 12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 16.318 4 9.656 8.337 6.306 14.691z"
    />
    <path
      fill="#4CAF50"
      d="M24 44c5.166 0 9.86-1.977 13.409-5.192l-6.19-5.238C29.211 35.091 26.715 36 24 36c-5.202 0-9.619-3.317-11.283-7.946l-6.522 5.025C9.505 39.556 16.227 44 24 44z"
    />
    <path
      fill="#1976D2"
      d="M43.611 20.083H42V20H24v8h11.303c-.792 2.237-2.231 4.166-4.087 5.571l6.19 5.238C42.022 35.026 44 30.038 44 24c0-2.641-.21-5.236-.611-7.743z"
    />
  </svg>
);

export interface Testimonial {
  avatarSrc?: string;
  badgeText?: string;
  badgeTone?: string;
  name: string;
  handle: string;
  text: string;
}

export interface SignInPageProps {
  authMode?: SignInAuthMode;
  title?: React.ReactNode;
  description?: React.ReactNode;
  heroImageSrc?: string;
  testimonials?: Testimonial[];
  onAdminSignIn?: (event: React.FormEvent<HTMLFormElement>) => void;
  onGoogleSignIn?: () => void;
  onResetPasswordSubmit?: (email: string) => Promise<void>;
  adminLoginHref?: string;
  ssoLoginHref?: string;
  errorMsg?: string | null;
  successMsg?: string | null;
  isLoading?: boolean;
  isGoogleLoading?: boolean;
  isCloudConnected?: boolean;
  initialAdminOpen?: boolean;
}

const DEFAULT_HIGHLIGHTS: Testimonial[] = [
  {
    badgeText: "CS-502",
    badgeTone: "bg-[#FCE77A] text-[#2E2502]",
    name: "Edge Kiosk Terminal",
    handle: "@room_cs502",
    text: "128-d SFace recognition + MiniFASNet liveness match locally in <180ms with 0 raw photos stored.",
  },
  {
    badgeText: "FAC",
    badgeTone: "bg-[#B0C58A] text-[#1E2810]",
    name: "Faculty & Admin",
    handle: "@cse_aiml_5a",
    text: "Live Realtime rosters, quarantine governance, and Agent MCP workflows via Google Workspace.",
  },
  {
    badgeText: "5A",
    badgeTone: "bg-[#A2BDDB] text-[#122336]",
    name: "Student VTU Ledger",
    handle: "@sec5a_cohort",
    text: "Strict read-isolated 85% compliance math, session dots, and audited correction disputes.",
  },
];

const DEFAULT_ADMIN_HIGHLIGHTS: Testimonial[] = [
  {
    badgeText: "RLS",
    badgeTone: "bg-[#FCE77A] text-[#2E2502]",
    name: "Registrar Governance",
    handle: "@admin_command",
    text: "Password-only credential gate with Google OAuth auto-linking strictly blocked for ADMIN roles.",
  },
  {
    badgeText: "HMAC",
    badgeTone: "bg-[#B0C58A] text-[#1E2810]",
    name: "CS-502 Hardware Guard",
    handle: "@conflict_quarantine",
    text: "Verify edge daemon telemetry, quarantine anomalous scans, and manage Dr. Sunil C & Section 5A rosters.",
  },
  {
    badgeText: "LOG",
    badgeTone: "bg-[#A2BDDB] text-[#122336]",
    name: "Immutable Audit Trail",
    handle: "@option_a_audit",
    text: "Every timetable adjustment, override, and faculty provisioning action writes signed Realtime events.",
  },
];

const GlassInputWrapper = ({ children }: { children: React.ReactNode }) => (
  <div className="rounded-2xl border border-[#DFD5C5] bg-white/85 backdrop-blur-sm transition-all focus-within:border-[#111113] focus-within:bg-white focus-within:ring-2 focus-within:ring-[#FCE77A]/55 shadow-hairline">
    {children}
  </div>
);

const HighlightCard = ({
  testimonial,
  delay,
}: {
  testimonial: Testimonial;
  delay: string;
}) => (
  <div
    className={`animate-testimonial ${delay} flex items-start gap-3 rounded-3xl bg-[#18181C]/80 backdrop-blur-xl border border-white/15 p-4 w-64 shadow-xl`}
  >
    {testimonial.avatarSrc ? (
      /* eslint-disable-next-line @next/next/no-img-element */
      <img
        src={testimonial.avatarSrc}
        className="h-10 w-10 object-cover rounded-2xl shrink-0"
        alt={testimonial.name}
      />
    ) : (
      <div
        className={`h-10 w-10 rounded-2xl flex items-center justify-center font-mono font-bold text-[10px] shrink-0 ${
          testimonial.badgeTone || "bg-[#FCE77A] text-[#2E2502]"
        }`}
      >
        {testimonial.badgeText || "MITT"}
      </div>
    )}
    <div className="text-xs leading-snug min-w-0">
      <p className="font-bold text-white truncate">{testimonial.name}</p>
      <p className="font-mono text-[10px] text-[#B0C58A] truncate">{testimonial.handle}</p>
      <p className="mt-1.5 text-white/75 text-[11px] leading-relaxed">{testimonial.text}</p>
    </div>
  </div>
);

export const SignInPage: React.FC<SignInPageProps> = ({
  authMode,
  title,
  description,
  heroImageSrc,
  testimonials,
  onAdminSignIn,
  onGoogleSignIn,
  onResetPasswordSubmit,
  adminLoginHref = "/admin/login",
  ssoLoginHref = "/login",
  errorMsg,
  successMsg,
  isLoading = false,
  isGoogleLoading = false,
  isCloudConnected = false,
  initialAdminOpen = false,
}) => {
  const [showPassword, setShowPassword] = useState(false);
  const [emailValue, setEmailValue] = useState("");
  const [resetExpanded, setResetExpanded] = useState(false);
  const [resetEmail, setResetEmail] = useState("");

  const resolvedMode: SignInAuthMode = authMode ?? (initialAdminOpen ? "admin" : "sso");
  const isAdminMode = resolvedMode === "admin";
  const activeHighlights =
    testimonials ?? (isAdminMode ? DEFAULT_ADMIN_HIGHLIGHTS : DEFAULT_HIGHLIGHTS);

  const handleResetSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (onResetPasswordSubmit) {
      await onResetPasswordSubmit(resetEmail);
    }
  };

  return (
    <div className="min-h-[calc(100dvh-76px)] w-full flex flex-col lg:flex-row font-geist overflow-x-clip">
      {/* LEFT COLUMN: Dedicated Mode Sign-In Form */}
      <section className="flex-1 flex items-center justify-center px-5 sm:px-8 lg:px-12 py-8 sm:py-10">
        <div className="w-full max-w-md space-y-6">
          {/* Status + Institutional Header */}
          <div className="animate-element animate-delay-100 flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-[#E2D7C4] text-[11px] font-semibold text-[#111113] shadow-hairline">
              <span
                className={`w-2 h-2 rounded-full ${
                  isCloudConnected ? "bg-[#10B981] animate-pulse" : "bg-[#F59E0B]"
                }`}
              />
              <span>{isAdminMode ? "REGISTRAR & ADMIN" : "MITT CSE (AI & ML)"}</span>
            </div>
            <span className="text-[11px] font-mono text-[#736E65] tracking-tight">
              {isAdminMode ? "CS-502 • AUDIT ISOLATED" : "STUDENT & FACULTY SSO"}
            </span>
          </div>

          <div className="space-y-2">
            <h1 className="animate-element animate-delay-100 font-display text-3xl sm:text-4xl md:text-[42px] font-bold tracking-[-0.03em] leading-[1.08] text-[#111113]">
              {title ||
                (isAdminMode ? (
                  <>
                    Administrator{" "}
                    <span className="font-serif italic font-normal text-[#463F34]">Sign In</span>
                  </>
                ) : (
                  <>
                    Student &amp; Faculty{" "}
                    <span className="font-serif italic font-normal text-[#463F34]">Sign In</span>
                  </>
                ))}
            </h1>
            <p className="animate-element animate-delay-200 text-xs sm:text-sm text-[#5E584F] leading-relaxed">
              {description ||
                (isAdminMode
                  ? "Sign in with institutional Admin email or alias to manage rosters, conflict quarantine, and CS-502 edge nodes."
                  : "Authenticate with your authorized Google Workspace or VTU USN Gmail account. Option-A isolation routes you straight to your portal.")}
            </p>
          </div>

          {/* Feedback Banners */}
          <AnimatePresence mode="wait">
            {errorMsg && (
              <motion.div
                key="auth-error"
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={ISLAND_SPRING}
                role="alert"
                className="flex items-start gap-2.5 p-3.5 rounded-2xl bg-[#FFF1F3] border border-[#FBCFE0] text-[#7F1D3A] text-xs leading-relaxed"
              >
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-[#BE123C]" />
                <span>{errorMsg}</span>
              </motion.div>
            )}
            {successMsg && (
              <motion.div
                key="auth-success"
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={ISLAND_SPRING}
                role="status"
                className="flex items-start gap-2.5 p-3.5 rounded-2xl bg-[#EFF7EB] border border-[#CFE6C3] text-[#224A16] text-xs leading-relaxed"
              >
                <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-[#3F6212]" />
                <span>{successMsg}</span>
              </motion.div>
            )}
          </AnimatePresence>

          {/* Primary Auth Panel: Strictly separated per mode */}
          {isAdminMode ? (
            <>
              {resetExpanded ? (
                <form
                  onSubmit={handleResetSubmit}
                  noValidate
                  className="animate-element animate-delay-300 space-y-4 p-5 rounded-3xl bg-white/85 border border-[#DFD5C5] shadow-hairline"
                >
                  <div className="flex items-center justify-between">
                    <label htmlFor="reset-email" className="text-xs font-bold text-[#111113]">
                      Institutional Password Recovery
                    </label>
                    <button
                      type="button"
                      onClick={() => setResetExpanded(false)}
                      className="text-xs font-semibold text-[#736E65] hover:text-[#111113] cursor-pointer"
                    >
                      Back to Sign In
                    </button>
                  </div>
                  <GlassInputWrapper>
                    <div className="relative flex items-center px-3.5">
                      <Mail className="w-4 h-4 text-[#736E65] shrink-0" />
                      <input
                        id="reset-email"
                        type="email"
                        value={resetEmail}
                        onChange={(e) => setResetEmail(e.target.value)}
                        placeholder="registrar@institution.edu.in"
                        className="w-full bg-transparent text-sm py-3.5 px-2.5 rounded-2xl focus:outline-none text-[#111113]"
                      />
                    </div>
                  </GlassInputWrapper>
                  <button
                    type="submit"
                    disabled={isLoading}
                    className="w-full rounded-2xl bg-[#111113] hover:bg-[#1F1F24] py-3.5 font-semibold text-xs text-white transition-all flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer"
                  >
                    {isLoading && <Loader2 className="w-4 h-4 animate-spin" />}
                    <span>Send Recovery Link</span>
                  </button>
                </form>
              ) : (
                <form className="space-y-4" onSubmit={onAdminSignIn} noValidate>
                  <div className="animate-element animate-delay-300 space-y-1.5">
                    <label htmlFor="admin-email" className="text-xs font-semibold text-[#5E584F] block">
                      Email Address or Admin Alias
                    </label>
                    <GlassInputWrapper>
                      <input
                        id="admin-email"
                        name="email"
                        type="email"
                        autoComplete="username"
                        value={emailValue}
                        onChange={(e) => setEmailValue(e.target.value)}
                        placeholder="registrar@institution.edu.in or admin"
                        className="w-full bg-transparent text-sm p-4 rounded-2xl focus:outline-none text-[#111113] placeholder:text-[#8C867B]"
                      />
                    </GlassInputWrapper>
                  </div>

                  <div className="animate-element animate-delay-400 space-y-1.5">
                    <label htmlFor="admin-password" className="text-xs font-semibold text-[#5E584F] block">
                      Password
                    </label>
                    <GlassInputWrapper>
                      <div className="relative">
                        <input
                          id="admin-password"
                          name="password"
                          type={showPassword ? "text" : "password"}
                          autoComplete="current-password"
                          placeholder="Enter your password"
                          className="w-full bg-transparent text-sm p-4 pr-12 rounded-2xl focus:outline-none text-[#111113] placeholder:text-[#8C867B]"
                        />
                        <button
                          type="button"
                          onClick={() => setShowPassword((prev) => !prev)}
                          aria-label={showPassword ? "Hide password" : "Show password"}
                          className="absolute inset-y-0 right-3 flex items-center px-1 text-[#736E65] hover:text-[#111113] transition-colors cursor-pointer"
                        >
                          {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                        </button>
                      </div>
                    </GlassInputWrapper>
                  </div>

                  <div className="animate-element animate-delay-500 flex items-center justify-between text-xs pt-0.5">
                    <label className="flex items-center gap-2.5 cursor-pointer select-none text-[#44403C]">
                      <input
                        type="checkbox"
                        name="rememberMe"
                        defaultChecked
                        className="obsidian-checkbox"
                      />
                      <span>Keep me signed in</span>
                    </label>
                    <button
                      type="button"
                      onClick={() => {
                        setResetEmail(emailValue.includes("@") ? emailValue : "");
                        setResetExpanded(true);
                      }}
                      className="font-semibold text-[#111113] hover:text-[#4C421C] hover:underline underline-offset-4 transition-colors cursor-pointer"
                    >
                      Reset password
                    </button>
                  </div>

                  <button
                    type="submit"
                    disabled={isLoading || isGoogleLoading}
                    className="animate-element animate-delay-600 w-full rounded-2xl bg-[#111113] hover:bg-[#1F1F24] active:scale-[0.99] py-4 font-semibold text-sm text-white shadow-md transition-all flex items-center justify-center gap-2 disabled:opacity-60 cursor-pointer"
                  >
                    {isLoading ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <>
                        <Lock className="w-4 h-4 text-[#FCE77A]" />
                        <span>Sign In</span>
                        <ArrowRight className="w-4 h-4 text-[#FCE77A]" />
                      </>
                    )}
                  </button>
                </form>
              )}

              {/* Divider */}
              <div className="animate-element animate-delay-700 flex items-center gap-3 py-1">
                <span className="flex-1 border-t border-[#E2D7C4]" />
                <span className="text-xs font-medium text-[#736E65] whitespace-nowrap">
                  Student or Faculty Member?
                </span>
                <span className="flex-1 border-t border-[#E2D7C4]" />
              </div>

              <Link
                href={ssoLoginHref}
                className="animate-element animate-delay-800 w-full flex items-center justify-between gap-3 border border-[#DFD5C5] bg-white hover:bg-[#FCF8F0] rounded-2xl px-4 py-3.5 text-sm font-semibold text-[#111113] shadow-hairline transition-all"
              >
                <span className="flex items-center gap-2.5">
                  <GraduationCap className="w-4 h-4 text-[#5E584F]" />
                  <span>Go to Student &amp; Faculty Google SSO</span>
                </span>
                <ArrowRight className="w-4 h-4 text-[#736E65]" />
              </Link>

              <p className="animate-element animate-delay-900 text-center text-[11px] text-[#736E65] leading-relaxed">
                Google OAuth is disabled for Administrator accounts &bull; Protected by{" "}
                <span className="font-semibold text-[#111113]">Option-A RLS</span>.
              </p>
            </>
          ) : (
            <>
              {/* Student & Faculty Google Workspace SSO Panel */}
              <div className="animate-element animate-delay-300 space-y-4">
                <button
                  type="button"
                  onClick={onGoogleSignIn}
                  disabled={isGoogleLoading || isLoading}
                  className="w-full rounded-2xl bg-[#111113] hover:bg-[#1F1F24] active:scale-[0.99] py-4 px-5 font-semibold text-sm text-white shadow-md transition-all flex items-center justify-between gap-3 disabled:opacity-60 cursor-pointer"
                >
                  <span className="flex items-center gap-3">
                    <span className="w-8 h-8 rounded-xl bg-white flex items-center justify-center shrink-0">
                      {isGoogleLoading ? (
                        <Loader2 className="w-4 h-4 animate-spin text-[#111113]" />
                      ) : (
                        <GoogleIcon />
                      )}
                    </span>
                    <span>
                      {isGoogleLoading ? "Redirecting to Google..." : "Continue with Google"}
                    </span>
                  </span>
                  <ArrowRight className="w-4 h-4 text-[#FCE77A] shrink-0" />
                </button>

                <div className="grid grid-cols-2 gap-2.5">
                  <div className="rounded-2xl border border-[#DFD5C5] bg-white/80 p-3.5 shadow-hairline">
                    <div className="text-[10px] font-mono uppercase tracking-[0.12em] text-[#736E65]">
                      Students
                    </div>
                    <div className="text-xs font-semibold text-[#111113] mt-1">
                      VTU USN Gmail
                    </div>
                    <div className="text-[11px] font-mono text-[#5E584F] truncate mt-0.5">
                      4mn24ci***@gmail.com
                    </div>
                  </div>
                  <div className="rounded-2xl border border-[#DFD5C5] bg-white/80 p-3.5 shadow-hairline">
                    <div className="text-[10px] font-mono uppercase tracking-[0.12em] text-[#736E65]">
                      Faculty &amp; Admin
                    </div>
                    <div className="text-xs font-semibold text-[#111113] mt-1">
                      MITT Workspace
                    </div>
                    <div className="text-[11px] font-mono text-[#5E584F] truncate mt-0.5">
                      @institution.edu.in
                    </div>
                  </div>
                </div>
              </div>

              {/* Divider */}
              <div className="animate-element animate-delay-700 flex items-center gap-3 py-1">
                <span className="flex-1 border-t border-[#E2D7C4]" />
                <span className="text-xs font-medium text-[#736E65] whitespace-nowrap">
                  Administrator Access
                </span>
                <span className="flex-1 border-t border-[#E2D7C4]" />
              </div>

              <Link
                href={adminLoginHref}
                className="animate-element animate-delay-800 w-full flex items-center justify-between gap-3 border border-[#DFD5C5] bg-white hover:bg-[#FCF8F0] rounded-2xl px-4 py-3.5 text-sm font-semibold text-[#111113] shadow-hairline transition-all"
              >
                <span className="flex items-center gap-2.5">
                  <Lock className="w-4 h-4 text-[#5E584F]" />
                  <span>Administrator / Registrar Sign-In</span>
                </span>
                <ArrowRight className="w-4 h-4 text-[#736E65]" />
              </Link>

              <p className="animate-element animate-delay-900 text-center text-[11px] text-[#736E65] leading-relaxed">
                Authorized MITT accounts only &bull; Provisioned by{" "}
                <span className="font-semibold text-[#111113]">Dept. of CSE (AI &amp; ML) Admin</span>.
              </p>
            </>
          )}
        </div>
      </section>

      {/* RIGHT COLUMN: Obsidian Architectural Visual Panel + Floating Highlight Cards */}
      <section className="hidden lg:flex lg:flex-1 relative p-4 lg:p-6">
        <div
          className="animate-slide-right animate-delay-300 relative w-full rounded-[32px] overflow-hidden bg-[#111113] border border-white/15 shadow-2xl flex flex-col justify-between p-7 xl:p-9 bg-cover bg-center"
          style={heroImageSrc ? { backgroundImage: `url(${heroImageSrc})` } : undefined}
        >
          <BorderBeam duration={12} borderWidth={1.75} radius={31} />

          {/* Architectural Atmospheric Layer (Pure Custom Cream/Ochre/Sage Palette — Zero Violet) */}
          {!heroImageSrc && (
            <div className="pointer-events-none absolute inset-0">
              <div className="absolute inset-0 bg-[radial-gradient(circle_at_18%_16%,rgba(252,231,122,0.16),transparent_42%),radial-gradient(circle_at_85%_22%,rgba(162,189,219,0.14),transparent_44%),radial-gradient(circle_at_50%_92%,rgba(176,197,138,0.16),transparent_48%)]" />
              <div className="absolute inset-0 bg-[linear-gradient(to_right,#ffffff06_1px,transparent_1px),linear-gradient(to_bottom,#ffffff06_1px,transparent_1px)] bg-[size:28px_28px]" />
            </div>
          )}

          {/* Top Telemetry Pill Strip */}
          <div className="relative z-10 flex items-center justify-between gap-3">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white/[0.08] border border-white/15 text-[11px] font-mono text-[#FCE77A]">
              <Radio className="w-3.5 h-3.5 text-[#10B981] animate-pulse" />
              <span>TURING BLOCK &bull; CS-502</span>
            </div>
            <div className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/[0.06] border border-white/10 text-[10.5px] font-mono text-white/75">
              <ShieldCheck className="w-3.5 h-3.5 text-[#B0C58A]" />
              <span>Option-A RLS Isolation</span>
            </div>
          </div>

          {/* Center Architectural Statement & Portal Telemetry Cards */}
          <div className="relative z-10 my-auto py-8 space-y-6 max-w-xl">
            <div className="space-y-3">
              <div className="text-[11px] font-mono uppercase tracking-[0.18em] text-[#B0C58A]">
                Maharaja Institute of Technology Thandavapura
              </div>
              <h2 className="font-display text-3xl xl:text-4xl font-bold tracking-tight text-white leading-[1.12]">
                One unified ledger across{" "}
                <span className="font-serif italic font-normal text-[#FCE77A]">
                  camera edge &amp; cloud
                </span>
                .
              </h2>
              <p className="text-xs xl:text-sm text-white/70 leading-relaxed max-w-md">
                Biometric matches captured in Room CS-502 sign with hardware HMAC keys and stream live into your Student, Faculty, HOD, or Admin portal.
              </p>
            </div>

            <div className="grid grid-cols-3 gap-3">
              <div className="rounded-2xl bg-white/[0.06] border border-white/10 p-3.5">
                <ScanFace className="w-4 h-4 text-[#FCE77A]" />
                <div className="font-mono text-lg font-bold text-white mt-2">128-d</div>
                <div className="text-[10px] text-white/60 mt-0.5">RAM-Only SFace</div>
              </div>
              <div className="rounded-2xl bg-white/[0.06] border border-white/10 p-3.5">
                <GraduationCap className="w-4 h-4 text-[#B0C58A]" />
                <div className="font-mono text-lg font-bold text-white mt-2">64</div>
                <div className="text-[10px] text-white/60 mt-0.5">Section 5A Cohort</div>
              </div>
              <div className="rounded-2xl bg-white/[0.06] border border-white/10 p-3.5">
                <ShieldCheck className="w-4 h-4 text-[#A2BDDB]" />
                <div className="font-mono text-lg font-bold text-white mt-2">85.0%</div>
                <div className="text-[10px] text-white/60 mt-0.5">VTU Compliance</div>
              </div>
            </div>
          </div>

          {/* Bottom Floating Highlight Cards (Responsive 21st.dev Testimonial Dock) */}
          {activeHighlights.length > 0 && (
            <div className="relative z-10 flex gap-3.5 justify-center xl:justify-start pt-2">
              <HighlightCard testimonial={activeHighlights[0]} delay="animate-delay-1000" />
              {activeHighlights[1] && (
                <div className="hidden xl:flex">
                  <HighlightCard testimonial={activeHighlights[1]} delay="animate-delay-1200" />
                </div>
              )}
              {activeHighlights[2] && (
                <div className="hidden 2xl:flex">
                  <HighlightCard testimonial={activeHighlights[2]} delay="animate-delay-1400" />
                </div>
              )}
            </div>
          )}
        </div>
      </section>
    </div>
  );
};
