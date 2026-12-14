import type { Metadata } from "next";
import Link from "next/link";

import AppShell from "@/components/layout/AppShell";
import { PRIMARY_NAV } from "@/lib/constants/navigation";

// 404 inside the app shell, with a way back (CM-099).
export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <AppShell title="Page not found">
      <div className="mx-auto flex max-w-xl flex-col items-start gap-4 p-[var(--container-padding)] py-16">
        <p className="font-mono text-xs uppercase tracking-widest text-on-surface-variant">404</p>
        <h2 className="text-2xl font-semibold text-on-surface">This page does not exist.</h2>
        <p className="text-sm text-on-surface-variant">Check the address, or go to one of these pages:</p>
        <ul className="flex flex-wrap gap-2">
          {PRIMARY_NAV.map((item) => (
            <li key={item.href}>
              <Link
                href={item.href}
                className="inline-block rounded-lg border border-outline-variant px-3 py-1.5 text-sm text-primary transition hover:border-primary"
              >
                {item.label}
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </AppShell>
  );
}
