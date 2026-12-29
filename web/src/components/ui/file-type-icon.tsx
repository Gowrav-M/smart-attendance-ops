"use client";

import React from "react";

export interface FileTypeMeta {
  ext: string;
  label: string;
  badgeClass: string;
}

export function getFileTypeMeta(filename: string): FileTypeMeta {
  const clean = (filename || "").split("?")[0].trim().toLowerCase();
  const dotIdx = clean.lastIndexOf(".");
  const ext = dotIdx !== -1 ? clean.slice(dotIdx + 1) : "";

  if (ext === "pdf") {
    return {
      ext: "pdf",
      label: "PDF Document",
      badgeClass: "border-rose-200 bg-rose-50/70 hover:border-rose-400",
    };
  }
  if (["xlsx", "xls"].includes(ext)) {
    return {
      ext: "xlsx",
      label: "Excel Workbook",
      badgeClass: "border-emerald-200 bg-emerald-50/70 hover:border-emerald-500",
    };
  }
  if (ext === "csv") {
    return {
      ext: "csv",
      label: "CSV Spreadsheet",
      badgeClass: "border-emerald-200 bg-emerald-50/70 hover:border-emerald-500",
    };
  }
  if (["docx", "doc"].includes(ext)) {
    return {
      ext: "docx",
      label: "Word Document",
      badgeClass: "border-blue-200 bg-blue-50/70 hover:border-blue-500",
    };
  }
  if (["pptx", "ppt"].includes(ext)) {
    return {
      ext: "pptx",
      label: "PowerPoint Deck",
      badgeClass: "border-orange-200 bg-orange-50/70 hover:border-orange-500",
    };
  }
  if (ext === "py") {
    return {
      ext: "py",
      label: "Python Script",
      badgeClass: "border-amber-200 bg-amber-50/60 hover:border-sky-500",
    };
  }
  if (["png", "jpg", "jpeg", "webp"].includes(ext)) {
    return {
      ext: "img",
      label: "Image File",
      badgeClass: "border-sky-200 bg-sky-50/70 hover:border-sky-400",
    };
  }
  if (["json", "md", "txt"].includes(ext)) {
    return {
      ext: ext,
      label: ext === "json" ? "JSON Data" : ext === "md" ? "Markdown Doc" : "Text Document",
      badgeClass: "border-[#E2D8C7] bg-[#FAF6EE] hover:border-[#141416]",
    };
  }
  return {
    ext: ext || "file",
    label: ext ? `${ext.toUpperCase()} File` : "Attachment",
    badgeClass: "border-[#E2D8C7] bg-[#FAF6EE] hover:border-[#141416]",
  };
}

export function FileTypeIcon({
  filename,
  className = "w-7 h-7",
}: {
  filename: string;
  className?: string;
}) {
  const { ext } = getFileTypeMeta(filename);

  // Adobe Acrobat / PDF Crimson Document App Icon
  if (ext === "pdf") {
    return (
      <svg viewBox="0 0 36 36" className={`${className} shrink-0`} aria-hidden="true">
        <rect x="3" y="2" width="26" height="32" rx="5" fill="#FFFFFF" stroke="#DC2626" strokeWidth="1.6" />
        <path d="M21 2v7a2 2 0 0 0 2 2h6" fill="#FEE2E2" stroke="#DC2626" strokeWidth="1.4" strokeLinejoin="round" />
        <rect x="6" y="15" width="27" height="13" rx="3.5" fill="#DC2626" />
        <text
          x="19.5"
          y="24.5"
          textAnchor="middle"
          fill="#FFFFFF"
          fontSize="8.8"
          fontWeight="800"
          fontFamily="ui-sans-serif, system-ui, sans-serif"
          letterSpacing="0.5"
        >
          PDF
        </text>
      </svg>
    );
  }

  // Microsoft Excel / CSV Emerald Sheet App Icon
  if (ext === "xlsx" || ext === "csv") {
    return (
      <svg viewBox="0 0 36 36" className={`${className} shrink-0`} aria-hidden="true">
        <rect x="9" y="3" width="24" height="30" rx="4" fill="#21A366" />
        <rect x="21" y="3" width="12" height="15" rx="2" fill="#33C481" />
        <rect x="9" y="18" width="12" height="15" rx="2" fill="#185C37" />
        <rect x="21" y="18" width="12" height="15" rx="2" fill="#107C41" />
        <rect x="2" y="9" width="18" height="18" rx="3.5" fill="#107C41" stroke="#FFFFFF" strokeWidth="1.3" />
        {ext === "csv" ? (
          <text
            x="11"
            y="21"
            textAnchor="middle"
            fill="#FFFFFF"
            fontSize="6.4"
            fontWeight="800"
            fontFamily="ui-sans-serif, system-ui, sans-serif"
          >
            CSV
          </text>
        ) : (
          <path
            d="M7.4 13.5l3.6 4.5-3.6 4.5M14.6 13.5L11 18l3.6 4.5"
            stroke="#FFFFFF"
            strokeWidth="2.1"
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
        )}
      </svg>
    );
  }

  // Microsoft Word Blue Document App Icon
  if (ext === "docx") {
    return (
      <svg viewBox="0 0 36 36" className={`${className} shrink-0`} aria-hidden="true">
        <rect x="9" y="3" width="24" height="30" rx="4" fill="#41A5EE" />
        <rect x="9" y="11" width="24" height="8" fill="#2B7CD3" />
        <rect x="9" y="19" width="24" height="14" rx="2" fill="#185ABD" />
        <rect x="2" y="9" width="18" height="18" rx="3.5" fill="#185ABD" stroke="#FFFFFF" strokeWidth="1.3" />
        <path
          d="M6.3 13.5l2 8.5 2.7-6 2.7 6 2-8.5"
          stroke="#FFFFFF"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        />
      </svg>
    );
  }

  // Microsoft PowerPoint Coral Slide App Icon
  if (ext === "pptx") {
    return (
      <svg viewBox="0 0 36 36" className={`${className} shrink-0`} aria-hidden="true">
        <circle cx="21" cy="18" r="13" fill="#D24726" />
        <path d="M21 5A13 13 0 0 1 34 18H21V5z" fill="#F3704B" />
        <rect x="2" y="9" width="18" height="18" rx="3.5" fill="#C43E1C" stroke="#FFFFFF" strokeWidth="1.3" />
        <text
          x="11"
          y="21.5"
          textAnchor="middle"
          fill="#FFFFFF"
          fontSize="10"
          fontWeight="800"
          fontFamily="ui-sans-serif, system-ui, sans-serif"
        >
          P
        </text>
      </svg>
    );
  }

  // Official Python Blue + Gold Two-Tone Emblem
  if (ext === "py") {
    return (
      <svg viewBox="0 0 36 36" className={`${className} shrink-0`} aria-hidden="true">
        <rect x="2" y="2" width="32" height="32" rx="8" fill="#141416" />
        <path
          d="M17.8 7.5c-4.3 0-4 1.9-4 1.9v2h4.1v.6H11.5s-3-.3-3 4.3 2.6 4.4 2.6 4.4h1.6v-2.1s-.1-2.6 2.5-2.6h4.4s2.5 0 2.5-2.4v-4s.4-2.1-4.3-2.1zm-2.3 1.2a.8.8 0 1 1 0 1.6.8.8 0 0 1 0-1.6z"
          fill="#3776AB"
        />
        <path
          d="M18.2 28.5c4.3 0 4-1.9 4-1.9v-2h-4.1V24h6.4s3 .3 3-4.3-2.6-4.4-2.6-4.4h-1.6v2.1s.1 2.6-2.5 2.6h-4.4s-2.5 0-2.5 2.4v4s-.4 2.1 4.3 2.1zm2.3-1.2a.8.8 0 1 1 0-1.6.8.8 0 0 1 0 1.6z"
          fill="#FFD43B"
        />
      </svg>
    );
  }

  // Image File Sky Badge
  if (ext === "img") {
    return (
      <svg viewBox="0 0 36 36" className={`${className} shrink-0`} aria-hidden="true">
        <rect x="3" y="5" width="30" height="26" rx="5" fill="#A7C7EA" stroke="#13263A" strokeWidth="1.4" />
        <circle cx="12" cy="13" r="3" fill="#F3D66B" />
        <path d="M6 27l7.5-8 5.5 5 5-6 6 9H6z" fill="#13263A" opacity="0.82" />
      </svg>
    );
  }

  // Generic Document / JSON / Markdown / TXT Badge
  return (
    <svg viewBox="0 0 36 36" className={`${className} shrink-0`} aria-hidden="true">
      <rect x="4" y="3" width="28" height="30" rx="5" fill="#141416" />
      <rect x="9" y="10" width="18" height="2.4" rx="1.2" fill="#F3D66B" />
      <rect x="9" y="16" width="14" height="2.2" rx="1.1" fill="#FFFFFF" opacity="0.7" />
      <rect x="9" y="22" width="18" height="7" rx="2" fill="#FFFFFF" opacity="0.14" />
      <text
        x="18"
        y="27.3"
        textAnchor="middle"
        fill="#FFFFFF"
        fontSize="5.8"
        fontWeight="700"
        fontFamily="ui-monospace, monospace"
      >
        {(ext || "DOC").toUpperCase().slice(0, 4)}
      </text>
    </svg>
  );
}
