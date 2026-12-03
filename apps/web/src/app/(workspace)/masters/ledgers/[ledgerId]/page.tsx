"use client";

import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import type { ColumnDef } from "@tanstack/react-table";
import { ArrowLeft, ExternalLink, FilePlus2, RefreshCw } from "lucide-react";
import type { LedgerBookEntryRow, LedgerStatementResponse } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { apiClient, formatApiError } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { KpiCard } from "@/components/charts/kpi-card";
import { FinancialDataGrid } from "@/components/ui/financial-data-grid";
import { AccountingNumber } from "@/components/ui/accounting-number";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState } from "@/components/ui/state-blocks";
import { KpiSkeleton, TableSkeleton } from "@/components/ui/skeleton";

export default function LedgerDetailPage() {
  const params = useParams<{ ledgerId: string }>();
  const ledgerId = params?.ledgerId ?? "";
  const { context } = useSession();

  const [statement, setStatement] = React.useState<LedgerStatementResponse | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const companyId = context?.active_company?.id;
  const fyId = context?.active_financial_year?.id;

  const loadStatement = React.useCallback(async () => {
    if (!companyId || !ledgerId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.getGeneralLedgerStatement(companyId, {
        ledgerId,
        financialYearId: fyId,
      });
      setStatement(res);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setLoading(false);
    }
  }, [companyId, fyId, ledgerId]);

  React.useEffect(() => {
    void loadStatement();
  }, [loadStatement]);

  const columns: ColumnDef<LedgerBookEntryRow>[] = [
    {
      accessorKey: "entry_date",
      header: "Date",
      cell: ({ row }) => (
        <span className="font-mono-tabular text-xs">{row.original.entry_date}</span>
      ),
    },
    {
      accessorKey: "voucher_number",
      header: "Voucher #",
      cell: ({ row }) => (
        <Link
          href={`/vouchers/${row.original.voucher_id}`}
          className="inline-flex items-center gap-1 font-mono-tabular font-semibold text-[var(--lf-accent)] hover:underline"
        >
          <span>{row.original.voucher_number}</span>
          <ExternalLink className="h-3 w-3" />
        </Link>
      ),
    },
    {
      accessorKey: "voucher_type",
      header: "Type",
      cell: ({ row }) => <Badge variant="outline">{row.original.voucher_type}</Badge>,
    },
    {
      accessorKey: "particulars",
      header: "Particulars & Narration",
      cell: ({ row }) => (
        <div>
          <div className="font-medium text-[var(--lf-ink)]">{row.original.particulars}</div>
          {row.original.narration ? (
            <div className="text-[11px] text-[var(--lf-ink-subtle)]">{row.original.narration}</div>
          ) : null}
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
          currencyCode={statement?.currency_code ?? "INR"}
          zeroAsDash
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
          currencyCode={statement?.currency_code ?? "INR"}
          zeroAsDash
        />
      ),
    },
    {
      accessorKey: "running_balance",
      header: "Running Balance",
      meta: { align: "right" as const, isNumeric: true },
      cell: ({ row }) => (
        <span className="inline-flex items-center gap-1 font-semibold">
          <AccountingNumber
            value={row.original.running_balance}
            currencyCode={statement?.currency_code ?? "INR"}
          />
          <span className="text-[10px] text-[var(--lf-ink-subtle)]">
            {row.original.running_direction === "DEBIT" ? "Dr" : "Cr"}
          </span>
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title={statement ? `${statement.ledger_name} (${statement.ledger_code})` : "Ledger Account Statement"}
        description={
          statement
            ? `Running General Ledger account statement (${statement.from_date} to ${statement.to_date})`
            : "Inspect posted transactions, opening balance, and running Dr/Cr balance"
        }
        badges={
          statement ? (
            <Badge variant="accent">
              Closing {statement.closing_direction === "DEBIT" ? "Dr" : "Cr"}
            </Badge>
          ) : undefined
        }
        actions={
          <>
            <Link href="/masters/ledgers">
              <Button variant="outline" size="sm">
                <ArrowLeft className="mr-1.5 h-3.5 w-3.5" />
                All Ledgers
              </Button>
            </Link>
            <Button variant="outline" size="sm" onClick={() => loadStatement()} disabled={loading}>
              <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Link href="/vouchers/new">
              <Button size="sm">
                <FilePlus2 className="mr-1.5 h-3.5 w-3.5" />
                Post Entry
              </Button>
            </Link>
          </>
        }
      />

      {!companyId ? (
        <EmptyState title="No company selected" message="Select a company to view ledger details." />
      ) : error ? (
        <ErrorState title="Could not load ledger statement" message={error} onRetry={loadStatement} />
      ) : loading && !statement ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <KpiSkeleton key={i} />
            ))}
          </div>
          <TableSkeleton />
        </div>
      ) : statement ? (
        <>
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label={`Opening Balance (${statement.opening_direction})`}
              value={statement.opening_balance}
              unit="CURRENCY"
              currencyCode={statement.currency_code}
            />
            <KpiCard
              label="Total Period Debit"
              value={statement.total_debit}
              unit="CURRENCY"
              currencyCode={statement.currency_code}
            />
            <KpiCard
              label="Total Period Credit"
              value={statement.total_credit}
              unit="CURRENCY"
              currencyCode={statement.currency_code}
            />
            <KpiCard
              label={`Closing Balance (${statement.closing_direction})`}
              value={statement.closing_balance}
              unit="CURRENCY"
              currencyCode={statement.currency_code}
            />
          </section>

          <FinancialDataGrid
            title="General Ledger Statement"
            description="Every posted journal line affecting this ledger in chronological order"
            data={statement.entries}
            columns={columns}
            searchPlaceholder="Search voucher #, particulars, or narration…"
            exportFilename={`ledger-${statement.ledger_code}-statement.csv`}
            emptyMessage="No posted transactions for this ledger in the active financial year."
          />
        </>
      ) : null}
    </div>
  );
}
