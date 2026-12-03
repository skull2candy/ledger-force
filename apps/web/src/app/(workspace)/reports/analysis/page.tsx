"use client";

import * as React from "react";
import Link from "next/link";
import { FileBarChart2 } from "lucide-react";
import {
  formatDecimalDisplay,
  type AgeingReportResponse,
  type BranchSummary,
  type CashFlowMethod,
  type CashFlowResponse,
  type CostCentreReportResponse,
  type FundFlowResponse,
  type GroupSummaryResponse,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { ChartCard } from "@/components/charts/chart-card";
import { LazyAgeingBucketChart } from "@/components/dashboard/lazy-charts";
import { ReportActionBar } from "@/components/reports/report-action-bar";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

type AnalysisTab = "groups" | "ageing" | "cashflow" | "fundflow" | "costcentres";

export default function AnalysisReportsPage() {
  const { context } = useSession();
  const company = context?.active_company ?? null;
  const activeFy = context?.active_financial_year ?? null;

  const [tab, setTab] = React.useState<AnalysisTab>("cashflow");
  const [branches, setBranches] = React.useState<BranchSummary[]>([]);
  const [fyId, setFyId] = React.useState("");
  const [fromDate, setFromDate] = React.useState("");
  const [toDate, setToDate] = React.useState("");
  const [branchId, setBranchId] = React.useState("");

  const [cfMethod, setCfMethod] = React.useState<CashFlowMethod>("INDIRECT");
  const [partyType, setPartyType] = React.useState<"RECEIVABLE" | "PAYABLE">("RECEIVABLE");
  const [selectedGroupId, setSelectedGroupId] = React.useState("");

  const [groupSummary, setGroupSummary] = React.useState<GroupSummaryResponse | null>(null);
  const [ageing, setAgeing] = React.useState<AgeingReportResponse | null>(null);
  const [cashFlow, setCashFlow] = React.useState<CashFlowResponse | null>(null);
  const [fundFlow, setFundFlow] = React.useState<FundFlowResponse | null>(null);
  const [ccReport, setCcReport] = React.useState<CostCentreReportResponse | null>(null);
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
    apiClient.listBranches(company.id).then(setBranches).catch(() => {});
  }, [company]);

  React.useEffect(() => {
    if (!company) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);

    const common = {
      financialYearId: fyId || activeFy?.id,
      fromDate: fromDate || undefined,
      toDate: toDate || undefined,
      branchId: branchId || undefined,
    };

    const run = async () => {
      if (tab === "groups") {
        const res = await apiClient.getGroupSummary(company.id, {
          ...common,
          accountGroupId: selectedGroupId || undefined,
        });
        if (active) setGroupSummary(res);
      } else if (tab === "ageing") {
        const res = await apiClient.getAgeingReport(company.id, {
          partyType,
          financialYearId: fyId || activeFy?.id,
          asOfDate: toDate || undefined,
          branchId: branchId || undefined,
        });
        if (active) setAgeing(res);
      } else if (tab === "cashflow") {
        const res = await apiClient.getCashFlow(company.id, {
          ...common,
          method: cfMethod,
        });
        if (active) setCashFlow(res);
      } else if (tab === "fundflow") {
        const res = await apiClient.getFundFlow(company.id, common);
        if (active) setFundFlow(res);
      } else {
        const res = await apiClient.getCostCentreReport(company.id, common);
        if (active) setCcReport(res);
      }
    };

    run()
      .catch((err) => {
        if (active) setError(err instanceof ApiClientError ? err.message : "Failed to load report.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [company, activeFy?.id, tab, fyId, fromDate, toDate, branchId, cfMethod, partyType, selectedGroupId]);

  if (!context) return null;

  const exportSlug =
    tab === "ageing"
      ? "ageing"
      : tab === "cashflow"
        ? "cash-flow"
        : tab === "fundflow"
          ? "fund-flow"
          : tab === "costcentres"
            ? "cost-centres"
            : "trial-balance";

  return (
    <div className="space-y-5">
      <PageHeader
        title="Cash Flow, Fund Flow, Ageing & Group Analysis"
        description="Distinguishes Direct vs. Indirect Cash Flow, FIFO Ageing buckets, Working Capital, and Cost Centres."
        actions={
          company ? (
            <ReportActionBar
              companyId={company.id}
              reportSlug={exportSlug}
              exportParams={{
                financial_year_id: fyId || activeFy?.id,
                from_date: fromDate || undefined,
                to_date: toDate || undefined,
                as_of_date: toDate || undefined,
                branch_id: branchId || undefined,
                party_type: partyType,
                method: cfMethod,
              }}
            />
          ) : undefined
        }
      />

      <div className="no-print flex flex-wrap gap-1.5">
        {(
          [
            ["cashflow", "Cash Flow Statement"],
            ["fundflow", "Fund Flow & Working Capital"],
            ["ageing", "Receivables & Payables Ageing"],
            ["groups", "Group Summary"],
            ["costcentres", "Cost Centre Report"],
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
            <FileBarChart2 className="h-8 w-8 text-[var(--lf-ink-subtle)]" />
            <p className="text-xs text-[var(--lf-ink-muted)]">
              Create or select an active company to run analytical reports.
            </p>
            <Link href="/companies">
              <Button size="sm">Go to Companies</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <>
          <Card className="no-print">
            <CardContent className="grid gap-2.5 pt-4 sm:grid-cols-5">
              <div>
                <Label htmlFor="an-fy">Financial Year</Label>
                <Select
                  id="an-fy"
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
                <Label htmlFor="an-from">From Date</Label>
                <Input
                  id="an-from"
                  type="date"
                  value={fromDate}
                  onChange={(e) => setFromDate(e.target.value)}
                  className="mt-1 h-8 font-mono-tabular text-xs"
                />
              </div>
              <div>
                <Label htmlFor="an-to">To / As-of Date</Label>
                <Input
                  id="an-to"
                  type="date"
                  value={toDate}
                  onChange={(e) => setToDate(e.target.value)}
                  className="mt-1 h-8 font-mono-tabular text-xs"
                />
              </div>
              <div>
                <Label htmlFor="an-branch">Branch</Label>
                <Select
                  id="an-branch"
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

              {tab === "cashflow" ? (
                <div>
                  <Label htmlFor="an-cf-method">Cash Flow Method</Label>
                  <Select
                    id="an-cf-method"
                    value={cfMethod}
                    onChange={(e) => setCfMethod(e.target.value as CashFlowMethod)}
                    className="mt-1 h-8 text-xs"
                  >
                    <option value="INDIRECT">Indirect Method (AS-3 / Ind AS 7)</option>
                    <option value="DIRECT">Direct Method (Cash Receipts &amp; Payments)</option>
                  </Select>
                </div>
              ) : tab === "ageing" ? (
                <div>
                  <Label htmlFor="an-party">Party Type</Label>
                  <Select
                    id="an-party"
                    value={partyType}
                    onChange={(e) => setPartyType(e.target.value as "RECEIVABLE" | "PAYABLE")}
                    className="mt-1 h-8 text-xs"
                  >
                    <option value="RECEIVABLE">Receivables (Sundry Debtors)</option>
                    <option value="PAYABLE">Payables (Sundry Creditors)</option>
                  </Select>
                </div>
              ) : null}
            </CardContent>
          </Card>

          {loading ? (
            <Card>
              <CardContent className="py-10 text-xs text-[var(--lf-ink-muted)]">
                Running calculations from General Ledger...
              </CardContent>
            </Card>
          ) : tab === "cashflow" && cashFlow ? (
            <Card>
              <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 space-y-0">
                <div>
                  <CardTitle>
                    Cash Flow Statement — {cashFlow.method} Method ({cashFlow.currency_code})
                  </CardTitle>
                  <CardDescription>
                    Opening Cash: {formatDecimalDisplay(cashFlow.opening_cash_and_equivalents, cashFlow.currency_code)} · Closing Cash:{" "}
                    {formatDecimalDisplay(cashFlow.closing_cash_and_equivalents, cashFlow.currency_code)}
                  </CardDescription>
                </div>
                <Badge variant={cashFlow.is_reconciled ? "success" : "danger"}>
                  {cashFlow.is_reconciled ? "RECONCILED TO CASH & EQUIVALENTS" : "UNRECONCILED"}
                </Badge>
              </CardHeader>
              <CardContent className="space-y-4">
                {[
                  ["A. Cash Flow from Operating Activities", cashFlow.operating_items, cashFlow.net_operating],
                  ["B. Cash Flow from Investing Activities", cashFlow.investing_items, cashFlow.net_investing],
                  ["C. Cash Flow from Financing Activities", cashFlow.financing_items, cashFlow.net_financing],
                ].map(([heading, items, net]) => (
                  <div key={heading as string} className="rounded-md border border-[var(--lf-border)]">
                    <div className="flex items-center justify-between bg-[var(--lf-surface-muted)] px-3.5 py-2 text-xs font-semibold">
                      <span>{heading as string}</span>
                      <span className="font-mono-tabular">
                        {cashFlow.currency_code}{" "}
                        {formatDecimalDisplay(net as string, cashFlow.currency_code)}
                      </span>
                    </div>
                    <DataTable>
                      <TableBody>
                        {(items as CashFlowResponse["operating_items"]).length === 0 ? (
                          <tr>
                            <Td className="text-[var(--lf-ink-muted)]">No activity in period.</Td>
                          </tr>
                        ) : (
                          (items as CashFlowResponse["operating_items"]).map((item, idx) => (
                            <tr key={`${item.label}-${idx}`}>
                              <Td>
                                {item.ledger_id ? (
                                  <Link
                                    href={`/reports/books?tab=gl&ledgerId=${item.ledger_id}`}
                                    className="text-[var(--lf-accent)] hover:underline"
                                  >
                                    {item.label}
                                  </Link>
                                ) : (
                                  item.label
                                )}
                              </Td>
                              <Td className="text-right font-mono-tabular">
                                {formatDecimalDisplay(item.amount, cashFlow.currency_code)}
                              </Td>
                            </tr>
                          ))
                        )}
                      </TableBody>
                    </DataTable>
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : tab === "fundflow" && fundFlow ? (
            <Card>
              <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 space-y-0">
                <div>
                  <CardTitle>Fund Flow &amp; Schedule of Changes in Working Capital</CardTitle>
                  <CardDescription>
                    Net Fund Flow: {fundFlow.currency_code}{" "}
                    {formatDecimalDisplay(fundFlow.net_fund_flow, fundFlow.currency_code)} · Working Capital Change:{" "}
                    {formatDecimalDisplay(fundFlow.net_working_capital_change, fundFlow.currency_code)}
                  </CardDescription>
                </div>
                <Badge variant={fundFlow.is_reconciled ? "success" : "danger"}>
                  {fundFlow.is_reconciled ? "RECONCILED TO WORKING CAPITAL" : "UNRECONCILED"}
                </Badge>
              </CardHeader>
              <CardContent className="grid gap-5 lg:grid-cols-2">
                <div className="space-y-3">
                  <div className="rounded-md border border-[var(--lf-border)]">
                    <div className="bg-[var(--lf-surface-muted)] px-3.5 py-2 text-xs font-semibold">
                      Sources of Funds ({formatDecimalDisplay(fundFlow.total_sources, fundFlow.currency_code)})
                    </div>
                    <DataTable>
                      <TableBody>
                        {fundFlow.sources_of_funds.map((item, idx) => (
                          <tr key={idx}>
                            <Td>{item.label}</Td>
                            <Td className="text-right font-mono-tabular">
                              {formatDecimalDisplay(item.amount, fundFlow.currency_code)}
                            </Td>
                          </tr>
                        ))}
                      </TableBody>
                    </DataTable>
                  </div>
                  <div className="rounded-md border border-[var(--lf-border)]">
                    <div className="bg-[var(--lf-surface-muted)] px-3.5 py-2 text-xs font-semibold">
                      Applications of Funds ({formatDecimalDisplay(fundFlow.total_applications, fundFlow.currency_code)})
                    </div>
                    <DataTable>
                      <TableBody>
                        {fundFlow.applications_of_funds.map((item, idx) => (
                          <tr key={idx}>
                            <Td>{item.label}</Td>
                            <Td className="text-right font-mono-tabular">
                              {formatDecimalDisplay(item.amount, fundFlow.currency_code)}
                            </Td>
                          </tr>
                        ))}
                      </TableBody>
                    </DataTable>
                  </div>
                </div>
                <div className="rounded-md border border-[var(--lf-border)]">
                  <div className="bg-[var(--lf-surface-muted)] px-3.5 py-2 text-xs font-semibold">
                    Schedule of Changes in Working Capital
                  </div>
                  <DataTable>
                    <TableHead>
                      <tr>
                        <Th>Account</Th>
                        <Th className="text-right">Opening</Th>
                        <Th className="text-right">Closing</Th>
                        <Th className="text-right">WC Impact</Th>
                      </tr>
                    </TableHead>
                    <TableBody>
                      {fundFlow.working_capital_items.map((w) => (
                        <tr key={w.ledger_id}>
                          <Td>
                            <Link
                              href={`/reports/books?tab=gl&ledgerId=${w.ledger_id}`}
                              className="text-[var(--lf-accent)] hover:underline"
                            >
                              {w.ledger_code} — {w.ledger_name}
                            </Link>
                          </Td>
                          <Td className="text-right font-mono-tabular">
                            {formatDecimalDisplay(w.opening_balance, fundFlow.currency_code)}
                          </Td>
                          <Td className="text-right font-mono-tabular">
                            {formatDecimalDisplay(w.closing_balance, fundFlow.currency_code)}
                          </Td>
                          <Td className="text-right font-mono-tabular font-semibold">
                            {formatDecimalDisplay(w.working_capital_change, fundFlow.currency_code)}
                          </Td>
                        </tr>
                      ))}
                    </TableBody>
                  </DataTable>
                </div>
              </CardContent>
            </Card>
          ) : tab === "ageing" && ageing ? (
            <div className="space-y-4">
              <ChartCard
                title={`${ageing.party_type === "RECEIVABLE" ? "Receivables" : "Payables"} Overdue Distribution`}
                subtitle={`Total bucket distribution as at ${ageing.as_of_date}`}
                unitLabel={ageing.currency_code}
                isEmpty={Number(ageing.total_outstanding) === 0}
              >
                <LazyAgeingBucketChart
                  currencyCode={ageing.currency_code}
                  mode={ageing.party_type === "RECEIVABLE" ? "receivables" : "payables"}
                  data={[
                    {
                      bucket: "0-30d",
                      receivables: ageing.party_type === "RECEIVABLE" ? ageing.total_0_30 : "0",
                      payables: ageing.party_type === "PAYABLE" ? ageing.total_0_30 : "0",
                    },
                    {
                      bucket: "31-60d",
                      receivables: ageing.party_type === "RECEIVABLE" ? ageing.total_31_60 : "0",
                      payables: ageing.party_type === "PAYABLE" ? ageing.total_31_60 : "0",
                    },
                    {
                      bucket: "61-90d",
                      receivables: ageing.party_type === "RECEIVABLE" ? ageing.total_61_90 : "0",
                      payables: ageing.party_type === "PAYABLE" ? ageing.total_61_90 : "0",
                    },
                    {
                      bucket: "91-180d",
                      receivables: ageing.party_type === "RECEIVABLE" ? ageing.total_91_180 : "0",
                      payables: ageing.party_type === "PAYABLE" ? ageing.total_91_180 : "0",
                    },
                    {
                      bucket: ">180d",
                      receivables: ageing.party_type === "RECEIVABLE" ? ageing.total_over_180 : "0",
                      payables: ageing.party_type === "PAYABLE" ? ageing.total_over_180 : "0",
                    },
                  ]}
                />
              </ChartCard>

              <Card>
              <CardHeader>
                <CardTitle>
                  {ageing.party_type === "RECEIVABLE" ? "Receivables" : "Payables"} Ageing Analysis (as at {ageing.as_of_date})
                </CardTitle>
                <CardDescription>FIFO open-item ageing buckets in {ageing.currency_code}.</CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                <DataTable>
                  <TableHead>
                    <tr>
                      <Th>Code</Th>
                      <Th>Party Ledger</Th>
                      <Th className="text-right">Outstanding</Th>
                      <Th className="text-right">0–30d</Th>
                      <Th className="text-right">31–60d</Th>
                      <Th className="text-right">61–90d</Th>
                      <Th className="text-right">91–180d</Th>
                      <Th className="text-right">&gt;180d</Th>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {ageing.rows.map((r) => (
                      <tr key={r.ledger_id}>
                        <Td className="font-mono-tabular font-semibold">{r.ledger_code}</Td>
                        <Td>
                          <Link
                            href={`/reports/books?tab=gl&ledgerId=${r.ledger_id}`}
                            className="text-[var(--lf-accent)] hover:underline"
                          >
                            {r.ledger_name}
                          </Link>
                        </Td>
                        <Td className="text-right font-mono-tabular font-semibold">
                          {formatDecimalDisplay(r.outstanding_amount, ageing.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(r.bucket_0_30, ageing.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(r.bucket_31_60, ageing.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(r.bucket_61_90, ageing.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(r.bucket_91_180, ageing.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(r.bucket_over_180, ageing.currency_code)}
                        </Td>
                      </tr>
                    ))}
                    <tr className="border-t-2 border-[var(--lf-border-strong)] bg-[var(--lf-surface-muted)] font-semibold">
                      <Td colSpan={2}>Total ({ageing.currency_code})</Td>
                      <Td className="text-right font-mono-tabular">
                        {formatDecimalDisplay(ageing.total_outstanding, ageing.currency_code)}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatDecimalDisplay(ageing.total_0_30, ageing.currency_code)}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatDecimalDisplay(ageing.total_31_60, ageing.currency_code)}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatDecimalDisplay(ageing.total_61_90, ageing.currency_code)}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatDecimalDisplay(ageing.total_91_180, ageing.currency_code)}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatDecimalDisplay(ageing.total_over_180, ageing.currency_code)}
                      </Td>
                    </tr>
                  </TableBody>
                </DataTable>
              </CardContent>
            </Card>
            </div>
          ) : tab === "groups" && groupSummary ? (
            <Card>
              <CardHeader className="flex-row items-center justify-between space-y-0">
                <div>
                  <CardTitle>Account Group Summary</CardTitle>
                  <CardDescription>Click a group to drill into its subgroups.</CardDescription>
                </div>
                {selectedGroupId ? (
                  <Button size="sm" variant="outline" onClick={() => setSelectedGroupId("")}>
                    Back to Primary Groups
                  </Button>
                ) : null}
              </CardHeader>
              <CardContent className="p-0">
                <DataTable>
                  <TableHead>
                    <tr>
                      <Th>Code</Th>
                      <Th>Group</Th>
                      <Th>Classification</Th>
                      <Th className="text-right">Opening Dr</Th>
                      <Th className="text-right">Opening Cr</Th>
                      <Th className="text-right">Period Dr</Th>
                      <Th className="text-right">Period Cr</Th>
                      <Th className="text-right">Closing Dr</Th>
                      <Th className="text-right">Closing Cr</Th>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {groupSummary.rows.map((r) => (
                      <tr key={r.account_group_id}>
                        <Td className="font-mono-tabular font-semibold">{r.code}</Td>
                        <Td>
                          <button
                            type="button"
                            onClick={() => setSelectedGroupId(r.account_group_id)}
                            className="font-medium text-[var(--lf-accent)] hover:underline"
                          >
                            {r.name}
                          </button>
                        </Td>
                        <Td>
                          <Badge variant="neutral">{r.classification}</Badge>
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(r.opening_debit, groupSummary.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(r.opening_credit, groupSummary.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(r.period_debit, groupSummary.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(r.period_credit, groupSummary.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular font-semibold">
                          {formatDecimalDisplay(r.closing_debit, groupSummary.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular font-semibold">
                          {formatDecimalDisplay(r.closing_credit, groupSummary.currency_code)}
                        </Td>
                      </tr>
                    ))}
                  </TableBody>
                </DataTable>
              </CardContent>
            </Card>
          ) : ccReport ? (
            <Card>
              <CardHeader>
                <CardTitle>Cost Centre Allocation Report</CardTitle>
                <CardDescription>Aggregated from posted General Ledger entries.</CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                <DataTable>
                  <TableHead>
                    <tr>
                      <Th>Code</Th>
                      <Th>Cost Centre</Th>
                      <Th>Category</Th>
                      <Th className="text-right">Entries</Th>
                      <Th className="text-right">Debit</Th>
                      <Th className="text-right">Credit</Th>
                      <Th className="text-right">Net</Th>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {ccReport.rows.map((r) => (
                      <tr key={r.cost_centre_id}>
                        <Td className="font-mono-tabular font-semibold">{r.cost_centre_code}</Td>
                        <Td className="font-medium">{r.cost_centre_name}</Td>
                        <Td>{r.category_name}</Td>
                        <Td className="text-right font-mono-tabular">{r.entry_count}</Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(r.total_debit, ccReport.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatDecimalDisplay(r.total_credit, ccReport.currency_code)}
                        </Td>
                        <Td className="text-right font-mono-tabular font-semibold">
                          {formatDecimalDisplay(r.net_amount, ccReport.currency_code)}{" "}
                          <span className="text-[10px]">
                            {r.net_direction === "DEBIT" ? "Dr" : "Cr"}
                          </span>
                        </Td>
                      </tr>
                    ))}
                  </TableBody>
                </DataTable>
              </CardContent>
            </Card>
          ) : null}
        </>
      )}
    </div>
  );
}
