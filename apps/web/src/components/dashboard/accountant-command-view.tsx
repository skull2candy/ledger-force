"use client";

import * as React from "react";
import Link from "next/link";
import type { ColumnDef } from "@tanstack/react-table";
import {
  AlertCircle,
  CheckCircle2,
  ClipboardList,
  Clock,
  ExternalLink,
  FilePlus2,
  GitCompareArrows,
  Scale,
} from "lucide-react";
import type {
  ExecutiveRecentVoucher,
  ExecutiveSummaryResponse,
} from "@ledgerforge/shared";
import { apiClient, formatApiError } from "@/lib/api-client";
import { useSession } from "@/components/providers/session-provider";
import { useNotifications } from "@/components/providers/notification-provider";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { AccountingNumber } from "@/components/ui/accounting-number";
import { FinancialDataGrid } from "@/components/ui/financial-data-grid";

interface AccountantCommandViewProps {
  summary: ExecutiveSummaryResponse;
  onRefresh: () => void | Promise<void>;
}

const VOUCHER_QUICK_LINKS = [
  { label: "Payment (F5)", href: "/vouchers/new?type=PAYMENT" },
  { label: "Receipt (F6)", href: "/vouchers/new?type=RECEIPT" },
  { label: "Contra (F4)", href: "/vouchers/new?type=CONTRA" },
  { label: "Journal (F7)", href: "/vouchers/new?type=JOURNAL" },
  { label: "Sales (F8)", href: "/vouchers/new?type=SALES" },
  { label: "Purchase (F9)", href: "/vouchers/new?type=PURCHASE" },
];

export function AccountantCommandView({ summary, onRefresh }: AccountantCommandViewProps) {
  const { context } = useSession();
  const { notify } = useNotifications();
  const [busyId, setBusyId] = React.useState<string | null>(null);
  const op = summary.operational;
  const companyId = context?.active_company?.id;

  const queues = [
    {
      label: "Today's Vouchers",
      count: op.today_vouchers_count,
      tone: "accent" as const,
      href: "/vouchers",
      icon: ClipboardList,
    },
    {
      label: "Pending Approval",
      count: op.pending_approvals_count,
      tone: op.pending_approvals_count > 0 ? ("warning" as const) : ("positive" as const),
      href: "/vouchers",
      icon: Clock,
    },
    {
      label: "Unposted Drafts",
      count: op.unposted_vouchers_count,
      tone: op.unposted_vouchers_count > 0 ? ("warning" as const) : ("neutral" as const),
      href: "/vouchers",
      icon: FilePlus2,
    },
    {
      label: "Unreconciled Bank Lines",
      count: op.unreconciled_bank_lines_count,
      tone: op.unreconciled_bank_lines_count > 0 ? ("warning" as const) : ("positive" as const),
      href: "/banking/reconciliation",
      icon: GitCompareArrows,
    },
    {
      label: "Suspense Items",
      count: op.suspense_items_count,
      tone: op.suspense_items_count > 0 ? ("danger" as const) : ("positive" as const),
      href: "/suspense",
      icon: Scale,
    },
    {
      label: "GST Return Exceptions",
      count: op.gst_exceptions_count,
      tone: op.gst_exceptions_count > 0 ? ("danger" as const) : ("positive" as const),
      href: "/gst/returns",
      icon: AlertCircle,
    },
  ];

  const closeChecklist = [
    {
      step: "Post or resolve all draft & pending vouchers",
      done: op.pending_approvals_count === 0 && op.unposted_vouchers_count === 0,
      href: "/vouchers",
      detail: `${op.pending_approvals_count} approvals · ${op.unposted_vouchers_count} drafts`,
    },
    {
      step: "Reconcile imported bank statement lines",
      done: op.unreconciled_bank_lines_count === 0,
      href: "/banking/reconciliation",
      detail: `${op.unreconciled_bank_lines_count} lines unreconciled`,
    },
    {
      step: "Clear temporary Suspense balance to zero",
      done: op.suspense_items_count === 0 && Number(op.suspense_balance) === 0,
      href: "/suspense",
      detail: `${op.suspense_items_count} open suspense entries`,
    },
    {
      step: "Resolve GST 2B / return matching exceptions",
      done: op.gst_exceptions_count === 0,
      href: "/gst/returns",
      detail: `${op.gst_exceptions_count} GST exceptions`,
    },
    {
      step: "Verify Financial Year status & lock policy",
      done: op.fy_status === "CLOSED",
      href: "/financial-years",
      detail: `Active FY status: ${op.fy_status}`,
    },
  ];

  async function handleQuickPost(voucher: ExecutiveRecentVoucher) {
    if (!companyId) return;
    setBusyId(voucher.id);
    try {
      if (voucher.status === "DRAFT" || voucher.status === "VALIDATED") {
        await apiClient.approveVoucher(companyId, voucher.id);
      }
      await apiClient.postVoucher(companyId, voucher.id);
      notify({
        variant: "success",
        title: "Voucher posted",
        message: `${voucher.voucher_number ?? voucher.voucher_type} posted to GL.`,
      });
      await onRefresh();
    } catch (err) {
      notify({
        variant: "error",
        title: "Action failed",
        message: formatApiError(err),
      });
    } finally {
      setBusyId(null);
    }
  }

  const columns: ColumnDef<ExecutiveRecentVoucher>[] = [
    {
      accessorKey: "voucher_date",
      header: "Date",
      cell: ({ row }) => (
        <span className="font-mono-tabular text-xs text-[var(--lf-ink-muted)]">
          {row.original.voucher_date}
        </span>
      ),
    },
    {
      accessorKey: "voucher_number",
      header: "Voucher No.",
      cell: ({ row }) => (
        <Link
          href={`/vouchers/${row.original.id}`}
          className="font-mono-tabular font-semibold text-[var(--lf-accent)] hover:underline"
        >
          {row.original.voucher_number ?? "DRAFT"}
        </Link>
      ),
    },
    {
      accessorKey: "voucher_type",
      header: "Type",
      cell: ({ row }) => <Badge variant="outline">{row.original.voucher_type}</Badge>,
    },
    {
      accessorKey: "narration",
      header: "Narration",
      cell: ({ row }) => (
        <span className="line-clamp-1 max-w-[260px] text-xs text-[var(--lf-ink-muted)]">
          {row.original.narration || "—"}
        </span>
      ),
    },
    {
      accessorKey: "total_debit",
      header: "Amount",
      meta: { align: "right" as const, isNumeric: true },
      cell: ({ row }) => (
        <AccountingNumber value={row.original.total_debit} currencyCode={summary.currency_code} />
      ),
    },
    {
      accessorKey: "status",
      header: "Status",
      cell: ({ row }) => {
        const s = row.original.status;
        const variant =
          s === "POSTED"
            ? "positive"
            : s === "DRAFT" || s === "VALIDATED" || s === "APPROVED"
              ? "warning"
              : "danger";
        return <Badge variant={variant}>{s}</Badge>;
      },
    },
    {
      id: "actions",
      header: "Action",
      meta: { align: "right" as const },
      cell: ({ row }) => {
        const v = row.original;
        if (v.status === "DRAFT" || v.status === "VALIDATED" || v.status === "APPROVED") {
          return (
            <Button
              size="sm"
              variant="secondary"
              disabled={busyId === v.id}
              onClick={() => handleQuickPost(v)}
            >
              {busyId === v.id
                ? "Posting…"
                : v.status === "APPROVED"
                  ? "Post"
                  : "Approve & Post"}
            </Button>
          );
        }
        return (
          <Link
            href={`/vouchers/${v.id}`}
            className="inline-flex items-center gap-1 text-xs font-medium text-[var(--lf-accent)] hover:underline"
          >
            Inspect <ExternalLink className="h-3 w-3" />
          </Link>
        );
      },
    },
  ];

  return (
    <div className="space-y-6">
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
        {queues.map((q) => {
          const Icon = q.icon;
          return (
            <Link key={q.label} href={q.href}>
              <Card interactive className="h-full">
                <CardContent className="flex flex-col justify-between gap-2 p-4">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--lf-ink-muted)]">
                      {q.label}
                    </span>
                    <Icon className="h-4 w-4 text-[var(--lf-ink-subtle)]" />
                  </div>
                  <div className="flex items-baseline justify-between">
                    <span className="font-mono-tabular text-2xl font-bold text-[var(--lf-ink)]">
                      {q.count}
                    </span>
                    <Badge variant={q.tone}>{q.count === 0 ? "Clear" : "Action"}</Badge>
                  </div>
                </CardContent>
              </Card>
            </Link>
          );
        })}
      </section>

      <section className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 pb-2">
            <div>
              <CardTitle>Fast Voucher Entry &amp; Shortcut Strip</CardTitle>
              <p className="mt-0.5 text-xs text-[var(--lf-ink-muted)]">
                Jump straight into balanced double-entry voucher creation
              </p>
            </div>
            <Link href="/vouchers/new">
              <Button size="sm">
                <FilePlus2 className="mr-1.5 h-3.5 w-3.5" /> New Voucher
              </Button>
            </Link>
          </CardHeader>
          <CardContent className="grid gap-2 sm:grid-cols-3">
            {VOUCHER_QUICK_LINKS.map((item) => (
              <Link
                key={item.label}
                href={item.href}
                className="flex items-center justify-between rounded-lg border border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/50 px-3 py-2.5 text-xs font-medium text-[var(--lf-ink)] transition-colors hover:border-[var(--lf-accent)] hover:bg-[var(--lf-accent-soft)]"
              >
                <span>{item.label}</span>
                <ExternalLink className="h-3.5 w-3.5 text-[var(--lf-ink-subtle)]" />
              </Link>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center justify-between">
              <span>Suspense Exposure</span>
              <Link href="/suspense" className="text-xs font-medium text-[var(--lf-accent)] hover:underline">
                Open Workbench
              </Link>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            <div className="flex items-center justify-between rounded-lg bg-[var(--lf-surface-muted)] px-3 py-2">
              <span className="text-[var(--lf-ink-muted)]">Total Suspense Debit</span>
              <AccountingNumber value={op.suspense_debit} currencyCode={summary.currency_code} />
            </div>
            <div className="flex items-center justify-between rounded-lg bg-[var(--lf-surface-muted)] px-3 py-2">
              <span className="text-[var(--lf-ink-muted)]">Total Suspense Credit</span>
              <AccountingNumber value={op.suspense_credit} currencyCode={summary.currency_code} />
            </div>
            <div className="flex items-center justify-between rounded-lg border border-[var(--lf-border)] px-3 py-2 font-semibold">
              <span>Net Uncleared Balance</span>
              <AccountingNumber
                value={op.suspense_balance}
                currencyCode={summary.currency_code}
                colorize
              />
            </div>
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <FinancialDataGrid
            title="Recent Vouchers & Approval Queue"
            description="Latest recorded accounting vouchers requiring verification, posting, or review"
            data={op.recent_vouchers}
            columns={columns}
            searchPlaceholder="Search voucher number, type, or narration…"
            exportFilename={`recent-vouchers-${summary.financial_year_label}.csv`}
            pageSize={8}
            emptyMessage="No vouchers recorded in the selected financial year."
          />
        </div>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle>Period-Close Readiness</CardTitle>
            <p className="mt-0.5 text-xs text-[var(--lf-ink-muted)]">
              Live pre-close checklist for {summary.financial_year_label}
            </p>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {closeChecklist.map((item) => (
              <Link
                key={item.step}
                href={item.href}
                className="flex items-start gap-2.5 rounded-lg border border-[var(--lf-border)] p-2.5 text-xs transition-colors hover:bg-[var(--lf-surface-muted)]"
              >
                {item.done ? (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[var(--lf-positive)]" />
                ) : (
                  <Clock className="mt-0.5 h-4 w-4 shrink-0 text-[var(--lf-warning)]" />
                )}
                <div className="min-w-0 flex-1">
                  <div className="font-medium text-[var(--lf-ink)]">{item.step}</div>
                  <div className="mt-0.5 text-[11px] text-[var(--lf-ink-subtle)]">{item.detail}</div>
                </div>
              </Link>
            ))}
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
