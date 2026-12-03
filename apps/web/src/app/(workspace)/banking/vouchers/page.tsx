"use client";

import * as React from "react";
import Link from "next/link";
import { Send, Wallet } from "lucide-react";
import {
  formatDecimalDisplay,
  type BankAccountSummary,
  type BankBookTransactionRow,
  type ChequeLeafRow,
  type CostCentre,
  type LedgerSummary,
  type PaymentMode,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function BankingVouchersPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const canWrite = hasPermission("banking:write");

  const [accounts, setAccounts] = React.useState<BankAccountSummary[]>([]);
  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [costCentres, setCostCentres] = React.useState<CostCentre[]>([]);
  const [selectedBankId, setSelectedBankId] = React.useState("");
  const [leaves, setLeaves] = React.useState<ChequeLeafRow[]>([]);
  const [bookTxns, setBookTxns] = React.useState<BankBookTransactionRow[]>([]);

  const [voucherType, setVoucherType] = React.useState<"PAYMENT" | "RECEIPT" | "CONTRA">("PAYMENT");
  const [voucherDate, setVoucherDate] = React.useState(
    context?.active_financial_year?.start_date ?? "2026-04-01"
  );
  const [bankOrCashLedgerId, setBankOrCashLedgerId] = React.useState("");
  const [contraLedgerId, setContraLedgerId] = React.useState("");
  const [amount, setAmount] = React.useState("0.00");
  const [paymentMode, setPaymentMode] = React.useState<PaymentMode>("NEFT");
  const [chequeLeafId, setChequeLeafId] = React.useState("");
  const [instrumentNo, setInstrumentNo] = React.useState("");
  const [utrRef, setUtrRef] = React.useState("");
  const [counterparty, setCounterparty] = React.useState("");
  const [narration, setNarration] = React.useState("");
  const [costCentreId, setCostCentreId] = React.useState("");

  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const loadAccountActivity = React.useCallback(
    async (bankId: string) => {
      if (!companyId || !bankId) return;
      const [availLeaves, txns] = await Promise.all([
        apiClient.listChequeLeaves(companyId, bankId, "AVAILABLE"),
        apiClient.listBankBookTransactions(companyId, bankId, false),
      ]);
      setLeaves(availLeaves);
      setBookTxns(txns);
    },
    [companyId]
  );

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [acctList, ledRes, ccList] = await Promise.all([
        apiClient.listBankAccounts(companyId),
        apiClient.listLedgers(companyId, { page: 1, page_size: 200, status: "ACTIVE" }),
        apiClient.listCostCentres(companyId),
      ]);
      setAccounts(acctList);
      setLedgers(ledRes.items);
      setCostCentres(ccList);
      const nextBank = selectedBankId || acctList[0]?.id || "";
      if (nextBank) {
        setSelectedBankId(nextBank);
        const matchAcct = acctList.find((a) => a.id === nextBank);
        if (matchAcct && !bankOrCashLedgerId) {
          setBankOrCashLedgerId(matchAcct.ledger_id);
        }
        await loadAccountActivity(nextBank);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load banking vouchers.");
    }
  }, [companyId, selectedBankId, bankOrCashLedgerId, loadAccountActivity]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const treasuryLedgers = React.useMemo(
    () => ledgers.filter((l) => l.ledger_type === "BANK" || l.ledger_type === "CASH"),
    [ledgers]
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canWrite) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createBankingVoucher(companyId, {
        financial_year_id: context?.active_financial_year?.id ?? undefined,
        voucher_type: voucherType,
        voucher_date: voucherDate,
        bank_or_cash_ledger_id: bankOrCashLedgerId,
        contra_ledger_id: contraLedgerId,
        amount: amount.trim(),
        payment_mode: paymentMode,
        cheque_leaf_id: paymentMode === "CHEQUE" && chequeLeafId ? chequeLeafId : null,
        instrument_number: instrumentNo.trim() || null,
        utr_reference: utrRef.trim() || null,
        counterparty_name: counterparty.trim() || null,
        cost_centre_id: costCentreId || null,
        narration: narration.trim(),
        post_immediately: true,
      });
      setNotice(
        `Posted ${created.voucher_type} voucher ${created.voucher_number ?? ""} atomically.`
      );
      setAmount("0.00");
      setInstrumentNo("");
      setUtrRef("");
      setChequeLeafId("");
      setNarration("");
      if (selectedBankId) await loadAccountActivity(selectedBankId);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to post voucher.");
    } finally {
      setSubmitting(false);
    }
  };

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to post Cash &amp; Bank vouchers.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cash & Bank Vouchers with Instrument & Cheque Tracking"
        description="Post Payment, Receipt, and Contra vouchers directly into the General Ledger while reserving sequential cheque leaves and tracking UTR/NEFT/UPI references."
      />

      {error ? <Alert variant="error" title="Voucher Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Posted">{notice}</Alert> : null}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Wallet className="h-4 w-4 text-[var(--lf-accent)]" />
            Post Cash / Bank Voucher
          </CardTitle>
          <CardDescription>
            For Contra transfers, select Receiving Cash/Bank Ledger as primary and Source Cash/Bank
            Ledger as Contra.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="grid gap-4 md:grid-cols-4">
            <div>
              <Label htmlFor="bv-type">Voucher Type</Label>
              <Select
                id="bv-type"
                value={voucherType}
                onChange={(e) =>
                  setVoucherType(e.target.value as "PAYMENT" | "RECEIPT" | "CONTRA")
                }
              >
                <option value="PAYMENT">Payment (Outflow)</option>
                <option value="RECEIPT">Receipt (Inflow)</option>
                <option value="CONTRA">Contra (Bank/Cash Transfer)</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="bv-date">Voucher Date</Label>
              <Input
                id="bv-date"
                type="date"
                required
                value={voucherDate}
                onChange={(e) => setVoucherDate(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="bv-bank">Primary Bank / Cash Ledger</Label>
              <Select
                id="bv-bank"
                required
                value={bankOrCashLedgerId}
                onChange={(e) => {
                  setBankOrCashLedgerId(e.target.value);
                  const matchedAcct = accounts.find((a) => a.ledger_id === e.target.value);
                  if (matchedAcct) {
                    setSelectedBankId(matchedAcct.id);
                    void loadAccountActivity(matchedAcct.id);
                  }
                }}
              >
                <option value="">-- Select Bank/Cash Ledger --</option>
                {treasuryLedgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name} ({l.ledger_type})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="bv-contra">
                {voucherType === "CONTRA" ? "Source Bank / Cash Ledger" : "Party / Expense Ledger"}
              </Label>
              <Select
                id="bv-contra"
                required
                value={contraLedgerId}
                onChange={(e) => setContraLedgerId(e.target.value)}
              >
                <option value="">-- Select Ledger --</option>
                {(voucherType === "CONTRA" ? treasuryLedgers : ledgers).map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </Select>
            </div>

            <div>
              <Label htmlFor="bv-amt">Amount</Label>
              <Input
                id="bv-amt"
                required
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="bv-mode">Payment Mode</Label>
              <Select
                id="bv-mode"
                value={paymentMode}
                onChange={(e) => setPaymentMode(e.target.value as PaymentMode)}
              >
                <option value="NEFT">NEFT</option>
                <option value="RTGS">RTGS</option>
                <option value="IMPS">IMPS</option>
                <option value="UPI">UPI</option>
                <option value="CHEQUE">Cheque</option>
                <option value="ACH">ACH / NACH</option>
                <option value="CARD">Corporate Card</option>
                <option value="CASH">Cash</option>
                <option value="BANK_CHARGES">Bank Charges</option>
                <option value="INTEREST">Interest</option>
              </Select>
            </div>

            {paymentMode === "CHEQUE" && voucherType === "PAYMENT" ? (
              <div>
                <Label htmlFor="bv-chq">Issue Registered Cheque Leaf</Label>
                <Select
                  id="bv-chq"
                  value={chequeLeafId}
                  onChange={(e) => setChequeLeafId(e.target.value)}
                >
                  <option value="">-- Optional Manual No. --</option>
                  {leaves.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.cheque_number}
                    </option>
                  ))}
                </Select>
              </div>
            ) : (
              <div>
                <Label htmlFor="bv-instr">Instrument / Cheque No.</Label>
                <Input
                  id="bv-instr"
                  placeholder="Optional reference"
                  value={instrumentNo}
                  onChange={(e) => setInstrumentNo(e.target.value)}
                />
              </div>
            )}

            <div>
              <Label htmlFor="bv-utr">UTR / Bank Transaction Ref</Label>
              <Input
                id="bv-utr"
                placeholder="HDFCR52026..."
                value={utrRef}
                onChange={(e) => setUtrRef(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="bv-party">Payee / Counterparty Name</Label>
              <Input
                id="bv-party"
                placeholder="Counterparty"
                value={counterparty}
                onChange={(e) => setCounterparty(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="bv-cc">Cost Centre (Optional)</Label>
              <Select
                id="bv-cc"
                value={costCentreId}
                onChange={(e) => setCostCentreId(e.target.value)}
              >
                <option value="">-- None --</option>
                {costCentres.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="md:col-span-2 flex items-end gap-2">
              <div className="flex-1">
                <Label htmlFor="bv-narr">Narration</Label>
                <Input
                  id="bv-narr"
                  required
                  placeholder="Payment narration / invoice reference"
                  value={narration}
                  onChange={(e) => setNarration(e.target.value)}
                />
              </div>
              <Button type="submit" disabled={!canWrite || submitting}>
                <Send className="h-3.5 w-3.5" />
                {submitting ? "Posting..." : "Post Voucher"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="text-sm">Bank Book &amp; Payment Reference Register</CardTitle>
            <CardDescription>Live reconciliation status per posted bank journal line.</CardDescription>
          </div>
          <div className="w-64">
            <Select
              value={selectedBankId}
              onChange={(e) => {
                setSelectedBankId(e.target.value);
                void loadAccountActivity(e.target.value);
              }}
            >
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.account_name} ({a.account_number_masked})
                </option>
              ))}
            </Select>
          </div>
        </CardHeader>
        <CardContent>
          <DataTable>
            <TableHead>
              <tr>
                <Th>Date</Th>
                <Th>Voucher</Th>
                <Th>Mode / Ref</Th>
                <Th>Direction</Th>
                <Th className="text-right">Amount</Th>
                <Th className="text-right">Reconciled</Th>
                <Th>Status</Th>
              </tr>
            </TableHead>
            <TableBody>
              {bookTxns.length === 0 ? (
                <tr>
                  <Td colSpan={7} className="py-5 text-center text-[var(--lf-ink-muted)]">
                    No posted transactions for this bank account yet.
                  </Td>
                </tr>
              ) : (
                bookTxns.map((b) => {
                  const fullyCleared = Number(b.remaining_amount) === 0;
                  return (
                    <tr key={b.journal_entry_id}>
                      <Td className="font-mono-tabular">{b.posting_date}</Td>
                      <Td>
                        <Link
                          href={`/vouchers/${b.voucher_id}`}
                          className="font-mono-tabular font-medium text-[var(--lf-accent)] underline"
                        >
                          {b.voucher_number ?? b.voucher_type}
                        </Link>
                      </Td>
                      <Td className="text-xs">
                        {b.payment_mode ?? "BOOK"} · {b.instrument_number ?? b.utr_reference ?? "—"}
                      </Td>
                      <Td>
                        <Badge variant={b.direction === "DEBIT" ? "success" : "warning"}>
                          {b.direction === "DEBIT" ? "DEPOSIT (Dr)" : "PAYMENT (Cr)"}
                        </Badge>
                      </Td>
                      <Td className="text-right font-mono-tabular font-semibold">
                        {formatDecimalDisplay(b.amount, "INR")}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatDecimalDisplay(b.reconciled_amount, "INR")}
                      </Td>
                      <Td>
                        <Badge variant={fullyCleared ? "success" : "neutral"}>
                          {fullyCleared ? "CLEARED" : "OUTSTANDING"}
                        </Badge>
                      </Td>
                    </tr>
                  );
                })
              )}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>
    </div>
  );
}
