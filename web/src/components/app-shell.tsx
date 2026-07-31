import Link from "next/link";
import type { ReactNode } from "react";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="border-ink/15 bg-paper/90 sticky top-0 z-40 border-b backdrop-blur-sm">
        <div className="flex h-16 items-center justify-between px-[clamp(1rem,3vw,2.75rem)]">
          <Link
            href="/"
            className="focus-visible:ring-rust flex items-baseline gap-3 rounded-sm focus-visible:ring-2 focus-visible:outline-none"
          >
            <span className="font-heading text-[1.65rem] leading-none">
              Tailor
            </span>
            <span className="text-muted-ink hidden text-[0.68rem] font-semibold tracking-[0.18em] uppercase sm:inline">
              Application workbench
            </span>
          </Link>
          <nav aria-label="Primary" className="flex items-center gap-6 text-sm">
            <Link className="nav-link" href="/">
              Pipeline
            </Link>
          </nav>
        </div>
      </header>
      {children}
    </div>
  );
}
