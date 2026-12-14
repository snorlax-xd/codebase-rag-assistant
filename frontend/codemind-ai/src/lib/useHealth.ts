"use client";

// One shared GET /health poll for every component that shows backend status (decision D2).
// Polls every 30 s while at least one component is mounted; refreshHealth() forces a check.

import { useEffect, useState } from "react";

import { getHealth } from "@/lib/api/client";
import type { HealthState } from "@/lib/health";

const POLL_MS = 30_000;

let state: HealthState = { health: null, error: null, checkedAt: null };
const listeners = new Set<(s: HealthState) => void>();
let timer: ReturnType<typeof setInterval> | undefined;
let inFlight: Promise<void> | null = null;

function publish(next: HealthState) {
  state = next;
  listeners.forEach((listener) => listener(state));
}

export function refreshHealth(): Promise<void> {
  if (inFlight) return inFlight;
  inFlight = getHealth()
    .then((health) => publish({ health, error: null, checkedAt: Date.now() }))
    .catch((err: unknown) =>
      publish({
        health: null,
        error:
          err instanceof TypeError
            ? "Cannot reach the backend. Is it running? (audit/local/status.ps1)"
            : err instanceof Error
              ? err.message
              : "Health check failed.",
        checkedAt: Date.now(),
      })
    )
    .finally(() => {
      inFlight = null;
    });
  return inFlight;
}

export function useHealth(): HealthState {
  const [current, setCurrent] = useState<HealthState>(state);
  useEffect(() => {
    listeners.add(setCurrent);
    // The first subscriber starts the shared poll; later ones got the latest state from
    // useState(state) and receive every update through publish().
    if (listeners.size === 1) {
      void refreshHealth();
      timer = setInterval(() => void refreshHealth(), POLL_MS);
    }
    return () => {
      listeners.delete(setCurrent);
      if (listeners.size === 0) clearInterval(timer);
    };
  }, []);
  return current;
}
