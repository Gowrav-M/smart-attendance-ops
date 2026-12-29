"use client";

import React, { Suspense } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { usePortalLogin, getStrictRolePortal } from "@/lib/use-portal-login";
import { ModernLoginSignup } from "@/components/ui/modern-login-signup";
import { Loader2 } from "lucide-react";

function LoginContent() {
  const router = useRouter();
  const { signInWithEmail } = useAuth();
  const adminEmail = process.env.NEXT_PUBLIC_ADMIN_EMAIL || "registrar@institution.edu.in";

  const {
    authMode,
    errorMsg,
    successMsg,
    isSubmitting,
    isGoogleLoading,
    isCloudConnected,
    handleAdminSignIn,
    handleResetPasswordSubmit,
    handleGoogleSignIn,
  } = usePortalLogin({
    adminEmailOverride: adminEmail,
    signInWithEmailOverride: signInWithEmail,
    onNavigateRole: (resolvedRole, redirectTarget) => {
      const roleHome = getStrictRolePortal(resolvedRole);
      if (redirectTarget && redirectTarget.startsWith(roleHome)) {
        router.push(redirectTarget);
        return;
      }
      if (roleHome === "/admin") {
        router.push("/admin");
      } else if (roleHome === "/faculty") {
        router.push("/faculty");
      } else {
        router.push(roleHome);
      }
    },
  });

  return (
    <ModernLoginSignup
      authMode={authMode}
      onAdminSignIn={handleAdminSignIn}
      onGoogleSignIn={handleGoogleSignIn}
      onResetPasswordSubmit={handleResetPasswordSubmit}
      adminLoginHref="/admin/login?redirect=%2Fadmin"
      ssoLoginHref="/login"
      errorMsg={errorMsg}
      successMsg={successMsg}
      isLoading={isSubmitting}
      isGoogleLoading={isGoogleLoading}
      isCloudConnected={isCloudConnected}
    />
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-[calc(100dvh-140px)] flex items-center justify-center">
          <Loader2 className="w-8 h-8 text-[#18181B] animate-spin" />
        </div>
      }
    >
      <LoginContent />
    </Suspense>
  );
}
