"use client";

import * as React from "react";
import { cn } from "@/lib/utils";
import { Breadcrumbs } from "@/components/shell/breadcrumbs";

export interface PageHeaderProps {
  title: string;
  description?: string;
  actions?: React.ReactNode;
  filters?: React.ReactNode;
  badges?: React.ReactNode;
  sticky?: boolean;
  className?: string;
}

export function PageHeader({
  title,
  description,
  actions,
  filters,
  badges,
  sticky = true,
  className,
}: PageHeaderProps) {
  return (
    <section
      className={cn(
        "no-print -mx-4 border-b border-[var(--lf-border)] bg-[var(--lf-bg)]/95 px-4 py-3.5 backdrop-blur-xs lg:-mx-6 lg:px-6",
        sticky && "sticky top-0 z-20",
        className
      )}
    >
      <div className="space-y-2.5">
        <Breadcrumbs />
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl font-semibold tracking-tight text-[var(--lf-ink)]">
                {title}
              </h1>
              {badges}
            </div>
            {description ? (
              <p className="max-w-3xl text-xs leading-relaxed text-[var(--lf-ink-muted)]">
                {description}
              </p>
            ) : null}
          </div>
          {actions ? (
            <div className="flex flex-wrap items-center gap-2">{actions}</div>
          ) : null}
        </div>
        {filters ? (
          <div className="flex flex-wrap items-center gap-2 pt-1">{filters}</div>
        ) : null}
      </div>
    </section>
  );
}
