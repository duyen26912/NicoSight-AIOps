"use client";

import { useEffect, useRef } from "react";

import { USE_MOCKS, useAuth } from "@/lib/auth";
import { useLiveUpdates } from "@/lib/live-updates";
import { incidentStream, type IncidentEvent } from "@/lib/realtime";
import { refetchesIncident, refetchesTrace } from "@/lib/realtime-filter";

/** Gom các sự kiện `diagnosis.step` tới dồn dập thành một lượt tải lại. */
export const STEP_COALESCE_MS = 400;

function useStream(onEvent: (event: IncidentEvent) => void) {
  const { user } = useAuth();
  const { live } = useLiveUpdates();
  const latest = useRef(onEvent);
  useEffect(() => {
    latest.current = onEvent;
  }, [onEvent]);
  useEffect(() => {
    if (USE_MOCKS || !user || !live) return;
    return incidentStream.subscribe((event) => {
      if (document.visibilityState === "visible") latest.current(event);
    });
  }, [user, live]);
}

/** Shared transport, cleaned up on logout/unmount; reconnect always refetches. Pause (Live/Pause) closes the subscription. */
export function useIncidentEvents(refresh: () => void, incidentId?: string) {
  useStream((event) => {
    if (refetchesIncident(event, incidentId)) refresh();
  });
}

/** `diagnosis.step` của incident đang xem (G5-31): gộp trong STEP_COALESCE_MS rồi mới tải lại trace. */
export function useDiagnosisSteps(refresh: () => void, incidentId: string) {
  const latest = useRef(refresh);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    latest.current = refresh;
  }, [refresh]);
  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
      timer.current = null;
    },
    [incidentId],
  );
  useStream((event) => {
    if (!refetchesTrace(event, incidentId) || timer.current) return;
    timer.current = setTimeout(() => {
      timer.current = null;
      latest.current();
    }, STEP_COALESCE_MS);
  });
}
