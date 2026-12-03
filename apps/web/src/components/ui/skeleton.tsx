import * as React from "react";
import { cn } from "@/lib/utils";

export function Skeleton({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "animate-pulse rounded-md bg-[var(--lf-surface-muted)]",
        className
      )}
      {...props}
    />
  );
}

export function KpiSkeleton() {
  return (
    <div className="rounded-xl border border-[var(--lf-border)] bg-[var(--lf-surface)] p-4 shadow-xs">
      <div className="flex items-center justify-between">
        <Skeleton className="h-3.5 w-24" />
        <Skeleton className="h-4 w-12" />
      </div>
      <Skeleton className="mt-3 h-7 w-32" />
      <Skeleton className="mt-3 h-8 w-full" />
    </div>
  );
}

export function ChartSkeleton({ heightClass = "h-64" }: { heightClass?: string }) {
  return (
    <div className="rounded-xl border border-[var(--lf-border)] bg-[var(--lf-surface)] p-5 shadow-xs">
      <div className="flex items-center justify-between pb-4">
        <div className="space-y-1.5">
          <Skeleton className="h-4 w-44" />
          <Skeleton className="h-3 w-28" />
        </div>
        <Skeleton className="h-5 w-16" />
      </div>
      <Skeleton className={cn("w-full", heightClass)} />
    </div>
  );
}

export function TableSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <div className="rounded-xl border border-[var(--lf-border)] bg-[var(--lf-surface)] p-5 shadow-xs space-y-3">
      <div className="flex items-center justify-between">
        <Skeleton className="h-4 w-48" />
        <Skeleton className="h-8 w-52" />
      </div>
      <div className="space-y-2 pt-2">
        {Array.from({ length: rows }).map((_, i) => (
          <Skeleton key={i} className="h-9 w-full" />
        ))}
      </div>
    </div>
  );
}
