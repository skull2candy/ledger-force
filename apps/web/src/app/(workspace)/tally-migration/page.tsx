"use client";

import * as React from "react";
import Link from "next/link";
import type { ColumnDef } from "@tanstack/react-table";
import {
  ArrowRightLeft,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Upload,
} from "lucide-react";
import type {
  LedgerImportResponse,
  LedgerImportRowResult,
  OpeningBalanceMigrationResponse,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { useNotifications } from "@/components/providers/notification-provider";
import { apiClient, formatApiError } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { FinancialDataGrid } from "@/components/ui/financial-data-grid";
import { EmptyState } from "@/components/ui/state-blocks";

const SAMPLE_TALLY_LEDGER_CSV = `code,name,account_group_code,ledger_type,opening_amount,opening_direction
CASH02,Petty Cash Counter,CASH,CASH,25000.00,DEBIT
AR_ZEN,Zenith Industrial Supplies,SUNDRY_DEBTORS,DEBTOR,145000.00,DEBIT
AP_NOVA,Nova Packaging Pvt Ltd,SUNDRY_CREDITORS,CREDITOR,62400.00,CREDIT
`;

export default function TallyMigrationPage() {
  const { context } = useSession();
  const { notify } = useNotifications();

  const [csvContent, setCsvContent] = React.useState("");
  const [dryRunResult, setDryRunResult] = React.useState<LedgerImportResponse | null>(null);
  const [commitResult, setCommitResult] = React.useState<LedgerImportResponse | null>(null);
  const [busyImport, setBusyImport] = React.useState(false);

  const [sourceFyId, setSourceFyId] = React.useState("");
  const [overwriteExisting, setOverwriteExisting] = React.useState(false);
  const [migrationResult, setMigrationResult] = React.useState<OpeningBalanceMigrationResponse | null>(null);
  const [busyMigrate, setBusyMigrate] = React.useState(false);

  const companyId = context?.active_company?.id;
  const activeFyId = context?.active_financial_year?.id;
  const priorFys = React.useMemo(
    () => (context?.financial_years ?? []).filter((fy) => fy.id !== activeFyId),
    [activeFyId, context?.financial_years]
  );

  React.useEffect(() => {
    if (!sourceFyId && priorFys.length > 0) {
      setSourceFyId(priorFys[0].id);
    }
  }, [priorFys, sourceFyId]);

  function handleDownloadSampleTemplate() {
    const blob = new Blob([SAMPLE_TALLY_LEDGER_CSV], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "tally-ledger-migration-template.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  async function handleFileSelect(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    setCsvContent(text);
    setDryRunResult(null);
    setCommitResult(null);
  }

  async function runLedgerImport(dryRun: boolean) {
    if (!companyId || !csvContent.trim()) return;
    setBusyImport(true);
    try {
      const res = await apiClient.importLedgers(companyId, {
        dry_run: dryRun,
        financial_year_id: activeFyId,
        csv_content: csvContent,
      });
      if (dryRun) {
        setDryRunResult(res);
        setCommitResult(null);
        notify({
          variant: res.error_rows > 0 ? "warning" : "success",
          title: "Dry-run validation completed",
          message: `${res.valid_rows} valid row(s), ${res.error_rows} error(s).`,
        });
      } else {
        setCommitResult(res);
        notify({
          variant: "success",
          title: "Ledgers imported",
          message: `Imported ${res.imported_count} ledger master(s) into active books.`,
        });
      }
    } catch (err) {
      notify({
        variant: "error",
        title: dryRun ? "Validation failed" : "Import failed",
        message: formatApiError(err),
      });
    } finally {
      setBusyImport(false);
    }
  }

  async function runOpeningBalanceMigration() {
    if (!companyId || !activeFyId || !sourceFyId) return;
    setBusyMigrate(true);
    try {
      const res = await apiClient.migrateOpeningBalances(companyId, activeFyId, {
        source_financial_year_id: sourceFyId,
        overwrite_existing: overwriteExisting,
      });
      setMigrationResult(res);
      notify({
        variant: "success",
        title: "Opening balances carried forward",
        message: `Migrated ${res.migrated_count} ledger balance(s), skipped ${res.skipped_count}.`,
      });
    } catch (err) {
      notify({
        variant: "error",
        title: "Opening balance migration failed",
        message: formatApiError(err),
      });
    } finally {
      setBusyMigrate(false);
    }
  }

  const activePreview = commitResult ?? dryRunResult;

  const previewColumns: ColumnDef<LedgerImportRowResult>[] = [
    {
      accessorKey: "row_number",
      header: "Row #",
      cell: ({ row }) => (
        <span className="font-mono-tabular text-xs">{row.original.row_number}</span>
      ),
    },
    {
      accessorKey: "code",
      header: "Ledger Code",
      cell: ({ row }) => (
        <span className="font-mono-tabular font-semibold">{row.original.code ?? "—"}</span>
      ),
    },
    {
      accessorKey: "name",
      header: "Ledger Name",
      cell: ({ row }) => <span>{row.original.name ?? "—"}</span>,
    },
    {
      accessorKey: "status",
      header: "Result",
      cell: ({ row }) => (
        <Badge variant={row.original.status === "error" ? "danger" : "positive"}>
          {row.original.status}
        </Badge>
      ),
    },
    {
      accessorKey: "errors",
      header: "Validation Message",
      cell: ({ row }) => (
        <span className="text-xs text-[var(--lf-ink-muted)]">
          {row.original.errors.length > 0 ? row.original.errors.join("; ") : "Ready to import"}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Tally & Chart of Accounts Migration Wizard"
        description="Import Tally-exported ledger CSVs with dry-run validation and carry forward prior-FY closing balances"
        actions={
          companyId ? (
            <a
              href={apiClient.exportLedgersCsvUrl(companyId, activeFyId)}
              target="_blank"
              rel="noreferrer"
            >
              <Button variant="outline" size="sm">
                <Download className="mr-1.5 h-3.5 w-3.5" />
                Export Current Ledgers CSV
              </Button>
            </a>
          ) : undefined
        }
      />

      {!companyId || !activeFyId ? (
        <EmptyState
          title="Select an active company and financial year"
          message="Migration targets the currently active company books and financial year."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <FileSpreadsheet className="h-4 w-4 text-[var(--lf-accent)]" />
                <span>Step 1 &amp; 2 — Upload Tally / Excel Ledger CSV &amp; Validate</span>
              </CardTitle>
              <CardDescription>
                Export your Tally Masters/Ledgers to CSV (`code,name,account_group_code,ledger_type,opening_amount,opening_direction`), dry-run validate, then commit.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                <Button variant="outline" size="sm" onClick={handleDownloadSampleTemplate}>
                  <Download className="mr-1.5 h-3.5 w-3.5" />
                  Download CSV Template
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setCsvContent(SAMPLE_TALLY_LEDGER_CSV);
                    setDryRunResult(null);
                    setCommitResult(null);
                  }}
                >
                  Load Example Payload
                </Button>
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface)] px-3 py-1.5 text-xs font-medium text-[var(--lf-ink)] hover:bg-[var(--lf-surface-muted)]">
                  <Upload className="h-3.5 w-3.5" />
                  <span>Choose .csv file</span>
                  <input
                    type="file"
                    accept=".csv,text/csv"
                    onChange={handleFileSelect}
                    className="sr-only"
                  />
                </label>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="tally-csv-input">CSV Content Preview</Label>
                <textarea
                  id="tally-csv-input"
                  rows={8}
                  value={csvContent}
                  onChange={(e) => setCsvContent(e.target.value)}
                  placeholder="code,name,account_group_code,ledger_type,opening_amount,opening_direction"
                  className="w-full rounded-lg border border-[var(--lf-border)] bg-[var(--lf-bg)] p-3 font-mono-tabular text-xs text-[var(--lf-ink)] focus:border-[var(--lf-accent)] focus:outline-none"
                />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="outline"
                  disabled={busyImport || !csvContent.trim()}
                  onClick={() => runLedgerImport(true)}
                >
                  {busyImport ? "Validating…" : "1. Dry-Run Validate"}
                </Button>
                <Button
                  disabled={
                    busyImport ||
                    !csvContent.trim() ||
                    !dryRunResult ||
                    dryRunResult.valid_rows === 0
                  }
                  onClick={() => runLedgerImport(false)}
                >
                  {busyImport ? "Importing…" : "2. Commit Ledger Import"}
                </Button>
                <Link
                  href="/masters/ledgers"
                  className="ml-auto text-xs font-medium text-[var(--lf-accent)] hover:underline"
                >
                  Inspect Ledgers Master →
                </Link>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <ArrowRightLeft className="h-4 w-4 text-[var(--lf-teal)]" />
                <span>Prior-FY Opening Roll-Forward</span>
              </CardTitle>
              <CardDescription>
                Carry forward closing asset &amp; liability balances from an earlier Financial Year into{" "}
                <strong>{context.active_financial_year?.label}</strong>.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {priorFys.length === 0 ? (
                <div className="rounded-lg border border-[var(--lf-border)] bg-[var(--lf-surface-muted)] p-3 text-xs text-[var(--lf-ink-muted)]">
                  Only one financial year exists right now. Create the new FY in{" "}
                  <Link href="/financial-years" className="font-medium text-[var(--lf-accent)] underline">
                    Financial Years
                  </Link>{" "}
                  when ready to roll balances forward.
                </div>
              ) : (
                <>
                  <div className="space-y-1.5">
                    <Label htmlFor="source-fy-select">Source Financial Year</Label>
                    <select
                      id="source-fy-select"
                      value={sourceFyId}
                      onChange={(e) => setSourceFyId(e.target.value)}
                      className="h-9 w-full rounded-lg border border-[var(--lf-border)] bg-[var(--lf-surface)] px-2.5 text-xs text-[var(--lf-ink)]"
                    >
                      {priorFys.map((fy) => (
                        <option key={fy.id} value={fy.id}>
                          {fy.label} ({fy.status})
                        </option>
                      ))}
                    </select>
                  </div>

                  <label className="flex items-center gap-2 text-xs text-[var(--lf-ink)]">
                    <input
                      type="checkbox"
                      checked={overwriteExisting}
                      onChange={(e) => setOverwriteExisting(e.target.checked)}
                    />
                    <span>Overwrite existing opening balances in target FY</span>
                  </label>

                  <Button
                    className="w-full"
                    disabled={busyMigrate || !sourceFyId}
                    onClick={runOpeningBalanceMigration}
                  >
                    {busyMigrate ? "Migrating Balances…" : "Carry Forward Closing Balances"}
                  </Button>

                  {migrationResult ? (
                    <div className="flex items-center gap-2 rounded-lg border border-[var(--lf-positive)]/35 bg-[var(--lf-positive-soft)] p-3 text-xs text-[var(--lf-positive)]">
                      <CheckCircle2 className="h-4 w-4 shrink-0" />
                      <span>
                        Migrated {migrationResult.migrated_count} ledger(s); skipped{" "}
                        {migrationResult.skipped_count}.
                      </span>
                    </div>
                  ) : null}
                </>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {activePreview ? (
        <FinancialDataGrid
          title={
            commitResult
              ? `Committed Import Report (${commitResult.imported_count} imported)`
              : `Dry-Run Preview (${activePreview.valid_rows} valid / ${activePreview.error_rows} errors)`
          }
          description="Row-level validation outcome against active Chart of Accounts groups"
          data={activePreview.results}
          columns={previewColumns}
          searchPlaceholder="Filter row results by ledger code or message…"
        />
      ) : null}
    </div>
  );
}
