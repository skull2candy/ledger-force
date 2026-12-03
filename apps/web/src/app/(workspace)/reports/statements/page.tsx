"use client";

import * as React from "react";
import Link from "next/link";
import { Scale } from "lucide-react";
import {
  formatDecimalDisplay,
  type BalanceSheetResponse,
  type BranchSummary,
  type ProfitAndLossResponse,
  type StatementSectionGroup,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { ReportActionBar } from "@/components/reports/report-action-bar";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function FinancialStatementsPage() {
  const { context } = useSession();
  const [tab, setTab] = React.useState<"bs" | "pl">("bs");
  const [branches, setBranches] = React.useState<BranchSummary[]>([]);
  const [bs, setBs] = React.useState<BalanceSheetResponse | null>(null);
  const [pl, setPl] = React.useState<ProfitAndLossResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const company = context?.active_company ?? null;
  const activeFy = context?.active_financial_year ?? null;

  const [fyId, setFyId] = React.useState("");
  const [compFyId, setCompFyId] = React.useState("");
  const [fromDate, setFromDate] = React.useState("");
  const [toDate, setToDate] = React.useState("");
  const [branchId, setBranchId] = React.useState("");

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
    Promise.all([
      apiClient.getBalanceSheet(company.id, {
        financialYearId: fyId || activeFy?.id,
        asOfDate: toDate || undefined,
        comparativeFyId: compFyId || undefined,
        branchId: branchId || undefined,
      }),
      apiClient.getProfitAndLoss(company.id, {
        financialYearId: fyId || activeFy?.id,
        fromDate: fromDate || undefined,
        toDate: toDate || undefined,
        comparativeFyId: compFyId || undefined,
        branchId: branchId || undefined,
      }),
    ])
      .then(([bsRes, plRes]) => {
        if (!active) return;
        setBs(bsRes);
        setPl(plRes);
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiClientError ? err.message : "Failed to load statements.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [company, activeFy?.id, fyId, compFyId, fromDate, toDate, branchId]);

  if (!context) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Financial Statements (Indian Schedule III Presentation)"
        description="Reconciled directly to posted General Ledger entries using configurable account mappings."
        actions={
          company ? (
            <>
              <div className="no-print flex items-center gap-1 rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface)] p-0.5">
                <Button
                  size="sm"
                  variant={tab === "bs" ? "primary" : "ghost"}
                  onClick={() => setTab("bs")}
                >
                  Balance Sheet
                </Button>
                <Button
                  size="sm"
                  variant={tab === "pl" ? "primary" : "ghost"}
                  onClick={() => setTab("pl")}
                >
                  Profit &amp; Loss
                </Button>
              </div>
              <ReportActionBar
                companyId={company.id}
                reportSlug={tab === "bs" ? "balance-sheet" : "profit-and-loss"}
                exportParams={{
                  financial_year_id: fyId || activeFy?.id,
                  from_date: fromDate || undefined,
                  to_date: toDate || undefined,
                  as_of_date: toDate || undefined,
                  branch_id: branchId || undefined,
                }}
              />
            </>
          ) : undefined
        }
      />

      {error ? <Alert variant="error">{error}</Alert> : null}

      {!company ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
            <Scale className="h-8 w-8 text-[var(--lf-ink-subtle)]" />
            <p className="text-xs text-[var(--lf-ink-muted)]">
              Create or select an active company to view financial statements.
            </p>
            <Link href="/companies">
              <Button size="sm">Go to Companies</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <>
          <Card className="no-print">
            <CardContent className="grid gap-3 pt-4 sm:grid-cols-5">
              <div>
                <Label htmlFor="st-fy">Financial Year</Label>
                <Select
                  id="st-fy"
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
                <Label htmlFor="st-comp">Comparative Period</Label>
                <Select
                  id="st-comp"
                  value={compFyId}
                  onChange={(e) => setCompFyId(e.target.value)}
                  className="mt-1 h-8 text-xs"
                >
                  <option value="">None</option>
                  {context.financial_years
                    .filter((f) => f.id !== fyId)
                    .map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.label}
                      </option>
                    ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="st-from">From Date (P&amp;L)</Label>
                <Input
                  id="st-from"
                  type="date"
                  value={fromDate}
                  onChange={(e) => setFromDate(e.target.value)}
                  className="mt-1 h-8 font-mono-tabular text-xs"
                />
              </div>
              <div>
                <Label htmlFor="st-to">To / As-of Date</Label>
                <Input
                  id="st-to"
                  type="date"
                  value={toDate}
                  onChange={(e) => setToDate(e.target.value)}
                  className="mt-1 h-8 font-mono-tabular text-xs"
                />
              </div>
              <div>
                <Label htmlFor="st-branch">Branch</Label>
                <Select
                  id="st-branch"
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
            </CardContent>
          </Card>

          {loading ? (
            <Card>
              <CardContent className="py-10 text-xs text-[var(--lf-ink-muted)]">
                Compiling statement from posted General Ledger...
              </CardContent>
            </Card>
          ) : tab === "bs" && bs ? (
            <Card>
              <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 space-y-0">
                <div>
                  <CardTitle>
                    Balance Sheet as at {bs.as_of_date} ({bs.currency_code})
                  </CardTitle>
                  <CardDescription>
                    I. Equity &amp; Liabilities · II. Assets
                  </CardDescription>
                </div>
                <Badge variant={bs.is_reconciled ? "success" : "danger"}>
                  {bs.is_reconciled
                    ? "RECONCILED (Assets = Equity + Liabilities)"
                    : `DIFFERENCE: ${bs.difference}`}
                </Badge>
              </CardHeader>
              <CardContent className="grid gap-6 lg:grid-cols-2">
                <StatementSideTable
                  title="I. EQUITY AND LIABILITIES"
                  sections={bs.equity_and_liabilities}
                  currencyCode={bs.currency_code}
                  hasComparative={Boolean(bs.comparative_as_of_date)}
                  totalLabel="Total Equity & Liabilities"
                  totalAmount={bs.total_equity_and_liabilities}
                  comparativeTotal={bs.comparative_total_equity_and_liabilities}
                />
                <StatementSideTable
                  title="II. ASSETS"
                  sections={bs.assets}
                  currencyCode={bs.currency_code}
                  hasComparative={Boolean(bs.comparative_as_of_date)}
                  totalLabel="Total Assets"
                  totalAmount={bs.total_assets}
                  comparativeTotal={bs.comparative_total_assets}
                />
              </CardContent>
            </Card>
          ) : pl ? (
            <Card>
              <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 space-y-0">
                <div>
                  <CardTitle>
                    Statement of Profit &amp; Loss ({pl.from_date} to {pl.to_date})
                  </CardTitle>
                  <CardDescription>
                    Gross Profit: {pl.currency_code}{" "}
                    {formatDecimalDisplay(pl.gross_profit, pl.currency_code)} · Net Profit:{" "}
                    {pl.currency_code}{" "}
                    {formatDecimalDisplay(pl.net_profit, pl.currency_code)}
                  </CardDescription>
                </div>
                <Badge variant={Number(pl.net_profit) >= 0 ? "success" : "warning"}>
                  Net {Number(pl.net_profit) >= 0 ? "Profit" : "Loss"}: {pl.currency_code}{" "}
                  {formatDecimalDisplay(pl.net_profit, pl.currency_code)}
                </Badge>
              </CardHeader>
              <CardContent className="grid gap-6 lg:grid-cols-2">
                <StatementSideTable
                  title="I. INCOME"
                  sections={pl.income_sections}
                  currencyCode={pl.currency_code}
                  hasComparative={Boolean(pl.comparative_from_date)}
                  totalLabel="Total Income"
                  totalAmount={pl.total_income}
                  comparativeTotal={null}
                />
                <StatementSideTable
                  title="II. EXPENSES"
                  sections={pl.expense_sections}
                  currencyCode={pl.currency_code}
                  hasComparative={Boolean(pl.comparative_from_date)}
                  totalLabel="Total Expenses"
                  totalAmount={pl.total_expense}
                  comparativeTotal={null}
                />
              </CardContent>
            </Card>
          ) : null}
        </>
      )}
    </div>
  );
}

function StatementSideTable({
  title,
  sections,
  currencyCode,
  hasComparative,
  totalLabel,
  totalAmount,
  comparativeTotal,
}: {
  title: string;
  sections: StatementSectionGroup[];
  currencyCode: string;
  hasComparative: boolean;
  totalLabel: string;
  totalAmount: string;
  comparativeTotal: string | null;
}) {
  return (
    <div className="rounded-md border border-[var(--lf-border)]">
      <div className="border-b border-[var(--lf-border)] bg-[var(--lf-surface-muted)] px-3.5 py-2 text-xs font-semibold tracking-wide">
        {title}
      </div>
      <DataTable>
        <TableHead>
          <tr>
            <Th>Particulars</Th>
            <Th className="text-right">Current ({currencyCode})</Th>
            {hasComparative ? <Th className="text-right">Comparative</Th> : null}
          </tr>
        </TableHead>
        <TableBody>
          {sections.map((sec) => (
            <React.Fragment key={sec.section}>
              <tr className="bg-[var(--lf-surface-muted)]/40 font-semibold">
                <Td>{sec.label}</Td>
                <Td className="text-right font-mono-tabular">
                  {formatDecimalDisplay(sec.total, currencyCode)}
                </Td>
                {hasComparative ? (
                  <Td className="text-right font-mono-tabular">
                    {sec.comparative_total
                      ? formatDecimalDisplay(sec.comparative_total, currencyCode)
                      : "—"}
                  </Td>
                ) : null}
              </tr>
              {sec.items.map((item, idx) => (
                <tr key={`${sec.section}-${item.ledger_id ?? idx}`}>
                  <Td className="pl-6">
                    {item.ledger_id ? (
                      <Link
                        href={`/reports/books?tab=gl&ledgerId=${item.ledger_id}`}
                        className="text-[var(--lf-accent)] hover:underline"
                      >
                        {item.ledger_code ? `${item.ledger_code} — ` : ""}
                        {item.ledger_name}
                      </Link>
                    ) : (
                      <span>{item.ledger_name}</span>
                    )}
                  </Td>
                  <Td className="text-right font-mono-tabular">
                    {formatDecimalDisplay(item.amount, currencyCode)}
                  </Td>
                  {hasComparative ? (
                    <Td className="text-right font-mono-tabular text-[var(--lf-ink-muted)]">
                      {item.comparative_amount
                        ? formatDecimalDisplay(item.comparative_amount, currencyCode)
                        : "—"}
                    </Td>
                  ) : null}
                </tr>
              ))}
            </React.Fragment>
          ))}
          <tr className="border-t-2 border-[var(--lf-border-strong)] bg-[var(--lf-surface-muted)] font-semibold">
            <Td>{totalLabel}</Td>
            <Td className="text-right font-mono-tabular">
              {formatDecimalDisplay(totalAmount, currencyCode)}
            </Td>
            {hasComparative ? (
              <Td className="text-right font-mono-tabular">
                {comparativeTotal ? formatDecimalDisplay(comparativeTotal, currencyCode) : "—"}
              </Td>
            ) : null}
          </tr>
        </TableBody>
      </DataTable>
    </div>
  );
}
