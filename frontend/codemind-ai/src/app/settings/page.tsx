"use client";

// Settings (CM-056, decisions D1 and D3): two browser preferences that apply immediately,
// and the backend's effective configuration, read-only. Controls that could not work (model
// picker, temperature, indexing depth, ignore patterns, custom instructions, theme) are gone.

import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import { RefreshCw } from "lucide-react";

import AppShell from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { getConfig, type ConfigEntry, type EffectiveConfig } from "@/lib/api/client";
import {
  DEFAULT_PREFERENCES,
  FONT_SIZES,
  readPreferences,
  updatePreferences,
  type Preferences,
} from "@/lib/preferences";

type ConfigState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; config: EffectiveConfig };

function formatValue(entry: ConfigEntry): string {
  if (typeof entry.value === "number" && /BYTES$/.test(entry.env)) {
    const mb = entry.value / (1024 * 1024);
    return mb >= 1 ? `${entry.value.toLocaleString()} (${mb.toFixed(mb >= 10 ? 0 : 1)} MB)` : entry.value.toLocaleString();
  }
  if (typeof entry.value === "number") return entry.value.toLocaleString();
  return String(entry.value);
}

function groupEntries(entries: ConfigEntry[]): [string, ConfigEntry[]][] {
  const groups = new Map<string, ConfigEntry[]>();
  for (const entry of entries) groups.set(entry.group, [...(groups.get(entry.group) ?? []), entry]);
  return Array.from(groups.entries());
}

function Row({ label, description, children }: { label: string; description: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-4 p-5 md:flex-row md:items-center md:justify-between">
      <div className="md:max-w-md">
        <p className="font-semibold text-on-surface">{label}</p>
        <p className="mt-1 text-sm text-on-surface-variant">{description}</p>
      </div>
      <div className="w-full md:w-auto md:min-w-[200px]">{children}</div>
    </div>
  );
}

export default function SettingsPage() {
  const [prefs, setPrefs] = useState<Preferences>(DEFAULT_PREFERENCES);
  const [saved, setSaved] = useState(false);
  const [config, setConfig] = useState<ConfigState>({ status: "loading" });

  const loadConfig = useCallback(async () => {
    setConfig({ status: "loading" });
    try {
      setConfig({ status: "ready", config: await getConfig() });
    } catch (err: unknown) {
      setConfig({
        status: "error",
        message:
          err instanceof TypeError
            ? "Cannot reach the backend. Is it running? (audit/local/status.ps1)"
            : err instanceof Error
              ? err.message
              : "Could not load the backend configuration.",
      });
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      setPrefs(readPreferences());
      void loadConfig();
    });
  }, [loadConfig]);

  const change = (patch: Partial<Preferences>) => {
    setPrefs(updatePreferences(patch));
    setSaved(true);
  };

  return (
    <AppShell title="Settings">
      <div className="flex-1 overflow-y-auto">
        <section className="mx-auto max-w-4xl space-y-10 p-[var(--container-padding)]">
          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}>
            <div className="mb-4 flex items-baseline justify-between gap-4">
              <h2 className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">
                Preferences (this browser)
              </h2>
              <p className="text-xs text-on-surface-variant" role="status" aria-live="polite">
                {saved ? "Saved." : "Changes are saved as you make them."}
              </p>
            </div>
            <Card className="divide-y divide-outline-variant overflow-hidden">
              <Row label="Editor font size" description="Code viewers in Chat.">
                <select
                  aria-label="Editor font size"
                  value={prefs.editorFontSize}
                  onChange={(e) => change({ editorFontSize: Number(e.target.value) })}
                  className="w-full rounded-lg border border-outline-variant bg-surface-container-lowest px-4 py-2 text-on-surface outline-none focus:border-primary focus:ring-1 focus:ring-primary"
                >
                  {FONT_SIZES.map((size) => (
                    <option key={size} value={size}>
                      {size}px{size === DEFAULT_PREFERENCES.editorFontSize ? " (default)" : ""}
                    </option>
                  ))}
                </select>
              </Row>
              <Row
                label="Save chat history"
                description="Keep Chat sessions on the History page: questions, answers and source paths, never the retrieved code. Turning it off keeps existing sessions; clear them on the History page."
              >
                <label className="flex cursor-pointer items-center gap-3 text-sm text-on-surface">
                  <input
                    type="checkbox"
                    checked={prefs.chatHistory}
                    onChange={(e) => change({ chatHistory: e.target.checked })}
                    className="h-4 w-4 accent-primary"
                  />
                  {prefs.chatHistory ? "On" : "Off"}
                </label>
              </Row>
            </Card>
          </motion.div>

          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.08 }}>
            <div className="mb-4 flex items-baseline justify-between gap-4">
              <h2 className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">
                Backend configuration (read-only)
              </h2>
              <Button variant="ghost" size="sm" onClick={() => void loadConfig()} disabled={config.status === "loading"}>
                <RefreshCw size={14} className={config.status === "loading" ? "animate-spin" : undefined} />
                Reload
              </Button>
            </div>
            <p className="mb-4 text-sm text-on-surface-variant">
              Values the running backend uses. To change one, set the environment variable shown and restart
              the backend.
            </p>

            {config.status === "loading" && <p className="text-sm text-on-surface-variant">Loading...</p>}
            {config.status === "error" && (
              <p role="alert" className="rounded-lg border border-tertiary-container/30 bg-tertiary-container/10 p-4 font-mono text-sm text-tertiary">
                {config.message}
              </p>
            )}
            {config.status === "ready" && (
              <div className="space-y-6">
                <Card className="p-5">
                  <p className="text-sm text-on-surface">
                    Gemini API key:{" "}
                    <span className={config.config.gemini_key_configured ? "text-secondary" : "text-tertiary"}>
                      {config.config.gemini_key_configured ? "configured" : "not set (GOOGLE_API_KEY)"}
                    </span>
                  </p>
                </Card>
                {groupEntries(config.config.settings).map(([group, entries]) => (
                  <div key={group}>
                    <h3 className="mb-2 font-mono text-[11px] uppercase tracking-widest text-on-surface-variant">{group}</h3>
                    <Card className="overflow-hidden">
                      <dl className="divide-y divide-outline-variant">
                        {entries.map((entry) => (
                          <div key={entry.env} className="flex flex-col gap-1 px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
                            <dt className="text-sm text-on-surface">
                              {entry.label}
                              <span className="ml-2 font-mono text-[11px] text-on-surface-variant">{entry.env}</span>
                            </dt>
                            <dd className="font-mono text-sm text-primary">{formatValue(entry)}</dd>
                          </div>
                        ))}
                      </dl>
                    </Card>
                  </div>
                ))}
              </div>
            )}
          </motion.div>
        </section>
      </div>
    </AppShell>
  );
}
