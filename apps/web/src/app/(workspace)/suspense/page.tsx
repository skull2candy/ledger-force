"use client";

import * as React from "react";
import Link from "next/link";
import type { ColumnDef } from "@tanstack/react-table";
import { ArrowUpRight, CheckCircle2, FilePlus2, GitCompareArrows, RefreshCw } from "lucide-react";
import type { SuspenseItem, SuspenseWorkbenchResponse } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { apiClient, formatApiError } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { KpiCard } from "@/components/charts/kpi-card";
import { ChartCard } from "@/components/charts/chart-card";
import { LazyCompositionChart } from "@/components/dashboard/lazy-charts";
import { FinancialDataGrid } from "@/components/ui/financial-data-grid";
import { AccountingNumber } from "@/components/ui/accounting-number";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState } from "@/components/ui/state-blocks";
import { ChartSkeleton, KpiSkeleton } from "@/components/ui/skeleton";

export default function SuspenseManagementPage() {
  const { context } = useSession();
  const [data, setData] = React.useState<SuspenseWorkbenchResponse | null>(null);
  const [sourceFilter, setSourceFilter] = React.useState<"ALL" | "GL_ENTRY" | "BANK_STATEMENT_LINE">("ALL");
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const companyId = context?.active_company?.id;
  const fyId = context?.active_financial_year?.id;

  const loadSuspense = React.useCallback(async () => {
    if (!companyId || !fyId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.getSuspenseWorkbench(companyId, fyId);
      setData(res);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setLoading(false);
    }
  }, [companyId, fyId]);

  React.useEffect(() => {
    void loadSuspense();
  }, [loadSuspense]);

  const filteredItems = React.useMemo(() => {
    if (!data) return [];
    if (sourceFilter === "ALL") return data.items;
    return data.items.filter((i) => i.source_type === sourceFilter);
  }, [data, sourceFilter]);

  const columns: ColumnDef<SuspenseItem>[] = [
    {
      accessorKey: "txn_date",
      header: "Date",
      cell: ({ row }) => (
        <span className="font-mono-tabular text-xs">{row.original.txn_date}</span>
      ),
    },
    {
      accessorKey: "source_type",
      header: "Origin",
      cell: ({ row }) => (
        <Badge variant={row.original.source_type === "BANK_STATEMENT_LINE" ? "warning" : "accent"}>
          {row.original.source_type === "BANK_STATEMENT_LINE" ? "Bank Statement" : "Suspense GL"}
        </Badge>
      ),
    },
    {
      accessorKey: "reference",
      header: "Reference / Ledger",
      cell: ({ row }) => (
        <div>
          <div className="font-mono-tabular text-xs font-semibold text-[var(--lf-ink)]">
            {row.original.reference ?? "UNREF"}
          </div>
          {row.original.ledger_name ? (
            <div className="text-[11px] text-[var(--lf-ink-subtle)]">{row.original.ledger_name}</div>
          ) : null}
        </div>
      ),
    },
    {
      accessorKey: "description",
      header: "Description & Recommended Clearance",
      cell: ({ row }) => (
        <div className="max-w-[320px]">
          <div className="truncate text-xs font-medium text-[var(--lf-ink)]">
            {row.original.description}
          </div>
          <div className="mt-0.5 text-[11px] text-[var(--lf-teal)]">
            {row.original.suggested_action}
          </div>
        </div>
      ),
    },
    {
      accessorKey: "debit_amount",
      header: "Debit",
      meta: { align: "right" as const, isNumeric: true },
      cell: ({ row }) => (
        <AccountingNumber
          value={row.original.debit_amount}
          currencyCode={data?.currency_code ?? "INR"}
        />
      ),
    },
    {
      accessorKey: "credit_amount",
      header: "Credit",
      meta: { align: "right" as const, isNumeric: true },
      cell: ({ row }) => (
        <AccountingNumber
          value={row.original.credit_amount}
          currencyCode={data?.currency_code ?? "INR"}
        />
      ),
    },
    {
      accessorKey: "age_days",
      header: "Age",
      meta: { align: "right" as const, isNumeric: true },
      cell: ({ row }) => (
        <Badge variant={row.original.age_days > 30 ? "danger" : "neutral"}>
          {row.original.age_days}d
        </Badge>
      ),
    },
    {
      id: "resolve",
      header: "Clearance",
      meta: { align: "right" as const },
      cell: ({ row }) =>
        row.original.source_type === "BANK_STATEMENT_LINE" ? (
          <Link
            href="/banking/reconciliation"
            className="inline-flex items-center gap-1 text-xs font-medium text-[var(--lf-accent)] hover:underline"
          >
            Reconcile in BRS <ArrowUpRight className="h-3 w-3" />
          </Link>
        ) : (
          <Link
            href="/vouchers/new?type=JOURNAL"
            className="inline-flex items-center gap-1 text-xs font-medium text-[var(--lf-accent)] hover:underline"
          >
            Clear via Journal <ArrowUpRight className="h-3 w-3" />
          </Link>
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Suspense & Discrepancy Clearance Workbench"
        description="Track temporary suspense GL postings and unclassified bank lines until cleared to final accounts"
        badges={
          data ? (
            <Badge variant={data.unresolved_count === 0 ? "positive" : "warning"}>
              {data.unresolved_count} Open Items
            </Badge>
          ) : undefined
        }
        actions={
          <>
            <Button variant="outline" size="sm" onClick={() => loadSuspense()} disabled={loading}>
              <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Link href="/banking/reconciliation">
              <Button variant="outline" size="sm">
                <GitCompareArrows className="mr-1.5 h-3.5 w-3.5" />
                Open BRS
              </Button>
            </Link>
            <Link href="/vouchers/new?type=JOURNAL">
              <Button size="sm">
                <FilePlus2 className="mr-1.5 h-3.5 w-3.5" />
                Adjustment Journal
              </Button>
            </Link>
          </>
        }
      />

      {!companyId || !fyId ? (
        <EmptyState
          title="Select a company and financial year"
          message="Suspense balances are tracked per company and financial period."
        />
      ) : error ? (
        <ErrorState title="Could not load suspense workbench" message={error} onRetry={loadSuspense} />
      ) : loading && !data ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <KpiSkeleton key={i} />
            ))}
          </div>
          <ChartSkeleton />
        </div>
      ) : data ? (
        <>
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Total Suspense Debit"
              value={data.total_debit}
              unit="CURRENCY"
              currencyCode={data.currency_code}
            />
            <KpiCard
              label="Total Suspense Credit"
              value={data.total_credit}
              unit="CURRENCY"
              currencyCode={data.currency_code}
            />
            <KpiCard
              label="Net Uncleared Balance"
              value={data.net_balance}
              unit="CURRENCY"
              currencyCode={data.currency_code}
            />
            <KpiCard
              label="Unresolved Entries"
              value={String(data.unresolved_count)}
              unit="COUNT"
            />
          </section>

          {data.unresolved_count === 0 ? (
            <div className="flex items-center gap-3 rounded-xl border border-[var(--lf-positive)]/35 bg-[var(--lf-positive-soft)] px-4 py-3 text-xs font-medium text-[var(--lf-positive)]">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>
                Suspense accounts are completely reconciled and clear (zero open GL or bank suspense items).
              </span>
            </div>
          ) : null}

          <section className="grid gap-4 lg:grid-cols-2">
            <ChartCard
              title="Suspense Exposure by Age Bracket"
              subtitle="Distribution of open suspense amounts by days unresolved"
              unitBadge={data.currency_code}
              isEmpty={data.ageing_buckets.every((b) => Number(b.amount) === 0)}
              emptyMessage="Zero open suspense exposure across age brackets."
            >
              <LazyCompositionChart
                items={data.ageing_buckets}
                currencyCode={data.currency_code}
                variant="bar"
              />
            </ChartCard>

            <ChartCard
              title="Monthly Suspense Gross Volume"
              subtitle="Absolute suspense activity posted or imported by month"
              unitBadge={data.currency_code}
              isEmpty={data.movement_series.length === 0}
              emptyMessage="No suspense movement recorded in active FY."
            >
              <LazyCompositionChart
                items={data.movement_series}
                currencyCode={data.currency_code}
                variant="donut"
              />
            </ChartCard>
          </section>

          <FinancialDataGrid
            title="Suspense & Discrepancy Register"
            description="Every unresolved bank line or suspense GL item with suggested clearance route"
            data={filteredItems}
            columns={columns}
            searchPlaceholder="Search ledger, bank reference, or description…"
            exportFilename="suspense-workbench.csv"
            emptyMessage="No open suspense items matching the selected filter."
            toolbarActions={
              <div className="flex items-center gap-1 rounded-lg border border-[var(--lf-border)] bg-[var(--lf-bg)] p-0.5 text-xs">
                {(["ALL", "GL_ENTRY", "BANK_STATEMENT_LINE"] as const).map((mode) => (
                  <button
                    key={mode}
                    type="button"
                    onClick={() => setSourceFilter(mode)}
                    className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                      sourceFilter === mode
                        ? "bg-[var(--lf-surface)] text-[var(--lf-ink)] shadow-sm"
                        : "text-[var(--lf-ink-muted)] hover:text-[var(--lf-ink)]"
                    }`}
                  >
                    {mode === "ALL" ? "All" : mode === "GL_ENTRY" ? "Suspense GL" : "Bank Lines"}
                  </button>
                ))}
              </div>
            }
          />
        </>
      ) : null}
    </div>
  );
}
