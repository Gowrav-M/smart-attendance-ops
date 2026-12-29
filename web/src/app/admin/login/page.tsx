"use client";

import React, { Suspense } from "react";
import { usePortalLogin } from "@/lib/use-portal-login";
import { ModernLoginSignup } from "@/components/ui/modern-login-signup";
import { Loader2 } from "lucide-react";

function AdminLoginContent() {
  const {
    errorMsg,
    successMsg,
    isSubmitting,
    isGoogleLoading,
    isCloudConnected,
    handleAdminSignIn,
    handleGoogleSignIn,
    handleResetPasswordSubmit,
  } = usePortalLogin({ forcedAuthMode: "admin" });

  return (
    <ModernLoginSignup
      authMode="admin"
      onAdminSignIn={handleAdminSignIn}
      onGoogleSignIn={handleGoogleSignIn}
      onResetPasswordSubmit={handleResetPasswordSubmit}
      adminLoginHref="/admin/login"
      ssoLoginHref="/login"
      errorMsg={errorMsg}
      successMsg={successMsg}
      isLoading={isSubmitting}
      isGoogleLoading={isGoogleLoading}
      isCloudConnected={isCloudConnected}
    />
  );
}

export default function AdminLoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-[calc(100dvh-140px)] flex items-center justify-center">
          <Loader2 className="w-8 h-8 text-[#18181B] animate-spin" />
        </div>
      }
    >
      <AdminLoginContent />
    </Suspense>
  );
}
