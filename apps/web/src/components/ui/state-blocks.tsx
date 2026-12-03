"use client";

import * as React from "react";
import { AlertCircle, Inbox, Loader2, RefreshCw } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

export function LoadingBlock({
  label = "Loading workspace data...",
  className,
}: {
  label?: string;
  className?: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "flex items-center gap-2.5 rounded-xl border border-[var(--lf-border)] bg-[var(--lf-surface)] px-4 py-6 text-xs text-[var(--lf-ink-muted)]",
        className
      )}
    >
      <Loader2 className="h-4 w-4 animate-spin text-[var(--lf-accent)]" />
      <span>{label}</span>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  message,
  action,
  className,
}: {
  title: string;
  description?: string;
  message?: string;
  action?: React.ReactNode;
  className?: string;
}) {
  const body = description ?? message;
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-2.5 rounded-xl border border-dashed border-[var(--lf-border-strong)] bg-[var(--lf-surface-muted)]/40 px-4 py-10 text-center",
        className
      )}
    >
      <Inbox className="h-5 w-5 text-[var(--lf-ink-subtle)]" />
      <div className="text-xs font-semibold text-[var(--lf-ink)]">{title}</div>
      {body ? <p className="max-w-md text-[11px] text-[var(--lf-ink-muted)]">{body}</p> : null}
      {action ? <div className="pt-1">{action}</div> : null}
    </div>
  );
}

export function ErrorState({
  title = "Unable to load data",
  description,
  message,
  onRetry,
  className,
}: {
  title?: string;
  description?: string;
  message?: string;
  onRetry?: () => void;
  className?: string;
}) {
  const body = description ?? message ?? "An error occurred while fetching records.";
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-center justify-center gap-2.5 rounded-xl border border-[var(--lf-danger)]/35 bg-[var(--lf-danger-soft)]/50 px-4 py-8 text-center",
        className
      )}
    >
      <AlertCircle className="h-5 w-5 text-[var(--lf-danger)]" />
      <div className="text-xs font-semibold text-[var(--lf-ink)]">{title}</div>
      <p className="max-w-md text-[11px] text-[var(--lf-ink-muted)]">{body}</p>
      {onRetry ? (
        <Button size="sm" variant="outline" onClick={onRetry} className="mt-1">
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
          Retry
        </Button>
      ) : null}
    </div>
  );
}
