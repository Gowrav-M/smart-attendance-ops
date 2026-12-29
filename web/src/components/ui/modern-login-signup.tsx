"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import Image from "next/image";
import * as THREE from "three";
import { motion, AnimatePresence } from "framer-motion";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  GraduationCap,
  Loader2,
  Lock,
  Mail,
  ShieldCheck,
} from "lucide-react";
import { ISLAND_SPRING } from "@/components/dynamic-island";
import type { SignInAuthMode, SignInPageProps } from "@/components/ui/sign-in";

const GoogleIcon = () => (
  <svg viewBox="0 0 24 24" className="w-4 h-4 shrink-0" aria-hidden="true">
    <path
      fill="#4285F4"
      d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
    />
    <path
      fill="#34A853"
      d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
    />
    <path
      fill="#FBBC05"
      d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
    />
    <path
      fill="#EA4335"
      d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
    />
  </svg>
);

const VERTEX_SHADER = `
  precision mediump float;
  uniform vec2 u_resolution;
  out vec2 fragCoord;
  void main() {
    gl_Position = vec4(position, 1.0);
    fragCoord = (position.xy + 1.0) * 0.5 * u_resolution;
    fragCoord.y = u_resolution.y - fragCoord.y;
  }
`;

const FRAGMENT_SHADER = `
  precision mediump float;
  in vec2 fragCoord;

  uniform float u_time;
  uniform float u_opacities[10];
  uniform vec3 u_colors[6];
  uniform float u_total_size;
  uniform float u_dot_size;
  uniform vec2 u_resolution;
  uniform int u_reverse;

  out vec4 fragColor;

  float PHI = 1.61803398874989484820459;
  float random(vec2 xy) {
    return fract(tan(distance(xy * PHI, xy) * 0.5) * xy.x);
  }

  void main() {
    vec2 st = fragCoord.xy;
    st.x -= abs(floor((mod(u_resolution.x, u_total_size) - u_dot_size) * 0.5));
    st.y -= abs(floor((mod(u_resolution.y, u_total_size) - u_dot_size) * 0.5));

    float opacity = step(0.0, st.x) * step(0.0, st.y);
    vec2 st2 = vec2(int(st.x / u_total_size), int(st.y / u_total_size));

    float frequency = 5.0;
    float show_offset = random(st2);
    float rand = random(st2 * floor((u_time / frequency) + show_offset + frequency));
    opacity *= u_opacities[int(rand * 10.0)];
    opacity *= 1.0 - step(u_dot_size / u_total_size, fract(st.x / u_total_size));
    opacity *= 1.0 - step(u_dot_size / u_total_size, fract(st.y / u_total_size));

    vec3 color = u_colors[int(show_offset * 6.0)];

    float animation_speed_factor = 3.0;
    vec2 center_grid = u_resolution / 2.0 / u_total_size;
    float dist_from_center = distance(center_grid, st2);
    float timing_offset_intro = dist_from_center * 0.01 + (random(st2) * 0.15);

    opacity *= step(timing_offset_intro, u_time * animation_speed_factor);
    opacity *= clamp((1.0 - step(timing_offset_intro + 0.1, u_time * animation_speed_factor)) * 1.25, 1.0, 1.25);

    fragColor = vec4(color, opacity * 0.74);
  }
`;

export function ModernLoginSignup({
  authMode,
  title,
  description,
  onAdminSignIn,
  onGoogleSignIn,
  onResetPasswordSubmit,
  errorMsg,
  successMsg,
  isLoading = false,
  isGoogleLoading = false,
  isCloudConnected = false,
  initialAdminOpen = false,
}: SignInPageProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const [activeMode, setActiveMode] = useState<SignInAuthMode>(
    authMode ?? (initialAdminOpen ? "admin" : "sso")
  );
  const [showPassword, setShowPassword] = useState(false);
  const [emailValue, setEmailValue] = useState("");
  const [resetExpanded, setResetExpanded] = useState(false);
  const [resetEmail, setResetEmail] = useState("");

  useEffect(() => {
    if (authMode) {
      setActiveMode(authMode);
    }
  }, [authMode]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    let active = true;
    let animationId = 0;
    let renderer: THREE.WebGLRenderer | null = null;
    let geometry: THREE.PlaneGeometry | null = null;
    let material: THREE.ShaderMaterial | null = null;

    const prefersReducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const getSize = () => ({
      width: Math.max(container.clientWidth || window.innerWidth, 320),
      height: Math.max(container.clientHeight || window.innerHeight, 320),
    });

    try {
      const { width, height } = getSize();
      renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: false });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setSize(width, height, false);

      const scene = new THREE.Scene();
      const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);

      // Exact Intelly Warm Cream + Obsidian + 4 Pastel Palette colors in linear/sRGB shader space
      const uniforms = {
        u_time: { value: prefersReducedMotion ? 4.0 : 0.0 },
        u_resolution: { value: new THREE.Vector2(width * 2, height * 2) },
        u_opacities: { value: [0.22, 0.28, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85, 0.92, 1.0] },
        u_colors: {
          value: [
            new THREE.Vector3(0.078, 0.078, 0.086), // #141416 Obsidian Ink
            new THREE.Vector3(0.431, 0.408, 0.373), // #6E685F Warm Charcoal
            new THREE.Vector3(0.953, 0.839, 0.420), // #F3D66B Butter Honey Yellow
            new THREE.Vector3(0.957, 0.722, 0.855), // #F4B8DA Blossom Rose Pink
            new THREE.Vector3(0.765, 0.824, 0.557), // #C3D28E Botanical Olive Sage
            new THREE.Vector3(0.655, 0.780, 0.918), // #A7C7EA Soft Powdery Sky
          ],
        },
        u_total_size: { value: 22.0 },
        u_dot_size: { value: 6.0 },
        u_reverse: { value: 0 },
      };

      material = new THREE.ShaderMaterial({
        vertexShader: VERTEX_SHADER,
        fragmentShader: FRAGMENT_SHADER,
        uniforms,
        glslVersion: THREE.GLSL3,
        blending: THREE.NormalBlending,
        transparent: true,
        depthWrite: false,
      });

      geometry = new THREE.PlaneGeometry(2, 2);
      const mesh = new THREE.Mesh(geometry, material);
      scene.add(mesh);

      const startTime = performance.now();
      const renderFrame = () => {
        if (!active || !renderer) return;
        uniforms.u_time.value = prefersReducedMotion ? 4.0 : (performance.now() - startTime) / 1000.0;
        renderer.render(scene, camera);
        if (!prefersReducedMotion) {
          animationId = requestAnimationFrame(renderFrame);
        }
      };
      renderFrame();

      const handleResize = () => {
        if (!renderer) return;
        const next = getSize();
        renderer.setSize(next.width, next.height, false);
        uniforms.u_resolution.value.set(next.width * 2, next.height * 2);
        if (prefersReducedMotion) {
          renderer.render(scene, camera);
        }
      };

      window.addEventListener("resize", handleResize);
      return () => {
        active = false;
        window.removeEventListener("resize", handleResize);
        if (animationId) cancelAnimationFrame(animationId);
        geometry?.dispose();
        material?.dispose();
        renderer?.dispose();
      };
    } catch {
      // Graceful fallback to static warm cream radial backdrop when WebGL is unavailable
      return undefined;
    }
  }, []);

  const isAdminMode = activeMode === "admin";

  const handleResetSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (onResetPasswordSubmit) {
      await onResetPasswordSubmit(resetEmail);
    }
  };

  return (
    <div
      ref={containerRef}
      className="relative min-h-[calc(100dvh-68px)] w-full flex items-center justify-center overflow-hidden bg-[#F7F3EB] text-[#141416] px-4 py-8 sm:py-12"
    >
      {/* Animated WebGL Dot-Matrix Backdrop in Intelly Palette */}
      <canvas
        ref={canvasRef}
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 h-full w-full z-0"
      />

      {/* Soft Glass-Friendly Cream Halo Behind Card */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 z-[1]"
        style={{
          background:
            "radial-gradient(circle at 28% 24%, rgba(243, 214, 107, 0.22) 0%, transparent 45%), radial-gradient(circle at 74% 76%, rgba(244, 184, 218, 0.22) 0%, transparent 48%), radial-gradient(circle at center, rgba(247, 243, 235, 0.62) 0%, rgba(247, 243, 235, 0.28) 52%, rgba(247, 243, 235, 0.05) 100%)",
        }}
      />

      {/* Centered Frosted Glass Login Modal Card */}
      <motion.div
        initial={{ opacity: 0, y: 14, scale: 0.985 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={ISLAND_SPRING}
        className="relative z-[2] w-full max-w-[420px] rounded-[28px] bg-white/62 backdrop-blur-2xl border border-white/85 ring-1 ring-[#EAE2D3]/70 p-6 sm:p-8 shadow-[0_28px_72px_-20px_rgba(20,20,22,0.22),inset_0_1px_0_rgba(255,255,255,0.85)] flex flex-col items-center"
      >
        {/* Top Pastel Accent Hairline Strip */}
        <div
          aria-hidden="true"
          className="w-20 h-1 rounded-full mb-5 bg-gradient-to-r from-[#F3D66B] via-[#F4B8DA] to-[#C3D28E]"
        />

        {/* Brand Icon */}
        <div className="flex flex-col items-center gap-2 mb-4">
          <div className="w-12 h-12 rounded-2xl bg-[#111113]/95 backdrop-blur-md border border-white/20 shadow-lg flex items-center justify-center overflow-hidden p-1.5">
            <Image
              src="/icons/icon-192.png"
              alt="Smart Attendance"
              width={40}
              height={40}
              className="w-full h-full object-contain rounded-xl"
              priority
            />
          </div>

          {isAdminMode && (
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/65 backdrop-blur-md border border-white/80 ring-1 ring-[#EAE2D3]/60 text-[11px] font-semibold text-[#141416]">
              <span
                className={`w-2 h-2 rounded-full ${
                  isCloudConnected ? "bg-[#C3D28E] ring-2 ring-[#3F6212]/25 animate-pulse" : "bg-[#F3D66B]"
                }`}
              />
              <span>Admin Access</span>
            </div>
          )}
        </div>

        {/* Title & Subtitle */}
        <div className="w-full text-center space-y-1.5 mb-5">
          <h1 className="text-[22px] sm:text-2xl font-bold tracking-[-0.025em] text-[#141416]">
            {title ||
              (isAdminMode ? (
                <>
                  Administrator{" "}
                  <span className="font-serif italic font-normal text-[#463F34]">Sign In</span>
                </>
              ) : (
                <>
                  Sign in to{" "}
                  <span className="font-serif italic font-normal text-[#463F34]">Portal</span>
                </>
              ))}
          </h1>
          <p className="text-xs sm:text-[13px] text-[#5E584F] leading-relaxed">
            {description ||
              (isAdminMode
                ? "Enter your administrator email and password to continue."
                : "Sign in with your Google account to open your portal.")}
          </p>
        </div>

        {/* Mode Switcher Pill (Student/Faculty <-> Admin) */}
        <div className="w-full p-1 rounded-2xl bg-[#F2ECE0]/65 backdrop-blur-md border border-white/75 ring-1 ring-[#EAE2D3]/55 grid grid-cols-2 gap-1 mb-5">
          <button
            type="button"
            onClick={() => {
              setActiveMode("sso");
              setResetExpanded(false);
            }}
            className={`flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs font-semibold transition-all cursor-pointer ${
              !isAdminMode
                ? "bg-[#111113] text-white shadow-sm"
                : "text-[#6E685F] hover:text-[#141416]"
            }`}
          >
            <GraduationCap className="w-3.5 h-3.5" />
            <span>Student &amp; Faculty</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setActiveMode("admin");
              setResetExpanded(false);
            }}
            className={`flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs font-semibold transition-all cursor-pointer ${
              isAdminMode
                ? "bg-[#111113] text-white shadow-sm"
                : "text-[#6E685F] hover:text-[#141416]"
            }`}
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Admin</span>
          </button>
        </div>

        {/* Feedback Alerts */}
        <AnimatePresence mode="wait">
          {errorMsg && (
            <motion.div
              key="modern-auth-error"
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={ISLAND_SPRING}
              role="alert"
              className="w-full mb-4 flex items-start gap-2.5 p-3 rounded-2xl bg-[#FFF1F3] border border-[#F4B8DA] text-[#3E172E] text-xs leading-relaxed"
            >
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-[#BE123C]" />
              <span>{errorMsg}</span>
            </motion.div>
          )}
          {successMsg && (
            <motion.div
              key="modern-auth-success"
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={ISLAND_SPRING}
              role="status"
              className="w-full mb-4 flex items-start gap-2.5 p-3 rounded-2xl bg-[#F4F8EE] border border-[#C3D28E] text-[#212B10] text-xs leading-relaxed"
            >
              <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-[#3F6212]" />
              <span>{successMsg}</span>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Auth Body */}
        {!isAdminMode ? (
          <div className="w-full flex flex-col items-center">
            <button
              type="button"
              onClick={onGoogleSignIn}
              disabled={isGoogleLoading || isLoading}
              className="w-full py-3 px-4 rounded-xl bg-[#111113] hover:bg-[#1F1F24] active:scale-[0.99] text-white font-semibold text-sm transition-all flex items-center justify-center gap-2.5 shadow-md disabled:opacity-60 cursor-pointer"
            >
              {isGoogleLoading ? (
                <Loader2 className="w-4 h-4 animate-spin text-[#F3D66B]" />
              ) : (
                <span className="w-6 h-6 rounded-lg bg-white flex items-center justify-center shrink-0">
                  <GoogleIcon />
                </span>
              )}
              <span>{isGoogleLoading ? "Redirecting to Google..." : "Continue with Google"}</span>
              <ArrowRight className="w-4 h-4 text-[#F3D66B] ml-auto" />
            </button>

            <div className="h-[1px] bg-[#EAE2D3]/75 w-full my-4" />

            <div className="w-full grid grid-cols-2 gap-2.5">
              <div className="rounded-2xl border border-white/80 ring-1 ring-[#EAE2D3]/60 bg-white/55 backdrop-blur-md p-3 text-left shadow-xs">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-[#F4B8DA]" />
                  <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#5E584F]">
                    Students
                  </span>
                </div>
                <div className="text-xs font-semibold text-[#141416] mt-1">Campus Gmail</div>
                <div className="text-[11px] text-[#6E685F] mt-0.5">
                  Daily classes &amp; 85% tracker
                </div>
              </div>

              <div className="rounded-2xl border border-white/80 ring-1 ring-[#EAE2D3]/60 bg-white/55 backdrop-blur-md p-3 text-left shadow-xs">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-[#A7C7EA]" />
                  <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#5E584F]">
                    Faculty
                  </span>
                </div>
                <div className="text-xs font-semibold text-[#141416] mt-1">Staff Account</div>
                <div className="text-[11px] text-[#6E685F] truncate mt-0.5">
                  Classes &amp; insights
                </div>
              </div>
            </div>

            <div className="mt-4 text-xs text-[#5E584F]">
              Administrator?{" "}
              <button
                type="button"
                onClick={() => setActiveMode("admin")}
                className="font-semibold text-[#141416] hover:underline underline-offset-4 cursor-pointer"
              >
                Use password sign-in
              </button>
            </div>
          </div>
        ) : resetExpanded ? (
          <form onSubmit={handleResetSubmit} noValidate className="w-full flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <label htmlFor="modern-reset-email" className="text-xs font-semibold text-[#141416]">
                Institutional Password Recovery
              </label>
              <button
                type="button"
                onClick={() => setResetExpanded(false)}
                className="text-xs font-semibold text-[#6E685F] hover:text-[#141416] cursor-pointer"
              >
                Back to Sign In
              </button>
            </div>

            <div className="relative flex items-center rounded-xl border border-white/80 ring-1 ring-[#EAE2D3]/60 bg-white/65 backdrop-blur-md px-3 focus-within:border-[#141416] focus-within:bg-white/90 transition-colors">
              <Mail className="w-4 h-4 text-[#6E685F] shrink-0" />
              <input
                id="modern-reset-email"
                type="email"
                required
                value={resetEmail}
                onChange={(e) => setResetEmail(e.target.value)}
                placeholder="admin@institution.edu.in"
                className="w-full bg-transparent text-sm py-2.5 px-2.5 text-[#141416] placeholder:text-[#8C867B] focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={isLoading}
              className="w-full py-3 rounded-xl bg-[#111113] hover:bg-[#1F1F24] text-white font-semibold text-sm transition-all flex items-center justify-center gap-2 disabled:opacity-60 cursor-pointer"
            >
              {isLoading && <Loader2 className="w-4 h-4 animate-spin text-[#F3D66B]" />}
              <span>Send Recovery Link</span>
            </button>
          </form>
        ) : (
          <form onSubmit={onAdminSignIn} noValidate className="w-full flex flex-col gap-3">
            <div className="text-left space-y-1">
              <label htmlFor="modern-admin-email" className="text-xs font-semibold text-[#5E584F] block">
                Email Address or Alias
              </label>
              <input
                id="modern-admin-email"
                name="email"
                type="email"
                autoComplete="username"
                required
                value={emailValue}
                onChange={(e) => setEmailValue(e.target.value)}
                placeholder="admin@institution.edu.in"
                className="w-full rounded-xl border border-white/80 ring-1 ring-[#EAE2D3]/60 bg-white/65 backdrop-blur-md px-3.5 py-2.5 text-sm text-[#141416] placeholder:text-[#8C867B] focus:border-[#141416] focus:bg-white/90 focus:outline-none transition-colors"
              />
            </div>

            <div className="text-left space-y-1">
              <label htmlFor="modern-admin-password" className="text-xs font-semibold text-[#5E584F] block">
                Password
              </label>
              <div className="relative">
                <input
                  id="modern-admin-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  placeholder="Enter your password"
                  className="w-full rounded-xl border border-white/80 ring-1 ring-[#EAE2D3]/60 bg-white/65 backdrop-blur-md px-3.5 py-2.5 pr-10 text-sm text-[#141416] placeholder:text-[#8C867B] focus:border-[#141416] focus:bg-white/90 focus:outline-none transition-colors"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute inset-y-0 right-2.5 flex items-center px-1 text-[#6E685F] hover:text-[#141416] cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <div className="flex items-center justify-between text-xs pt-0.5">
              <label className="flex items-center gap-2 cursor-pointer select-none text-[#463F34]">
                <input
                  type="checkbox"
                  name="rememberMe"
                  defaultChecked
                  className="rounded border-[#EAE2D3] accent-[#141416]"
                />
                <span>Keep me signed in</span>
              </label>
              <button
                type="button"
                onClick={() => {
                  setResetEmail(emailValue.includes("@") ? emailValue : "");
                  setResetExpanded(true);
                }}
                className="font-semibold text-[#141416] hover:underline underline-offset-4 cursor-pointer"
              >
                Reset password
              </button>
            </div>

            <button
              type="submit"
              disabled={isLoading || isGoogleLoading}
              className="mt-1 w-full py-3 rounded-xl bg-[#111113] hover:bg-[#1F1F24] active:scale-[0.99] text-white font-semibold text-sm transition-all flex items-center justify-center gap-2 shadow-md disabled:opacity-60 cursor-pointer"
            >
              {isLoading ? (
                <Loader2 className="w-4 h-4 animate-spin text-[#F3D66B]" />
              ) : (
                <>
                  <Lock className="w-4 h-4 text-[#F3D66B]" />
                  <span>Continue with Email</span>
                </>
              )}
            </button>

            <div className="h-[1px] bg-[#EAE2D3] w-full my-1" />

            <div className="text-center text-xs text-[#6E685F]">
              Student or Faculty?{" "}
              <button
                type="button"
                onClick={() => setActiveMode("sso")}
                className="font-semibold text-[#141416] hover:underline underline-offset-4 cursor-pointer"
              >
                Use Google SSO
              </button>
            </div>
          </form>
        )}

        {/* Legal Footer */}
        <div className="mt-5 text-[11px] text-[#5E584F] leading-relaxed text-center">
          By signing in, you agree to our{" "}
          <Link href="/terms" className="text-[#141416] underline underline-offset-2 hover:text-[#463F34]">
            Terms of Service
          </Link>{" "}
          and{" "}
          <Link href="/privacy" className="text-[#141416] underline underline-offset-2 hover:text-[#463F34]">
            Privacy Policy
          </Link>
          .
        </div>
      </motion.div>
    </div>
  );
}

export default ModernLoginSignup;
