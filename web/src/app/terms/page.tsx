import React from "react";
import Link from "next/link";
import { FileText, ArrowLeft } from "lucide-react";

export const metadata = {
  title: "Terms of Service | Smart Attendance Platform",
  description: "Terms of Service for Maharaja Institute of Technology Thandavapura Smart Attendance System.",
};

export default function TermsOfServicePage() {
  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-12 space-y-8 text-neutral-800">
      <div className="flex items-center space-x-3">
        <Link
          href="/"
          className="inline-flex items-center text-sm font-medium text-neutral-500 hover:text-neutral-900 transition-colors"
        >
          <ArrowLeft className="w-4 h-4 mr-1" /> Back to Home
        </Link>
      </div>

      <div className="border-b border-neutral-200 pb-6">
        <div className="flex items-center space-x-2 text-blue-600 mb-2">
          <FileText className="w-6 h-6" />
          <span className="text-xs font-bold uppercase tracking-wider">Institutional Operating Agreement</span>
        </div>
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-neutral-900">
          Terms of Service
        </h1>
        <p className="mt-2 text-sm text-neutral-500">
          Last Updated: November 13, 2026 • Maharaja Institute of Technology Thandavapura (MITT)
        </p>
      </div>

      <div className="space-y-6 text-sm sm:text-base leading-relaxed text-neutral-700">
        <section className="space-y-3">
          <h2 className="text-xl font-bold text-neutral-900">1. Acceptance of Terms</h2>
          <p>
            By accessing or using the Smart Attendance Platform (the &quot;Platform&quot;), faculty, administrators, and students of Maharaja Institute of Technology Thandavapura agree to be bound by these institutional terms and applicable college regulations.
          </p>
        </section>

        <section className="space-y-3">
          <h2 className="text-xl font-bold text-neutral-900">2. Permitted Academic Use</h2>
          <p>
            The Platform is provided exclusively for official academic attendance recording, course session governance, VTU attendance computation, and authorized notification delivery. Unauthorized automated access, tampering with edge biometric kiosks, or attempting to spoof identity verifications is strictly prohibited.
          </p>
        </section>

        <section className="space-y-3">
          <h2 className="text-xl font-bold text-neutral-900">3. Google Workspace Integration</h2>
          <p>
            Faculty members utilizing the Academic AI Agent may connect authorized Google accounts to facilitate automated dispatch of attendance records and academic alerts. The system utilizes Google APIs in accordance with the Google API Services User Data Policy, including the Limited Use requirements.
          </p>
        </section>

        <section className="space-y-3">
          <h2 className="text-xl font-bold text-neutral-900">4. Institutional Ownership & Governance</h2>
          <p>
            All academic course rosters, attendance logs, and verification records are institutional property governed by the Department of Computer Science &amp; Engineering (AI &amp; ML), Maharaja Institute of Technology Thandavapura.
          </p>
        </section>

        <section className="space-y-3">
          <h2 className="text-xl font-bold text-neutral-900">5. Contact Information</h2>
          <div className="bg-white rounded-[24px] p-5 border border-[#EAE5DC] text-sm space-y-1.5 shadow-xs">
            <p><strong>Department:</strong> Department of Computer Science &amp; Engineering (AI &amp; ML)</p>
            <p><strong>Institution:</strong> Maharaja Institute of Technology Thandavapura, Mysuru, Karnataka, India</p>
            <p><strong>Administrative Contact:</strong> ops@institution.example.edu</p>
          </div>
        </section>
      </div>
    </div>
  );
}
