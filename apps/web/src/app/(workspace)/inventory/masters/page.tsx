"use client";

import * as React from "react";
import { Package, Plus, Save, Warehouse, Ruler, Layers } from "lucide-react";
import {
  formatDecimalDisplay,
  type BranchSummary,
  type Godown,
  type HsnSacCode,
  type InventoryGlMode,
  type ItemNegativeStockPolicy,
  type LedgerSummary,
  type NegativeStockPolicy,
  type StockCategory,
  type StockGroup,
  type StockItem,
  type StockItemType,
  type UnitConversion,
  type UnitOfMeasure,
  type ValuationMethod,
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

export default function InventoryMastersPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const canWrite = hasPermission("inventory:write");

  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [branches, setBranches] = React.useState<BranchSummary[]>([]);
  const [hsnCodes, setHsnCodes] = React.useState<HsnSacCode[]>([]);
  const [groups, setGroups] = React.useState<StockGroup[]>([]);
  const [categories, setCategories] = React.useState<StockCategory[]>([]);
  const [units, setUnits] = React.useState<UnitOfMeasure[]>([]);
  const [conversions, setConversions] = React.useState<UnitConversion[]>([]);
  const [godowns, setGodowns] = React.useState<Godown[]>([]);
  const [items, setItems] = React.useState<StockItem[]>([]);

  // Settings state
  const [defValuation, setDefValuation] = React.useState<ValuationMethod>("FIFO");
  const [negPolicy, setNegPolicy] = React.useState<NegativeStockPolicy>("BLOCK");
  const [glMode, setGlMode] = React.useState<InventoryGlMode>("PERPETUAL");
  const [defAssetLid, setDefAssetLid] = React.useState("");
  const [defCogsLid, setDefCogsLid] = React.useState("");
  const [defAdjLid, setDefAdjLid] = React.useState("");
  const [defWipLid, setDefWipLid] = React.useState("");
  const [defOpenEqLid, setDefOpenEqLid] = React.useState("");

  // Quick master form states
  const [grpCode, setGrpCode] = React.useState("");
  const [grpName, setGrpName] = React.useState("");
  const [catCode, setCatCode] = React.useState("");
  const [catName, setCatName] = React.useState("");

  const [uomSym, setUomSym] = React.useState("");
  const [uomName, setUomName] = React.useState("");
  const [uomUqc, setUomUqc] = React.useState("NOS");
  const [uomDec, setUomDec] = React.useState("2");

  const [convFrom, setConvFrom] = React.useState("");
  const [convTo, setConvTo] = React.useState("");
  const [convFactor, setConvFactor] = React.useState("12");

  const [gdCode, setGdCode] = React.useState("");
  const [gdName, setGdName] = React.useState("");
  const [gdBranch, setGdBranch] = React.useState("");
  const [gdDefault, setGdDefault] = React.useState(false);

  // Stock Item form state
  const [sku, setSku] = React.useState("");
  const [itemName, setItemName] = React.useState("");
  const [itemGroupId, setItemGroupId] = React.useState("");
  const [itemCatId, setItemCatId] = React.useState("");
  const [itemBaseUnitId, setItemBaseUnitId] = React.useState("");
  const [itemHsnId, setItemHsnId] = React.useState("");
  const [itemType, setItemType] = React.useState<StockItemType>("GOODS");
  const [itemValMethod, setItemValMethod] = React.useState<ValuationMethod>("FIFO");
  const [itemNegPolicy, setItemNegPolicy] = React.useState<ItemNegativeStockPolicy>("INHERIT");
  const [trackBatches, setTrackBatches] = React.useState(false);
  const [trackExpiry, setTrackExpiry] = React.useState(false);
  const [trackSerials, setTrackSerials] = React.useState(false);
  const [reorderLevel, setReorderLevel] = React.useState("0.0000");
  const [reorderQty, setReorderQty] = React.useState("0.0000");
  const [stdCost, setStdCost] = React.useState("0.00");
  const [stdSellPrice, setStdSellPrice] = React.useState("0.00");

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setLoading(true);
    setError(null);
    try {
      const [sRes, ledRes, brRes, hsnRes, grpRes, catRes, uomRes, convRes, gdRes, itemRes] =
        await Promise.all([
          apiClient.getInventorySettings(companyId),
          apiClient.listLedgers(companyId, { page: 1, page_size: 200, status: "ACTIVE" }),
          apiClient.listBranches(companyId),
          apiClient.listHsnSac(companyId),
          apiClient.listStockGroups(companyId),
          apiClient.listStockCategories(companyId),
          apiClient.listUnits(companyId),
          apiClient.listUnitConversions(companyId),
          apiClient.listGodowns(companyId),
          apiClient.listStockItems(companyId),
        ]);
      setDefValuation(sRes.default_valuation_method);
      setNegPolicy(sRes.negative_stock_policy);
      setGlMode(sRes.inventory_gl_mode);
      setDefAssetLid(sRes.default_inventory_asset_ledger_id ?? "");
      setDefCogsLid(sRes.default_cogs_ledger_id ?? "");
      setDefAdjLid(sRes.default_stock_adjustment_ledger_id ?? "");
      setDefWipLid(sRes.default_manufacturing_wip_ledger_id ?? "");
      setDefOpenEqLid(sRes.default_opening_stock_equity_ledger_id ?? "");
      setLedgers(ledRes.items);
      setBranches(brRes);
      setHsnCodes(hsnRes);
      setGroups(grpRes);
      setCategories(catRes);
      setUnits(uomRes);
      setConversions(convRes);
      setGodowns(gdRes);
      setItems(itemRes);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load inventory masters.");
    } finally {
      setLoading(false);
    }
  }, [companyId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canWrite) return;
    setError(null);
    setNotice(null);
    try {
      await apiClient.upsertInventorySettings(companyId, {
        default_valuation_method: defValuation,
        negative_stock_policy: negPolicy,
        inventory_gl_mode: glMode,
        default_inventory_asset_ledger_id: defAssetLid || null,
        default_cogs_ledger_id: defCogsLid || null,
        default_stock_adjustment_ledger_id: defAdjLid || null,
        default_manufacturing_wip_ledger_id: defWipLid || null,
        default_opening_stock_equity_ledger_id: defOpenEqLid || null,
      });
      setNotice("Inventory valuation & GL posting policy saved.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save inventory settings.");
    }
  };

  const handleCreateGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    try {
      const created = await apiClient.createStockGroup(companyId, {
        code: grpCode.trim().toUpperCase(),
        name: grpName.trim(),
      });
      setGroups((prev) => [...prev, created]);
      setGrpCode("");
      setGrpName("");
      setNotice(`Stock Group ${created.code} created.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create stock group.");
    }
  };

  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    try {
      const created = await apiClient.createStockCategory(companyId, {
        code: catCode.trim().toUpperCase(),
        name: catName.trim(),
      });
      setCategories((prev) => [...prev, created]);
      setCatCode("");
      setCatName("");
      setNotice(`Stock Category ${created.code} created.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create stock category.");
    }
  };

  const handleCreateUnit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    try {
      const created = await apiClient.createUnit(companyId, {
        symbol: uomSym.trim().toUpperCase(),
        formal_name: uomName.trim(),
        uqc: uomUqc.trim().toUpperCase(),
        decimal_places: Number(uomDec) || 2,
      });
      setUnits((prev) => [...prev, created]);
      setUomSym("");
      setUomName("");
      setNotice(`Unit ${created.symbol} created.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create unit.");
    }
  };

  const handleCreateConversion = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    try {
      const created = await apiClient.createUnitConversion(companyId, {
        from_unit_id: convFrom,
        to_unit_id: convTo,
        factor: convFactor.trim(),
      });
      setConversions((prev) => [...prev, created]);
      setNotice(
        `Conversion created: 1 ${created.from_unit_symbol} = ${created.factor} ${created.to_unit_symbol}.`
      );
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create unit conversion.");
    }
  };

  const handleCreateGodown = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    try {
      const created = await apiClient.createGodown(companyId, {
        code: gdCode.trim().toUpperCase(),
        name: gdName.trim(),
        branch_id: gdBranch || null,
        is_default: gdDefault,
      });
      await loadAll();
      setGdCode("");
      setGdName("");
      setNotice(`Godown ${created.code} — ${created.name} created.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create godown.");
    }
  };

  const handleCreateItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    try {
      const created = await apiClient.createStockItem(companyId, {
        sku: sku.trim().toUpperCase(),
        name: itemName.trim(),
        stock_group_id: itemGroupId || null,
        stock_category_id: itemCatId || null,
        base_unit_id: itemBaseUnitId,
        hsn_sac_id: itemHsnId || null,
        item_type: itemType,
        valuation_method: itemValMethod,
        negative_stock_policy: itemNegPolicy,
        track_batches: trackBatches,
        track_expiry: trackExpiry,
        track_serials: trackSerials,
        reorder_level: reorderLevel.trim(),
        reorder_quantity: reorderQty.trim(),
        standard_cost: stdCost.trim(),
        standard_selling_price: stdSellPrice.trim(),
      });
      setItems((prev) => [...prev, created]);
      setSku("");
      setItemName("");
      setNotice(`Stock Item ${created.sku} — ${created.name} created.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create stock item.");
    }
  };

  const ledgerOptions = (
    <>
      <option value="">-- Select Ledger --</option>
      {ledgers.map((l) => (
        <option key={l.id} value={l.id}>
          {l.code} — {l.name} ({l.ledger_type})
        </option>
      ))}
    </>
  );

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to manage inventory items, godowns, and costing rules.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-[var(--lf-ink)]">
          Inventory Masters, Godowns & Valuation Policy
        </h1>
        <p className="text-xs text-[var(--lf-ink-muted)]">
          Configure FIFO / Weighted Average costing, negative stock guards, perpetual GL accounts,
          SKUs, UOM conversions, warehouses, batches, and serial tracking.
        </p>
      </div>

      {error ? <Alert variant="error" title="Inventory Master Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Saved">{notice}</Alert> : null}

      {/* Policy & Perpetual GL Settings */}
      <Card>
        <CardHeader>
          <CardTitle>Company Inventory Costing & Perpetual GL Settings</CardTitle>
          <CardDescription>
            Perpetual mode reconciles every receipt, issue, adjustment, manufacturing run, and
            sale directly with Inventory Asset and COGS ledgers in the same transaction.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveSettings} className="grid gap-4 md:grid-cols-4">
            <div>
              <Label htmlFor="inv-val">Default Valuation</Label>
              <Select
                id="inv-val"
                value={defValuation}
                onChange={(e) => setDefValuation(e.target.value as ValuationMethod)}
                disabled={!canWrite || loading}
              >
                <option value="FIFO">FIFO (First-In First-Out)</option>
                <option value="WEIGHTED_AVG">Weighted Average Cost</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="neg-pol">Negative Stock Control</Label>
              <Select
                id="neg-pol"
                value={negPolicy}
                onChange={(e) => setNegPolicy(e.target.value as NegativeStockPolicy)}
                disabled={!canWrite || loading}
              >
                <option value="BLOCK">BLOCK (Strict Prevention)</option>
                <option value="WARN">WARN (Allow + Flag)</option>
                <option value="ALLOW">ALLOW (Unrestricted)</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="gl-mode">Accounting Integration</Label>
              <Select
                id="gl-mode"
                value={glMode}
                onChange={(e) => setGlMode(e.target.value as InventoryGlMode)}
                disabled={!canWrite || loading}
              >
                <option value="PERPETUAL">PERPETUAL (Auto GL Postings)</option>
                <option value="PERIODIC">PERIODIC (Subledger Only)</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="asset-lid">Inventory Asset Ledger</Label>
              <Select
                id="asset-lid"
                value={defAssetLid}
                onChange={(e) => setDefAssetLid(e.target.value)}
                disabled={!canWrite}
              >
                {ledgerOptions}
              </Select>
            </div>
            <div>
              <Label htmlFor="cogs-lid">COGS Ledger</Label>
              <Select
                id="cogs-lid"
                value={defCogsLid}
                onChange={(e) => setDefCogsLid(e.target.value)}
                disabled={!canWrite}
              >
                {ledgerOptions}
              </Select>
            </div>
            <div>
              <Label htmlFor="adj-lid">Stock Adjustment Ledger</Label>
              <Select
                id="adj-lid"
                value={defAdjLid}
                onChange={(e) => setDefAdjLid(e.target.value)}
                disabled={!canWrite}
              >
                {ledgerOptions}
              </Select>
            </div>
            <div>
              <Label htmlFor="wip-lid">Manufacturing WIP / Overhead</Label>
              <Select
                id="wip-lid"
                value={defWipLid}
                onChange={(e) => setDefWipLid(e.target.value)}
                disabled={!canWrite}
              >
                {ledgerOptions}
              </Select>
            </div>
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <Label htmlFor="open-eq-lid">Opening Stock Equity</Label>
                <Select
                  id="open-eq-lid"
                  value={defOpenEqLid}
                  onChange={(e) => setDefOpenEqLid(e.target.value)}
                  disabled={!canWrite}
                >
                  {ledgerOptions}
                </Select>
              </div>
              <Button type="submit" disabled={!canWrite}>
                <Save className="h-3.5 w-3.5" />
                Save
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Groups, Categories, Units, Conversions & Godowns */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Layers className="h-4 w-4 text-[var(--lf-accent)]" />
              Stock Groups & Categories
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleCreateGroup} className="grid grid-cols-3 gap-2">
              <Input
                required
                placeholder="Code"
                value={grpCode}
                onChange={(e) => setGrpCode(e.target.value.toUpperCase())}
              />
              <Input
                required
                placeholder="Group Name"
                value={grpName}
                onChange={(e) => setGrpName(e.target.value)}
              />
              <Button type="submit" size="sm" disabled={!canWrite}>
                Add Grp
              </Button>
            </form>
            <form onSubmit={handleCreateCategory} className="grid grid-cols-3 gap-2">
              <Input
                required
                placeholder="Code"
                value={catCode}
                onChange={(e) => setCatCode(e.target.value.toUpperCase())}
              />
              <Input
                required
                placeholder="Category"
                value={catName}
                onChange={(e) => setCatName(e.target.value)}
              />
              <Button type="submit" size="sm" variant="secondary" disabled={!canWrite}>
                Add Cat
              </Button>
            </form>
            <div className="text-xs text-[var(--lf-ink-muted)] space-y-1">
              <p>
                Groups ({groups.length}): {groups.map((g) => g.code).join(", ") || "None"}
              </p>
              <p>
                Categories ({categories.length}):{" "}
                {categories.map((c) => c.code).join(", ") || "None"}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Ruler className="h-4 w-4 text-[var(--lf-accent)]" />
              Units & Conversions
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleCreateUnit} className="grid grid-cols-5 gap-2">
              <Input
                required
                placeholder="NOS"
                value={uomSym}
                onChange={(e) => setUomSym(e.target.value.toUpperCase())}
              />
              <Input
                required
                placeholder="Formal"
                value={uomName}
                onChange={(e) => setUomName(e.target.value)}
              />
              <Input
                required
                placeholder="UQC"
                value={uomUqc}
                onChange={(e) => setUomUqc(e.target.value.toUpperCase())}
              />
              <Input
                type="number"
                min={0}
                max={4}
                required
                title="Decimal places (0-4)"
                value={uomDec}
                onChange={(e) => setUomDec(e.target.value)}
              />
              <Button type="submit" size="sm" disabled={!canWrite}>
                Unit
              </Button>
            </form>

            <form onSubmit={handleCreateConversion} className="grid grid-cols-4 gap-2">
              <Select required value={convFrom} onChange={(e) => setConvFrom(e.target.value)}>
                <option value="">From</option>
                {units.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.symbol}
                  </option>
                ))}
              </Select>
              <Input
                required
                placeholder="Factor"
                value={convFactor}
                onChange={(e) => setConvFactor(e.target.value)}
              />
              <Select required value={convTo} onChange={(e) => setConvTo(e.target.value)}>
                <option value="">To</option>
                {units.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.symbol}
                  </option>
                ))}
              </Select>
              <Button type="submit" size="sm" variant="secondary" disabled={!canWrite}>
                Link
              </Button>
            </form>

            <div className="text-xs text-[var(--lf-ink-muted)] space-y-1">
              <p>Units: {units.map((u) => u.symbol).join(", ") || "None"}</p>
              <p>
                Rules:{" "}
                {conversions
                  .map((c) => `1 ${c.from_unit_symbol} = ${Number(c.factor)} ${c.to_unit_symbol}`)
                  .join(" | ") || "None"}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Warehouse className="h-4 w-4 text-[var(--lf-accent)]" />
              Godowns / Warehouses
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <form onSubmit={handleCreateGodown} className="grid grid-cols-2 gap-2">
              <Input
                required
                placeholder="MAIN"
                value={gdCode}
                onChange={(e) => setGdCode(e.target.value.toUpperCase())}
              />
              <Input
                required
                placeholder="Main Warehouse"
                value={gdName}
                onChange={(e) => setGdName(e.target.value)}
              />
              <Select value={gdBranch} onChange={(e) => setGdBranch(e.target.value)}>
                <option value="">All / Head Office</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.code} — {b.name}
                  </option>
                ))}
              </Select>
              <div className="flex items-center justify-between gap-2">
                <label className="flex items-center gap-1.5 text-xs">
                  <input
                    type="checkbox"
                    checked={gdDefault}
                    onChange={(e) => setGdDefault(e.target.checked)}
                  />
                  Default
                </label>
                <Button type="submit" size="sm" disabled={!canWrite}>
                  Add
                </Button>
              </div>
            </form>
            <div className="space-y-1 text-xs">
              {godowns.map((g) => (
                <div key={g.id} className="flex items-center justify-between">
                  <span>
                    <strong className="font-mono-tabular">{g.code}</strong> — {g.name}
                  </span>
                  {g.is_default ? <Badge variant="success">Default</Badge> : null}
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Stock Item Master */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Package className="h-4 w-4 text-[var(--lf-accent)]" />
            Stock Items & SKU Catalog
          </CardTitle>
          <CardDescription>
            Define SKU valuation method, tracking flags (Batch / Expiry / Serial), and reorder
            levels.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <form onSubmit={handleCreateItem} className="grid gap-3 md:grid-cols-4">
            <div>
              <Label htmlFor="sku">SKU Code</Label>
              <Input
                id="sku"
                required
                value={sku}
                placeholder="SKU-BRG-6204"
                onChange={(e) => setSku(e.target.value.toUpperCase())}
                disabled={!canWrite}
              />
            </div>
            <div>
              <Label htmlFor="item-name">Item Name</Label>
              <Input
                id="item-name"
                required
                value={itemName}
                placeholder="SKF 6204 Deep Groove Bearing"
                onChange={(e) => setItemName(e.target.value)}
                disabled={!canWrite}
              />
            </div>
            <div>
              <Label htmlFor="item-uom">Base Unit</Label>
              <Select
                id="item-uom"
                required
                value={itemBaseUnitId}
                onChange={(e) => setItemBaseUnitId(e.target.value)}
                disabled={!canWrite}
              >
                <option value="">-- Select Base Unit --</option>
                {units.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.symbol} — {u.formal_name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="item-type">Classification</Label>
              <Select
                id="item-type"
                value={itemType}
                onChange={(e) => setItemType(e.target.value as StockItemType)}
                disabled={!canWrite}
              >
                <option value="GOODS">Trading Goods</option>
                <option value="RAW_MATERIAL">Raw Material</option>
                <option value="FINISHED_GOOD">Finished Good</option>
                <option value="CONSUMABLE">Consumable</option>
                <option value="SERVICE">Service (Non-Stock)</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="item-grp">Stock Group</Label>
              <Select
                id="item-grp"
                value={itemGroupId}
                onChange={(e) => setItemGroupId(e.target.value)}
                disabled={!canWrite}
              >
                <option value="">-- Optional --</option>
                {groups.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.code} — {g.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="item-cat">Stock Category</Label>
              <Select
                id="item-cat"
                value={itemCatId}
                onChange={(e) => setItemCatId(e.target.value)}
                disabled={!canWrite}
              >
                <option value="">-- Optional --</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="item-val">Valuation Method</Label>
              <Select
                id="item-val"
                value={itemValMethod}
                onChange={(e) => setItemValMethod(e.target.value as ValuationMethod)}
                disabled={!canWrite}
              >
                <option value="FIFO">FIFO</option>
                <option value="WEIGHTED_AVG">WEIGHTED_AVG</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="item-neg">Negative Stock Policy</Label>
              <Select
                id="item-neg"
                value={itemNegPolicy}
                onChange={(e) => setItemNegPolicy(e.target.value as ItemNegativeStockPolicy)}
                disabled={!canWrite}
              >
                <option value="INHERIT">INHERIT Company Policy</option>
                <option value="BLOCK">BLOCK</option>
                <option value="WARN">WARN</option>
                <option value="ALLOW">ALLOW</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="item-hsn">HSN/SAC (Optional)</Label>
              <Select
                id="item-hsn"
                value={itemHsnId}
                onChange={(e) => setItemHsnId(e.target.value)}
                disabled={!canWrite}
              >
                <option value="">-- None --</option>
                {hsnCodes.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.code} ({h.supply_type})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="reord-lvl">Reorder Level</Label>
              <Input
                id="reord-lvl"
                value={reorderLevel}
                onChange={(e) => setReorderLevel(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="std-cost">Standard Cost</Label>
              <Input
                id="std-cost"
                value={stdCost}
                onChange={(e) => setStdCost(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="std-price">Selling Price</Label>
              <Input
                id="std-price"
                value={stdSellPrice}
                onChange={(e) => setStdSellPrice(e.target.value)}
              />
            </div>
            <div className="md:col-span-3 flex flex-wrap items-center gap-5 pt-2 text-xs">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={trackBatches}
                  onChange={(e) => setTrackBatches(e.target.checked)}
                />
                Batch / Lot Tracking
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={trackExpiry}
                  onChange={(e) => {
                    setTrackExpiry(e.target.checked);
                    if (e.target.checked) setTrackBatches(true);
                  }}
                />
                Expiry Date Mandatory
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={trackSerials}
                  onChange={(e) => setTrackSerials(e.target.checked)}
                />
                Serial Number Tracking
              </label>
              <Input
                className="w-36"
                placeholder="Reorder Qty"
                value={reorderQty}
                onChange={(e) => setReorderQty(e.target.value)}
              />
            </div>
            <div className="flex justify-end">
              <Button type="submit" disabled={!canWrite}>
                <Plus className="h-3.5 w-3.5" />
                Add Stock Item
              </Button>
            </div>
          </form>

          <DataTable>
            <TableHead>
              <tr>
                <Th>SKU</Th>
                <Th>Name</Th>
                <Th>Type</Th>
                <Th>Base UOM</Th>
                <Th>Valuation</Th>
                <Th>Tracking</Th>
                <Th className="text-right">Reorder Lvl</Th>
                <Th className="text-right">Std Cost</Th>
              </tr>
            </TableHead>
            <TableBody>
              {items.length === 0 ? (
                <tr>
                  <Td colSpan={8} className="py-6 text-center text-[var(--lf-ink-muted)]">
                    No stock items created yet.
                  </Td>
                </tr>
              ) : (
                items.map((it) => (
                  <tr key={it.id}>
                    <Td className="font-mono-tabular font-medium">{it.sku}</Td>
                    <Td>
                      <div>{it.name}</div>
                      <div className="text-[11px] text-[var(--lf-ink-muted)]">
                        {it.stock_group_name ?? "Ungrouped"}
                        {it.stock_category_name ? ` / ${it.stock_category_name}` : ""}
                      </div>
                    </Td>
                    <Td>
                      <Badge variant="neutral">{it.item_type}</Badge>
                    </Td>
                    <Td className="font-mono-tabular">{it.base_unit_symbol}</Td>
                    <Td>
                      <Badge variant={it.valuation_method === "FIFO" ? "success" : "warning"}>
                        {it.valuation_method}
                      </Badge>
                    </Td>
                    <Td>
                      <div className="flex flex-wrap gap-1">
                        {it.track_batches ? <Badge variant="neutral">Batch</Badge> : null}
                        {it.track_expiry ? <Badge variant="warning">Expiry</Badge> : null}
                        {it.track_serials ? <Badge variant="success">Serial</Badge> : null}
                        {!it.track_batches && !it.track_expiry && !it.track_serials ? "Standard" : null}
                      </div>
                    </Td>
                    <Td className="text-right font-mono-tabular">{Number(it.reorder_level)}</Td>
                    <Td className="text-right font-mono-tabular">
                      {formatDecimalDisplay(it.standard_cost, "INR")}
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
