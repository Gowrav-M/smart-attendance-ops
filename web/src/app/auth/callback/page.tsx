"use client";

import React, { useEffect, useState, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { Loader2, AlertTriangle, ArrowLeft } from "lucide-react";
import { supabase } from "@/lib/supabase";
import { GOOGLE_WORKSPACE_SCOPES } from "@/lib/google-workspace-oauth";
import { persistSessionCookie } from "@/lib/auth-context";
import { deriveUsnFromEmail, isRecognizedCollegeStudent, getCollegeStudentRecord } from "@/lib/vtu-usn";

function resolvePortalHome(role: string): string {
  if (role === "STUDENT") return "/student";
  if (role === "FACULTY" || role === "HOD" || role === "DEAN") return "/faculty";
  if (role === "ADMIN" || role === "SYSTEM") return "/admin";
  return "/unprovisioned";
}

function CallbackHandler() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [statusMessage, setStatusMessage] = useState<string>("Verifying Google credentials with Supabase...");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    let isCancelled = false;

    async function processAuthCallback() {
      const hashParams =
        typeof window !== "undefined" && window.location.hash
          ? new URLSearchParams(window.location.hash.replace(/^#/, ""))
          : null;
      const error = searchParams?.get("error") || hashParams?.get("error");
      const errorDescription =
        searchParams?.get("error_description") || hashParams?.get("error_description");
      const code = searchParams?.get("code");
      let storedRedirect: string | null = null;
      if (typeof window !== "undefined") {
        try {
          storedRedirect = window.sessionStorage.getItem("smart_attendance_oauth_redirect");
          if (storedRedirect) {
            window.sessionStorage.removeItem("smart_attendance_oauth_redirect");
          }
        } catch {
          // Ignore storage errors
        }
      }
      const redirectTarget = searchParams?.get("redirect") || storedRedirect;

      if (error) {
        setErrorMessage(errorDescription || `Authentication error: ${error}`);
        return;
      }

      try {
        let activeSession = null;

        const { data: initialSessionData } = await supabase.auth.getSession();
        if (initialSessionData?.session?.user) {
          activeSession = initialSessionData.session;
        } else if (code) {
          setStatusMessage("Exchanging PKCE authorization code for secure session...");
          const { data: exchangeData, error: exchangeError } = await supabase.auth.exchangeCodeForSession(code);
          if (exchangeError) {
            const { data: retrySession } = await supabase.auth.getSession();
            if (retrySession?.session?.user) {
              activeSession = retrySession.session;
            } else {
              setErrorMessage(exchangeError.message || "Failed to exchange authorization code.");
              return;
            }
          } else {
            activeSession = exchangeData.session;
          }
        } else {
          router.replace("/login");
          return;
        }

        if (isCancelled || !activeSession?.user) {
          return;
        }

        persistSessionCookie(activeSession);

        const isLinking = searchParams?.get("linking") === "true";
        if (isLinking) {
          setStatusMessage("Finalizing institutional identity link...");
          try {
            const { error: finalizeErr } = await supabase.rpc("finalize_student_identity_transition");
            if (finalizeErr) {
              console.warn("finalize_student_identity_transition notice:", finalizeErr.message);
            }
          } catch (transitionErr) {
            console.warn("Identity transition execution note:", transitionErr);
          }
        }

        setStatusMessage("Authorizing role against university registry...");
        const userId = activeSession.user.id;
        const email = activeSession.user.email || "";

        const isEmailVerified =
          Boolean(activeSession.user.email_confirmed_at) ||
          activeSession.user.user_metadata?.email_verified === true;

        if (!isEmailVerified) {
          setErrorMessage("Email address has not been verified by Google. Please verify your account before signing in.");
          return;
        }

        let { data: dbUser } = await supabase
          .from("users")
          .select("user_id, email, full_name, role, is_active")
          .or(`user_id.eq.${userId},auth_user_id.eq.${userId}`)
          .maybeSingle();

        const cleanEmail = email.toLowerCase().trim();
        const derivedUsn = deriveUsnFromEmail(cleanEmail);
        const isCollegeStudent = derivedUsn ? isRecognizedCollegeStudent(derivedUsn) : false;

        const demoFacultyAllowlist = (
          process.env.NEXT_PUBLIC_DEMO_FACULTY_EMAIL ||
          process.env.NEXT_PUBLIC_DEMO_FACULTY_GMAIL ||
          ""
        )
          .toLowerCase()
          .split(",")
          .map((e) => e.trim())
          .filter(Boolean);

        const isDemoFaculty =
          Boolean(cleanEmail) && demoFacultyAllowlist.includes(cleanEmail);

        if (!dbUser && cleanEmail) {
          const { data: emailUser } = await supabase
            .from("users")
            .select("user_id, email, full_name, role, is_active")
            .eq("email", cleanEmail)
            .maybeSingle();

          if (emailUser) {
            if (emailUser.role === "ADMIN" || emailUser.role === "SYSTEM") {
              console.warn(`Blocked Google OAuth linking for privileged admin role: ${emailUser.role}`);
              router.replace("/unprovisioned");
              return;
            }
            if (
              emailUser.role === "FACULTY" ||
              emailUser.role === "STUDENT" ||
              emailUser.role === "HOD" ||
              emailUser.role === "DEAN"
            ) {
              dbUser = emailUser;
            }
          } else {
            try {
              const { data: provFac } = await supabase.rpc("provision_verified_faculty_self");
              const facObj = provFac as {
                provisioned?: boolean;
                user_id?: string;
                email?: string;
                full_name?: string;
                role?: string;
                is_active?: boolean;
              } | null;
              if (facObj?.provisioned && facObj.user_id) {
                dbUser = {
                  user_id: facObj.user_id,
                  email: facObj.email || cleanEmail,
                  full_name: facObj.full_name || "Faculty Member",
                  role: facObj.role || "FACULTY",
                  is_active: facObj.is_active !== false,
                };
              }
            } catch {
              // Non-blocking fallback for provisioned faculty
            }
          }

          if (!dbUser && isDemoFaculty) {
            dbUser = {
              user_id: userId,
              email: cleanEmail,
              full_name: "Faculty Coordinator",
              role: "FACULTY",
              is_active: true,
            };
          } else if (isCollegeStudent && derivedUsn) {
            const studentInfo = getCollegeStudentRecord(derivedUsn);
            const studentName = studentInfo?.name || activeSession.user.user_metadata?.full_name || derivedUsn;
            try {
              await supabase.rpc("provision_verified_student_self");
            } catch {
              // Non-blocking fallback for verified roster members
            }

            dbUser = {
              user_id: userId,
              email: cleanEmail,
              full_name: studentName,
              role: "STUDENT",
              is_active: true,
            };
          }
        } else if (dbUser && isDemoFaculty && dbUser.role !== "ADMIN" && dbUser.role !== "SYSTEM") {
          dbUser.role = "FACULTY";
          dbUser.is_active = true;
        }

        if (dbUser && isCollegeStudent && derivedUsn && dbUser.role !== "ADMIN" && dbUser.role !== "SYSTEM") {
          if (!dbUser.is_active) {
            try {
              await supabase.rpc("provision_verified_student_self");
            } catch {
              // Non-blocking fallback for verified roster members
            }
          }
          const studentInfo = getCollegeStudentRecord(derivedUsn);
          if (studentInfo?.name && (!dbUser.full_name || dbUser.full_name === derivedUsn)) {
            dbUser.full_name = studentInfo.name;
          }
          dbUser.role = "STUDENT";
          dbUser.is_active = true;
        }

        if (isCancelled) return;

        if (!dbUser || !dbUser.is_active) {
          router.replace("/unprovisioned");
          return;
        }

        const isGoogleWorkspaceConnect = searchParams?.get("gworkspace_connect") === "true";
        if (isGoogleWorkspaceConnect && activeSession.provider_token) {
          try {
            setStatusMessage("Saving Google Workspace authorization...");
            await supabase.rpc("save_faculty_google_workspace_token", {
              p_google_email: cleanEmail,
              p_access_token: activeSession.provider_token,
              p_refresh_token: activeSession.provider_refresh_token || null,
              p_scopes: GOOGLE_WORKSPACE_SCOPES.split(" "),
              p_expires_in: 3600,
            });
          } catch (gwErr) {
            console.warn("Google Workspace token save notice:", gwErr);
          }
        }

        // Strict Option A Role Isolation: only honor redirectTarget if it stays inside user's own portal.
        const roleHome = resolvePortalHome(dbUser.role);
        let finalDest = redirectTarget && redirectTarget.startsWith(roleHome) ? redirectTarget : roleHome;
        if (isGoogleWorkspaceConnect && activeSession.provider_token) {
          finalDest += (finalDest.includes("?") ? "&" : "?") + "gworkspace=connected";
        }
        router.replace(finalDest);
      } catch (err: unknown) {
        if (!isCancelled) {
          setErrorMessage(err instanceof Error ? err.message : "An unexpected authentication error occurred.");
        }
      }
    }

    processAuthCallback();

    return () => {
      isCancelled = true;
    };
  }, [router, searchParams]);

  if (errorMessage) {
    return (
      <div className="min-h-[calc(100dvh-140px)] flex items-center justify-center px-4">
        <div className="max-w-md w-full bg-white border border-[#EAE5DC] rounded-[32px] p-8 text-center space-y-6 shadow-xl">
          <div className="w-14 h-14 rounded-2xl bg-[#FDF0F4] border border-[#F9D0DC] text-[#9F1239] flex items-center justify-center mx-auto">
            <AlertTriangle className="w-7 h-7" />
          </div>
          <div className="space-y-2">
            <h2 className="text-xl font-bold text-[#1C1917]">Authentication Failed</h2>
            <p className="text-xs text-[#736E65] leading-relaxed">{errorMessage}</p>
          </div>
          <div className="pt-2">
            <Link
              href="/login"
              className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-full text-xs font-bold bg-[#18181B] text-white hover:bg-black transition-all"
            >
              <ArrowLeft className="w-4 h-4" />
              <span>Return to Login</span>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-[calc(100dvh-140px)] flex flex-col items-center justify-center px-4 space-y-4">
      <Loader2 className="w-9 h-9 text-[#18181B] animate-spin" />
      <div className="text-center space-y-1">
        <h3 className="text-sm font-bold text-[#1C1917]">Connecting to Academic Platform</h3>
        <p className="text-xs text-[#736E65] font-medium">{statusMessage}</p>
      </div>
    </div>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-[calc(100dvh-140px)] flex items-center justify-center">
          <Loader2 className="w-8 h-8 text-[#18181B] animate-spin" />
        </div>
      }
    >
      <CallbackHandler />
    </Suspense>
  );
}
