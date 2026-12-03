"use client";

import * as React from "react";
import Link from "next/link";
import { FolderTree, Plus, Sparkles } from "lucide-react";
import type { AccountClassification, AccountGroup } from "@ledgerforge/shared";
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

const CLASSIFICATIONS: AccountClassification[] = [
  "ASSET",
  "LIABILITY",
  "EQUITY",
  "INCOME",
  "EXPENSE",
];

export default function AccountGroupsPage() {
  const { context, hasPermission } = useSession();
  const [groups, setGroups] = React.useState<AccountGroup[]>([]);
  const [filterClass, setFilterClass] = React.useState<string>("");
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [createOpen, setCreateOpen] = React.useState(false);
  const [submitting, setSubmitting] = React.useState(false);

  const [code, setCode] = React.useState("");
  const [name, setName] = React.useState("");
  const [classification, setClassification] = React.useState<AccountClassification>("EXPENSE");
  const [parentId, setParentId] = React.useState<string>("");
  const [affectsGp, setAffectsGp] = React.useState(false);

  const company = context?.active_company ?? null;
  const canWrite = hasPermission("ledger:write");

  const loadGroups = React.useCallback(async () => {
    if (!company) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const rows = await apiClient.listAccountGroups(company.id, {
        classification: filterClass ? (filterClass as AccountClassification) : undefined,
      });
      setGroups(rows);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load account groups.");
    } finally {
      setLoading(false);
    }
  }, [company, filterClass]);

  React.useEffect(() => {
    void loadGroups();
  }, [loadGroups]);

  React.useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && e.key.toLowerCase() === "n" && canWrite && company) {
        e.preventDefault();
        setCreateOpen(true);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [canWrite, company]);

  if (!context) return null;

  const groupMap = new Map(groups.map((g) => [g.id, g]));
  const matchingParents = groups.filter((g) => g.classification === classification && g.is_active);

  const handleSeedDefaults = async () => {
    if (!company) return;
    setError(null);
    try {
      await apiClient.seedDefaultAccountGroups(company.id);
      await loadGroups();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to seed standard groups.");
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!company) return;
    setError(null);
    setSubmitting(true);
    try {
      await apiClient.createAccountGroup(company.id, {
        code,
        name,
        classification,
        parent_id: parentId || null,
        affects_gross_profit: affectsGp,
      });
      setCode("");
      setName("");
      setParentId("");
      setAffectsGp(false);
      setCreateOpen(false);
      await loadGroups();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create account group.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleActive = async (group: AccountGroup) => {
    if (!company) return;
    setError(null);
    try {
      await apiClient.updateAccountGroup(company.id, group.id, {
        is_active: !group.is_active,
      });
      await loadGroups();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to update account group.");
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Account Groups & Chart Hierarchy"
        description="Standard primary classifications and configurable subgroups with inherited Debit/Credit nature."
        actions={
          company && canWrite ? (
            <>
              <Button size="sm" variant="outline" onClick={() => void handleSeedDefaults()}>
                <Sparkles className="h-3.5 w-3.5" />
                Ensure Standard Groups
              </Button>
              <Button size="sm" onClick={() => setCreateOpen(true)}>
                <Plus className="h-4 w-4" />
                New Subgroup (Alt+N)
              </Button>
            </>
          ) : undefined
        }
      />

      {error ? <Alert variant="error">{error}</Alert> : null}

      {!company ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
            <FolderTree className="h-8 w-8 text-[var(--lf-ink-subtle)]" />
            <p className="text-xs text-[var(--lf-ink-muted)]">
              Create or select an active company to view and manage its Chart of Accounts groups.
            </p>
            <Link href="/companies">
              <Button size="sm">Go to Companies</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-3 space-y-0">
            <div>
              <CardTitle>
                Groups for {company.name} ({groups.length})
              </CardTitle>
              <CardDescription>
                Subgroups must match their parent group&apos;s primary accounting classification.
              </CardDescription>
            </div>
            <Select
              aria-label="Filter by classification"
              value={filterClass}
              onChange={(e) => setFilterClass(e.target.value)}
              className="h-8 w-44 text-xs"
            >
              <option value="">All Classifications</option>
              {CLASSIFICATIONS.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </Select>
          </CardHeader>
          <CardContent className="p-0">
            {loading ? (
              <div className="px-5 py-8 text-xs text-[var(--lf-ink-muted)]">
                Loading account groups...
              </div>
            ) : (
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Code</Th>
                    <Th>Group Name</Th>
                    <Th>Parent Group</Th>
                    <Th>Classification</Th>
                    <Th>Normal Balance</Th>
                    <Th>Gross Profit</Th>
                    <Th>Status</Th>
                    <Th className="text-right">Action</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {groups.map((group) => {
                    const parent = group.parent_id ? groupMap.get(group.parent_id) : null;
                    return (
                      <tr key={group.id} className="hover:bg-[var(--lf-surface-muted)]/50">
                        <Td className="font-mono-tabular font-semibold">{group.code}</Td>
                        <Td>
                          <div className="flex items-center gap-2">
                            <span className="font-medium text-[var(--lf-ink)]">
                              {group.name}
                            </span>
                            {group.is_system ? (
                              <Badge variant="neutral">Standard</Badge>
                            ) : null}
                          </div>
                        </Td>
                        <Td className="text-[var(--lf-ink-muted)]">
                          {parent ? `${parent.code} · ${parent.name}` : "Primary"}
                        </Td>
                        <Td>
                          <Badge variant="neutral">{group.classification}</Badge>
                        </Td>
                        <Td>
                          <Badge variant={group.nature === "DEBIT" ? "success" : "warning"}>
                            {group.nature}
                          </Badge>
                        </Td>
                        <Td className="text-[var(--lf-ink-muted)]">
                          {group.affects_gross_profit ? "Yes" : "No"}
                        </Td>
                        <Td>
                          <Badge variant={group.is_active ? "success" : "danger"}>
                            {group.is_active ? "ACTIVE" : "INACTIVE"}
                          </Badge>
                        </Td>
                        <Td className="text-right">
                          {canWrite && !group.is_system ? (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => void handleToggleActive(group)}
                            >
                              {group.is_active ? "Deactivate" : "Activate"}
                            </Button>
                          ) : (
                            <span className="text-[11px] text-[var(--lf-ink-subtle)]">
                              {group.is_system ? "Protected" : "Read-only"}
                            </span>
                          )}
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
        title="Create Account Group / Subgroup"
        description="Define a custom classification group or subgroup under an existing parent."
      >
        <form onSubmit={handleCreate} className="space-y-3.5">
          {error ? <Alert variant="error">{error}</Alert> : null}

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1">
              <Label htmlFor="grp-code">Code *</Label>
              <Input
                id="grp-code"
                required
                pattern="^[A-Za-z0-9_-]+$"
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
                placeholder="TRAVEL_EXP"
                className="font-mono-tabular uppercase"
              />
            </div>
            <div className="space-y-1 sm:col-span-2">
              <Label htmlFor="grp-name">Group Name *</Label>
              <Input
                id="grp-name"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Travel & Conveyance"
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor="grp-class">Classification *</Label>
              <Select
                id="grp-class"
                value={classification}
                onChange={(e) => {
                  setClassification(e.target.value as AccountClassification);
                  setParentId("");
                }}
              >
                {CLASSIFICATIONS.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="grp-parent">Parent Group</Label>
              <Select
                id="grp-parent"
                value={parentId}
                onChange={(e) => setParentId(e.target.value)}
              >
                <option value="">None (Primary Group)</option>
                {matchingParents.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.code} — {p.name}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          <label className="flex items-center gap-2 text-xs text-[var(--lf-ink)]">
            <input
              type="checkbox"
              checked={affectsGp}
              onChange={(e) => setAffectsGp(e.target.checked)}
              className="h-4 w-4 rounded border-[var(--lf-border-strong)]"
            />
            Affects Gross Profit / Trading Account
          </label>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Saving..." : "Create Group"}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
