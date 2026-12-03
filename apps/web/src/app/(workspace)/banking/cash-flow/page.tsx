"use client";

import * as React from "react";
import { RefreshCw, TrendingUp } from "lucide-react";
import { formatDecimalDisplay, type CashFlowAnalysisResponse } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { ChartCard } from "@/components/charts/chart-card";
import { LazyBudgetVsActualChart } from "@/components/dashboard/lazy-charts";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

function fmt(val: string): string {
  return formatDecimalDisplay(val, "INR");
}

export default function BankingCashFlowPage() {
  const { context } = useSession();
  const companyId = context?.active_company?.id ?? "";

  const [fromDate, setFromDate] = React.useState(
    context?.active_financial_year?.start_date ?? "2026-04-01"
  );
  const [toDate, setToDate] = React.useState(
    context?.active_financial_year?.end_date ?? "2027-03-31"
  );
  const [data, setData] = React.useState<CashFlowAnalysisResponse | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const loadData = React.useCallback(async () => {
    if (!companyId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.getCashFlowAnalysis(companyId, fromDate, toDate);
      setData(res);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to load treasury cash flow."
      );
    } finally {
      setLoading(false);
    }
  }, [companyId, fromDate, toDate]);

  React.useEffect(() => {
    void loadData();
  }, [loadData]);

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to analyze Cash &amp; Bank liquidity.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Treasury Liquidity & Cash Flow Analysis"
        description="Consolidated Cash & Bank inflows, outflows, uncleared float (outstanding cheques vs deposits), and payment mode distribution."
        actions={
          <div className="flex flex-wrap items-end gap-2">
            <div>
              <Label htmlFor="cf-from">From</Label>
              <Input
                id="cf-from"
                type="date"
                value={fromDate}
                onChange={(e) => setFromDate(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="cf-to">To</Label>
              <Input
                id="cf-to"
                type="date"
                value={toDate}
                onChange={(e) => setToDate(e.target.value)}
              />
            </div>
            <Button size="sm" onClick={() => void loadData()} disabled={loading}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
          </div>
        }
      />

      {error ? <Alert variant="error" title="Error">{error}</Alert> : null}

      {data ? (
        <>
          <div className="grid gap-4 md:grid-cols-5">
            <Card>
              <CardContent className="pt-5">
                <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                  Opening Liquidity
                </p>
                <p className="mt-1 text-lg font-semibold font-mono-tabular">
                  {fmt(data.total_opening_liquidity)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                  Total Inflows
                </p>
                <p className="mt-1 text-lg font-semibold font-mono-tabular text-[var(--lf-accent)]">
                  {fmt(data.total_inflows)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                  Total Outflows
                </p>
                <p className="mt-1 text-lg font-semibold font-mono-tabular text-[var(--lf-danger)]">
                  {fmt(data.total_outflows)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                  Net Cash Flow
                </p>
                <p className="mt-1 text-lg font-semibold font-mono-tabular">
                  {fmt(data.net_cash_flow)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                  Closing Book Liquidity
                </p>
                <p className="mt-1 text-lg font-semibold font-mono-tabular">
                  {fmt(data.total_closing_book_liquidity)}
                </p>
              </CardContent>
            </Card>
          </div>

          <ChartCard
            title="Account Inflows vs Closing Position"
            subtitle="Comparison of inflows vs outflows across active Cash & Bank ledgers"
            unitLabel="INR"
            isEmpty={data.accounts.length === 0}
            emptyDescription="Configure CASH or BANK ledgers to visualize account-level liquidity."
          >
            <LazyBudgetVsActualChart
              items={data.accounts.map((a) => ({
                name: a.ledger_name,
                amount: a.inflows,
                secondary_amount: a.outflows,
              }))}
              currencyCode="INR"
            />
          </ChartCard>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-sm">
                <TrendingUp className="h-4 w-4 text-[var(--lf-accent)]" />
                Account-Level Book vs Available Bank Position
              </CardTitle>
              <CardDescription>
                Available bank balance adjusts Book Closing Balance for unpresented cheques/payments
                and deposits in transit.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Ledger</Th>
                    <Th>Type</Th>
                    <Th className="text-right">Opening</Th>
                    <Th className="text-right">Inflows</Th>
                    <Th className="text-right">Outflows</Th>
                    <Th className="text-right">Closing Book</Th>
                    <Th className="text-right">Uncleared Dep</Th>
                    <Th className="text-right">Uncleared Pmt</Th>
                    <Th className="text-right">Est. Bank Avail</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {data.accounts.length === 0 ? (
                    <tr>
                      <Td colSpan={9} className="py-5 text-center text-[var(--lf-ink-muted)]">
                        No BANK or CASH ledgers configured.
                      </Td>
                    </tr>
                  ) : (
                    data.accounts.map((a) => (
                      <tr key={a.ledger_id}>
                        <Td>
                          <span className="font-mono-tabular font-medium">{a.ledger_code}</span> —{" "}
                          {a.ledger_name}
                        </Td>
                        <Td>
                          <Badge variant="neutral">{a.ledger_type}</Badge>
                        </Td>
                        <Td className="text-right font-mono-tabular">{fmt(a.opening_balance)}</Td>
                        <Td className="text-right font-mono-tabular text-[var(--lf-accent)]">
                          {fmt(a.inflows)}
                        </Td>
                        <Td className="text-right font-mono-tabular text-[var(--lf-danger)]">
                          {fmt(a.outflows)}
                        </Td>
                        <Td className="text-right font-mono-tabular font-semibold">
                          {fmt(a.closing_book_balance)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {fmt(a.uncleared_deposits)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {fmt(a.uncleared_payments)}
                        </Td>
                        <Td className="text-right font-mono-tabular font-semibold">
                          {fmt(a.estimated_available_bank_balance)}
                        </Td>
                      </tr>
                    ))
                  )}
                </TableBody>
              </DataTable>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm">Net Cash Movement by Payment Mode</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-3">
              {Object.keys(data.by_payment_mode).length === 0 ? (
                <p className="text-xs text-[var(--lf-ink-muted)]">
                  No instrument-tagged movements in the selected period.
                </p>
              ) : (
                Object.entries(data.by_payment_mode).map(([mode, netAmt]) => (
                  <div
                    key={mode}
                    className="rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)] px-3.5 py-2 text-xs"
                  >
                    <span className="font-semibold text-[var(--lf-ink)]">{mode}: </span>
                    <span className="font-mono-tabular">{fmt(netAmt)}</span>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
