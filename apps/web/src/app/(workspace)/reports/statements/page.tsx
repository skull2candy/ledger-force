"use client";

import * as React from "react";
import Link from "next/link";
import {
  ArrowDownToLine, ArrowUpRight, BookOpen, CalendarRange, ClipboardCheck,
  FileChartColumn, RefreshCw, Scale, Wallet,
} from "lucide-react";
import {
  formatCurrencyAmount,
  type BalanceSheetResponse,
  type BranchSummary,
  type CashFlowResponse,
  type CompanySummary,
  type FinancialYearSummary,
  type ProfitAndLossResponse,
  type TrialBalanceResponse,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { LedgerDrilldown } from "@/components/reports/ledger-drilldown";
import { ReportActionBar } from "@/components/reports/report-action-bar";
import {
  BalanceStatement, CashFlowStatement, ProfitStatement, TrialBalanceStatement,
} from "@/components/reports/workspace-statements";
import { YearEndReview } from "@/components/reports/year-end-review";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/ui/state-blocks";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { apiClient, formatApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import styles from "./statements.module.css";

const reportTabs = [
  { id: "balance-sheet", label: "Balance Sheet", title: "Total assets", icon: Scale },
  { id: "profit-and-loss", label: "Profit & Loss", title: "Net profit / loss", icon: FileChartColumn },
  { id: "cash-flow", label: "Cash Flow", title: "Closing cash", icon: Wallet },
  { id: "trial-balance", label: "Trial Balance", title: "Trial Balance", icon: BookOpen },
] as const;

type ReportId = (typeof reportTabs)[number]["id"];

interface Filters {
  yearId: string;
  from: string;
  through: string;
  comparisonId: string;
  branchId: string;
}

interface ReportSnapshot {
  filters: Filters;
  revision: number;
  "balance-sheet": PromiseSettledResult<BalanceSheetResponse>;
  "profit-and-loss": PromiseSettledResult<ProfitAndLossResponse>;
  "cash-flow": PromiseSettledResult<CashFlowResponse>;
  "trial-balance": PromiseSettledResult<TrialBalanceResponse>;
}

function fullYear(year: FinancialYearSummary): Filters {
  return { yearId: year.id, from: year.start_date, through: year.end_date, comparisonId: "", branchId: "" };
}

function dateLabel(date: string) {
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
  }).format(new Date(`${date}T00:00:00Z`));
}

function sameFilters(first: Filters, second: Filters) {
  return first.yearId === second.yearId && first.from === second.from && first.through === second.through
    && first.comparisonId === second.comparisonId && first.branchId === second.branchId;
}

export default function FinancialStatementsPage() {
  const { context } = useSession();
  const company = context?.active_company;
  const years = context?.financial_years ?? [];
  const initialYear = context?.active_financial_year ?? years[0];

  if (!company || !initialYear) {
    return (
      <div className="space-y-5">
        <h1 className="text-2xl font-semibold tracking-tight">Financial statements</h1>
        <EmptyState
          title={company ? "Set up a financial year" : "Select a company"}
          message="Financial statements use the selected company’s posted ledger."
          action={
            <Link className="font-semibold text-[var(--lf-accent)] hover:underline"
              href={company ? "/financial-years" : "/companies"}>
              {company ? "Open Financial Years" : "Open Companies"}
            </Link>
          }
        />
      </div>
    );
  }

  return <StatementsWorkspace key={`${company.id}:${initialYear.id}`} company={company}
    years={years.length ? years : [initialYear]} initialYear={initialYear} />;
}

function StatementsWorkspace({ company, years, initialYear }: {
  company: CompanySummary;
  years: FinancialYearSummary[];
  initialYear: FinancialYearSummary;
}) {
  const { hasPermission, refreshContext } = useSession();
  const [tab, setTab] = React.useState<ReportId | "year-end">("balance-sheet");
  const [draft, setDraft] = React.useState(() => fullYear(initialYear));
  const [filters, setFilters] = React.useState(() => fullYear(initialYear));
  const [revision, setRevision] = React.useState(0);
  const [snapshot, setSnapshot] = React.useState<ReportSnapshot | null>(null);
  const [branches, setBranches] = React.useState<BranchSummary[]>([]);
  const [branchError, setBranchError] = React.useState<string | null>(null);
  const [ledger, setLedger] = React.useState<{ id: string; name: string } | null>(null);
  const companyId = company.id;
  const year = years.find((item) => item.id === filters.yearId) ?? initialYear;
  const draftYear = years.find((item) => item.id === draft.yearId) ?? initialYear;

  React.useEffect(() => {
    let ignore = false;
    apiClient.listBranches(companyId).then((result) => {
      if (!ignore) {
        setBranches(result);
        setBranchError(null);
      }
    }).catch((err: unknown) => {
      if (!ignore) setBranchError(formatApiError(err));
    });
    return () => { ignore = true; };
  }, [companyId, revision]);

  React.useEffect(() => {
    let ignore = false;
    const params = {
      financialYearId: filters.yearId,
      fromDate: filters.from,
      toDate: filters.through,
      branchId: filters.branchId || undefined,
    };
    const comparativeFyId = filters.comparisonId || undefined;
    void Promise.allSettled([
      apiClient.getBalanceSheet(companyId, {
        financialYearId: params.financialYearId, asOfDate: params.toDate, branchId: params.branchId, comparativeFyId,
      }),
      apiClient.getProfitAndLoss(companyId, { ...params, comparativeFyId }),
      apiClient.getCashFlow(companyId, { ...params, method: "DIRECT" }),
      apiClient.getTrialBalance(companyId, params),
    ]).then(([balance, profit, cash, trial]) => {
      if (!ignore) setSnapshot({
        filters, revision, "balance-sheet": balance, "profit-and-loss": profit, "cash-flow": cash,
        "trial-balance": trial,
      });
    });
    return () => { ignore = true; };
  }, [companyId, filters, revision]);

  const current = snapshot?.filters === filters && snapshot.revision === revision ? snapshot : null;
  const balance = current?.["balance-sheet"];
  const profit = current?.["profit-and-loss"];
  const cash = current?.["cash-flow"];
  const trial = current?.["trial-balance"];
  const currency = company.base_currency;
  const metrics: Record<ReportId, string> = {
    "balance-sheet": balance?.status === "fulfilled" ? formatCurrencyAmount(balance.value.total_assets, currency) : "—",
    "profit-and-loss": profit?.status === "fulfilled" ? formatCurrencyAmount(profit.value.net_profit, currency) : "—",
    "cash-flow": cash?.status === "fulfilled" ? formatCurrencyAmount(cash.value.closing_cash_and_equivalents, currency) : "—",
    "trial-balance": trial?.status === "fulfilled" ? (trial.value.is_balanced ? "Balanced" : "Review needed") : "—",
  };
  const compareYear = years.find((item) => item.id === filters.comparisonId);
  const branch = branches.find((item) => item.id === filters.branchId);
  const refresh = () => setRevision((value) => value + 1);
  const closeLedger = React.useCallback(() => setLedger(null), []);

  function openLedger(id: string, name: string) {
    setLedger({ id, name });
  }

  function openFullYearReport(report: ReportId) {
    const next = fullYear(year);
    setFilters(next);
    setDraft(next);
    setTab(report);
  }

  function applyFilters(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (draft.from <= draft.through && !sameFilters(draft, filters)) {
      setFilters(draft);
    }
  }

  function updateDraft<K extends keyof Filters>(key: K, value: Filters[K]) {
    setDraft((prev) => ({ ...prev, [key]: value }));
  }

  const exportParams = {
    financial_year_id: filters.yearId,
    from_date: filters.from,
    to_date: filters.through,
    as_of_date: filters.through,
    branch_id: filters.branchId || undefined,
    comparative_fy_id: filters.comparisonId || undefined,
    method: "DIRECT",
  };

  return (
    <div className="min-w-0 space-y-5">
      <section className={cn(styles.hero, "no-print")}>
        <div>
          <div className="flex flex-wrap items-center gap-2 text-xs font-semibold text-[#c8e9e1]">
            <CalendarRange aria-hidden className="h-4 w-4" />
            {company.name} <span aria-hidden>·</span> {year.label}
          </div>
          <h1>Financial statements</h1>
          <p className="mt-3 max-w-xl text-sm leading-relaxed text-[#d4e8e5]">
            Prepare accounts from posted entries, trace balances to vouchers, and review the year-end close.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => setTab("year-end")} className={styles.heroAction}>
            <ClipboardCheck aria-hidden className="h-4 w-4" /> Year-end review
          </button>
          <a
            className={cn(styles.heroAction, styles.primaryAction)}
            href={apiClient.reportExportUrl(companyId, "year-end", "xlsx", { financial_year_id: year.id })}
            title={`Download the full-year accounts for ${year.label}`}
          >
            <ArrowDownToLine aria-hidden className="h-4 w-4" /> Accounts pack
          </a>
        </div>
      </section>

      <form className="no-print rounded-2xl border border-[var(--lf-border)] bg-[var(--lf-surface)] p-3.5 sm:p-4"
        aria-label="Statement filters" onSubmit={applyFilters}>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="text-sm font-semibold">Reporting period</div>
          <Button type="button" variant="ghost" size="sm" onClick={refresh} disabled={!current}>
            <RefreshCw aria-hidden className="h-3.5 w-3.5" /> Refresh
          </Button>
        </div>
        <div className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-[repeat(3,minmax(0,1fr))_minmax(8.5rem,1fr)_minmax(8.5rem,1fr)_auto]">
          <div>
            <Label htmlFor="accounts-year">Financial year</Label>
            <Select id="accounts-year" className="mt-1" value={draft.yearId} onChange={(event) => {
              const selected = years.find((item) => item.id === event.target.value);
              if (!selected) return;
              setDraft((prev) => ({ ...fullYear(selected), branchId: prev.branchId,
                comparisonId: selected.id === prev.comparisonId ? "" : prev.comparisonId }));
            }}>
              {years.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
            </Select>
          </div>
          <div>
            <Label htmlFor="accounts-comparison">Compare with</Label>
            <Select id="accounts-comparison" className="mt-1" value={draft.comparisonId}
              onChange={(event) => updateDraft("comparisonId", event.target.value)}>
              <option value="">No comparison</option>
              {years.filter((item) => item.id !== draft.yearId)
                .map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
            </Select>
          </div>
          <div>
            <Label htmlFor="accounts-branch">Branch</Label>
            <Select id="accounts-branch" className="mt-1" value={draft.branchId}
              onChange={(event) => updateDraft("branchId", event.target.value)}>
              <option value="">All branches</option>
              {branches.filter((item) => item.is_active).map((item) =>
                <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </div>
          <div>
            <Label htmlFor="accounts-from">From</Label>
            <Input required id="accounts-from" type="date" className="mt-1 min-w-0"
              min={draftYear.start_date} max={draft.through || draftYear.end_date} value={draft.from}
              onChange={(event) => updateDraft("from", event.target.value)} />
          </div>
          <div>
            <Label htmlFor="accounts-through">Through / as of</Label>
            <Input required id="accounts-through" type="date" className="mt-1 min-w-0"
              min={draft.from || draftYear.start_date} max={draftYear.end_date} value={draft.through}
              onChange={(event) => updateDraft("through", event.target.value)} />
          </div>
          <Button type="submit" disabled={sameFilters(draft, filters) || !draft.from || !draft.through
            || draft.from > draft.through}>
            Apply filters
          </Button>
        </div>
        {branchError && <div className="mt-2"><Alert variant="warning">Branch list unavailable. {branchError}</Alert></div>}
      </form>

      <div className="no-print grid grid-cols-2 gap-2.5 lg:grid-cols-4" aria-label="Financial summary">
        {reportTabs.map(({ id, title, icon: Icon }) => (
          <button type="button" key={id} className={styles.metric} aria-pressed={tab === id} onClick={() => setTab(id)}>
            <span className="flex items-center justify-between gap-1.5 text-xs font-medium text-[var(--lf-ink-muted)]">
              <span className="flex items-center gap-1.5"><Icon aria-hidden className="h-4 w-4 text-[var(--lf-teal)]" />{title}</span>
              <ArrowUpRight aria-hidden className="h-3.5 w-3.5 shrink-0 text-[var(--lf-ink-subtle)]" />
            </span>
            <span className={styles.metricValue}>{metrics[id]}</span>
          </button>
        ))}
      </div>

      <Tabs value={tab} onValueChange={(value) => setTab(value as typeof tab)}>
        <TabsList className="no-print gap-1 rounded-xl" aria-label="Financial reports">
          {reportTabs.map(({ id, label }) => <TabsTrigger value={id} key={id}>{label}</TabsTrigger>)}
          <TabsTrigger value="year-end">Year-end review</TabsTrigger>
        </TabsList>

        {reportTabs.map(({ id, label }) => {
          const result = current?.[id];
          return (
            <TabsContent value={id} key={id}>
              {tab === id && (
                <section className={cn(styles.report, "rounded-2xl border border-[var(--lf-border)] bg-[var(--lf-surface)] p-4 sm:p-6")}>
                  <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="hidden text-sm font-semibold print:block">{company.name} · {year.label}</p>
                      <h2 className="text-xl font-semibold tracking-tight">{label}</h2>
                      <p className="mt-1 text-sm text-[var(--lf-ink-muted)]">
                        {id === "balance-sheet" ? `As at ${dateLabel(filters.through)}` :
                          `${dateLabel(filters.from)} – ${dateLabel(filters.through)}`}
                        {" · "}{branch?.name ?? (filters.branchId ? "Selected branch" : "All branches")}
                        {" · "}{currency}{id === "cash-flow" ? " · Direct method" : ""}
                      </p>
                      {compareYear && (id === "balance-sheet" || id === "profit-and-loss") && (
                        <p className="mt-1 text-xs text-[var(--lf-ink-muted)]">Compared with full year {compareYear.label}</p>
                      )}
                    </div>
                    {result?.status === "fulfilled" && (
                      <ReportActionBar companyId={companyId} reportSlug={id} exportParams={exportParams} />
                    )}
                  </div>
                  {!result ? <LoadingBlock label={`Compiling ${label} from posted entries…`} /> :
                    result.status === "rejected" ? <ErrorState message={formatApiError(result.reason)} onRetry={refresh} /> : (
                      <>
                        {id === "balance-sheet" && balance?.status === "fulfilled" && <BalanceStatement report={balance.value} onOpen={openLedger} />}
                        {id === "profit-and-loss" && profit?.status === "fulfilled" && <ProfitStatement report={profit.value} onOpen={openLedger} />}
                        {id === "cash-flow" && cash?.status === "fulfilled" && <CashFlowStatement report={cash.value} onOpen={openLedger} />}
                        {id === "trial-balance" && trial?.status === "fulfilled" && <TrialBalanceStatement report={trial.value} onOpen={openLedger} />}
                      </>
                    )}
                </section>
              )}
            </TabsContent>
          );
        })}
        <TabsContent value="year-end">
          {tab === "year-end" && <YearEndReview key={year.id} companyId={companyId} year={year}
            canClose={hasPermission("fy:close")} revision={revision} onStatusChanged={refreshContext} onView={openFullYearReport} />}
        </TabsContent>
      </Tabs>

      {ledger && <LedgerDrilldown key={ledger.id} companyId={companyId} ledger={ledger}
        financialYearId={year.id} fromDate={tab === "balance-sheet" ? year.start_date : filters.from}
        toDate={filters.through} branchId={filters.branchId || undefined} onClose={closeLedger} />}
    </div>
  );
}
