"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowDownRight, ArrowUpRight, Info } from "lucide-react";
import { Area, AreaChart, ResponsiveContainer } from "recharts";
import { cn } from "@/lib/utils";
import { AccountingNumber } from "@/components/ui/accounting-number";
import { Badge } from "@/components/ui/badge";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

export interface KpiCardProps {
  title?: string;
  label?: string;
  value: string | number;
  unit?: "CURRENCY" | "PERCENT" | "RATIO" | "COUNT";
  currencyCode?: string;
  previousValue?: string | null;
  changePct?: string | null;
  comparisonLabel?: string | null;
  sparkline?: Array<{ label: string; value: number }> | number[];
  tooltip?: string;
  href?: string;
  tone?: "default" | "positive" | "danger" | "warning";
  invertDeltaColor?: boolean;
  className?: string;
}

export function KpiCard({
  title,
  label,
  value,
  unit = "CURRENCY",
  currencyCode = "INR",
  previousValue,
  changePct,
  comparisonLabel,
  sparkline,
  tooltip,
  href,
  tone = "default",
  invertDeltaColor = false,
  className,
}: KpiCardProps) {
  const heading = title ?? label ?? "";
  const sparkData = React.useMemo(() => {
    if (!sparkline || sparkline.length < 2) return undefined;
    if (typeof sparkline[0] === "number") {
      return (sparkline as number[]).map((v, idx) => ({ label: String(idx + 1), value: v }));
    }
    return sparkline as Array<{ label: string; value: number }>;
  }, [sparkline]);
  const pctNum = changePct !== undefined && changePct !== null ? Number(changePct) : null;
  const hasDelta = pctNum !== null && Number.isFinite(pctNum);
  const isUp = hasDelta && pctNum > 0;
  const isDown = hasDelta && pctNum < 0;
  const goodMove = invertDeltaColor ? isDown : isUp;
  const badMove = invertDeltaColor ? isUp : isDown;
  const chartColor =
    tone === "danger"
      ? "var(--lf-danger)"
      : tone === "positive"
        ? "var(--lf-positive)"
        : "var(--lf-accent)";

  const inner = (
    <div
      className={cn(
        "group relative flex h-full flex-col justify-between rounded-xl border border-[var(--lf-border)] bg-[var(--lf-surface)] p-4 shadow-xs transition-all",
        href && "hover:border-[var(--lf-border-strong)] hover:shadow-sm",
        className
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--lf-ink-muted)]">
            {heading}
          </span>
          {tooltip ? (
            <TooltipProvider delayDuration={150}>
              <Tooltip>
                <TooltipTrigger asChild>
                  <button
                    type="button"
                    aria-label={`${heading} definition`}
                    className="rounded-full p-0.5 text-[var(--lf-ink-subtle)] hover:text-[var(--lf-ink)]"
                    onClick={(e) => e.preventDefault()}
                  >
                    <Info className="h-3 w-3" />
                  </button>
                </TooltipTrigger>
                <TooltipContent>{tooltip}</TooltipContent>
              </Tooltip>
            </TooltipProvider>
          ) : null}
        </div>

        {hasDelta ? (
          <Badge variant={goodMove ? "positive" : badMove ? "danger" : "neutral"}>
            {isUp ? (
              <ArrowUpRight className="h-3 w-3" />
            ) : isDown ? (
              <ArrowDownRight className="h-3 w-3" />
            ) : null}
            <span className="font-mono-tabular">
              {pctNum > 0 ? `+${pctNum.toFixed(1)}%` : `${pctNum.toFixed(1)}%`}
            </span>
          </Badge>
        ) : comparisonLabel ? (
          <Badge variant="neutral">{comparisonLabel}</Badge>
        ) : null}
      </div>

      <div className="mt-2.5 flex items-baseline justify-between gap-2">
        <div
          className={cn(
            "text-xl font-semibold tracking-tight text-[var(--lf-ink)] sm:text-2xl",
            tone === "positive" && "text-[var(--lf-positive)]",
            tone === "danger" && "text-[var(--lf-danger)]",
            tone === "warning" && "text-[var(--lf-warning)]"
          )}
        >
          {unit === "CURRENCY" ? (
            <AccountingNumber value={value} currencyCode={currencyCode} />
          ) : unit === "PERCENT" ? (
            <span className="font-mono-tabular">{Number(value).toFixed(2)}%</span>
          ) : unit === "RATIO" ? (
            <span className="font-mono-tabular">{Number(value).toFixed(2)}x</span>
          ) : (
            <span className="font-mono-tabular">{value}</span>
          )}
        </div>
      </div>

      <div className="mt-3 flex items-end justify-between gap-3">
        <div className="min-w-0 text-[11px] text-[var(--lf-ink-muted)]">
          {previousValue !== undefined && previousValue !== null ? (
            <div className="truncate">
              Prior:{" "}
              {unit === "CURRENCY" ? (
                <AccountingNumber value={previousValue} currencyCode={currencyCode} />
              ) : (
                <span className="font-mono-tabular">{previousValue}</span>
              )}
            </div>
          ) : (
            <span className="truncate text-[var(--lf-ink-subtle)]">
              {href ? "Click to drill down" : "Posted GL verified"}
            </span>
          )}
        </div>

        {sparkData ? (
          <div className="h-8 w-24 shrink-0" aria-hidden="true">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={sparkData} margin={{ top: 2, right: 2, bottom: 2, left: 2 }}>
                <Area
                  type="monotone"
                  dataKey="value"
                  stroke={chartColor}
                  strokeWidth={1.75}
                  fill={chartColor}
                  fillOpacity={0.14}
                  isAnimationActive={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        ) : null}
      </div>
    </div>
  );

  if (href) {
    return (
      <Link href={href} className="block h-full focus-visible:rounded-xl">
        {inner}
      </Link>
    );
  }
  return inner;
}
