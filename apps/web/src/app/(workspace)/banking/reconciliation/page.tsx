"use client";

import * as React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  GitCompareArrows,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import {
  formatDecimalDisplay,
  type BankAccountSummary,
  type BankBookTransactionRow,
  type BankImportMapping,
  type BankReconciliationStatementResponse,
  type BankStatementLineRow,
  type LedgerSummary,
  type MatchCandidateSuggestion,
  type PaymentMode,
  type StatementFileFormat,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { AccountingNumber } from "@/components/ui/accounting-number";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

function fmt(v: string | null | undefined): string {
  if (!v) return "0.00";
  return formatDecimalDisplay(v, "INR");
}

export default function BankReconciliationPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const canWrite = hasPermission("banking:write");
  const canReconcile = hasPermission("banking:reconcile");
  const canAuthorizePost = hasPermission("banking:authorize_post");

  const [accounts, setAccounts] = React.useState<BankAccountSummary[]>([]);
  const [mappings, setMappings] = React.useState<BankImportMapping[]>([]);
  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [selectedBankId, setSelectedBankId] = React.useState("");
  const [asOfDate, setAsOfDate] = React.useState(
    context?.active_financial_year?.end_date ?? "2026-04-30"
  );

  // Import state
  const [selectedMappingId, setSelectedMappingId] = React.useState("");
  const [uploadFormat, setUploadFormat] = React.useState<StatementFileFormat>("CSV");
  const [uploadFile, setUploadFile] = React.useState<File | null>(null);
  const [importing, setImporting] = React.useState(false);

  // Workbench data
  const [stmtLines, setStmtLines] = React.useState<BankStatementLineRow[]>([]);
  const [bookTxns, setBookTxns] = React.useState<BankBookTransactionRow[]>([]);
  const [brs, setBrs] = React.useState<BankReconciliationStatementResponse | null>(null);

  // Active selection for matching
  const [activeLine, setActiveLine] = React.useState<BankStatementLineRow | null>(null);
  const [suggestions, setSuggestions] = React.useState<MatchCandidateSuggestion[]>([]);
  const [partialAmt, setPartialAmt] = React.useState("");
  const [batchStmtIds, setBatchStmtIds] = React.useState<string[]>([]);
  const [batchJeIds, setBatchJeIds] = React.useState<string[]>([]);

  // Modals: Exception & Explicit Authorized Post
  const [exceptionTarget, setExceptionTarget] = React.useState<BankStatementLineRow | null>(null);
  const [excReason, setExcReason] = React.useState("");
  const [excVariance, setExcVariance] = React.useState("0.00");

  const [authTarget, setAuthTarget] = React.useState<BankStatementLineRow | null>(null);
  const [authContraLid, setAuthContraLid] = React.useState("");
  const [authMode, setAuthMode] = React.useState<PaymentMode>("BANK_CHARGES");
  const [authNarration, setAuthNarration] = React.useState("");
  const [authNote, setAuthNote] = React.useState("");
  const [authConfirmed, setAuthConfirmed] = React.useState(false);

  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const loadBankData = React.useCallback(
    async (bankId: string) => {
      if (!companyId || !bankId) return;
      const [linesRes, bookRes, brsRes] = await Promise.all([
        apiClient.listStatementLines(companyId, bankId),
        apiClient.listBankBookTransactions(companyId, bankId, true),
        apiClient.getBankReconciliationStatement(companyId, bankId, asOfDate),
      ]);
      setStmtLines(linesRes);
      setBookTxns(bookRes);
      setBrs(brsRes);
    },
    [companyId, asOfDate]
  );

  const loadInitial = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [acctList, mapList, ledRes] = await Promise.all([
        apiClient.listBankAccounts(companyId),
        apiClient.listBankImportMappings(companyId),
        apiClient.listLedgers(companyId, { page: 1, page_size: 200, status: "ACTIVE" }),
      ]);
      setAccounts(acctList);
      setMappings(mapList);
      setLedgers(ledRes.items);
      const nextBank = selectedBankId || acctList[0]?.id || "";
      if (nextBank) {
        setSelectedBankId(nextBank);
        const matchAcct = acctList.find((a) => a.id === nextBank);
        if (matchAcct?.default_import_mapping_id && !selectedMappingId) {
          setSelectedMappingId(matchAcct.default_import_mapping_id);
        }
        await loadBankData(nextBank);
      }
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to load reconciliation workspace."
      );
    }
  }, [companyId, selectedBankId, selectedMappingId, loadBankData]);

  React.useEffect(() => {
    void loadInitial();
  }, [loadInitial]);

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !selectedBankId || !uploadFile || !canWrite) return;
    setImporting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.importBankStatement(
        companyId,
        selectedBankId,
        uploadFile,
        selectedMappingId || null,
        uploadFormat
      );
      setNotice(
        `Imported ${res.imported_rows} statement lines (${res.duplicate_rows} duplicates skipped cleanly).`
      );
      setUploadFile(null);
      await loadBankData(selectedBankId);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Statement import failed.");
    } finally {
      setImporting(false);
    }
  };

  const handleFindSuggestions = async (line: BankStatementLineRow) => {
    if (!companyId) return;
    setActiveLine(line);
    setPartialAmt(line.remaining_amount);
    setError(null);
    try {
      const res = await apiClient.getMatchSuggestions(companyId, line.id);
      setSuggestions(res);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load match suggestions.");
    }
  };

  const handleMatchSingle = async (
    jeId: string,
    maxBookRem: string,
    kind: "SUGGESTED_ACCEPTED" | "MANUAL" | "PARTIAL"
  ) => {
    if (!companyId || !activeLine || !canReconcile) return;
    const amtToMatch =
      partialAmt.trim() ||
      String(Math.min(Number(activeLine.remaining_amount), Number(maxBookRem)));
    setError(null);
    setNotice(null);
    try {
      await apiClient.reconcileStatementLine(companyId, {
        statement_line_id: activeLine.id,
        match_kind: kind,
        allocations: [{ journal_entry_id: jeId, matched_amount: amtToMatch }],
      });
      setNotice(`Matched ${fmt(amtToMatch)} cleanly.`);
      setActiveLine(null);
      setSuggestions([]);
      await loadBankData(selectedBankId);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Reconciliation match failed.");
    }
  };

  const handleManyToOneMatch = async () => {
    if (!companyId || !selectedBankId || !canReconcile) return;
    setError(null);
    setNotice(null);
    try {
      await apiClient.reconcileManyToOne(companyId, selectedBankId, {
        statement_line_ids: batchStmtIds,
        journal_entry_ids: batchJeIds,
      });
      setBatchStmtIds([]);
      setBatchJeIds([]);
      setNotice("Batch / Many-to-One reconciliation applied.");
      await loadBankData(selectedBankId);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Batch reconciliation failed.");
    }
  };

  const handleUnmatch = async (lineId: string) => {
    if (!companyId || !canReconcile) return;
    setError(null);
    try {
      await apiClient.unmatchStatementLine(companyId, lineId, "Unmatched by user review");
      setNotice("Statement line unmatched and instrument clearance reverted.");
      await loadBankData(selectedBankId);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to unmatch line.");
    }
  };

  const handleFlagException = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !exceptionTarget || !canReconcile) return;
    setError(null);
    try {
      await apiClient.markStatementException(companyId, exceptionTarget.id, {
        exception_reason: excReason.trim(),
        variance_amount: excVariance.trim() || "0.00",
      });
      setExceptionTarget(null);
      setExcReason("");
      await loadBankData(selectedBankId);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to mark exception.");
    }
  };

  const handleExplicitAuthorizePost = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !authTarget || !canAuthorizePost || !authConfirmed) return;
    setError(null);
    setNotice(null);
    try {
      await apiClient.explicitAuthorizePostStatementLine(companyId, authTarget.id, {
        explicit_authorization: true,
        contra_ledger_id: authContraLid,
        voucher_type: authTarget.direction === "CR" ? "RECEIPT" : "PAYMENT",
        payment_mode: authMode,
        narration: authNarration.trim(),
        authorization_note: authNote.trim(),
      });
      setAuthTarget(null);
      setAuthNote("");
      setAuthNarration("");
      setAuthConfirmed(false);
      setNotice("GL voucher explicitly authorized, posted, and reconciled.");
      await loadBankData(selectedBankId);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Authorized posting failed.");
    }
  };

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to import statements and run bank reconciliation.
      </Alert>
    );
  }

  const matchedCount = stmtLines.filter((s) => s.match_status === "MATCHED").length;
  const exceptionCount = stmtLines.filter((s) => s.match_status === "EXCEPTION").length;
  const openCount = stmtLines.filter(
    (s) => !s.is_duplicate && s.match_status !== "MATCHED"
  ).length;
  const matchRate =
    stmtLines.length > 0 ? Math.round((matchedCount / stmtLines.length) * 100) : 100;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bank Statement Import, Matching Workbench & BRS"
        description="Split-pane statement intelligence with deterministic matching, duplicate detection, and explicit authorization gates."
        badges={
          <Badge variant={openCount === 0 ? "positive" : "warning"}>
            {matchRate}% Matched ({matchedCount}/{stmtLines.length})
          </Badge>
        }
        actions={
          <div className="flex flex-wrap items-end gap-2">
            <div>
              <Label htmlFor="rec-acct">Bank Account</Label>
              <Select
                id="rec-acct"
                value={selectedBankId}
                onChange={(e) => {
                  setSelectedBankId(e.target.value);
                  void loadBankData(e.target.value);
                }}
              >
                {accounts.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.account_name} ({a.account_number_masked})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="rec-asof">BRS As-Of Date</Label>
              <Input
                id="rec-asof"
                type="date"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
              />
            </div>
            <Button size="sm" onClick={() => selectedBankId && void loadBankData(selectedBankId)}>
              Refresh BRS
            </Button>
          </div>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="py-3.5">
            <div className="text-[11px] font-medium uppercase tracking-wide text-[var(--lf-ink-muted)]">
              Matched vs Total Lines
            </div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono-tabular text-lg font-semibold text-[var(--lf-ink)]">
                {matchedCount} / {stmtLines.length}
              </span>
              <span className="font-mono-tabular text-xs font-semibold text-[var(--lf-positive)]">
                {matchRate}%
              </span>
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[var(--lf-surface-muted)]">
              <div
                className="h-full rounded-full bg-[var(--lf-positive)] transition-all"
                style={{ width: `${matchRate}%` }}
              />
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-3.5">
            <div className="text-[11px] font-medium uppercase tracking-wide text-[var(--lf-ink-muted)]">
              Open / Unreconciled Lines
            </div>
            <div className="mt-1 font-mono-tabular text-lg font-semibold text-[var(--lf-warning)]">
              {openCount}
            </div>
            <div className="mt-1 text-[11px] text-[var(--lf-ink-subtle)]">
              {exceptionCount} flagged exception(s)
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-3.5">
            <div className="text-[11px] font-medium uppercase tracking-wide text-[var(--lf-ink-muted)]">
              GL Book Balance
            </div>
            <div className="mt-1 text-lg font-semibold">
              <AccountingNumber value={brs?.book_balance_as_of_date ?? "0"} currencyCode="INR" />
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-3.5">
            <div className="text-[11px] font-medium uppercase tracking-wide text-[var(--lf-ink-muted)]">
              Reconciled Book Estimate
            </div>
            <div className="mt-1 text-lg font-semibold">
              <AccountingNumber
                value={brs?.reconciled_book_balance ?? "0"}
                currencyCode="INR"
              />
            </div>
          </CardContent>
        </Card>
      </div>

      {error ? <Alert variant="error" title="Reconciliation Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Updated">{notice}</Alert> : null}

      {/* Statement Upload */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Upload className="h-4 w-4 text-[var(--lf-accent)]" />
            Import Bank Statement (CSV / TSV / XLSX)
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleImport} className="grid gap-3 md:grid-cols-4">
            <div>
              <Label htmlFor="imp-map">Import Mapping Template</Label>
              <Select
                id="imp-map"
                value={selectedMappingId}
                onChange={(e) => setSelectedMappingId(e.target.value)}
              >
                <option value="">Account Default</option>
                {mappings.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.mapping_name} ({m.file_format})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="imp-fmt">Format</Label>
              <Select
                id="imp-fmt"
                value={uploadFormat}
                onChange={(e) => setUploadFormat(e.target.value as StatementFileFormat)}
              >
                <option value="CSV">CSV</option>
                <option value="XLSX">XLSX (Excel)</option>
                <option value="TSV">TSV</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="imp-file">Statement File</Label>
              <Input
                id="imp-file"
                type="file"
                accept=".csv,.tsv,.xlsx"
                required
                onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
              />
            </div>
            <div className="flex items-end justify-end">
              <Button type="submit" disabled={!canWrite || !selectedBankId || importing}>
                <Upload className="h-3.5 w-3.5" />
                {importing ? "Importing..." : "Upload & Parse"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Split Matching Workbench */}
      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-sm">Bank Statement Lines</CardTitle>
              <CardDescription>
                Select lines for Many-to-One batch match or click Suggest per line.
              </CardDescription>
            </div>
            {batchStmtIds.length > 0 && batchJeIds.length > 0 && canReconcile ? (
              <Button size="sm" onClick={() => void handleManyToOneMatch()}>
                <GitCompareArrows className="h-3.5 w-3.5" />
                Batch Match ({batchStmtIds.length} ↔ {batchJeIds.length})
              </Button>
            ) : null}
          </CardHeader>
          <CardContent>
            <DataTable>
              <TableHead>
                <tr>
                  <Th></Th>
                  <Th>Date / Desc</Th>
                  <Th className="text-right">Rem / Amt</Th>
                  <Th>Status</Th>
                  <Th className="text-right">Actions</Th>
                </tr>
              </TableHead>
              <TableBody>
                {stmtLines.length === 0 ? (
                  <tr>
                    <Td colSpan={5} className="py-5 text-center text-[var(--lf-ink-muted)]">
                      No statement lines imported for this account.
                    </Td>
                  </tr>
                ) : (
                  stmtLines.map((s) => {
                    const checked = batchStmtIds.includes(s.id);
                    const open = !s.is_duplicate && s.match_status !== "MATCHED";
                    return (
                      <tr
                        key={s.id}
                        className={
                          activeLine?.id === s.id
                            ? "bg-[var(--lf-accent-soft)]/55"
                            : "hover:bg-[var(--lf-surface-muted)]/50"
                        }
                      >
                        <Td>
                          <input
                            type="checkbox"
                            disabled={!open}
                            checked={checked}
                            onChange={(e) =>
                              setBatchStmtIds((prev) =>
                                e.target.checked
                                  ? [...prev, s.id]
                                  : prev.filter((id) => id !== s.id)
                              )
                            }
                          />
                        </Td>
                        <Td>
                          <div className="font-mono-tabular text-[11px]">{s.txn_date}</div>
                          <div className="font-medium text-xs max-w-[200px] truncate" title={s.description}>
                            {s.description}
                          </div>
                          {s.reference_number ? (
                            <div className="font-mono-tabular text-[10px] text-[var(--lf-ink-subtle)]">
                              Ref: {s.reference_number}
                            </div>
                          ) : null}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          <Badge variant={s.direction === "CR" ? "success" : "warning"}>
                            {s.direction}
                          </Badge>{" "}
                          <span className="font-semibold">{fmt(s.remaining_amount)}</span>
                          <div className="text-[10px] text-[var(--lf-ink-subtle)]">
                            of {fmt(s.amount)}
                          </div>
                        </Td>
                        <Td>
                          <Badge
                            variant={
                              s.match_status === "MATCHED"
                                ? "success"
                                : s.match_status === "EXCEPTION"
                                  ? "danger"
                                  : s.match_status === "PARTIALLY_MATCHED"
                                    ? "warning"
                                    : "neutral"
                            }
                          >
                            {s.match_status}
                          </Badge>
                        </Td>
                        <Td className="text-right">
                          <div className="flex flex-wrap justify-end gap-1">
                            {open ? (
                              <>
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  onClick={() => void handleFindSuggestions(s)}
                                >
                                  <Sparkles className="h-3 w-3" />
                                  Match
                                </Button>
                                {canReconcile ? (
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    onClick={() => {
                                      setExceptionTarget(s);
                                      setExcReason(s.exception_reason ?? "");
                                    }}
                                  >
                                    Exc
                                  </Button>
                                ) : null}
                                {canAuthorizePost ? (
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    onClick={() => {
                                      setAuthTarget(s);
                                      setAuthNarration(s.description);
                                    }}
                                  >
                                    Post GL
                                  </Button>
                                ) : null}
                              </>
                            ) : s.match_status === "MATCHED" && canReconcile ? (
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => void handleUnmatch(s.id)}
                              >
                                <RotateCcw className="h-3 w-3" />
                                Unmatch
                              </Button>
                            ) : null}
                          </div>
                        </Td>
                      </tr>
                    );
                  })
                )}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>

        {/* Right pane: Suggestions or Unreconciled Book Pool */}
        <Card className="xl:sticky xl:top-20 xl:self-start">
          <CardHeader>
            <CardTitle className="text-sm">
              {activeLine
                ? `Suggestions & Partial Match for ${activeLine.txn_date} (${activeLine.direction} ${fmt(activeLine.remaining_amount)})`
                : "Unreconciled Bank Book Entries"}
            </CardTitle>
            <CardDescription>
              {activeLine
                ? "Adjust Match Amount below for partial matching, or pick from scored suggestions."
                : "Tick multiple book entries to match against consolidated statement lines."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {activeLine ? (
              <div className="space-y-3">
                <div className="flex items-end gap-2">
                  <div className="w-44">
                    <Label htmlFor="part-amt">Amount to Match</Label>
                    <Input
                      id="part-amt"
                      value={partialAmt}
                      onChange={(e) => setPartialAmt(e.target.value)}
                    />
                  </div>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      setActiveLine(null);
                      setSuggestions([]);
                    }}
                  >
                    Clear Selection
                  </Button>
                </div>

                {suggestions.length === 0 ? (
                  <Alert variant="info" title="No high-confidence suggestions">
                    You can still manually match any unreconciled book entry below or explicitly
                    authorize GL posting.
                  </Alert>
                ) : (
                  <DataTable>
                    <TableHead>
                      <tr>
                        <Th>Score</Th>
                        <Th>Voucher / Date</Th>
                        <Th>Ref / Mode</Th>
                        <Th className="text-right">Rem</Th>
                        <Th className="text-right">Match</Th>
                      </tr>
                    </TableHead>
                    <TableBody>
                      {suggestions.map((c) => (
                        <tr key={c.journal_entry_id}>
                          <Td>
                            <Badge variant={c.confidence_score >= 80 ? "success" : "warning"}>
                              {c.confidence_score}%
                            </Badge>
                          </Td>
                          <Td>
                            <div className="font-mono-tabular text-xs font-medium">
                              {c.voucher_number ?? c.voucher_type}
                            </div>
                            <div className="text-[11px] text-[var(--lf-ink-muted)]">
                              {c.posting_date} · {c.match_reasons.join(", ")}
                            </div>
                          </Td>
                          <Td className="font-mono-tabular text-xs">
                            {c.instrument_number ?? c.utr_reference ?? "—"}
                          </Td>
                          <Td className="text-right font-mono-tabular font-semibold">
                            {fmt(c.remaining_amount)}
                          </Td>
                          <Td className="text-right">
                            <Button
                              size="sm"
                              disabled={!canReconcile}
                              onClick={() =>
                                void handleMatchSingle(
                                  c.journal_entry_id,
                                  c.remaining_amount,
                                  Number(partialAmt) < Number(activeLine.remaining_amount)
                                    ? "PARTIAL"
                                    : "SUGGESTED_ACCEPTED"
                                )
                              }
                            >
                              Confirm
                            </Button>
                          </Td>
                        </tr>
                      ))}
                    </TableBody>
                  </DataTable>
                )}
              </div>
            ) : null}

            <DataTable>
              <TableHead>
                <tr>
                  <Th></Th>
                  <Th>Date / Voucher</Th>
                  <Th>Ref / Narr</Th>
                  <Th className="text-right">Rem / Amt</Th>
                  {activeLine ? <Th className="text-right">Manual</Th> : null}
                </tr>
              </TableHead>
              <TableBody>
                {bookTxns.length === 0 ? (
                  <tr>
                    <Td colSpan={5} className="py-5 text-center text-[var(--lf-ink-muted)]">
                      All posted bank book entries are reconciled.
                    </Td>
                  </tr>
                ) : (
                  bookTxns.map((b) => (
                    <tr key={b.journal_entry_id}>
                      <Td>
                        <input
                          type="checkbox"
                          checked={batchJeIds.includes(b.journal_entry_id)}
                          onChange={(e) =>
                            setBatchJeIds((prev) =>
                              e.target.checked
                                ? [...prev, b.journal_entry_id]
                                : prev.filter((id) => id !== b.journal_entry_id)
                            )
                          }
                        />
                      </Td>
                      <Td>
                        <div className="font-mono-tabular text-[11px]">{b.posting_date}</div>
                        <div className="font-mono-tabular text-xs font-medium">
                          {b.voucher_number ?? b.voucher_type}
                        </div>
                      </Td>
                      <Td className="text-xs max-w-[180px] truncate" title={b.narration ?? ""}>
                        {b.instrument_number ?? b.utr_reference ?? b.narration ?? "—"}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        <Badge variant={b.direction === "DEBIT" ? "success" : "warning"}>
                          {b.direction === "DEBIT" ? "Dr" : "Cr"}
                        </Badge>{" "}
                        {fmt(b.remaining_amount)}
                      </Td>
                      {activeLine ? (
                        <Td className="text-right">
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={!canReconcile}
                            onClick={() =>
                              void handleMatchSingle(b.journal_entry_id, b.remaining_amount, "MANUAL")
                            }
                          >
                            Link
                          </Button>
                        </Td>
                      ) : null}
                    </tr>
                  ))
                )}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      </div>

      {/* Bank Reconciliation Statement (BRS) */}
      {brs ? (
        <Card>
          <CardHeader className="flex flex-row flex-wrap items-center justify-between">
            <div>
              <CardTitle className="text-sm">
                Bank Reconciliation Statement (BRS) — As of {brs.as_of_date}
              </CardTitle>
              <CardDescription>
                {brs.account_name} ({brs.account_number_masked})
              </CardDescription>
            </div>
            <Badge variant={brs.is_reconciled ? "success" : "warning"}>
              {brs.is_reconciled ? (
                <>
                  <CheckCircle2 className="h-3.5 w-3.5" /> Fully Reconciled
                </>
              ) : (
                <>
                  <AlertTriangle className="h-3.5 w-3.5" /> Open Items / Diff{" "}
                  {brs.reconciliation_difference ? fmt(brs.reconciliation_difference) : "Pending"}
                </>
              )}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 md:grid-cols-2">
              <div className="space-y-2 rounded-md border border-[var(--lf-border)] p-4 text-xs">
                <div className="flex justify-between">
                  <span className="text-[var(--lf-ink-muted)]">Balance as per GL Bank Book</span>
                  <span className="font-mono-tabular font-semibold">
                    {fmt(brs.book_balance_as_of_date)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--lf-ink-muted)]">
                    (+) Unpresented Cheques &amp; Payments ({brs.unpresented_cheques_and_payments.length})
                  </span>
                  <span className="font-mono-tabular">{fmt(brs.unpresented_payments_total)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--lf-ink-muted)]">
                    (−) Deposits in Transit ({brs.deposits_in_transit.length})
                  </span>
                  <span className="font-mono-tabular">{fmt(brs.deposits_in_transit_total)}</span>
                </div>
                <div className="flex justify-between border-t border-[var(--lf-border)] pt-2 font-semibold text-sm">
                  <span>Reconciled Cleared Book Balance</span>
                  <span className="font-mono-tabular">{fmt(brs.reconciled_book_balance)}</span>
                </div>
              </div>

              <div className="space-y-2 rounded-md border border-[var(--lf-border)] p-4 text-xs">
                <div className="flex justify-between">
                  <span className="text-[var(--lf-ink-muted)]">
                    Unmatched Bank Statement Credits ({brs.unmatched_statement_credits.length})
                  </span>
                  <span className="font-mono-tabular">
                    {fmt(brs.unmatched_statement_credits_total)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--lf-ink-muted)]">
                    Unmatched Bank Statement Debits ({brs.unmatched_statement_debits.length})
                  </span>
                  <span className="font-mono-tabular">
                    {fmt(brs.unmatched_statement_debits_total)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--lf-ink-muted)]">Statement Lines in Exception</span>
                  <span className="font-mono-tabular">{brs.exception_lines_count}</span>
                </div>
                <div className="flex justify-between border-t border-[var(--lf-border)] pt-2 font-semibold text-sm">
                  <span>Latest Statement Closing Balance</span>
                  <span className="font-mono-tabular">
                    {brs.latest_statement_balance ? fmt(brs.latest_statement_balance) : "N/A"}
                  </span>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Exception Dialog */}
      <Dialog
        open={exceptionTarget !== null}
        onClose={() => setExceptionTarget(null)}
        title="Flag Statement Line Exception"
      >
        <form onSubmit={handleFlagException} className="space-y-3">
          <div>
            <Label htmlFor="exc-reason">Exception / Difference Explanation</Label>
            <Input
              id="exc-reason"
              required
              value={excReason}
              placeholder="e.g., Short settlement or unverified bank deduction"
              onChange={(e) => setExcReason(e.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="exc-var">Variance Amount</Label>
            <Input
              id="exc-var"
              value={excVariance}
              onChange={(e) => setExcVariance(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setExceptionTarget(null)}>
              Cancel
            </Button>
            <Button type="submit">Flag Exception</Button>
          </div>
        </form>
      </Dialog>

      {/* Explicit Authorization Dialog */}
      <Dialog
        open={authTarget !== null}
        onClose={() => setAuthTarget(null)}
        title="Explicitly Authorize & Post Bank Statement Line to GL"
      >
        {authTarget ? (
          <form onSubmit={handleExplicitAuthorizePost} className="space-y-3">
            <Alert variant="info" title="Explicit Authorization Required">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 shrink-0" />
                <span>
                  Posting {authTarget.direction} {fmt(authTarget.remaining_amount)} (
                  {authTarget.txn_date}) creates an immutable GL voucher under your audit identity.
                </span>
              </div>
            </Alert>
            <div>
              <Label htmlFor="auth-contra">Contra GL Ledger</Label>
              <Select
                id="auth-contra"
                required
                value={authContraLid}
                onChange={(e) => setAuthContraLid(e.target.value)}
              >
                <option value="">-- Select Ledger (e.g., Bank Charges, Interest) --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name} ({l.ledger_type})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="auth-mode">Payment Mode</Label>
              <Select
                id="auth-mode"
                value={authMode}
                onChange={(e) => setAuthMode(e.target.value as PaymentMode)}
              >
                <option value="BANK_CHARGES">Bank Charges</option>
                <option value="INTEREST">Interest</option>
                <option value="NEFT">NEFT</option>
                <option value="UPI">UPI</option>
                <option value="OTHER">Other</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="auth-narr">Voucher Narration</Label>
              <Input
                id="auth-narr"
                required
                value={authNarration}
                onChange={(e) => setAuthNarration(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="auth-note">Authorization Reason / Justification</Label>
              <Input
                id="auth-note"
                required
                placeholder="Verified against bank tariff schedule"
                value={authNote}
                onChange={(e) => setAuthNote(e.target.value)}
              />
            </div>
            <label className="flex items-center gap-2 text-xs text-[var(--lf-ink)]">
              <input
                type="checkbox"
                checked={authConfirmed}
                onChange={(e) => setAuthConfirmed(e.target.checked)}
              />
              I explicitly authorize posting this bank transaction to the General Ledger.
            </label>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="ghost" onClick={() => setAuthTarget(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={!authConfirmed}>
                Authorize &amp; Post to GL
              </Button>
            </div>
          </form>
        ) : null}
      </Dialog>
    </div>
  );
}
