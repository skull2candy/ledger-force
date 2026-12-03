"use client";

import * as React from "react";
import Link from "next/link";
import {
  CheckCircle2,
  CreditCard,
  FileText,
  Play,
  Printer,
  RotateCcw,
  ShieldAlert,
} from "lucide-react";
import {
  formatDecimalDisplay,
  type LedgerSummary,
  type PayrollReconciliationResponse,
  type PayrollRunLine,
  type PayrollRunSummary,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function PayrollRunsPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const fyId = context?.active_financial_year?.id ?? "";
  const currency = context?.active_company?.base_currency ?? "INR";
  const fyStart = context?.active_financial_year?.start_date ?? "2026-04-01";

  const canWrite = hasPermission("payroll:write");
  const canApprove = hasPermission("payroll:approve");
  const canPost = hasPermission("payroll:post");
  const canPay = hasPermission("payroll:pay");

  const [runs, setRuns] = React.useState<PayrollRunSummary[]>([]);
  const [recon, setRecon] = React.useState<PayrollReconciliationResponse | null>(null);
  const [bankLedgers, setBankLedgers] = React.useState<LedgerSummary[]>([]);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const [periodStart, setPeriodStart] = React.useState(fyStart);
  const [periodEnd, setPeriodEnd] = React.useState("2026-04-30");
  const [postingDate, setPostingDate] = React.useState("2026-04-30");
  const [notes, setNotes] = React.useState("");
  const [selectedRunId, setSelectedRunId] = React.useState("");
  const [activePayslip, setActivePayslip] = React.useState<PayrollRunLine | null>(null);

  // Payment form state
  const [payBankId, setPayBankId] = React.useState("");
  const [payDate, setPayDate] = React.useState("2026-05-02");
  const [payRef, setPayRef] = React.useState("");

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [runList, reconRes, ledPage] = await Promise.all([
        apiClient.listPayrollRuns(companyId),
        apiClient.getPayrollReconciliation(companyId),
        apiClient.listLedgers(companyId, { page_size: 200 }),
      ]);
      setRuns(runList);
      setRecon(reconRes);
      setBankLedgers(
        ledPage.items.filter((l) => l.ledger_type === "BANK" || l.ledger_type === "CASH")
      );
      if (runList.length > 0 && !selectedRunId) {
        setSelectedRunId(runList[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load payroll runs.");
    }
  }, [companyId, selectedRunId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCalculateRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createPayrollRun(companyId, {
        financial_year_id: fyId || undefined,
        pay_period_start: periodStart,
        pay_period_end: periodEnd,
        posting_date: postingDate,
        notes: notes.trim() || null,
      });
      setSelectedRunId(created.id);
      setNotice(`Calculated Payroll Run ${created.run_number}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to calculate payroll run.");
    }
  };

  const handleApproveRun = async (runId: string) => {
    if (!companyId) return;
    setError(null);
    try {
      await apiClient.approvePayrollRun(companyId, runId);
      setNotice("Payroll run approved for GL posting.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to approve run.");
    }
  };

  const handlePostRun = async (runId: string) => {
    if (!companyId) return;
    setError(null);
    try {
      const posted = await apiClient.postPayrollRun(companyId, runId);
      setNotice(`Posted GL Payroll Journal for ${posted.run_number}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to post payroll run.");
    }
  };

  const handleReverseRun = async (runId: string) => {
    if (!companyId) return;
    setError(null);
    try {
      await apiClient.reversePayrollRun(companyId, runId, "Payroll correction reversal");
      setNotice("Payroll run and GL voucher reversed.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to reverse run.");
    }
  };

  const handlePayLiability = async (liabilityId: string, balanceDue: string) => {
    if (!companyId) return;
    setError(null);
    try {
      await apiClient.payPayrollLiability(companyId, liabilityId, {
        payment_date: payDate,
        bank_ledger_id: payBankId || null,
        amount: balanceDue,
        payment_reference: payRef.trim() || null,
      });
      setNotice(`Recorded payment voucher for ${balanceDue}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to pay liability.");
    }
  };

  const selectedRun = runs.find((r) => r.id === selectedRunId) ?? null;

  if (!context?.active_company) {
    return (
      <Alert variant="warning">
        Select an active company to run Payroll &amp; generate Payslips.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-[var(--lf-ink)]">
            Payroll Runs, Payslips, Liabilities &amp; GL Settlement
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Prorated earnings, configurable EPF/ESI/PT/TDS deductions, atomic Cost Centre GL postings &amp; Payment Vouchers.
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/payroll/employees">
            <Button variant="secondary" size="sm">
              Employees &amp; Statutory Rules
            </Button>
          </Link>
          <Link href="/payroll/attendance-leave">
            <Button variant="secondary" size="sm">
              Attendance &amp; Leave
            </Button>
          </Link>
        </div>
      </div>

      {error ? <Alert variant="danger">{error}</Alert> : null}
      {notice ? <Alert variant="success">{notice}</Alert> : null}

      {selectedRun ? (
        <Alert variant="warning">
          <div className="flex items-start gap-2 text-xs">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{selectedRun.compliance_notice}</span>
          </div>
        </Alert>
      ) : null}

      {/* Create & Calculate Payroll Run */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Play className="h-4 w-4 text-[var(--lf-accent)]" />
            Calculate New Payroll Cycle
          </CardTitle>
          <CardDescription>
            Reads active salary assignments, approved unpaid leave, and attendance LOP logs.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCalculateRun} className="grid grid-cols-1 gap-3 md:grid-cols-5">
            <div>
              <Label htmlFor="pr-start">Period Start</Label>
              <Input
                id="pr-start"
                type="date"
                required
                value={periodStart}
                onChange={(e) => setPeriodStart(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="pr-end">Period End</Label>
              <Input
                id="pr-end"
                type="date"
                required
                value={periodEnd}
                onChange={(e) => setPeriodEnd(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="pr-post">Posting Date</Label>
              <Input
                id="pr-post"
                type="date"
                required
                value={postingDate}
                onChange={(e) => setPostingDate(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="pr-notes">Cycle Notes</Label>
              <Input
                id="pr-notes"
                placeholder="Monthly Payroll"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>
            <div className="flex items-end">
              <Button type="submit" className="w-full" disabled={!canWrite}>
                Calculate Payroll Run
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Runs Directory */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Payroll Runs History</CardTitle>
        </CardHeader>
        <CardContent>
          <DataTable>
            <TableHead>
              <tr>
                <Th>Run #</Th>
                <Th>Period</Th>
                <Th>Status</Th>
                <Th className="text-right">Gross</Th>
                <Th className="text-right">Deductions</Th>
                <Th className="text-right">Net Pay</Th>
                <Th className="text-right">Actions</Th>
              </tr>
            </TableHead>
            <TableBody>
              {runs.map((r) => (
                <tr
                  key={r.id}
                  className={selectedRunId === r.id ? "bg-[var(--lf-accent-soft)]/40" : ""}
                >
                  <Td>
                    <button
                      type="button"
                      className="font-mono text-xs font-semibold text-[var(--lf-accent)] hover:underline"
                      onClick={() => setSelectedRunId(r.id)}
                    >
                      {r.run_number}
                    </button>
                  </Td>
                  <Td className="text-xs">
                    {r.pay_period_start} → {r.pay_period_end}
                  </Td>
                  <Td>
                    <Badge
                      variant={
                        r.status === "POSTED"
                          ? "success"
                          : r.status === "REVERSED"
                            ? "danger"
                            : "warning"
                      }
                    >
                      {r.status}
                    </Badge>
                  </Td>
                  <Td className="text-right font-mono">
                    {formatDecimalDisplay(r.total_gross_earnings, currency)}
                  </Td>
                  <Td className="text-right font-mono">
                    {formatDecimalDisplay(r.total_employee_deductions, currency)}
                  </Td>
                  <Td className="text-right font-mono font-semibold">
                    {formatDecimalDisplay(r.total_net_pay, currency)}
                  </Td>
                  <Td className="text-right">
                    <div className="inline-flex gap-1.5">
                      {r.status === "CALCULATED" && canApprove ? (
                        <Button size="sm" variant="secondary" onClick={() => void handleApproveRun(r.id)}>
                          Approve
                        </Button>
                      ) : null}
                      {(r.status === "CALCULATED" || r.status === "APPROVED") && canPost ? (
                        <Button size="sm" onClick={() => void handlePostRun(r.id)}>
                          Post to GL
                        </Button>
                      ) : null}
                      {r.status === "POSTED" && canPost ? (
                        <Button size="sm" variant="ghost" aria-label={`Reverse payroll run ${r.run_number}`} onClick={() => void handleReverseRun(r.id)}>
                          <RotateCcw className="h-3.5 w-3.5" />
                        </Button>
                      ) : null}
                    </div>
                  </Td>
                </tr>
              ))}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>

      {/* Payslips & Liabilities for Selected Run */}
      {selectedRun ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-sm">
                <FileText className="h-4 w-4 text-[var(--lf-accent)]" />
                Payslips — {selectedRun.run_number}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Payslip #</Th>
                    <Th>Employee</Th>
                    <Th className="text-right">Days / LOP</Th>
                    <Th className="text-right">Gross</Th>
                    <Th className="text-right">PF+ESI+PT+TDS</Th>
                    <Th className="text-right">Net Pay</Th>
                    <Th className="text-right">View</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {selectedRun.lines.map((ln) => (
                    <tr key={ln.id}>
                      <Td className="font-mono text-xs">{ln.payslip_number}</Td>
                      <Td className="text-xs">
                        {ln.employee_code} — {ln.employee_name}
                      </Td>
                      <Td className="text-right font-mono text-xs">
                        {ln.payable_days} / {ln.lop_days}
                      </Td>
                      <Td className="text-right font-mono">
                        {formatDecimalDisplay(ln.gross_earnings, currency)}
                      </Td>
                      <Td className="text-right font-mono text-xs">
                        {formatDecimalDisplay(ln.total_deductions, currency)}
                      </Td>
                      <Td className="text-right font-mono font-semibold">
                        {formatDecimalDisplay(ln.net_pay, currency)}
                      </Td>
                      <Td className="text-right">
                        <Button size="sm" variant="outline" onClick={() => setActivePayslip(ln)}>
                          Payslip
                        </Button>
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
                <CreditCard className="h-4 w-4 text-[var(--lf-accent)]" />
                Payable Settlement &amp; Payment Vouchers
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div>
                  <Label htmlFor="pl-bank">Bank / Cash</Label>
                  <Select id="pl-bank" value={payBankId} onChange={(e) => setPayBankId(e.target.value)}>
                    <option value="">Default Bank</option>
                    {bankLedgers.map((b) => (
                      <option key={b.id} value={b.id}>{b.code}</option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="pl-date">Payment Date</Label>
                  <Input id="pl-date" type="date" value={payDate} onChange={(e) => setPayDate(e.target.value)} />
                </div>
              </div>
              <Input
                placeholder="UTR / Challan Ref"
                value={payRef}
                onChange={(e) => setPayRef(e.target.value)}
              />

              <div className="space-y-2">
                {selectedRun.liabilities.map((lb) => (
                  <div
                    key={lb.id}
                    className="flex items-center justify-between rounded-md border border-[var(--lf-border)] p-2.5 text-xs"
                  >
                    <div>
                      <div className="font-semibold">{lb.liability_type}</div>
                      <div className="text-[10px] text-[var(--lf-ink-muted)]">
                        {lb.ledger_code} · Due: {formatDecimalDisplay(lb.balance_due, currency)}
                      </div>
                    </div>
                    {lb.status !== "PAID" && lb.status !== "REVERSED" && canPay ? (
                      <Button
                        size="sm"
                        onClick={() => void handlePayLiability(lb.id, lb.balance_due)}
                      >
                        Pay
                      </Button>
                    ) : (
                      <Badge variant={lb.status === "PAID" ? "success" : "neutral"}>{lb.status}</Badge>
                    )}
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* GL Reconciliation */}
      {recon ? (
        <Alert variant={recon.reconciled ? "success" : "warning"}>
          <div className="flex items-center justify-between text-xs">
            <span className="flex items-center gap-1.5 font-medium">
              <CheckCircle2 className="h-4 w-4" />
              Payroll Subledger Due ({formatDecimalDisplay(recon.total_subledger_due, currency)}) vs GL Credit Balance (
              {formatDecimalDisplay(recon.total_gl_balance, currency)}) — Diff:{" "}
              {formatDecimalDisplay(recon.total_difference, currency)}
            </span>
            <Badge variant={recon.reconciled ? "success" : "danger"}>
              {recon.reconciled ? "RECONCILED" : "UNRECONCILED"}
            </Badge>
          </div>
        </Alert>
      ) : null}

      {/* Printable Payslip Dialog */}
      <Dialog
        open={Boolean(activePayslip)}
        onClose={() => setActivePayslip(null)}
        title={activePayslip ? `Payslip ${activePayslip.payslip_number}` : "Payslip"}
        description={
          activePayslip
            ? `${activePayslip.employee_code} — ${activePayslip.employee_name} (${activePayslip.department_name ?? "General"})`
            : undefined
        }
        className="max-w-xl"
      >
        {activePayslip ? (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-3 gap-2 rounded bg-[var(--lf-surface-muted)] p-2.5 font-mono">
              <div>Payable Days: {activePayslip.payable_days}</div>
              <div>LOP Days: {activePayslip.lop_days}</div>
              <div>OT Hours: {activePayslip.overtime_hours}</div>
            </div>
            <DataTable>
              <TableHead>
                <tr>
                  <Th>Component</Th>
                  <Th>Category</Th>
                  <Th className="text-right">Amount</Th>
                </tr>
              </TableHead>
              <TableBody>
                {activePayslip.components.map((c, i) => (
                  <tr key={`${c.component_code}-${i}`}>
                    <Td>{c.component_name}</Td>
                    <Td>
                      <Badge variant="neutral">{c.component_type}</Badge>
                    </Td>
                    <Td className="text-right font-mono">{formatDecimalDisplay(c.amount, currency)}</Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>
            <div className="flex items-center justify-between border-t border-[var(--lf-border)] pt-3 font-semibold">
              <span>Net Salary Payable</span>
              <span className="font-mono text-sm">
                {formatDecimalDisplay(activePayslip.net_pay, currency)}
              </span>
            </div>
            <div className="no-print flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => window.print()}>
                <Printer className="h-3.5 w-3.5" />
                Print Payslip
              </Button>
            </div>
          </div>
        ) : null}
      </Dialog>
    </div>
  );
}
