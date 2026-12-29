"use client";

import { useEffect, useRef, useState } from "react";
import { supabase } from "./supabase";

export type RealtimeConnectionStatus = "CONNECTING" | "LIVE" | "RECONNECTING";

interface UseSupabaseRealtimeOptions {
  channelName: string;
  tables: string[];
  onEvent: (table: string, eventType: string) => void;
  enabled?: boolean;
  debounceMs?: number;
}

/**
 * Subscribes to Supabase Postgres Changes across multiple tables with trailing debounce
 * so rapid burst kiosk scans trigger one coalesced data reload.
 */
export function useSupabaseRealtime({
  channelName,
  tables,
  onEvent,
  enabled = true,
  debounceMs = 250,
}: UseSupabaseRealtimeOptions): RealtimeConnectionStatus {
  const [status, setStatus] = useState<RealtimeConnectionStatus>("CONNECTING");
  const callbackRef = useRef(onEvent);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const tablesKey = tables.join(",");

  useEffect(() => {
    callbackRef.current = onEvent;
  }, [onEvent]);

  useEffect(() => {
    if (!enabled || tables.length === 0) return;

    setStatus("CONNECTING");
    let channel = supabase.channel(channelName);

    for (const table of tables) {
      channel = channel.on(
        "postgres_changes",
        { event: "*", schema: "public", table },
        (payload) => {
          if (timerRef.current) clearTimeout(timerRef.current);
          timerRef.current = setTimeout(() => {
            callbackRef.current(table, payload.eventType);
          }, debounceMs);
        }
      );
    }

    channel.subscribe((subStatus) => {
      if (subStatus === "SUBSCRIBED") {
        setStatus("LIVE");
      } else if (subStatus === "CHANNEL_ERROR" || subStatus === "TIMED_OUT" || subStatus === "CLOSED") {
        setStatus("RECONNECTING");
      }
    });

    const handleVisibility = () => {
      if (document.visibilityState === "visible") {
        callbackRef.current("visibility", "FOCUS");
      }
    };
    window.addEventListener("focus", handleVisibility);
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      window.removeEventListener("focus", handleVisibility);
      document.removeEventListener("visibilitychange", handleVisibility);
      if (timerRef.current) clearTimeout(timerRef.current);
      supabase.removeChannel(channel);
    };
    // tablesKey stabilizes the array subscription cleanly without object-identity churn
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [channelName, tablesKey, enabled, debounceMs]);

  return status;
}
