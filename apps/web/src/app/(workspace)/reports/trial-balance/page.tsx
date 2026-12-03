"use client";

import * as React from "react";
import Link from "next/link";
import { FileSpreadsheet } from "lucide-react";
import {
  formatDecimalDisplay,
  type BranchSummary,
  type CostCentre,
  type TrialBalanceResponse,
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

export default function TrialBalancePage() {
  const { context } = useSession();
  const [tb, setTb] = React.useState<TrialBalanceResponse | null>(null);
  const [branches, setBranches] = React.useState<BranchSummary[]>([]);
  const [costCentres, setCostCentres] = React.useState<CostCentre[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const company = context?.active_company ?? null;
  const activeFy = context?.active_financial_year ?? null;

  const [fyId, setFyId] = React.useState("");
  const [fromDate, setFromDate] = React.useState("");
  const [toDate, setToDate] = React.useState("");
  const [branchId, setBranchId] = React.useState("");
  const [costCentreId, setCostCentreId] = React.useState("");
  const [sortBy, setSortBy] = React.useState("code");
  const [sortOrder, setSortOrder] = React.useState<"asc" | "desc">("asc");

  React.useEffect(() => {
    if (activeFy && !fyId) {
      setFyId(activeFy.id);
      setFromDate(activeFy.start_date);
      setToDate(activeFy.end_date);
    }
  }, [activeFy, fyId]);

  React.useEffect(() => {
    if (!company) return;
    Promise.all([
      apiClient.listBranches(company.id),
      apiClient.listCostCentres(company.id),
    ])
      .then(([b, c]) => {
        setBranches(b);
        setCostCentres(c);
      })
      .catch(() => {});
  }, [company]);

  React.useEffect(() => {
    if (!company) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    apiClient
      .getTrialBalance(company.id, {
        financialYearId: fyId || activeFy?.id,
        fromDate: fromDate || undefined,
        toDate: toDate || undefined,
        branchId: branchId || undefined,
        costCentreId: costCentreId || undefined,
        sortBy,
        sortOrder,
      })
      .then((res) => {
        if (active) setTb(res);
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiClientError ? err.message : "Failed to load Trial Balance.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [company, activeFy?.id, fyId, fromDate, toDate, branchId, costCentreId, sortBy, sortOrder]);

  if (!context) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Trial Balance"
        description="Click any ledger to drill down into its General Ledger statement and underlying vouchers."
        badges={
          tb ? (
            <Badge variant={tb.is_balanced ? "positive" : "danger"}>
              {tb.is_balanced ? "BOOKS BALANCED (Dr = Cr)" : "IMBALANCE DETECTED"}
            </Badge>
          ) : undefined
        }
        actions={
          company ? (
            <ReportActionBar
              companyId={company.id}
              reportSlug="trial-balance"
              exportParams={{
                financial_year_id: fyId || activeFy?.id,
                from_date: fromDate || undefined,
                to_date: toDate || undefined,
                branch_id: branchId || undefined,
              }}
            />
          ) : undefined
        }
      />

      {error ? <Alert variant="error">{error}</Alert> : null}

      {!company ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
            <FileSpreadsheet className="h-8 w-8 text-[var(--lf-ink-subtle)]" />
            <p className="text-xs text-[var(--lf-ink-muted)]">
              Create or select an active company to view its Trial Balance.
            </p>
            <Link href="/companies">
              <Button size="sm">Go to Companies</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader className="space-y-3">
            <div>
              <CardTitle>
                {company.name} · {tb?.financial_year_label ?? activeFy?.label ?? "Financial Year"}
              </CardTitle>
              <CardDescription>
                All figures presented in base currency ({company.base_currency}).
              </CardDescription>
            </div>
            <div className="no-print grid gap-2 sm:grid-cols-6">
              <div>
                <Label htmlFor="tb-fy">Financial Year</Label>
                <Select
                  id="tb-fy"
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
                <Label htmlFor="tb-from">From Date</Label>
                <Input
                  id="tb-from"
                  type="date"
                  value={fromDate}
                  onChange={(e) => setFromDate(e.target.value)}
                  className="mt-1 h-8 font-mono-tabular text-xs"
                />
              </div>
              <div>
                <Label htmlFor="tb-to">To Date</Label>
                <Input
                  id="tb-to"
                  type="date"
                  value={toDate}
                  onChange={(e) => setToDate(e.target.value)}
                  className="mt-1 h-8 font-mono-tabular text-xs"
                />
              </div>
              <div>
                <Label htmlFor="tb-branch">Branch</Label>
                <Select
                  id="tb-branch"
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
              <div>
                <Label htmlFor="tb-cc">Cost Centre</Label>
                <Select
                  id="tb-cc"
                  value={costCentreId}
                  onChange={(e) => setCostCentreId(e.target.value)}
                  className="mt-1 h-8 text-xs"
                >
                  <option value="">All Cost Centres</option>
                  {costCentres.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.code} — {c.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="tb-sort">Sort</Label>
                <Select
                  id="tb-sort"
                  value={`${sortBy}:${sortOrder}`}
                  onChange={(e) => {
                    const [col, ord] = e.target.value.split(":");
                    setSortBy(col);
                    setSortOrder(ord as "asc" | "desc");
                  }}
                  className="mt-1 h-8 text-xs"
                >
                  <option value="code:asc">Code (A → Z)</option>
                  <option value="name:asc">Name (A → Z)</option>
                  <option value="closing_debit:desc">Closing Dr (High → Low)</option>
                  <option value="closing_credit:desc">Closing Cr (High → Low)</option>
                </Select>
              </div>
            </div>
          </CardHeader>

          <CardContent className="p-0">
            {loading ? (
              <div className="px-5 py-8 text-xs text-[var(--lf-ink-muted)]">
                Computing Trial Balance...
              </div>
            ) : !tb || tb.rows.length === 0 ? (
              <div className="px-5 py-8 text-xs text-[var(--lf-ink-muted)]">
                No opening balances or posted journal entries found for this filter.
              </div>
            ) : (
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Code</Th>
                    <Th>Ledger (Drill-down)</Th>
                    <Th>Group</Th>
                    <Th className="text-right">Opening Dr</Th>
                    <Th className="text-right">Opening Cr</Th>
                    <Th className="text-right">Period Dr</Th>
                    <Th className="text-right">Period Cr</Th>
                    <Th className="text-right">Closing Dr</Th>
                    <Th className="text-right">Closing Cr</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {tb.rows.map((row) => (
                    <tr key={row.ledger_id} className="hover:bg-[var(--lf-surface-muted)]/50">
                      <Td className="font-mono-tabular font-semibold">{row.ledger_code}</Td>
                      <Td className="font-medium">
                        <Link
                          href={`/reports/books?tab=gl&ledgerId=${row.ledger_id}`}
                          className="text-[var(--lf-accent)] hover:underline"
                        >
                          {row.ledger_name}
                        </Link>
                      </Td>
                      <Td className="text-[var(--lf-ink-muted)]">{row.account_group_name}</Td>
                      <Td className="text-right font-mono-tabular">
                        {formatDecimalDisplay(row.opening_debit, tb.currency_code)}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatDecimalDisplay(row.opening_credit, tb.currency_code)}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatDecimalDisplay(row.period_debit, tb.currency_code)}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatDecimalDisplay(row.period_credit, tb.currency_code)}
                      </Td>
                      <Td className="text-right font-mono-tabular font-semibold">
                        {formatDecimalDisplay(row.closing_debit, tb.currency_code)}
                      </Td>
                      <Td className="text-right font-mono-tabular font-semibold">
                        {formatDecimalDisplay(row.closing_credit, tb.currency_code)}
                      </Td>
                    </tr>
                  ))}
                  <tr className="border-t-2 border-[var(--lf-border-strong)] bg-[var(--lf-surface-muted)] font-semibold">
                    <Td colSpan={3}>Total ({tb.currency_code})</Td>
                    <Td className="text-right font-mono-tabular">
                      {formatDecimalDisplay(tb.total_opening_debit, tb.currency_code)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatDecimalDisplay(tb.total_opening_credit, tb.currency_code)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatDecimalDisplay(tb.total_period_debit, tb.currency_code)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatDecimalDisplay(tb.total_period_credit, tb.currency_code)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatDecimalDisplay(tb.total_closing_debit, tb.currency_code)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatDecimalDisplay(tb.total_closing_credit, tb.currency_code)}
                    </Td>
                  </tr>
                </TableBody>
              </DataTable>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
