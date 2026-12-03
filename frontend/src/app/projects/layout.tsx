import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { SignOut, TokenGate } from "@/components/TokenGate";

export const metadata: Metadata = { title: "Projects" };

export default function ProjectsLayout({ children }: { children: ReactNode }) {
  return (
    <TokenGate>
      <div className="flex min-h-screen flex-col">
        <header className="flex items-center justify-between border-b border-line px-4 py-3 sm:px-6">
          <nav aria-label="Site" className="flex items-center gap-5">
            <Link href="/" className="font-semibold">
              API Revenant
            </Link>
            <Link href="/projects" className="text-sm text-muted hover:text-text">
              Projects
            </Link>
          </nav>
          <SignOut />
        </header>
        <div className="flex-1">{children}</div>
      </div>
    </TokenGate>
  );
}
