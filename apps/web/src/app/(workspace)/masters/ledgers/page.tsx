"use client";

import * as React from "react";
import Link from "next/link";
import {
  ArrowRightLeft,
  BookOpen,
  Download,
  Edit3,
  Plus,
  Search,
  Upload,
} from "lucide-react";
import {
  formatDecimalDisplay,
  type AccountClassification,
  type AccountGroup,
  type BalanceDirection,
  type LedgerImportResponse,
  type LedgerPageResponse,
  type LedgerStatus,
  type LedgerSummary,
  type LedgerType,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

const LEDGER_TYPES: LedgerType[] = [
  "GENERAL",
  "CASH",
  "BANK",
  "DEBTOR",
  "CREDITOR",
  "TAX",
  "EXPENSE",
  "INCOME",
  "ASSET",
  "LIABILITY",
  "EQUITY",
];

const ALLOWED_TYPES_BY_CLASS: Record<AccountClassification, LedgerType[]> = {
  ASSET: ["GENERAL", "CASH", "BANK", "DEBTOR", "ASSET", "TAX"],
  LIABILITY: ["GENERAL", "CREDITOR", "LIABILITY", "TAX"],
  EQUITY: ["GENERAL", "EQUITY"],
  INCOME: ["GENERAL", "INCOME"],
  EXPENSE: ["GENERAL", "EXPENSE"],
};

const SAMPLE_IMPORT_CSV = `code,name,account_group_code,ledger_type,opening_amount,opening_direction
CASH_MAIN,Main Petty Cash,CASH,CASH,25000.00,DEBIT
HDFC_CUR,HDFC Current Account,BANK,BANK,150000.00,DEBIT
CAP_OWN,Owner Capital,CAPITAL,EQUITY,175000.00,CREDIT`;

export default function LedgersPage() {
  const { context, hasPermission } = useSession();
  const searchInputRef = React.useRef<HTMLInputElement>(null);

  const [groups, setGroups] = React.useState<AccountGroup[]>([]);
  const [pageData, setPageData] = React.useState<LedgerPageResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [successMsg, setSuccessMsg] = React.useState<string | null>(null);

  // Filters, sorting, pagination
  const [search, setSearch] = React.useState("");
  const [filterClass, setFilterClass] = React.useState<string>("");
  const [filterType, setFilterType] = React.useState<string>("");
  const [filterStatus, setFilterStatus] = React.useState<string>("");
  const [sortBy, setSortBy] = React.useState("code");
  const [sortOrder, setSortOrder] = React.useState<"asc" | "desc">("asc");
  const [page, setPage] = React.useState(1);

  // Create / Edit modal state
  const [formOpen, setFormOpen] = React.useState(false);
  const [editingLedger, setEditingLedger] = React.useState<LedgerSummary | null>(null);
  const [formError, setFormError] = React.useState<string | null>(null);
  const [submitting, setSubmitting] = React.useState(false);

  const [groupId, setGroupId] = React.useState("");
  const [code, setCode] = React.useState("");
  const [name, setName] = React.useState("");
  const [ledgerType, setLedgerType] = React.useState<LedgerType>("GENERAL");
  const [allowCostCentre, setAllowCostCentre] = React.useState(false);
  const [billByBill, setBillByBill] = React.useState(false);
  const [creditLimit, setCreditLimit] = React.useState("");
  const [creditDays, setCreditDays] = React.useState("");
  const [gstin, setGstin] = React.useState("");
  const [pan, setPan] = React.useState("");
  const [bankAcc, setBankAcc] = React.useState("");
  const [bankIfsc, setBankIfsc] = React.useState("");
  const [bankName, setBankName] = React.useState("");
  const [taxCategory, setTaxCategory] = React.useState("");
  const [taxRate, setTaxRate] = React.useState("");
  const [obAmount, setObAmount] = React.useState("0.00");
  const [obDirection, setObDirection] = React.useState<BalanceDirection>("DEBIT");

  // Import modal state
  const [importOpen, setImportOpen] = React.useState(false);
  const [csvContent, setCsvContent] = React.useState(SAMPLE_IMPORT_CSV);
  const [importResult, setImportResult] = React.useState<LedgerImportResponse | null>(null);
  const [importError, setImportError] = React.useState<string | null>(null);

  // Migration modal state
  const [migrateOpen, setMigrateOpen] = React.useState(false);
  const [sourceFyId, setSourceFyId] = React.useState("");
  const [targetFyId, setTargetFyId] = React.useState("");
  const [overwriteExisting, setOverwriteExisting] = React.useState(false);
  const [migrateError, setMigrateError] = React.useState<string | null>(null);

  const company = context?.active_company ?? null;
  const activeFy = context?.active_financial_year ?? null;
  const canWrite = hasPermission("ledger:write");

  const loadData = React.useCallback(async () => {
    if (!company) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [groupList, ledgersRes] = await Promise.all([
        apiClient.listAccountGroups(company.id, { include_inactive: false }),
        apiClient.listLedgers(company.id, {
          search: search.trim() || undefined,
          classification: filterClass ? (filterClass as AccountClassification) : undefined,
          ledger_type: filterType ? (filterType as LedgerType) : undefined,
          status: filterStatus ? (filterStatus as LedgerStatus) : undefined,
          financial_year_id: activeFy?.id,
          sort_by: sortBy,
          sort_order: sortOrder,
          page,
          page_size: 20,
        }),
      ]);
      setGroups(groupList);
      setPageData(ledgersRes);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load ledgers.");
    } finally {
      setLoading(false);
    }
  }, [
    company,
    activeFy?.id,
    search,
    filterClass,
    filterType,
    filterStatus,
    sortBy,
    sortOrder,
    page,
  ]);

  React.useEffect(() => {
    void loadData();
  }, [loadData]);

  const openCreateModal = React.useCallback(() => {
    setEditingLedger(null);
    setFormError(null);
    const defaultGroup = groups.find((g) => g.code === "IND_EXP") ?? groups[0];
    setGroupId(defaultGroup?.id ?? "");
    setCode("");
    setName("");
    setLedgerType("GENERAL");
    setAllowCostCentre(false);
    setBillByBill(false);
    setCreditLimit("");
    setCreditDays("");
    setGstin("");
    setPan("");
    setBankAcc("");
    setBankIfsc("");
    setBankName("");
    setTaxCategory("");
    setTaxRate("");
    setObAmount("0.00");
    setObDirection(defaultGroup?.nature ?? "DEBIT");
    setFormOpen(true);
  }, [groups]);

  const openEditModal = (ledger: LedgerSummary) => {
    setEditingLedger(ledger);
    setFormError(null);
    setGroupId(ledger.account_group_id);
    setCode(ledger.code);
    setName(ledger.name);
    setLedgerType(ledger.ledger_type);
    setAllowCostCentre(ledger.allow_cost_centre);
    setBillByBill(ledger.maintain_bill_by_bill);
    setCreditLimit(ledger.credit_limit ?? "");
    setCreditDays(ledger.credit_days !== null ? String(ledger.credit_days) : "");
    setGstin(ledger.tax_registration_id ?? "");
    setPan(ledger.pan ?? "");
    setBankAcc(ledger.bank_account_number ?? "");
    setBankIfsc(ledger.bank_ifsc ?? "");
    setBankName(ledger.bank_name ?? "");
    setTaxCategory(ledger.tax_category ?? "");
    setTaxRate(ledger.tax_rate ?? "");
    setObAmount(ledger.opening_balance?.amount ?? "0.00");
    setObDirection(
      ledger.opening_balance?.direction ??
        (groups.find((g) => g.id === ledger.account_group_id)?.nature ?? "DEBIT")
    );
    setFormOpen(true);
  };

  React.useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && e.key.toLowerCase() === "n" && canWrite && company) {
        e.preventDefault();
        openCreateModal();
      } else if (
        e.key === "/" &&
        !formOpen &&
        !importOpen &&
        !migrateOpen &&
        document.activeElement?.tagName !== "INPUT" &&
        document.activeElement?.tagName !== "TEXTAREA"
      ) {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [canWrite, company, formOpen, importOpen, migrateOpen, openCreateModal]);

  if (!context) return null;

  const selectedGroup = groups.find((g) => g.id === groupId);
  const allowedLedgerTypes = selectedGroup
    ? ALLOWED_TYPES_BY_CLASS[selectedGroup.classification]
    : LEDGER_TYPES;

  const handleSaveLedger = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!company) return;
    setFormError(null);

    const parsedOb = obAmount.trim() || "0";
    if (!/^\d+(\.\d{1,4})?$/.test(parsedOb)) {
      setFormError("Opening balance must be a non-negative decimal with up to 4 decimal places.");
      return;
    }

    const openingBalancePayload =
      activeFy && (Number(parsedOb) > 0 || editingLedger?.opening_balance)
        ? {
            financial_year_id: activeFy.id,
            amount: parsedOb,
            direction: obDirection,
          }
        : null;

    setSubmitting(true);
    try {
      if (editingLedger) {
        await apiClient.updateLedger(company.id, editingLedger.id, {
          account_group_id: groupId,
          name,
          ledger_type: ledgerType,
          allow_cost_centre: allowCostCentre,
          maintain_bill_by_bill: billByBill,
          credit_limit: creditLimit.trim() || null,
          credit_days: creditDays.trim() ? Number(creditDays) : null,
          tax_registration_id: gstin.trim() || null,
          pan: pan.trim() || null,
          bank_account_number: bankAcc.trim() || null,
          bank_ifsc: bankIfsc.trim() || null,
          bank_name: bankName.trim() || null,
          tax_category: taxCategory.trim() || null,
          tax_rate: taxRate.trim() || null,
          opening_balance: openingBalancePayload,
        });
        setSuccessMsg(`Updated ledger ${editingLedger.code}.`);
      } else {
        await apiClient.createLedger(company.id, {
          account_group_id: groupId,
          code,
          name,
          ledger_type: ledgerType,
          currency_code: company.base_currency,
          allow_cost_centre: allowCostCentre,
          maintain_bill_by_bill: billByBill,
          credit_limit: creditLimit.trim() || null,
          credit_days: creditDays.trim() ? Number(creditDays) : null,
          tax_registration_id: gstin.trim() || null,
          pan: pan.trim() || null,
          bank_account_number: bankAcc.trim() || null,
          bank_ifsc: bankIfsc.trim() || null,
          bank_name: bankName.trim() || null,
          tax_category: taxCategory.trim() || null,
          tax_rate: taxRate.trim() || null,
          opening_balance: openingBalancePayload,
        });
        setSuccessMsg(`Created ledger ${code}.`);
      }
      setFormOpen(false);
      await loadData();
    } catch (err) {
      setFormError(err instanceof ApiClientError ? err.message : "Failed to save ledger.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleStatusTransition = async (ledger: LedgerSummary, status: LedgerStatus) => {
    if (!company) return;
    setError(null);
    try {
      await apiClient.updateLedgerStatus(company.id, ledger.id, status);
      setSuccessMsg(`Ledger ${ledger.code} marked ${status}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to update ledger status.");
    }
  };

  const handleDryRunImport = async () => {
    if (!company) return;
    setImportError(null);
    try {
      const res = await apiClient.importLedgers(company.id, {
        dry_run: true,
        financial_year_id: activeFy?.id,
        csv_content: csvContent,
      });
      setImportResult(res);
    } catch (err) {
      setImportError(err instanceof ApiClientError ? err.message : "Import validation failed.");
    }
  };

  const handleCommitImport = async () => {
    if (!company) return;
    setImportError(null);
    try {
      const res = await apiClient.importLedgers(company.id, {
        dry_run: false,
        financial_year_id: activeFy?.id,
        csv_content: csvContent,
      });
      setImportResult(res);
      setSuccessMsg(`Imported ${res.imported_count} ledger(s) atomically.`);
      setImportOpen(false);
      await loadData();
    } catch (err) {
      setImportError(err instanceof ApiClientError ? err.message : "Import failed.");
    }
  };

  const handleMigrateOpeningBalances = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!company || !sourceFyId || !targetFyId) return;
    setMigrateError(null);
    try {
      const res = await apiClient.migrateOpeningBalances(company.id, targetFyId, {
        source_financial_year_id: sourceFyId,
        overwrite_existing: overwriteExisting,
      });
      setMigrateOpen(false);
      setSuccessMsg(
        `Migrated ${res.migrated_count} opening balance(s) (${res.skipped_count} skipped).`
      );
      await loadData();
    } catch (err) {
      setMigrateError(
        err instanceof ApiClientError ? err.message : "Opening balance migration failed."
      );
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Ledgers & Opening Balances"
        description="Manage cash, bank, party, tax, and expense ledgers with financial-year opening balances and statement drill-down."
        actions={
          company ? (
            <>
              <a
                href={apiClient.exportLedgersCsvUrl(company.id, activeFy?.id)}
                className="inline-flex h-8 items-center gap-1.5 rounded-md border border-[var(--lf-border-strong)] bg-[var(--lf-surface)] px-2.5 text-xs font-medium text-[var(--lf-ink)] hover:bg-[var(--lf-surface-muted)]"
              >
                <Download className="h-3.5 w-3.5" />
                Export CSV
              </a>
              {canWrite ? (
                <>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setImportResult(null);
                      setImportError(null);
                      setImportOpen(true);
                    }}
                  >
                    <Upload className="h-3.5 w-3.5" />
                    Import CSV
                  </Button>
                  {context.financial_years.length >= 2 ? (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setSourceFyId(context.financial_years[1]?.id ?? "");
                        setTargetFyId(context.financial_years[0]?.id ?? "");
                        setMigrateError(null);
                        setMigrateOpen(true);
                      }}
                    >
                      <ArrowRightLeft className="h-3.5 w-3.5" />
                      Migrate FY Balances
                    </Button>
                  ) : null}
                  <Button size="sm" onClick={openCreateModal}>
                    <Plus className="h-4 w-4" />
                    New Ledger (Alt+N)
                  </Button>
                </>
              ) : null}
            </>
          ) : undefined
        }
      />

      {error ? <Alert variant="error">{error}</Alert> : null}
      {successMsg ? <Alert variant="success">{successMsg}</Alert> : null}

      {!company ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
            <BookOpen className="h-8 w-8 text-[var(--lf-ink-subtle)]" />
            <p className="text-xs text-[var(--lf-ink-muted)]">
              Create or select an active company to manage its Chart of Accounts and ledgers.
            </p>
            <Link href="/companies">
              <Button size="sm">Go to Companies</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <>
          {pageData ? (
            <div className="grid gap-3 sm:grid-cols-4">
              <Card>
                <CardContent className="py-3.5">
                  <div className="text-[11px] text-[var(--lf-ink-muted)]">Total Ledgers</div>
                  <div className="mt-1 font-mono-tabular text-base font-semibold">
                    {pageData.total}
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="py-3.5">
                  <div className="text-[11px] text-[var(--lf-ink-muted)]">
                    Opening Debit ({activeFy?.label ?? "No FY"})
                  </div>
                  <div className="mt-1 font-mono-tabular text-base font-semibold">
                    {company.base_currency}{" "}
                    {formatDecimalDisplay(pageData.summary.total_debit, company.base_currency)}
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="py-3.5">
                  <div className="text-[11px] text-[var(--lf-ink-muted)]">
                    Opening Credit ({activeFy?.label ?? "No FY"})
                  </div>
                  <div className="mt-1 font-mono-tabular text-base font-semibold">
                    {company.base_currency}{" "}
                    {formatDecimalDisplay(pageData.summary.total_credit, company.base_currency)}
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="py-3.5">
                  <div className="text-[11px] text-[var(--lf-ink-muted)]">
                    Opening Tie-Out
                  </div>
                  <div className="mt-1 flex items-center justify-between gap-2">
                    <span className="font-mono-tabular text-sm font-semibold">
                      {formatDecimalDisplay(pageData.summary.difference, company.base_currency)}
                    </span>
                    <Badge variant={pageData.summary.is_balanced ? "success" : "warning"}>
                      {pageData.summary.is_balanced ? "BALANCED" : "DIFFERENCE"}
                    </Badge>
                  </div>
                </CardContent>
              </Card>
            </div>
          ) : null}

          <Card>
            <CardHeader className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle>Ledger Directory</CardTitle>
                  <CardDescription>
                    Press <kbd className="rounded border px-1 font-mono-tabular">/</kbd> to search by code, name, or GSTIN.
                  </CardDescription>
                </div>
              </div>

              <div className="grid gap-2 sm:grid-cols-6">
                <div className="relative sm:col-span-2">
                  <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[var(--lf-ink-subtle)]" />
                  <Input
                    ref={searchInputRef}
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value);
                      setPage(1);
                    }}
                    placeholder="Search code, name, GSTIN..."
                    className="h-8 pl-8 text-xs"
                  />
                </div>
                <Select
                  aria-label="Filter classification"
                  value={filterClass}
                  onChange={(e) => {
                    setFilterClass(e.target.value);
                    setPage(1);
                  }}
                  className="h-8 text-xs"
                >
                  <option value="">All Classifications</option>
                  <option value="ASSET">ASSET</option>
                  <option value="LIABILITY">LIABILITY</option>
                  <option value="EQUITY">EQUITY</option>
                  <option value="INCOME">INCOME</option>
                  <option value="EXPENSE">EXPENSE</option>
                </Select>
                <Select
                  aria-label="Filter ledger type"
                  value={filterType}
                  onChange={(e) => {
                    setFilterType(e.target.value);
                    setPage(1);
                  }}
                  className="h-8 text-xs"
                >
                  <option value="">All Types</option>
                  {LEDGER_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </Select>
                <Select
                  aria-label="Filter status"
                  value={filterStatus}
                  onChange={(e) => {
                    setFilterStatus(e.target.value);
                    setPage(1);
                  }}
                  className="h-8 text-xs"
                >
                  <option value="">All Statuses</option>
                  <option value="ACTIVE">ACTIVE</option>
                  <option value="INACTIVE">INACTIVE</option>
                  <option value="ARCHIVED">ARCHIVED</option>
                </Select>
                <Select
                  aria-label="Sort ledgers"
                  value={`${sortBy}:${sortOrder}`}
                  onChange={(e) => {
                    const [col, dir] = e.target.value.split(":");
                    setSortBy(col);
                    setSortOrder(dir as "asc" | "desc");
                    setPage(1);
                  }}
                  className="h-8 text-xs"
                >
                  <option value="code:asc">Code (A → Z)</option>
                  <option value="code:desc">Code (Z → A)</option>
                  <option value="name:asc">Name (A → Z)</option>
                  <option value="name:desc">Name (Z → A)</option>
                  <option value="created_at:desc">Newest First</option>
                </Select>
              </div>
            </CardHeader>

            <CardContent className="p-0">
              {loading ? (
                <div className="px-5 py-8 text-xs text-[var(--lf-ink-muted)]">
                  Loading ledgers...
                </div>
              ) : !pageData || pageData.items.length === 0 ? (
                <div className="flex flex-col items-center gap-3 px-5 py-10 text-center text-xs text-[var(--lf-ink-muted)]">
                  <p>No ledgers match the current filters.</p>
                  {canWrite ? (
                    <Button size="sm" onClick={openCreateModal}>
                      <Plus className="h-4 w-4" />
                      Create First Ledger
                    </Button>
                  ) : null}
                </div>
              ) : (
                <>
                  <DataTable>
                    <TableHead>
                      <tr>
                        <Th>Code</Th>
                        <Th>Ledger Name</Th>
                        <Th>Account Group</Th>
                        <Th>Type</Th>
                        <Th className="text-right">Opening Balance</Th>
                        <Th>Status</Th>
                        <Th className="text-right">Actions</Th>
                      </tr>
                    </TableHead>
                    <TableBody>
                      {pageData.items.map((ledger) => (
                        <tr key={ledger.id} className="hover:bg-[var(--lf-surface-muted)]/50">
                          <Td className="font-mono-tabular font-semibold">{ledger.code}</Td>
                          <Td>
                            <Link
                              href={`/masters/ledgers/${ledger.id}`}
                              className="font-medium text-[var(--lf-accent)] hover:underline"
                            >
                              {ledger.name}
                            </Link>
                            {ledger.tax_registration_id ? (
                              <div className="font-mono-tabular text-[11px] text-[var(--lf-ink-subtle)]">
                                GSTIN: {ledger.tax_registration_id}
                              </div>
                            ) : null}
                          </Td>
                          <Td>
                            <div className="text-xs">{ledger.account_group_name}</div>
                            <div className="font-mono-tabular text-[10px] text-[var(--lf-ink-subtle)]">
                              {ledger.classification}
                            </div>
                          </Td>
                          <Td>
                            <Badge variant="neutral">{ledger.ledger_type}</Badge>
                          </Td>
                          <Td className="text-right font-mono-tabular">
                            {ledger.opening_balance ? (
                              <span>
                                {formatDecimalDisplay(
                                  ledger.opening_balance.amount,
                                  ledger.currency_code
                                )}{" "}
                                <span className="text-[10px] font-semibold text-[var(--lf-ink-muted)]">
                                  {ledger.opening_balance.direction === "DEBIT" ? "Dr" : "Cr"}
                                </span>
                              </span>
                            ) : (
                              <span className="text-[var(--lf-ink-subtle)]">0.00</span>
                            )}
                          </Td>
                          <Td>
                            <Badge
                              variant={
                                ledger.status === "ACTIVE"
                                  ? "success"
                                  : ledger.status === "INACTIVE"
                                    ? "warning"
                                    : "danger"
                              }
                            >
                              {ledger.status}
                            </Badge>
                          </Td>
                          <Td className="text-right">
                            {canWrite ? (
                              <div className="inline-flex items-center gap-1.5">
                                {ledger.status !== "ARCHIVED" ? (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => openEditModal(ledger)}
                                  >
                                    <Edit3 className="h-3 w-3" />
                                    Edit
                                  </Button>
                                ) : null}
                                {ledger.status === "ACTIVE" ? (
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    onClick={() =>
                                      void handleStatusTransition(ledger, "INACTIVE")
                                    }
                                  >
                                    Deactivate
                                  </Button>
                                ) : (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() =>
                                      void handleStatusTransition(ledger, "ACTIVE")
                                    }
                                  >
                                    Activate
                                  </Button>
                                )}
                              </div>
                            ) : null}
                          </Td>
                        </tr>
                      ))}
                    </TableBody>
                  </DataTable>

                  <div className="flex items-center justify-between border-t border-[var(--lf-border)] px-4 py-2.5 text-xs text-[var(--lf-ink-muted)]">
                    <span>
                      Page {pageData.page} of {pageData.total_pages} ({pageData.total} total)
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
                        disabled={page >= pageData.total_pages}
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
        </>
      )}

      {/* Create / Edit Ledger Dialog */}
      <Dialog
        open={formOpen}
        onClose={() => setFormOpen(false)}
        title={editingLedger ? `Edit Ledger · ${editingLedger.code}` : "Create Ledger Master"}
        description="Configure account group classification, type attributes, and opening balance."
        className="max-w-2xl"
      >
        <form onSubmit={handleSaveLedger} className="space-y-3.5">
          {formError ? <Alert variant="error">{formError}</Alert> : null}

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1">
              <Label htmlFor="led-code">Ledger Code *</Label>
              <Input
                id="led-code"
                required
                disabled={Boolean(editingLedger)}
                pattern="^[A-Za-z0-9_-]+$"
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
                placeholder="HDFC_01"
                className="font-mono-tabular uppercase"
              />
            </div>
            <div className="space-y-1 sm:col-span-2">
              <Label htmlFor="led-name">Ledger Name *</Label>
              <Input
                id="led-name"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="HDFC Current Account"
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor="led-group">Account Group *</Label>
              <Select
                id="led-group"
                value={groupId}
                onChange={(e) => {
                  const nextId = e.target.value;
                  setGroupId(nextId);
                  const nextGrp = groups.find((g) => g.id === nextId);
                  if (nextGrp) {
                    setObDirection(nextGrp.nature);
                    const allowed = ALLOWED_TYPES_BY_CLASS[nextGrp.classification];
                    if (!allowed.includes(ledgerType)) {
                      setLedgerType(allowed[0]);
                    }
                  }
                }}
              >
                {groups.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.code} — {g.name} ({g.classification})
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="led-type">Ledger Type *</Label>
              <Select
                id="led-type"
                value={ledgerType}
                onChange={(e) => setLedgerType(e.target.value as LedgerType)}
              >
                {allowedLedgerTypes.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          {ledgerType === "BANK" ? (
            <div className="grid gap-3 rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/40 p-3 sm:grid-cols-3">
              <div className="space-y-1">
                <Label htmlFor="led-bank-name">Bank Name</Label>
                <Input
                  id="led-bank-name"
                  value={bankName}
                  onChange={(e) => setBankName(e.target.value)}
                  placeholder="HDFC Bank"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="led-bank-acc">Account Number</Label>
                <Input
                  id="led-bank-acc"
                  value={bankAcc}
                  onChange={(e) => setBankAcc(e.target.value)}
                  className="font-mono-tabular"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="led-bank-ifsc">IFSC / Branch Code</Label>
                <Input
                  id="led-bank-ifsc"
                  value={bankIfsc}
                  onChange={(e) => setBankIfsc(e.target.value.toUpperCase())}
                  className="font-mono-tabular uppercase"
                />
              </div>
            </div>
          ) : null}

          {ledgerType === "DEBTOR" || ledgerType === "CREDITOR" ? (
            <div className="grid gap-3 rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/40 p-3 sm:grid-cols-4">
              <div className="space-y-1">
                <Label htmlFor="led-gstin">GSTIN</Label>
                <Input
                  id="led-gstin"
                  value={gstin}
                  onChange={(e) => setGstin(e.target.value.toUpperCase())}
                  className="font-mono-tabular uppercase"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="led-pan">PAN</Label>
                <Input
                  id="led-pan"
                  value={pan}
                  onChange={(e) => setPan(e.target.value.toUpperCase())}
                  className="font-mono-tabular uppercase"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="led-cl">Credit Limit</Label>
                <Input
                  id="led-cl"
                  value={creditLimit}
                  onChange={(e) => setCreditLimit(e.target.value)}
                  placeholder="500000.00"
                  className="font-mono-tabular"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="led-cd">Credit Days</Label>
                <Input
                  id="led-cd"
                  type="number"
                  min={0}
                  value={creditDays}
                  onChange={(e) => setCreditDays(e.target.value)}
                  placeholder="30"
                  className="font-mono-tabular"
                />
              </div>
            </div>
          ) : null}

          {ledgerType === "TAX" ? (
            <div className="grid gap-3 rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/40 p-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="led-tax-cat">Tax Category Label</Label>
                <Input
                  id="led-tax-cat"
                  value={taxCategory}
                  onChange={(e) => setTaxCategory(e.target.value.toUpperCase())}
                  placeholder="CGST / SGST / IGST / TDS"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="led-tax-rate">Configured Rate (%)</Label>
                <Input
                  id="led-tax-rate"
                  value={taxRate}
                  onChange={(e) => setTaxRate(e.target.value)}
                  placeholder="9.00"
                  className="font-mono-tabular"
                />
              </div>
            </div>
          ) : null}

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor="led-ob-amt">
                Opening Balance ({activeFy?.label ?? "Create FY first"})
              </Label>
              <Input
                id="led-ob-amt"
                disabled={!activeFy || activeFy.status !== "OPEN"}
                value={obAmount}
                onChange={(e) => setObAmount(e.target.value)}
                className="font-mono-tabular"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="led-ob-dir">Opening Direction</Label>
              <Select
                id="led-ob-dir"
                disabled={!activeFy || activeFy.status !== "OPEN"}
                value={obDirection}
                onChange={(e) => setObDirection(e.target.value as BalanceDirection)}
              >
                <option value="DEBIT">DEBIT (Dr)</option>
                <option value="CREDIT">CREDIT (Cr)</option>
              </Select>
            </div>
          </div>

          <div className="flex flex-wrap gap-5 text-xs">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={allowCostCentre}
                onChange={(e) => setAllowCostCentre(e.target.checked)}
              />
              Enable cost centre allocation
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={billByBill}
                onChange={(e) => setBillByBill(e.target.checked)}
              />
              Maintain bill-by-bill balances
            </label>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setFormOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Saving..." : editingLedger ? "Save Controlled Edit" : "Create Ledger"}
            </Button>
          </div>
        </form>
      </Dialog>

      {/* Import CSV Dialog */}
      <Dialog
        open={importOpen}
        onClose={() => setImportOpen(false)}
        title="Import Ledgers (CSV with Dry-Run Validation)"
        description="Validate rows before committing atomically to PostgreSQL."
        className="max-w-2xl"
      >
        <div className="space-y-3.5">
          {importError ? <Alert variant="error">{importError}</Alert> : null}

          <div className="space-y-1">
            <Label htmlFor="csv-import">CSV Payload</Label>
            <textarea
              id="csv-import"
              rows={7}
              value={csvContent}
              onChange={(e) => setCsvContent(e.target.value)}
              className="w-full rounded-md border border-[var(--lf-border-strong)] bg-[var(--lf-surface)] p-2.5 font-mono-tabular text-xs text-[var(--lf-ink)]"
            />
          </div>

          {importResult ? (
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-xs">
                <Badge variant="neutral">Rows: {importResult.total_rows}</Badge>
                <Badge variant="success">Valid: {importResult.valid_rows}</Badge>
                <Badge variant={importResult.error_rows > 0 ? "danger" : "neutral"}>
                  Errors: {importResult.error_rows}
                </Badge>
              </div>
              <div className="max-h-40 overflow-y-auto rounded border border-[var(--lf-border)]">
                <DataTable>
                  <TableHead>
                    <tr>
                      <Th>#</Th>
                      <Th>Code</Th>
                      <Th>Status</Th>
                      <Th>Messages</Th>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {importResult.results.map((r) => (
                      <tr key={r.row_number}>
                        <Td className="font-mono-tabular">{r.row_number}</Td>
                        <Td className="font-mono-tabular">{r.code}</Td>
                        <Td>
                          <Badge variant={r.status === "valid" ? "success" : "danger"}>
                            {r.status}
                          </Badge>
                        </Td>
                        <Td className="text-[11px] text-[var(--lf-danger)]">
                          {r.errors.join("; ") || "OK"}
                        </Td>
                      </tr>
                    ))}
                  </TableBody>
                </DataTable>
              </div>
            </div>
          ) : null}

          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setImportOpen(false)}>
              Close
            </Button>
            <Button type="button" variant="secondary" onClick={() => void handleDryRunImport()}>
              Validate (Dry Run)
            </Button>
            <Button
              type="button"
              disabled={!importResult || importResult.error_rows > 0}
              onClick={() => void handleCommitImport()}
            >
              Commit Valid Rows
            </Button>
          </div>
        </div>
      </Dialog>

      {/* Migrate Opening Balances Dialog */}
      <Dialog
        open={migrateOpen}
        onClose={() => setMigrateOpen(false)}
        title="Migrate Opening Balances Across Financial Years"
        description="Carry forward opening balances from a prior financial year into an OPEN target year."
      >
        <form onSubmit={handleMigrateOpeningBalances} className="space-y-3.5">
          {migrateError ? <Alert variant="error">{migrateError}</Alert> : null}

          <div className="space-y-1">
            <Label htmlFor="mig-src">Source Financial Year</Label>
            <Select
              id="mig-src"
              value={sourceFyId}
              onChange={(e) => setSourceFyId(e.target.value)}
            >
              {context.financial_years.map((fy) => (
                <option key={fy.id} value={fy.id}>
                  {fy.label} ({fy.status})
                </option>
              ))}
            </Select>
          </div>

          <div className="space-y-1">
            <Label htmlFor="mig-dst">Target Financial Year (must be OPEN)</Label>
            <Select
              id="mig-dst"
              value={targetFyId}
              onChange={(e) => setTargetFyId(e.target.value)}
            >
              {context.financial_years.map((fy) => (
                <option key={fy.id} value={fy.id}>
                  {fy.label} ({fy.status})
                </option>
              ))}
            </Select>
          </div>

          <label className="flex items-center gap-2 text-xs">
            <input
              type="checkbox"
              checked={overwriteExisting}
              onChange={(e) => setOverwriteExisting(e.target.checked)}
            />
            Overwrite existing opening balances in target year
          </label>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setMigrateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit">Migrate Balances</Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
