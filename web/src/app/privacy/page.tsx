import React from "react";
import Link from "next/link";
import { ShieldCheck, ArrowLeft } from "lucide-react";

export const metadata = {
  title: "Privacy Policy | Smart Attendance Platform",
  description: "Privacy Policy and Data Protection Framework for Maharaja Institute of Technology Thandavapura Smart Attendance System.",
};

export default function PrivacyPolicyPage() {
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
        <div className="flex items-center space-x-2 text-emerald-600 mb-2">
          <ShieldCheck className="w-6 h-6" />
          <span className="text-xs font-bold uppercase tracking-wider">Institutional Data Governance</span>
        </div>
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-neutral-900">
          Privacy Policy
        </h1>
        <p className="mt-2 text-sm text-neutral-500">
          Last Updated: November 13, 2026 • Maharaja Institute of Technology Thandavapura (MITT)
        </p>
      </div>

      <div className="space-y-6 text-sm sm:text-base leading-relaxed text-neutral-700">
        <section className="space-y-3">
          <h2 className="text-xl font-bold text-neutral-900">1. Overview & Institutional Purpose</h2>
          <p>
            The Smart Attendance Platform is an educational operations system developed for Maharaja Institute of Technology Thandavapura (Department of Computer Science & Engineering (AI & ML)). This policy explains how student and faculty data is handled, stored, and protected in compliance with institutional guidelines and VTU statutory requirements.
          </p>
        </section>

        <section className="space-y-3">
          <h2 className="text-xl font-bold text-neutral-900">2. Biometric Data & Edge Processing</h2>
          <p>
            Biometric verification operates on a <strong>zero-raw-image leakage</strong> architecture. Facial feature extraction occurs strictly at the local classroom edge kiosk using one-way 128-dimensional mathematical vector embeddings. Raw video frames or facial imagery are never stored permanently, transmitted across public networks, or uploaded to third-party cloud infrastructure. All enrolled reference embeddings are protected with local DPAPI/AES-256 encryption.
          </p>
        </section>

        <section className="space-y-3">
          <h2 className="text-xl font-bold text-neutral-900">3. Google Workspace & OAuth Integration</h2>
          <p>
            Our application integrates with Google Workspace APIs solely to assist faculty and administrators with official academic workflows:
          </p>
          <ul className="list-disc pl-5 space-y-2">
            <li>
              <strong>Google Forms API (Scope: <code className="text-xs bg-neutral-100 px-1 py-0.5 rounded font-mono">https://www.googleapis.com/auth/forms.body</code>):</strong> Used exclusively to dynamically generate classroom attendance dispute intake forms, structured survey instruments, and collect student verification responses for audit review.
            </li>
            <li>
              <strong>Gmail Send / Modify (Scope: <code className="text-xs bg-neutral-100 px-1 py-0.5 rounded font-mono">https://www.googleapis.com/auth/gmail.send</code>, <code className="text-xs bg-neutral-100 px-1 py-0.5 rounded font-mono">https://www.googleapis.com/auth/gmail.modify</code>):</strong> Used exclusively by authorized faculty to dispatch official academic attendance shortage warnings and IA notifications to registered student institutional email addresses.
            </li>
            <li>
              <strong>Google Drive & Calendar:</strong> Used to archive formal attendance spreadsheets/reports and reconcile course timetable events.
            </li>
            <li>
              <strong>Strict Non-Sharing & Limited Use:</strong> Google user data is never used for advertising, transferred to third-party data brokers, or repurposed for artificial intelligence foundation model training. All data access complies strictly with Google API Services User Data Policy, including Limited Use requirements.
            </li>
          </ul>
        </section>

        <section className="space-y-3">
          <h2 className="text-xl font-bold text-neutral-900">4. Academic Records & Retention</h2>
          <p>
            Attendance logs, course session timestamps, and student USN registries are stored in secure cloud database instances in India (<code className="text-xs bg-neutral-100 px-1 py-0.5 rounded font-mono">ap-south-1</code>) and synchronized via durable offline WAL outboxes. Data is retained strictly for the duration of the student&apos;s academic semester and degree program.
          </p>
        </section>

        <section className="space-y-3">
          <h2 className="text-xl font-bold text-neutral-900">5. Developer & Administrator Contact</h2>
          <p>
            For privacy inquiries, data access requests, or verification questions regarding this system:
          </p>
          <div className="bg-white rounded-[24px] p-5 border border-[#EAE5DC] text-sm space-y-1.5 shadow-xs">
            <p><strong>Institution:</strong> Maharaja Institute of Technology Thandavapura</p>
            <p><strong>Department:</strong> Department of Computer Science &amp; Engineering (AI &amp; ML)</p>
            <p><strong>Developer / Operator Contact:</strong> ops@institution.example.edu</p>
            <p><strong>Platform:</strong> attendance.gowrav.tech</p>
          </div>
        </section>
      </div>
    </div>
  );
}
