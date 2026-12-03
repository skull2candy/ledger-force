"use client";

import * as React from "react";
import Link from "next/link";
import { FileSpreadsheet, Plus, ReceiptText, Search } from "lucide-react";
import {
  formatDecimalDisplay,
  type VoucherPageResponse,
  type VoucherStatus,
  type VoucherType,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { AccountingNumber } from "@/components/ui/accounting-number";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

const VOUCHER_TYPES: VoucherType[] = [
  "JOURNAL",
  "CONTRA",
  "PAYMENT",
  "RECEIPT",
  "SALES",
  "PURCHASE",
  "DEBIT_NOTE",
  "CREDIT_NOTE",
];

const VOUCHER_STATUSES: VoucherStatus[] = [
  "DRAFT",
  "VALIDATED",
  "APPROVED",
  "POSTED",
  "REVERSED",
];

export default function VouchersPage() {
  const { context, hasPermission } = useSession();
  const [data, setData] = React.useState<VoucherPageResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [search, setSearch] = React.useState("");
  const [filterType, setFilterType] = React.useState("");
  const [filterStatus, setFilterStatus] = React.useState("");
  const [page, setPage] = React.useState(1);

  const company = context?.active_company ?? null;
  const activeFy = context?.active_financial_year ?? null;
  const canPost = hasPermission("voucher:post");

  React.useEffect(() => {
    if (!company) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    apiClient
      .listVouchers(company.id, {
        search: search.trim() || undefined,
        voucher_type: filterType ? (filterType as VoucherType) : undefined,
        status: filterStatus ? (filterStatus as VoucherStatus) : undefined,
        financial_year_id: activeFy?.id,
        page,
        page_size: 20,
      })
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiClientError ? err.message : "Failed to load vouchers.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [company, activeFy?.id, search, filterType, filterStatus, page]);

  if (!context) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Vouchers & Journal Register"
        description="Double-entry voucher workflow: Draft, Validated, Approved, Posted, and Reversed."
        actions={
          company ? (
            <>
              <Link href="/reports/trial-balance">
                <Button size="sm" variant="outline">
                  <FileSpreadsheet className="h-3.5 w-3.5" />
                  Trial Balance
                </Button>
              </Link>
              {canPost ? (
                <Link href="/vouchers/new">
                  <Button size="sm">
                    <Plus className="h-4 w-4" />
                    New Voucher
                  </Button>
                </Link>
              ) : null}
            </>
          ) : undefined
        }
      />

      {company && data ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardContent className="py-3.5">
              <div className="text-[11px] font-medium uppercase tracking-wide text-[var(--lf-ink-muted)]">
                Total Register Vouchers
              </div>
              <div className="mt-1 font-mono-tabular text-lg font-semibold">{data.total}</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="py-3.5">
              <div className="text-[11px] font-medium uppercase tracking-wide text-[var(--lf-ink-muted)]">
                Posted (This Page)
              </div>
              <div className="mt-1 font-mono-tabular text-lg font-semibold text-[var(--lf-positive)]">
                {data.items.filter((v) => v.status === "POSTED").length}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="py-3.5">
              <div className="text-[11px] font-medium uppercase tracking-wide text-[var(--lf-ink-muted)]">
                Awaiting Approval / Post
              </div>
              <div className="mt-1 font-mono-tabular text-lg font-semibold text-[var(--lf-warning)]">
                {data.items.filter((v) => v.status !== "POSTED" && v.status !== "REVERSED").length}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="py-3.5">
              <div className="text-[11px] font-medium uppercase tracking-wide text-[var(--lf-ink-muted)]">
                Page Debit Volume
              </div>
              <div className="mt-1 text-lg font-semibold">
                <AccountingNumber
                  value={data.items.reduce((acc, v) => acc + Number(v.total_debit), 0)}
                  currencyCode={company.base_currency}
                />
              </div>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {error ? <Alert variant="error">{error}</Alert> : null}

      {!company ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
            <ReceiptText className="h-8 w-8 text-[var(--lf-ink-subtle)]" />
            <p className="text-xs text-[var(--lf-ink-muted)]">
              Create or select an active company to enter vouchers and view the journal register.
            </p>
            <Link href="/companies">
              <Button size="sm">Go to Companies</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader className="space-y-3">
            <div>
              <CardTitle>
                Voucher Register · {company.code} ({activeFy?.label ?? "All FYs"})
              </CardTitle>
              <CardDescription>
                Posted vouchers are immutable; corrections use documented mirror reversals.
              </CardDescription>
            </div>
            <div className="grid gap-2 sm:grid-cols-4">
              <div className="relative sm:col-span-2">
                <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[var(--lf-ink-subtle)]" />
                <Input
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Search voucher #, reference, narration..."
                  className="h-8 pl-8 text-xs"
                />
              </div>
              <Select
                aria-label="Filter voucher type"
                value={filterType}
                onChange={(e) => {
                  setFilterType(e.target.value);
                  setPage(1);
                }}
                className="h-8 text-xs"
              >
                <option value="">All Types</option>
                {VOUCHER_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </Select>
              <Select
                aria-label="Filter voucher status"
                value={filterStatus}
                onChange={(e) => {
                  setFilterStatus(e.target.value);
                  setPage(1);
                }}
                className="h-8 text-xs"
              >
                <option value="">All Statuses</option>
                {VOUCHER_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </Select>
            </div>
          </CardHeader>

          <CardContent className="p-0">
            {loading ? (
              <div className="px-5 py-8 text-xs text-[var(--lf-ink-muted)]">
                Loading vouchers...
              </div>
            ) : !data || data.items.length === 0 ? (
              <div className="flex flex-col items-center gap-3 px-5 py-10 text-center text-xs text-[var(--lf-ink-muted)]">
                <p>No vouchers recorded yet.</p>
                {canPost ? (
                  <Link href="/vouchers/new">
                    <Button size="sm">
                      <Plus className="h-4 w-4" />
                      Create First Voucher
                    </Button>
                  </Link>
                ) : null}
              </div>
            ) : (
              <>
                <DataTable>
                  <TableHead>
                    <tr>
                      <Th>Voucher #</Th>
                      <Th>Date</Th>
                      <Th>Type</Th>
                      <Th>Narration / Ref</Th>
                      <Th className="text-right">Debit</Th>
                      <Th className="text-right">Credit</Th>
                      <Th>Status</Th>
                      <Th className="text-right">Action</Th>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {data.items.map((v) => (
                      <tr key={v.id} className="hover:bg-[var(--lf-surface-muted)]/50">
                        <Td className="font-mono-tabular font-semibold">
                          {v.voucher_number ?? "UNPOSTED"}
                        </Td>
                        <Td className="font-mono-tabular">{v.posting_date}</Td>
                        <Td>
                          <Badge variant="neutral">{v.voucher_type}</Badge>
                        </Td>
                        <Td className="max-w-xs truncate">
                          <div>{v.narration ?? "—"}</div>
                          {v.reference_number ? (
                            <div className="font-mono-tabular text-[11px] text-[var(--lf-ink-subtle)]">
                              Ref: {v.reference_number}
                            </div>
                          ) : null}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {v.currency_code} {formatDecimalDisplay(v.total_debit, v.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {v.currency_code} {formatDecimalDisplay(v.total_credit, v.currency_code)}
                        </Td>
                        <Td>
                          <Badge
                            variant={
                              v.status === "POSTED"
                                ? "success"
                                : v.status === "REVERSED"
                                  ? "danger"
                                  : "warning"
                            }
                          >
                            {v.status}
                          </Badge>
                        </Td>
                        <Td className="text-right">
                          <Link href={`/vouchers/${v.id}`}>
                            <Button size="sm" variant="outline">
                              {v.status === "POSTED" || v.status === "REVERSED" ? "Inspect" : "Open"}
                            </Button>
                          </Link>
                        </Td>
                      </tr>
                    ))}
                  </TableBody>
                </DataTable>

                <div className="flex items-center justify-between border-t border-[var(--lf-border)] px-4 py-2.5 text-xs text-[var(--lf-ink-muted)]">
                  <span>
                    Page {data.page} of {data.total_pages} ({data.total} total)
                  </span>
                  <div className="flex items-center gap-1.5">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                    >
                      Previous
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={page >= data.total_pages}
                      onClick={() => setPage((p) => p + 1)}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
