"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/state-blocks";

export interface ChartCardProps {
  title: string;
  subtitle?: string;
  periodLabel?: string;
  periodBadge?: string;
  unitLabel?: string;
  unitBadge?: string;
  href?: string;
  hrefLabel?: string;
  empty?: boolean;
  isEmpty?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
  emptyMessage?: string;
  srSummary?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}

export function ChartCard({
  title,
  subtitle,
  periodLabel,
  periodBadge,
  unitLabel,
  unitBadge,
  href,
  hrefLabel = "Drill down",
  empty,
  isEmpty,
  emptyTitle = "No posted activity for this period",
  emptyDescription = "Post vouchers or transactions within the selected financial year to render this visualization.",
  emptyMessage,
  srSummary,
  actions,
  children,
  className,
}: ChartCardProps) {
  const period = periodLabel ?? periodBadge;
  const unit = unitLabel ?? unitBadge;
  const resolvedEmpty = empty ?? isEmpty ?? false;
  const resolvedEmptyDesc = emptyMessage ?? emptyDescription;
  return (
    <Card className={cn("flex flex-col", className)}>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-2 space-y-0">
        <div className="min-w-0 space-y-0.5">
          <CardTitle className="truncate">{title}</CardTitle>
          {subtitle ? <CardDescription>{subtitle}</CardDescription> : null}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {period ? (
            <Badge variant="neutral" className="font-mono-tabular">
              {period}
            </Badge>
          ) : null}
          {unit ? (
            <Badge variant="outline" className="font-mono-tabular">
              {unit}
            </Badge>
          ) : null}
          {actions}
          {href ? (
            <Link
              href={href}
              className="inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[11px] font-medium text-[var(--lf-accent)] hover:bg-[var(--lf-accent-soft)]"
            >
              <span>{hrefLabel}</span>
              <ArrowUpRight className="h-3 w-3" />
            </Link>
          ) : null}
        </div>
      </CardHeader>
      <CardContent className="flex-1 pt-4">
        {resolvedEmpty ? (
          <EmptyState title={emptyTitle} description={resolvedEmptyDesc} className="h-56" />
        ) : (
          <div className="w-full">{children}</div>
        )}
        {srSummary ? <p className="sr-only">{srSummary}</p> : null}
      </CardContent>
    </Card>
  );
}
