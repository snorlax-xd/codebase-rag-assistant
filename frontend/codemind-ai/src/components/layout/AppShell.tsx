"use client";

import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { usePathname } from "next/navigation";

import AmbientLayer from "@/components/ambient/AmbientLayer";
import Sidebar from "@/components/layout/Sidebar";
import Topbar from "@/components/layout/Topbar";
import { easePremium } from "@/lib/motion/presets";
import { NOTICE_EVENT } from "@/lib/repoId";

type AppShellProps = {
  children: React.ReactNode;
  title?: string;
  showBrand?: boolean;
  showRepoPills?: boolean;
  showContextButton?: boolean;
  showRunAnalysis?: boolean;
  /** RUN ANALYSIS handler (Architecture: rescan the repository, decision D1). */
  onRunAnalysis?: () => void;
  runAnalysisBusy?: boolean;
  /** Chat: whether the context panel is shown, and the topbar toggle for it (D1). */
  contextOpen?: boolean;
  onToggleContext?: () => void;
  topbarActions?: React.ReactNode;
  fullBleed?: boolean;
  hideSidebar?: boolean;
};

export default function AppShell({
  children,
  title,
  showBrand,
  showRepoPills,
  showContextButton,
  showRunAnalysis,
  onRunAnalysis,
  runAnalysisBusy,
  contextOpen,
  onToggleContext,
  topbarActions,
  fullBleed = false,
  hideSidebar = false,
}: AppShellProps) {
  const pathname = usePathname();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  // Visible notice for ignored repository ids and similar warnings (CM-081).
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const onNotice = (e: Event) => {
      setNotice((e as CustomEvent<string>).detail);
      clearTimeout(timer);
      timer = setTimeout(() => setNotice(null), 10000);
    };
    window.addEventListener(NOTICE_EVENT, onNotice);
    return () => {
      window.removeEventListener(NOTICE_EVENT, onNotice);
      clearTimeout(timer);
    };
  }, []);

  return (
    <div className="relative flex h-screen flex-col overflow-hidden bg-background">
      <AmbientLayer />

      <div className="relative z-10 flex h-full flex-col">
        <Topbar
          title={title}
          showBrand={showBrand}
          showRepoPills={showRepoPills}
          showContextButton={showContextButton}
          showRunAnalysis={showRunAnalysis}
          onRunAnalysis={onRunAnalysis}
          runAnalysisBusy={runAnalysisBusy}
          contextOpen={contextOpen}
          onToggleContext={onToggleContext}
          actions={topbarActions}
          onMenuClick={() => setSidebarOpen((o) => !o)}
        />

        {notice && (
          <div
            role="status"
            className="flex items-center justify-between gap-3 border-b border-tertiary-container/30 bg-tertiary-container/10 px-[var(--container-padding)] py-2 text-sm text-tertiary"
          >
            <span>{notice}</span>
            <button
              type="button"
              onClick={() => setNotice(null)}
              className="rounded px-2 text-xs hover:bg-surface-variant"
              aria-label="Dismiss notice"
            >
              Dismiss
            </button>
          </div>
        )}

        <div className="flex min-h-0 flex-1">
          {!hideSidebar && (
            <>
              {sidebarOpen && (
                <div
                  className="fixed inset-0 z-20 bg-black/40 lg:hidden"
                  onClick={() => setSidebarOpen(false)}
                />
              )}
              <div
                className={`fixed bottom-0 left-0 top-16 z-40 transition-transform duration-300 lg:relative lg:top-0 lg:translate-x-0 lg:block ${
                  sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
                }`}
              >
                <Sidebar onNavigate={() => setSidebarOpen(false)} />
              </div>
            </>
          )}

          <AnimatePresence mode="wait">
            <motion.main
              key={pathname}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.35, ease: easePremium }}
              className={
                fullBleed
                  ? "relative flex min-w-0 flex-1 flex-col overflow-hidden"
                  : "relative min-w-0 flex-1 overflow-y-auto"
              }
            >
              {children}
            </motion.main>
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
}