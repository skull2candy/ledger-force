"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowLeftRight, Plus, RotateCcw, Send, Trash2 } from "lucide-react";
import {
  formatDecimalDisplay,
  type Godown,
  type InventoryDocumentSummary,
  type InventoryDocumentType,
  type InventoryLineRole,
  type LedgerSummary,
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

interface DraftInvLine {
  key: string;
  line_role: InventoryLineRole;
  item_id: string;
  source_godown_id: string;
  destination_godown_id: string;
  batch_number: string;
  expiry_date: string;
  serials_csv: string;
  txn_quantity: string;
  txn_unit_id: string;
  unit_cost: string;
  physical_counted_qty: string;
  adjustment_reason: string;
  contra_ledger_id: string;
}

function makeLine(role: InventoryLineRole): DraftInvLine {
  return {
    key: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    line_role: role,
    item_id: "",
    source_godown_id: "",
    destination_godown_id: "",
    batch_number: "",
    expiry_date: "",
    serials_csv: "",
    txn_quantity: "1.0000",
    txn_unit_id: "",
    unit_cost: "0.0000",
    physical_counted_qty: "0.0000",
    adjustment_reason: "",
    contra_ledger_id: "",
  };
}

function defaultRoleForDocType(docType: InventoryDocumentType): InventoryLineRole {
  switch (docType) {
    case "OPENING_STOCK":
    case "STOCK_RECEIPT":
      return "IN";
    case "STOCK_ISSUE":
      return "OUT";
    case "STOCK_TRANSFER":
      return "TRANSFER";
    case "PHYSICAL_VERIFICATION":
      return "PHYSICAL_COUNT";
    case "STOCK_ADJUSTMENT":
    case "STOCK_JOURNAL":
      return "OUT";
    case "MANUFACTURING_JOURNAL":
      return "CONSUMPTION";
  }
}

export default function InventoryOperationsPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const canWrite = hasPermission("inventory:write");
  const canPost = hasPermission("inventory:post");
  const canAdjust = hasPermission("inventory:adjust");

  const [items, setItems] = React.useState<StockItem[]>([]);
  const [godowns, setGodowns] = React.useState<Godown[]>([]);
  const [units, setUnits] = React.useState<UnitOfMeasure[]>([]);
  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [docs, setDocs] = React.useState<InventoryDocumentSummary[]>([]);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const [docType, setDocType] = React.useState<InventoryDocumentType>("STOCK_RECEIPT");
  const [docDate, setDocDate] = React.useState(
    context?.active_financial_year?.start_date ?? "2026-04-01"
  );
  const [referenceNo, setReferenceNo] = React.useState("");
  const [notes, setNotes] = React.useState("");
  const [lines, setLines] = React.useState<DraftInvLine[]>([makeLine("IN")]);
  const [submitting, setSubmitting] = React.useState(false);

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [itemList, gdList, uomList, ledPage, docList] = await Promise.all([
        apiClient.listStockItems(companyId),
        apiClient.listGodowns(companyId),
        apiClient.listUnits(companyId),
        apiClient.listLedgers(companyId, { page: 1, page_size: 200, status: "ACTIVE" }),
        apiClient.listInventoryDocuments(companyId),
      ]);
      setItems(itemList);
      setGodowns(gdList);
      setUnits(uomList);
      setLedgers(ledPage.items);
      setDocs(docList.filter((d) => d.document_type !== "MANUFACTURING_JOURNAL"));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load stock operations.");
    }
  }, [companyId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleDocTypeChange = (next: InventoryDocumentType) => {
    setDocType(next);
    const defRole = defaultRoleForDocType(next);
    setLines([makeLine(defRole)]);
  };

  const updateLine = (key: string, patch: Partial<DraftInvLine>) => {
    setLines((prev) => prev.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  };

  const handleCreateAndOptionallyPost = async (postNow: boolean) => {
    if (!companyId || !canWrite) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const draft = await apiClient.createInventoryDocument(companyId, {
        financial_year_id: context?.active_financial_year?.id ?? undefined,
        document_type: docType,
        document_date: docDate,
        reference_number: referenceNo.trim() || null,
        notes: notes.trim() || null,
        lines: lines.map((l) => ({
          line_role: l.line_role,
          item_id: l.item_id,
          source_godown_id: l.source_godown_id || null,
          destination_godown_id: l.destination_godown_id || null,
          batch_number: l.batch_number.trim() || null,
          expiry_date: l.expiry_date || null,
          serial_numbers: l.serials_csv
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          txn_quantity: l.txn_quantity.trim(),
          txn_unit_id: l.txn_unit_id || null,
          unit_cost: l.unit_cost.trim() || "0.0000",
          physical_counted_qty:
            l.line_role === "PHYSICAL_COUNT" ? l.physical_counted_qty.trim() : null,
          adjustment_reason: l.adjustment_reason.trim() || null,
          contra_ledger_id: l.contra_ledger_id || null,
        })),
      });
      const finalDoc =
        postNow && canPost
          ? await apiClient.postInventoryDocument(companyId, draft.id)
          : draft;
      setNotice(
        postNow
          ? `Posted ${finalDoc.document_number ?? finalDoc.document_type} atomically.`
          : `Saved draft ${finalDoc.document_type} (${finalDoc.id}).`
      );
      setReferenceNo("");
      setNotes("");
      setLines([makeLine(defaultRoleForDocType(docType))]);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Stock operation failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handlePostExisting = async (id: string) => {
    if (!companyId || !canPost) return;
    setError(null);
    try {
      const posted = await apiClient.postInventoryDocument(companyId, id);
      setNotice(`Posted ${posted.document_number}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to post stock document.");
    }
  };

  const handleReverseExisting = async (id: string) => {
    if (!companyId || !canAdjust) return;
    setError(null);
    try {
      const rev = await apiClient.reverseInventoryDocument(
        companyId,
        id,
        "Operational reversal from inventory register"
      );
      setNotice(`Created mirror reversal ${rev.document_number}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to reverse document.");
    }
  };

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to post stock receipts, issues, transfers, or physical counts.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-[var(--lf-ink)]">
          Stock Operations, Transfers & Physical Verification
        </h1>
        <p className="text-xs text-[var(--lf-ink-muted)]">
          Record Opening Stock, Receipts (GRN), Issues, Godown Transfers, Adjustments, Physical
          Counts, and Stock Journals with FIFO / Weighted Avg costing and batch/serial validation.
        </p>
      </div>

      {error ? <Alert variant="error" title="Inventory Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Updated">{notice}</Alert> : null}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <ArrowLeftRight className="h-4 w-4 text-[var(--lf-accent)]" />
            New Stock Document
          </CardTitle>
          <CardDescription>
            Each line writes immutable audit entries in StockMovements inside one database transaction.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 md:grid-cols-4">
            <div>
              <Label htmlFor="inv-doc-type">Document Type</Label>
              <Select
                id="inv-doc-type"
                value={docType}
                onChange={(e) => handleDocTypeChange(e.target.value as InventoryDocumentType)}
              >
                <option value="OPENING_STOCK">Opening Stock</option>
                <option value="STOCK_RECEIPT">Stock Receipt (GRN)</option>
                <option value="STOCK_ISSUE">Stock Issue</option>
                <option value="STOCK_TRANSFER">Godown Stock Transfer</option>
                <option value="STOCK_ADJUSTMENT">Stock Adjustment</option>
                <option value="PHYSICAL_VERIFICATION">Physical Stock Verification</option>
                <option value="STOCK_JOURNAL">Stock Journal (Multi-Role)</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="inv-doc-date">Document Date</Label>
              <Input
                id="inv-doc-date"
                type="date"
                value={docDate}
                onChange={(e) => setDocDate(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="inv-ref">Reference No.</Label>
              <Input
                id="inv-ref"
                placeholder="GRN / Challan / Slip No."
                value={referenceNo}
                onChange={(e) => setReferenceNo(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="inv-notes">Notes</Label>
              <Input
                id="inv-notes"
                placeholder="Narration"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>
          </div>

          <DataTable>
            <TableHead>
              <tr>
                <Th>Role</Th>
                <Th>Stock Item</Th>
                <Th>Source Godown</Th>
                <Th>Dest Godown</Th>
                <Th>Batch / Expiry</Th>
                <Th>Serials (CSV)</Th>
                <Th>{docType === "PHYSICAL_VERIFICATION" ? "Counted Qty" : "Qty"}</Th>
                <Th>UOM</Th>
                <Th>Unit Cost</Th>
                <Th>Contra GL</Th>
                <Th></Th>
              </tr>
            </TableHead>
            <TableBody>
              {lines.map((line) => (
                <tr key={line.key}>
                  <Td className="min-w-[110px]">
                    <Select
                      value={line.line_role}
                      disabled={
                        docType !== "STOCK_JOURNAL" && docType !== "STOCK_ADJUSTMENT"
                      }
                      onChange={(e) =>
                        updateLine(line.key, { line_role: e.target.value as InventoryLineRole })
                      }
                    >
                      <option value="IN">IN</option>
                      <option value="OUT">OUT</option>
                      <option value="TRANSFER">TRANSFER</option>
                      <option value="PHYSICAL_COUNT">PHYSICAL_COUNT</option>
                      <option value="CONSUMPTION">CONSUMPTION</option>
                      <option value="PRODUCTION">PRODUCTION</option>
                    </Select>
                  </Td>
                  <Td className="min-w-[160px]">
                    <Select
                      value={line.item_id}
                      onChange={(e) => {
                        const it = items.find((i) => i.id === e.target.value);
                        updateLine(line.key, {
                          item_id: e.target.value,
                          txn_unit_id: it?.base_unit_id ?? line.txn_unit_id,
                          unit_cost: it?.standard_cost ?? line.unit_cost,
                        });
                      }}
                    >
                      <option value="">-- Item --</option>
                      {items
                        .filter((i) => i.item_type !== "SERVICE")
                        .map((i) => (
                          <option key={i.id} value={i.id}>
                            {i.sku} — {i.name}
                          </option>
                        ))}
                    </Select>
                  </Td>
                  <Td className="min-w-[125px]">
                    <Select
                      value={line.source_godown_id}
                      disabled={line.line_role === "IN" || line.line_role === "PRODUCTION"}
                      onChange={(e) =>
                        updateLine(line.key, { source_godown_id: e.target.value })
                      }
                    >
                      <option value="">-- Source --</option>
                      {godowns.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.code} — {g.name}
                        </option>
                      ))}
                    </Select>
                  </Td>
                  <Td className="min-w-[125px]">
                    <Select
                      value={line.destination_godown_id}
                      disabled={
                        line.line_role === "OUT" ||
                        line.line_role === "CONSUMPTION" ||
                        line.line_role === "PHYSICAL_COUNT"
                      }
                      onChange={(e) =>
                        updateLine(line.key, { destination_godown_id: e.target.value })
                      }
                    >
                      <option value="">-- Dest --</option>
                      {godowns.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.code} — {g.name}
                        </option>
                      ))}
                    </Select>
                  </Td>
                  <Td className="min-w-[120px] space-y-1">
                    <Input
                      placeholder="Batch"
                      value={line.batch_number}
                      onChange={(e) => updateLine(line.key, { batch_number: e.target.value })}
                    />
                    {line.line_role === "IN" ? (
                      <Input
                        type="date"
                        value={line.expiry_date}
                        onChange={(e) => updateLine(line.key, { expiry_date: e.target.value })}
                      />
                    ) : null}
                  </Td>
                  <Td className="min-w-[120px]">
                    <Input
                      placeholder="S1,S2"
                      value={line.serials_csv}
                      onChange={(e) => updateLine(line.key, { serials_csv: e.target.value })}
                    />
                  </Td>
                  <Td className="w-24">
                    {line.line_role === "PHYSICAL_COUNT" ? (
                      <Input
                        value={line.physical_counted_qty}
                        onChange={(e) =>
                          updateLine(line.key, { physical_counted_qty: e.target.value })
                        }
                      />
                    ) : (
                      <Input
                        value={line.txn_quantity}
                        onChange={(e) => updateLine(line.key, { txn_quantity: e.target.value })}
                      />
                    )}
                  </Td>
                  <Td className="min-w-[90px]">
                    <Select
                      value={line.txn_unit_id}
                      onChange={(e) => updateLine(line.key, { txn_unit_id: e.target.value })}
                    >
                      <option value="">Base</option>
                      {units.map((u) => (
                        <option key={u.id} value={u.id}>
                          {u.symbol}
                        </option>
                      ))}
                    </Select>
                  </Td>
                  <Td className="w-24">
                    <Input
                      value={line.unit_cost}
                      disabled={line.line_role === "OUT" || line.line_role === "TRANSFER"}
                      onChange={(e) => updateLine(line.key, { unit_cost: e.target.value })}
                    />
                  </Td>
                  <Td className="min-w-[130px]">
                    <Select
                      value={line.contra_ledger_id}
                      onChange={(e) =>
                        updateLine(line.key, { contra_ledger_id: e.target.value })
                      }
                    >
                      <option value="">Default Setting</option>
                      {ledgers.map((l) => (
                        <option key={l.id} value={l.id}>
                          {l.code} — {l.name}
                        </option>
                      ))}
                    </Select>
                  </Td>
                  <Td>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={lines.length === 1}
                      onClick={() =>
                        setLines((prev) => prev.filter((l) => l.key !== line.key))
                      }
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </Td>
                </tr>
              ))}
            </TableBody>
          </DataTable>

          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() =>
                setLines((prev) => [...prev, makeLine(defaultRoleForDocType(docType))])
              }
            >
              <Plus className="h-3.5 w-3.5" />
              Add Line
            </Button>

            <div className="flex gap-2">
              <Button
                type="button"
                variant="secondary"
                disabled={!canWrite || submitting}
                onClick={() => void handleCreateAndOptionallyPost(false)}
              >
                Save Draft
              </Button>
              <Button
                type="button"
                disabled={!canWrite || !canPost || submitting}
                onClick={() => void handleCreateAndOptionallyPost(true)}
              >
                <Send className="h-3.5 w-3.5" />
                {submitting ? "Posting..." : "Save & Post Stock Document"}
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Register */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Posted & Draft Inventory Documents</CardTitle>
        </CardHeader>
        <CardContent>
          <DataTable>
            <TableHead>
              <tr>
                <Th>Doc No</Th>
                <Th>Type</Th>
                <Th>Date</Th>
                <Th>Lines</Th>
                <Th className="text-right">In Value</Th>
                <Th className="text-right">Out Value</Th>
                <Th>Status</Th>
                <Th className="text-right">Actions</Th>
              </tr>
            </TableHead>
            <TableBody>
              {docs.length === 0 ? (
                <tr>
                  <Td colSpan={8} className="py-5 text-center text-[var(--lf-ink-muted)]">
                    No inventory documents yet.
                  </Td>
                </tr>
              ) : (
                docs.map((d) => (
                  <tr key={d.id}>
                    <Td className="font-mono-tabular font-medium">
                      {d.document_number ?? "DRAFT"}
                    </Td>
                    <Td>{d.document_type}</Td>
                    <Td className="font-mono-tabular">{d.document_date}</Td>
                    <Td className="text-xs text-[var(--lf-ink-muted)]">
                      {d.lines.map((l) => `${l.item_sku} (${Number(l.base_quantity)})`).join(", ")}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatDecimalDisplay(d.total_in_value, "INR")}
                    </Td>
                    <Td className="text-right font-mono-tabular">
                      {formatDecimalDisplay(d.total_out_value, "INR")}
                    </Td>
                    <Td>
                      <Badge
                        variant={
                          d.status === "POSTED"
                            ? "success"
                            : d.status === "REVERSED"
                              ? "danger"
                              : "warning"
                        }
                      >
                        {d.status}
                      </Badge>
                    </Td>
                    <Td className="text-right">
                      <div className="flex justify-end gap-1.5">
                        {d.voucher_id ? (
                          <Link href={`/vouchers/${d.voucher_id}`}>
                            <Button size="sm" variant="ghost">
                              GL Voucher
                            </Button>
                          </Link>
                        ) : null}
                        {d.status === "DRAFT" && canPost ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => void handlePostExisting(d.id)}
                          >
                            Post
                          </Button>
                        ) : null}
                        {d.status === "POSTED" && canAdjust ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => void handleReverseExisting(d.id)}
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                            Reverse
                          </Button>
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
    </div>
  );
}
