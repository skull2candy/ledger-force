import * as React from "react";
import { cn } from "@/lib/utils";

export function DataTable({
  className,
  ...props
}: React.TableHTMLAttributes<HTMLTableElement>) {
  return (
    <div className="w-full overflow-x-auto rounded-lg border border-[var(--lf-border)] bg-[var(--lf-surface)]">
      <table
        className={cn("w-full border-collapse text-left text-xs", className)}
        {...props}
      />
    </div>
  );
}

export function TableHead({
  className,
  ...props
}: React.HTMLAttributes<HTMLTableSectionElement>) {
  return (
    <thead
      className={cn(
        "sticky top-0 z-10 border-b border-[var(--lf-border)] bg-[var(--lf-surface-muted)] text-[11px] font-semibold uppercase tracking-wider text-[var(--lf-ink-subtle)]",
        className
      )}
      {...props}
    />
  );
}

export function TableBody({
  className,
  ...props
}: React.HTMLAttributes<HTMLTableSectionElement>) {
  return (
    <tbody
      className={cn(
        "divide-y divide-[var(--lf-border)] bg-[var(--lf-surface)] [&_tr]:transition-colors [&_tr:hover]:bg-[var(--lf-surface-hover)]",
        className
      )}
      {...props}
    />
  );
}

export function Th({
  className,
  ...props
}: React.ThHTMLAttributes<HTMLTableCellElement>) {
  return <th className={cn("px-3.5 py-2.5 whitespace-nowrap", className)} {...props} />;
}

export function Td({
  className,
  ...props
}: React.TdHTMLAttributes<HTMLTableCellElement>) {
  return (
    <td
      className={cn("px-3.5 py-2.5 align-middle text-[var(--lf-ink)]", className)}
      {...props}
    />
  );
}
