"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, Check, CircleAlert, FileSpreadsheet, LockKeyhole, ReceiptText } from "lucide-react";
import type { FinancialYearSummary, YearEndReviewResponse } from "@ledgerforge/shared";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { ErrorState, LoadingBlock } from "@/components/ui/state-blocks";
import { apiClient, formatApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";

interface YearEndReviewProps {
  companyId: string;
  year: FinancialYearSummary;
  canClose: boolean;
  revision: number;
  onStatusChanged: () => Promise<void>;
  onView: (report: "balance-sheet" | "cash-flow" | "trial-balance") => void;
}

export function YearEndReview({
  companyId, year, canClose, revision, onStatusChanged, onView,
}: YearEndReviewProps) {
  const [review, setReview] = React.useState<YearEndReviewResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [reload, setReload] = React.useState(0);
  const [confirmation, setConfirmation] = React.useState<"lock" | "close" | null>(null);
  const [working, setWorking] = React.useState(false);
  const [actionError, setActionError] = React.useState<string | null>(null);
  const yearId = year.id;

  React.useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError(null);
    apiClient.getYearEndReview(companyId, yearId).then((result) => {
      if (!ignore) setReview(result);
    }).catch((err: unknown) => {
      if (!ignore) setError(formatApiError(err));
    }).finally(() => {
      if (!ignore) setLoading(false);
    });
    return () => { ignore = true; };
  }, [companyId, yearId, revision, reload]);

  const dismiss = React.useCallback(() => {
    if (!working) setConfirmation(null);
  }, [working]);

  async function confirm() {
    if (!review || !confirmation || working) return;
    setWorking(true);
    setActionError(null);
    try {
      if (confirmation === "close") {
        setReview(await apiClient.closeYearEnd(companyId, yearId));
      } else {
        const updated = await apiClient.updateFinancialYearStatus(companyId, yearId, "LOCKED");
        setReview({ ...review, status: updated.status });
      }
      setConfirmation(null);
      await onStatusChanged();
    } catch (err) {
      setActionError(formatApiError(err));
      setReload((value) => value + 1);
    } finally {
      setWorking(false);
    }
  }

  const checks = review ? [
    { title: "Trial Balance", detail: review.trial_balance_balanced ? "Debits equal credits" : "Review the debit and credit difference",
      ok: review.trial_balance_balanced, action: () => onView("trial-balance") },
    { title: "Balance Sheet", detail: review.balance_sheet_reconciled ? "Assets equal equity and liabilities" : "Review the statement difference",
      ok: review.balance_sheet_reconciled, action: () => onView("balance-sheet") },
    { title: "Cash Flow", detail: review.cash_flow_reconciled ? "Cash movement ties to the ledger" : "Review the cash reconciliation",
      ok: review.cash_flow_reconciled, action: () => onView("cash-flow") },
    { title: "Voucher posting", detail: review.unposted_vouchers ? `${review.unposted_vouchers} vouchers awaiting posting` : "All vouchers posted",
      ok: review.unposted_vouchers === 0, href: "/vouchers" },
    { title: "Bank reconciliation", detail: review.unreconciled_bank_lines
      ? `${review.unreconciled_bank_lines} statement lines to reconcile`
      : review.imported_bank_lines ? `${review.imported_bank_lines} statement lines reconciled` : "No statements imported for this year",
      ok: review.unreconciled_bank_lines === 0, info: review.imported_bank_lines === 0, href: "/banking/reconciliation" },
  ] : [];

  return (
    <>
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_17rem]">
        <section className="rounded-2xl border border-[var(--lf-border)] bg-[var(--lf-surface)] p-4 sm:p-6">
          <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-xl font-semibold tracking-tight">Year-end review</h2>
              <p className="mt-1 text-sm text-[var(--lf-ink-muted)]">
                All branches · {year.label} · {year.start_date} to {year.end_date}
              </p>
            </div>
            {!loading && !error && review && (
              <Badge variant={review.status === "CLOSED" || review.is_ready ? "success" : "warning"}>
                {review.status === "CLOSED" ? "Closed" : review.is_ready ? "Ledger checks clear" : "Review required"}
              </Badge>
            )}
          </div>
          {loading ? (
            <LoadingBlock label="Checking the full financial year…" />
          ) : error ? (
            <ErrorState message={error} onRetry={() => setReload((value) => value + 1)} />
          ) : (
            <ul className="divide-y divide-[var(--lf-border)]">
              {checks.map((check) => {
                const Icon = check.info ? ReceiptText : check.ok ? Check : CircleAlert;
                const actionClass = "shrink-0 rounded-md px-2 py-1 text-xs font-medium text-[var(--lf-accent)] hover:bg-[var(--lf-accent-soft)]";
                return (
                  <li key={check.title} className="flex items-center gap-3 py-3.5">
                    <span className={cn("grid h-9 w-9 shrink-0 place-items-center rounded-lg",
                      check.info ? "bg-[var(--lf-surface-muted)] text-[var(--lf-ink-muted)]"
                        : check.ok ? "bg-[var(--lf-positive-soft)] text-[var(--lf-positive)]"
                          : "bg-[var(--lf-warning-soft)] text-[var(--lf-warning)]",
                    )}>
                      <Icon aria-hidden className="h-4 w-4" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-semibold">{check.title}</div>
                      <div className="mt-0.5 text-xs text-[var(--lf-ink-muted)]">{check.detail}</div>
                    </div>
                    {check.href ? (
                      <Link href={check.href} aria-label={`Open ${check.title}`} className={actionClass}>Open</Link>
                    ) : (
                      <button type="button" aria-label={`Open ${check.title}`} className={actionClass} onClick={check.action}>Open</button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--lf-border)] pt-4">
            <Link href="/financial-years" className="text-sm font-medium text-[var(--lf-accent)] hover:underline">
              Manage financial years
            </Link>
            {canClose && review?.status !== "CLOSED" && (
              <Button
                type="button"
                disabled={working || loading || Boolean(error) || !review?.is_ready}
                onClick={() => {
                  setActionError(null);
                  setConfirmation(review?.status === "LOCKED" ? "close" : "lock");
                }}
              >
                <LockKeyhole aria-hidden className="h-4 w-4" />
                {review?.status === "LOCKED" ? "Close financial year" : "Lock financial year"}
              </Button>
            )}
          </div>
        </section>

        <aside className="space-y-3">
          <div className="rounded-2xl border border-[var(--lf-border)] bg-[var(--lf-surface)] p-4">
            <FileSpreadsheet aria-hidden className="h-5 w-5 text-[var(--lf-teal)]" />
            <h3 className="mt-2 text-sm font-semibold">Accounts pack</h3>
            <p className="mt-1 text-xs leading-relaxed text-[var(--lf-ink-muted)]">
              One workbook with final accounts, Trial Balance, direct Cash Flow and review results.
            </p>
            <a className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-[var(--lf-accent)] hover:underline"
              href={apiClient.reportExportUrl(companyId, "year-end", "xlsx", { financial_year_id: year.id })}>
              Download Excel <ArrowUpRight aria-hidden className="h-3.5 w-3.5" />
            </a>
          </div>
          <div className="rounded-2xl border border-[var(--lf-border)] bg-[var(--lf-surface)] p-4">
            <h3 className="mb-2 text-sm font-semibold">Statutory workpapers</h3>
            {[
              { label: "GST returns", href: "/gst/returns" },
              { label: "TDS / TCS returns", href: "/tds/challans-returns" },
              { label: "Payroll runs", href: "/payroll/runs" },
            ].map((item) => (
              <Link key={item.href} href={item.href}
                className="flex items-center justify-between rounded-lg px-2 py-2 text-sm text-[var(--lf-ink-muted)] hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)]">
                {item.label}<ArrowUpRight aria-hidden className="h-3.5 w-3.5" />
              </Link>
            ))}
          </div>
        </aside>
      </div>

      <Dialog open={confirmation !== null} onClose={dismiss}
        title={confirmation === "close" ? `Close ${year.label}?` : `Lock ${year.label}?`}
        description={confirmation === "close"
          ? "LedgerForge rechecks the accounts and records the close in the audit trail."
          : "Locking stops new postings for this financial year so you can finalize the accounts."}>
        <div className="space-y-4">
          {actionError && <Alert variant="error">{actionError}</Alert>}
          <div className="flex justify-end gap-2">
            <Button variant="outline" type="button" disabled={working} onClick={dismiss}>Cancel</Button>
            <Button type="button" variant={confirmation === "close" ? "danger" : "primary"}
              disabled={working || loading || Boolean(error) || !review?.is_ready}
              onClick={() => void confirm()}>
              {working ? "Saving…" : confirmation === "close" ? "Confirm close" : "Confirm lock"}
            </Button>
          </div>
        </div>
      </Dialog>
    </>
  );
}
