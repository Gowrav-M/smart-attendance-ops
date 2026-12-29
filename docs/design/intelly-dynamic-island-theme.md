# Task: Intelly Neo-Bento & Dynamic Island Theme Transformation

## 1. Objectives
- Transform the entire Smart Attendance application (`/`, `/faculty`, `/faculty/assistant`) to the **Intelly Neo-Bento Warm Pastel & Dynamic Island** design system.
- Base Canvas: Warm Vanilla Cream (`#FAF5EC` / `#F8F3EA`) with smooth generous corner radii (`rounded-[32px]`, `rounded-3xl`).
- Dynamic Island Elements:
  - Left navigation sidebar styled as a floating obsidian Dynamic Island pill (`bg-[#111111] text-white rounded-[28px] shadow-2xl`).
  - Top navigation elements styled as pill capsules (`rounded-full`).
  - Action buttons styled as sleek Dynamic Island black pills (`bg-[#111111] text-white rounded-full hover:scale-[1.02] active:scale-[0.98] transition-all`).
- 4 Signature Pastel Bento Cards:
  1. **Sunny Golden Ochre (`#FCE77A`, text `#2E2502`)**: Total Enrolled (64 Students) with decorative geometric accents.
  2. **Soft Blossom Rose (`#FFCCD8`, text `#3B1724`)**: Present in Session / Real-Time lecture telemetry.
  3. **Earthy Sage Green (`#B0C58A`, text `#1E2810`)**: VTU 2022 Section Compliance (89.1% statutory gate).
  4. **Pastel Steel Sky Blue (`#A2BDDB`, text `#122336`)**: Classroom Edge Kiosk (YuNet + SFace on-premise hardware).
- Student Roster & Timetable:
  - Soft pill container rows with category icons and status badges.
  - Right schedule & calendar column integrated directly into the faculty workstation.
- Floating Assistant Drawer & Trigger:
  - Preserve all animations, camera snapshot controls, and AI prompt box functionality while styling the drawer container and trigger to harmoniously complement the Dynamic Island / Warm Pastel aesthetic.

## 2. Affected Files
- `web/src/app/globals.css`
- `web/src/components/navbar.tsx`
- `web/src/app/page.tsx`
- `web/src/app/faculty/page.tsx`
- `web/src/app/faculty/assistant/page.tsx`
- `web/src/components/hermes-assistant-drawer.tsx`
- `web/src/components/interactive-attendance-table.tsx`
- `web/src/components/markdown-renderer.tsx`

## 3. Verification & Deployment Steps
- Run `npm --prefix web run build` to verify clean Next.js build.
- Prebuild Vercel output and resolve Windows symlinks.
- Deploy to Vercel production.
- Capture live screenshots of `/faculty` and `/` using Playwright.
- Verify corner radius, dynamic island pill aesthetics, and pastel bento color balance.
