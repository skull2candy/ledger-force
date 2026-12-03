"use client";

import * as React from "react";
import Link from "next/link";
import { Calculator, RotateCcw, Send } from "lucide-react";
import {
  formatDecimalDisplay,
  type GstInvoiceSummary,
  type LedgerSummary,
  type TdsCalculationPreview,
  type TdsParty,
  type TdsPostingMode,
  type TdsSectionRule,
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

export default function TdsDeductionsPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const canPost = hasPermission("tds:post");
  const canReconcile = hasPermission("tds:reconcile");

  const [parties, setParties] = React.useState<TdsParty[]>([]);
  const [rules, setRules] = React.useState<TdsSectionRule[]>([]);
  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [gstInvoices, setGstInvoices] = React.useState<GstInvoiceSummary[]>([]);
  const [txns, setTxns] = React.useState<TdsTransactionSummary[]>([]);

  const [partyId, setPartyId] = React.useState("");
  const [ruleId, setRuleId] = React.useState("");
  const [txnDate, setTxnDate] = React.useState(
    context?.active_financial_year?.start_date ?? "2026-04-01"
  );
  const [grossAmount, setGrossAmount] = React.useState("0.00");
  const [postingMode, setPostingMode] = React.useState<TdsPostingMode>("DEDUCT_WITH_EXPENSE");
  const [expLedgerId, setExpLedgerId] = React.useState("");
  const [gstInvId, setGstInvId] = React.useState("");
  const [overrideRate, setOverrideRate] = React.useState("");
  const [overrideReason, setOverrideReason] = React.useState("");
  const [roundRupee, setRoundRupee] = React.useState(true);
  const [refNo, setRefNo] = React.useState("");
  const [narration, setNarration] = React.useState("");

  const [preview, setPreview] = React.useState<TdsCalculationPreview | null>(null);
  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [pList, rList, lPage, invList, tList] = await Promise.all([
        apiClient.listTdsParties(companyId),
        apiClient.listTdsSectionRules(companyId),
        apiClient.listLedgers(companyId, { page: 1, page_size: 200, status: "ACTIVE" }),
        apiClient.listGstInvoices(companyId),
        apiClient.listTdsTransactions(companyId),
      ]);
      setParties(pList);
      setRules(rList);
      setLedgers(lPage.items);
      setGstInvoices(invList.filter((i) => i.status === "POSTED"));
      setTxns(tList);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load deductions.");
    }
  }, [companyId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCalculatePreview = async () => {
    if (!companyId || !partyId || !ruleId) return;
    setError(null);
    try {
      const res = await apiClient.calculateTdsPreview(companyId, {
        party_id: partyId,
        section_rule_id: ruleId,
        txn_date: txnDate,
        gross_amount: grossAmount.trim(),
        override_rate_percent: overrideRate.trim() || null,
        override_reason: overrideReason.trim() || null,
        round_tax_to_rupee: roundRupee,
      });
      setPreview(res);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to preview calculation.");
    }
  };

  const handleRecord = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canPost) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createTdsTransaction(companyId, {
        financial_year_id: context?.active_financial_year?.id ?? undefined,
        party_id: partyId,
        section_rule_id: ruleId,
        txn_date: txnDate,
        gross_amount: grossAmount.trim(),
        posting_mode: postingMode,
        expense_or_income_ledger_id:
          postingMode === "DEDUCT_WITH_EXPENSE" ? expLedgerId || null : null,
        source_gst_invoice_id: gstInvId || null,
        override_rate_percent: overrideRate.trim() || null,
        override_reason: overrideReason.trim() || null,
        round_tax_to_rupee: roundRupee,
        reference_number: refNo.trim() || null,
        narration: narration.trim() || null,
      });
      setTxns((prev) => [created, ...prev]);
      setPreview(null);
      setGrossAmount("0.00");
      setRefNo("");
      setNarration("");
      setNotice(
        `Recorded ${created.deduction_number} (Tax: ${fmt(created.total_tax)} · Exception: ${created.applied_exception_type}).`
      );
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to record TDS/TCS.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleReverse = async (id: string) => {
    if (!companyId || !canReconcile) return;
    setError(null);
    try {
      await apiClient.reverseTdsTransaction(
        companyId,
        id,
        "Reversed from TDS Deduction Register"
      );
      setNotice("Transaction reversed with mirror GL voucher.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to reverse deduction.");
    }
  };

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to calculate and record TDS / TCS withholding transactions.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-[var(--lf-ink)]">
          TDS/TCS Calculation Workflow &amp; Deduction Register
        </h1>
        <p className="text-xs text-[var(--lf-ink-muted)]">
          Evaluate cumulative FY thresholds, Sec 197 lower certificates, missing PAN higher rates,
          and post double-entry withholding vouchers atomically.
        </p>
      </div>

      {error ? <Alert variant="error" title="TDS/TCS Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Recorded">{notice}</Alert> : null}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Calculator className="h-4 w-4 text-[var(--lf-accent)]" />
            Withholding Calculator &amp; Posting
          </CardTitle>
          <CardDescription>
            Preview threshold &amp; certificate exceptions before committing to the General Ledger.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleRecord} className="grid gap-3 md:grid-cols-4">
            <div>
              <Label htmlFor="td-party">Deductee / Collectee</Label>
              <Select
                id="td-party"
                required
                value={partyId}
                onChange={(e) => setPartyId(e.target.value)}
              >
                <option value="">-- Select Party --</option>
                {parties.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.code} — {p.legal_name} ({p.pan ?? "NO PAN"})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="td-rule">Section Rule</Label>
              <Select
                id="td-rule"
                required
                value={ruleId}
                onChange={(e) => setRuleId(e.target.value)}
              >
                <option value="">-- Select Section Rule --</option>
                {rules.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.tax_type} {r.section_code} v{r.version} ({Number(r.base_rate_percent)}%)
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="td-date">Transaction Date</Label>
              <Input
                id="td-date"
                type="date"
                required
                value={txnDate}
                onChange={(e) => setTxnDate(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="td-gross">Gross Amount</Label>
              <Input
                id="td-gross"
                required
                value={grossAmount}
                onChange={(e) => setGrossAmount(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="td-mode">GL Posting Mode</Label>
              <Select
                id="td-mode"
                value={postingMode}
                onChange={(e) => setPostingMode(e.target.value as TdsPostingMode)}
              >
                <option value="DEDUCT_WITH_EXPENSE">Book Expense/Sale + Withhold Tax</option>
                <option value="RECLASSIFY_FROM_PARTY">
                  Withhold Against Existing Party Balance
                </option>
                <option value="WITHHOLDING_ONLY">Subledger Record Only (No GL Voucher)</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="td-exp">Expense / Income Ledger</Label>
              <Select
                id="td-exp"
                required={postingMode === "DEDUCT_WITH_EXPENSE"}
                disabled={postingMode !== "DEDUCT_WITH_EXPENSE"}
                value={expLedgerId}
                onChange={(e) => setExpLedgerId(e.target.value)}
              >
                <option value="">-- Select Ledger --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="td-inv">Source GST Invoice/Bill (Optional)</Label>
              <Select
                id="td-inv"
                value={gstInvId}
                onChange={(e) => setGstInvId(e.target.value)}
              >
                <option value="">-- None --</option>
                {gstInvoices.map((inv) => (
                  <option key={inv.id} value={inv.id}>
                    {inv.document_number ?? inv.id} — {inv.party_name} ({inv.taxable_value})
                  </option>
                ))}
              </Select>
            </div>
            <div className="grid grid-cols-3 gap-2 md:col-span-2">
              <div>
                <Label htmlFor="td-ovrate">Rate Override %</Label>
                <Input
                  id="td-ovrate"
                  placeholder="Optional"
                  value={overrideRate}
                  onChange={(e) => setOverrideRate(e.target.value)}
                />
              </div>
              <div>
                <Label htmlFor="td-ovreason">Override Reason</Label>
                <Input
                  id="td-ovreason"
                  placeholder="Required if overridden"
                  value={overrideReason}
                  onChange={(e) => setOverrideReason(e.target.value)}
                />
              </div>
              <div>
                <Label htmlFor="td-ref">Bill Ref</Label>
                <Input
                  id="td-ref"
                  placeholder="INV-001"
                  value={refNo}
                  onChange={(e) => setRefNo(e.target.value)}
                />
              </div>
            </div>
            <div>
              <Label htmlFor="td-narr">Narration</Label>
              <Input
                id="td-narr"
                value={narration}
                placeholder="Deduction remarks"
                onChange={(e) => setNarration(e.target.value)}
              />
            </div>
            <div className="flex items-end">
              <label className="flex items-center gap-2 text-xs pb-2">
                <input
                  type="checkbox"
                  checked={roundRupee}
                  onChange={(e) => setRoundRupee(e.target.checked)}
                />
                Round Tax to Nearest Rupee
              </label>
            </div>
            <div className="flex items-end justify-end gap-2">
              <Button
                type="button"
                variant="secondary"
                disabled={!partyId || !ruleId}
                onClick={() => void handleCalculatePreview()}
              >
                <Calculator className="h-3.5 w-3.5" />
                Preview
              </Button>
              <Button type="submit" disabled={!canPost || submitting}>
                <Send className="h-3.5 w-3.5" />
                {submitting ? "Posting..." : "Post Deduction"}
              </Button>
            </div>
          </form>

          {preview ? (
            <div className="rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)] p-4 text-xs space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-[var(--lf-ink)]">
                  Preview ({preview.tax_type} {preview.section_code} v{preview.rule_version} ·{" "}
                  {preview.quarter})
                </span>
                <div className="flex flex-wrap gap-1.5">
                  <Badge variant="neutral">{preview.applied_exception_type}</Badge>
                  {preview.warnings.map((w) => (
                    <Badge key={w} variant="warning">
                      {w}
                    </Badge>
                  ))}
                </div>
              </div>
              <div className="grid gap-3 md:grid-cols-5 font-mono-tabular">
                <div>YTD Prior: {fmt(preview.ytd_prior_gross)}</div>
                <div>Taxable Base: {fmt(preview.taxable_base_amount)}</div>
                <div>Rate Applied: {Number(preview.applied_rate_percent)}%</div>
                <div className="font-semibold text-[var(--lf-accent)]">
                  Total Tax: {fmt(preview.total_tax)}
                </div>
                <div>Net Party Amt: {fmt(preview.net_party_amount)}</div>
              </div>
              {preview.exception_notes ? (
                <p className="text-[var(--lf-ink-muted)]">{preview.exception_notes}</p>
              ) : null}
            </div>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Deduction &amp; Collection Register</CardTitle>
        </CardHeader>
        <CardContent>
          <DataTable>
            <TableHead>
              <tr>
                <Th>Doc No / Qtr</Th>
                <Th>Date</Th>
                <Th>Party / PAN</Th>
                <Th>Section / Exception</Th>
                <Th className="text-right">Gross</Th>
                <Th className="text-right">Taxable Base</Th>
                <Th className="text-right">Total Tax</Th>
                <Th className="text-right">Deposited</Th>
                <Th>Status</Th>
                <Th className="text-right">Actions</Th>
              </tr>
            </TableHead>
            <TableBody>
              {txns.length === 0 ? (
                <tr>
                  <Td colSpan={10} className="py-5 text-center text-[var(--lf-ink-muted)]">
                    No TDS/TCS transactions recorded yet.
                  </Td>
                </tr>
              ) : (
                txns.map((t) => (
                  <tr key={t.id}>
                    <Td>
                      <div className="font-mono-tabular font-medium">{t.deduction_number}</div>
                      <div className="text-[11px] text-[var(--lf-ink-muted)]">
                        {t.tax_type} · {t.quarter} ({t.return_form_type})
                      </div>
                    </Td>
                    <Td className="font-mono-tabular">{t.txn_date}</Td>
                    <Td>
                      <div>{t.party_name}</div>
                      <div className="font-mono-tabular text-[11px] text-[var(--lf-ink-muted)]">
                        {t.party_pan ?? "NO PAN"}
                      </div>
                    </Td>
                    <Td>
                      <div className="font-mono-tabular">{t.section_code}</div>
                      <div className="text-[11px] text-[var(--lf-ink-muted)]">
                        {t.applied_exception_type}
                      </div>
                    </Td>
                    <Td className="text-right font-mono-tabular">{fmt(t.gross_amount)}</Td>
                    <Td className="text-right font-mono-tabular">{fmt(t.taxable_base_amount)}</Td>
                    <Td className="text-right font-mono-tabular font-semibold">
                      {fmt(t.total_tax)}
                    </Td>
                    <Td className="text-right font-mono-tabular">{fmt(t.deposited_amount)}</Td>
                    <Td>
                      <Badge
                        variant={
                          t.status === "DEPOSITED"
                            ? "success"
                            : t.status === "REVERSED"
                              ? "danger"
                              : "warning"
                        }
                      >
                        {t.status}
                      </Badge>
                    </Td>
                    <Td className="text-right">
                      <div className="flex justify-end gap-1">
                        {t.voucher_id ? (
                          <Link href={`/vouchers/${t.voucher_id}`}>
                            <Button size="sm" variant="ghost">
                              GL
                            </Button>
                          </Link>
                        ) : null}
                        {t.status !== "REVERSED" &&
                        Number(t.deposited_amount) === 0 &&
                        canReconcile ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => void handleReverse(t.id)}
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                            Reverse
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
    </div>
  );
}
