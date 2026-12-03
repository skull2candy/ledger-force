"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { BookOpen } from "lucide-react";
import {
  formatDecimalDisplay,
  type BranchSummary,
  type DayBookRow,
  type LedgerStatementResponse,
  type LedgerSummary,
  type VoucherType,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { ReportActionBar } from "@/components/reports/report-action-bar";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

type BookTab = "day" | "journal" | "gl" | "cash" | "bank";

function BooksContent() {
  const searchParams = useSearchParams();
  const initialTab = (searchParams.get("tab") as BookTab | null) ?? "day";
  const initialLedgerId = searchParams.get("ledgerId") ?? "";

  const { context } = useSession();
  const company = context?.active_company ?? null;
  const activeFy = context?.active_financial_year ?? null;

  const [tab, setTab] = React.useState<BookTab>(initialTab);
  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [branches, setBranches] = React.useState<BranchSummary[]>([]);
  const [selectedLedgerId, setSelectedLedgerId] = React.useState(initialLedgerId);
  const [fyId, setFyId] = React.useState("");
  const [fromDate, setFromDate] = React.useState("");
  const [toDate, setToDate] = React.useState("");
  const [branchId, setBranchId] = React.useState("");
  const [dayVoucherType, setDayVoucherType] = React.useState<string>("");
  const [sortOrder, setSortOrder] = React.useState<"asc" | "desc">("desc");

  const [dayRows, setDayRows] = React.useState<DayBookRow[]>([]);
  const [statement, setStatement] = React.useState<LedgerStatementResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (activeFy && !fyId) {
      setFyId(activeFy.id);
      setFromDate(activeFy.start_date);
      setToDate(activeFy.end_date);
    }
  }, [activeFy, fyId]);

  React.useEffect(() => {
    if (!company) return;
    Promise.all([
      apiClient.listLedgers(company.id, { page: 1, page_size: 100 }),
      apiClient.listBranches(company.id),
    ])
      .then(([lRes, bRes]) => {
        setLedgers(lRes.items);
        setBranches(bRes);
      })
      .catch(() => {});
  }, [company]);

  const candidateLedgers = React.useMemo(() => {
    if (tab === "cash") return ledgers.filter((l) => l.ledger_type === "CASH");
    if (tab === "bank") return ledgers.filter((l) => l.ledger_type === "BANK");
    return ledgers;
  }, [ledgers, tab]);

  React.useEffect(() => {
    if (tab === "gl" || tab === "cash" || tab === "bank") {
      if (
        candidateLedgers.length > 0 &&
        (!selectedLedgerId || !candidateLedgers.some((l) => l.id === selectedLedgerId))
      ) {
        setSelectedLedgerId(candidateLedgers[0].id);
      }
    }
  }, [tab, candidateLedgers, selectedLedgerId]);

  React.useEffect(() => {
    if (!company) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);

    if (tab === "day" || tab === "journal") {
      apiClient
        .getDayBook(company.id, {
          financialYearId: fyId || activeFy?.id,
          fromDate: fromDate || undefined,
          toDate: toDate || undefined,
          voucherType:
            tab === "journal"
              ? "JOURNAL"
              : dayVoucherType
                ? (dayVoucherType as VoucherType)
                : undefined,
          branchId: branchId || undefined,
          sortBy: "posting_date",
          sortOrder,
        })
        .then((rows) => {
          if (active) setDayRows(rows);
        })
        .catch((err) => {
          if (active) setError(err instanceof ApiClientError ? err.message : "Failed to load register.");
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else if (selectedLedgerId) {
      apiClient
        .getGeneralLedgerStatement(company.id, {
          ledgerId: selectedLedgerId,
          financialYearId: fyId || activeFy?.id,
          fromDate: fromDate || undefined,
          toDate: toDate || undefined,
          branchId: branchId || undefined,
        })
        .then((res) => {
          if (active) setStatement(res);
        })
        .catch((err) => {
          if (active) setError(err instanceof ApiClientError ? err.message : "Failed to load ledger book.");
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else {
      setStatement(null);
      setLoading(false);
    }

    return () => {
      active = false;
    };
  }, [
    company,
    activeFy?.id,
    tab,
    fyId,
    fromDate,
    toDate,
    branchId,
    dayVoucherType,
    sortOrder,
    selectedLedgerId,
  ]);

  if (!context) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Books & Registers"
        description="Day Book, Journal Register, General Ledger, Cash Book, and Bank Book with voucher drill-down."
        actions={
          company ? (
            <ReportActionBar
              companyId={company.id}
              reportSlug={tab === "day" || tab === "journal" ? "day-book" : "general-ledger"}
              exportParams={{
                financial_year_id: fyId || activeFy?.id,
                from_date: fromDate || undefined,
                to_date: toDate || undefined,
                branch_id: branchId || undefined,
                ledger_id:
                  tab === "gl" || tab === "cash" || tab === "bank"
                    ? selectedLedgerId || undefined
                    : undefined,
              }}
            />
          ) : undefined
        }
      />

      <div className="no-print flex flex-wrap gap-1.5">
        {(
          [
            ["day", "Day Book"],
            ["journal", "Journal Register"],
            ["gl", "General Ledger"],
            ["cash", "Cash Book"],
            ["bank", "Bank Book"],
          ] as const
        ).map(([id, label]) => (
          <Button
            key={id}
            size="sm"
            variant={tab === id ? "primary" : "outline"}
            onClick={() => setTab(id)}
          >
            {label}
          </Button>
        ))}
      </div>

      {error ? <Alert variant="error">{error}</Alert> : null}

      {!company ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
            <BookOpen className="h-8 w-8 text-[var(--lf-ink-subtle)]" />
            <p className="text-xs text-[var(--lf-ink-muted)]">
              Create or select an active company to view books and registers.
            </p>
            <Link href="/companies">
              <Button size="sm">Go to Companies</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader className="no-print">
            <div className="grid gap-2.5 sm:grid-cols-6">
              <div>
                <Label htmlFor="bk-fy">Financial Year</Label>
                <Select
                  id="bk-fy"
                  value={fyId}
                  onChange={(e) => {
                    const next = context.financial_years.find((f) => f.id === e.target.value);
                    setFyId(e.target.value);
                    if (next) {
                      setFromDate(next.start_date);
                      setToDate(next.end_date);
                    }
                  }}
                  className="mt-1 h-8 text-xs"
                >
                  {context.financial_years.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.label}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="bk-from">From Date</Label>
                <Input
                  id="bk-from"
                  type="date"
                  value={fromDate}
                  onChange={(e) => setFromDate(e.target.value)}
                  className="mt-1 h-8 font-mono-tabular text-xs"
                />
              </div>
              <div>
                <Label htmlFor="bk-to">To Date</Label>
                <Input
                  id="bk-to"
                  type="date"
                  value={toDate}
                  onChange={(e) => setToDate(e.target.value)}
                  className="mt-1 h-8 font-mono-tabular text-xs"
                />
              </div>
              <div>
                <Label htmlFor="bk-branch">Branch</Label>
                <Select
                  id="bk-branch"
                  value={branchId}
                  onChange={(e) => setBranchId(e.target.value)}
                  className="mt-1 h-8 text-xs"
                >
                  <option value="">All Branches</option>
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.code} — {b.name}
                    </option>
                  ))}
                </Select>
              </div>

              {tab === "day" || tab === "journal" ? (
                <>
                  <div>
                    <Label htmlFor="bk-vtype">Voucher Type</Label>
                    <Select
                      id="bk-vtype"
                      disabled={tab === "journal"}
                      value={tab === "journal" ? "JOURNAL" : dayVoucherType}
                      onChange={(e) => setDayVoucherType(e.target.value)}
                      className="mt-1 h-8 text-xs"
                    >
                      <option value="">All Types</option>
                      {["JOURNAL", "CONTRA", "PAYMENT", "RECEIPT", "SALES", "PURCHASE", "DEBIT_NOTE", "CREDIT_NOTE"].map(
                        (t) => (
                          <option key={t} value={t}>
                            {t}
                          </option>
                        )
                      )}
                    </Select>
                  </div>
                  <div>
                    <Label htmlFor="bk-sort">Date Sort</Label>
                    <Select
                      id="bk-sort"
                      value={sortOrder}
                      onChange={(e) => setSortOrder(e.target.value as "asc" | "desc")}
                      className="mt-1 h-8 text-xs"
                    >
                      <option value="desc">Newest First</option>
                      <option value="asc">Chronological (Oldest First)</option>
                    </Select>
                  </div>
                </>
              ) : (
                <div className="sm:col-span-2">
                  <Label htmlFor="bk-ledger">Account Ledger</Label>
                  <Select
                    id="bk-ledger"
                    value={selectedLedgerId}
                    onChange={(e) => setSelectedLedgerId(e.target.value)}
                    className="mt-1 h-8 text-xs"
                  >
                    {candidateLedgers.length === 0 ? (
                      <option value="">No matching ledgers</option>
                    ) : (
                      candidateLedgers.map((l) => (
                        <option key={l.id} value={l.id}>
                          {l.code} — {l.name}
                        </option>
                      ))
                    )}
                  </Select>
                </div>
              )}
            </div>
          </CardHeader>

          <CardContent className="p-0">
            {loading ? (
              <div className="px-5 py-8 text-xs text-[var(--lf-ink-muted)]">Loading...</div>
            ) : tab === "day" || tab === "journal" ? (
              dayRows.length === 0 ? (
                <div className="px-5 py-8 text-xs text-[var(--lf-ink-muted)]">
                  No posted vouchers found in the selected period.
                </div>
              ) : (
                <DataTable>
                  <TableHead>
                    <tr>
                      <Th>Date</Th>
                      <Th>Voucher # (Drill-down)</Th>
                      <Th>Type</Th>
                      <Th>Branch</Th>
                      <Th>Narration / Ref</Th>
                      <Th className="text-right">Debit</Th>
                      <Th className="text-right">Credit</Th>
                      <Th>Status</Th>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {dayRows.map((row) => (
                      <tr key={row.voucher_id} className="hover:bg-[var(--lf-surface-muted)]/50">
                        <Td className="font-mono-tabular">{row.posting_date}</Td>
                        <Td className="font-mono-tabular font-semibold">
                          <Link
                            href={`/vouchers/${row.voucher_id}`}
                            className="text-[var(--lf-accent)] hover:underline"
                          >
                            {row.voucher_number ?? row.voucher_id.slice(0, 8)}
                          </Link>
                        </Td>
                        <Td>
                          <Badge variant="neutral">{row.voucher_type}</Badge>
                        </Td>
                        <Td className="text-[var(--lf-ink-muted)]">{row.branch_name ?? "—"}</Td>
                        <Td className="max-w-xs truncate">{row.narration ?? row.reference_number ?? "—"}</Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(row.total_debit, row.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(row.total_credit, row.currency_code)}
                        </Td>
                        <Td>
                          <Badge variant={row.status === "POSTED" ? "success" : "danger"}>
                            {row.status}
                          </Badge>
                        </Td>
                      </tr>
                    ))}
                  </TableBody>
                </DataTable>
              )
            ) : !statement ? (
              <div className="px-5 py-8 text-xs text-[var(--lf-ink-muted)]">
                Select a ledger to view its statement.
              </div>
            ) : (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/50 px-4 py-2.5 text-xs">
                  <div>
                    <span className="font-mono-tabular font-semibold">{statement.ledger_code}</span>{" "}
                    — <span className="font-medium">{statement.ledger_name}</span>
                  </div>
                  <div className="flex items-center gap-4 font-mono-tabular">
                    <span>
                      Opening:{" "}
                      <strong>
                        {statement.currency_code}{" "}
                        {formatDecimalDisplay(statement.opening_balance, statement.currency_code)}{" "}
                        {statement.opening_direction === "DEBIT" ? "Dr" : "Cr"}
                      </strong>
                    </span>
                    <span>
                      Closing:{" "}
                      <strong>
                        {statement.currency_code}{" "}
                        {formatDecimalDisplay(statement.closing_balance, statement.currency_code)}{" "}
                        {statement.closing_direction === "DEBIT" ? "Dr" : "Cr"}
                      </strong>
                    </span>
                  </div>
                </div>
                <DataTable>
                  <TableHead>
                    <tr>
                      <Th>Date</Th>
                      <Th>Voucher #</Th>
                      <Th>Type</Th>
                      <Th>Particulars</Th>
                      <Th className="text-right">Debit</Th>
                      <Th className="text-right">Credit</Th>
                      <Th className="text-right">Running Balance</Th>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {statement.entries.map((entry) => (
                      <tr key={entry.journal_entry_id} className="hover:bg-[var(--lf-surface-muted)]/50">
                        <Td className="font-mono-tabular">{entry.entry_date}</Td>
                        <Td className="font-mono-tabular font-semibold">
                          <Link
                            href={`/vouchers/${entry.voucher_id}`}
                            className="text-[var(--lf-accent)] hover:underline"
                          >
                            {entry.voucher_number}
                          </Link>
                        </Td>
                        <Td>
                          <Badge variant="neutral">{entry.voucher_type}</Badge>
                        </Td>
                        <Td>
                          <div>{entry.particulars}</div>
                          {entry.narration ? (
                            <div className="text-[11px] text-[var(--lf-ink-subtle)]">
                              {entry.narration}
                            </div>
                          ) : null}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {Number(entry.debit_amount) > 0
                            ? formatDecimalDisplay(entry.debit_amount, statement.currency_code)
                            : "—"}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {Number(entry.credit_amount) > 0
                            ? formatDecimalDisplay(entry.credit_amount, statement.currency_code)
                            : "—"}
                        </Td>
                        <Td className="text-right font-mono-tabular font-semibold">
                          {formatDecimalDisplay(entry.running_balance, statement.currency_code)}{" "}
                          <span className="text-[10px]">
                            {entry.running_direction === "DEBIT" ? "Dr" : "Cr"}
                          </span>
                        </Td>
                      </tr>
                    ))}
                  </TableBody>
                </DataTable>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

export default function BooksPage() {
  return (
    <React.Suspense
      fallback={
        <div className="py-10 text-center text-xs text-[var(--lf-ink-muted)]">
          Loading books...
        </div>
      }
    >
      <BooksContent />
    </React.Suspense>
  );
}
