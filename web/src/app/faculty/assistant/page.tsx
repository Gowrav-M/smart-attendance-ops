"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { ProtectedRoute } from "@/components/protected-route";
import { HermesAssistantDrawer } from "@/components/hermes-assistant-drawer";
import { useAuth } from "@/lib/auth-context";

const COURSE_OPTIONS = [
  "BCS 501",
  "BCS 502",
  "BCS 503",
  "BAI515A",
  "BCS508",
  "BRMK557",
  "BAIL 504",
  "BAI586",
  "TRAIN501",
  "BPEK559",
  "NPTEL501",
];

export default function FacultyAssistantWorkstationPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [activeCourse, setActiveCourse] = useState("BCS 501");

  return (
    <ProtectedRoute allowedRoles={["FACULTY", "HOD", "ADMIN", "SYSTEM"]}>
      <div className="h-[100dvh] w-full bg-[#141416] text-slate-100 flex flex-col overflow-hidden">
        {/* Edge-to-Edge Fullscreen Assistant Canvas with Single Unified Header */}
        <div className="flex-1 min-h-0 w-full flex flex-col">
          <HermesAssistantDrawer
            embedded={true}
            fullScreen={true}
            currentFacultyId={user?.employeeCode || user?.id || "faculty"}
            currentFacultyName={user?.fullName || "Faculty Coordinator"}
            callerEmail={user?.email}
            userRole={user?.role || "FACULTY"}
            activeCourseCode={activeCourse}
            activeSection="5A"
            courseOptions={COURSE_OPTIONS}
            onCourseChange={setActiveCourse}
            onBack={() => router.push("/faculty")}
          />
        </div>
      </div>
    </ProtectedRoute>
  );
}
