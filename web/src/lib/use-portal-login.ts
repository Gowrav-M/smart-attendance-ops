"use client";

import React, { useEffect, useState, useCallback } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { supabase } from "@/lib/supabase";
import { emitDynamicIslandActivity } from "@/components/dynamic-island";
import { deriveUsnFromEmail } from "@/lib/vtu-usn";

export type PortalAuthMode = "sso" | "admin";

export function getStrictRolePortal(role?: string | null): string {
  if (role === "STUDENT") return "/student";
  if (role === "FACULTY" || role === "HOD" || role === "DEAN") return "/faculty";
  if (role === "ADMIN" || role === "SYSTEM") return "/admin";
  return "/";
}

interface UsePortalLoginOptions {
  forcedAuthMode?: PortalAuthMode;
  adminEmailOverride?: string;
  signInWithEmailOverride?: ReturnType<typeof useAuth>["signInWithEmail"];
  onNavigateRole?: (role?: string | null, redirectTarget?: string | null) => void;
}

export function usePortalLogin(options: UsePortalLoginOptions = {}) {
  const { forcedAuthMode, adminEmailOverride, signInWithEmailOverride, onNavigateRole } = options;
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectTarget = searchParams?.get("redirect") || null;
  const modeParam = searchParams?.get("mode");

  const {
    user,
    role,
    isLoading: authLoading,
    isCloudConnected,
    signInWithEmail: ctxSignInWithEmail,
    resetPassword,
  } = useAuth();

  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isGoogleLoading, setIsGoogleLoading] = useState(false);

  const authMode: PortalAuthMode =
    forcedAuthMode ||
    (modeParam === "admin" || redirectTarget?.startsWith("/admin") ? "admin" : "sso");

  const navigateByRole = useCallback(
    (resolvedRole?: string | null, useReplace = false) => {
      if (onNavigateRole && !useReplace) {
        onNavigateRole(resolvedRole, redirectTarget);
        return;
      }
      const roleHome = getStrictRolePortal(resolvedRole);
      const destination =
        redirectTarget && redirectTarget.startsWith(roleHome) ? redirectTarget : roleHome;
      if (useReplace) {
        router.replace(destination);
      } else {
        router.push(destination);
      }
    },
    [onNavigateRole, redirectTarget, router]
  );

  // Enforce Option A strict portal isolation immediately for signed-in sessions.
  useEffect(() => {
    if (!authLoading && user && role) {
      navigateByRole(role, true);
    }
  }, [authLoading, user, role, navigateByRole]);

  const handleAdminSignIn = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);

    const formData = new FormData(e.currentTarget);
    const rawIdentifier = (formData.get("email") as string | null)?.trim() || "";
    const password = (formData.get("password") as string | null) || "";
    const rememberMe = formData.get("rememberMe") === "on";

    if (!rawIdentifier) {
      setErrorMsg("Enter your institutional email or admin alias.");
      return;
    }

    if (!password) {
      setErrorMsg("Enter your password to authenticate.");
      return;
    }

    let loginEmail = rawIdentifier;
    if (!rawIdentifier.includes("@")) {
      const adminEmail =
        adminEmailOverride ||
        process.env.NEXT_PUBLIC_ADMIN_EMAIL ||
        "registrar@institution.edu.in";
      const normalized = rawIdentifier.toLowerCase();
      if (normalized === "admin" || normalized === "registrar" || normalized === "administrator") {
        loginEmail = adminEmail;
      }
    }

    const doSignIn = signInWithEmailOverride || ctxSignInWithEmail;
    setIsSubmitting(true);
    const result = await doSignIn(loginEmail, password);
    setIsSubmitting(false);

    if (result.success) {
      if (!rememberMe && typeof window !== "undefined") {
        sessionStorage.setItem("smart_attendance_session_only", "true");
      }

      emitDynamicIslandActivity({
        label: "Session Authenticated",
        detail: result.role || "Portal",
        tone: "emerald",
      });

      navigateByRole(result.role, false);
    } else {
      const studentUsn = deriveUsnFromEmail(loginEmail);
      if (studentUsn) {
        setErrorMsg(
          `Student account ${studentUsn} signs in via Google SSO — switch to "Student & Faculty" and click "Continue with Google".`
        );
      } else {
        setErrorMsg(result.error || "Authentication failed. Verify your login credentials.");
      }
    }
  };

  const handleResetPasswordSubmit = async (inputEmail: string) => {
    const cleaned = inputEmail.trim();
    if (!cleaned || !cleaned.includes("@")) {
      setErrorMsg("Enter a valid institutional email address for password recovery.");
      return;
    }

    setIsSubmitting(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    const res = await resetPassword(cleaned);
    setIsSubmitting(false);

    if (res.success) {
      setSuccessMsg("Password recovery email dispatched. Check your institutional inbox.");
    } else {
      setErrorMsg(res.error || "Failed to dispatch password reset email.");
    }
  };

  const handleGoogleSignIn = async () => {
    setErrorMsg(null);
    setSuccessMsg(null);
    setIsGoogleLoading(true);
    try {
      if (typeof window !== "undefined") {
        try {
          if (redirectTarget) {
            window.sessionStorage.setItem("smart_attendance_oauth_redirect", redirectTarget);
          } else {
            window.sessionStorage.removeItem("smart_attendance_oauth_redirect");
          }
        } catch {
          // Ignore storage restrictions in private browsing
        }
      }

      const redirectUri =
        typeof window !== "undefined" ? `${window.location.origin}/auth/callback` : undefined;

      const { error } = await supabase.auth.signInWithOAuth({
        provider: "google",
        options: {
          redirectTo: redirectUri,
          scopes: "openid email profile",
          queryParams: {
            access_type: "offline",
            prompt: "consent",
          },
        },
      });
      if (error) {
        setErrorMsg(`Google Single Sign-On: ${error.message}`);
        setIsGoogleLoading(false);
      }
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Google SSO could not be started.");
      setIsGoogleLoading(false);
    }
  };

  return {
    authMode,
    errorMsg,
    successMsg,
    isSubmitting,
    isGoogleLoading,
    isCloudConnected,
    redirectTarget,
    handleAdminSignIn,
    handleResetPasswordSubmit,
    handleGoogleSignIn,
  };
}
