"use client";

import { useEffect, useRef } from "react";

import { USE_MOCKS, useAuth } from "@/lib/auth";
import { incidentStream } from "@/lib/realtime";

/** Shared transport, cleaned up on logout/unmount; reconnect always refetches. */
export function useIncidentEvents(refresh: () => void, incidentId?: string) {
  const { user } = useAuth();
  const latest = useRef(refresh);
  useEffect(() => {
    latest.current = refresh;
  }, [refresh]);
  useEffect(() => {
    if (USE_MOCKS || !user) return;
    return incidentStream.subscribe((event) => {
      if (document.visibilityState !== "visible") return;
      if (event.type === "ready" || event.type === "sync.required" || !incidentId || event.incident_id === incidentId) {
        latest.current();
      }
    });
  }, [user, incidentId]);
}
