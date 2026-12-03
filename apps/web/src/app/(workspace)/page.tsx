"use client";

import * as React from "react";
import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import {
  Building2,
  ArrowUpRight,
  CalendarRange,
  FilePlus2,
  GitCompareArrows,
  RefreshCw,
  Scale,
} from "lucide-react";
import type { ExecutiveSummaryResponse } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { apiClient, formatApiError } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { RoleDashboardContainer } from "@/components/dashboard/role-dashboard-container";
import { KpiSkeleton, ChartSkeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, ErrorState } from "@/components/ui/state-blocks";

export default function WorkspaceHomePage() {
  const { context } = useSession();
  const shouldReduceMotion = useReducedMotion();

  const [summary, setSummary] = React.useState<ExecutiveSummaryResponse | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const companyId = context?.active_company?.id;
  const fyId = context?.active_financial_year?.id;

  const loadExecutiveSummary = React.useCallback(async () => {
    if (!companyId || !fyId) {
      setSummary(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.getExecutiveSummary(companyId, { financialYearId: fyId });
      setSummary(data);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setLoading(false);
    }
  }, [companyId, fyId]);

  React.useEffect(() => {
    void loadExecutiveSummary();
  }, [loadExecutiveSummary]);

  return (
    <motion.div
      initial={shouldReduceMotion ? false : { opacity: 0, y: 6 }}
      animate={shouldReduceMotion ? undefined : { opacity: 1, y: 0 }}
      transition={{ duration: 0.18 }}
      className="space-y-6"
    >
      <PageHeader
        title="Workspace Overview"
        description={
          context?.active_company
            ? `${context.active_company.name} (${context.active_company.code}) — Live executive, operational & governance telemetry`
            : "Configure an active company and financial year to unlock live accounting analytics"
        }
        badges={
          context?.active_financial_year ? (
            <>
              <Badge variant="accent">{context.active_financial_year.label}</Badge>
              <Badge
                variant={
                  context.active_financial_year.status === "OPEN" ? "positive" : "warning"
                }
              >
                {context.active_financial_year.status}
              </Badge>
            </>
          ) : undefined
        }
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => loadExecutiveSummary()}
              disabled={loading || !companyId || !fyId}
            >
              <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Link href="/banking/reconciliation">
              <Button variant="outline" size="sm">
                <GitCompareArrows className="mr-1.5 h-3.5 w-3.5" />
                BRS Workbench
              </Button>
            </Link>
            <Link href="/vouchers/new">
              <Button size="sm">
                <FilePlus2 className="mr-1.5 h-3.5 w-3.5" />
                New Voucher
              </Button>
            </Link>
          </>
        }
      />

      {!!companyId && !!fyId && (
        <Link href="/reports/statements"
          className="group flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[var(--lf-border)] bg-[var(--lf-teal-soft)] px-4 py-4 transition-colors hover:border-[var(--lf-teal)] sm:px-5">
          <span className="flex items-center gap-3">
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-[var(--lf-surface)] text-[var(--lf-teal)]">
              <Scale aria-hidden className="h-5 w-5" />
            </span>
            <span>
              <span className="block text-base font-semibold">Financial statements</span>
              <span className="mt-0.5 block text-sm text-[var(--lf-ink-muted)]">
                Balance Sheet, Profit &amp; Loss, Cash Flow and year-end review
              </span>
            </span>
          </span>
          <span className="flex items-center gap-1.5 text-sm font-semibold text-[var(--lf-teal)]">
            Prepare accounts <ArrowUpRight aria-hidden className="h-4 w-4" />
          </span>
        </Link>
      )}

      {!context?.active_company ? (
        <EmptyState
          title="No company selected"
          message="Create or activate a company to open accounting books and financial intelligence."
          action={
            <Link href="/companies">
              <Button>
                <Building2 className="mr-1.5 h-4 w-4" />
                Open Companies Directory
              </Button>
            </Link>
          }
        />
      ) : !context.active_financial_year ? (
        <EmptyState
          title="No financial year active"
          message="Create a financial year for this company before recording vouchers or inspecting financial dashboards."
          action={
            <Link href="/financial-years">
              <Button>
                <CalendarRange className="mr-1.5 h-4 w-4" />
                Configure Financial Year
              </Button>
            </Link>
          }
        />
      ) : error ? (
        <ErrorState
          title="Could not load executive telemetry"
          message={error}
          onRetry={() => loadExecutiveSummary()}
        />
      ) : loading && !summary ? (
        <div className="space-y-6">
          <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-5">
            {Array.from({ length: 5 }).map((_, i) => (
              <KpiSkeleton key={i} />
            ))}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <ChartSkeleton />
            <ChartSkeleton />
          </div>
        </div>
      ) : summary ? (
        <RoleDashboardContainer summary={summary} onRefresh={loadExecutiveSummary} />
      ) : null}

      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3 text-xs text-[var(--lf-ink-muted)]">
          <div className="flex flex-wrap items-center gap-3">
            <span>
              Organization:{" "}
              <strong className="text-[var(--lf-ink)]">
                {context?.active_organization?.name ?? "—"}
              </strong>
            </span>
            <span>·</span>
            <span>
              Base Currency:{" "}
              <strong className="font-mono-tabular text-[var(--lf-ink)]">
                {context?.active_company?.base_currency ?? "INR"}
              </strong>
            </span>
            {summary?.comparative_fy_label ? (
              <>
                <span>·</span>
                <span>
                  Comparative Benchmark:{" "}
                  <strong className="font-mono-tabular text-[var(--lf-ink)]">
                    {summary.comparative_fy_label}
                  </strong>
                </span>
              </>
            ) : null}
          </div>
          <div className="flex items-center gap-3">
            <Link href="/tally-migration" className="font-medium text-[var(--lf-accent)] hover:underline">
              Tally / CSV Migration
            </Link>
            <Link href="/suspense" className="font-medium text-[var(--lf-accent)] hover:underline">
              Suspense Workbench
            </Link>
            <Link href="/audit-logs" className="font-medium text-[var(--lf-accent)] hover:underline">
              Audit Log
            </Link>
          </div>
        </CardContent>
      </Card>
    </motion.div>
  );
}
