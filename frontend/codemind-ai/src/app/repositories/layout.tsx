import type { Metadata } from "next";

// Per-page title (CM-099): the page itself is a client component and cannot export metadata.
export const metadata: Metadata = { title: "Repositories" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
