"use client";

import * as React from "react";
import Link from "next/link";
import type { ColumnDef } from "@tanstack/react-table";
import { ArrowUpRight, FilePlus2, RefreshCw, ShoppingCart } from "lucide-react";
import type { ExecutiveSummaryResponse, GstInvoiceSummary } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { apiClient, formatApiError } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { KpiCard } from "@/components/charts/kpi-card";
import { ChartCard } from "@/components/charts/chart-card";
import {
  LazyAgeingBucketChart,
  LazyCompositionChart,
} from "@/components/dashboard/lazy-charts";
import { FinancialDataGrid } from "@/components/ui/financial-data-grid";
import { AccountingNumber } from "@/components/ui/accounting-number";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState } from "@/components/ui/state-blocks";
import { ChartSkeleton, KpiSkeleton } from "@/components/ui/skeleton";

export default function PurchasesOverviewPage() {
  const { context } = useSession();
  const [summary, setSummary] = React.useState<ExecutiveSummaryResponse | null>(null);
  const [bills, setBills] = React.useState<GstInvoiceSummary[]>([]);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const companyId = context?.active_company?.id;
  const fyId = context?.active_financial_year?.id;

  const loadData = React.useCallback(async () => {
    if (!companyId || !fyId) return;
    setLoading(true);
    setError(null);
    try {
      const [execData, purchaseBills, debitNotes] = await Promise.all([
        apiClient.getExecutiveSummary(companyId, { financialYearId: fyId }),
        apiClient.listGstInvoices(companyId, "PURCHASE_BILL"),
        apiClient.listGstInvoices(companyId, "DEBIT_NOTE"),
      ]);
      setSummary(execData);
      setBills(
        [...purchaseBills, ...debitNotes].sort((a, b) =>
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
    const netBills = bills.reduce(
      (sum, row) =>
        sum + (row.document_type === "DEBIT_NOTE" ? -Number(row.grand_total) : Number(row.grand_total)),
      0
    );
    const eligibleItc = bills
      .filter((r) => r.status === "POSTED" && r.itc_eligibility === "ELIGIBLE")
      .reduce(
        (sum, r) =>
          sum + Number(r.cgst_total) + Number(r.sgst_total) + Number(r.igst_total) + Number(r.cess_total),
        0
      );
    return {
      totalExpenses: kpiMap.get("total_expenses")?.value ?? "0.00",
      payables: kpiMap.get("accounts_payable")?.value ?? "0.00",
      netBills: netBills.toFixed(2),
      eligibleItc: eligibleItc.toFixed(2),
    };
  }, [bills, summary]);

  const columns: ColumnDef<GstInvoiceSummary>[] = [
    {
      accessorKey: "document_date",
      header: "Bill Date",
      cell: ({ row }) => (
        <span className="font-mono-tabular text-xs">{row.original.document_date}</span>
      ),
    },
    {
      accessorKey: "document_number",
      header: "Voucher / Bill No.",
      cell: ({ row }) => (
        <div>
          <div className="font-mono-tabular font-semibold text-[var(--lf-ink)]">
            {row.original.document_number ?? "DRAFT"}
          </div>
          {row.original.supplier_invoice_number ? (
            <div className="font-mono-tabular text-[11px] text-[var(--lf-ink-subtle)]">
              Vendor Ref: {row.original.supplier_invoice_number}
            </div>
          ) : null}
        </div>
      ),
    },
    {
      accessorKey: "document_type",
      header: "Type",
      cell: ({ row }) => (
        <Badge variant={row.original.document_type === "DEBIT_NOTE" ? "warning" : "teal"}>
          {row.original.document_type.replaceAll("_", " ")}
        </Badge>
      ),
    },
    {
      accessorKey: "party_name",
      header: "Vendor",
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
      accessorKey: "itc_eligibility",
      header: "ITC",
      cell: ({ row }) => (
        <Badge variant={row.original.itc_eligibility === "ELIGIBLE" ? "positive" : "neutral"}>
          {row.original.itc_eligibility}
        </Badge>
      ),
    },
    {
      accessorKey: "grand_total",
      header: "Bill Total",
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
        title="Purchases, Vendors & Input Tax Credit"
        description="Procurement expenditure, vendor payables ageing, supplier concentration & eligible ITC register"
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
                Record Purchase Bill
              </Button>
            </Link>
          </>
        }
      />

      {!companyId || !fyId ? (
        <EmptyState
          title="Select an active company and financial year"
          message="Purchase registers and payable intelligence load for the active company."
        />
      ) : error ? (
        <ErrorState title="Could not load purchases overview" message={error} onRetry={loadData} />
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
              label="Total GL Expenses"
              value={metrics.totalExpenses}
              unit="CURRENCY"
              currencyCode={summary?.currency_code ?? "INR"}
              invertDeltaColor
              href="/reports/statements"
            />
            <KpiCard
              label="Accounts Payable"
              value={metrics.payables}
              unit="CURRENCY"
              currencyCode={summary?.currency_code ?? "INR"}
              invertDeltaColor
              href="/reports/analysis"
            />
            <KpiCard
              label="Net Purchase Bills"
              value={metrics.netBills}
              unit="CURRENCY"
              currencyCode={summary?.currency_code ?? "INR"}
              href="/gst/invoices"
            />
            <KpiCard
              label="Posted Eligible ITC"
              value={metrics.eligibleItc}
              unit="CURRENCY"
              currencyCode={summary?.currency_code ?? "INR"}
              href="/gst/returns"
            />
          </section>

          <section className="grid gap-4 lg:grid-cols-2">
            <ChartCard
              title="Supplier Payable Concentration"
              subtitle="Top Sundry Creditor balances"
              unitBadge={summary?.currency_code ?? "INR"}
              isEmpty={!summary?.supplier_concentration.length}
              emptyMessage="No outstanding supplier payables recorded."
            >
              <LazyCompositionChart
                items={summary?.supplier_concentration ?? []}
                currencyCode={summary?.currency_code ?? "INR"}
                variant="bar"
              />
            </ChartCard>

            <ChartCard
              title="Accounts Payable Ageing"
              subtitle="Vendor obligations by overdue bracket"
              unitBadge={summary?.currency_code ?? "INR"}
              isEmpty={
                !summary?.ageing_comparison.length ||
                summary.ageing_comparison.every((b) => Number(b.payables) === 0)
              }
              emptyMessage="No open payable ageing buckets."
            >
              <LazyAgeingBucketChart
                data={summary?.ageing_comparison ?? []}
                currencyCode={summary?.currency_code ?? "INR"}
                mode="payables"
              />
            </ChartCard>
          </section>

          <FinancialDataGrid
            title="Purchase Bills & Debit Notes Register"
            description="Persisted vendor inward supply bills and ITC status"
            data={bills}
            columns={columns}
            searchPlaceholder="Search bill number, vendor reference, supplier name, or GSTIN…"
            exportFilename="purchases-bills-register.csv"
            emptyMessage="No purchase bills or debit notes recorded yet."
            toolbarActions={
              <Link href="/gst/invoices">
                <Button variant="outline" size="sm">
                  <ShoppingCart className="mr-1.5 h-3.5 w-3.5" />
                  Open GST Billing
                </Button>
              </Link>
            }
          />
        </>
      )}
    </div>
  );
}
