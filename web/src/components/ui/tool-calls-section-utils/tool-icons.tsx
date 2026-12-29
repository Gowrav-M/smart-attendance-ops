/* eslint-disable @next/next/no-img-element */
"use client";

import React, { ReactNode } from "react";

export interface IconDimensions {
  width?: number;
  height?: number;
  className?: string;
}

/**
 * Format raw tool names into human-readable labels
 * (e.g. "gmail_send_email" -> "Send Email")
 */
export function formatToolName(toolName: string): string {
  if (!toolName) return "Tool Action";

  // Clean common prefixes
  const cleaned = toolName
    .replace(/^academic_|^mcp_|^bridge_|^kiosk_|^local_/, "")
    .replace(/_/g, " ");

  // Capitalize words
  return cleaned
    .split(" ")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
    .join(" ");
}

/**
 * Authentic full-color brand and tool category SVG icons
 */
export function getToolCategoryIcon(
  category: string,
  dimensions: IconDimensions = { width: 20, height: 20 },
  customIconUrl?: string
): ReactNode {
  const w = dimensions.width || 20;
  const h = dimensions.height || 20;
  const cat = (category || "").toLowerCase().trim();

  if (customIconUrl) {
    return (
      <img
        src={customIconUrl}
        alt={category}
        width={w}
        height={h}
        className="rounded-md object-contain shrink-0"
      />
    );
  }

  // 1. GMAIL (Official Multi-Color Google Mail SVG)
  if (cat.includes("gmail") || cat.includes("mail") || cat.includes("email")) {
    return (
      <div className="p-1 rounded-lg bg-white shadow-2xs border border-[#EAE5DC] flex items-center justify-center shrink-0">
        <svg width={w} height={h} viewBox="0 0 24 24" fill="none">
          <path
            d="M2 6C2 4.89543 2.89543 4 4 4H20C21.1046 4 22 4.89543 22 6V18C22 19.1046 21.1046 20 20 20H4C2.89543 20 2 19.1046 2 18V6Z"
            fill="#F2F2F2"
          />
          <path
            d="M20 4H18V12L12 7.5L6 12V4H4C2.89543 4 2 4.89543 2 6V7L12 14.5L22 7V6C22 4.89543 21.1046 4 20 4Z"
            fill="#EA4335"
          />
          <path
            d="M2 18C2 19.1046 2.89543 20 4 20H6V10.5L2 7.5V18Z"
            fill="#4285F4"
          />
          <path
            d="M22 18C22 19.1046 21.1046 20 20 20H18V10.5L22 7.5V18Z"
            fill="#34A853"
          />
          <path
            d="M18 4V10.5L12 6L6 10.5V4H18Z"
            fill="#FBBC04"
          />
        </svg>
      </div>
    );
  }

  // 2. GOOGLE CALENDAR (Official Google Calendar Blue Tile SVG)
  if (cat.includes("calendar") || cat.includes("schedule") || cat.includes("timetable")) {
    return (
      <div className="p-1 rounded-lg bg-white shadow-2xs border border-[#EAE5DC] flex items-center justify-center shrink-0">
        <svg width={w} height={h} viewBox="0 0 24 24" fill="none">
          <rect width="24" height="24" rx="5" fill="#4285F4" />
          <rect x="3" y="7" width="18" height="14" rx="2" fill="#FFFFFF" />
          <path d="M7 3V6M17 3V6" stroke="#4285F4" strokeWidth="2" strokeLinecap="round" />
          <text
            x="12"
            y="17"
            fontFamily="sans-serif"
            fontSize="10"
            fontWeight="bold"
            fill="#4285F4"
            textAnchor="middle"
          >
            31
          </text>
        </svg>
      </div>
    );
  }

  // 3. GOOGLE FORMS (Official Google Forms Purple SVG)
  if (cat.includes("form") || cat.includes("google_forms") || cat.includes("survey")) {
    return (
      <div className="p-1 rounded-lg bg-white shadow-2xs border border-[#EAE5DC] flex items-center justify-center shrink-0">
        <svg width={w} height={h} viewBox="0 0 24 24" fill="none">
          <rect width="24" height="24" rx="5" fill="#7248B9" />
          <path d="M7 8H17M7 12H17M7 16H13" stroke="#FFFFFF" strokeWidth="2" strokeLinecap="round" />
          <circle cx="5" cy="8" r="1" fill="#FFFFFF" />
          <circle cx="5" cy="12" r="1" fill="#FFFFFF" />
          <circle cx="5" cy="16" r="1" fill="#FFFFFF" />
        </svg>
      </div>
    );
  }

  // 4. GOOGLE SHEETS / EXCEL (Official Emerald Spreadsheet SVG)
  if (cat.includes("sheet") || cat.includes("csv") || cat.includes("excel")) {
    return (
      <div className="p-1 rounded-lg bg-white shadow-2xs border border-[#EAE5DC] flex items-center justify-center shrink-0">
        <svg width={w} height={h} viewBox="0 0 24 24" fill="none">
          <rect width="24" height="24" rx="5" fill="#0F9D58" />
          <path d="M6 7H18V17H6V7Z" fill="#FFFFFF" fillOpacity="0.2" />
          <path d="M12 7V17M6 12H18" stroke="#FFFFFF" strokeWidth="1.5" />
          <rect x="6" y="7" width="12" height="10" stroke="#FFFFFF" strokeWidth="1.5" />
        </svg>
      </div>
    );
  }

  // 5. CLASSROOM CAMERA KIOSK / BIOMETRICS (Dual-Tone Blue & Slate Hardware Lens SVG)
  if (cat.includes("camera") || cat.includes("kiosk") || cat.includes("hardware") || cat.includes("biometric") || cat.includes("face")) {
    return (
      <div className="p-1 rounded-lg bg-white shadow-2xs border border-[#EAE5DC] flex items-center justify-center shrink-0">
        <svg width={w} height={h} viewBox="0 0 24 24" fill="none">
          <rect width="24" height="24" rx="5" fill="#18181B" />
          <circle cx="12" cy="13" r="5" stroke="#38BDF8" strokeWidth="2" />
          <circle cx="12" cy="13" r="2.5" fill="#38BDF8" />
          <path d="M7 9L8.5 7H15.5L17 9H20C20.5523 9 21 9.44772 21 10V18C21 18.5523 20.5523 19 20 19H4C3.44772 19 3 18.5523 3 18V10C3 9.44772 3.44772 9 4 9H7Z" stroke="#FFFFFF" strokeWidth="1.5" />
          <circle cx="17.5" cy="11.5" r="0.75" fill="#E11D48" />
        </svg>
      </div>
    );
  }

  // 6. SUPABASE / DATABASE / POSTGRES (Real Emerald Supabase Lightning Bolt SVG)
  if (cat.includes("supabase") || cat.includes("db") || cat.includes("database") || cat.includes("sql") || cat.includes("postgres")) {
    return (
      <div className="p-1 rounded-lg bg-white shadow-2xs border border-[#EAE5DC] flex items-center justify-center shrink-0">
        <svg width={w} height={h} viewBox="0 0 24 24" fill="none">
          <rect width="24" height="24" rx="5" fill="#1E293B" />
          <path
            d="M13.5 3.5L4.5 14.5H11.5L10.5 20.5L19.5 9.5H12.5L13.5 3.5Z"
            fill="url(#supabase_gradient)"
          />
          <defs>
            <linearGradient id="supabase_gradient" x1="4.5" y1="3.5" x2="19.5" y2="20.5" gradientUnits="userSpaceOnUse">
              <stop stopColor="#3ECF8E" />
              <stop offset="1" stopColor="#00E699" />
            </linearGradient>
          </defs>
        </svg>
      </div>
    );
  }

  // 7. PYTHON / CODE ANALYSIS / EXECUTOR (Real Dual-Snake Python SVG)
  if (cat.includes("python") || cat.includes("executor") || cat.includes("code") || cat.includes("analysis")) {
    return (
      <div className="p-1 rounded-lg bg-white shadow-2xs border border-[#EAE5DC] flex items-center justify-center shrink-0">
        <svg width={w} height={h} viewBox="0 0 24 24" fill="none">
          <path
            d="M11.9 2C8.6 2 8.8 3.4 8.8 3.4L8.8 4.9H12.2V5.4H5.6C4.2 5.4 3 6.6 3 8.1C3 9.8 3.9 10.7 5.4 10.7H6.5V9.1C6.5 7.4 7.9 6 9.6 6H13.1C14.5 6 15.6 4.9 15.6 3.5C15.6 2.1 14.4 2 11.9 2ZM10.5 3.3C10.9 3.3 11.2 3.6 11.2 4C11.2 4.4 10.9 4.7 10.5 4.7C10.1 4.7 9.8 4.4 9.8 4C9.8 3.6 10.1 3.3 10.5 3.3Z"
            fill="#3776AB"
          />
          <path
            d="M12.1 22C15.4 22 15.2 20.6 15.2 20.6L15.2 19.1H11.8V18.6H18.4C19.8 18.6 21 17.4 21 15.9C21 14.2 20.1 13.3 18.6 13.3H17.5V14.9C17.5 16.6 16.1 18 14.4 18H10.9C9.5 18 8.4 19.1 8.4 20.5C8.4 21.9 9.6 22 12.1 22ZM13.5 20.7C13.1 20.7 12.8 20.4 12.8 20C12.8 19.6 13.1 19.3 13.5 19.3C13.9 19.3 14.2 19.6 14.2 20C14.2 20.4 13.9 20.7 13.5 20.7Z"
            fill="#FFD43B"
          />
        </svg>
      </div>
    );
  }

  // 8. SEARCH / BROWSER / WEB (Multi-Color Search Lens SVG)
  if (cat.includes("search") || cat.includes("web") || cat.includes("browser") || cat.includes("lookup")) {
    return (
      <div className="p-1 rounded-lg bg-white shadow-2xs border border-[#EAE5DC] flex items-center justify-center shrink-0">
        <svg width={w} height={h} viewBox="0 0 24 24" fill="none">
          <circle cx="11" cy="11" r="7" stroke="#4285F4" strokeWidth="2.5" />
          <path d="M16 16L21 21" stroke="#EA4335" strokeWidth="2.5" strokeLinecap="round" />
        </svg>
      </div>
    );
  }

  // 9. SLACK (Official 4-Color Slack Droplets SVG)
  if (cat.includes("slack")) {
    return (
      <div className="p-1 rounded-lg bg-white shadow-2xs border border-[#EAE5DC] flex items-center justify-center shrink-0">
        <svg width={w} height={h} viewBox="0 0 24 24" fill="none">
          <path d="M6 15a2 2 0 1 0-2-2v2h2zm1 0a2 2 0 1 0 4 0v-5a2 2 0 1 0-4 0v5z" fill="#E01E5A" />
          <path d="M9 6a2 2 0 1 0-2 2h2V6zm0 1a2 2 0 1 0 0 4h5a2 2 0 1 0 0-4H9z" fill="#36C5F0" />
          <path d="M18 9a2 2 0 1 0 2 2v-2h-2zm-1 0a2 2 0 1 0-4 0v5a2 2 0 1 0 4 0V9z" fill="#2EB67D" />
          <path d="M15 18a2 2 0 1 0 2-2h-2v2zm0-1a2 2 0 1 0 0-4h-5a2 2 0 1 0 0 4h5z" fill="#ECB22E" />
        </svg>
      </div>
    );
  }

  // 10. GITHUB / SOURCE CODE (GitHub Octocat Invert SVG)
  if (cat.includes("github") || cat.includes("git")) {
    return (
      <div className="p-1 rounded-lg bg-[#24292F] shadow-2xs border border-zinc-700 flex items-center justify-center shrink-0">
        <svg width={w} height={h} viewBox="0 0 24 24" fill="#FFFFFF">
          <path
            fillRule="evenodd"
            clipRule="evenodd"
            d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"
          />
        </svg>
      </div>
    );
  }

  // 11. DEFAULT ACADEMIC INTELLIGENCE / MCP TOOL (Gold Shield with Star SVG)
  return (
    <div className="p-1 rounded-lg bg-[#FAF8F5] shadow-2xs border border-[#EAE5DC] flex items-center justify-center shrink-0">
      <svg width={w} height={h} viewBox="0 0 24 24" fill="none">
        <rect width="24" height="24" rx="5" fill="#18181B" />
        <path d="M12 4L4 7V12C4 16.5 7.5 20 12 21C16.5 20 20 16.5 20 12V7L12 4Z" stroke="#FFC837" strokeWidth="1.5" />
        <path d="M12 8L13.2 10.8L16 11.2L14 13.1L14.5 16L12 14.5L9.5 16L10 13.1L8 11.2L10.8 10.8L12 8Z" fill="#FFC837" />
      </svg>
    </div>
  );
}
