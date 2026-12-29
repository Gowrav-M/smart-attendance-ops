"use client";

import React, { useState } from "react";
import { type DateRange } from "react-day-picker";
import { format } from "date-fns";
import { Calendar as CalendarIcon, Sparkles } from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { Calendar } from "@/components/ui/calendar-range-select-utils/calendar";
import { cn } from "@/lib/utils";

export interface CustomRangeSelectProps {
  mode?: "range" | "single";
  onModeChange?: (mode: "range" | "single") => void;
  selectedRange?: DateRange;
  onRangeSelect?: (range: DateRange | undefined) => void;
  selectedDate?: Date;
  onDateSelect?: (date: Date | undefined) => void;
  defaultMonth?: Date;
  className?: string;
  allowModeSwitch?: boolean;
}

const CustomRangeSelectDemo = ({
  mode: initialMode = "range",
  onModeChange,
  selectedRange: externalRange,
  onRangeSelect,
  selectedDate: externalDate,
  onDateSelect,
  defaultMonth,
  className,
  allowModeSwitch = false,
}: CustomRangeSelectProps = {}) => {
  const [internalMode, setInternalMode] = useState<"range" | "single">(initialMode);
  React.useEffect(() => {
    setInternalMode(initialMode);
  }, [initialMode]);

  const activeMode = allowModeSwitch ? internalMode : initialMode;

  const handleModeSwitch = (nextMode: "range" | "single") => {
    setInternalMode(nextMode);
    onModeChange?.(nextMode);
  };

  const [internalRange, setInternalRange] = useState<DateRange | undefined>({
    from: new Date(2026, 5, 4),
    to: new Date(2026, 5, 17),
  });

  const [internalDate, setInternalDate] = useState<Date | undefined>(
    new Date(2026, 10, 17)
  );

  const dateRange = externalRange !== undefined ? externalRange : internalRange;
  const setDateRange = onRangeSelect || setInternalRange;

  const singleDate = externalDate !== undefined ? externalDate : internalDate;
  const setSingleDate = onDateSelect || setInternalDate;

  const [visibleMonth, setVisibleMonth] = useState<Date>(
    () => defaultMonth || dateRange?.from || singleDate || new Date(2026, 10, 1)
  );
  const defaultYear = defaultMonth?.getFullYear();
  const defaultMon = defaultMonth?.getMonth();
  React.useEffect(() => {
    if (defaultYear !== undefined && defaultMon !== undefined) {
      setVisibleMonth(new Date(defaultYear, defaultMon, 1));
    }
  }, [defaultYear, defaultMon]);

  // Smart reset-and-start-fresh range selector handler
  const handleRangeSelect = (newRange: DateRange | undefined, selectedDay: Date) => {
    if (!selectedDay) {
      setDateRange(newRange);
      return;
    }

    // 1. If both from and to are already selected, start a fresh range starting at clicked day
    if (dateRange?.from && dateRange?.to) {
      setDateRange({ from: selectedDay, to: undefined });
      return;
    }

    // 2. If from exists and awaiting to: normalize day keys so time-of-day offsets never break comparison
    if (dateRange?.from && !dateRange.to) {
      const fromKey = format(dateRange.from, "yyyy-MM-dd");
      const clickedKey = format(selectedDay, "yyyy-MM-dd");
      if (clickedKey === fromKey) {
        setDateRange({ from: selectedDay, to: undefined });
        return;
      }
      if (clickedKey < fromKey) {
        setDateRange({ from: selectedDay, to: dateRange.from });
        return;
      }
      setDateRange({ from: dateRange.from, to: selectedDay });
      return;
    }

    setDateRange({ from: selectedDay, to: undefined });
  };

  // Selected range label formatting
  const rangeLabel = React.useMemo(() => {
    if (activeMode === "single") {
      return singleDate ? format(singleDate, "MMM d, yyyy") : "Select a date";
    }
    if (dateRange?.from) {
      if (dateRange.to) {
        return `${format(dateRange.from, "MMM d")} - ${format(dateRange.to, "MMM d, yyyy")}`;
      }
      return `${format(dateRange.from, "MMM d, yyyy")} (Select end date)`;
    }
    return "Select date range";
  }, [activeMode, singleDate, dateRange]);

  return (
    <div className={cn("space-y-3", className)}>
      {/* Dynamic Animated Status Header */}
      <div className="flex items-center justify-between px-1">
        <div className="flex items-center space-x-2">
          <div className="w-7 h-7 rounded-full bg-[#FAF5EC] border border-[#EAE5DC] flex items-center justify-center text-[#18181B] shadow-xs">
            <CalendarIcon className="w-3.5 h-3.5" />
          </div>
          <div className="text-xs font-semibold text-[#1C1917] tracking-tight">
            {rangeLabel}
          </div>
        </div>

        {allowModeSwitch && (
          <div className="flex items-center bg-[#F3EFE7] p-0.5 rounded-full border border-[#EAE5DC] text-[10px] font-bold">
            <button
              type="button"
              onClick={() => handleModeSwitch("single")}
              className={cn(
                "px-2.5 py-1 rounded-full transition-all duration-200",
                activeMode === "single"
                  ? "bg-white text-[#18181B] shadow-xs"
                  : "text-[#736E65] hover:text-[#18181B]"
              )}
            >
              Day
            </button>
            <button
              type="button"
              onClick={() => handleModeSwitch("range")}
              className={cn(
                "px-2.5 py-1 rounded-full transition-all duration-200",
                activeMode === "range"
                  ? "bg-[#18181B] text-white shadow-xs"
                  : "text-[#736E65] hover:text-[#18181B]"
              )}
            >
              Range
            </button>
          </div>
        )}
      </div>

      {/* Animated DayPicker Card */}
      <motion.div
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25, ease: "easeOut" }}
        className="rounded-[24px] border border-[#EAE5DC] bg-white p-3 shadow-xs overflow-hidden"
      >
        <AnimatePresence mode="wait">
          {activeMode === "range" ? (
            <motion.div
              key="range-calendar"
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.98 }}
              transition={{ duration: 0.2 }}
            >
              <Calendar
                mode="range"
                month={visibleMonth}
                onMonthChange={setVisibleMonth}
                selected={dateRange}
                onSelect={(range, selectedDay) => handleRangeSelect(range, selectedDay)}
                className="w-full flex justify-center"
              />
            </motion.div>
          ) : (
            <motion.div
              key="single-calendar"
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.98 }}
              transition={{ duration: 0.2 }}
            >
              <Calendar
                mode="single"
                month={visibleMonth}
                onMonthChange={setVisibleMonth}
                selected={singleDate}
                onSelect={setSingleDate}
                className="w-full flex justify-center"
              />
            </motion.div>
          )}
        </AnimatePresence>

        {/* Quick helper tip banner */}
        <div className="mt-2 pt-2 border-t border-[#EAE5DC]/60 flex items-center justify-between text-[10px] text-[#736E65] px-1">
          <div className="flex items-center space-x-1.5">
            <Sparkles className="w-3 h-3 text-[#FFC837]" />
            <span>
              {activeMode === "range"
                ? "Tap start and end dates to filter timeline"
                : "Tap any day to preview timetable & biometric logs"}
            </span>
          </div>
          {dateRange?.from && activeMode === "range" && (
            <button
              type="button"
              onClick={() => setDateRange(undefined)}
              className="text-[#18181B] font-bold hover:underline"
            >
              Reset
            </button>
          )}
        </div>
      </motion.div>
    </div>
  );
};

export { CustomRangeSelectDemo };
export default CustomRangeSelectDemo;
