"use client";

import * as React from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, RefreshCw } from "lucide-react";
import {
  formatDecimalDisplay,
  type Godown,
  type InventoryAgeingRow,
  type InventoryGlReconciliationResponse,
  type StockBalanceSummaryRow,
  type StockMovementRow,
  type StockSerialRow,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { ChartCard } from "@/components/charts/chart-card";
import { LazyCompositionChart } from "@/components/dashboard/lazy-charts";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

function fmt(val: string): string {
  return formatDecimalDisplay(val, "INR");
}

type ReportTab = "SUMMARY" | "MOVEMENTS" | "AGEING" | "SERIALS";

export default function InventoryReportsPage() {
  const { context } = useSession();
  const companyId = context?.active_company?.id ?? "";

  const [tab, setTab] = React.useState<ReportTab>("SUMMARY");
  const [godownFilter, setGodownFilter] = React.useState("");
  const [belowReorderOnly, setBelowReorderOnly] = React.useState(false);
  const [asOfDate, setAsOfDate] = React.useState(
    context?.active_financial_year?.end_date ?? "2027-03-31"
  );

  const [godowns, setGodowns] = React.useState<Godown[]>([]);
  const [summaryRows, setSummaryRows] = React.useState<StockBalanceSummaryRow[]>([]);
  const [movements, setMovements] = React.useState<StockMovementRow[]>([]);
  const [ageingRows, setAgeingRows] = React.useState<InventoryAgeingRow[]>([]);
  const [serials, setSerials] = React.useState<StockSerialRow[]>([]);
  const [recon, setRecon] = React.useState<InventoryGlReconciliationResponse | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const loadReports = React.useCallback(async () => {
    if (!companyId) return;
    setLoading(true);
    setError(null);
    try {
      const [gdList, sumRes, movRes, ageRes, serRes, recRes] = await Promise.all([
        apiClient.listGodowns(companyId),
        apiClient.getStockSummaryReport(companyId, {
          godown_id: godownFilter || undefined,
          below_reorder_only: belowReorderOnly,
        }),
        apiClient.getStockMovementsReport(companyId, {
          godown_id: godownFilter || undefined,
        }),
        apiClient.getInventoryAgeingReport(companyId, asOfDate),
        apiClient.listStockSerials(companyId, {
          godown_id: godownFilter || undefined,
        }),
        apiClient.getInventoryGlReconciliation(companyId),
      ]);
      setGodowns(gdList);
      setSummaryRows(sumRes);
      setMovements(movRes);
      setAgeingRows(ageRes);
      setSerials(serRes);
      setRecon(recRes);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load inventory reports.");
    } finally {
      setLoading(false);
    }
  }, [companyId, godownFilter, belowReorderOnly, asOfDate]);

  React.useEffect(() => {
    void loadReports();
  }, [loadReports]);

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to view Stock Valuation, Ageing, and Movement reports.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Inventory Valuation, Movement Ledger, Ageing & GL Reconciliation"
        description="FIFO & Weighted Average balances, reorder alerts, source-traceable stock movements, and perpetual Stock-to-GL asset verification."
        actions={
          <div className="flex flex-wrap items-end gap-2">
            <div>
              <Label htmlFor="rep-gd">Godown Filter</Label>
              <Select
                id="rep-gd"
                value={godownFilter}
                onChange={(e) => setGodownFilter(e.target.value)}
              >
                <option value="">All Godowns</option>
                {godowns.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.code} — {g.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="rep-asof">Ageing As-Of</Label>
              <Input
                id="rep-asof"
                type="date"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
              />
            </div>
            <Button size="sm" onClick={() => void loadReports()} disabled={loading}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
          </div>
        }
      />

      {error ? <Alert variant="error" title="Report Error">{error}</Alert> : null}

      {recon ? (
        <div className="space-y-4">
        <div className="grid gap-4 md:grid-cols-3">
          <Card>
            <CardContent className="pt-5">
              <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                Stock Subledger Valuation
              </p>
              <p className="mt-1 text-xl font-semibold font-mono-tabular text-[var(--lf-ink)]">
                {fmt(recon.stock_subledger_value)}
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-5">
              <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                Inventory Asset GL Balance ({recon.gl_mode})
              </p>
              <p className="mt-1 text-xl font-semibold font-mono-tabular text-[var(--lf-ink)]">
                {fmt(recon.inventory_asset_gl_balance)}
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-5 flex items-center justify-between">
              <div>
                <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                  Accounting Tie-Out
                </p>
                <div className="mt-1.5">
                  <Badge variant={recon.reconciled ? "success" : "warning"}>
                    {recon.reconciled ? (
                      <>
                        <CheckCircle2 className="h-3 w-3" /> Reconciled to GL (0.00 Diff)
                      </>
                    ) : (
                      <>
                        <AlertTriangle className="h-3 w-3" /> Diff: {fmt(recon.difference)}
                      </>
                    )}
                  </Badge>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
        <ChartCard
          title="Top Stock Valuation by SKU"
          subtitle="Inventory valuation distribution across highest-value SKUs"
          unitLabel="INR"
          isEmpty={summaryRows.length === 0}
        >
          <LazyCompositionChart
            currencyCode="INR"
            variant="bar"
            items={[...summaryRows]
              .sort((a, b) => Number(b.stock_value) - Number(a.stock_value))
              .slice(0, 8)
              .map((r) => ({
                name: `${r.sku} (${r.godown_code})`,
                amount: r.stock_value,
              }))}
          />
        </ChartCard>
        </div>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--lf-border)] pb-3">
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant={tab === "SUMMARY" ? "primary" : "secondary"}
            onClick={() => setTab("SUMMARY")}
          >
            Stock Summary & Reorder
          </Button>
          <Button
            size="sm"
            variant={tab === "MOVEMENTS" ? "primary" : "secondary"}
            onClick={() => setTab("MOVEMENTS")}
          >
            Stock Movement Ledger
          </Button>
          <Button
            size="sm"
            variant={tab === "AGEING" ? "primary" : "secondary"}
            onClick={() => setTab("AGEING")}
          >
            Inventory Ageing
          </Button>
          <Button
            size="sm"
            variant={tab === "SERIALS" ? "primary" : "secondary"}
            onClick={() => setTab("SERIALS")}
          >
            Serial Numbers
          </Button>
        </div>

        {tab === "SUMMARY" ? (
          <label className="flex items-center gap-2 text-xs text-[var(--lf-ink)]">
            <input
              type="checkbox"
              checked={belowReorderOnly}
              onChange={(e) => setBelowReorderOnly(e.target.checked)}
            />
            Show Below Reorder Level Only
          </label>
        ) : null}
      </div>

      {tab === "SUMMARY" ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Godown & Batch Valuation Summary</CardTitle>
            <CardDescription>Real-time FIFO and Weighted Average stock valuation.</CardDescription>
          </CardHeader>
          <CardContent>
            <DataTable>
              <TableHead>
                <tr>
                  <Th>SKU</Th>
                  <Th>Item</Th>
                  <Th>Godown</Th>
                  <Th>Batch / Expiry</Th>
                  <Th>Method</Th>
                  <Th className="text-right">Qty On Hand</Th>
                  <Th className="text-right">Avg Unit Cost</Th>
                  <Th className="text-right">Stock Value</Th>
                  <Th>Reorder</Th>
                </tr>
              </TableHead>
              <TableBody>
                {summaryRows.length === 0 ? (
                  <tr>
                    <Td colSpan={9} className="py-5 text-center text-[var(--lf-ink-muted)]">
                      No stock balance records found.
                    </Td>
                  </tr>
                ) : (
                  summaryRows.map((r, idx) => (
                    <tr key={`${r.item_id}-${r.godown_id}-${r.batch_id ?? idx}`}>
                      <Td className="font-mono-tabular font-medium">{r.sku}</Td>
                      <Td>{r.item_name}</Td>
                      <Td>
                        <span className="font-mono-tabular">{r.godown_code}</span> — {r.godown_name}
                      </Td>
                      <Td className="font-mono-tabular text-xs">
                        {r.batch_number ? `${r.batch_number} (${r.expiry_date ?? "No Exp"})` : "—"}
                      </Td>
                      <Td>{r.valuation_method}</Td>
                      <Td className="text-right font-mono-tabular font-semibold">
                        {Number(r.qty_on_hand)} {r.base_unit_symbol}
                      </Td>
                      <Td className="text-right font-mono-tabular">{fmt(r.avg_unit_cost)}</Td>
                      <Td className="text-right font-mono-tabular font-semibold">
                        {fmt(r.stock_value)}
                      </Td>
                      <Td>
                        {r.below_reorder ? (
                          <Badge variant="danger">Below ({Number(r.reorder_level)})</Badge>
                        ) : (
                          <Badge variant="success">OK</Badge>
                        )}
                      </Td>
                    </tr>
                  ))
                )}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      ) : null}

      {tab === "MOVEMENTS" ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Append-Only Stock Movement Ledger</CardTitle>
            <CardDescription>
              Every physical receipt, issue, transfer, manufacturing consumption, and GST sale/return
              traced back to its source document and GL voucher.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <DataTable>
              <TableHead>
                <tr>
                  <Th>Date</Th>
                  <Th>Source Doc</Th>
                  <Th>Movement</Th>
                  <Th>SKU / Godown</Th>
                  <Th className="text-right">Base Qty</Th>
                  <Th className="text-right">Unit Cost</Th>
                  <Th className="text-right">Total Cost</Th>
                  <Th className="text-right">Balance After</Th>
                  <Th>Flags / GL</Th>
                </tr>
              </TableHead>
              <TableBody>
                {movements.length === 0 ? (
                  <tr>
                    <Td colSpan={9} className="py-5 text-center text-[var(--lf-ink-muted)]">
                      No stock movements recorded yet.
                    </Td>
                  </tr>
                ) : (
                  movements.map((m) => (
                    <tr key={m.id}>
                      <Td className="font-mono-tabular">{m.movement_date}</Td>
                      <Td>
                        <div className="font-mono-tabular font-medium">{m.source_number}</div>
                        <div className="text-[11px] text-[var(--lf-ink-muted)]">
                          {m.source_type}
                        </div>
                      </Td>
                      <Td>
                        <Badge variant={m.direction === "IN" ? "success" : "warning"}>
                          {m.direction} · {m.movement_type}
                        </Badge>
                      </Td>
                      <Td>
                        <div className="font-mono-tabular font-medium">{m.sku}</div>
                        <div className="text-[11px] text-[var(--lf-ink-muted)]">
                          {m.godown_name}
                          {m.batch_number ? ` · Batch ${m.batch_number}` : ""}
                        </div>
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {Number(m.base_quantity)}
                      </Td>
                      <Td className="text-right font-mono-tabular">{fmt(m.unit_cost)}</Td>
                      <Td className="text-right font-mono-tabular font-semibold">
                        {fmt(m.total_cost)}
                      </Td>
                      <Td className="text-right font-mono-tabular text-xs">
                        {Number(m.running_qty_after)} ({fmt(m.running_value_after)})
                      </Td>
                      <Td>
                        <div className="flex flex-col gap-1">
                          {m.warning_flags ? (
                            <Badge variant="danger">{m.warning_flags}</Badge>
                          ) : null}
                          {m.voucher_id ? (
                            <Link
                              href={`/vouchers/${m.voucher_id}`}
                              className="text-[11px] text-[var(--lf-accent)] underline"
                            >
                              Voucher
                            </Link>
                          ) : null}
                        </div>
                      </Td>
                    </tr>
                  ))
                )}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      ) : null}

      {tab === "AGEING" ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Inventory Ageing Analysis (As of {asOfDate})</CardTitle>
          </CardHeader>
          <CardContent>
            <DataTable>
              <TableHead>
                <tr>
                  <Th>SKU / Item</Th>
                  <Th>Godown</Th>
                  <Th className="text-right">0–30 Days</Th>
                  <Th className="text-right">31–60 Days</Th>
                  <Th className="text-right">61–90 Days</Th>
                  <Th className="text-right">90+ Days</Th>
                  <Th className="text-right">Total Qty / Value</Th>
                </tr>
              </TableHead>
              <TableBody>
                {ageingRows.length === 0 ? (
                  <tr>
                    <Td colSpan={7} className="py-5 text-center text-[var(--lf-ink-muted)]">
                      No open inventory cost layers as of {asOfDate}.
                    </Td>
                  </tr>
                ) : (
                  ageingRows.map((a, idx) => (
                    <tr key={`${a.item_id}-${idx}`}>
                      <Td>
                        <div className="font-mono-tabular font-medium">{a.sku}</div>
                        <div className="text-[11px] text-[var(--lf-ink-muted)]">{a.item_name}</div>
                      </Td>
                      <Td>{a.godown_name}</Td>
                      <Td className="text-right font-mono-tabular text-xs">
                        {Number(a.qty_0_30)} ({fmt(a.val_0_30)})
                      </Td>
                      <Td className="text-right font-mono-tabular text-xs">
                        {Number(a.qty_31_60)} ({fmt(a.val_31_60)})
                      </Td>
                      <Td className="text-right font-mono-tabular text-xs">
                        {Number(a.qty_61_90)} ({fmt(a.val_61_90)})
                      </Td>
                      <Td className="text-right font-mono-tabular text-xs">
                        {Number(a.qty_90_plus)} ({fmt(a.val_90_plus)})
                      </Td>
                      <Td className="text-right font-mono-tabular font-semibold">
                        {Number(a.total_qty)} {a.base_unit_symbol} · {fmt(a.total_value)}
                      </Td>
                    </tr>
                  ))
                )}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      ) : null}

      {tab === "SERIALS" ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Serial Number Registry</CardTitle>
          </CardHeader>
          <CardContent>
            <DataTable>
              <TableHead>
                <tr>
                  <Th>SKU</Th>
                  <Th>Serial Number</Th>
                  <Th>Batch</Th>
                  <Th>Current Godown</Th>
                  <Th>Status</Th>
                  <Th className="text-right">Unit Cost</Th>
                </tr>
              </TableHead>
              <TableBody>
                {serials.length === 0 ? (
                  <tr>
                    <Td colSpan={6} className="py-5 text-center text-[var(--lf-ink-muted)]">
                      No serial numbers tracked yet.
                    </Td>
                  </tr>
                ) : (
                  serials.map((s) => (
                    <tr key={s.id}>
                      <Td className="font-mono-tabular font-medium">{s.sku}</Td>
                      <Td className="font-mono-tabular">{s.serial_number}</Td>
                      <Td className="font-mono-tabular">{s.batch_number ?? "—"}</Td>
                      <Td>{s.godown_name ?? "Dispatched / External"}</Td>
                      <Td>
                        <Badge variant={s.status === "IN_STOCK" ? "success" : "neutral"}>
                          {s.status}
                        </Badge>
                      </Td>
                      <Td className="text-right font-mono-tabular">{fmt(s.unit_cost)}</Td>
                    </tr>
                  ))
                )}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
