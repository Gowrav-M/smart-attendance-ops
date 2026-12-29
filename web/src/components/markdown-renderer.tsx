"use client";

import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Check, Copy, ExternalLink } from "lucide-react";

interface MarkdownRendererProps {
  content: string;
  theme?: "dark" | "light";
}

function extractPlainText(node: React.ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(extractPlainText).join("");
  if (React.isValidElement(node)) {
    const props = node.props as { children?: React.ReactNode };
    return extractPlainText(props.children);
  }
  return "";
}

const SEMANTIC_SPLIT_RE =
  /(\b\d{1,3}(?:\.\d+)?%|\b4MN\d{2}[A-Z]{2}\d{3}\b|\b(?:PRESENT|COMPLIANT|ELIGIBLE|APPROVED|SUCCESSFULLY_SENT|CONDONATION|PENDING|ABSENT|SHORTAGE|CRITICAL|CONFLICT|REJECTED)\b)/gi;

function SemanticTextFragment({ text, isLight }: { text: string; isLight: boolean }) {
  const parts = text.split(SEMANTIC_SPLIT_RE);
  if (parts.length <= 1) return <>{text}</>;

  return (
    <>
      {parts.map((part, idx) => {
        if (!part) return null;

        // Attendance Percentage Badge (VTU Threshold Contrast: >=85% Sage, 75-84.9% Butter Yellow, <75% Rose)
        if (/^\d{1,3}(?:\.\d+)?%$/.test(part)) {
          const pct = parseFloat(part);
          let cls = isLight
            ? "bg-[#C3D28E]/45 text-[#212B10] border-[#9BB060]/60"
            : "bg-[#C3D28E]/20 text-[#C3D28E] border-[#C3D28E]/40";
          if (pct < 75) {
            cls = isLight
              ? "bg-rose-100 text-rose-800 border-rose-300"
              : "bg-rose-500/20 text-rose-300 border-rose-500/40";
          } else if (pct < 85) {
            cls = isLight
              ? "bg-[#F3D66B]/60 text-[#2B2305] border-[#DFBF51]/80"
              : "bg-[#F3D66B]/20 text-[#F3D66B] border-[#F3D66B]/40";
          }
          return (
            <span
              key={idx}
              className={`inline-flex items-center px-1.5 py-0.5 rounded-md font-mono font-bold text-[10.5px] border tabular-nums ${cls}`}
            >
              {part}
            </span>
          );
        }

        // University Seat Number (USN) Chip
        if (/^4MN\d{2}[A-Z]{2}\d{3}$/i.test(part)) {
          return (
            <span
              key={idx}
              className={`inline-flex items-center px-1.5 py-0.5 rounded-md font-mono font-bold text-[10.5px] border ${
                isLight
                  ? "bg-[#F7F3EB] text-[#141416] border-[#E2D8C7]"
                  : "bg-white/10 text-[#F3D66B] border-white/15"
              }`}
            >
              {part.toUpperCase()}
            </span>
          );
        }

        // Operational Status Tokens
        const upper = part.toUpperCase();
        if (["PRESENT", "COMPLIANT", "ELIGIBLE", "APPROVED", "SUCCESSFULLY_SENT"].includes(upper)) {
          return (
            <span
              key={idx}
              className={`inline-flex items-center px-1.5 py-0.5 rounded-full font-bold text-[10px] tracking-wide border ${
                isLight
                  ? "bg-[#C3D28E]/40 text-[#212B10] border-[#ADBF76]/70"
                  : "bg-[#C3D28E]/20 text-[#C3D28E] border-[#C3D28E]/40"
              }`}
            >
              {part}
            </span>
          );
        }
        if (["CONDONATION", "PENDING"].includes(upper)) {
          return (
            <span
              key={idx}
              className={`inline-flex items-center px-1.5 py-0.5 rounded-full font-bold text-[10px] tracking-wide border ${
                isLight
                  ? "bg-[#F3D66B]/55 text-[#2B2305] border-[#DFBF51]/75"
                  : "bg-[#F3D66B]/20 text-[#F3D66B] border-[#F3D66B]/40"
              }`}
            >
              {part}
            </span>
          );
        }
        if (["ABSENT", "SHORTAGE", "CRITICAL", "CONFLICT", "REJECTED"].includes(upper)) {
          return (
            <span
              key={idx}
              className={`inline-flex items-center px-1.5 py-0.5 rounded-full font-bold text-[10px] tracking-wide border ${
                isLight
                  ? "bg-rose-100 text-rose-800 border-rose-300"
                  : "bg-rose-500/20 text-rose-300 border-rose-500/40"
              }`}
            >
              {part}
            </span>
          );
        }

        return <React.Fragment key={idx}>{part}</React.Fragment>;
      })}
    </>
  );
}

function renderSemanticChildren(children: React.ReactNode, isLight: boolean): React.ReactNode {
  return React.Children.map(children, (child) => {
    if (typeof child === "string") {
      return <SemanticTextFragment text={child} isLight={isLight} />;
    }
    if (Array.isArray(child)) {
      return renderSemanticChildren(child, isLight);
    }
    if (React.isValidElement(child)) {
      const childType = child.type;
      if (childType === "a" || childType === "code" || childType === "pre" || childType === CodeBlock) {
        return child;
      }
      const props = child.props as { children?: React.ReactNode };
      if (props && props.children !== undefined) {
        return React.cloneElement(child as React.ReactElement<{ children?: React.ReactNode }>, {
          children: renderSemanticChildren(props.children, isLight),
        });
      }
    }
    return child;
  });
}

const GFM_DELIMITER_ROW_RE = /^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$/;

/**
 * Ensures markdown tables always sit in their own blank-line-delimited block
 * and repairs headers where preceding prose got glued onto the first pipe row.
 */
export function normalizeMarkdownTables(input: string): string {
  const lines = input.replace(/\r\n/g, "\n").split("\n");
  const out: string[] = [];
  let inCodeFence = false;
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*```/.test(line)) {
      inCodeFence = !inCodeFence;
      out.push(line);
      i++;
      continue;
    }

    if (!inCodeFence && i + 1 < lines.length && GFM_DELIMITER_ROW_RE.test(lines[i + 1])) {
      let headerLine = line;
      // Split inline prose immediately before a pipe header (e.g. "...for the 1st IA. | USN | Name |" or "...for the 1st IA. USN | Name |")
      const inlinePipeMatch = headerLine.match(/^(.*?[.!?:])\s+(\|[^\n]*\|)\s*$/);
      const inlineBareTableMatch = !inlinePipeMatch
        ? headerLine.match(/^(.*?[.!?:])\s+([^|\n]+(?:\|[^|\n]+)+)\s*$/)
        : null;
      if (inlinePipeMatch) {
        if (inlinePipeMatch[1].trim()) {
          out.push(inlinePipeMatch[1].trim());
          out.push("");
        }
        headerLine = inlinePipeMatch[2].trim();
      } else if (inlineBareTableMatch) {
        if (inlineBareTableMatch[1].trim()) {
          out.push(inlineBareTableMatch[1].trim());
          out.push("");
        }
        headerLine = `| ${inlineBareTableMatch[2].trim()} |`.replace(/\|\s*\|$/, "|");
      } else if (out.length > 0 && out[out.length - 1].trim() !== "") {
        out.push("");
      }

      out.push(headerLine);
      out.push(lines[i + 1]);
      i += 2;

      while (i < lines.length && /^\s*\|/.test(lines[i])) {
        out.push(lines[i]);
        i++;
      }

      if (i < lines.length && lines[i].trim() !== "") {
        out.push("");
      }
      continue;
    }

    out.push(line);
    i++;
  }

  return out.join("\n");
}

export function MarkdownRenderer({ content, theme = "light" }: MarkdownRendererProps) {
  let sanitized = (content || "")
    .replace(/\r\n/g, "\n")
    .replace(/<\|tool_call_begin\|>[\s\S]*?<\|tool_call_end\|>/g, "")
    .replace(/<\|tool_calls_section_end\|>/g, "")
    .replace(/<\|im_end\|>/g, "")
    .replace(/<\|endoftext\|>/g, "")
    .replace(/<\|[a-zA-Z0-9_]+\|>/g, "")
    .trim();

  sanitized = normalizeMarkdownTables(sanitized);

  const isLight = theme === "light";

  return (
    <div
      className={
        isLight
          ? "chat-markdown min-w-0 w-full max-w-none text-[12.5px] sm:text-[13px] leading-relaxed break-words space-y-2.5 text-[#141416]"
          : "chat-markdown min-w-0 w-full prose prose-invert max-w-none text-[12.5px] sm:text-[13px] leading-relaxed break-words space-y-2.5 text-slate-200"
      }
    >
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => (
            <h1
              className={
                isLight
                  ? "font-display text-base sm:text-lg font-bold text-[#141416] mt-3 mb-2 pb-1.5 border-b border-[#EAE2D3] flex items-center gap-2 tracking-tight"
                  : "font-display text-base sm:text-lg font-bold text-white mt-3 mb-2 pb-1.5 border-b border-white/15 flex items-center gap-2 tracking-tight"
              }
            >
              <span className="w-2 h-2 rounded-full bg-[#F3D66B] shrink-0" />
              <span>{children}</span>
            </h1>
          ),
          h2: ({ children }) => (
            <h2
              className={
                isLight
                  ? "font-display text-sm sm:text-[15px] font-bold text-[#141416] mt-3 mb-1.5 flex items-center gap-2 tracking-tight"
                  : "font-display text-sm sm:text-[15px] font-bold text-slate-100 mt-3 mb-1.5 flex items-center gap-2 tracking-tight"
              }
            >
              <span className="w-1.5 h-4 rounded-full bg-[#C3D28E] shrink-0" />
              <span>{children}</span>
            </h2>
          ),
          h3: ({ children }) => (
            <h3
              className={
                isLight
                  ? "font-display text-xs sm:text-[13px] font-bold text-[#212B10] bg-[#C3D28E]/25 border border-[#ADBF76]/45 rounded-lg px-2.5 py-1 mt-2.5 mb-1 inline-flex items-center gap-1.5"
                  : "font-display text-xs sm:text-[13px] font-bold text-[#C3D28E] mt-2.5 mb-1 flex items-center gap-1.5"
              }
            >
              {children}
            </h3>
          ),
          h4: ({ children }) => (
            <h4
              className={
                isLight
                  ? "text-xs font-bold text-[#141416] mt-2 mb-1 uppercase tracking-wider text-[11px]"
                  : "text-xs font-bold text-slate-200 mt-2 mb-1 uppercase tracking-wider text-[11px]"
              }
            >
              {children}
            </h4>
          ),
          p: ({ children }) => (
            <p
              className={
                isLight
                  ? "my-1.5 text-[#2E2B26] font-normal leading-relaxed"
                  : "my-1.5 text-slate-300 font-normal leading-relaxed"
              }
            >
              {renderSemanticChildren(children, isLight)}
            </p>
          ),
          strong: ({ children }) => (
            <strong className={isLight ? "font-bold text-[#141416]" : "font-bold text-white"}>
              {renderSemanticChildren(children, isLight)}
            </strong>
          ),
          em: ({ children }) => (
            <em className={isLight ? "italic text-[#5E584F]" : "italic text-slate-300"}>
              {children}
            </em>
          ),
          a: ({ href, children, ...props }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className={
                isLight
                  ? "font-semibold !text-[#1D4ED8] hover:!text-[#1E40AF] underline decoration-[#1D4ED8]/55 hover:decoration-[#1E40AF] underline-offset-2 break-all transition-colors"
                  : "font-semibold !text-[#7DD3FC] hover:!text-[#BAE6FD] underline decoration-[#7DD3FC]/55 hover:decoration-[#BAE6FD] underline-offset-2 break-all transition-colors"
              }
              {...props}
            >
              {children}
              <ExternalLink className="w-3 h-3 inline-block ml-1 align-baseline shrink-0" />
            </a>
          ),
          ul: ({ children }) => (
            <ul className={isLight ? "my-2 ml-4 list-disc space-y-1.5 text-[#2E2B26]" : "my-2 ml-4 list-disc space-y-1.5 text-slate-300"}>
              {children}
            </ul>
          ),
          ol: ({ children }) => (
            <ol className={isLight ? "my-2 ml-4 list-decimal space-y-1.5 text-[#2E2B26]" : "my-2 ml-4 list-decimal space-y-1.5 text-slate-300"}>
              {children}
            </ol>
          ),
          li: ({ children }) => (
            <li className={isLight ? "leading-relaxed pl-1 marker:text-[#889966]" : "leading-relaxed pl-1 marker:text-[#C3D28E]"}>
              {renderSemanticChildren(children, isLight)}
            </li>
          ),
          hr: () => <hr className={isLight ? "my-3 border-[#EAE2D3]" : "my-3 border-white/10"} />,
          blockquote: ({ children }) => (
            <blockquote
              className={
                isLight
                  ? "my-2.5 pl-3.5 border-l-4 border-[#F3D66B] bg-[#FAF6ED] py-2 pr-3 rounded-r-xl text-[#2B2305] text-xs font-medium"
                  : "my-2.5 pl-3.5 border-l-4 border-[#F3D66B] bg-white/[0.04] py-2 pr-3 rounded-r-xl text-slate-200 text-xs"
              }
            >
              {children}
            </blockquote>
          ),
          table: ({ children }) => (
            <div
              className={
                isLight
                  ? "my-3 w-full max-w-full overflow-x-auto rounded-2xl border border-[#E2D8C7] shadow-hairline bg-white"
                  : "my-3 w-full max-w-full overflow-x-auto rounded-2xl border border-white/15 shadow-xs bg-[#18181D]"
              }
            >
              <table className="w-full text-left text-[11.5px] sm:text-xs border-collapse">
                {children}
              </table>
            </div>
          ),
          thead: ({ children }) => (
            <thead
              className={
                isLight
                  ? "bg-[#F7F3EB] border-b border-[#E2D8C7] text-[#3E3931] font-bold uppercase text-[10px] tracking-[0.06em]"
                  : "bg-white/[0.06] border-b border-white/15 text-[#F3D66B] font-bold uppercase text-[10px] tracking-[0.06em]"
              }
            >
              {children}
            </thead>
          ),
          tbody: ({ children }) => (
            <tbody className={isLight ? "divide-y divide-[#EFE8DC] bg-white" : "divide-y divide-white/[0.08]"}>
              {children}
            </tbody>
          ),
          tr: ({ children }) => {
            const rowText = extractPlainText(children).trim();
            const isSummaryRow = /^(overall|total|summary|aggregate|average)\b/i.test(rowText);
            return (
              <tr
                className={
                  isSummaryRow
                    ? isLight
                      ? "bg-[#F3ECE0] font-bold border-t-2 border-[#DDD2BE]"
                      : "bg-white/[0.08] font-bold border-t border-white/20"
                    : isLight
                    ? "even:bg-[#FCF9F3]/80 hover:bg-[#F3D66B]/15 transition-colors"
                    : "even:bg-white/[0.02] hover:bg-white/[0.05] transition-colors"
                }
              >
                {children}
              </tr>
            );
          },
          th: ({ children }) => (
            <th
              className={
                isLight
                  ? "px-3 py-2 font-bold text-[#2E2B26] align-bottom min-w-[72px] max-w-[240px] break-words"
                  : "px-3 py-2 font-bold text-[#F3D66B] align-bottom min-w-[72px] max-w-[240px] break-words"
              }
            >
              {children}
            </th>
          ),
          td: ({ children }) => {
            const raw = extractPlainText(children).trim();
            const isPureMetric = /^\d+(?:\.\d+)?$/.test(raw);
            return (
              <td
                className={`px-3.5 py-2.5 align-middle ${
                  isPureMetric ? "font-mono tabular-nums font-semibold" : ""
                } ${isLight ? "text-[#1F1D1A]" : "text-slate-200"}`}
              >
                {renderSemanticChildren(children, isLight)}
              </td>
            );
          },
          code: ({ className, children, ...props }) => {
            const match = /language-(\w+)/.exec(className || "");
            const isInline = !match && !String(children).includes("\n");

            if (isInline) {
              return (
                <code
                  className={
                    isLight
                      ? "px-1.5 py-0.5 rounded-md bg-[#F7F3EB] text-[#141416] font-mono text-[11px] border border-[#E2D8C7] font-semibold"
                      : "px-1.5 py-0.5 rounded-md bg-white/[0.09] text-[#F3D66B] font-mono text-[11px] border border-white/15 font-semibold"
                  }
                  {...props}
                >
                  {children}
                </code>
              );
            }

            return (
              <CodeBlock language={match?.[1] || "text"}>
                {String(children).replace(/\n$/, "")}
              </CodeBlock>
            );
          },
        }}
      >
        {sanitized}
      </ReactMarkdown>
    </div>
  );
}

function CodeBlock({ language, children }: { language: string; children: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(children);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="my-3 rounded-2xl overflow-hidden border border-[#27272A] bg-[#141416] text-zinc-100 shadow-md">
      <div className="flex items-center justify-between px-3.5 py-1.5 bg-[#1F1F24] border-b border-white/10 text-[10px] font-mono text-zinc-400">
        <span className="uppercase tracking-wider font-semibold text-[#F3D66B]">{language}</span>
        <button
          onClick={handleCopy}
          className="flex items-center gap-1 hover:text-white transition-colors cursor-pointer"
          title="Copy code"
        >
          {copied ? (
            <>
              <Check className="w-3 h-3 text-[#C3D28E]" />
              <span className="text-[#C3D28E] font-sans">Copied!</span>
            </>
          ) : (
            <>
              <Copy className="w-3 h-3" />
              <span className="font-sans">Copy</span>
            </>
          )}
        </button>
      </div>
      <div className="p-3.5 overflow-x-auto text-[11px] font-mono leading-relaxed text-zinc-200">
        <pre>
          <code>{children}</code>
        </pre>
      </div>
    </div>
  );
}
