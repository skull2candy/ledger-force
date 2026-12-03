"use client";

import * as React from "react";
import { AlertTriangle, CheckCircle2, Download, FileCheck2, Landmark, RefreshCw } from "lucide-react";
import {
  formatDecimalDisplay,
  type LedgerSummary,
  type TdsChallanSummary,
  type TdsQuarter,
  type TdsReturnForm,
  type TdsReturnSummaryResponse,
  type TdsTaxType,
  type TdsTransactionSummary,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

function fmt(val: string): string {
  return formatDecimalDisplay(val, "INR");
}

function downloadJson(filename: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export default function TdsChallansReturnsPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const activeFyId = context?.active_financial_year?.id ?? "";
  const canPost = hasPermission("tds:post");

  const [pendingTxns, setPendingTxns] = React.useState<TdsTransactionSummary[]>([]);
  const [bankLedgers, setBankLedgers] = React.useState<LedgerSummary[]>([]);
  const [challans, setChallans] = React.useState<TdsChallanSummary[]>([]);
  const [retData, setRetData] = React.useState<TdsReturnSummaryResponse | null>(null);

  // Challan form
  const [chTaxType, setChTaxType] = React.useState<TdsTaxType>("TDS");
  const [chSection, setChSection] = React.useState("194C");
  const [bsrCode, setBsrCode] = React.useState("0210456");
  const [cinNo, setCinNo] = React.useState("");
  const [depositDate, setDepositDate] = React.useState(
    context?.active_financial_year?.start_date ?? "2026-05-07"
  );
  const [bankLid, setBankLid] = React.useState("");
  const [interestAmt, setInterestAmt] = React.useState("0.00");
  const [feeAmt, setFeeAmt] = React.useState("0.00");
  const [selectedTxnIds, setSelectedTxnIds] = React.useState<string[]>([]);

  // Return filter
  const [quarter, setQuarter] = React.useState<TdsQuarter>("Q1");
  const [formType, setFormType] = React.useState<TdsReturnForm>("26Q");

  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [paying, setPaying] = React.useState(false);

  const loadReturns = React.useCallback(async () => {
    if (!companyId || !activeFyId) return;
    const res = await apiClient.getTdsReturns(companyId, activeFyId, quarter, formType);
    setRetData(res);
  }, [companyId, activeFyId, quarter, formType]);

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [txnList, ledPage, chList] = await Promise.all([
        apiClient.listTdsTransactions(companyId),
        apiClient.listLedgers(companyId, { page: 1, page_size: 200, status: "ACTIVE" }),
        apiClient.listTdsChallans(companyId),
      ]);
      setPendingTxns(
        txnList.filter(
          (t) =>
            t.status !== "REVERSED" &&
            Number(t.total_tax) > Number(t.deposited_amount)
        )
      );
      setBankLedgers(
        ledPage.items.filter((l) => l.ledger_type === "BANK" || l.ledger_type === "CASH")
      );
      setChallans(chList);
      await loadReturns();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load challans/returns.");
    }
  }, [companyId, loadReturns]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const filteredPending = React.useMemo(
    () => pendingTxns.filter((t) => t.tax_type === chTaxType),
    [pendingTxns, chTaxType]
  );

  const handlePayChallan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canPost || selectedTxnIds.length === 0) return;
    setPaying(true);
    setError(null);
    setNotice(null);
    try {
      const allocations = selectedTxnIds.map((id) => {
        const txn = filteredPending.find((t) => t.id === id);
        const rem = txn
          ? (Number(txn.total_tax) - Number(txn.deposited_amount)).toFixed(4)
          : "0";
        return { tds_transaction_id: id, allocated_amount: rem };
      });
      const created = await apiClient.createTdsChallan(companyId, {
        financial_year_id: activeFyId || undefined,
        tax_type: chTaxType,
        section_code: chSection.trim().toUpperCase(),
        bsr_code: bsrCode.trim(),
        challan_serial_no: cinNo.trim(),
        deposit_date: depositDate,
        bank_ledger_id: bankLid,
        interest_amount: interestAmt.trim() || "0.00",
        late_fee_amount: feeAmt.trim() || "0.00",
        allocations,
        pay_immediately: true,
      });
      setSelectedTxnIds([]);
      setCinNo("");
      setNotice(
        `Challan ${created.challan_number} paid (${fmt(created.total_amount)}) and GL Payment posted.`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Challan payment failed.");
    } finally {
      setPaying(false);
    }
  };

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to manage TDS/TCS challans and quarterly return working papers.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-[var(--lf-ink)]">
          Challan Deposits, Form 26Q/27Q/27EQ Return Prep &amp; Certificates
        </h1>
        <p className="text-xs text-[var(--lf-ink-muted)]">
          Allocate deductions to bank challans, reconcile payable liability against the General
          Ledger, and inspect quarterly certificate readiness &amp; exceptions.
        </p>
      </div>

      {error ? <Alert variant="error" title="Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Deposited">{notice}</Alert> : null}

      {/* Challan Recording & Payment */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Landmark className="h-4 w-4 text-[var(--lf-accent)]" />
            Record &amp; Pay Government Challan
          </CardTitle>
          <CardDescription>
            Select unpaid deductions below, enter BSR Code + CIN serial, and post atomic GL
            Payment.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handlePayChallan} className="grid gap-3 md:grid-cols-4">
            <div>
              <Label htmlFor="ch-type">Tax Type</Label>
              <Select
                id="ch-type"
                value={chTaxType}
                onChange={(e) => {
                  setChTaxType(e.target.value as TdsTaxType);
                  setSelectedTxnIds([]);
                }}
              >
                <option value="TDS">TDS</option>
                <option value="TCS">TCS</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="ch-sec">Section Code</Label>
              <Input
                id="ch-sec"
                required
                value={chSection}
                onChange={(e) => setChSection(e.target.value.toUpperCase())}
              />
            </div>
            <div>
              <Label htmlFor="ch-bsr">BSR Code (7 digits)</Label>
              <Input
                id="ch-bsr"
                required
                maxLength={7}
                value={bsrCode}
                onChange={(e) => setBsrCode(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="ch-cin">Challan Serial (CIN)</Label>
              <Input
                id="ch-cin"
                required
                placeholder="00912"
                value={cinNo}
                onChange={(e) => setCinNo(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="ch-date">Deposit Date</Label>
              <Input
                id="ch-date"
                type="date"
                required
                value={depositDate}
                onChange={(e) => setDepositDate(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="ch-bank">Bank / Cash Payment Ledger</Label>
              <Select
                id="ch-bank"
                required
                value={bankLid}
                onChange={(e) => setBankLid(e.target.value)}
              >
                <option value="">-- Select Bank --</option>
                {bankLedgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ch-int">Interest (u/s 201(1A))</Label>
              <Input
                id="ch-int"
                value={interestAmt}
                onChange={(e) => setInterestAmt(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="ch-fee">Late Fee (u/s 234E)</Label>
              <Input
                id="ch-fee"
                value={feeAmt}
                onChange={(e) => setFeeAmt(e.target.value)}
              />
            </div>

            <div className="md:col-span-4">
              <DataTable>
                <TableHead>
                  <tr>
                    <Th></Th>
                    <Th>Deduction No</Th>
                    <Th>Party / PAN</Th>
                    <Th>Section</Th>
                    <Th className="text-right">Pending Tax</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {filteredPending.length === 0 ? (
                    <tr>
                      <Td colSpan={5} className="py-4 text-center text-[var(--lf-ink-muted)]">
                        No unpaid {chTaxType} deductions pending deposit.
                      </Td>
                    </tr>
                  ) : (
                    filteredPending.map((t) => {
                      const pend = (Number(t.total_tax) - Number(t.deposited_amount)).toFixed(2);
                      return (
                        <tr key={t.id}>
                          <Td>
                            <input
                              type="checkbox"
                              checked={selectedTxnIds.includes(t.id)}
                              onChange={(e) =>
                                setSelectedTxnIds((prev) =>
                                  e.target.checked
                                    ? [...prev, t.id]
                                    : prev.filter((id) => id !== t.id)
                                )
                              }
                            />
                          </Td>
                          <Td className="font-mono-tabular font-medium">{t.deduction_number}</Td>
                          <Td>
                            {t.party_name} ({t.party_pan ?? "NO PAN"})
                          </Td>
                          <Td className="font-mono-tabular">{t.section_code}</Td>
                          <Td className="text-right font-mono-tabular font-semibold">{fmt(pend)}</Td>
                        </tr>
                      );
                    })
                  )}
                </TableBody>
              </DataTable>
            </div>

            <div className="md:col-span-4 flex justify-end">
              <Button
                type="submit"
                disabled={!canPost || paying || selectedTxnIds.length === 0}
              >
                <Landmark className="h-3.5 w-3.5" />
                {paying
                  ? "Posting Challan..."
                  : `Pay Challan (${selectedTxnIds.length} selected)`}
              </Button>
            </div>
          </form>

          {challans.length > 0 ? (
            <DataTable>
              <TableHead>
                <tr>
                  <Th>Challan No</Th>
                  <Th>Date / Qtr</Th>
                  <Th>BSR / CIN</Th>
                  <Th className="text-right">Tax</Th>
                  <Th className="text-right">Total Paid</Th>
                  <Th>Status</Th>
                </tr>
              </TableHead>
              <TableBody>
                {challans.map((c) => (
                  <tr key={c.id}>
                    <Td className="font-mono-tabular font-medium">{c.challan_number}</Td>
                    <Td className="font-mono-tabular">
                      {c.deposit_date} ({c.quarter})
                    </Td>
                    <Td className="font-mono-tabular">
                      {c.bsr_code} / {c.challan_serial_no}
                    </Td>
                    <Td className="text-right font-mono-tabular">{fmt(c.tax_amount)}</Td>
                    <Td className="text-right font-mono-tabular font-semibold">
                      {fmt(c.total_amount)}
                    </Td>
                    <Td>
                      <Badge variant={c.status === "PAID" ? "success" : "warning"}>
                        {c.status}
                      </Badge>
                    </Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>
          ) : null}
        </CardContent>
      </Card>

      {/* Quarterly Return Prep, Certificates & GL Reconciliation */}
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2 text-sm">
              <FileCheck2 className="h-4 w-4 text-[var(--lf-accent)]" />
              Quarterly Return Prep (26Q / 27Q / 27EQ) &amp; Form 16A/27D Certificates
            </CardTitle>
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <Select
              value={quarter}
              onChange={(e) => setQuarter(e.target.value as TdsQuarter)}
            >
              <option value="Q1">Q1 (Apr–Jun)</option>
              <option value="Q2">Q2 (Jul–Sep)</option>
              <option value="Q3">Q3 (Oct–Dec)</option>
              <option value="Q4">Q4 (Jan–Mar)</option>
            </Select>
            <Select
              value={formType}
              onChange={(e) => setFormType(e.target.value as TdsReturnForm)}
            >
              <option value="26Q">Form 26Q (Resident TDS)</option>
              <option value="27Q">Form 27Q (Non-Resident TDS)</option>
              <option value="27EQ">Form 27EQ (TCS)</option>
              <option value="24Q">Form 24Q</option>
            </Select>
            <Button size="sm" onClick={() => void loadReturns()}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
            {retData ? (
              <Button
                size="sm"
                variant="secondary"
                onClick={() => downloadJson(`tds_${formType}_${quarter}.json`, retData)}
              >
                <Download className="h-3.5 w-3.5" />
                JSON
              </Button>
            ) : null}
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {retData ? (
            <>
              <Alert variant="info" title="Compliance & TRACES Verification Notice">
                {retData.compliance_notice}
              </Alert>

              <div className="grid gap-3 md:grid-cols-4 text-xs">
                <div className="rounded border border-[var(--lf-border)] p-3">
                  <p className="text-[11px] uppercase text-[var(--lf-ink-subtle)]">
                    Qtr Tax Deducted
                  </p>
                  <p className="mt-1 text-base font-semibold font-mono-tabular">
                    {fmt(retData.total_tax_deducted)}
                  </p>
                </div>
                <div className="rounded border border-[var(--lf-border)] p-3">
                  <p className="text-[11px] uppercase text-[var(--lf-ink-subtle)]">
                    Qtr Deposited
                  </p>
                  <p className="mt-1 text-base font-semibold font-mono-tabular">
                    {fmt(retData.total_tax_deposited)}
                  </p>
                </div>
                <div className="rounded border border-[var(--lf-border)] p-3">
                  <p className="text-[11px] uppercase text-[var(--lf-ink-subtle)]">
                    GL Liability Balance
                  </p>
                  <p className="mt-1 text-base font-semibold font-mono-tabular">
                    {fmt(retData.gl_liability_balance)}
                  </p>
                </div>
                <div className="rounded border border-[var(--lf-border)] p-3 flex items-center justify-between">
                  <div>
                    <p className="text-[11px] uppercase text-[var(--lf-ink-subtle)]">
                      Register ↔ GL Tie-Out
                    </p>
                    <div className="mt-1">
                      <Badge variant={retData.gl_reconciled ? "success" : "danger"}>
                        {retData.gl_reconciled ? (
                          <>
                            <CheckCircle2 className="h-3 w-3" /> Reconciled (0.00 Diff)
                          </>
                        ) : (
                          <>
                            <AlertTriangle className="h-3 w-3" /> Diff: {fmt(retData.gl_difference)}
                          </>
                        )}
                      </Badge>
                    </div>
                  </div>
                </div>
              </div>

              {retData.exceptions.length > 0 ? (
                <Alert variant="error" title={`Filing & Certificate Exceptions (${retData.exceptions.length})`}>
                  <ul className="mt-1 list-disc pl-4 space-y-1">
                    {retData.exceptions.map((ex, i) => (
                      <li key={`${ex.deduction_number}-${i}`}>
                        <strong>{ex.deduction_number}</strong> [{ex.exception_code}]: {ex.detail}
                      </li>
                    ))}
                  </ul>
                </Alert>
              ) : null}

              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Deduction No</Th>
                    <Th>Party / PAN</Th>
                    <Th>Section</Th>
                    <Th className="text-right">Taxable</Th>
                    <Th className="text-right">Tax</Th>
                    <Th>Challan BSR / CIN</Th>
                    <Th>Form 16A / 27D</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {retData.deductee_rows.length === 0 ? (
                    <tr>
                      <Td colSpan={7} className="py-5 text-center text-[var(--lf-ink-muted)]">
                        No {formType} records for {quarter}.
                      </Td>
                    </tr>
                  ) : (
                    retData.deductee_rows.map((r, idx) => (
                      <tr key={`${String(r.deduction_number)}-${idx}`}>
                        <Td className="font-mono-tabular font-medium">
                          {String(r.deduction_number)}
                        </Td>
                        <Td>
                          <div>{String(r.party_name)}</div>
                          <div className="font-mono-tabular text-[11px] text-[var(--lf-ink-muted)]">
                            {String(r.party_pan ?? "NO PAN")}
                          </div>
                        </Td>
                        <Td className="font-mono-tabular">{String(r.section_code)}</Td>
                        <Td className="text-right font-mono-tabular">
                          {fmt(r.taxable_base as string)}
                        </Td>
                        <Td className="text-right font-mono-tabular font-semibold">
                          {fmt(r.total_tax as string)}
                        </Td>
                        <Td className="text-xs font-mono-tabular">
                          {(r.challan_refs as string[])?.join(", ") || "Pending"}
                        </Td>
                        <Td>
                          <Badge variant={r.certificate_ready ? "success" : "warning"}>
                            {r.certificate_ready ? "Certificate Ready" : "Blocked / Pending"}
                          </Badge>
                        </Td>
                      </tr>
                    ))
                  )}
                </TableBody>
              </DataTable>
            </>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
