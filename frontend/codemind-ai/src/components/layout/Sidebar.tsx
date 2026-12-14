"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import { Code2 } from "lucide-react";

import SystemIndicator from "@/components/ui/SystemIndicator";
import { modelNames, summarizeHealth } from "@/lib/health";
import { useHealth } from "@/lib/useHealth";

import { APP_NAME, PRIMARY_NAV } from "@/lib/constants/navigation";
import { easePremium } from "@/lib/motion/presets";
import { cn } from "@/lib/utils/cn";

type SidebarProps = {
  /** Called when a nav link is chosen (closes the mobile drawer). */
  onNavigate?: () => void;
};

export default function Sidebar({ onNavigate }: SidebarProps) {
  const pathname = usePathname();
  // Backend status and models from GET /health instead of fixed identity/quota labels (D2).
  const healthState = useHealth();
  const health = summarizeHealth(healthState);
  const models = modelNames(healthState);

  return (
    <aside className="relative flex h-full w-[var(--sidebar-width)] shrink-0 flex-col border-r border-outline-variant/60 bg-surface-container-low/95 py-4 backdrop-blur-xl lg:bg-surface-container-low/80">
      <div className="pointer-events-none absolute inset-y-0 right-0 w-px bg-gradient-to-b from-transparent via-primary/20 to-transparent" />

      <motion.div
        initial={{ opacity: 0, x: -8 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.45, ease: easePremium }}
        className="mb-6 px-6"
      >
        <div className="flex items-center gap-3">
          <motion.div
            whileHover={{ scale: 1.04 }}
            className="relative flex h-10 w-10 items-center justify-center rounded-lg bg-secondary-container shadow-[0_0_20px_rgba(78,222,163,0.25)]"
          >
            <Code2 className="h-5 w-5 text-on-secondary-container" />
            <span className="absolute inset-0 rounded-lg ring-1 ring-white/10" />
          </motion.div>
          <div>
            <p className="font-display text-base font-bold tracking-tight text-on-surface">
              {APP_NAME}
            </p>
            <p className="text-xs text-on-surface-variant">Local codebase assistant</p>
          </div>
        </div>
      </motion.div>

      <nav className="flex flex-1 flex-col gap-1 px-2">
        {PRIMARY_NAV.map((item, i) => {
          const isActive =
            pathname === item.href ||
            (item.href !== "/" && pathname.startsWith(item.href));

          return (
            <Link key={item.href} href={item.href} onClick={onNavigate}>
              <motion.div
                initial={{ opacity: 0, x: -12 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.04, ease: easePremium }}
                whileHover={{ x: 3, transition: { duration: 0.2 } }}
                whileTap={{ scale: 0.98 }}
                className={cn(
                  "relative flex cursor-pointer items-center gap-3 rounded-lg px-4 py-3 transition-all duration-300",
                  isActive
                    ? "nav-active-glow bg-secondary-container font-bold text-on-secondary-container"
                    : "text-on-surface-variant hover:bg-surface-variant/60 hover:text-on-surface"
                )}
              >
                {isActive && (
                  <motion.span
                    layoutId="nav-glow"
                    className="absolute inset-0 rounded-lg bg-secondary/10"
                    transition={{ type: "spring", stiffness: 380, damping: 28 }}
                  />
                )}
                <item.icon
                  size={20}
                  className={cn(
                    "relative z-10 shrink-0 transition-colors",
                    isActive ? "text-on-secondary-container" : "group-hover:text-secondary"
                  )}
                />
                <span className="relative z-10">{item.label}</span>
              </motion.div>
            </Link>
          );
        })}
      </nav>

      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 0.3 }}
        className="mt-auto border-t border-outline-variant/50 px-4 py-4"
      >
        <div className="glass-card rounded-xl p-4" aria-label="Backend status">
          <p className="font-label-caps text-on-surface-variant">Backend</p>
          <SystemIndicator label={health.label} variant={health.variant} className="mt-2" />
          {health.variant === "tertiary" && health.detail && (
            <p className="mt-2 text-xs text-tertiary">{health.detail}</p>
          )}
          {(models.generation || models.embedding) && (
            <dl className="mt-2 space-y-0.5 font-code-sm text-[11px] text-on-surface-variant">
              {models.generation && (
                <div className="flex justify-between gap-2">
                  <dt>Chat</dt>
                  <dd className="truncate text-on-surface">{models.generation}</dd>
                </div>
              )}
              {models.embedding && (
                <div className="flex justify-between gap-2">
                  <dt>Embeddings</dt>
                  <dd className="truncate text-on-surface">{models.embedding}</dd>
                </div>
              )}
            </dl>
          )}
        </div>
      </motion.div>
    </aside>
  );
}
