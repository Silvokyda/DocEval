"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BugPlay, Database, FileText, FlaskConical, LayoutDashboard, Lock, MessageSquareQuote, Search, Settings, Unlock } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { useSettings } from "@/lib/api";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", text: "Overview", icon: LayoutDashboard },
  { href: "/experiments", text: "Experiments", icon: FlaskConical },
  { href: "/failures", text: "Failures", icon: BugPlay },
  { href: "/datasets", text: "Datasets", icon: Database },
  { href: "/documents", text: "Documents", icon: FileText },
  { href: "/playground", text: "Retrieval", icon: Search },
  { href: "/ask", text: "Ask", icon: MessageSquareQuote },
  { href: "/settings", text: "Settings", icon: Settings },
];

function AccessNote() {
  const { data } = useSettings();
  if (!data) return null;
  const Icon = data.is_admin ? Unlock : Lock;
  return (
    <Link href="/settings" className="flex items-center gap-1.5 whitespace-nowrap text-xs text-muted hover:text-ink">
      <Icon aria-hidden className="size-3" />
      {data.is_admin ? "Admin access" : "Read-only"}
    </Link>
  );
}

function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  return (
    <div className="flex min-h-dvh flex-col lg:flex-row">
      <header className="sticky top-0 z-30 border-b border-line bg-surface lg:flex lg:h-dvh lg:w-48 lg:shrink-0 lg:flex-col lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between gap-3 px-4 py-2.5 lg:py-4">
          <Link href="/" className="font-mono text-sm font-semibold tracking-tight">
            DocEval
          </Link>
          <span className="lg:hidden">
            <AccessNote />
          </span>
        </div>
        <nav aria-label="Main" className="flex gap-0.5 overflow-x-auto px-2 pb-2 lg:flex-1 lg:flex-col lg:overflow-visible">
          {NAV.map(({ href, text, icon: Icon }) => {
            const active = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-2 whitespace-nowrap rounded px-2.5 py-1.5 text-sm",
                  active ? "bg-accent/10 font-medium text-accent" : "text-muted hover:bg-sunken hover:text-ink",
                )}
              >
                <Icon aria-hidden className="size-4 shrink-0" />
                {text}
              </Link>
            );
          })}
        </nav>
        <div className="hidden border-t border-line px-4 py-3 lg:block">
          <AccessNote />
        </div>
      </header>
      <main className="min-w-0 flex-1 px-4 py-5 lg:px-7">
        <div className="mx-auto max-w-7xl">{children}</div>
      </main>
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const [client] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 5_000, refetchOnWindowFocus: false } } }),
  );
  return (
    <QueryClientProvider client={client}>
      <Shell>{children}</Shell>
    </QueryClientProvider>
  );
}

export function PageHeader({ title, note, children }: { title: string; note?: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-lg font-semibold tracking-tight">{title}</h1>
        {note && <p className="mt-0.5 max-w-prose text-sm text-muted">{note}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}
