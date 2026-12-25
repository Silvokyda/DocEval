import { AlertTriangle, CheckCircle2, CircleDashed, Info, Loader2, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import { label } from "@/lib/format";
import { cn } from "@/lib/utils";

type Tone = "good" | "warn" | "bad" | "info" | "plain";
const tones: Record<Tone, string> = {
  good: "border-good/40 bg-good/10 text-good",
  warn: "border-warn/40 bg-warn/10 text-warn",
  bad: "border-bad/40 bg-bad/10 text-bad",
  info: "border-accent/40 bg-accent/10 text-accent",
  plain: "border-line-strong bg-sunken text-muted",
};

export function Badge({ tone = "plain", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded border px-1.5 py-px text-xs font-medium [&_svg]:size-3", tones[tone])}>
      {children}
    </span>
  );
}

const statusTone: Record<string, Tone> = {
  ready: "good",
  completed: "good",
  human_reviewed: "good",
  source_checked: "info",
  unreviewed: "warn",
  needs_ocr: "warn",
  completed_with_errors: "warn",
  limit_reached: "warn",
  interrupted: "warn",
  cancelled: "plain",
  failed: "bad",
  pending: "info",
  queued: "info",
  processing: "info",
  running: "info",
};
const icons = { good: CheckCircle2, warn: AlertTriangle, bad: XCircle, info: Info, plain: CircleDashed };

/** Icon plus words, so state never depends on colour alone. */
export function Status({ value }: { value: string }) {
  const tone = statusTone[value] ?? "plain";
  const busy = ["pending", "queued", "processing", "running"].includes(value);
  const Icon = busy ? Loader2 : icons[tone];
  return (
    <Badge tone={tone}>
      <Icon aria-hidden className={busy ? "animate-spin" : undefined} />
      {label(value)}
    </Badge>
  );
}

export function Loading({ what = "Loading" }: { what?: string }) {
  return (
    <p role="status" className="flex items-center gap-2 p-4 text-sm text-muted">
      <Loader2 aria-hidden className="size-4 animate-spin" /> {what}…
    </p>
  );
}

export function ErrorNote({ error, retry }: { error: Error | null | undefined; retry?: () => void }) {
  if (!error) return null;
  return (
    <div role="alert" className="flex items-start gap-2 rounded border border-bad/40 bg-bad/10 px-3 py-2 text-sm">
      <XCircle aria-hidden className="mt-0.5 size-4 shrink-0 text-bad" />
      <span className="min-w-0 break-words">
        {error.message}{" "}
        {retry && (
          <button type="button" className="cursor-pointer font-medium underline" onClick={retry}>
            Try again
          </button>
        )}
      </span>
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-4 py-8 text-center">
      <p className="text-sm font-medium">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-prose text-sm text-muted">{children}</div>}
    </div>
  );
}
