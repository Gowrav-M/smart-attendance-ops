"use client";

import React from "react";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import {
  ArrowUp,
  Paperclip,
  Square,
  X,
  StopCircle,
  Mic,
  Globe,
  BrainCog,
  FolderCode,
  Loader2,
  Languages,
} from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { FileTypeIcon } from "@/components/ui/file-type-icon";

// Utility function for className merging
const cn = (...classes: (string | undefined | null | false)[]) => classes.filter(Boolean).join(" ");

// Embedded CSS for minimal custom styles
const styles = `
  *:focus-visible {
    outline-offset: 0 !important;
    --ring-offset: 0 !important;
  }
  textarea::-webkit-scrollbar {
    width: 6px;
  }
  textarea::-webkit-scrollbar-track {
    background: transparent;
  }
  textarea::-webkit-scrollbar-thumb {
    background-color: #444444;
    border-radius: 3px;
  }
  textarea::-webkit-scrollbar-thumb:hover {
    background-color: #555555;
  }
`;

// Safe client-side style injection
if (typeof document !== "undefined") {
  const existing = document.getElementById("ai-prompt-box-styles");
  if (!existing) {
    const styleSheet = document.createElement("style");
    styleSheet.id = "ai-prompt-box-styles";
    styleSheet.innerText = styles;
    document.head.appendChild(styleSheet);
  }
}

// Textarea Component
interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  className?: string;
}
const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(({ className, ...props }, ref) => (
  <textarea
    className={cn(
      "flex w-full rounded-md border-none bg-transparent px-2.5 py-1.5 text-sm sm:text-[15px] text-[#141416] placeholder:text-stone-500 font-medium focus-visible:outline-none focus-visible:ring-0 disabled:cursor-not-allowed disabled:opacity-50 min-h-[36px] resize-none scrollbar-thin scrollbar-thumb-stone-300 scrollbar-track-transparent hover:scrollbar-thumb-stone-400",
      className
    )}
    ref={ref}
    rows={1}
    {...props}
  />
));
Textarea.displayName = "Textarea";

// Tooltip Components
const TooltipProvider = TooltipPrimitive.Provider;
const Tooltip = TooltipPrimitive.Root;
const TooltipTrigger = TooltipPrimitive.Trigger;
const TooltipContent = React.forwardRef<
  React.ElementRef<typeof TooltipPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof TooltipPrimitive.Content>
>(({ className, sideOffset = 4, ...props }, ref) => (
  <TooltipPrimitive.Content
    ref={ref}
    sideOffset={sideOffset}
    className={cn(
      "z-50 overflow-hidden rounded-md border border-[#333333] bg-[#1F2023] px-3 py-1.5 text-sm text-white shadow-md animate-in fade-in-0 zoom-in-95 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2",
      className
    )}
    {...props}
  />
));
TooltipContent.displayName = TooltipPrimitive.Content.displayName;

// Dialog Components
const Dialog = DialogPrimitive.Root;
const DialogPortal = DialogPrimitive.Portal;
const DialogOverlay = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Overlay>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Overlay>
>(({ className, ...props }, ref) => (
  <DialogPrimitive.Overlay
    ref={ref}
    className={cn(
      "fixed inset-0 z-50 bg-black/60 backdrop-blur-sm data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0",
      className
    )}
    {...props}
  />
));
DialogOverlay.displayName = DialogPrimitive.Overlay.displayName;

const DialogContent = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content>
>(({ className, children, ...props }, ref) => (
  <DialogPortal>
    <DialogOverlay />
    <DialogPrimitive.Content
      ref={ref}
      className={cn(
        "fixed left-[50%] top-[50%] z-50 grid w-full max-w-[90vw] md:max-w-[800px] translate-x-[-50%] translate-y-[-50%] gap-4 border border-[#333333] bg-[#1F2023] p-0 shadow-xl duration-300 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 rounded-2xl",
        className
      )}
      {...props}
    >
      {children}
      <DialogPrimitive.Close className="absolute right-4 top-4 z-10 rounded-full bg-[#2E3033]/80 p-2 hover:bg-[#2E3033] transition-all">
        <X className="h-5 w-5 text-gray-200 hover:text-white" />
        <span className="sr-only">Close</span>
      </DialogPrimitive.Close>
    </DialogPrimitive.Content>
  </DialogPortal>
));
DialogContent.displayName = DialogPrimitive.Content.displayName;

const DialogTitle = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Title>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Title>
>(({ className, ...props }, ref) => (
  <DialogPrimitive.Title
    ref={ref}
    className={cn("text-lg font-semibold leading-none tracking-tight text-gray-100", className)}
    {...props}
  />
));
DialogTitle.displayName = DialogPrimitive.Title.displayName;

// Button Component
interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "default" | "outline" | "ghost";
  size?: "default" | "sm" | "lg" | "icon";
}
const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "default", size = "default", ...props }, ref) => {
    const variantClasses = {
      default: "bg-white hover:bg-white/80 text-black",
      outline: "border border-[#444444] bg-transparent hover:bg-[#3A3A40]",
      ghost: "bg-transparent hover:bg-[#3A3A40]",
    };
    const sizeClasses = {
      default: "h-10 px-4 py-2",
      sm: "h-8 px-3 text-sm",
      lg: "h-12 px-6",
      icon: "h-8 w-8 rounded-full aspect-[1/1]",
    };
    return (
      <button
        className={cn(
          "inline-flex items-center justify-center font-medium transition-colors focus-visible:outline-none disabled:pointer-events-none disabled:opacity-50",
          variantClasses[variant],
          sizeClasses[size],
          className
        )}
        ref={ref}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";

// VoiceRecorder Component (Sarvam AI Live Timer & Translate Indicator)
interface VoiceRecorderProps {
  isRecording: boolean;
  voiceMode: "translate" | "transcribe";
  onToggleMode: () => void;
  onCancel: () => void;
}
const VoiceRecorder: React.FC<VoiceRecorderProps> = ({
  isRecording,
  voiceMode,
  onToggleMode,
  onCancel,
}) => {
  const [time, setTime] = React.useState(0);

  React.useEffect(() => {
    if (!isRecording) {
      setTime(0);
      return;
    }
    const timer = setInterval(() => setTime((t) => t + 1), 1000);
    return () => clearInterval(timer);
  }, [isRecording]);

  const formatTime = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins.toString().padStart(2, "0")}:${secs.toString().padStart(2, "0")}`;
  };

  if (!isRecording) return null;

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 w-full py-1.5 px-2 transition-all duration-200">
      <div className="flex items-center gap-2.5">
        <span className="h-2.5 w-2.5 rounded-full bg-rose-500 animate-pulse shrink-0" />
        <span className="font-mono text-xs font-bold text-[#141416] tabular-nums">{formatTime(time)}</span>
        <span className="text-[11px] font-semibold text-[#5E584F]">Listening via Sarvam AI...</span>
      </div>

      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={onToggleMode}
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10.5px] font-bold bg-[#F3D66B]/60 border border-[#DFBF51]/70 text-[#2B2305] hover:bg-[#F3D66B] transition-colors cursor-pointer"
          title="Switch between Auto-Translate to English and Indian English STT"
        >
          <Languages className="w-3 h-3" />
          <span>{voiceMode === "translate" ? "Auto Translate → EN" : "Indian English (en-IN)"}</span>
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="inline-flex items-center gap-1 px-2 py-1 rounded-full text-[10.5px] font-semibold text-stone-600 hover:text-rose-700 hover:bg-rose-50 transition-colors cursor-pointer"
          title="Cancel voice recording"
        >
          <X className="w-3 h-3" />
          <span>Cancel</span>
        </button>
      </div>
    </div>
  );
};

// ImageViewDialog Component
interface ImageViewDialogProps {
  imageUrl: string | null;
  onClose: () => void;
}
const ImageViewDialog: React.FC<ImageViewDialogProps> = ({ imageUrl, onClose }) => {
  if (!imageUrl) return null;
  return (
    <Dialog open={!!imageUrl} onOpenChange={onClose}>
      <DialogContent className="p-0 border-none bg-transparent shadow-none max-w-[90vw] md:max-w-[800px]">
        <DialogTitle className="sr-only">Image Preview</DialogTitle>
        <motion.div
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          exit={{ opacity: 0, scale: 0.95 }}
          transition={{ duration: 0.2, ease: "easeOut" }}
          className="relative bg-[#1F2023] rounded-2xl overflow-hidden shadow-2xl"
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={imageUrl}
            alt="Full preview"
            className="w-full max-h-[80vh] object-contain rounded-2xl"
          />
        </motion.div>
      </DialogContent>
    </Dialog>
  );
};

// PromptInput Context and Components
interface PromptInputContextType {
  isLoading: boolean;
  value: string;
  setValue: (value: string) => void;
  maxHeight: number | string;
  onSubmit?: () => void;
  disabled?: boolean;
}
const PromptInputContext = React.createContext<PromptInputContextType>({
  isLoading: false,
  value: "",
  setValue: () => {},
  maxHeight: 240,
  onSubmit: undefined,
  disabled: false,
});
function usePromptInput() {
  const context = React.useContext(PromptInputContext);
  if (!context) throw new Error("usePromptInput must be used within a PromptInput");
  return context;
}

interface PromptInputProps {
  isLoading?: boolean;
  value?: string;
  onValueChange?: (value: string) => void;
  maxHeight?: number | string;
  onSubmit?: () => void;
  children: React.ReactNode;
  className?: string;
  disabled?: boolean;
  onDragOver?: (e: React.DragEvent) => void;
  onDragLeave?: (e: React.DragEvent) => void;
  onDrop?: (e: React.DragEvent) => void;
}
const PromptInput = React.forwardRef<HTMLDivElement, PromptInputProps>(
  (
    {
      className,
      isLoading = false,
      maxHeight = 240,
      value,
      onValueChange,
      onSubmit,
      children,
      disabled = false,
      onDragOver,
      onDragLeave,
      onDrop,
    },
    ref
  ) => {
    const [internalValue, setInternalValue] = React.useState(value || "");
    const handleChange = (newValue: string) => {
      setInternalValue(newValue);
      onValueChange?.(newValue);
    };
    return (
      <TooltipProvider>
        <PromptInputContext.Provider
          value={{
            isLoading,
            value: value ?? internalValue,
            setValue: onValueChange ?? handleChange,
            maxHeight,
            onSubmit,
            disabled,
          }}
        >
          <div
            ref={ref}
            className={cn(
              "rounded-[24px] border border-[#E2D7C5] bg-[#FAF6EE]/95 backdrop-blur-md px-3 py-2 text-[#141416] shadow-[0_14px_38px_-10px_rgba(0,0,0,0.55)] hover:border-[#F3D66B]/85 focus-within:border-[#F3D66B] focus-within:ring-2 focus-within:ring-[#F3D66B]/30 focus-within:shadow-[0_16px_44px_-8px_rgba(243,214,107,0.22)] transition-all duration-200",
              isLoading && "border-[#C3D28E]",
              className
            )}
            onDragOver={onDragOver}
            onDragLeave={onDragLeave}
            onDrop={onDrop}
          >
            {children}
          </div>
        </PromptInputContext.Provider>
      </TooltipProvider>
    );
  }
);
PromptInput.displayName = "PromptInput";

interface PromptInputTextareaProps {
  disableAutosize?: boolean;
  placeholder?: string;
}
const PromptInputTextarea: React.FC<PromptInputTextareaProps & React.ComponentProps<typeof Textarea>> = ({
  className,
  onKeyDown,
  disableAutosize = false,
  placeholder,
  ...props
}) => {
  const { value, setValue, maxHeight, onSubmit, disabled } = usePromptInput();
  const textareaRef = React.useRef<HTMLTextAreaElement>(null);

  React.useEffect(() => {
    if (disableAutosize || !textareaRef.current) return;
    textareaRef.current.style.height = "auto";
    textareaRef.current.style.height =
      typeof maxHeight === "number"
        ? `${Math.min(textareaRef.current.scrollHeight, maxHeight)}px`
        : `min(${textareaRef.current.scrollHeight}px, ${maxHeight})`;
  }, [value, maxHeight, disableAutosize]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      onSubmit?.();
    }
    onKeyDown?.(e);
  };

  return (
    <Textarea
      ref={textareaRef}
      value={value}
      onChange={(e) => setValue(e.target.value)}
      onKeyDown={handleKeyDown}
      className={cn("text-base", className)}
      disabled={disabled}
      placeholder={placeholder}
      {...props}
    />
  );
};

type PromptInputActionsProps = React.HTMLAttributes<HTMLDivElement>;
const PromptInputActions: React.FC<PromptInputActionsProps> = ({ children, className, ...props }) => (
  <div className={cn("flex items-center gap-2", className)} {...props}>
    {children}
  </div>
);

interface PromptInputActionProps extends React.ComponentProps<typeof Tooltip> {
  tooltip: React.ReactNode;
  children: React.ReactNode;
  side?: "top" | "bottom" | "left" | "right";
  className?: string;
}
const PromptInputAction: React.FC<PromptInputActionProps> = ({
  tooltip,
  children,
  className,
  side = "top",
  ...props
}) => {
  const { disabled } = usePromptInput();
  return (
    <Tooltip {...props}>
      <TooltipTrigger asChild disabled={disabled}>
        {children}
      </TooltipTrigger>
      <TooltipContent side={side} className={className}>
        {tooltip}
      </TooltipContent>
    </Tooltip>
  );
};

// Custom Divider Component
const CustomDivider: React.FC = () => (
  <div className="relative h-5 w-[1.5px] mx-1">
    <div
      className="absolute inset-0 bg-[#EADBCA] rounded-full"
    />
  </div>
);

// Main PromptInputBox Component
export interface PromptInputBoxProps {
  onSend?: (message: string, files?: File[]) => void;
  isLoading?: boolean;
  placeholder?: string;
  className?: string;
}

export const PromptInputBox = React.forwardRef<HTMLDivElement, PromptInputBoxProps>((props, ref) => {
  const { onSend = () => {}, isLoading = false, placeholder = "Ask Attendance Intelligence (e.g. Find Gowrav M USN 4MN24CI014, check attendance)...", className } = props;
  const [input, setInput] = React.useState("");
  const [files, setFiles] = React.useState<File[]>([]);
  const [filePreviews, setFilePreviews] = React.useState<{ [key: string]: string }>({});
  const [selectedImage, setSelectedImage] = React.useState<string | null>(null);
  const [isRecording, setIsRecording] = React.useState(false);
  const [isTranscribing, setIsTranscribing] = React.useState(false);
  const [voiceMode, setVoiceMode] = React.useState<"translate" | "transcribe">("translate");
  const [voiceStatusMsg, setVoiceStatusMsg] = React.useState<string | null>(null);
  const [voiceError, setVoiceError] = React.useState<string | null>(null);
  const [showSearch, setShowSearch] = React.useState(false);
  const [showThink, setShowThink] = React.useState(false);
  const [showCanvas, setShowCanvas] = React.useState(false);
  const uploadInputRef = React.useRef<HTMLInputElement>(null);
  const promptBoxRef = React.useRef<HTMLDivElement>(null);
  const mediaRecorderRef = React.useRef<MediaRecorder | null>(null);
  const mediaStreamRef = React.useRef<MediaStream | null>(null);
  const audioChunksRef = React.useRef<BlobPart[]>([]);
  const cancelledRecordingRef = React.useRef(false);
  const voiceModeRef = React.useRef<"translate" | "transcribe">("translate");
  voiceModeRef.current = voiceMode;

  React.useEffect(() => {
    return () => {
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
        cancelledRecordingRef.current = true;
        mediaRecorderRef.current.stop();
      }
      mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  const handleToggleChange = (value: string) => {
    if (value === "search") {
      setShowSearch((prev) => !prev);
      setShowThink(false);
    } else if (value === "think") {
      setShowThink((prev) => !prev);
      setShowSearch(false);
    }
  };

  const handleCanvasToggle = () => setShowCanvas((prev) => !prev);

  const isImageFile = (file: File) => file.type.startsWith("image/");

  const processFile = React.useCallback((file: File) => {
    if (file.size > 20 * 1024 * 1024) {
      console.warn("File too large (max 20MB)");
      return;
    }
    setFiles((prev) => [...prev, file]);

    if (file.type.startsWith("image/")) {
      const reader = new FileReader();
      reader.onload = (e) =>
        setFilePreviews((prev) => ({ ...prev, [file.name]: e.target?.result as string }));
      reader.readAsDataURL(file);
    }
  }, []);

  const handleDragOver = React.useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  }, []);

  const handleDragLeave = React.useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  }, []);

  const handleDrop = React.useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    const droppedFiles = Array.from(e.dataTransfer.files);
    droppedFiles.forEach((file) => processFile(file));
  }, [processFile]);

  const handleRemoveFile = (index: number) => {
    const fileToRemove = files[index];
    if (fileToRemove && filePreviews[fileToRemove.name]) {
      setFilePreviews((prev) => {
        const copy = { ...prev };
        delete copy[fileToRemove.name];
        return copy;
      });
    }
    setFiles((prev) => prev.filter((_, i) => i !== index));
  };

  const openImageModal = (imageUrl: string) => setSelectedImage(imageUrl);

  const handlePaste = React.useCallback((e: ClipboardEvent) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    for (let i = 0; i < items.length; i++) {
      if (items[i].type.indexOf("image") !== -1) {
        const file = items[i].getAsFile();
        if (file) {
          e.preventDefault();
          processFile(file);
          break;
        }
      }
    }
  }, [processFile]);

  React.useEffect(() => {
    document.addEventListener("paste", handlePaste);
    return () => document.removeEventListener("paste", handlePaste);
  }, [handlePaste]);

  const handleSubmit = () => {
    if (input.trim() || files.length > 0) {
      let messagePrefix = "";
      if (showSearch) messagePrefix = "[Web Search] ";
      else if (showThink) messagePrefix = "[Deep Research / Think] ";
      else if (showCanvas) messagePrefix = "[Academic Board] ";
      const formattedInput = messagePrefix ? `${messagePrefix}${input}` : input;
      onSend(formattedInput, files);
      setInput("");
      setFiles([]);
      setFilePreviews({});
    }
  };

  const stopMicTracks = () => {
    mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    mediaStreamRef.current = null;
  };

  const startVoiceRecording = async () => {
    setVoiceError(null);
    setVoiceStatusMsg(null);
    cancelledRecordingRef.current = false;

    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setVoiceError("Microphone access is not supported in this browser.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;

      const mimeCandidates = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/mp4",
        "audio/ogg;codecs=opus",
      ];
      const chosenMime =
        typeof MediaRecorder !== "undefined"
          ? mimeCandidates.find((m) => MediaRecorder.isTypeSupported(m)) || ""
          : "";

      const recorder = chosenMime
        ? new MediaRecorder(stream, { mimeType: chosenMime })
        : new MediaRecorder(stream);

      audioChunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      recorder.onstop = async () => {
        stopMicTracks();
        setIsRecording(false);
        if (cancelledRecordingRef.current) {
          audioChunksRef.current = [];
          return;
        }

        const audioType = recorder.mimeType || chosenMime || "audio/webm";
        const audioBlob = new Blob(audioChunksRef.current, { type: audioType });
        audioChunksRef.current = [];

        if (audioBlob.size < 400) {
          setVoiceError("Recording was too short. Hold and speak clearly.");
          return;
        }

        const activeMode = voiceModeRef.current;
        setIsTranscribing(true);
        try {
          const ext = audioType.includes("mp4") ? "mp4" : audioType.includes("ogg") ? "ogg" : "webm";
          const fd = new FormData();
          fd.append("file", audioBlob, `voice_query.${ext}`);
          fd.append("mode", activeMode);
          fd.append("model", activeMode === "translate" ? "saaras:v3" : "saaras:v4");
          fd.append("language_code", activeMode === "translate" ? "unknown" : "en-IN");

          const res = await fetch("/api/v1/hermes/bridge/voice/transcribe", {
            method: "POST",
            body: fd,
          });
          const payload = (await res.json().catch(() => ({}))) as {
            transcript?: string;
            language_code?: string;
            error?: string;
            detail?: string;
          };

          if (!res.ok) {
            throw new Error(payload.detail || payload.error || `Voice error (${res.status})`);
          }

          const transcript = (payload.transcript || "").trim();
          if (!transcript) {
            setVoiceError("No clear speech detected. Please try speaking again.");
          } else {
            setInput((prev) => (prev.trim() ? `${prev.trim()} ${transcript}` : transcript));
            const langTag = payload.language_code ? ` (${payload.language_code})` : "";
            setVoiceStatusMsg(
              activeMode === "translate"
                ? `Sarvam AI translated${langTag} → English`
                : `Sarvam AI transcribed${langTag}`
            );
            setTimeout(() => setVoiceStatusMsg(null), 4500);
          }
        } catch (err: unknown) {
          setVoiceError(err instanceof Error ? err.message : "Sarvam AI voice processing failed.");
        } finally {
          setIsTranscribing(false);
        }
      };

      mediaRecorderRef.current = recorder;
      recorder.start(250);
      setIsRecording(true);
    } catch (err: unknown) {
      stopMicTracks();
      setIsRecording(false);
      setVoiceError(
        err instanceof Error && err.name === "NotAllowedError"
          ? "Microphone permission denied. Allow mic access in browser site settings."
          : "Could not access microphone device."
      );
    }
  };

  const stopVoiceRecording = (cancel = false) => {
    cancelledRecordingRef.current = cancel;
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    } else {
      stopMicTracks();
      setIsRecording(false);
    }
  };

  const hasContent = input.trim() !== "" || files.length > 0;

  return (
    <>
      {voiceError && (
        <div className="mb-1.5 px-3 py-1.5 rounded-xl bg-rose-500/15 border border-rose-400/35 text-rose-200 text-[11px] font-medium flex items-center justify-between gap-2">
          <span>{voiceError}</span>
          <button
            type="button"
            onClick={() => setVoiceError(null)}
            className="text-rose-200 hover:text-white cursor-pointer"
            aria-label="Dismiss voice error"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
      {voiceStatusMsg && !voiceError && (
        <div className="mb-1.5 px-3 py-1 rounded-full bg-[#C3D28E]/20 border border-[#C3D28E]/40 text-[#C3D28E] text-[10.5px] font-bold inline-flex items-center gap-1.5">
          <Languages className="w-3 h-3" />
          <span>{voiceStatusMsg}</span>
        </div>
      )}
      <PromptInput
        value={input}
        onValueChange={setInput}
        isLoading={isLoading || isTranscribing}
        onSubmit={handleSubmit}
        className={cn(
          "w-full rounded-[24px] border border-[#E2D7C5] bg-[#FAF6EE]/95 backdrop-blur-md px-3 py-2 text-[#141416] shadow-[0_14px_38px_-10px_rgba(0,0,0,0.55)] hover:border-[#F3D66B]/85 focus-within:border-[#F3D66B] focus-within:ring-2 focus-within:ring-[#F3D66B]/30 transition-all duration-200 ease-in-out",
          isRecording && "border-[#F4B8DA]",
          className
        )}
        disabled={isLoading || isRecording || isTranscribing}
        ref={ref || promptBoxRef}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        {/* File Attachments Previews */}
        {files.length > 0 && !isRecording && (
          <div className="flex flex-wrap gap-2 p-1 pb-2 transition-all duration-300">
            {files.map((file, index) => (
              <div key={index} className="relative group">
                {isImageFile(file) && filePreviews[file.name] ? (
                  <div
                    className="w-16 h-16 rounded-xl overflow-hidden cursor-pointer transition-all duration-300 border border-[#EADBCA] hover:border-stone-800"
                    onClick={() => openImageModal(filePreviews[file.name])}
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={filePreviews[file.name]}
                      alt={file.name}
                      className="h-full w-full object-cover"
                    />
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleRemoveFile(index);
                      }}
                      className="absolute top-1 right-1 rounded-full bg-black/80 p-0.5 text-white hover:bg-red-600 transition-colors"
                      title="Remove file"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ) : (
                  <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-xl bg-white border border-[#EAE2D3] text-xs font-semibold text-[#141416] shadow-2xs">
                    <FileTypeIcon filename={file.name} className="w-5 h-5" />
                    <span className="max-w-[120px] truncate">{file.name}</span>
                    <button
                      type="button"
                      onClick={() => handleRemoveFile(index)}
                      className="text-stone-400 hover:text-stone-900 transition-colors"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        <div
          className={cn(
            "transition-all duration-300",
            isRecording ? "h-0 overflow-hidden opacity-0" : "opacity-100"
          )}
        >
          <PromptInputTextarea
            placeholder={
              showSearch
                ? "Search academic web & VTU circulars..."
                : showThink
                ? "Deep reasoning on attendance patterns & student records..."
                : showCanvas
                ? "Academic canvas & attendance visualizer..."
                : placeholder
            }
            className="text-base text-[#111113] placeholder:text-stone-500 font-medium"
          />
        </div>

        {isRecording && (
          <VoiceRecorder
            isRecording={isRecording}
            voiceMode={voiceMode}
            onToggleMode={() => setVoiceMode((prev) => (prev === "translate" ? "transcribe" : "translate"))}
            onCancel={() => stopVoiceRecording(true)}
          />
        )}

        <PromptInputActions className="flex items-center justify-between gap-2 p-0 pt-1.5 mt-0.5 border-t border-[#EAE2D3]/65">
          <div
            className={cn(
              "flex items-center gap-1 transition-opacity duration-300",
              isRecording ? "opacity-0 pointer-events-none h-0 overflow-hidden" : "opacity-100 visible"
            )}
          >
            {/* File Upload (Images, Excel spreadsheets, CSVs, Documents) */}
            <PromptInputAction tooltip="Upload file (Excel, CSV, Image, Doc)">
              <button
                type="button"
                onClick={() => uploadInputRef.current?.click()}
                className="flex h-8 w-8 text-stone-600 cursor-pointer items-center justify-center rounded-full transition-colors hover:bg-[#EADBCA]/60 hover:text-stone-900"
                disabled={isRecording}
                aria-label="Upload file"
              >
                <Paperclip className="h-4.5 w-4.5 transition-colors" />
                <input
                  ref={uploadInputRef}
                  type="file"
                  className="hidden"
                  onChange={(e) => {
                    if (e.target.files && e.target.files.length > 0) {
                      Array.from(e.target.files).forEach((file) => processFile(file));
                    }
                    if (e.target) e.target.value = "";
                  }}
                  accept="image/*,.csv,.xlsx,.xls,.pdf,.txt,.doc,.docx"
                />
              </button>
            </PromptInputAction>

            {/* Quick Feature Toggles (Pastel Intelly Palette - Zero Purple/Cyan) */}
            <div className="flex items-center">
              {/* Web Search Toggle (Sky Blue #A2BDDB) */}
              <button
                type="button"
                onClick={() => handleToggleChange("search")}
                className={cn(
                  "rounded-full transition-all flex items-center gap-1 px-2.5 py-1 border h-8 cursor-pointer",
                  showSearch
                    ? "bg-[#A2BDDB]/30 border-[#A2BDDB] text-[#122336] font-bold"
                    : "bg-transparent border-transparent text-stone-600 hover:text-stone-900 hover:bg-[#EADBCA]/40"
                )}
                title="Toggle Web Search"
              >
                <div className="w-5 h-5 flex items-center justify-center flex-shrink-0">
                  <motion.div
                    animate={{ rotate: showSearch ? 360 : 0, scale: showSearch ? 1.1 : 1 }}
                    whileHover={{ rotate: showSearch ? 360 : 15, scale: 1.1, transition: { type: "spring", stiffness: 300, damping: 10 } }}
                    transition={{ type: "spring", stiffness: 260, damping: 25 }}
                  >
                    <Globe className={cn("w-4 h-4", showSearch ? "text-[#122336]" : "text-inherit")} />
                  </motion.div>
                </div>
                <AnimatePresence>
                  {showSearch && (
                    <motion.span
                      initial={{ width: 0, opacity: 0 }}
                      animate={{ width: "auto", opacity: 1 }}
                      exit={{ width: 0, opacity: 0 }}
                      transition={{ duration: 0.2 }}
                      className="text-xs font-bold overflow-hidden whitespace-nowrap text-[#122336] flex-shrink-0"
                    >
                      Search
                    </motion.span>
                  )}
                </AnimatePresence>
              </button>

              <CustomDivider />

              {/* Deep Think Toggle (Earthy Sage Green #B0C58A) */}
              <button
                type="button"
                onClick={() => handleToggleChange("think")}
                className={cn(
                  "rounded-full transition-all flex items-center gap-1 px-2.5 py-1 border h-8 cursor-pointer",
                  showThink
                    ? "bg-[#B0C58A]/35 border-[#B0C58A] text-[#1E2810] font-bold"
                    : "bg-transparent border-transparent text-stone-600 hover:text-stone-900 hover:bg-[#EADBCA]/40"
                )}
                title="Toggle Deep Reasoning"
              >
                <div className="w-5 h-5 flex items-center justify-center flex-shrink-0">
                  <motion.div
                    animate={{ rotate: showThink ? 360 : 0, scale: showThink ? 1.1 : 1 }}
                    whileHover={{ rotate: showThink ? 360 : 15, scale: 1.1, transition: { type: "spring", stiffness: 300, damping: 10 } }}
                    transition={{ type: "spring", stiffness: 260, damping: 25 }}
                  >
                    <BrainCog className={cn("w-4 h-4", showThink ? "text-[#1E2810]" : "text-inherit")} />
                  </motion.div>
                </div>
                <AnimatePresence>
                  {showThink && (
                    <motion.span
                      initial={{ width: 0, opacity: 0 }}
                      animate={{ width: "auto", opacity: 1 }}
                      exit={{ width: 0, opacity: 0 }}
                      transition={{ duration: 0.2 }}
                      className="text-xs font-bold overflow-hidden whitespace-nowrap text-[#1E2810] flex-shrink-0"
                    >
                      Think
                    </motion.span>
                  )}
                </AnimatePresence>
              </button>

              <CustomDivider />

              {/* Canvas Toggle (Sunny Golden Ochre #FCE77A) */}
              <button
                type="button"
                onClick={handleCanvasToggle}
                className={cn(
                  "rounded-full transition-all flex items-center gap-1 px-2.5 py-1 border h-8 cursor-pointer",
                  showCanvas
                    ? "bg-[#FCE77A]/40 border-[#FCE77A] text-[#2E2502] font-bold"
                    : "bg-transparent border-transparent text-stone-600 hover:text-stone-900 hover:bg-[#EADBCA]/40"
                )}
                title="Toggle Academic Canvas"
              >
                <div className="w-5 h-5 flex items-center justify-center flex-shrink-0">
                  <motion.div
                    animate={{ rotate: showCanvas ? 360 : 0, scale: showCanvas ? 1.1 : 1 }}
                    whileHover={{ rotate: showCanvas ? 360 : 15, scale: 1.1, transition: { type: "spring", stiffness: 300, damping: 10 } }}
                    transition={{ type: "spring", stiffness: 260, damping: 25 }}
                  >
                    <FolderCode className={cn("w-4 h-4", showCanvas ? "text-[#2E2502]" : "text-inherit")} />
                  </motion.div>
                </div>
                <AnimatePresence>
                  {showCanvas && (
                    <motion.span
                      initial={{ width: 0, opacity: 0 }}
                      animate={{ width: "auto", opacity: 1 }}
                      exit={{ width: 0, opacity: 0 }}
                      transition={{ duration: 0.2 }}
                      className="text-xs font-bold overflow-hidden whitespace-nowrap text-[#2E2502] flex-shrink-0"
                    >
                      Canvas
                    </motion.span>
                  )}
                </AnimatePresence>
              </button>
            </div>
          </div>

          {/* Action Trigger Button (High-Contrast Obsidian Send / Sarvam Mic) */}
          <PromptInputAction
            tooltip={
              isTranscribing
                ? "Translating via Sarvam AI..."
                : isLoading
                ? "Stop generation"
                : isRecording
                ? "Stop & translate via Sarvam AI"
                : hasContent
                ? "Send message"
                : voiceMode === "translate"
                ? "Voice input (Sarvam Auto-Translate → EN)"
                : "Voice input (Sarvam Indian English)"
            }
          >
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className={cn(
                "h-8 w-8 rounded-full transition-all duration-200 cursor-pointer shadow-xs",
                isTranscribing
                  ? "!bg-[#F3D66B] hover:!bg-[#F3D66B] !text-[#2B2305]"
                  : isRecording
                  ? "!bg-[#F4B8DA] hover:!bg-[#F7C5E1] !text-[#3E172E]"
                  : hasContent
                  ? "!bg-[#141416] hover:!bg-black !text-white shadow-md"
                  : "!bg-[#EAE2D3] hover:!bg-[#DED3C0] !text-[#141416]"
              )}
              onClick={() => {
                if (isTranscribing) return;
                if (isRecording) stopVoiceRecording(false);
                else if (hasContent) handleSubmit();
                else void startVoiceRecording();
              }}
              disabled={(isLoading && !hasContent) || isTranscribing}
            >
              {isTranscribing ? (
                <Loader2 className="h-4 w-4 animate-spin text-[#2B2305]" />
              ) : isLoading ? (
                <Square className="h-3.5 w-3.5 fill-white text-white animate-pulse" />
              ) : isRecording ? (
                <StopCircle className="h-5 w-5 text-[#3E172E]" />
              ) : hasContent ? (
                <ArrowUp className="h-4 w-4 text-white stroke-[2.4]" />
              ) : (
                <Mic className="h-4.5 w-4.5 text-[#141416] transition-colors" />
              )}
            </Button>
          </PromptInputAction>
        </PromptInputActions>
      </PromptInput>

      <ImageViewDialog imageUrl={selectedImage} onClose={() => setSelectedImage(null)} />
    </>
  );
});

PromptInputBox.displayName = "PromptInputBox";
