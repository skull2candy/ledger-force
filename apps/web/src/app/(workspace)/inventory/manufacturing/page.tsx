"use client";

import * as React from "react";
import Link from "next/link";
import { Factory, Plus, Send, Trash2 } from "lucide-react";
import {
  formatDecimalDisplay,
  type BillOfMaterial,
  type Godown,
  type InventoryDocumentSummary,
  type StockItem,
  type UnitOfMeasure,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

interface DraftBomComp {
  key: string;
  component_item_id: string;
  quantity_per_batch: string;
  unit_id: string;
  scrap_percent: string;
  default_godown_id: string;
}

function makeBomComp(): DraftBomComp {
  return {
    key: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    component_item_id: "",
    quantity_per_batch: "1.0000",
    unit_id: "",
    scrap_percent: "0.00",
    default_godown_id: "",
  };
}

export default function InventoryManufacturingPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const canWrite = hasPermission("inventory:write");
  const canPost = hasPermission("inventory:post");

  const [items, setItems] = React.useState<StockItem[]>([]);
  const [units, setUnits] = React.useState<UnitOfMeasure[]>([]);
  const [godowns, setGodowns] = React.useState<Godown[]>([]);
  const [boms, setBoms] = React.useState<BillOfMaterial[]>([]);
  const [mfgDocs, setMfgDocs] = React.useState<InventoryDocumentSummary[]>([]);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  // Create BOM state
  const [bomCode, setBomCode] = React.useState("");
  const [bomName, setBomName] = React.useState("");
  const [finishedItemId, setFinishedItemId] = React.useState("");
  const [outputQty, setOutputQty] = React.useState("1.0000");
  const [outputUnitId, setOutputUnitId] = React.useState("");
  const [bomGodownId, setBomGodownId] = React.useState("");
  const [addlCostBatch, setAddlCostBatch] = React.useState("0.00");
  const [comps, setComps] = React.useState<DraftBomComp[]>([makeBomComp()]);

  // Run Manufacturing state
  const [runBomId, setRunBomId] = React.useState("");
  const [runDate, setRunDate] = React.useState(
    context?.active_financial_year?.start_date ?? "2026-04-01"
  );
  const [runBatches, setRunBatches] = React.useState("1.0000");
  const [runSrcGd, setRunSrcGd] = React.useState("");
  const [runDestGd, setRunDestGd] = React.useState("");
  const [runAddlCost, setRunAddlCost] = React.useState("");
  const [running, setRunning] = React.useState(false);

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [itemList, uomList, gdList, bomList, docList] = await Promise.all([
        apiClient.listStockItems(companyId),
        apiClient.listUnits(companyId),
        apiClient.listGodowns(companyId),
        apiClient.listBoms(companyId),
        apiClient.listInventoryDocuments(companyId, "MANUFACTURING_JOURNAL"),
      ]);
      setItems(itemList);
      setUnits(uomList);
      setGodowns(gdList);
      setBoms(bomList);
      setMfgDocs(docList);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to load manufacturing module."
      );
    }
  }, [companyId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreateBom = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canWrite) return;
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createBom(companyId, {
        bom_code: bomCode.trim().toUpperCase(),
        name: bomName.trim(),
        version: 1,
        finished_item_id: finishedItemId,
        output_quantity: outputQty.trim(),
        output_unit_id: outputUnitId,
        default_godown_id: bomGodownId || null,
        additional_cost_per_batch: addlCostBatch.trim() || "0.00",
        components: comps.map((c) => ({
          component_item_id: c.component_item_id,
          quantity_per_batch: c.quantity_per_batch.trim(),
          unit_id: c.unit_id,
          scrap_percent: c.scrap_percent.trim() || "0.00",
          default_godown_id: c.default_godown_id || null,
        })),
      });
      setBoms((prev) => [created, ...prev]);
      setBomCode("");
      setBomName("");
      setComps([makeBomComp()]);
      setNotice(`BOM ${created.bom_code} v${created.version} created.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create BOM.");
    }
  };

  const handleRunProduction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canWrite || !canPost) return;
    setRunning(true);
    setError(null);
    setNotice(null);
    try {
      const draft = await apiClient.createInventoryDocument(companyId, {
        financial_year_id: context?.active_financial_year?.id ?? undefined,
        document_type: "MANUFACTURING_JOURNAL",
        document_date: runDate,
        bom_id: runBomId,
        production_batches: runBatches.trim(),
        additional_manufacturing_cost: runAddlCost.trim() || "0.00",
        source_godown_id: runSrcGd || null,
        destination_godown_id: runDestGd || null,
        lines: [],
      });
      const posted = await apiClient.postInventoryDocument(companyId, draft.id);
      setMfgDocs((prev) => [posted, ...prev]);
      setNotice(
        `Manufacturing Journal ${posted.document_number} posted (Consumed ${formatDecimalDisplay(
          posted.total_out_value,
          "INR"
        )} → Produced ${formatDecimalDisplay(posted.total_in_value, "INR")}).`
      );
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Production posting failed.");
    } finally {
      setRunning(false);
    }
  };

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to manage Bills of Materials and manufacturing runs.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-[var(--lf-ink)]">
          Bills of Materials & Manufacturing Production
        </h1>
        <p className="text-xs text-[var(--lf-ink-muted)]">
          Define multi-component BOM recipes with scrap factors and post atomic raw-material
          consumption & finished-goods production journals.
        </p>
      </div>

      {error ? <Alert variant="error" title="Manufacturing Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Success">{notice}</Alert> : null}

      {/* Production Runner */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Factory className="h-4 w-4 text-[var(--lf-accent)]" />
            Execute Manufacturing Run (Consume RM & Produce FG)
          </CardTitle>
          <CardDescription>
            Automatically consumes BOM components via FIFO / Weighted Avg and capitalizes cost +
            conversion overhead into Finished Goods.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleRunProduction} className="grid gap-3 md:grid-cols-6">
            <div className="md:col-span-2">
              <Label htmlFor="run-bom">Bill of Materials</Label>
              <Select
                id="run-bom"
                required
                value={runBomId}
                onChange={(e) => setRunBomId(e.target.value)}
              >
                <option value="">-- Select BOM --</option>
                {boms.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.bom_code} v{b.version} — {b.finished_sku} ({b.output_quantity}{" "}
                    {b.output_unit_symbol})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="run-date">Production Date</Label>
              <Input
                id="run-date"
                type="date"
                required
                value={runDate}
                onChange={(e) => setRunDate(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="run-batches">Batches</Label>
              <Input
                id="run-batches"
                required
                value={runBatches}
                onChange={(e) => setRunBatches(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="run-src">Consume From</Label>
              <Select id="run-src" value={runSrcGd} onChange={(e) => setRunSrcGd(e.target.value)}>
                <option value="">BOM Default</option>
                {godowns.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.code}
                  </option>
                ))}
              </Select>
            </div>
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <Label htmlFor="run-dest">Produce Into</Label>
                <Select
                  id="run-dest"
                  value={runDestGd}
                  onChange={(e) => setRunDestGd(e.target.value)}
                >
                  <option value="">BOM Default</option>
                  {godowns.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.code}
                    </option>
                  ))}
                </Select>
              </div>
              <Button type="submit" disabled={!canWrite || !canPost || running}>
                <Send className="h-3.5 w-3.5" />
                {running ? "Running..." : "Produce"}
              </Button>
            </div>
            <div className="md:col-span-2">
              <Label htmlFor="run-addl">Additional Overhead Cost Override (Optional)</Label>
              <Input
                id="run-addl"
                placeholder="Leave blank to use BOM batch overhead"
                value={runAddlCost}
                onChange={(e) => setRunAddlCost(e.target.value)}
              />
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Create BOM */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Define New Bill of Materials (BOM)</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleCreateBom} className="space-y-4">
            <div className="grid gap-3 md:grid-cols-4">
              <div>
                <Label htmlFor="bom-code">BOM Code</Label>
                <Input
                  id="bom-code"
                  required
                  value={bomCode}
                  placeholder="BOM-PUMP-V1"
                  onChange={(e) => setBomCode(e.target.value.toUpperCase())}
                />
              </div>
              <div>
                <Label htmlFor="bom-name">BOM Name</Label>
                <Input
                  id="bom-name"
                  required
                  value={bomName}
                  placeholder="Pump Assembly Recipe"
                  onChange={(e) => setBomName(e.target.value)}
                />
              </div>
              <div>
                <Label htmlFor="bom-fg">Finished Good</Label>
                <Select
                  id="bom-fg"
                  required
                  value={finishedItemId}
                  onChange={(e) => {
                    const it = items.find((i) => i.id === e.target.value);
                    setFinishedItemId(e.target.value);
                    if (it) setOutputUnitId(it.base_unit_id);
                  }}
                >
                  <option value="">-- Finished Item --</option>
                  {items
                    .filter((i) => i.item_type !== "SERVICE")
                    .map((i) => (
                      <option key={i.id} value={i.id}>
                        {i.sku} — {i.name}
                      </option>
                    ))}
                </Select>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <Label htmlFor="bom-out-qty">Batch Output Qty</Label>
                  <Input
                    id="bom-out-qty"
                    required
                    value={outputQty}
                    onChange={(e) => setOutputQty(e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="bom-out-uom">Unit</Label>
                  <Select
                    id="bom-out-uom"
                    required
                    value={outputUnitId}
                    onChange={(e) => setOutputUnitId(e.target.value)}
                  >
                    <option value="">Unit</option>
                    {units.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.symbol}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
              <div>
                <Label htmlFor="bom-gd">Default Godown</Label>
                <Select
                  id="bom-gd"
                  value={bomGodownId}
                  onChange={(e) => setBomGodownId(e.target.value)}
                >
                  <option value="">-- Optional --</option>
                  {godowns.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.code} — {g.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="bom-addl">Conversion Cost / Batch</Label>
                <Input
                  id="bom-addl"
                  value={addlCostBatch}
                  onChange={(e) => setAddlCostBatch(e.target.value)}
                />
              </div>
            </div>

            <DataTable>
              <TableHead>
                <tr>
                  <Th>Component Material</Th>
                  <Th>Qty / Batch</Th>
                  <Th>Unit</Th>
                  <Th>Scrap %</Th>
                  <Th>Source Godown</Th>
                  <Th></Th>
                </tr>
              </TableHead>
              <TableBody>
                {comps.map((c) => (
                  <tr key={c.key}>
                    <Td>
                      <Select
                        required
                        value={c.component_item_id}
                        onChange={(e) => {
                          const it = items.find((i) => i.id === e.target.value);
                          setComps((prev) =>
                            prev.map((x) =>
                              x.key === c.key
                                ? {
                                    ...x,
                                    component_item_id: e.target.value,
                                    unit_id: it?.base_unit_id ?? x.unit_id,
                                  }
                                : x
                            )
                          );
                        }}
                      >
                        <option value="">-- Component --</option>
                        {items
                          .filter((i) => i.item_type !== "SERVICE" && i.id !== finishedItemId)
                          .map((i) => (
                            <option key={i.id} value={i.id}>
                              {i.sku} — {i.name}
                            </option>
                          ))}
                      </Select>
                    </Td>
                    <Td className="w-28">
                      <Input
                        required
                        value={c.quantity_per_batch}
                        onChange={(e) =>
                          setComps((prev) =>
                            prev.map((x) =>
                              x.key === c.key ? { ...x, quantity_per_batch: e.target.value } : x
                            )
                          )
                        }
                      />
                    </Td>
                    <Td className="w-28">
                      <Select
                        required
                        value={c.unit_id}
                        onChange={(e) =>
                          setComps((prev) =>
                            prev.map((x) =>
                              x.key === c.key ? { ...x, unit_id: e.target.value } : x
                            )
                          )
                        }
                      >
                        <option value="">Unit</option>
                        {units.map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.symbol}
                          </option>
                        ))}
                      </Select>
                    </Td>
                    <Td className="w-24">
                      <Input
                        value={c.scrap_percent}
                        onChange={(e) =>
                          setComps((prev) =>
                            prev.map((x) =>
                              x.key === c.key ? { ...x, scrap_percent: e.target.value } : x
                            )
                          )
                        }
                      />
                    </Td>
                    <Td>
                      <Select
                        value={c.default_godown_id}
                        onChange={(e) =>
                          setComps((prev) =>
                            prev.map((x) =>
                              x.key === c.key ? { ...x, default_godown_id: e.target.value } : x
                            )
                          )
                        }
                      >
                        <option value="">BOM Default</option>
                        {godowns.map((g) => (
                          <option key={g.id} value={g.id}>
                            {g.code}
                          </option>
                        ))}
                      </Select>
                    </Td>
                    <Td>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={comps.length === 1}
                        onClick={() =>
                          setComps((prev) => prev.filter((x) => x.key !== c.key))
                        }
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>

            <div className="flex justify-between">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => setComps((prev) => [...prev, makeBomComp()])}
              >
                <Plus className="h-3.5 w-3.5" />
                Add Component
              </Button>
              <Button type="submit" disabled={!canWrite}>
                Save Bill of Materials
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Manufacturing History */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Posted Manufacturing Journals</CardTitle>
        </CardHeader>
        <CardContent>
          <DataTable>
            <TableHead>
              <tr>
                <Th>Doc No</Th>
                <Th>Date</Th>
                <Th>Batches</Th>
                <Th className="text-right">RM Consumed</Th>
                <Th className="text-right">Overhead</Th>
                <Th className="text-right">FG Cost</Th>
                <Th>Status</Th>
                <Th>GL Voucher</Th>
              </tr>
            </TableHead>
            <TableBody>
              {mfgDocs.length === 0 ? (
                <tr>
                  <Td colSpan={8} className="py-4 text-center text-[var(--lf-ink-muted)]">
                    No manufacturing production runs yet.
                  </Td>
                </tr>
              ) : (
                mfgDocs.map((d) => (
                  <tr key={d.id}>
                    <Td className="font-mono-tabular font-medium">
                      {d.document_number ?? "DRAFT"}
                    </Td>
                    <Td className="font-mono-tabular">{d.document_date}</Td>
                    <Td className="font-mono-tabular">{d.production_batches ?? "—"}</Td>
                    <Td className="text-right font-mono-tabular">
                      {formatDecimalDisplay(d.total_out_value, "INR")}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatDecimalDisplay(d.additional_manufacturing_cost, "INR")}
                    </Td>
                    <Td className="text-right font-mono-tabular font-semibold">
                      {formatDecimalDisplay(d.total_in_value, "INR")}
                    </Td>
                    <Td>
                      <Badge variant={d.status === "POSTED" ? "success" : "warning"}>
                        {d.status}
                      </Badge>
                    </Td>
                    <Td>
                      {d.voucher_id ? (
                        <Link
                          href={`/vouchers/${d.voucher_id}`}
                          className="text-xs text-[var(--lf-accent)] underline"
                        >
                          Inspect Voucher
                        </Link>
                      ) : (
                        "—"
                      )}
                    </Td>
                  </tr>
                ))
              )}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>
    </div>
  );
}
