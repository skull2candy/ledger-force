"use client";

import * as React from "react";
import Link from "next/link";
import { BarChart3, PieChart, TrendingUp } from "lucide-react";
import {
  formatDecimalDisplay,
  type BudgetVarianceResponse,
  type CostAnalysisResponse,
  type ProjectProfitabilityResponse,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { ChartCard } from "@/components/charts/chart-card";
import { LazyBudgetVsActualChart } from "@/components/dashboard/lazy-charts";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function CostingAnalysisPage() {
  const { context } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const fyId = context?.active_financial_year?.id ?? "";
  const currency = context?.active_company?.base_currency ?? "INR";

  const [profitability, setProfitability] = React.useState<ProjectProfitabilityResponse | null>(null);
  const [variance, setVariance] = React.useState<BudgetVarianceResponse | null>(null);
  const [analysis, setAnalysis] = React.useState<CostAnalysisResponse | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [p, v, a] = await Promise.all([
        apiClient.getProjectProfitabilityReport(companyId, { financialYearId: fyId || undefined }),
        apiClient.getBudgetVarianceReport(companyId, { financialYearId: fyId || undefined }),
        apiClient.getCostAnalysisReport(companyId, fyId || undefined),
      ]);
      setProfitability(p);
      setVariance(v);
      setAnalysis(a);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load costing reports.");
    }
  }, [companyId, fyId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  if (!context?.active_company) {
    return (
      <Alert variant="warning">
        Select an active company to view Project Profitability, Budget Variance &amp; Cost Analysis.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Project Profitability, Budget Variance & Cost Analysis"
        description="Live GL reconciliation across Cost Centres, Allocated Overheads, and Approved Budgets."
        actions={
          <Link href="/costing/overview">
            <Button variant="secondary" size="sm">
              Budgets &amp; Allocations Setup
            </Button>
          </Link>
        }
      />

      {error ? <Alert variant="danger">{error}</Alert> : null}

      {/* Cost Analysis Summary */}
      {analysis ? (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <PieChart className="h-4 w-4 text-[var(--lf-accent)]" />
              Company Cost Analysis &amp; GL Coverage
            </CardTitle>
            <CardDescription>
              Total GL Expense: {formatDecimalDisplay(analysis.total_gl_expense, currency)} · Cost-Centre Tagged:{" "}
              {formatDecimalDisplay(analysis.allocated_gl_expense, currency)} · Unallocated:{" "}
              {formatDecimalDisplay(analysis.unallocated_gl_expense, currency)}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <DataTable>
              <TableHead>
                <tr>
                  <Th>Category</Th>
                  <Th className="text-right">Centres</Th>
                  <Th className="text-right">Debit</Th>
                  <Th className="text-right">Credit</Th>
                  <Th className="text-right">Net Expense</Th>
                  <Th className="text-right">Share %</Th>
                </tr>
              </TableHead>
              <TableBody>
                {analysis.categories.map((c) => (
                  <tr key={c.category_id}>
                    <Td>
                      <span className="font-mono text-xs">{c.category_code}</span> — {c.category_name}
                    </Td>
                    <Td className="text-right font-mono">{c.centre_count}</Td>
                    <Td className="text-right font-mono">{formatDecimalDisplay(c.total_debit, currency)}</Td>
                    <Td className="text-right font-mono">{formatDecimalDisplay(c.total_credit, currency)}</Td>
                    <Td className="text-right font-mono font-medium">
                      {formatDecimalDisplay(c.net_expense, currency)}
                    </Td>
                    <Td className="text-right font-mono">{c.share_percent}%</Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      ) : null}

      {/* Project & Department Profitability */}
      {profitability ? (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <TrendingUp className="h-4 w-4 text-[var(--lf-accent)]" />
              Project &amp; Cost Centre Profitability
            </CardTitle>
            <CardDescription>
              Net Profit Total: {formatDecimalDisplay(profitability.total_net_profit, currency)} across{" "}
              {profitability.rows.length} cost centres.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <DataTable>
              <TableHead>
                <tr>
                  <Th>Code / Name</Th>
                  <Th>Type</Th>
                  <Th className="text-right">GL Revenue</Th>
                  <Th className="text-right">Direct Exp</Th>
                  <Th className="text-right">Alloc. Overhead</Th>
                  <Th className="text-right">Net Profit</Th>
                  <Th className="text-right">Margin %</Th>
                </tr>
              </TableHead>
              <TableBody>
                {profitability.rows.map((r) => (
                  <tr key={r.cost_centre_id}>
                    <Td>
                      <div className="font-mono text-xs font-medium">{r.cost_centre_code}</div>
                      <div className="text-xs text-[var(--lf-ink-muted)]">{r.cost_centre_name}</div>
                    </Td>
                    <Td>
                      <Badge variant="muted">{r.centre_type}</Badge>
                    </Td>
                    <Td className="text-right font-mono">{formatDecimalDisplay(r.gl_revenue, currency)}</Td>
                    <Td className="text-right font-mono">
                      {formatDecimalDisplay(r.gl_direct_expense, currency)}
                    </Td>
                    <Td className="text-right font-mono">
                      {formatDecimalDisplay(r.allocated_overhead, currency)}
                    </Td>
                    <Td className="text-right font-mono font-medium">
                      {formatDecimalDisplay(r.net_profit, currency)}
                    </Td>
                    <Td className="text-right font-mono">{r.margin_percent}%</Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      ) : null}

      {/* Budget Variance */}
      {variance ? (
        <div className="space-y-4">
        <ChartCard
          title="Budgeted vs Actual Cost Centre Variance"
          subtitle="Visual comparison of approved budgets against live GL actuals"
          unitLabel={currency}
          isEmpty={variance.rows.length === 0}
        >
          <LazyBudgetVsActualChart
            currencyCode={currency}
            items={variance.rows.slice(0, 10).map((r) => ({
              name: `${r.cost_centre_code} · ${r.ledger_code}`,
              amount: r.budgeted_amount,
              secondary_amount: r.actual_amount,
            }))}
          />
        </ChartCard>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <BarChart3 className="h-4 w-4 text-[var(--lf-accent)]" />
              Departmental &amp; Project Budget Variance
            </CardTitle>
            <CardDescription>
              Budgeted: {formatDecimalDisplay(variance.total_budgeted, currency)} · Actual:{" "}
              {formatDecimalDisplay(variance.total_actual, currency)} · Net Variance:{" "}
              {formatDecimalDisplay(variance.total_variance, currency)}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <DataTable>
              <TableHead>
                <tr>
                  <Th>Budget</Th>
                  <Th>Cost Centre</Th>
                  <Th>Ledger</Th>
                  <Th className="text-right">Budgeted</Th>
                  <Th className="text-right">Actual GL</Th>
                  <Th className="text-right">Variance</Th>
                  <Th>Status</Th>
                </tr>
              </TableHead>
              <TableBody>
                {variance.rows.map((r, idx) => (
                  <tr key={`${r.budget_id}-${r.ledger_id}-${r.period_month}-${idx}`}>
                    <Td className="font-mono text-xs">{r.budget_code}</Td>
                    <Td>
                      {r.cost_centre_code} — {r.cost_centre_name}
                    </Td>
                    <Td>
                      {r.ledger_code} — {r.ledger_name}
                    </Td>
                    <Td className="text-right font-mono">
                      {formatDecimalDisplay(r.budgeted_amount, currency)}
                    </Td>
                    <Td className="text-right font-mono">
                      {formatDecimalDisplay(r.actual_amount, currency)}
                    </Td>
                    <Td className="text-right font-mono">
                      {formatDecimalDisplay(r.variance_amount, currency)}
                    </Td>
                    <Td>
                      <Badge variant={r.over_budget ? "danger" : "success"}>
                        {r.over_budget ? `OVER (${r.utilization_percent}%)` : `OK (${r.utilization_percent}%)`}
                      </Badge>
                    </Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
        </div>
      ) : null}
    </div>
  );
}
