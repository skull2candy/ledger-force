"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, CheckCircle2, ShieldAlert } from "lucide-react";
import type { ExecutiveSummaryResponse } from "@ledgerforge/shared";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { AccountingNumber } from "@/components/ui/accounting-number";
import { ChartCard } from "@/components/charts/chart-card";
import {
  LazyBudgetVsActualChart,
  LazyProfitTrendAreaChart,
} from "@/components/dashboard/lazy-charts";

interface BoardDirectorsViewProps {
  summary: ExecutiveSummaryResponse;
}

export function BoardDirectorsView({ summary }: BoardDirectorsViewProps) {
  const kpiMap = new Map(summary.kpis.map((k) => [k.key, k]));
  const rev = kpiMap.get("total_revenue");
  const np = kpiMap.get("net_profit");
  const cash = kpiMap.get("cash_and_bank_balance");
  const wc = kpiMap.get("working_capital");

  // Deterministic boardroom commentary derived strictly from verified metrics.
  const commentary: string[] = React.useMemo(() => {
    const notes: string[] = [];
    const revNum = Number(rev?.value ?? 0);
    const npNum = Number(np?.value ?? 0);
    const wcNum = Number(wc?.value ?? 0);
    const cashNum = Number(cash?.value ?? 0);

    if (summary.comparative_fy_label && rev?.change_pct) {
      notes.push(
        `Operating revenue stands at ${summary.currency_code} ${Number(rev.value).toLocaleString("en-IN", { minimumFractionDigits: 2 })} (${Number(rev.change_pct) >= 0 ? "+" : ""}${rev.change_pct}% vs ${summary.comparative_fy_label}).`
      );
    } else {
      notes.push(
        `Recognized FY revenue is ${summary.currency_code} ${revNum.toLocaleString("en-IN", { minimumFractionDigits: 2 })}. Prior-period comparative benchmark is unavailable (no prior FY comparative dataset).`
      );
    }

    if (revNum > 0 && summary.ratios.net_margin_pct !== null) {
      notes.push(
        `Net profitability stands at ${summary.ratios.net_margin_pct}% (${npNum >= 0 ? "surplus" : "deficit"} of ${summary.currency_code} ${Math.abs(npNum).toLocaleString("en-IN", { minimumFractionDigits: 2 })}).`
      );
    }

    notes.push(
      `Closing treasury cash & bank position is ${summary.currency_code} ${cashNum.toLocaleString("en-IN", { minimumFractionDigits: 2 })}, with net working capital of ${summary.currency_code} ${wcNum.toLocaleString("en-IN", { minimumFractionDigits: 2 })}.`
    );

    if (summary.warnings.length > 0) {
      notes.push(
        `${summary.warnings.length} governance or reconciliation item(s) remain active and require pre-close resolution.`
      );
    } else {
      notes.push("No open GST, suspense, or unreconciled governance exceptions detected.");
    }
    return notes;
  }, [cash, np, rev, summary.comparative_fy_label, summary.currency_code, summary.ratios.net_margin_pct, summary.warnings.length, wc]);

  const highlightCards = [
    {
      title: "Total Turnover",
      metric: rev,
      subtitle: summary.comparative_fy_label
        ? `vs ${summary.comparative_fy_label}`
        : "Single-FY view",
    },
    {
      title: "Net Profit / (Loss)",
      metric: np,
      subtitle: summary.ratios.net_margin_pct
        ? `Net Margin ${summary.ratios.net_margin_pct}%`
        : "Margin N/A",
    },
    {
      title: "Cash & Bank Liquidity",
      metric: cash,
      subtitle: "On-book available liquidity",
    },
    {
      title: "Net Working Capital",
      metric: wc,
      subtitle: summary.ratios.current_ratio
        ? `Current Ratio ${summary.ratios.current_ratio}x`
        : "Current Ratio N/A",
    },
  ];

  return (
    <div className="space-y-6">
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {highlightCards.map((card) => (
          <Card key={card.title} className="border-t-2 border-t-[var(--lf-accent)]">
            <CardContent className="space-y-2 p-5">
              <div className="text-xs font-semibold uppercase tracking-wide text-[var(--lf-ink-muted)]">
                {card.title}
              </div>
              <div className="text-2xl font-bold text-[var(--lf-ink)]">
                <AccountingNumber
                  value={card.metric?.value ?? "0"}
                  currencyCode={summary.currency_code}
                  colorize={card.title.includes("Profit") || card.title.includes("Capital")}
                />
              </div>
              <div className="flex items-center justify-between text-xs text-[var(--lf-ink-subtle)]">
                <span>{card.subtitle}</span>
                {card.metric?.change_pct ? (
                  <Badge variant={Number(card.metric.change_pct) >= 0 ? "positive" : "danger"}>
                    {Number(card.metric.change_pct) >= 0 ? "+" : ""}
                    {card.metric.change_pct}%
                  </Badge>
                ) : null}
              </div>
            </CardContent>
          </Card>
        ))}
      </section>

      <section className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center justify-between">
              <span>30-Second Board Briefing</span>
              <Badge variant="outline">As of {summary.as_of_date}</Badge>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <ul className="space-y-2.5 text-sm text-[var(--lf-ink)]">
              {commentary.map((line, i) => (
                <li
                  key={i}
                  className="flex items-start gap-2.5 rounded-lg border border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/50 px-3.5 py-2.5"
                >
                  <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--lf-accent)]" />
                  <span className="leading-relaxed">{line}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle>Board Risk &amp; Compliance Register</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {summary.warnings.length === 0 ? (
              <div className="flex items-center gap-2 rounded-lg border border-[var(--lf-positive)]/30 bg-[var(--lf-positive-soft)] p-3 text-xs text-[var(--lf-positive)]">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <span>All key compliance &amp; reconciliation controls are green.</span>
              </div>
            ) : (
              summary.warnings.map((w) => (
                <Link
                  key={w.code}
                  href={w.href}
                  className="flex items-start justify-between gap-2 rounded-lg border border-[var(--lf-border)] p-3 text-xs hover:bg-[var(--lf-surface-muted)]"
                >
                  <div className="flex items-start gap-2">
                    <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[var(--lf-warning)]" />
                    <div>
                      <div className="font-semibold text-[var(--lf-ink)]">{w.title}</div>
                      <div className="mt-0.5 text-[11px] text-[var(--lf-ink-muted)]">{w.detail}</div>
                    </div>
                  </div>
                  <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-[var(--lf-ink-subtle)]" />
                </Link>
              ))
            )}
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <ChartCard
          title="Profitability Trajectory"
          subtitle="Gross & Net Profit trend across FY months"
          periodBadge={summary.financial_year_label}
          unitBadge={summary.currency_code}
          isEmpty={summary.monthly_series.length === 0}
        >
          <LazyProfitTrendAreaChart data={summary.monthly_series} currencyCode={summary.currency_code} />
        </ChartCard>

        <ChartCard
          title="Budget vs Actual Variance"
          subtitle="Department & cost-centre budget adherence"
          unitBadge={summary.currency_code}
          isEmpty={summary.budget_vs_actual.length === 0}
          emptyMessage="No approved budgets configured for the active FY."
        >
          <LazyBudgetVsActualChart items={summary.budget_vs_actual} currencyCode={summary.currency_code} />
        </ChartCard>
      </section>
    </div>
  );
}
