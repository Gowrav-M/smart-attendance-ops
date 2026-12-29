"use client";

import React, { createContext, useContext, useEffect, useState, useCallback } from "react";
import Image from "next/image";
import { Download, Share, X } from "lucide-react";

interface BeforeInstallPromptEvent extends Event {
  readonly platforms: string[];
  readonly userChoice: Promise<{ outcome: "accepted" | "dismissed"; platform: string }>;
  prompt(): Promise<void>;
}

interface PwaInstallContextValue {
  canInstall: boolean;
  isStandalone: boolean;
  isIos: boolean;
  triggerInstall: () => Promise<void>;
}

const PwaInstallContext = createContext<PwaInstallContextValue>({
  canInstall: false,
  isStandalone: false,
  isIos: false,
  triggerInstall: async () => {},
});

export function usePwaInstall() {
  return useContext(PwaInstallContext);
}

export function PwaInstallProvider({ children }: { children: React.ReactNode }) {
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [isStandalone, setIsStandalone] = useState(false);
  const [isIos, setIsIos] = useState(false);
  const [showIosGuide, setShowIosGuide] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;

    const nav = window.navigator as Navigator & { standalone?: boolean };
    const standalone =
      window.matchMedia?.("(display-mode: standalone)").matches || Boolean(nav.standalone);
    setIsStandalone(standalone);

    const ua = nav.userAgent.toLowerCase();
    const iosDevice = /iphone|ipad|ipod/.test(ua) && !/crios|fxios/.test(ua);
    setIsIos(iosDevice);

    // Register service worker safely so Android / Chrome promote native WebAPK install
    if ("serviceWorker" in nav) {
      nav.serviceWorker
        .register("/sw.js", { scope: "/" })
        .catch((err) => console.warn("Service worker registration skipped:", err));
    }

    const handleBeforeInstallPrompt = (event: Event) => {
      event.preventDefault();
      setDeferredPrompt(event as BeforeInstallPromptEvent);
    };

    const handleAppInstalled = () => {
      setDeferredPrompt(null);
      setIsStandalone(true);
      setShowIosGuide(false);
    };

    window.addEventListener("beforeinstallprompt", handleBeforeInstallPrompt);
    window.addEventListener("appinstalled", handleAppInstalled);

    return () => {
      window.removeEventListener("beforeinstallprompt", handleBeforeInstallPrompt);
      window.removeEventListener("appinstalled", handleAppInstalled);
    };
  }, []);

  const triggerInstall = useCallback(async () => {
    if (deferredPrompt) {
      await deferredPrompt.prompt();
      const choice = await deferredPrompt.userChoice;
      if (choice.outcome === "accepted") {
        setDeferredPrompt(null);
      }
      return;
    }
    if (isIos) {
      setShowIosGuide(true);
    }
  }, [deferredPrompt, isIos]);

  const canInstall = !isStandalone && (Boolean(deferredPrompt) || isIos);

  return (
    <PwaInstallContext.Provider value={{ canInstall, isStandalone, isIos, triggerInstall }}>
      {children}

      {showIosGuide && (
        <div
          className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-4 bg-black/50 backdrop-blur-xs"
          onClick={() => setShowIosGuide(false)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-sm bg-white border border-[#EAE2D3] rounded-[28px] p-6 shadow-2xl space-y-4 text-[#141416]"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Image
                  src="/icons/icon-192.png"
                  alt="Smart Attendance"
                  width={36}
                  height={36}
                  className="w-9 h-9 rounded-xl shadow-xs shrink-0"
                />
                <div>
                  <div className="text-sm font-bold">Install Smart Attendance</div>
                  <div className="text-[11px] text-[#6E685F]">Add to iPhone / iPad Home Screen</div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowIosGuide(false)}
                aria-label="Close install guide"
                className="w-8 h-8 rounded-full bg-[#FAF7F2] border border-[#EAE2D3] flex items-center justify-center text-[#524C44]"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <ol className="text-xs text-[#463F34] space-y-2.5 bg-[#FAF7F2] rounded-2xl p-4 border border-[#EAE2D3]">
              <li className="flex items-center gap-2">
                <span className="w-5 h-5 rounded-full bg-[#F3D66B] text-[#2B2305] font-bold text-[10px] flex items-center justify-center shrink-0">
                  1
                </span>
                <span>
                  Tap the <Share className="w-3.5 h-3.5 inline mx-0.5 text-[#141416]" /> <strong>Share</strong> icon in Safari.
                </span>
              </li>
              <li className="flex items-center gap-2">
                <span className="w-5 h-5 rounded-full bg-[#F3D66B] text-[#2B2305] font-bold text-[10px] flex items-center justify-center shrink-0">
                  2
                </span>
                <span>
                  Scroll down and tap <strong>Add to Home Screen</strong>.
                </span>
              </li>
            </ol>
          </div>
        </div>
      )}
    </PwaInstallContext.Provider>
  );
}

export function PwaInstallButton({
  className = "",
  label = "Install App",
  onAfterClick,
}: {
  className?: string;
  label?: string;
  onAfterClick?: () => void;
}) {
  const { canInstall, triggerInstall } = usePwaInstall();

  if (!canInstall) return null;

  return (
    <button
      type="button"
      onClick={() => {
        void triggerInstall();
        onAfterClick?.();
      }}
      className={
        className ||
        "inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-bold bg-[#F3D66B] hover:bg-[#EED05B] text-[#2B2305] border border-[#DFBF51] shadow-xs transition-all cursor-pointer"
      }
    >
      <Download className="w-3.5 h-3.5" />
      <span>{label}</span>
    </button>
  );
}
