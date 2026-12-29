"use client";

import React, { useEffect, useMemo, useState } from "react";
import { supabase } from "@/lib/supabase";
import {
  Download,
  ExternalLink,
  Eye,
  File as FileIcon,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Loader2,
  Paperclip,
  X,
} from "lucide-react";

const BUCKET_NAME = "dispute-evidence";
const IMAGE_EXTS = new Set(["png", "jpg", "jpeg", "webp", "gif", "bmp", "svg", "avif"]);
const TEXT_EXTS = new Set(["txt", "csv", "json", "md", "log"]);

type PreviewKind = "image" | "pdf" | "text" | "other";

function getDisplayFileName(pathOrName: string): string {
  const segment = pathOrName.split("/").pop() || pathOrName;
  // Strip `${timestamp}_` upload prefix when present
  return segment.replace(/^\d{10,}_/, "");
}

function getFileExtension(name: string, mimeType?: string): string {
  const cleanName = name.split("?")[0];
  const dotIdx = cleanName.lastIndexOf(".");
  if (dotIdx !== -1 && dotIdx < cleanName.length - 1) {
    return cleanName.slice(dotIdx + 1).toLowerCase();
  }
  if (mimeType) {
    if (mimeType.startsWith("image/")) return mimeType.replace("image/", "").toLowerCase();
    if (mimeType === "application/pdf") return "pdf";
    if (mimeType.startsWith("text/")) return "txt";
  }
  return "";
}

function detectPreviewKind(name: string, mimeType?: string): PreviewKind {
  if (mimeType?.startsWith("image/")) return "image";
  if (mimeType === "application/pdf") return "pdf";
  if (mimeType?.startsWith("text/")) return "text";

  const ext = getFileExtension(name, mimeType);
  if (IMAGE_EXTS.has(ext)) return "image";
  if (ext === "pdf") return "pdf";
  if (TEXT_EXTS.has(ext)) return "text";
  return "other";
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function FileTypeBadgeIcon({ kind, ext }: { kind: PreviewKind; ext: string }) {
  if (kind === "image") return <ImageIcon className="w-4 h-4 text-[#141416]" />;
  if (kind === "pdf" || ext === "doc" || ext === "docx") return <FileText className="w-4 h-4 text-[#141416]" />;
  if (ext === "csv" || ext === "xlsx" || ext === "xls") return <FileSpreadsheet className="w-4 h-4 text-[#141416]" />;
  return <FileIcon className="w-4 h-4 text-[#141416]" />;
}

interface AttachmentModalProps {
  open: boolean;
  onClose: () => void;
  fileName: string;
  previewKind: PreviewKind;
  previewUrl: string | null;
  textContent: string | null;
  onDownload: () => void;
  isDownloading: boolean;
}

function AttachmentPreviewModal({
  open,
  onClose,
  fileName,
  previewKind,
  previewUrl,
  textContent,
  onDownload,
  isDownloading,
}: AttachmentModalProps) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-3xl max-h-[90vh] bg-[#FAF8F5] rounded-[24px] border border-[#EAE2D3] shadow-2xl overflow-hidden flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 py-3.5 bg-white border-b border-[#EAE2D3] flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 min-w-0">
            <Paperclip className="w-4 h-4 text-[#5E584F] shrink-0" />
            <span className="text-xs sm:text-sm font-bold text-[#141416] truncate">{fileName}</span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onDownload}
              disabled={isDownloading}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-bold bg-[#111113] text-white hover:bg-[#1F1F24] disabled:opacity-50 cursor-pointer"
            >
              {isDownloading ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-[#F3D66B]" />
              ) : (
                <Download className="w-3.5 h-3.5 text-[#F3D66B]" />
              )}
              <span>Download</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close preview"
              className="p-1.5 rounded-full hover:bg-[#F2ECE0] text-[#5E584F] hover:text-[#141416] cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-auto p-4 flex items-center justify-center min-h-[260px]">
          {previewKind === "image" && previewUrl ? (
            /* eslint-disable-next-line @next/next/no-img-element */
            <img
              src={previewUrl}
              alt={fileName}
              className="max-w-full max-h-[72vh] object-contain rounded-xl border border-[#EAE2D3] bg-white shadow-sm"
            />
          ) : previewKind === "pdf" && previewUrl ? (
            <iframe
              src={previewUrl}
              title={fileName}
              className="w-full h-[72vh] rounded-xl border border-[#EAE2D3] bg-white"
            />
          ) : previewKind === "text" && textContent !== null ? (
            <pre className="w-full max-h-[70vh] overflow-auto p-4 rounded-xl bg-white border border-[#EAE2D3] text-xs font-mono text-[#141416] whitespace-pre-wrap">
              {textContent}
            </pre>
          ) : (
            <div className="text-center space-y-3 p-6 max-w-sm bg-white rounded-2xl border border-[#EAE2D3]">
              <FileIcon className="w-10 h-10 text-[#6E685F] mx-auto" />
              <p className="text-xs font-semibold text-[#141416] break-all">{fileName}</p>
              <p className="text-[11px] text-[#6E685F]">
                Inline preview is not supported for this file format in the browser. Use Download or Open to view it.
              </p>
              <div className="flex items-center justify-center gap-2 pt-1">
                <button
                  type="button"
                  onClick={onDownload}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-bold bg-[#111113] text-white cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5 text-[#F3D66B]" />
                  <span>Download File</span>
                </button>
                {previewUrl && (
                  <a
                    href={previewUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-bold bg-[#F2ECE0] text-[#141416] border border-[#EAE2D3]"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    <span>Open</span>
                  </a>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * Displays a persisted Supabase Storage (or direct URL) attachment with live preview & download.
 */
export function EvidenceAttachmentViewer({
  storagePathOrUrl,
}: {
  storagePathOrUrl?: string | null;
}) {
  const [resolvedUrl, setResolvedUrl] = useState<string | null>(null);
  const [textContent, setTextContent] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const rawPath = (storagePathOrUrl || "").trim();
  const fileName = useMemo(() => getDisplayFileName(rawPath), [rawPath]);
  const ext = useMemo(() => getFileExtension(fileName), [fileName]);
  const previewKind = useMemo(() => detectPreviewKind(fileName), [fileName]);

  useEffect(() => {
    if (!rawPath) return;
    let cancelled = false;
    let objectUrlToRevoke: string | null = null;

    const loadAttachment = async () => {
      setIsLoading(true);
      setLoadError(null);
      try {
        if (/^(https?:|data:|blob:)/i.test(rawPath)) {
          if (!cancelled) setResolvedUrl(rawPath);
          return;
        }

        const { data: signedData, error: signedErr } = await supabase.storage
          .from(BUCKET_NAME)
          .createSignedUrl(rawPath, 3600);

        if (!signedErr && signedData?.signedUrl) {
          if (!cancelled) {
            setResolvedUrl(signedData.signedUrl);
            if (previewKind === "text") {
              const txtRes = await fetch(signedData.signedUrl);
              if (txtRes.ok && !cancelled) {
                setTextContent(await txtRes.text());
              }
            }
          }
          return;
        }

        // Fallback: authenticated storage download as Blob URL
        const { data: blobData, error: dlErr } = await supabase.storage
          .from(BUCKET_NAME)
          .download(rawPath);

        if (dlErr || !blobData) {
          if (!cancelled) {
            setLoadError(dlErr?.message || signedErr?.message || "Unable to load attachment");
          }
          return;
        }

        objectUrlToRevoke = URL.createObjectURL(blobData);
        if (!cancelled) {
          setResolvedUrl(objectUrlToRevoke);
          if (previewKind === "text") {
            setTextContent(await blobData.text());
          }
        }
      } catch (err) {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : "Unable to load attachment");
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    };

    void loadAttachment();
    return () => {
      cancelled = true;
      if (objectUrlToRevoke) URL.revokeObjectURL(objectUrlToRevoke);
    };
  }, [rawPath, previewKind]);

  if (!rawPath) return null;

  const handleDownload = async () => {
    setIsDownloading(true);
    try {
      let downloadHref = resolvedUrl;
      let revokeAfter = false;

      if (!/^(https?:|data:|blob:)/i.test(rawPath)) {
        const { data: blobData } = await supabase.storage.from(BUCKET_NAME).download(rawPath);
        if (blobData) {
          downloadHref = URL.createObjectURL(blobData);
          revokeAfter = true;
        }
      } else if (resolvedUrl && resolvedUrl.startsWith("http")) {
        try {
          const resp = await fetch(resolvedUrl);
          if (resp.ok) {
            const blob = await resp.blob();
            downloadHref = URL.createObjectURL(blob);
            revokeAfter = true;
          }
        } catch {
          // Use signedUrl directly if cross-origin fetch falls back
        }
      }

      if (!downloadHref) return;
      const anchor = document.createElement("a");
      anchor.href = downloadHref;
      anchor.download = fileName || "evidence";
      anchor.target = "_blank";
      anchor.rel = "noopener noreferrer";
      document.body.appendChild(anchor);
      anchor.click();
      document.body.removeChild(anchor);
      if (revokeAfter) {
        setTimeout(() => URL.revokeObjectURL(downloadHref as string), 5000);
      }
    } finally {
      setIsDownloading(false);
    }
  };

  return (
    <div className="mt-2 rounded-xl border border-[#EAE2D3] bg-white p-2.5 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="w-7 h-7 rounded-lg bg-[#F7F3EB] border border-[#EAE2D3] flex items-center justify-center shrink-0">
            <FileTypeBadgeIcon kind={previewKind} ext={ext} />
          </span>
          <div className="min-w-0">
            <div className="text-[11px] font-bold text-[#141416] truncate">{fileName}</div>
            <div className="text-[10px] font-mono uppercase text-[#6E685F]">
              {ext ? `${ext} file` : "Attachment"}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            disabled={isLoading || (!resolvedUrl && !loadError)}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-bold bg-[#F7F3EB] hover:bg-[#F2ECE0] text-[#141416] border border-[#EAE2D3] disabled:opacity-50 cursor-pointer"
          >
            <Eye className="w-3 h-3" />
            <span>Preview</span>
          </button>
          <button
            type="button"
            onClick={handleDownload}
            disabled={isDownloading || isLoading}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-bold bg-[#111113] hover:bg-[#1F1F24] text-white disabled:opacity-50 cursor-pointer"
          >
            {isDownloading ? (
              <Loader2 className="w-3 h-3 animate-spin text-[#F3D66B]" />
            ) : (
              <Download className="w-3 h-3 text-[#F3D66B]" />
            )}
            <span>Download</span>
          </button>
        </div>
      </div>

      {isLoading && (
        <div className="flex items-center gap-1.5 text-[11px] text-[#6E685F] py-1">
          <Loader2 className="w-3 h-3 animate-spin" />
          <span>Loading attachment preview...</span>
        </div>
      )}

      {loadError && (
        <div className="text-[11px] text-[#7F1D3A] bg-[#FFF1F3] border border-[#F4B8DA] rounded-lg px-2.5 py-1.5">
          {loadError}
        </div>
      )}

      {!isLoading && !loadError && previewKind === "image" && resolvedUrl && (
        <button
          type="button"
          onClick={() => setModalOpen(true)}
          className="block w-full text-left overflow-hidden rounded-lg border border-[#EAE2D3] bg-[#FAF8F5] hover:opacity-95 transition-opacity cursor-pointer"
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={resolvedUrl}
            alt={fileName}
            className="w-full max-h-40 object-contain bg-white"
          />
        </button>
      )}

      <AttachmentPreviewModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        fileName={fileName}
        previewKind={previewKind}
        previewUrl={resolvedUrl}
        textContent={textContent}
        onDownload={handleDownload}
        isDownloading={isDownloading}
      />
    </div>
  );
}

/**
 * Live client-side preview & download card shown to students immediately after selecting any file format.
 */
export function EvidenceFilePickerPreview({
  file,
  onClear,
}: {
  file: File | null;
  onClear: () => void;
}) {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [textContent, setTextContent] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const ext = useMemo(
    () => (file ? getFileExtension(file.name, file.type) : ""),
    [file]
  );
  const previewKind = useMemo(
    () => (file ? detectPreviewKind(file.name, file.type) : "other"),
    [file]
  );

  useEffect(() => {
    if (!file) {
      setObjectUrl(null);
      setTextContent(null);
      return;
    }

    const url = URL.createObjectURL(file);
    setObjectUrl(url);

    let cancelled = false;
    if (previewKind === "text") {
      file.text().then((txt) => {
        if (!cancelled) setTextContent(txt.slice(0, 20000));
      }).catch(() => {});
    } else {
      setTextContent(null);
    }

    return () => {
      cancelled = true;
      URL.revokeObjectURL(url);
    };
  }, [file, previewKind]);

  if (!file || !objectUrl) return null;

  const handleLocalDownload = () => {
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = file.name;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
  };

  return (
    <div className="mt-2 rounded-xl border border-[#EAE2D3] bg-[#FAF8F5] p-3 space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="w-8 h-8 rounded-xl bg-white border border-[#EAE2D3] flex items-center justify-center shrink-0">
            <FileTypeBadgeIcon kind={previewKind} ext={ext} />
          </span>
          <div className="min-w-0">
            <div className="text-xs font-bold text-[#141416] truncate">{file.name}</div>
            <div className="text-[10px] font-mono uppercase text-[#6E685F]">
              {ext || "file"} &bull; {formatBytes(file.size)}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-bold bg-white hover:bg-[#F2ECE0] text-[#141416] border border-[#EAE2D3] cursor-pointer"
          >
            <Eye className="w-3 h-3" />
            <span>Preview</span>
          </button>
          <button
            type="button"
            onClick={handleLocalDownload}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-bold bg-[#111113] text-white cursor-pointer"
          >
            <Download className="w-3 h-3 text-[#F3D66B]" />
            <span>Save</span>
          </button>
          <button
            type="button"
            onClick={onClear}
            aria-label="Remove attached file"
            className="p-1 rounded-full hover:bg-[#FFF1F3] text-[#6E685F] hover:text-[#BE123C] cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {previewKind === "image" && (
        <button
          type="button"
          onClick={() => setModalOpen(true)}
          className="block w-full overflow-hidden rounded-lg border border-[#EAE2D3] bg-white cursor-pointer"
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={objectUrl}
            alt={file.name}
            className="w-full max-h-40 object-contain"
          />
        </button>
      )}

      {previewKind === "pdf" && (
        <iframe
          src={objectUrl}
          title={file.name}
          className="w-full h-44 rounded-lg border border-[#EAE2D3] bg-white"
        />
      )}

      <AttachmentPreviewModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        fileName={file.name}
        previewKind={previewKind}
        previewUrl={objectUrl}
        textContent={textContent}
        onDownload={handleLocalDownload}
        isDownloading={false}
      />
    </div>
  );
}
