"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Navbar } from "@/components/navbar";

export function AppChrome({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const isFullScreenAssistant = pathname === "/faculty/assistant";
  const isWidePortal = Boolean(
    pathname?.startsWith("/faculty") || pathname?.startsWith("/student") || pathname?.startsWith("/admin")
  );

  if (isFullScreenAssistant) {
    return <main className="flex-1 h-[100dvh] w-full overflow-hidden bg-[#141416]">{children}</main>;
  }

  return (
    <>
      <Navbar />
      <main className="flex-1">{children}</main>
      <footer className="border-t border-[#EAE2D3]/85 bg-[#F7F3EB]/92 py-7 text-xs text-[#6E685F]">
        <div className={`${isWidePortal ? "max-w-[1600px]" : "max-w-7xl"} mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-4`}>
          <div className="flex items-center gap-2 font-medium">
            <span className="w-1.5 h-1.5 rounded-full bg-[#C3D28E]" />
            <span>
              &copy; {new Date().getFullYear()} Maharaja Institute of Technology Thandavapura &middot; Dept. of CSE (AI &amp; ML)
            </span>
          </div>
          <div className="flex items-center space-x-6 font-medium">
            <Link href="/privacy" className="hover:text-[#141416] transition-colors underline-offset-4 hover:underline">
              Privacy Policy
            </Link>
            <Link href="/terms" className="hover:text-[#141416] transition-colors underline-offset-4 hover:underline">
              Terms of Service
            </Link>
          </div>
        </div>
      </footer>
    </>
  );
}
