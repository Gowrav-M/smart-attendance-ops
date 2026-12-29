import React from "react";
import Link from "next/link";

export default function Custom404() {
  return (
    <div style={{ minHeight: "100vh", backgroundColor: "#FAF8F5", color: "#1C1917", fontFamily: "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" }}>
      {/* Institutional Top Navigation Bar */}
      <header style={{ backgroundColor: "#FFFFFF", borderBottom: "1px solid #EAE5DC", padding: "16px 24px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <Link href="/" style={{ display: "flex", alignItems: "center", gap: "10px", textDecoration: "none", color: "inherit" }}>
          <div style={{ width: "36px", height: "36px", borderRadius: "10px", backgroundColor: "#224A16", color: "#FFFFFF", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 900, fontSize: "14px" }}>
            MIT
          </div>
          <div>
            <div style={{ fontWeight: 800, fontSize: "14px", color: "#1C1917", lineHeight: 1.2 }}>
              MIT Thandavapura
            </div>
            <div style={{ fontSize: "10px", color: "#78716C", letterSpacing: "0.02em" }}>
              Smart Attendance Cloud &bull; CSE (AI & ML)
            </div>
          </div>
        </Link>

        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <Link href="/faculty" style={{ padding: "6px 14px", borderRadius: "9999px", backgroundColor: "#FAF8F5", border: "1px solid #EAE5DC", fontSize: "12px", fontWeight: 600, color: "#1C1917", textDecoration: "none" }}>
            Faculty
          </Link>
          <Link href="/student" style={{ padding: "6px 14px", borderRadius: "9999px", backgroundColor: "#FAF8F5", border: "1px solid #EAE5DC", fontSize: "12px", fontWeight: 600, color: "#1C1917", textDecoration: "none" }}>
            Student
          </Link>
          <Link href="/login" style={{ padding: "6px 14px", borderRadius: "9999px", backgroundColor: "#18181B", color: "#FFFFFF", fontSize: "12px", fontWeight: 600, textDecoration: "none" }}>
            Sign In
          </Link>
        </div>
      </header>

      {/* Main 404 Recovery Content */}
      <main style={{ maxWidth: "800px", margin: "0 auto", padding: "64px 24px", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", textAlign: "center" }}>
        <div style={{ display: "inline-flex", alignItems: "center", gap: "6px", padding: "6px 14px", borderRadius: "9999px", backgroundColor: "#FFFFFF", border: "1px solid #EAE5DC", fontSize: "12px", fontWeight: 600, color: "#78716C", marginBottom: "20px" }}>
          <span style={{ color: "#224A16", fontWeight: 800 }}>☤</span>
          <span>HTTP 404 &bull; Academic Route Recovery</span>
        </div>

        <h1 style={{ fontSize: "40px", fontWeight: 900, color: "#1C1917", margin: "0 0 12px 0", letterSpacing: "-0.025em" }}>
          Page Not Located
        </h1>

        <p style={{ maxWidth: "520px", fontSize: "14px", color: "#57534E", lineHeight: 1.6, margin: "0 0 36px 0" }}>
          The requested URL, lecture session, or registry path could not be found within the MIT Thandavapura Department of CSE (AI & ML) Smart Attendance platform.
        </p>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "16px", maxWidth: "700px", width: "100%" }}>
          <Link href="/faculty" style={{ padding: "20px", borderRadius: "16px", backgroundColor: "#FFFFFF", border: "1px solid #EAE5DC", textDecoration: "none", color: "inherit", textAlign: "left", boxShadow: "0 1px 3px rgba(0,0,0,0.04)", transition: "border-color 0.15s" }}>
            <div style={{ width: "36px", height: "36px", borderRadius: "10px", backgroundColor: "#EFF7EB", color: "#224A16", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 700, marginBottom: "12px" }}>
              📖
            </div>
            <div style={{ fontWeight: 700, fontSize: "14px", color: "#1C1917", marginBottom: "4px" }}>Faculty Portal</div>
            <div style={{ fontSize: "11px", color: "#78716C", lineHeight: 1.4 }}>Live attendance records, student shortage reports, and Academic AI Agent.</div>
          </Link>
          <Link href="/student" style={{ padding: "20px", borderRadius: "16px", backgroundColor: "#FFFFFF", border: "1px solid #EAE5DC", textDecoration: "none", color: "inherit", textAlign: "left", boxShadow: "0 1px 3px rgba(0,0,0,0.04)", transition: "border-color 0.15s" }}>
            <div style={{ width: "36px", height: "36px", borderRadius: "10px", backgroundColor: "#FAF8F5", color: "#224A16", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 700, marginBottom: "12px" }}>
              🎓
            </div>
            <div style={{ fontWeight: 700, fontSize: "14px", color: "#1C1917", marginBottom: "4px" }}>Student Portal</div>
            <div style={{ fontSize: "11px", color: "#78716C", lineHeight: 1.4 }}>Subject-wise attendance percentages, IA marks, and VTU compliance status.</div>
          </Link>
          <Link href="/login" style={{ padding: "20px", borderRadius: "16px", backgroundColor: "#FFFFFF", border: "1px solid #EAE5DC", textDecoration: "none", color: "inherit", textAlign: "left", boxShadow: "0 1px 3px rgba(0,0,0,0.04)", transition: "border-color 0.15s" }}>
            <div style={{ width: "36px", height: "36px", borderRadius: "10px", backgroundColor: "#F5F2EB", color: "#1C1917", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 700, marginBottom: "12px" }}>
              🔐
            </div>
            <div style={{ fontWeight: 700, fontSize: "14px", color: "#1C1917", marginBottom: "4px" }}>Portal Sign In</div>
            <div style={{ fontSize: "11px", color: "#78716C", lineHeight: 1.4 }}>Institutional Google Workspace or password authentication.</div>
          </Link>
        </div>
      </main>
    </div>
  );
}
