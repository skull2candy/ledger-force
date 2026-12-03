"use client";

import * as React from "react";
import Link from "next/link";
import { CalendarRange, Lock, Plus, ShieldAlert } from "lucide-react";
import {
  suggestIndianFinancialYear,
  type FinancialYearStatus,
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
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function FinancialYearsPage() {
  const { context, refreshContext, switchFinancialYear, hasPermission } = useSession();
  const [createOpen, setCreateOpen] = React.useState(false);
  const [reopenTargetId, setReopenTargetId] = React.useState<string | null>(null);
  const [reopenReason, setReopenReason] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const [actionError, setActionError] = React.useState<string | null>(null);
  const [submitting, setSubmitting] = React.useState(false);

  const initialSuggestion = React.useMemo(
    () => suggestIndianFinancialYear(new Date().toISOString().slice(0, 10)),
    []
  );
  const [label, setLabel] = React.useState(initialSuggestion.label);
  const [startDate, setStartDate] = React.useState(initialSuggestion.start_date);
  const [endDate, setEndDate] = React.useState(initialSuggestion.end_date);
  const [isDefault, setIsDefault] = React.useState(true);

  if (!context) return null;

  const activeCompany = context.active_company;
  const canCreate = hasPermission("fy:create");
  const canClose = hasPermission("fy:close");
  const canReopen = hasPermission("fy:reopen");

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCompany) return;
    setError(null);
    setSubmitting(true);
    try {
      await apiClient.createFinancialYear(activeCompany.id, {
        label,
        start_date: startDate,
        end_date: endDate,
        is_default: isDefault,
      });
      await refreshContext();
      setCreateOpen(false);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Failed to create financial year."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleStatusChange = async (fyId: string, status: FinancialYearStatus) => {
    if (!activeCompany) return;
    setActionError(null);
    try {
      await apiClient.updateFinancialYearStatus(activeCompany.id, fyId, status);
      await refreshContext();
    } catch (err) {
      setActionError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to update financial year status."
      );
    }
  };

  const handleReopenSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCompany || !reopenTargetId) return;
    setActionError(null);
    setSubmitting(true);
    try {
      await apiClient.reopenFinancialYear(activeCompany.id, reopenTargetId, {
        status: "OPEN",
        reason: reopenReason.trim(),
      });
      setReopenTargetId(null);
      setReopenReason("");
      await refreshContext();
    } catch (err) {
      setActionError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to reopen financial year."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-[var(--lf-ink)]">
            Financial Years &amp; Period Closing
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Non-overlapping company-local accounting periods with controlled locking and closing.
          </p>
        </div>
        {activeCompany && canCreate ? (
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" />
            New Financial Year
          </Button>
        ) : null}
      </div>

      {actionError ? <Alert variant="error">{actionError}</Alert> : null}

      {!activeCompany ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
            <CalendarRange className="h-8 w-8 text-[var(--lf-ink-subtle)]" />
            <div className="text-xs text-[var(--lf-ink-muted)]">
              Create or select an active company before managing financial years.
            </div>
            <Link href="/companies">
              <Button size="sm">Go to Companies</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Periods for {activeCompany.name}</CardTitle>
            <CardDescription>
              Closed financial years cannot be silently reopened, preserving immutable financial history.
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {context.financial_years.length === 0 ? (
              <div className="flex flex-col items-center gap-3 py-10 text-center text-xs text-[var(--lf-ink-muted)]">
                <p>No financial years created for {activeCompany.code} yet.</p>
                {canCreate ? (
                  <Button size="sm" onClick={() => setCreateOpen(true)}>
                    <Plus className="h-4 w-4" />
                    Create Financial Year
                  </Button>
                ) : null}
              </div>
            ) : (
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Label</Th>
                    <Th>Start Date</Th>
                    <Th>End Date</Th>
                    <Th>Status</Th>
                    <Th>Default</Th>
                    <Th className="text-right">Controls</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {context.financial_years.map((fy) => {
                    const isActive = context.active_financial_year?.id === fy.id;
                    return (
                      <tr
                        key={fy.id}
                        className={
                          isActive
                            ? "bg-[var(--lf-accent-soft)]/40"
                            : "hover:bg-[var(--lf-surface-muted)]/50"
                        }
                      >
                        <Td className="font-mono-tabular font-semibold">{fy.label}</Td>
                        <Td className="font-mono-tabular">{fy.start_date}</Td>
                        <Td className="font-mono-tabular">{fy.end_date}</Td>
                        <Td>
                          <Badge
                            variant={
                              fy.status === "OPEN"
                                ? "success"
                                : fy.status === "LOCKED"
                                  ? "warning"
                                  : "danger"
                            }
                          >
                            {fy.status}
                          </Badge>
                        </Td>
                        <Td>{fy.is_default ? <Badge variant="neutral">Default</Badge> : "—"}</Td>
                        <Td className="text-right">
                          <div className="inline-flex items-center gap-1.5">
                            {!isActive ? (
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => void switchFinancialYear(fy.id)}
                              >
                                Activate
                              </Button>
                            ) : null}
                            {canClose && fy.status === "OPEN" ? (
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => void handleStatusChange(fy.id, "LOCKED")}
                              >
                                <Lock className="h-3 w-3" />
                                Lock
                              </Button>
                            ) : null}
                            {canClose && fy.status === "LOCKED" ? (
                              <>
                                {canReopen ? (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => void handleStatusChange(fy.id, "OPEN")}
                                  >
                                    Unlock
                                  </Button>
                                ) : null}
                                <Button
                                  size="sm"
                                  variant="danger"
                                  onClick={() => void handleStatusChange(fy.id, "CLOSED")}
                                >
                                  <ShieldAlert className="h-3 w-3" />
                                  Close Permanently
                                </Button>
                              </>
                            ) : null}
                            {canReopen && fy.status === "CLOSED" ? (
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => {
                                  setReopenTargetId(fy.id);
                                  setReopenReason("");
                                }}
                              >
                                Controlled Reopen
                              </Button>
                            ) : null}
                          </div>
                        </Td>
                      </tr>
                    );
                  })}
                </TableBody>
              </DataTable>
            )}
          </CardContent>
        </Card>
      )}

      <Dialog
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create Financial Year"
        description="Dates are evaluated in the company's local calendar and cannot overlap existing periods."
      >
        <form onSubmit={handleCreate} className="space-y-3.5">
          {error ? <Alert variant="error">{error}</Alert> : null}

          <div className="space-y-1">
            <Label htmlFor="fy-label">Period Label *</Label>
            <Input
              id="fy-label"
              required
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="FY 2026-27"
              className="font-mono-tabular"
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor="fy-start">Start Date *</Label>
              <Input
                id="fy-start"
                type="date"
                required
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="font-mono-tabular"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="fy-end">End Date *</Label>
              <Input
                id="fy-end"
                type="date"
                required
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="font-mono-tabular"
              />
            </div>
          </div>

          <label className="flex items-center gap-2 text-xs text-[var(--lf-ink)]">
            <input
              type="checkbox"
              checked={isDefault}
              onChange={(e) => setIsDefault(e.target.checked)}
              className="h-4 w-4 rounded border-[var(--lf-border-strong)]"
            />
            Set as default active financial year for this company
          </label>

          <div className="flex justify-end gap-2 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setCreateOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Creating..." : "Create Financial Year"}
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={Boolean(reopenTargetId)}
        onClose={() => setReopenTargetId(null)}
        title="Controlled Financial Year Reopen"
        description="Reopening a closed period is permanently recorded in the cryptographic audit trail."
      >
        <form onSubmit={handleReopenSubmit} className="space-y-3.5">
          <div className="space-y-1">
            <Label htmlFor="fy-reopen-reason">Audit Justification Reason *</Label>
            <Input
              id="fy-reopen-reason"
              required
              minLength={5}
              maxLength={500}
              value={reopenReason}
              onChange={(e) => setReopenReason(e.target.value)}
              placeholder="Statutory audit adjustment journal per partner sign-off"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setReopenTargetId(null)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="danger" disabled={submitting}>
              {submitting ? "Reopening..." : "Confirm Audited Reopen"}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
