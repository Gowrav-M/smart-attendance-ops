"use client";

import React, { useEffect } from "react";
import { useRouter, usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { UserRole } from "@/lib/types";
import { ShieldAlert, ArrowRight, LogOut, Loader2 } from "lucide-react";
import Link from "next/link";

interface ProtectedRouteProps {
  children: React.ReactNode;
  allowedRoles: UserRole[];
}

export function ProtectedRoute({ children, allowedRoles }: ProtectedRouteProps) {
  const { user, role, isLoading, isUnprovisioned, signOut } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  const isAuthorized = role ? allowedRoles.includes(role) : false;

  useEffect(() => {
    if (!isLoading) {
      if (isUnprovisioned) {
        router.replace("/unprovisioned");
      } else if (!user) {
        const loginBase = pathname?.startsWith("/admin") ? "/admin/login" : "/login";
        router.replace(`${loginBase}?redirect=${encodeURIComponent(pathname || "")}`);
      } else if (!isAuthorized) {
        const recommendedPath =
          role === "STUDENT" ? "/student" : role === "FACULTY" ? "/faculty" : "/admin";
        router.replace(recommendedPath);
      }
    }
  }, [user, role, isAuthorized, isLoading, isUnprovisioned, router, pathname]);

  if (isLoading) {
    return (
      <div className="min-h-[60vh] flex flex-col items-center justify-center space-y-4">
        <Loader2 className="w-8 h-8 text-[#18181B] animate-spin" />
        <p className="text-xs text-[#736E65] font-medium">Verifying cloud credentials & permissions...</p>
      </div>
    );
  }

  if (!user) {
    return null; // Will redirect via useEffect
  }

  if (!isAuthorized) {
    const recommendedPath =
      role === "STUDENT" ? "/student" : role === "FACULTY" ? "/faculty" : "/admin";

    return (
      <div className="max-w-md mx-auto my-16 p-8 bg-white border border-[#EAE5DC] rounded-[32px] text-center space-y-6 shadow-xl shadow-stone-900/5">
        <div className="w-14 h-14 rounded-2xl bg-[#FEF8E8] border border-[#F6E3B4] text-[#B45309] flex items-center justify-center mx-auto shadow-sm">
          <ShieldAlert className="w-7 h-7" />
        </div>
        <div className="space-y-2">
          <h2 className="text-xl font-bold text-[#1C1917] tracking-tight">Access Restricted</h2>
          <p className="text-xs text-[#736E65] leading-relaxed">
            You are signed in as <strong className="text-[#1C1917]">{user.fullName}</strong> with role{" "}
            <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-[#F3EFE7] text-[#1C1917] border border-[#EAE5DC]">
              {user.role}
            </span>
            . This portal requires authorization from{" "}
            <span className="font-semibold text-[#1C1917]">{allowedRoles.join(" / ")}</span>.
          </p>
        </div>

        <div className="pt-2 flex flex-col sm:flex-row items-center justify-center gap-3">
          <Link
            href={recommendedPath}
            className="w-full sm:w-auto inline-flex items-center justify-center space-x-2 px-5 py-2.5 rounded-full text-xs font-semibold bg-[#18181B] hover:bg-black text-white transition-all shadow-md hover:scale-[1.02]"
          >
            <span>Go to Your Portal</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
          <button
            onClick={() => signOut()}
            className="w-full sm:w-auto inline-flex items-center justify-center space-x-2 px-5 py-2.5 rounded-full text-xs font-semibold bg-[#F3EFE7] hover:bg-[#EAE5DC] text-[#44403C] transition-all border border-[#EAE5DC]"
          >
            <LogOut className="w-4 h-4" />
            <span>Sign Out</span>
          </button>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
