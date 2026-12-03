"use client";

import * as React from "react";
import Link from "next/link";
import { Factory, PackageCheck, Plus, Wrench } from "lucide-react";
import {
  formatDecimalDisplay,
  type BillOfMaterial,
  type CostCentre,
  type Godown,
  type LedgerSummary,
  type ManufacturingSettings,
  type ProdCostType,
  type ProductionOrderSummary,
  type StockItem,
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

export default function ManufacturingOrdersPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const fyId = context?.active_financial_year?.id ?? "";
  const currency = context?.active_company?.base_currency ?? "INR";
  const defaultDate = context?.active_financial_year?.start_date ?? "2026-04-01";
  const canWrite = hasPermission("manufacturing:write");
  const canPost = hasPermission("manufacturing:post");

  const [settings, setSettings] = React.useState<ManufacturingSettings | null>(null);
  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [items, setItems] = React.useState<StockItem[]>([]);
  const [godowns, setGodowns] = React.useState<Godown[]>([]);
  const [boms, setBoms] = React.useState<BillOfMaterial[]>([]);
  const [centres, setCentres] = React.useState<CostCentre[]>([]);
  const [orders, setOrders] = React.useState<ProductionOrderSummary[]>([]);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  // Settings form
  const [wipLid, setWipLid] = React.useState("");
  const [labourLid, setLabourLid] = React.useState("");
  const [ovhLid, setOvhLid] = React.useState("");
  const [scrapLid, setScrapLid] = React.useState("");
  const [wastageLid, setWastageLid] = React.useState("");
  const [varLid, setVarLid] = React.useState("");

  // Create Production Order
  const [orderDate, setOrderDate] = React.useState(defaultDate);
  const [bomId, setBomId] = React.useState("");
  const [fgItemId, setFgItemId] = React.useState("");
  const [plannedQty, setPlannedQty] = React.useState("10.0000");
  const [srcGdId, setSrcGdId] = React.useState("");
  const [fgGdId, setFgGdId] = React.useState("");
  const [ccId, setCcId] = React.useState("");

  // Active Work Order Operations
  const [activeOrderId, setActiveOrderId] = React.useState("");
  const [matItemId, setMatItemId] = React.useState("");
  const [matGdId, setMatGdId] = React.useState("");
  const [matQty, setMatQty] = React.useState("10.0000");

  const [costType, setCostType] = React.useState<ProdCostType>("DIRECT_LABOUR");
  const [costDesc, setCostDesc] = React.useState("Assembly Labour Hours");
  const [costAmt, setCostAmt] = React.useState("2500.00");
  const [costOffsetLid, setCostOffsetLid] = React.useState("");

  const [compFgQty, setCompFgQty] = React.useState("10.0000");
  const [compScrapItemId, setCompScrapItemId] = React.useState("");
  const [compScrapQty, setCompScrapQty] = React.useState("0");
  const [compScrapVal, setCompScrapVal] = React.useState("0");
  const [compWastageQty, setCompWastageQty] = React.useState("0");
  const [compWastageCost, setCompWastageCost] = React.useState("0");
  const [compReason, setCompReason] = React.useState("");

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [s, ledPage, itemList, gdList, bomList, ccList, orderList] = await Promise.all([
        apiClient.getMfgSettings(companyId),
        apiClient.listLedgers(companyId, { page_size: 200 }),
        apiClient.listStockItems(companyId),
        apiClient.listGodowns(companyId),
        apiClient.listBoms(companyId),
        apiClient.listCostCentres(companyId),
        apiClient.listProductionOrders(companyId),
      ]);
      setSettings(s);
      setWipLid(s.default_wip_ledger_id ?? "");
      setLabourLid(s.default_labour_absorbed_ledger_id ?? "");
      setOvhLid(s.default_overhead_absorbed_ledger_id ?? "");
      setScrapLid(s.default_scrap_recovery_ledger_id ?? "");
      setWastageLid(s.default_wastage_loss_ledger_id ?? "");
      setVarLid(s.default_variance_ledger_id ?? "");
      setLedgers(ledPage.items);
      setItems(itemList);
      setGodowns(gdList);
      setBoms(bomList);
      setCentres(ccList);
      setOrders(orderList);
      if (orderList.length > 0 && !activeOrderId) {
        setActiveOrderId(orderList[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load manufacturing orders.");
    }
  }, [companyId, activeOrderId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    setNotice(null);
    try {
      const updated = await apiClient.upsertMfgSettings(companyId, {
        default_wip_ledger_id: wipLid || null,
        default_labour_absorbed_ledger_id: labourLid || null,
        default_overhead_absorbed_ledger_id: ovhLid || null,
        default_scrap_recovery_ledger_id: scrapLid || null,
        default_wastage_loss_ledger_id: wastageLid || null,
        default_variance_ledger_id: varLid || null,
      });
      setSettings(updated);
      setNotice("Manufacturing GL ledger defaults saved.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save manufacturing settings.");
    }
  };

  const handleCreateOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createProductionOrder(companyId, {
        financial_year_id: fyId || undefined,
        cost_centre_id: ccId || null,
        order_date: orderDate,
        bom_id: bomId || null,
        finished_item_id: fgItemId || null,
        planned_quantity: plannedQty,
        source_godown_id: srcGdId || null,
        finished_godown_id: fgGdId || null,
        wip_ledger_id: wipLid || null,
      });
      setActiveOrderId(created.id);
      setNotice(`Production Order ${created.order_number} released.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create production order.");
    }
  };

  const handleIssueMaterial = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !activeOrderId || !matItemId) return;
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.issueProductionMaterials(companyId, activeOrderId, {
        issue_date: orderDate,
        lines: [{ item_id: matItemId, godown_id: matGdId || null, txn_quantity: matQty }],
      });
      setNotice(`Issued materials to ${res.order_number}. WIP Balance: ${res.wip_balance}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to issue materials.");
    }
  };

  const handleRecordCost = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !activeOrderId) return;
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.recordProductionCost(companyId, activeOrderId, {
        cost_date: orderDate,
        cost_type: costType,
        description: costDesc,
        amount: costAmt,
        offset_ledger_id: costOffsetLid || null,
      });
      setNotice(`Absorbed ${costType} into ${res.order_number}. WIP Balance: ${res.wip_balance}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to record production cost.");
    }
  };

  const handleCompleteOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !activeOrderId) return;
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.completeProductionOrder(companyId, activeOrderId, {
        completion_date: orderDate,
        finished_godown_id: fgGdId || null,
        finished_qty: compFgQty,
        scrap_item_id: compScrapItemId || null,
        scrap_qty: compScrapQty,
        scrap_value: compScrapVal,
        wastage_qty: compWastageQty,
        wastage_cost: compWastageCost,
        wastage_reason: compReason.trim() || null,
        mark_completed: true,
      });
      setNotice(`Completed ${res.order_number}. Unit Finished Cost: ${res.unit_finished_cost}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to complete production order.");
    }
  };

  const activeOrder = orders.find((o) => o.id === activeOrderId) ?? null;

  if (!context?.active_company) {
    return <Alert variant="warning">Select an active company to manage Production Orders &amp; WIP.</Alert>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-[var(--lf-ink)]">
            Production Orders, Raw Materials, Labour, Scrap &amp; WIP
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Shop-floor work orders with perpetual Inventory movements, WIP GL absorption, scrap recovery &amp; job costing.
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/inventory/manufacturing">
            <Button variant="secondary" size="sm">
              BOM Recipes
            </Button>
          </Link>
          <Link href="/manufacturing/wip-costing">
            <Button size="sm">WIP &amp; Job Costing Report</Button>
          </Link>
        </div>
      </div>

      {error ? <Alert variant="danger">{error}</Alert> : null}
      {notice ? <Alert variant="success">{notice}</Alert> : null}

      {/* Settings */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Wrench className="h-4 w-4 text-[var(--lf-accent)]" />
            Manufacturing GL Integration Defaults {settings ? "(Configured)" : ""}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveSettings} className="grid grid-cols-1 gap-3 md:grid-cols-6">
            <div>
              <Label htmlFor="ms-wip">WIP Asset Ledger</Label>
              <Select id="ms-wip" value={wipLid} onChange={(e) => setWipLid(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ms-lab">Direct Labour Absorbed</Label>
              <Select id="ms-lab" value={labourLid} onChange={(e) => setLabourLid(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ms-ovh">Overhead Absorbed</Label>
              <Select id="ms-ovh" value={ovhLid} onChange={(e) => setOvhLid(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ms-scr">Scrap Recovery Ledger</Label>
              <Select id="ms-scr" value={scrapLid} onChange={(e) => setScrapLid(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ms-was">Wastage / Spoilage Loss</Label>
              <Select id="ms-was" value={wastageLid} onChange={(e) => setWastageLid(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="flex gap-2 items-end">
              <div className="flex-1">
                <Label htmlFor="ms-var">Variance Ledger</Label>
                <Select id="ms-var" value={varLid} onChange={(e) => setVarLid(e.target.value)}>
                  <option value="">-- Select --</option>
                  {ledgers.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.code} — {l.name}
                    </option>
                  ))}
                </Select>
              </div>
              <Button type="submit" variant="secondary" disabled={!canWrite}>
                Save
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Release Work Order */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Factory className="h-4 w-4 text-[var(--lf-accent)]" />
            Release New Production Order
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreateOrder} className="grid grid-cols-1 gap-3 md:grid-cols-6">
            <div>
              <Label htmlFor="po-date">Order Date</Label>
              <Input id="po-date" type="date" value={orderDate} onChange={(e) => setOrderDate(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="po-bom">Bill of Materials</Label>
              <Select id="po-bom" value={bomId} onChange={(e) => setBomId(e.target.value)}>
                <option value="">-- Optional BOM --</option>
                {boms.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.bom_code} — {b.finished_name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="po-fg">Finished SKU (if no BOM)</Label>
              <Select id="po-fg" value={fgItemId} onChange={(e) => setFgItemId(e.target.value)}>
                <option value="">-- From BOM --</option>
                {items.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.sku} — {i.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="po-qty">Planned Qty</Label>
              <Input id="po-qty" required value={plannedQty} onChange={(e) => setPlannedQty(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="po-sgd">Raw Godown</Label>
              <Select id="po-sgd" value={srcGdId} onChange={(e) => setSrcGdId(e.target.value)}>
                <option value="">-- Default --</option>
                {godowns.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.code} — {g.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="po-fgd">FG Godown</Label>
              <Select id="po-fgd" value={fgGdId} onChange={(e) => setFgGdId(e.target.value)}>
                <option value="">-- Default --</option>
                {godowns.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.code} — {g.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="md:col-span-4">
              <Label htmlFor="po-cc">Job / Project Cost Centre</Label>
              <Select id="po-cc" value={ccId} onChange={(e) => setCcId(e.target.value)}>
                <option value="">-- None --</option>
                {centres.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="flex items-end justify-end md:col-span-2">
              <Button type="submit" disabled={!canWrite}>
                <Plus className="h-3.5 w-3.5" />
                Release Work Order
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Orders Table + Shop Floor Actions */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <PackageCheck className="h-4 w-4 text-[var(--lf-accent)]" />
            Shop-Floor Operations &amp; WIP Execution
          </CardTitle>
          <CardDescription>
            Select a Production Order to issue raw materials, absorb labour/overhead, and book Finished Goods, Scrap &amp; Wastage.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="max-w-md">
            <Label htmlFor="po-active">Selected Work Order</Label>
            <Select id="po-active" value={activeOrderId} onChange={(e) => setActiveOrderId(e.target.value)}>
              <option value="">-- Select Work Order --</option>
              {orders.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.order_number} — {o.finished_item_name} ({o.status}, WIP: {o.wip_balance})
                </option>
              ))}
            </Select>
          </div>

          {activeOrder ? (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              {/* Issue Material */}
              <form
                onSubmit={handleIssueMaterial}
                className="space-y-2 rounded-md border border-[var(--lf-border)] p-3 text-xs"
              >
                <div className="font-semibold text-[var(--lf-ink)]">1. Issue Raw Material to WIP</div>
                <Label htmlFor="mi-item">Raw SKU</Label>
                <Select id="mi-item" required value={matItemId} onChange={(e) => setMatItemId(e.target.value)}>
                  <option value="">-- Select Item --</option>
                  {items.map((i) => (
                    <option key={i.id} value={i.id}>
                      {i.sku} — {i.name}
                    </option>
                  ))}
                </Select>
                <Label htmlFor="mi-gd">Source Godown</Label>
                <Select id="mi-gd" value={matGdId} onChange={(e) => setMatGdId(e.target.value)}>
                  <option value="">-- Order Default --</option>
                  {godowns.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.code} — {g.name}
                    </option>
                  ))}
                </Select>
                <Label htmlFor="mi-qty">Issue Quantity</Label>
                <Input id="mi-qty" required value={matQty} onChange={(e) => setMatQty(e.target.value)} />
                <Button type="submit" size="sm" className="w-full" disabled={!canPost}>
                  Post Material Issue (Dr WIP / Cr RM)
                </Button>
              </form>

              {/* Absorb Labour / Overhead */}
              <form
                onSubmit={handleRecordCost}
                className="space-y-2 rounded-md border border-[var(--lf-border)] p-3 text-xs"
              >
                <div className="font-semibold text-[var(--lf-ink)]">2. Record Labour / Overhead Cost</div>
                <Label htmlFor="ce-type">Cost Element</Label>
                <Select
                  id="ce-type"
                  value={costType}
                  onChange={(e) => setCostType(e.target.value as ProdCostType)}
                >
                  <option value="DIRECT_LABOUR">Direct Labour</option>
                  <option value="FACTORY_OVERHEAD">Factory Overhead</option>
                  <option value="MACHINE_HOURS">Machine Hours</option>
                  <option value="SUBCONTRACTING">Subcontracting</option>
                </Select>
                <Label htmlFor="ce-desc">Description</Label>
                <Input id="ce-desc" required value={costDesc} onChange={(e) => setCostDesc(e.target.value)} />
                <Label htmlFor="ce-amt">Amount &amp; Offset Ledger</Label>
                <div className="grid grid-cols-2 gap-2">
                  <Input id="ce-amt" aria-label="Cost entry amount" required value={costAmt} onChange={(e) => setCostAmt(e.target.value)} />
                  <Select aria-label="Cost offset ledger" value={costOffsetLid} onChange={(e) => setCostOffsetLid(e.target.value)}>
                    <option value="">Default Offset</option>
                    {ledgers.map((l) => (
                      <option key={l.id} value={l.id}>
                        {l.code}
                      </option>
                    ))}
                  </Select>
                </div>
                <Button type="submit" size="sm" className="w-full" disabled={!canPost}>
                  Absorb Into WIP
                </Button>
              </form>

              {/* Complete FG + Scrap + Wastage */}
              <form
                onSubmit={handleCompleteOrder}
                className="space-y-2 rounded-md border border-[var(--lf-border)] p-3 text-xs"
              >
                <div className="font-semibold text-[var(--lf-ink)]">3. Complete FG, Scrap &amp; Wastage</div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <Label htmlFor="cp-fgqty">FG Qty Produced</Label>
                    <Input id="cp-fgqty" required value={compFgQty} onChange={(e) => setCompFgQty(e.target.value)} />
                  </div>
                  <div>
                    <Label htmlFor="cp-scrit">Scrap Item (Opt)</Label>
                    <Select
                      id="cp-scrit"
                      value={compScrapItemId}
                      onChange={(e) => setCompScrapItemId(e.target.value)}
                    >
                      <option value="">-- None --</option>
                      {items.map((i) => (
                        <option key={i.id} value={i.id}>
                          {i.sku}
                        </option>
                      ))}
                    </Select>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <Label htmlFor="cp-scrq">Scrap Qty / Val</Label>
                    <div className="flex gap-1">
                      <Input id="cp-scrq" value={compScrapQty} onChange={(e) => setCompScrapQty(e.target.value)} />
                      <Input aria-label="Scrap value" value={compScrapVal} onChange={(e) => setCompScrapVal(e.target.value)} />
                    </div>
                  </div>
                  <div>
                    <Label htmlFor="cp-wasq">Wastage Qty / Cost</Label>
                    <div className="flex gap-1">
                      <Input id="cp-wasq" value={compWastageQty} onChange={(e) => setCompWastageQty(e.target.value)} />
                      <Input aria-label="Wastage cost" value={compWastageCost} onChange={(e) => setCompWastageCost(e.target.value)} />
                    </div>
                  </div>
                </div>
                <Input
                  aria-label="Wastage or spoilage note"
                  placeholder="Wastage / spoilage note"
                  value={compReason}
                  onChange={(e) => setCompReason(e.target.value)}
                />
                <Button type="submit" size="sm" className="w-full" disabled={!canPost}>
                  Complete Production &amp; Credit WIP
                </Button>
              </form>
            </div>
          ) : null}

          <DataTable>
            <TableHead>
              <tr>
                <Th>Work Order</Th>
                <Th>Finished Good</Th>
                <Th>Status</Th>
                <Th className="text-right">Planned / Prod</Th>
                <Th className="text-right">Material + Lbr + Ovh</Th>
                <Th className="text-right">FG Cost</Th>
                <Th className="text-right">WIP Balance</Th>
              </tr>
            </TableHead>
            <TableBody>
              {orders.map((o) => (
                <tr key={o.id}>
                  <Td className="font-mono text-xs font-medium">{o.order_number}</Td>
                  <Td>
                    <div className="text-xs font-medium">{o.finished_item_name}</div>
                    <div className="font-mono text-[10px] text-[var(--lf-ink-subtle)]">{o.finished_item_sku}</div>
                  </Td>
                  <Td>
                    <Badge variant={o.status === "COMPLETED" || o.status === "CLOSED" ? "success" : "warning"}>
                      {o.status}
                    </Badge>
                  </Td>
                  <Td className="text-right font-mono text-xs">
                    {o.produced_quantity} / {o.planned_quantity}
                  </Td>
                  <Td className="text-right font-mono text-xs">
                    {formatDecimalDisplay(
                      (
                        Number(o.total_material_issued_cost) +
                        Number(o.total_labour_cost) +
                        Number(o.total_overhead_cost)
                      ).toFixed(4),
                      currency
                    )}
                  </Td>
                  <Td className="text-right font-mono">
                    {formatDecimalDisplay(o.total_finished_cost, currency)}
                  </Td>
                  <Td className="text-right font-mono font-medium">
                    {formatDecimalDisplay(o.wip_balance, currency)}
                  </Td>
                </tr>
              ))}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>
    </div>
  );
}
