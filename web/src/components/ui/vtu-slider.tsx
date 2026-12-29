"use client";

import * as React from "react";
import * as SliderPrimitive from "@radix-ui/react-slider";
import { cn } from "@/lib/utils";

interface VtuSliderProps extends React.ComponentPropsWithoutRef<typeof SliderPrimitive.Root> {
  tone?: "obsidian" | "emerald" | "amber" | "rose";
}

const RANGE_TONE: Record<NonNullable<VtuSliderProps["tone"]>, string> = {
  obsidian: "bg-[#111113]",
  emerald: "bg-[#5F733C]",
  amber: "bg-[#B78B07]",
  rose: "bg-[#BE123C]",
};

/**
 * Accessible Radix UI Slider for the Interactive VTU 85% Recovery Simulator.
 */
export const VtuSlider = React.forwardRef<
  React.ElementRef<typeof SliderPrimitive.Root>,
  VtuSliderProps
>(({ className, tone = "obsidian", ...props }, ref) => (
  <SliderPrimitive.Root
    ref={ref}
    className={cn(
      "relative flex w-full touch-none select-none items-center py-2 cursor-pointer",
      className
    )}
    {...props}
  >
    <SliderPrimitive.Track className="relative h-2 w-full grow overflow-hidden rounded-full bg-[#ECE5D8]">
      <SliderPrimitive.Range className={cn("absolute h-full rounded-full transition-colors", RANGE_TONE[tone])} />
    </SliderPrimitive.Track>
    <SliderPrimitive.Thumb className="block h-5 w-5 rounded-full border-2 border-[#111113] bg-white shadow-md ring-offset-[#FAF5EC] transition-transform hover:scale-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#111113] focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50" />
  </SliderPrimitive.Root>
));
VtuSlider.displayName = "VtuSlider";
