"use client";

import React from "react";

export interface CompactMarkdownProps {
  content: unknown;
  className?: string;
}

export function CompactMarkdown({ content, className = "" }: CompactMarkdownProps) {
  if (content === null || content === undefined) {
    return <span className="text-zinc-400 italic text-xs">No output</span>;
  }

  let formattedText = "";
  if (typeof content === "object") {
    try {
      formattedText = JSON.stringify(content, null, 2);
    } catch {
      formattedText = String(content);
    }
  } else {
    formattedText = String(content);
  }

  // If it's formatted JSON or multiline code
  const isCodeOrJson =
    formattedText.trim().startsWith("{") ||
    formattedText.trim().startsWith("[") ||
    formattedText.includes("\n");

  if (isCodeOrJson) {
    return (
      <pre
        className={`text-[11px] font-mono leading-relaxed bg-zinc-900/90 text-zinc-200 p-2.5 rounded-md overflow-x-auto max-h-60 border border-zinc-800 ${className}`}
      >
        <code>{formattedText}</code>
      </pre>
    );
  }

  return (
    <div
      className={`text-xs text-zinc-700 dark:text-zinc-300 leading-normal break-words ${className}`}
    >
      {formattedText}
    </div>
  );
}
