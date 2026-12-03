"use client";

import * as React from "react";
import { CreditCard, Eye, FileSpreadsheet, Plus, ShieldAlert } from "lucide-react";
import {
  formatDecimalDisplay,
  type BankAccountSummary,
  type BankAccountType,
  type BankImportMapping,
  type ChequeBookSummary,
  type ChequeLeafRow,
  type LedgerSummary,
  type StatementFileFormat,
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

export default function BankAccountsPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const canWrite = hasPermission("banking:write");
  const canViewSensitive = hasPermission("banking:view_sensitive");

  const [accounts, setAccounts] = React.useState<BankAccountSummary[]>([]);
  const [bankLedgers, setBankLedgers] = React.useState<LedgerSummary[]>([]);
  const [mappings, setMappings] = React.useState<BankImportMapping[]>([]);
  const [selectedBankId, setSelectedBankId] = React.useState("");
  const [chequeBooks, setChequeBooks] = React.useState<ChequeBookSummary[]>([]);
  const [chequeLeaves, setChequeLeaves] = React.useState<ChequeLeafRow[]>([]);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [revealedModal, setRevealedModal] = React.useState<{
    accountNumber: string;
    masked: string;
    warning: string;
  } | null>(null);

  // Create Bank Account state
  const [ledgerId, setLedgerId] = React.useState("");
  const [accountName, setAccountName] = React.useState("");
  const [bankName, setBankName] = React.useState("");
  const [accountType, setAccountType] = React.useState<BankAccountType>("CURRENT");
  const [accountNumber, setAccountNumber] = React.useState("");
  const [ifscCode, setIfscCode] = React.useState("");
  const [defMappingId, setDefMappingId] = React.useState("");

  // Create Cheque Book state
  const [bookName, setBookName] = React.useState("");
  const [seriesPrefix, setSeriesPrefix] = React.useState("");
  const [startNum, setStartNum] = React.useState("101");
  const [endNum, setEndNum] = React.useState("125");
  const [padding, setPadding] = React.useState("6");

  // Create Import Mapping state
  const [mapName, setMapName] = React.useState("");
  const [mapFmt, setMapFmt] = React.useState<StatementFileFormat>("CSV");
  const [dateCol, setDateCol] = React.useState("Txn Date");
  const [dateFmt, setDateFmt] = React.useState("%Y-%m-%d");
  const [descCol, setDescCol] = React.useState("Description");
  const [refCol, setRefCol] = React.useState("Ref No");
  const [debitCol, setDebitCol] = React.useState("Debit");
  const [creditCol, setCreditCol] = React.useState("Credit");
  const [amtCol, setAmtCol] = React.useState("");
  const [drcrCol, setDrcrCol] = React.useState("");
  const [balCol, setBalCol] = React.useState("Balance");

  const loadCheques = React.useCallback(
    async (acctId: string) => {
      if (!companyId || !acctId) return;
      const [books, leaves] = await Promise.all([
        apiClient.listChequeBooks(companyId, acctId),
        apiClient.listChequeLeaves(companyId, acctId),
      ]);
      setChequeBooks(books);
      setChequeLeaves(leaves);
    },
    [companyId]
  );

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [acctList, ledRes, mapList] = await Promise.all([
        apiClient.listBankAccounts(companyId),
        apiClient.listLedgers(companyId, {
          page: 1,
          page_size: 200,
          ledger_type: "BANK",
          status: "ACTIVE",
        }),
        apiClient.listBankImportMappings(companyId),
      ]);
      setAccounts(acctList);
      setBankLedgers(ledRes.items);
      setMappings(mapList);
      const nextBankId = selectedBankId || acctList[0]?.id || "";
      if (nextBankId) {
        setSelectedBankId(nextBankId);
        await loadCheques(nextBankId);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load banking masters.");
    }
  }, [companyId, selectedBankId, loadCheques]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreateAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canWrite) return;
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createBankAccount(companyId, {
        ledger_id: ledgerId,
        account_name: accountName.trim(),
        bank_name: bankName.trim(),
        account_type: accountType,
        account_number: accountNumber.trim(),
        ifsc_code: ifscCode.trim().toUpperCase() || null,
        default_import_mapping_id: defMappingId || null,
      });
      setAccounts((prev) => [...prev, created]);
      setSelectedBankId(created.id);
      setAccountName("");
      setBankName("");
      setAccountNumber("");
      setIfscCode("");
      setNotice(`Bank account ${created.account_name} (${created.account_number_masked}) created.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create bank account.");
    }
  };

  const handleReveal = async (bankId: string) => {
    if (!companyId || !canViewSensitive) return;
    setError(null);
    try {
      const res = await apiClient.revealBankAccountNumber(companyId, bankId);
      setRevealedModal({
        accountNumber: res.account_number,
        masked: res.account_number_masked,
        warning: res.warning,
      });
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to reveal account number.");
    }
  };

  const handleCreateChequeBook = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !selectedBankId || !canWrite) return;
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createChequeBook(companyId, selectedBankId, {
        book_name: bookName.trim(),
        series_prefix: seriesPrefix.trim().toUpperCase(),
        start_number: Number(startNum),
        end_number: Number(endNum),
        padding: Number(padding) || 6,
      });
      setBookName("");
      setNotice(`Cheque book '${created.book_name}' (${created.available_count} leaves) created.`);
      await loadCheques(selectedBankId);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to register cheque book.");
    }
  };

  const handleChequeStatus = async (leafId: string, status: "BOUNCED" | "VOID") => {
    if (!companyId || !canWrite) return;
    setError(null);
    try {
      await apiClient.updateChequeLeafStatus(companyId, leafId, {
        status,
        remarks: `Marked ${status} from Cheque Register`,
      });
      await loadCheques(selectedBankId);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to update cheque status.");
    }
  };

  const handleCreateMapping = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canWrite) return;
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createBankImportMapping(companyId, {
        mapping_name: mapName.trim(),
        file_format: mapFmt,
        header_row_index: 1,
        date_column: dateCol.trim(),
        date_format: dateFmt.trim(),
        description_column: descCol.trim(),
        reference_column: refCol.trim() || null,
        debit_column: debitCol.trim() || null,
        credit_column: creditCol.trim() || null,
        amount_column: amtCol.trim() || null,
        dr_cr_column: drcrCol.trim() || null,
        balance_column: balCol.trim() || null,
      });
      setMappings((prev) => [...prev, created]);
      setMapName("");
      setNotice(`Statement import mapping '${created.mapping_name}' saved.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save import mapping.");
    }
  };

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to manage bank accounts, cheques, and import templates.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bank Accounts, Cheque Books & Statement Import Mappings"
        description="Account numbers are encrypted at rest and masked in UI. Explicit decryption requires administrative authorization and is logged in the audit trail."
      />

      {error ? <Alert variant="error" title="Banking Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Success">{notice}</Alert> : null}

      {/* Bank Account Masters */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <CreditCard className="h-4 w-4 text-[var(--lf-accent)]" />
            Company Bank Accounts (Linked to BANK Ledgers)
          </CardTitle>
          <CardDescription>
            Every Bank Account maps directly to an active Accounting Ledger of type BANK.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleCreateAccount} className="grid gap-3 md:grid-cols-4">
            <div>
              <Label htmlFor="ba-ledger">BANK GL Ledger</Label>
              <Select
                id="ba-ledger"
                required
                value={ledgerId}
                onChange={(e) => setLedgerId(e.target.value)}
                disabled={!canWrite}
              >
                <option value="">-- Select BANK Ledger --</option>
                {bankLedgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ba-name">Account Label</Label>
              <Input
                id="ba-name"
                required
                placeholder="HDFC Primary Current"
                value={accountName}
                onChange={(e) => setAccountName(e.target.value)}
                disabled={!canWrite}
              />
            </div>
            <div>
              <Label htmlFor="ba-bank">Bank Name</Label>
              <Input
                id="ba-bank"
                required
                placeholder="HDFC Bank"
                value={bankName}
                onChange={(e) => setBankName(e.target.value)}
                disabled={!canWrite}
              />
            </div>
            <div>
              <Label htmlFor="ba-type">Account Type</Label>
              <Select
                id="ba-type"
                value={accountType}
                onChange={(e) => setAccountType(e.target.value as BankAccountType)}
                disabled={!canWrite}
              >
                <option value="CURRENT">Current Account</option>
                <option value="SAVINGS">Savings Account</option>
                <option value="OD_CC">Overdraft / Cash Credit</option>
                <option value="ESCROW">Escrow</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="ba-num">Account Number (Encrypted at Rest)</Label>
              <Input
                id="ba-num"
                required
                type="password"
                placeholder="50200044881122"
                value={accountNumber}
                onChange={(e) => setAccountNumber(e.target.value)}
                disabled={!canWrite}
              />
            </div>
            <div>
              <Label htmlFor="ba-ifsc">IFSC Code</Label>
              <Input
                id="ba-ifsc"
                placeholder="HDFC0001234"
                maxLength={11}
                value={ifscCode}
                onChange={(e) => setIfscCode(e.target.value.toUpperCase())}
                disabled={!canWrite}
              />
            </div>
            <div>
              <Label htmlFor="ba-map">Default Statement Mapping</Label>
              <Select
                id="ba-map"
                value={defMappingId}
                onChange={(e) => setDefMappingId(e.target.value)}
                disabled={!canWrite}
              >
                <option value="">-- Optional --</option>
                {mappings.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.mapping_name} ({m.file_format})
                  </option>
                ))}
              </Select>
            </div>
            <div className="flex items-end justify-end">
              <Button type="submit" disabled={!canWrite}>
                <Plus className="h-3.5 w-3.5" />
                Add Bank Account
              </Button>
            </div>
          </form>

          <DataTable>
            <TableHead>
              <tr>
                <Th>Account</Th>
                <Th>Bank / IFSC</Th>
                <Th>Masked No.</Th>
                <Th>GL Ledger</Th>
                <Th className="text-right">Book Balance</Th>
                <Th className="text-right">Actions</Th>
              </tr>
            </TableHead>
            <TableBody>
              {accounts.length === 0 ? (
                <tr>
                  <Td colSpan={6} className="py-5 text-center text-[var(--lf-ink-muted)]">
                    No bank accounts registered yet. Create a BANK ledger first, then link it here.
                  </Td>
                </tr>
              ) : (
                accounts.map((a) => (
                  <tr key={a.id}>
                    <Td>
                      <div className="font-medium text-[var(--lf-ink)]">{a.account_name}</div>
                      <div className="text-[11px] text-[var(--lf-ink-muted)]">{a.account_type}</div>
                    </Td>
                    <Td>
                      <div>{a.bank_name}</div>
                      <div className="font-mono-tabular text-[11px] text-[var(--lf-ink-muted)]">
                        {a.ifsc_code ?? "—"}
                      </div>
                    </Td>
                    <Td className="font-mono-tabular">{a.account_number_masked}</Td>
                    <Td className="text-xs">
                      {a.ledger_code} — {a.ledger_name}
                    </Td>
                    <Td className="text-right font-mono-tabular font-semibold">
                      {formatDecimalDisplay(a.book_balance, a.currency_code)}
                    </Td>
                    <Td className="text-right">
                      <div className="flex justify-end gap-1.5">
                        <Button
                          size="sm"
                          variant={selectedBankId === a.id ? "primary" : "secondary"}
                          onClick={() => {
                            setSelectedBankId(a.id);
                            void loadCheques(a.id);
                          }}
                        >
                          Cheques
                        </Button>
                        {canViewSensitive ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => void handleReveal(a.id)}
                          >
                            <Eye className="h-3.5 w-3.5" />
                            Reveal
                          </Button>
                        ) : null}
                      </div>
                    </Td>
                  </tr>
                ))
              )}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>

      {/* Cheque Books & Leaves + Import Mappings */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Cheque Books & Leaf Lifecycle</CardTitle>
            <CardDescription>
              Track sequential cheque leaf status (`AVAILABLE`, `ISSUED`, `CLEARED`, `BOUNCED`,
              `VOID`).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleCreateChequeBook} className="grid grid-cols-5 gap-2">
              <Input
                required
                placeholder="Book Q1"
                value={bookName}
                onChange={(e) => setBookName(e.target.value)}
                disabled={!selectedBankId || !canWrite}
              />
              <Input
                placeholder="Prefix"
                value={seriesPrefix}
                onChange={(e) => setSeriesPrefix(e.target.value.toUpperCase())}
                disabled={!selectedBankId || !canWrite}
              />
              <Input
                required
                type="number"
                placeholder="Start"
                value={startNum}
                onChange={(e) => setStartNum(e.target.value)}
                disabled={!selectedBankId || !canWrite}
              />
              <Input
                required
                type="number"
                placeholder="End"
                value={endNum}
                onChange={(e) => setEndNum(e.target.value)}
                disabled={!selectedBankId || !canWrite}
              />
              <div className="flex gap-1">
                <Input
                  type="number"
                  min={4}
                  max={10}
                  value={padding}
                  onChange={(e) => setPadding(e.target.value)}
                  title="Zero padding digits"
                />
                <Button type="submit" size="sm" disabled={!selectedBankId || !canWrite}>
                  Add
                </Button>
              </div>
            </form>

            {chequeBooks.length > 0 ? (
              <div className="space-y-1 text-xs">
                {chequeBooks.map((b) => (
                  <div key={b.id} className="flex items-center justify-between">
                    <span>
                      <strong>{b.book_name}</strong> ({b.start_number}–{b.end_number})
                    </span>
                    <span className="font-mono-tabular text-[var(--lf-ink-muted)]">
                      Avail {b.available_count} | Issued {b.issued_count} | Cleared {b.cleared_count}
                    </span>
                  </div>
                ))}
              </div>
            ) : null}

            <DataTable>
              <TableHead>
                <tr>
                  <Th>Cheque No</Th>
                  <Th>Status</Th>
                  <Th>Payee / Amount</Th>
                  <Th className="text-right">Action</Th>
                </tr>
              </TableHead>
              <TableBody>
                {chequeLeaves.slice(0, 15).map((l) => (
                  <tr key={l.id}>
                    <Td className="font-mono-tabular font-medium">{l.cheque_number}</Td>
                    <Td>
                      <Badge
                        variant={
                          l.status === "CLEARED"
                            ? "success"
                            : l.status === "BOUNCED" || l.status === "VOID"
                              ? "danger"
                              : l.status === "ISSUED"
                                ? "warning"
                                : "neutral"
                        }
                      >
                        {l.status}
                      </Badge>
                    </Td>
                    <Td className="text-xs">
                      {l.payee_name ? `${l.payee_name} (${l.amount ?? ""})` : "—"}
                    </Td>
                    <Td className="text-right">
                      {l.status === "AVAILABLE" && canWrite ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void handleChequeStatus(l.id, "VOID")}
                        >
                          Void
                        </Button>
                      ) : l.status === "ISSUED" && canWrite ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void handleChequeStatus(l.id, "BOUNCED")}
                        >
                          Bounce
                        </Button>
                      ) : (
                        "—"
                      )}
                    </Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <FileSpreadsheet className="h-4 w-4 text-[var(--lf-accent)]" />
              Configurable Statement Import Mappings
            </CardTitle>
            <CardDescription>
              Map bank-specific CSV / TSV / XLSX headers cleanly (Split Debit/Credit OR Amount +
              Dr/Cr).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleCreateMapping} className="grid grid-cols-3 gap-2">
              <Input
                required
                placeholder="Mapping Name"
                value={mapName}
                onChange={(e) => setMapName(e.target.value)}
              />
              <Select
                value={mapFmt}
                onChange={(e) => setMapFmt(e.target.value as StatementFileFormat)}
              >
                <option value="CSV">CSV</option>
                <option value="XLSX">XLSX</option>
                <option value="TSV">TSV</option>
              </Select>
              <Input
                required
                placeholder="Date Format (%Y-%m-%d)"
                value={dateFmt}
                onChange={(e) => setDateFmt(e.target.value)}
              />
              <Input
                required
                placeholder="Date Col"
                value={dateCol}
                onChange={(e) => setDateCol(e.target.value)}
              />
              <Input
                required
                placeholder="Description Col"
                value={descCol}
                onChange={(e) => setDescCol(e.target.value)}
              />
              <Input
                placeholder="Reference Col"
                value={refCol}
                onChange={(e) => setRefCol(e.target.value)}
              />
              <Input
                placeholder="Debit Col"
                value={debitCol}
                onChange={(e) => setDebitCol(e.target.value)}
              />
              <Input
                placeholder="Credit Col"
                value={creditCol}
                onChange={(e) => setCreditCol(e.target.value)}
              />
              <Input
                placeholder="Balance Col"
                value={balCol}
                onChange={(e) => setBalCol(e.target.value)}
              />
              <Input
                placeholder="Single Amt Col (Alt)"
                value={amtCol}
                onChange={(e) => setAmtCol(e.target.value)}
              />
              <Input
                placeholder="Dr/Cr Col (Alt)"
                value={drcrCol}
                onChange={(e) => setDrcrCol(e.target.value)}
              />
              <Button type="submit" size="sm" disabled={!canWrite}>
                Save Map
              </Button>
            </form>

            <DataTable>
              <TableHead>
                <tr>
                  <Th>Mapping</Th>
                  <Th>Format</Th>
                  <Th>Columns</Th>
                </tr>
              </TableHead>
              <TableBody>
                {mappings.map((m) => (
                  <tr key={m.id}>
                    <Td className="font-medium">{m.mapping_name}</Td>
                    <Td>{m.file_format}</Td>
                    <Td className="text-[11px] text-[var(--lf-ink-muted)]">
                      {m.date_column} | {m.debit_column ? `${m.debit_column}/${m.credit_column}` : `${m.amount_column}/${m.dr_cr_column}`}
                    </Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      </div>

      <Dialog
        open={revealedModal !== null}
        onClose={() => setRevealedModal(null)}
        title="Decrypted Bank Account Number"
      >
        {revealedModal ? (
          <div className="space-y-3">
            <Alert variant="info" title="Security Audit Notice">
              <div className="flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 shrink-0" />
                <span>{revealedModal.warning}</span>
              </div>
            </Alert>
            <div className="rounded border border-[var(--lf-border)] bg-[var(--lf-surface-muted)] p-3 font-mono-tabular text-sm">
              {revealedModal.accountNumber}
            </div>
          </div>
        ) : null}
      </Dialog>
    </div>
  );
}
