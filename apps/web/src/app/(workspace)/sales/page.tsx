"use client";

import * as React from "react";
import Link from "next/link";
import type { ColumnDef } from "@tanstack/react-table";
import { ArrowUpRight, FilePlus2, RefreshCw, ShoppingBag } from "lucide-react";
import type { ExecutiveSummaryResponse, GstInvoiceSummary } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { apiClient, formatApiError } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { KpiCard } from "@/components/charts/kpi-card";
import { ChartCard } from "@/components/charts/chart-card";
import {
  LazyAgeingBucketChart,
  LazyCompositionChart,
  LazyRevenueExpenseBarChart,
} from "@/components/dashboard/lazy-charts";
import { FinancialDataGrid } from "@/components/ui/financial-data-grid";
import { AccountingNumber } from "@/components/ui/accounting-number";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState } from "@/components/ui/state-blocks";
import { ChartSkeleton, KpiSkeleton } from "@/components/ui/skeleton";

export default function SalesOverviewPage() {
  const { context } = useSession();
  const [summary, setSummary] = React.useState<ExecutiveSummaryResponse | null>(null);
  const [invoices, setInvoices] = React.useState<GstInvoiceSummary[]>([]);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const companyId = context?.active_company?.id;
  const fyId = context?.active_financial_year?.id;

  const loadData = React.useCallback(async () => {
    if (!companyId || !fyId) return;
    setLoading(true);
    setError(null);
    try {
      const [execData, salesInv, creditNotes] = await Promise.all([
        apiClient.getExecutiveSummary(companyId, { financialYearId: fyId }),
        apiClient.listGstInvoices(companyId, "SALES_INVOICE"),
        apiClient.listGstInvoices(companyId, "CREDIT_NOTE"),
      ]);
      setSummary(execData);
      setInvoices(
        [...salesInv, ...creditNotes].sort((a, b) =>
          b.document_date.localeCompare(a.document_date)
        )
      );
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setLoading(false);
    }
  }, [companyId, fyId]);

  React.useEffect(() => {
    void loadData();
  }, [loadData]);

  const metrics = React.useMemo(() => {
    const kpiMap = new Map((summary?.kpis ?? []).map((k) => [k.key, k]));
    const grossBilled = invoices.reduce(
      (sum, row) =>
        sum + (row.document_type === "CREDIT_NOTE" ? -Number(row.grand_total) : Number(row.grand_total)),
      0
    );
    const postedCount = invoices.filter((r) => r.status === "POSTED").length;
    return {
      recognizedRevenue: kpiMap.get("total_revenue")?.value ?? "0.00",
      receivables: kpiMap.get("accounts_receivable")?.value ?? "0.00",
      netBilled: grossBilled.toFixed(2),
      postedCount: String(postedCount),
    };
  }, [invoices, summary]);

  const columns: ColumnDef<GstInvoiceSummary>[] = [
    {
      accessorKey: "document_date",
      header: "Date",
      cell: ({ row }) => (
        <span className="font-mono-tabular text-xs">{row.original.document_date}</span>
      ),
    },
    {
      accessorKey: "document_number",
      header: "Invoice / Note No.",
      cell: ({ row }) => (
        <span className="font-mono-tabular font-semibold text-[var(--lf-ink)]">
          {row.original.document_number ?? "DRAFT"}
        </span>
      ),
    },
    {
      accessorKey: "document_type",
      header: "Type",
      cell: ({ row }) => (
        <Badge variant={row.original.document_type === "CREDIT_NOTE" ? "warning" : "accent"}>
          {row.original.document_type.replaceAll("_", " ")}
        </Badge>
      ),
    },
    {
      accessorKey: "party_name",
      header: "Customer",
      cell: ({ row }) => (
        <div>
          <div className="font-medium text-[var(--lf-ink)]">{row.original.party_name}</div>
          {row.original.party_gstin ? (
            <div className="font-mono-tabular text-[11px] text-[var(--lf-ink-subtle)]">
              GSTIN: {row.original.party_gstin}
            </div>
          ) : null}
        </div>
      ),
    },
    {
      accessorKey: "taxable_value",
      header: "Taxable",
      meta: { align: "right" as const, isNumeric: true },
      cell: ({ row }) => (
        <AccountingNumber
          value={row.original.taxable_value}
          currencyCode={row.original.currency_code}
        />
      ),
    },
    {
      id: "tax_total",
      header: "GST",
      meta: { align: "right" as const, isNumeric: true },
      accessorFn: (r) =>
        Number(r.cgst_total) + Number(r.sgst_total) + Number(r.igst_total) + Number(r.cess_total),
      cell: ({ getValue, row }) => (
        <AccountingNumber
          value={Number(getValue())}
          currencyCode={row.original.currency_code}
        />
      ),
    },
    {
      accessorKey: "grand_total",
      header: "Grand Total",
      meta: { align: "right" as const, isNumeric: true },
      cell: ({ row }) => (
        <AccountingNumber
          value={row.original.grand_total}
          currencyCode={row.original.currency_code}
          className="font-semibold"
        />
      ),
    },
    {
      accessorKey: "status",
      header: "Status",
      cell: ({ row }) => (
        <Badge variant={row.original.status === "POSTED" ? "positive" : "warning"}>
          {row.original.status}
        </Badge>
      ),
    },
    {
      id: "open",
      header: "Workspace",
      meta: { align: "right" as const },
      cell: () => (
        <Link
          href="/gst/invoices"
          className="inline-flex items-center gap-1 text-xs font-medium text-[var(--lf-accent)] hover:underline"
        >
          Manage <ArrowUpRight className="h-3 w-3" />
        </Link>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Sales & Receivables Intelligence"
        description="Revenue realization, sales billing register, customer concentration & receivable ageing"
        badges={
          summary ? <Badge variant="accent">{summary.financial_year_label}</Badge> : undefined
        }
        actions={
          <>
            <Button variant="outline" size="sm" onClick={() => loadData()} disabled={loading}>
              <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Link href="/gst/invoices">
              <Button size="sm">
                <FilePlus2 className="mr-1.5 h-3.5 w-3.5" />
                Create Sales Invoice
              </Button>
            </Link>
          </>
        }
      />

      {!companyId || !fyId ? (
        <EmptyState
          title="Select an active company and financial year"
          message="Sales telemetry and GST billing registers load for the active company context."
        />
      ) : error ? (
        <ErrorState title="Could not load sales overview" message={error} onRetry={loadData} />
      ) : loading && !summary ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <KpiSkeleton key={i} />
            ))}
          </div>
          <ChartSkeleton />
        </div>
      ) : (
        <>
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Recognized GL Revenue"
              value={metrics.recognizedRevenue}
              unit="CURRENCY"
              currencyCode={summary?.currency_code ?? "INR"}
              href="/reports/statements"
            />
            <KpiCard
              label="Accounts Receivable"
              value={metrics.receivables}
              unit="CURRENCY"
              currencyCode={summary?.currency_code ?? "INR"}
              href="/reports/analysis"
            />
            <KpiCard
              label="Net GST Sales Billed"
              value={metrics.netBilled}
              unit="CURRENCY"
              currencyCode={summary?.currency_code ?? "INR"}
              href="/gst/invoices"
            />
            <KpiCard
              label="Posted Sales Documents"
              value={metrics.postedCount}
              unit="COUNT"
              href="/gst/invoices"
            />
          </section>

          <section className="grid gap-4 lg:grid-cols-3">
            <ChartCard
              title="Monthly Sales vs Expenses"
              subtitle="Operating income trajectory in active FY"
              unitBadge={summary?.currency_code ?? "INR"}
              isEmpty={!summary?.monthly_series.length}
            >
              <LazyRevenueExpenseBarChart
                data={summary?.monthly_series ?? []}
                currencyCode={summary?.currency_code ?? "INR"}
              />
            </ChartCard>

            <ChartCard
              title="Customer Exposure Concentration"
              subtitle="Top Sundry Debtor balances"
              unitBadge={summary?.currency_code ?? "INR"}
              isEmpty={!summary?.customer_concentration.length}
              emptyMessage="No outstanding debtor balances recorded."
            >
              <LazyCompositionChart
                items={summary?.customer_concentration ?? []}
                currencyCode={summary?.currency_code ?? "INR"}
                variant="bar"
              />
            </ChartCard>

            <ChartCard
              title="Accounts Receivable Ageing"
              subtitle="Open debtor overdue distribution"
              unitBadge={summary?.currency_code ?? "INR"}
              isEmpty={
                !summary?.ageing_comparison.length ||
                summary.ageing_comparison.every((b) => Number(b.receivables) === 0)
              }
              emptyMessage="No overdue receivable buckets."
            >
              <LazyAgeingBucketChart
                data={summary?.ageing_comparison ?? []}
                currencyCode={summary?.currency_code ?? "INR"}
                mode="receivables"
              />
            </ChartCard>
          </section>

          <FinancialDataGrid
            title="Sales Invoices & Credit Notes Register"
            description="Persisted GST outward supply documents linked to accounting vouchers"
            data={invoices}
            columns={columns}
            searchPlaceholder="Search invoice number, customer name, or GSTIN…"
            exportFilename="sales-invoices-register.csv"
            emptyMessage="No sales invoices or credit notes created yet."
            toolbarActions={
              <Link href="/gst/invoices">
                <Button variant="outline" size="sm">
                  <ShoppingBag className="mr-1.5 h-3.5 w-3.5" />
                  Full GST Billing Workspace
                </Button>
              </Link>
            }
          />
        </>
      )}
    </div>
  );
}
