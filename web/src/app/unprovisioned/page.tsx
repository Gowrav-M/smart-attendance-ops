"use client";

import React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { ShieldAlert, LogOut, ArrowLeft, Building2, HelpCircle, RefreshCw, Loader2 } from "lucide-react";

export default function UnprovisionedPage() {
  const { user, role, unprovisionedEmail, signOut, refreshUserProfile } = useAuth();
  const router = useRouter();
  const [isRefreshing, setIsRefreshing] = React.useState(false);

  const displayEmail = (user?.email || unprovisionedEmail || "").toLowerCase().trim();
  const isPendingLinking = false;
  const intendedUsn: string | null = null;
  const isDemoFacultyEmail =
    Boolean(displayEmail) &&
    (process.env.NEXT_PUBLIC_DEMO_FACULTY_EMAIL || "").toLowerCase().split(",").map(e => e.trim()).filter(Boolean).includes(displayEmail);

  // Auto-route immediately if role is provisioned or recognized demo faculty
  React.useEffect(() => {
    if (isDemoFacultyEmail || role === "FACULTY" || role === "HOD" || role === "DEAN") {
      router.replace("/faculty");
    } else if (role === "STUDENT") {
      router.replace("/student");
    } else if (role === "ADMIN" || role === "SYSTEM") {
      router.replace("/admin");
    }
  }, [role, isDemoFacultyEmail, router]);

  // Attempt background profile refresh on mount to resolve just-provisioned credentials
  React.useEffect(() => {
    if (refreshUserProfile && !role) {
      refreshUserProfile();
    }
  }, [refreshUserProfile, role]);

  const handleManualRefresh = async () => {
    setIsRefreshing(true);
    try {
      if (isDemoFacultyEmail) {
        router.replace("/faculty");
        return;
      }
      if (refreshUserProfile) {
        await refreshUserProfile();
      }
    } finally {
      setIsRefreshing(false);
    }
  };

  const handleSignOut = async () => {
    await signOut();
    router.replace("/login");
  };

  return (
    <div className="min-h-[75vh] flex items-center justify-center px-4 sm:px-6 lg:px-8 py-12">
      <div className="max-w-lg w-full bg-white border border-[#EAE5DC] rounded-[32px] p-8 sm:p-10 shadow-xl shadow-stone-900/5 text-center space-y-7 relative overflow-hidden">
        {/* Soft Background Accent */}
        <div className="absolute top-0 right-0 -mt-8 -mr-8 w-40 h-40 bg-[#FEF8E8] rounded-full blur-2xl pointer-events-none" />

        {/* Warning Icon Badge */}
        <div className="w-16 h-16 rounded-[22px] bg-[#FEF8E8] border border-[#F6E3B4] text-[#B45309] flex items-center justify-center mx-auto shadow-sm">
          <ShieldAlert className="w-8 h-8" />
        </div>

        {/* Heading & Details */}
        {isPendingLinking ? (
          <div className="space-y-3">
            <span className="px-3 py-1 rounded-full text-[10px] font-bold uppercase tracking-wider bg-[#FEF8E8] text-[#B45309] border border-[#F6E3B4]">
              Pending Identity Linking
            </span>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-[#1C1917] tracking-tight">
              Google Account Linking Not Completed
            </h1>
            <p className="text-xs sm:text-sm text-[#736E65] leading-relaxed">
              Your Google account was authenticated successfully, but it is not yet connected to your existing academic profile. Sign out and sign in with your currently registered Google account to complete secure identity linking.
            </p>
            <div className="flex flex-wrap items-center justify-center gap-2 pt-2">
              <div className="px-3.5 py-1.5 rounded-full text-xs font-mono font-bold bg-[#F3EFE7] text-[#1C1917] border border-[#EAE5DC]">
                {displayEmail}
              </div>
              {intendedUsn && (
                <div className="px-3.5 py-1.5 rounded-full text-xs font-mono font-bold bg-[#18181B] text-white">
                  USN: {intendedUsn}
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <span className="px-3 py-1 rounded-full text-[10px] font-bold uppercase tracking-wider bg-[#FEF8E8] text-[#B45309] border border-[#F6E3B4]">
              Institutional Registry Check
            </span>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-[#1C1917] tracking-tight">
              Account Not Provisioned
            </h1>
            <p className="text-xs sm:text-sm text-[#736E65] leading-relaxed">
              You have successfully authenticated via Google identity:
            </p>
            <div className="inline-block px-3.5 py-1.5 rounded-full text-xs font-mono font-bold bg-[#F3EFE7] text-[#1C1917] border border-[#EAE5DC]">
              {displayEmail || "Authenticated User"}
            </div>
          </div>
        )}

        {/* Governance / Explanation Notice */}
        {isPendingLinking ? (
          <div className="bg-[#FAF8F5] border border-[#EAE5DC] rounded-2xl p-4 text-left space-y-2 text-xs text-[#57534E]">
            <div className="flex items-center space-x-2 font-bold text-[#1C1917]">
              <Building2 className="w-4 h-4 text-[#B45309]" />
              <span>Identity Staging Instructions</span>
            </div>
            <p className="text-[11px] leading-relaxed text-[#736E65]">
              To protect your historical attendance and enrollment records, identity migration must be initiated from within your authenticated session.
            </p>
            <div className="pt-2 border-t border-[#EAE5DC] flex items-center space-x-1.5 text-[11px] text-[#B45309] font-medium">
              <HelpCircle className="w-3.5 h-3.5 shrink-0" />
              <span>Step: Click below to sign out, then sign in with your testing Google account to link this address.</span>
            </div>
          </div>
        ) : (
          <div className="bg-[#FAF8F5] border border-[#EAE5DC] rounded-2xl p-4 text-left space-y-2 text-xs text-[#57534E]">
            <div className="flex items-center space-x-2 font-bold text-[#1C1917]">
              <Building2 className="w-4 h-4 text-[#B45309]" />
              <span>Academic Enrollment Policy</span>
            </div>
            <p className="text-[11px] leading-relaxed text-[#736E65]">
              Access to Student, Faculty, and Administrator dashboards is strictly limited to verified profiles registered in the university database.
              Your Google account is not currently linked to any active academic record.
            </p>
            <div className="pt-2 border-t border-[#EAE5DC] flex items-center space-x-1.5 text-[11px] text-[#B45309] font-medium">
              <HelpCircle className="w-3.5 h-3.5 shrink-0" />
              <span>Please contact the Office of the Registrar to provision your USN or Faculty ID.</span>
            </div>
          </div>
        )}

        {/* Action Controls */}
        <div className="pt-2 grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <button
            type="button"
            onClick={handleManualRefresh}
            disabled={isRefreshing}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-3 rounded-full text-xs font-bold bg-[#111113] hover:bg-black text-white shadow-md transition-all whitespace-nowrap disabled:opacity-60 min-h-[44px]"
          >
            {isRefreshing ? <Loader2 className="w-4 h-4 animate-spin shrink-0" /> : <RefreshCw className="w-4 h-4 shrink-0" />}
            <span>Retry Verification</span>
          </button>
          <button
            type="button"
            onClick={handleSignOut}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-3 rounded-full text-xs font-semibold bg-[#F3EFE7] hover:bg-[#EAE5DC] text-[#44403C] border border-[#EAE5DC] transition-colors whitespace-nowrap min-h-[44px]"
          >
            <LogOut className="w-4 h-4 shrink-0" />
            <span>Sign Out</span>
          </button>
          <Link
            href="/login"
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-3 rounded-full text-xs font-semibold bg-white hover:bg-[#FAF8F5] text-[#736E65] border border-[#EAE5DC] transition-colors whitespace-nowrap min-h-[44px]"
          >
            <ArrowLeft className="w-4 h-4 shrink-0" />
            <span>Back to Login</span>
          </Link>
        </div>
      </div>
    </div>
  );
}
