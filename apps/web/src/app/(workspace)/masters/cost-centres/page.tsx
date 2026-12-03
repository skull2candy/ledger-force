"use client";

import * as React from "react";
import Link from "next/link";
import { Network, Plus } from "lucide-react";
import type { CostCategory, CostCentre } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function CostCentresPage() {
  const { context, hasPermission } = useSession();
  const [categories, setCategories] = React.useState<CostCategory[]>([]);
  const [centres, setCentres] = React.useState<CostCentre[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [catModalOpen, setCatModalOpen] = React.useState(false);
  const [ccModalOpen, setCcModalOpen] = React.useState(false);
  const [submitting, setSubmitting] = React.useState(false);

  const [catCode, setCatCode] = React.useState("");
  const [catName, setCatName] = React.useState("");
  const [allocateRev, setAllocateRev] = React.useState(true);
  const [allocateNonRev, setAllocateNonRev] = React.useState(false);

  const [ccCategoryId, setCcCategoryId] = React.useState("");
  const [ccParentId, setCcParentId] = React.useState("");
  const [ccCode, setCcCode] = React.useState("");
  const [ccName, setCcName] = React.useState("");

  const company = context?.active_company ?? null;
  const canWrite = hasPermission("ledger:write");

  const loadData = React.useCallback(async () => {
    if (!company) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [cats, list] = await Promise.all([
        apiClient.listCostCategories(company.id),
        apiClient.listCostCentres(company.id),
      ]);
      setCategories(cats);
      setCentres(list);
      if (cats.length > 0 && !ccCategoryId) {
        setCcCategoryId(cats[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load cost centres.");
    } finally {
      setLoading(false);
    }
  }, [company, ccCategoryId]);

  React.useEffect(() => {
    void loadData();
  }, [loadData]);

  if (!context) return null;

  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!company) return;
    setError(null);
    setSubmitting(true);
    try {
      const created = await apiClient.createCostCategory(company.id, {
        code: catCode,
        name: catName,
        allocate_revenue: allocateRev,
        allocate_non_revenue: allocateNonRev,
      });
      setCatCode("");
      setCatName("");
      setCatModalOpen(false);
      setCcCategoryId(created.id);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create cost category.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCreateCostCentre = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!company) return;
    setError(null);
    setSubmitting(true);
    try {
      await apiClient.createCostCentre(company.id, {
        category_id: ccCategoryId,
        parent_id: ccParentId || null,
        code: ccCode,
        name: ccName,
      });
      setCcCode("");
      setCcName("");
      setCcParentId("");
      setCcModalOpen(false);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create cost centre.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleCentre = async (centre: CostCentre) => {
    if (!company) return;
    setError(null);
    try {
      await apiClient.updateCostCentre(company.id, centre.id, {
        is_active: !centre.is_active,
      });
      await loadData();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to update cost centre.");
    }
  };

  const parentCandidates = centres.filter(
    (c) => c.category_id === ccCategoryId && c.is_active
  );
  const centreMap = new Map(centres.map((c) => [c.id, c]));

  return (
    <div className="space-y-5">
      <PageHeader
        title="Cost Categories & Cost Centres"
        description="Track departmental, branch, and project cost allocations across eligible ledgers."
        actions={
          company && canWrite ? (
            <>
              <Button size="sm" variant="outline" onClick={() => setCatModalOpen(true)}>
                <Plus className="h-3.5 w-3.5" />
                New Category
              </Button>
              <Button
                size="sm"
                disabled={categories.length === 0}
                onClick={() => setCcModalOpen(true)}
              >
                <Plus className="h-4 w-4" />
                New Cost Centre
              </Button>
            </>
          ) : undefined
        }
      />

      {error ? <Alert variant="error">{error}</Alert> : null}

      {!company ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
            <Network className="h-8 w-8 text-[var(--lf-ink-subtle)]" />
            <p className="text-xs text-[var(--lf-ink-muted)]">
              Create or select an active company to configure cost categories and cost centres.
            </p>
            <Link href="/companies">
              <Button size="sm">Go to Companies</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card>
            <CardHeader>
              <CardTitle>Cost Categories ({categories.length})</CardTitle>
              <CardDescription>Primary allocation dimensions (e.g. Department, Project)</CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              {loading ? (
                <div className="px-5 py-6 text-xs text-[var(--lf-ink-muted)]">Loading...</div>
              ) : categories.length === 0 ? (
                <div className="px-5 py-6 text-xs text-[var(--lf-ink-muted)]">
                  No cost categories defined yet.
                </div>
              ) : (
                <DataTable>
                  <TableHead>
                    <tr>
                      <Th>Code</Th>
                      <Th>Name</Th>
                      <Th>Scope</Th>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {categories.map((cat) => (
                      <tr key={cat.id}>
                        <Td className="font-mono-tabular font-semibold">{cat.code}</Td>
                        <Td className="font-medium">{cat.name}</Td>
                        <Td className="text-[11px] text-[var(--lf-ink-muted)]">
                          {cat.allocate_revenue ? "Rev" : ""}
                          {cat.allocate_revenue && cat.allocate_non_revenue ? " + " : ""}
                          {cat.allocate_non_revenue ? "Non-Rev" : ""}
                        </Td>
                      </tr>
                    ))}
                  </TableBody>
                </DataTable>
              )}
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Cost Centres ({centres.length})</CardTitle>
              <CardDescription>
                Hierarchical cost centres assigned to revenue/expense vouchers
              </CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              {loading ? (
                <div className="px-5 py-6 text-xs text-[var(--lf-ink-muted)]">Loading...</div>
              ) : centres.length === 0 ? (
                <div className="px-5 py-6 text-xs text-[var(--lf-ink-muted)]">
                  Create a category first, then add cost centres under it.
                </div>
              ) : (
                <DataTable>
                  <TableHead>
                    <tr>
                      <Th>Code</Th>
                      <Th>Cost Centre</Th>
                      <Th>Category</Th>
                      <Th>Parent</Th>
                      <Th>Status</Th>
                      <Th className="text-right">Action</Th>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {centres.map((cc) => {
                      const parent = cc.parent_id ? centreMap.get(cc.parent_id) : null;
                      return (
                        <tr key={cc.id}>
                          <Td className="font-mono-tabular font-semibold">{cc.code}</Td>
                          <Td className="font-medium">{cc.name}</Td>
                          <Td>
                            <Badge variant="neutral">{cc.category_name}</Badge>
                          </Td>
                          <Td className="text-[var(--lf-ink-muted)]">
                            {parent ? `${parent.code} · ${parent.name}` : "Root"}
                          </Td>
                          <Td>
                            <Badge variant={cc.is_active ? "success" : "danger"}>
                              {cc.is_active ? "ACTIVE" : "INACTIVE"}
                            </Badge>
                          </Td>
                          <Td className="text-right">
                            {canWrite ? (
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => void handleToggleCentre(cc)}
                              >
                                {cc.is_active ? "Deactivate" : "Activate"}
                              </Button>
                            ) : null}
                          </Td>
                        </tr>
                      );
                    })}
                  </TableBody>
                </DataTable>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      <Dialog
        open={catModalOpen}
        onClose={() => setCatModalOpen(false)}
        title="Create Cost Category"
        description="Define a cost allocation dimension for this company."
      >
        <form onSubmit={handleCreateCategory} className="space-y-3.5">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1">
              <Label htmlFor="cat-code">Code *</Label>
              <Input
                id="cat-code"
                required
                pattern="^[A-Za-z0-9_-]+$"
                value={catCode}
                onChange={(e) => setCatCode(e.target.value.toUpperCase())}
                placeholder="DEPT"
                className="font-mono-tabular uppercase"
              />
            </div>
            <div className="space-y-1 sm:col-span-2">
              <Label htmlFor="cat-name">Category Name *</Label>
              <Input
                id="cat-name"
                required
                value={catName}
                onChange={(e) => setCatName(e.target.value)}
                placeholder="Departments"
              />
            </div>
          </div>

          <div className="space-y-2 text-xs">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={allocateRev}
                onChange={(e) => setAllocateRev(e.target.checked)}
              />
              Allocate revenue items (Income &amp; Expenses)
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={allocateNonRev}
                onChange={(e) => setAllocateNonRev(e.target.checked)}
              />
              Allocate non-revenue items (Assets &amp; Liabilities)
            </label>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setCatModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Creating..." : "Create Category"}
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={ccModalOpen}
        onClose={() => setCcModalOpen(false)}
        title="Create Cost Centre"
        description="Add a cost centre under an active cost category."
      >
        <form onSubmit={handleCreateCostCentre} className="space-y-3.5">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor="cc-cat">Category *</Label>
              <Select
                id="cc-cat"
                value={ccCategoryId}
                onChange={(e) => {
                  setCcCategoryId(e.target.value);
                  setCcParentId("");
                }}
              >
                {categories.map((cat) => (
                  <option key={cat.id} value={cat.id}>
                    {cat.code} — {cat.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="cc-parent">Parent Cost Centre</Label>
              <Select
                id="cc-parent"
                value={ccParentId}
                onChange={(e) => setCcParentId(e.target.value)}
              >
                <option value="">Root</option>
                {parentCandidates.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.code} — {p.name}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1">
              <Label htmlFor="cc-code">Code *</Label>
              <Input
                id="cc-code"
                required
                pattern="^[A-Za-z0-9_-]+$"
                value={ccCode}
                onChange={(e) => setCcCode(e.target.value.toUpperCase())}
                placeholder="OPS_BLR"
                className="font-mono-tabular uppercase"
              />
            </div>
            <div className="space-y-1 sm:col-span-2">
              <Label htmlFor="cc-name">Name *</Label>
              <Input
                id="cc-name"
                required
                value={ccName}
                onChange={(e) => setCcName(e.target.value)}
                placeholder="Bengaluru Operations"
              />
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setCcModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Creating..." : "Create Cost Centre"}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
