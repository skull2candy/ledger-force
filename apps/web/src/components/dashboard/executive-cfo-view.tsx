"use client";

import * as React from "react";
import Link from "next/link";
import { AlertTriangle, ArrowUpRight, CheckCircle2, Info } from "lucide-react";
import type { ExecutiveSummaryResponse } from "@ledgerforge/shared";
import { KpiCard } from "@/components/charts/kpi-card";
import { ChartCard } from "@/components/charts/chart-card";
import {
  LazyAgeingBucketChart,
  LazyBudgetVsActualChart,
  LazyCashAndWorkingCapitalChart,
  LazyCashInflowOutflowChart,
  LazyCompositionChart,
  LazyProfitTrendAreaChart,
  LazyRevenueExpenseBarChart,
} from "@/components/dashboard/lazy-charts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { AccountingNumber } from "@/components/ui/accounting-number";

interface ExecutiveCfoViewProps {
  summary: ExecutiveSummaryResponse;
  visibleWidgets: Record<string, boolean>;
}

const KPI_LINKS: Record<string, { href: string; tooltip: string }> = {
  total_revenue: {
    href: "/reports/statements",
    tooltip: "Recognized operating income across posted vouchers in active FY",
  },
  total_expenses: {
    href: "/reports/statements",
    tooltip: "Total direct & indirect operating expenses posted in active FY",
  },
  gross_profit: {
    href: "/reports/statements",
    tooltip: "Total revenue minus direct costs / COGS mapped in P&L",
  },
  net_profit: {
    href: "/reports/statements",
    tooltip: "Bottom-line net surplus/deficit after all operating expenses",
  },
  net_profit_margin: {
    href: "/reports/statements",
    tooltip: "Net profit expressed as a percentage of recognized revenue",
  },
  cash_and_bank_balance: {
    href: "/banking/cash-flow",
    tooltip: "Closing GL liquidity across active Cash and Bank ledgers",
  },
  accounts_receivable: {
    href: "/reports/analysis",
    tooltip: "Closing net receivable balance across Sundry Debtors",
  },
  accounts_payable: {
    href: "/reports/analysis",
    tooltip: "Closing net payable balance across Sundry Creditors",
  },
  working_capital: {
    href: "/reports/statements",
    tooltip: "Current Assets minus Current Liabilities as of period close",
  },
  gst_liability: {
    href: "/gst/returns",
    tooltip: "Net GST output tax vs input tax credit ledger balance",
  },
};

export function ExecutiveCfoView({ summary, visibleWidgets }: ExecutiveCfoViewProps) {
  const show = (id: string) => visibleWidgets[id] !== false;

  const sparklineForKey = React.useCallback(
    (key: string): number[] | undefined => {
      if (!summary.monthly_series.length) return undefined;
      switch (key) {
        case "total_revenue":
          return summary.monthly_series.map((m) => Number(m.revenue));
        case "total_expenses":
          return summary.monthly_series.map((m) => Number(m.expenses));
        case "gross_profit":
          return summary.monthly_series.map((m) => Number(m.gross_profit));
        case "net_profit":
          return summary.monthly_series.map((m) => Number(m.net_profit));
        case "cash_and_bank_balance":
          return summary.monthly_series.map((m) => Number(m.cash_balance));
        case "working_capital":
          return summary.monthly_series.map((m) => Number(m.working_capital));
        default:
          return undefined;
      }
    },
    [summary.monthly_series]
  );

  const ratioItems = [
    {
      label: "Current Ratio",
      value: summary.ratios.current_ratio ? `${summary.ratios.current_ratio}x` : "N/A",
      hint: "Current Assets / Current Liabilities (benchmark >= 1.50x)",
    },
    {
      label: "Quick Ratio",
      value: summary.ratios.quick_ratio ? `${summary.ratios.quick_ratio}x` : "N/A",
      hint: "Liquid Current Assets (excl. Stock) / Current Liabilities",
    },
    {
      label: "Debt / Equity",
      value: summary.ratios.debt_to_equity ? `${summary.ratios.debt_to_equity}x` : "N/A",
      hint: "Non-current & loan liabilities divided by total equity",
    },
    {
      label: "Gross Margin",
      value: summary.ratios.gross_margin_pct ? `${summary.ratios.gross_margin_pct}%` : "N/A",
      hint: "Gross Profit as percentage of Total Revenue",
    },
    {
      label: "Net Margin",
      value: summary.ratios.net_margin_pct ? `${summary.ratios.net_margin_pct}%` : "N/A",
      hint: "Net Profit as percentage of Total Revenue",
    },
  ];

  return (
    <div className="space-y-6">
      {show("kpis") ? (
        <section aria-label="Executive Financial KPIs" className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-5">
          {summary.kpis.map((kpi) => {
            const meta = KPI_LINKS[kpi.key];
            const isExpenseLike = kpi.key === "total_expenses" || kpi.key === "accounts_payable";
            return (
              <KpiCard
                key={kpi.key}
                label={kpi.label}
                value={kpi.value}
                unit={kpi.unit}
                currencyCode={summary.currency_code}
                previousValue={kpi.previous_value}
                changePct={kpi.change_pct}
                sparkline={sparklineForKey(kpi.key)}
                invertDeltaColor={isExpenseLike}
                tooltip={meta?.tooltip}
                href={meta?.href}
              />
            );
          })}
        </section>
      ) : null}

      {show("ratios_alerts") ? (
        <section className="grid gap-4 xl:grid-cols-3">
          <Card className="xl:col-span-2">
            <CardHeader className="flex flex-row items-center justify-between gap-2 pb-2">
              <div>
                <CardTitle>Financial Health &amp; Solvency Ratios</CardTitle>
                <p className="mt-0.5 text-xs text-[var(--lf-ink-subtle)]">
                  Computed from {summary.financial_year_label} Schedule III mappings as of {summary.as_of_date}
                </p>
              </div>
              <Badge variant="outline">
                WC:{" "}
                <AccountingNumber
                  value={summary.ratios.working_capital}
                  currencyCode={summary.currency_code}
                  colorize
                  className="ml-1"
                />
              </Badge>
            </CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-5">
              {ratioItems.map((ratio) => (
                <div
                  key={ratio.label}
                  className="rounded-lg border border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/60 p-3"
                  title={ratio.hint}
                >
                  <div className="text-[11px] font-medium text-[var(--lf-ink-muted)]">{ratio.label}</div>
                  <div className="mt-1 font-mono-tabular text-lg font-semibold text-[var(--lf-ink)]">
                    {ratio.value}
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center justify-between">
                <span>Governance &amp; Exception Signals</span>
                <Badge variant={summary.warnings.length > 0 ? "warning" : "positive"}>
                  {summary.warnings.length} {summary.warnings.length === 1 ? "Alert" : "Alerts"}
                </Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {summary.warnings.length === 0 ? (
                <div className="flex items-center gap-2 rounded-lg border border-[var(--lf-positive)]/30 bg-[var(--lf-positive-soft)] px-3 py-2.5 text-xs text-[var(--lf-positive)]">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  <span>No material suspense, GST mismatch, or period exceptions flagged.</span>
                </div>
              ) : (
                summary.warnings.slice(0, 4).map((w) => (
                  <Link
                    key={w.code}
                    href={w.href}
                    className="flex items-start justify-between gap-2 rounded-lg border border-[var(--lf-border)] px-3 py-2 text-xs transition-colors hover:bg-[var(--lf-surface-muted)]"
                  >
                    <div className="flex items-start gap-2">
                      {w.severity === "critical" || w.severity === "warning" ? (
                        <AlertTriangle
                          className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${
                            w.severity === "critical" ? "text-[var(--lf-danger)]" : "text-[var(--lf-warning)]"
                          }`}
                        />
                      ) : (
                        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--lf-accent)]" />
                      )}
                      <div>
                        <div className="font-semibold text-[var(--lf-ink)]">{w.title}</div>
                        <div className="mt-0.5 text-[11px] text-[var(--lf-ink-muted)]">{w.detail}</div>
                      </div>
                    </div>
                    <ArrowUpRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--lf-ink-subtle)]" />
                  </Link>
                ))
              )}
            </CardContent>
          </Card>
        </section>
      ) : null}

      {show("trend_charts") ? (
        <section className="grid gap-4 lg:grid-cols-2">
          <ChartCard
            title="Monthly Revenue vs Expenses"
            subtitle="Accrual P&L comparison across active financial year months"
            periodBadge={summary.financial_year_label}
            unitBadge={summary.currency_code}
            isEmpty={summary.monthly_series.length === 0}
          >
            <LazyRevenueExpenseBarChart data={summary.monthly_series} currencyCode={summary.currency_code} />
          </ChartCard>

          <ChartCard
            title="Gross Profit & Net Profit Trend"
            subtitle="Cumulative operational margin progression by month"
            periodBadge={summary.financial_year_label}
            unitBadge={summary.currency_code}
            isEmpty={summary.monthly_series.length === 0}
          >
            <LazyProfitTrendAreaChart data={summary.monthly_series} currencyCode={summary.currency_code} />
          </ChartCard>

          <ChartCard
            title="Cash Inflow vs Outflow"
            subtitle="Monthly receipts vs disbursements through cash and bank ledgers"
            periodBadge={summary.financial_year_label}
            unitBadge={summary.currency_code}
            isEmpty={summary.monthly_series.length === 0}
          >
            <LazyCashInflowOutflowChart data={summary.monthly_series} currencyCode={summary.currency_code} />
          </ChartCard>

          <ChartCard
            title="Cash & Bank Liquidity Trend"
            subtitle="Closing cumulative Cash & Bank balance per month"
            periodBadge={summary.financial_year_label}
            unitBadge={summary.currency_code}
            isEmpty={summary.monthly_series.length === 0}
          >
            <LazyCashAndWorkingCapitalChart
              data={summary.monthly_series}
              currencyCode={summary.currency_code}
              mode="cash"
            />
          </ChartCard>
        </section>
      ) : null}

      {show("composition_ageing") ? (
        <section className="grid gap-4 lg:grid-cols-2">
          <ChartCard
            title="Revenue Composition"
            subtitle="Top income ledgers contributing to recognized turnover"
            unitBadge={summary.currency_code}
            isEmpty={summary.revenue_composition.length === 0}
            emptyMessage="No posted revenue ledger entries in the active FY yet."
          >
            <LazyCompositionChart
              items={summary.revenue_composition}
              currencyCode={summary.currency_code}
              variant="donut"
            />
          </ChartCard>

          <ChartCard
            title="Expense Breakdown"
            subtitle="Top operating and direct expense categories"
            unitBadge={summary.currency_code}
            isEmpty={summary.expense_composition.length === 0}
            emptyMessage="No posted expense ledger entries in the active FY yet."
          >
            <LazyCompositionChart
              items={summary.expense_composition}
              currencyCode={summary.currency_code}
              variant="bar"
            />
          </ChartCard>

          <ChartCard
            title="Accounts Receivable Ageing"
            subtitle="Open debtor exposure bucketed by overdue days"
            unitBadge={summary.currency_code}
            isEmpty={summary.ageing_comparison.every((b) => Number(b.receivables) === 0)}
            emptyMessage="No open receivable ageing buckets."
          >
            <LazyAgeingBucketChart
              data={summary.ageing_comparison}
              currencyCode={summary.currency_code}
              mode="receivables"
            />
          </ChartCard>

          <ChartCard
            title="Accounts Payable Ageing"
            subtitle="Open creditor obligations bucketed by due age"
            unitBadge={summary.currency_code}
            isEmpty={summary.ageing_comparison.every((b) => Number(b.payables) === 0)}
            emptyMessage="No open payable ageing buckets."
          >
            <LazyAgeingBucketChart
              data={summary.ageing_comparison}
              currencyCode={summary.currency_code}
              mode="payables"
            />
          </ChartCard>
        </section>
      ) : null}

      {show("capital_concentration") ? (
        <section className="grid gap-4 lg:grid-cols-2">
          <ChartCard
            title="Working Capital Trajectory"
            subtitle="Monthly net Current Assets minus Current Liabilities"
            periodBadge={summary.financial_year_label}
            unitBadge={summary.currency_code}
            isEmpty={summary.monthly_series.length === 0}
          >
            <LazyCashAndWorkingCapitalChart
              data={summary.monthly_series}
              currencyCode={summary.currency_code}
              mode="working_capital"
            />
          </ChartCard>

          <ChartCard
            title="Budget vs Actual Cost Centre Variance"
            subtitle="Allocated cost budgets vs actual YTD spend"
            unitBadge={summary.currency_code}
            isEmpty={summary.budget_vs_actual.length === 0}
            emptyMessage="No active cost budgets configured for this FY."
          >
            <LazyBudgetVsActualChart
              items={summary.budget_vs_actual}
              currencyCode={summary.currency_code}
            />
          </ChartCard>

          <ChartCard
            title="Customer Exposure Concentration"
            subtitle="Top debtor ledgers by closing balance"
            unitBadge={summary.currency_code}
            isEmpty={summary.customer_concentration.length === 0}
            emptyMessage="No debtor concentration data recorded."
          >
            <LazyCompositionChart
              items={summary.customer_concentration}
              currencyCode={summary.currency_code}
              variant="bar"
            />
          </ChartCard>

          <ChartCard
            title="Supplier Exposure Concentration"
            subtitle="Top creditor ledgers by closing payable balance"
            unitBadge={summary.currency_code}
            isEmpty={summary.supplier_concentration.length === 0}
            emptyMessage="No creditor concentration data recorded."
          >
            <LazyCompositionChart
              items={summary.supplier_concentration}
              currencyCode={summary.currency_code}
              variant="bar"
            />
          </ChartCard>
        </section>
      ) : null}
    </div>
  );
}
