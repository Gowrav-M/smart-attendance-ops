"use client"

import * as React from "react"
import { ChevronLeft, ChevronRight } from "lucide-react"
import {
  DayPicker,
  type DayPickerProps,
  type ClassNames,
} from "react-day-picker"

import { cn } from "@/lib/utils"
import { buttonVariants } from "@/components/ui/button"

export type CalendarProps = DayPickerProps & {
  className?: string;
  classNames?: Record<string, string | undefined>;
  showOutsideDays?: boolean;
};

function Calendar({
  className,
  classNames,
  showOutsideDays = true,
  ...props
}: CalendarProps) {
  const mergedClassNames: Record<string, string | undefined> = {
    months: "flex flex-col sm:flex-row space-y-4 sm:space-x-4 sm:space-y-0",
    month: "space-y-4",
    caption: "flex justify-center pt-1 relative items-center",
    caption_label: "text-sm font-semibold text-[#1C1917]",
    nav: "space-x-1 flex items-center",
    nav_button: cn(
      buttonVariants({ variant: "outline" }),
      "h-7 w-7 bg-transparent p-0 opacity-60 hover:opacity-100 transition-all rounded-full hover:bg-black/5"
    ),
    nav_button_previous: "absolute left-1",
    nav_button_next: "absolute right-1",
    table: "w-full border-collapse space-y-1",
    head_row: "flex justify-between",
    head_cell:
      "text-[#8C8881] rounded-md w-9 font-semibold text-[0.75rem] text-center",
    row: "flex w-full mt-2 justify-between",
    cell: "h-9 w-9 text-center text-sm p-0 relative [&:has(.day-range-end)]:rounded-r-full [&:has(.day-range-start)]:rounded-l-full [&:has(.day-range-middle)]:bg-amber-100/70 focus-within:relative focus-within:z-20 transition-all",
    day: cn(
      buttonVariants({ variant: "ghost" }),
      "h-9 w-9 p-0 font-medium aria-selected:opacity-100 rounded-full transition-all duration-200 hover:scale-105 active:scale-95 text-[#1C1917]"
    ),
    day_range_start: cn(
      "day-range-start !rounded-full !bg-[#18181B] !text-white shadow-xs font-bold relative z-10",
      classNames?.range_start,
      classNames?.day_range_start
    ),
    day_range_end: cn(
      "day-range-end !rounded-full !bg-[#18181B] !text-white shadow-xs font-bold relative z-10",
      classNames?.range_end,
      classNames?.day_range_end
    ),
    day_selected: cn(
      "!bg-[#18181B] !text-white hover:!bg-[#27272A] hover:!text-white focus:!bg-[#18181B] focus:!text-white shadow-xs font-bold",
      classNames?.day_selected
    ),
    day_today: cn(
      "!bg-[#FFC837] !text-[#18181B] font-bold shadow-xs",
      classNames?.today,
      classNames?.day_today
    ),
    day_outside: cn(
      "day-outside text-[#8C8881]/40 opacity-40",
      classNames?.day_outside
    ),
    day_disabled: cn("text-[#8C8881]/30 opacity-40 cursor-not-allowed", classNames?.day_disabled),
    day_range_middle: cn(
      "day-range-middle !bg-amber-100/90 !text-[#18181B] !font-bold !rounded-none hover:!bg-amber-200/90 hover:!text-[#18181B]",
      classNames?.range_middle,
      classNames?.day_range_middle
    ),
    day_hidden: "invisible",
    ...classNames,
  };

  return (
    <DayPicker
      showOutsideDays={showOutsideDays}
      className={cn("p-3", className)}
      classNames={mergedClassNames as ClassNames}
      components={{
        IconLeft: ({ className: iconClass, ...restProps }) => (
          <ChevronLeft className={cn("h-4 w-4", iconClass)} {...restProps} />
        ),
        IconRight: ({ className: iconClass, ...restProps }) => (
          <ChevronRight className={cn("h-4 w-4", iconClass)} {...restProps} />
        ),
      }}
      {...(props as DayPickerProps)}
    />
  )
}
Calendar.displayName = "Calendar"

export { Calendar }
