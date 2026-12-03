"use client";

import * as React from "react";
import { Download, RefreshCw, CheckCircle2, AlertTriangle, GitCompare } from "lucide-react";
import {
  formatDecimalDisplay,
  type GstReconciliationRow,
  type Gstr1SummaryResponse,
  type Gstr3bSummaryResponse,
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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

function formatInr(val: string | number | undefined | null): string {
  if (val === undefined || val === null) return "0.00";
  return formatDecimalDisplay(String(val), "INR");
}

function downloadJson(filename: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

type ReturnTab = "GSTR1" | "GSTR3B" | "RECON";

interface Gstr1DocTableProps {
  title: string;
  description: string;
  rows: Array<Record<string, unknown>>;
}

function Gstr1DocTable({ title, description, rows }: Gstr1DocTableProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center justify-between text-sm">
          <span>{title}</span>
          <Badge variant="neutral">{rows.length} docs</Badge>
        </CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        <DataTable>
          <TableHead>
            <tr>
              <Th>Doc No</Th>
              <Th>Date</Th>
              <Th>Counterparty</Th>
              <Th>GSTIN</Th>
              <Th>POS</Th>
              <Th className="text-right">Taxable</Th>
              <Th className="text-right">CGST</Th>
              <Th className="text-right">SGST</Th>
              <Th className="text-right">IGST</Th>
              <Th className="text-right">Total</Th>
            </tr>
          </TableHead>
          <TableBody>
            {rows.length === 0 ? (
              <tr>
                <Td colSpan={10} className="py-4 text-center text-[var(--lf-ink-muted)]">
                  No documents in this GSTR-1 table for the selected period.
                </Td>
              </tr>
            ) : (
              rows.map((r, idx) => (
                <tr key={`${String(r.document_number ?? idx)}-${idx}`}>
                  <Td className="font-mono-tabular font-medium">
                    {String(r.document_number ?? "—")}
                  </Td>
                  <Td className="font-mono-tabular">{String(r.document_date ?? "—")}</Td>
                  <Td>{String(r.party_name ?? "—")}</Td>
                  <Td className="font-mono-tabular">{String(r.party_gstin ?? "Unregistered")}</Td>
                  <Td className="font-mono-tabular">{String(r.place_of_supply ?? "—")}</Td>
                  <Td className="text-right font-mono-tabular">
                    {formatInr(r.taxable_value as string)}
                  </Td>
                  <Td className="text-right font-mono-tabular">{formatInr(r.cgst as string)}</Td>
                  <Td className="text-right font-mono-tabular">{formatInr(r.sgst as string)}</Td>
                  <Td className="text-right font-mono-tabular">{formatInr(r.igst as string)}</Td>
                  <Td className="text-right font-mono-tabular font-semibold">
                    {formatInr(r.grand_total as string)}
                  </Td>
                </tr>
              ))
            )}
          </TableBody>
        </DataTable>
      </CardContent>
    </Card>
  );
}

export default function GstReturnsPage() {
  const { context } = useSession();
  const companyId = context?.active_company?.id ?? "";

  const [activeTab, setActiveTab] = React.useState<ReturnTab>("GSTR1");
  const [fromDate, setFromDate] = React.useState(
    context?.active_financial_year?.start_date ?? "2026-04-01"
  );
  const [toDate, setToDate] = React.useState(
    context?.active_financial_year?.end_date ?? "2027-03-31"
  );

  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const [gstr1, setGstr1] = React.useState<Gstr1SummaryResponse | null>(null);
  const [gstr3b, setGstr3b] = React.useState<Gstr3bSummaryResponse | null>(null);
  const [reconRows, setReconRows] = React.useState<GstReconciliationRow[]>([]);

  const [portalJsonInput, setPortalJsonInput] = React.useState(
    JSON.stringify(
      [
        {
          counterparty_gstin: "27AABCU9603R1ZM",
          document_number: "SUP-001",
          document_date: "2026-04-10",
          taxable_value: "10000.00",
          tax_total: "1800.00",
        },
      ],
      null,
      2
    )
  );
  const [runningRecon, setRunningRecon] = React.useState(false);

  const loadReturns = React.useCallback(async () => {
    if (!companyId) return;
    setLoading(true);
    setError(null);
    try {
      const [r1, r3b, recon] = await Promise.all([
        apiClient.getGstr1Summary(companyId, fromDate, toDate),
        apiClient.getGstr3bSummary(companyId, fromDate, toDate),
        apiClient.listGstReconciliation(companyId),
      ]);
      setGstr1(r1);
      setGstr3b(r3b);
      setReconRows(recon);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to load GST return summaries."
      );
    } finally {
      setLoading(false);
    }
  }, [companyId, fromDate, toDate]);

  React.useEffect(() => {
    void loadReturns();
  }, [loadReturns]);

  const handleRunRecon = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setRunningRecon(true);
    setError(null);
    setNotice(null);
    try {
      const parsed = JSON.parse(portalJsonInput) as Array<{
        counterparty_gstin: string;
        document_number: string;
        document_date: string;
        taxable_value: string;
        tax_total: string;
      }>;
      if (!Array.isArray(parsed)) {
        throw new Error("Portal payload must be a JSON array of invoice records.");
      }
      const result = await apiClient.runGstReconciliation(companyId, {
        from_date: fromDate,
        to_date: toDate,
        portal_rows: parsed,
      });
      setReconRows(result);
      setNotice(`GSTR-2B reconciliation completed (${result.length} records evaluated).`);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : err instanceof Error
            ? err.message
            : "Failed to run GSTR-2B reconciliation."
      );
    } finally {
      setRunningRecon(false);
    }
  };

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to prepare GSTR-1, GSTR-3B, or GSTR-2B reconciliation.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="GSTR-1, GSTR-3B & GSTR-2B Reconciliation"
        description="GL-reconciled GST return working papers prepared strictly from posted documents. Authorized GSTN/GSP credentials are required for live government portal filing."
        actions={
          <div className="flex flex-wrap items-end gap-2">
            <div>
              <Label htmlFor="ret-from">From</Label>
              <Input
                id="ret-from"
                type="date"
                value={fromDate}
                onChange={(e) => setFromDate(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="ret-to">To</Label>
              <Input
                id="ret-to"
                type="date"
                value={toDate}
                onChange={(e) => setToDate(e.target.value)}
              />
            </div>
            <Button size="sm" onClick={() => void loadReturns()} disabled={loading}>
              <RefreshCw className="h-3.5 w-3.5" />
              {loading ? "Refreshing..." : "Refresh Period"}
            </Button>
          </div>
        }
      />

      {error ? <Alert variant="error" title="GST Returns Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Reconciliation">{notice}</Alert> : null}

      <div className="flex flex-wrap gap-2 border-b border-[var(--lf-border)] pb-3">
        <Button
          size="sm"
          variant={activeTab === "GSTR1" ? "primary" : "secondary"}
          onClick={() => setActiveTab("GSTR1")}
        >
          GSTR-1 Outward Preparation
        </Button>
        <Button
          size="sm"
          variant={activeTab === "GSTR3B" ? "primary" : "secondary"}
          onClick={() => setActiveTab("GSTR3B")}
        >
          GSTR-3B Working Summary
        </Button>
        <Button
          size="sm"
          variant={activeTab === "RECON" ? "primary" : "secondary"}
          onClick={() => setActiveTab("RECON")}
        >
          <GitCompare className="h-3.5 w-3.5" />
          GSTR-2B / Books Reconciliation
        </Button>
      </div>

      {activeTab === "GSTR1" && gstr1 ? (
        <div className="space-y-5">
          <Alert variant="info" title="Compliance & Verification Notice">
            {gstr1.compliance_notice}
          </Alert>

          <div className="grid gap-4 md:grid-cols-3">
            <Card>
              <CardContent className="pt-5">
                <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                  Outward Taxable Value
                </p>
                <p className="mt-1 text-xl font-semibold font-mono-tabular text-[var(--lf-ink)]">
                  {formatInr(gstr1.total_taxable_value)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                  Total Outward GST + Cess
                </p>
                <p className="mt-1 text-xl font-semibold font-mono-tabular text-[var(--lf-ink)]">
                  {formatInr(gstr1.total_tax)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="flex items-center justify-between pt-5">
                <div>
                  <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                    General Ledger Tie-Out
                  </p>
                  <div className="mt-1.5 flex items-center gap-2">
                    <Badge variant={gstr1.gl_reconciled ? "success" : "danger"}>
                      {gstr1.gl_reconciled ? (
                        <>
                          <CheckCircle2 className="h-3 w-3" /> Reconciled to GL
                        </>
                      ) : (
                        <>
                          <AlertTriangle className="h-3 w-3" /> Diff: {formatInr(gstr1.gl_difference)}
                        </>
                      )}
                    </Badge>
                  </div>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    downloadJson(`gstr1_${fromDate}_${toDate}.json`, gstr1)
                  }
                >
                  <Download className="h-3.5 w-3.5" />
                  JSON
                </Button>
              </CardContent>
            </Card>
          </div>

          <Gstr1DocTable
            title="Table 4 — B2B Supplies"
            description="Supplies to GST-registered counterparties."
            rows={gstr1.b2b}
          />
          <Gstr1DocTable
            title="Table 5 — B2CL (Large Inter-State Unregistered)"
            description="Inter-state unregistered supplies exceeding configured threshold."
            rows={gstr1.b2cl}
          />
          <Gstr1DocTable
            title="Table 7 — B2CS (Other Unregistered Supplies)"
            description="Intra-state and smaller unregistered outward supplies."
            rows={gstr1.b2cs}
          />
          <Gstr1DocTable
            title="Table 9B — Credit / Debit Notes (CDNR)"
            description="Posted GST Credit Notes reducing outward liability."
            rows={gstr1.cdnr}
          />

          <Card>
            <CardHeader>
              <CardTitle className="text-sm">Table 12 — HSN/SAC Summary</CardTitle>
            </CardHeader>
            <CardContent>
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>HSN/SAC</Th>
                    <Th>UQC</Th>
                    <Th className="text-right">Total Qty</Th>
                    <Th className="text-right">Taxable Value</Th>
                    <Th className="text-right">CGST</Th>
                    <Th className="text-right">SGST</Th>
                    <Th className="text-right">IGST</Th>
                    <Th className="text-right">Cess</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {gstr1.hsn_summary.length === 0 ? (
                    <tr>
                      <Td colSpan={8} className="py-4 text-center text-[var(--lf-ink-muted)]">
                        No HSN/SAC outward summary rows for this period.
                      </Td>
                    </tr>
                  ) : (
                    gstr1.hsn_summary.map((h, idx) => (
                      <tr key={`${String(h.hsn_sac)}-${idx}`}>
                        <Td className="font-mono-tabular font-medium">{String(h.hsn_sac)}</Td>
                        <Td className="font-mono-tabular">{String(h.uqc)}</Td>
                        <Td className="text-right font-mono-tabular">{String(h.quantity)}</Td>
                        <Td className="text-right font-mono-tabular">
                          {formatInr(h.taxable_value as string)}
                        </Td>
                        <Td className="text-right font-mono-tabular">{formatInr(h.cgst as string)}</Td>
                        <Td className="text-right font-mono-tabular">{formatInr(h.sgst as string)}</Td>
                        <Td className="text-right font-mono-tabular">{formatInr(h.igst as string)}</Td>
                        <Td className="text-right font-mono-tabular">{formatInr(h.cess as string)}</Td>
                      </tr>
                    ))
                  )}
                </TableBody>
              </DataTable>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {activeTab === "GSTR3B" && gstr3b ? (
        <div className="space-y-5">
          <Alert variant="info" title="GSTR-3B Working Summary Notice">
            {gstr3b.compliance_notice} Verify cross-utilization offset rules (Section 49/49A/49B
            CGST Act) before portal submission.
          </Alert>

          <ChartCard
            title="Outward Liability vs Eligible Input Tax Credit"
            subtitle="Tax head comparison (IGST, CGST, SGST, Cess) for active return window"
            unitLabel="INR"
          >
            <LazyBudgetVsActualChart
              currencyCode="INR"
              items={[
                {
                  name: "IGST",
                  amount: gstr3b.table_3_1_a_outward_taxable.igst,
                  secondary_amount: gstr3b.table_4_itc_eligible.igst,
                },
                {
                  name: "CGST",
                  amount: gstr3b.table_3_1_a_outward_taxable.cgst,
                  secondary_amount: gstr3b.table_4_itc_eligible.cgst,
                },
                {
                  name: "SGST",
                  amount: gstr3b.table_3_1_a_outward_taxable.sgst,
                  secondary_amount: gstr3b.table_4_itc_eligible.sgst,
                },
                {
                  name: "Cess",
                  amount: gstr3b.table_3_1_a_outward_taxable.cess,
                  secondary_amount: gstr3b.table_4_itc_eligible.cess,
                },
              ]}
            />
          </ChartCard>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle className="text-sm">
                  Table 3.1, Table 4 & Net Liability Working
                </CardTitle>
                <CardDescription>
                  Period: {gstr3b.from_date} to {gstr3b.to_date}
                </CardDescription>
              </div>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => downloadJson(`gstr3b_${fromDate}_${toDate}.json`, gstr3b)}
              >
                <Download className="h-3.5 w-3.5" />
                Export Working JSON
              </Button>
            </CardHeader>
            <CardContent>
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>GSTR-3B Section</Th>
                    <Th className="text-right">Taxable Value</Th>
                    <Th className="text-right">IGST</Th>
                    <Th className="text-right">CGST</Th>
                    <Th className="text-right">SGST</Th>
                    <Th className="text-right">Cess</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  <tr>
                    <Td className="font-medium">
                      3.1(a) Outward Taxable Supplies (other than zero/nil/exempt)
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_3_1_a_outward_taxable.taxable_value)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_3_1_a_outward_taxable.igst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_3_1_a_outward_taxable.cgst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_3_1_a_outward_taxable.sgst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_3_1_a_outward_taxable.cess)}
                    </Td>
                  </tr>
                  <tr>
                    <Td className="font-medium">
                      3.1(d) Inward Supplies Liable to Reverse Charge (RCM)
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_3_1_d_inward_rcm.taxable_value)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_3_1_d_inward_rcm.igst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_3_1_d_inward_rcm.cgst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_3_1_d_inward_rcm.sgst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_3_1_d_inward_rcm.cess)}
                    </Td>
                  </tr>
                  <tr>
                    <Td className="font-medium">
                      3.1(e) Non-GST / Nil-Rated / Exempt Outward Supplies
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_3_1_e_exempt_nil_non_gst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">—</Td>
                    <Td className="text-right font-mono-tabular">—</Td>
                    <Td className="text-right font-mono-tabular">—</Td>
                    <Td className="text-right font-mono-tabular">—</Td>
                  </tr>
                  <tr>
                    <Td className="font-medium text-[var(--lf-accent)]">
                      4(A) Eligible Input Tax Credit (ITC Available)
                    </Td>
                    <Td className="text-right font-mono-tabular">—</Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_4_itc_eligible.igst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_4_itc_eligible.cgst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_4_itc_eligible.sgst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_4_itc_eligible.cess)}
                    </Td>
                  </tr>
                  <tr>
                    <Td className="font-medium text-[var(--lf-warning)]">
                      4(D) Ineligible / Blocked ITC
                    </Td>
                    <Td className="text-right font-mono-tabular">—</Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_4_itc_ineligible.igst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_4_itc_ineligible.cgst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_4_itc_ineligible.sgst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.table_4_itc_ineligible.cess)}
                    </Td>
                  </tr>
                  <tr className="bg-[var(--lf-surface-muted)] font-semibold">
                    <Td>Net Tax Liability Working (Head-wise)</Td>
                    <Td className="text-right font-mono-tabular">—</Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.net_tax_payable_working.igst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.net_tax_payable_working.cgst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.net_tax_payable_working.sgst)}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatInr(gstr3b.net_tax_payable_working.cess)}
                    </Td>
                  </tr>
                </TableBody>
              </DataTable>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {activeTab === "RECON" ? (
        <div className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle className="text-sm">Run GSTR-2B / GSTR-2A Reconciliation</CardTitle>
              <CardDescription>
                Paste normalized portal counterparty JSON rows to match against posted purchase
                bills by GSTIN and Supplier Invoice Number.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleRunRecon} className="space-y-3">
                <div>
                  <Label htmlFor="portal-json">Portal Records JSON Array</Label>
                  <textarea
                    id="portal-json"
                    rows={6}
                    value={portalJsonInput}
                    onChange={(e) => setPortalJsonInput(e.target.value)}
                    className="mt-1 w-full rounded-md border border-[var(--lf-border-strong)] bg-[var(--lf-surface)] p-2.5 text-xs font-mono-tabular text-[var(--lf-ink)]"
                  />
                </div>
                <div className="flex justify-end">
                  <Button type="submit" disabled={runningRecon}>
                    <GitCompare className="h-3.5 w-3.5" />
                    {runningRecon ? "Reconciling..." : "Match Against Books"}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm">Reconciliation Results</CardTitle>
            </CardHeader>
            <CardContent>
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Counterparty GSTIN</Th>
                    <Th>Doc No</Th>
                    <Th>Date</Th>
                    <Th className="text-right">Portal Taxable</Th>
                    <Th className="text-right">Portal Tax</Th>
                    <Th className="text-right">Books Taxable</Th>
                    <Th className="text-right">Books Tax</Th>
                    <Th className="text-right">Variance</Th>
                    <Th>Status</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {reconRows.length === 0 ? (
                    <tr>
                      <Td colSpan={9} className="py-4 text-center text-[var(--lf-ink-muted)]">
                        No GST reconciliation run recorded yet.
                      </Td>
                    </tr>
                  ) : (
                    reconRows.map((row) => (
                      <tr key={row.id}>
                        <Td className="font-mono-tabular">{row.counterparty_gstin}</Td>
                        <Td className="font-mono-tabular font-medium">{row.document_number}</Td>
                        <Td className="font-mono-tabular">{row.document_date}</Td>
                        <Td className="text-right font-mono-tabular">
                          {formatInr(row.portal_taxable_value)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatInr(row.portal_tax_total)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatInr(row.books_taxable_value)}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {formatInr(row.books_tax_total)}
                        </Td>
                        <Td className="text-right font-mono-tabular font-semibold">
                          {formatInr(row.variance_amount)}
                        </Td>
                        <Td>
                          <Badge
                            variant={
                              row.match_status === "MATCHED"
                                ? "success"
                                : row.match_status === "VALUE_MISMATCH"
                                  ? "warning"
                                  : "danger"
                            }
                          >
                            {row.match_status}
                          </Badge>
                        </Td>
                      </tr>
                    ))
                  )}
                </TableBody>
              </DataTable>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
