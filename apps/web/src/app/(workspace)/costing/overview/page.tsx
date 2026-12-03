"use client";

import * as React from "react";
import Link from "next/link";
import { CheckCircle2, GitBranch, Layers, Plus, RotateCcw } from "lucide-react";
import {
  formatDecimalDisplay,
  type AllocationBasis,
  type BudgetType,
  type CostAllocationBatch,
  type CostAllocationRule,
  type CostBudget,
  type CostCentre,
  type CostCentreProfile,
  type CostCentreType,
  type CostProjectStatus,
  type LedgerSummary,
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

export default function CostingOverviewPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const fyId = context?.active_financial_year?.id ?? "";
  const currency = context?.active_company?.base_currency ?? "INR";
  const canWrite = hasPermission("costing:write");
  const canApprove = hasPermission("costing:approve");

  const [centres, setCentres] = React.useState<CostCentre[]>([]);
  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [profiles, setProfiles] = React.useState<CostCentreProfile[]>([]);
  const [rules, setRules] = React.useState<CostAllocationRule[]>([]);
  const [batches, setBatches] = React.useState<CostAllocationBatch[]>([]);
  const [budgets, setBudgets] = React.useState<CostBudget[]>([]);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  // Profile state
  const [profCcId, setProfCcId] = React.useState("");
  const [profType, setProfType] = React.useState<CostCentreType>("PROJECT");
  const [profStatus, setProfStatus] = React.useState<CostProjectStatus>("ACTIVE");
  const [estRev, setEstRev] = React.useState("0.00");
  const [estCost, setEstCost] = React.useState("0.00");
  const [mgrName, setMgrName] = React.useState("");

  // Allocation Rule state
  const [ruleCode, setRuleCode] = React.useState("");
  const [ruleName, setRuleName] = React.useState("");
  const [ruleSrcLedger, setRuleSrcLedger] = React.useState("");
  const [ruleSrcCc, setRuleSrcCc] = React.useState("");
  const [ruleBasis, setRuleBasis] = React.useState<AllocationBasis>("PERCENTAGE");
  const [t1Cc, setT1Cc] = React.useState("");
  const [t1Weight, setT1Weight] = React.useState("60");
  const [t2Cc, setT2Cc] = React.useState("");
  const [t2Weight, setT2Weight] = React.useState("40");

  // Execute Allocation state
  const [execRuleId, setExecRuleId] = React.useState("");
  const [execFrom, setExecFrom] = React.useState(
    context?.active_financial_year?.start_date ?? "2026-04-01"
  );
  const [execTo, setExecTo] = React.useState(
    context?.active_financial_year?.end_date ?? "2027-03-31"
  );
  const [execDate, setExecDate] = React.useState(
    context?.active_financial_year?.start_date ?? "2026-04-01"
  );
  const [execPoolAmt, setExecPoolAmt] = React.useState("");

  // Budget state
  const [bgtCcId, setBgtCcId] = React.useState("");
  const [bgtCode, setBgtCode] = React.useState("");
  const [bgtName, setBgtName] = React.useState("");
  const [bgtLedgerId, setBgtLedgerId] = React.useState("");
  const [bgtType, setBgtType] = React.useState<BudgetType>("EXPENSE");
  const [bgtAmt, setBgtAmt] = React.useState("100000.00");

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [ccList, ledPage, profList, ruleList, batchList, bgtList] = await Promise.all([
        apiClient.listCostCentres(companyId),
        apiClient.listLedgers(companyId, { page_size: 200 }),
        apiClient.listCostCentreProfiles(companyId),
        apiClient.listCostAllocationRules(companyId),
        apiClient.listCostAllocationBatches(companyId),
        apiClient.listCostBudgets(companyId, fyId || undefined),
      ]);
      setCentres(ccList);
      setLedgers(ledPage.items);
      setProfiles(profList);
      setRules(ruleList);
      setBatches(batchList);
      setBudgets(bgtList);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load cost accounting data.");
    }
  }, [companyId, fyId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !profCcId) return;
    setError(null);
    setNotice(null);
    try {
      await apiClient.upsertCostCentreProfile(companyId, {
        cost_centre_id: profCcId,
        centre_type: profType,
        project_status: profStatus,
        estimated_revenue: estRev,
        estimated_cost: estCost,
        manager_name: mgrName.trim() || null,
      });
      setNotice("Cost centre profile updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save profile.");
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !t1Cc) return;
    setError(null);
    setNotice(null);
    const targets = [{ target_cost_centre_id: t1Cc, weight_or_percent: t1Weight }];
    if (t2Cc) {
      targets.push({ target_cost_centre_id: t2Cc, weight_or_percent: t2Weight });
    }
    try {
      await apiClient.createCostAllocationRule(companyId, {
        code: ruleCode,
        name: ruleName,
        source_cost_centre_id: ruleSrcCc || null,
        source_ledger_id: ruleSrcLedger || null,
        allocation_basis: ruleBasis,
        effective_from: execFrom,
        targets,
      });
      setRuleCode("");
      setRuleName("");
      setNotice("Allocation rule created.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create rule.");
    }
  };

  const handleRunAllocation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !execRuleId) return;
    setError(null);
    setNotice(null);
    try {
      const b = await apiClient.executeCostAllocation(companyId, {
        rule_id: execRuleId,
        financial_year_id: fyId || undefined,
        period_from: execFrom,
        period_to: execTo,
        posting_date: execDate,
        explicit_pool_amount: execPoolAmt.trim() || null,
        post_gl_reclassification: true,
      });
      setNotice(`Posted Cost Allocation ${b.batch_number} for ${b.total_pool_amount}.`);
      setExecPoolAmt("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to execute allocation.");
    }
  };

  const handleReverseAllocation = async (batchId: string) => {
    if (!companyId) return;
    setError(null);
    try {
      await apiClient.reverseCostAllocation(companyId, batchId, "Reversal from Cost Accounting workspace");
      setNotice("Allocation batch reversed along with GL reclassification voucher.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to reverse allocation.");
    }
  };

  const handleCreateBudget = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !bgtCcId || !bgtLedgerId) return;
    setError(null);
    setNotice(null);
    try {
      await apiClient.createCostBudget(companyId, {
        financial_year_id: fyId || undefined,
        cost_centre_id: bgtCcId,
        budget_code: bgtCode,
        name: bgtName,
        lines: [
          {
            ledger_id: bgtLedgerId,
            budget_type: bgtType,
            period_month: 0,
            budgeted_amount: bgtAmt,
          },
        ],
      });
      setBgtCode("");
      setBgtName("");
      setNotice("Cost budget created in DRAFT.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create budget.");
    }
  };

  const handleApproveBudget = async (budgetId: string) => {
    if (!companyId) return;
    setError(null);
    try {
      await apiClient.approveCostBudget(companyId, budgetId);
      setNotice("Budget approved for variance tracking.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to approve budget.");
    }
  };

  if (!context?.active_company) {
    return (
      <Alert variant="warning">
        Select an active company to manage Cost Accounting, Budgets &amp; Overhead Allocations.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-[var(--lf-ink)]">
            Cost Accounting, Budgets &amp; Allocations
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Department &amp; project profiles, GL overhead allocations, and versioned budgets.
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/masters/cost-centres">
            <Button variant="secondary" size="sm">
              Cost Centres &amp; Categories
            </Button>
          </Link>
          <Link href="/costing/analysis">
            <Button size="sm">Profitability &amp; Variance Reports</Button>
          </Link>
        </div>
      </div>

      {error ? <Alert variant="danger">{error}</Alert> : null}
      {notice ? <Alert variant="success">{notice}</Alert> : null}

      {/* Cost Centre Profiles */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Layers className="h-4 w-4 text-[var(--lf-accent)]" />
            Department, Project &amp; Job Costing Profiles
          </CardTitle>
          <CardDescription>
            Classify Cost Centres and configure estimated contract revenues &amp; cost budgets.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleSaveProfile} className="grid grid-cols-1 gap-3 md:grid-cols-6">
            <div className="md:col-span-2">
              <Label htmlFor="cp-cc">Cost Centre</Label>
              <Select id="cp-cc" required value={profCcId} onChange={(e) => setProfCcId(e.target.value)}>
                <option value="">-- Select Cost Centre --</option>
                {centres.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="cp-type">Centre Type</Label>
              <Select
                id="cp-type"
                value={profType}
                onChange={(e) => setProfType(e.target.value as CostCentreType)}
              >
                <option value="DEPARTMENT">Department</option>
                <option value="PROJECT">Project</option>
                <option value="JOB">Job / Work Order</option>
                <option value="PRODUCT_LINE">Product Line</option>
                <option value="BRANCH">Branch</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="cp-status">Lifecycle Status</Label>
              <Select
                id="cp-status"
                value={profStatus}
                onChange={(e) => setProfStatus(e.target.value as CostProjectStatus)}
              >
                <option value="PLANNED">Planned</option>
                <option value="ACTIVE">Active</option>
                <option value="ON_HOLD">On Hold</option>
                <option value="COMPLETED">Completed</option>
                <option value="CANCELLED">Cancelled</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="cp-rev">Est. Revenue</Label>
              <Input id="cp-rev" value={estRev} onChange={(e) => setEstRev(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="cp-cost">Est. Cost</Label>
              <Input id="cp-cost" value={estCost} onChange={(e) => setEstCost(e.target.value)} />
            </div>
            <div className="md:col-span-4">
              <Label htmlFor="cp-mgr">Project / Dept Manager</Label>
              <Input
                id="cp-mgr"
                placeholder="Manager name"
                value={mgrName}
                onChange={(e) => setMgrName(e.target.value)}
              />
            </div>
            <div className="flex items-end justify-end md:col-span-2">
              <Button type="submit" disabled={!canWrite}>
                Save Profile
              </Button>
            </div>
          </form>

          <DataTable>
            <TableHead>
              <tr>
                <Th>Code</Th>
                <Th>Name</Th>
                <Th>Category</Th>
                <Th>Type</Th>
                <Th>Status</Th>
                <Th className="text-right">Est. Revenue</Th>
                <Th className="text-right">Est. Cost</Th>
              </tr>
            </TableHead>
            <TableBody>
              {profiles.map((p) => (
                <tr key={p.cost_centre_id}>
                  <Td className="font-mono text-xs">{p.cost_centre_code}</Td>
                  <Td>{p.cost_centre_name}</Td>
                  <Td className="text-xs text-[var(--lf-ink-muted)]">{p.category_name}</Td>
                  <Td>
                    <Badge variant="muted">{p.centre_type}</Badge>
                  </Td>
                  <Td>
                    <Badge variant={p.project_status === "ACTIVE" ? "success" : "muted"}>
                      {p.project_status}
                    </Badge>
                  </Td>
                  <Td className="text-right font-mono">
                    {formatDecimalDisplay(p.estimated_revenue, currency)}
                  </Td>
                  <Td className="text-right font-mono">
                    {formatDecimalDisplay(p.estimated_cost, currency)}
                  </Td>
                </tr>
              ))}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>

      {/* Departmental & Project Budgets */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Departmental &amp; Project Budgets</CardTitle>
          <CardDescription>
            Create FY budgets in DRAFT and approve them to unlock live Budget Variance alerts.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleCreateBudget} className="grid grid-cols-1 gap-3 md:grid-cols-6">
            <div>
              <Label htmlFor="bg-code">Budget Code</Label>
              <Input
                id="bg-code"
                required
                placeholder="BGT-ENG-26"
                value={bgtCode}
                onChange={(e) => setBgtCode(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="bg-name">Budget Name</Label>
              <Input
                id="bg-name"
                required
                placeholder="Engineering Annual Ops"
                value={bgtName}
                onChange={(e) => setBgtName(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="bg-cc">Cost Centre</Label>
              <Select id="bg-cc" required value={bgtCcId} onChange={(e) => setBgtCcId(e.target.value)}>
                <option value="">-- Select --</option>
                {centres.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="bg-led">Ledger</Label>
              <Select id="bg-led" required value={bgtLedgerId} onChange={(e) => setBgtLedgerId(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="bg-type">Type</Label>
              <Select
                id="bg-type"
                value={bgtType}
                onChange={(e) => setBgtType(e.target.value as BudgetType)}
              >
                <option value="EXPENSE">Expense</option>
                <option value="REVENUE">Revenue</option>
                <option value="CAPITAL">Capital</option>
              </Select>
            </div>
            <div className="flex gap-2 items-end">
              <div className="flex-1">
                <Label htmlFor="bg-amt">Annual Amount</Label>
                <Input id="bg-amt" required value={bgtAmt} onChange={(e) => setBgtAmt(e.target.value)} />
              </div>
              <Button type="submit" disabled={!canWrite}>
                <Plus className="h-3.5 w-3.5" />
                Add
              </Button>
            </div>
          </form>

          <DataTable>
            <TableHead>
              <tr>
                <Th>Budget</Th>
                <Th>Cost Centre</Th>
                <Th>Status</Th>
                <Th className="text-right">Total Budget</Th>
                <Th className="text-right">Action</Th>
              </tr>
            </TableHead>
            <TableBody>
              {budgets.map((b) => (
                <tr key={b.id}>
                  <Td>
                    <div className="font-mono text-xs font-medium">{b.budget_code}</div>
                    <div className="text-xs text-[var(--lf-ink-muted)]">{b.name}</div>
                  </Td>
                  <Td>
                    {b.cost_centre_code} — {b.cost_centre_name}
                  </Td>
                  <Td>
                    <Badge variant={b.status === "APPROVED" ? "success" : "warning"}>{b.status}</Badge>
                  </Td>
                  <Td className="text-right font-mono">
                    {formatDecimalDisplay(b.total_budget_amount, currency)}
                  </Td>
                  <Td className="text-right">
                    {b.status === "DRAFT" && canApprove ? (
                      <Button size="sm" variant="secondary" onClick={() => void handleApproveBudget(b.id)}>
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Approve
                      </Button>
                    ) : null}
                  </Td>
                </tr>
              ))}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>

      {/* Overhead Cost Allocations */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <GitBranch className="h-4 w-4 text-[var(--lf-accent)]" />
            Cost Allocation Rules &amp; GL Reclassification Runs
          </CardTitle>
          <CardDescription>
            Split shared expense pools across operating Cost Centres and post balanced GL Journal vouchers.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <form onSubmit={handleCreateRule} className="grid grid-cols-1 gap-3 md:grid-cols-6">
            <div>
              <Label htmlFor="ar-code">Rule Code</Label>
              <Input
                id="ar-code"
                required
                placeholder="ALLOC-RENT"
                value={ruleCode}
                onChange={(e) => setRuleCode(e.target.value)}
              />
            </div>
            <div className="md:col-span-2">
              <Label htmlFor="ar-name">Rule Name</Label>
              <Input
                id="ar-name"
                required
                placeholder="Shared Rent Split 60/40"
                value={ruleName}
                onChange={(e) => setRuleName(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="ar-sled">Source Ledger</Label>
              <Select id="ar-sled" value={ruleSrcLedger} onChange={(e) => setRuleSrcLedger(e.target.value)}>
                <option value="">-- Optional --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ar-scc">Source Cost Centre</Label>
              <Select id="ar-scc" value={ruleSrcCc} onChange={(e) => setRuleSrcCc(e.target.value)}>
                <option value="">-- Unallocated Pool --</option>
                {centres.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ar-basis">Basis</Label>
              <Select
                id="ar-basis"
                value={ruleBasis}
                onChange={(e) => setRuleBasis(e.target.value as AllocationBasis)}
              >
                <option value="PERCENTAGE">Percentage (%)</option>
                <option value="FIXED_WEIGHT">Fixed Weight</option>
              </Select>
            </div>

            <div className="md:col-span-2">
              <Label htmlFor="ar-t1">Target 1 Cost Centre</Label>
              <Select id="ar-t1" required value={t1Cc} onChange={(e) => setT1Cc(e.target.value)}>
                <option value="">-- Select Target 1 --</option>
                {centres.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ar-w1">Target 1 % / Wt</Label>
              <Input id="ar-w1" required value={t1Weight} onChange={(e) => setT1Weight(e.target.value)} />
            </div>
            <div className="md:col-span-2">
              <Label htmlFor="ar-t2">Target 2 Cost Centre</Label>
              <Select id="ar-t2" value={t2Cc} onChange={(e) => setT2Cc(e.target.value)}>
                <option value="">-- Optional Target 2 --</option>
                {centres.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="flex gap-2 items-end">
              <div className="flex-1">
                <Label htmlFor="ar-w2">Target 2 % / Wt</Label>
                <Input id="ar-w2" value={t2Weight} onChange={(e) => setT2Weight(e.target.value)} />
              </div>
              <Button type="submit" variant="secondary" disabled={!canWrite}>
                Save Rule
              </Button>
            </div>
          </form>

          <form
            onSubmit={handleRunAllocation}
            className="grid grid-cols-1 gap-3 rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)] p-3 md:grid-cols-6"
          >
            <div className="md:col-span-2">
              <Label htmlFor="ex-rule">Execute Allocation Rule</Label>
              <Select id="ex-rule" required value={execRuleId} onChange={(e) => setExecRuleId(e.target.value)}>
                <option value="">-- Select Rule --</option>
                {rules.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.code} — {r.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ex-from">Period From</Label>
              <Input id="ex-from" type="date" value={execFrom} onChange={(e) => setExecFrom(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="ex-to">Period To</Label>
              <Input id="ex-to" type="date" value={execTo} onChange={(e) => setExecTo(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="ex-date">Posting Date</Label>
              <Input id="ex-date" type="date" value={execDate} onChange={(e) => setExecDate(e.target.value)} />
            </div>
            <div className="flex gap-2 items-end">
              <div className="flex-1">
                <Label htmlFor="ex-pool">Pool Override</Label>
                <Input
                  id="ex-pool"
                  placeholder="Auto GL pool"
                  value={execPoolAmt}
                  onChange={(e) => setExecPoolAmt(e.target.value)}
                />
              </div>
              <Button type="submit" disabled={!canApprove}>
                Post Run
              </Button>
            </div>
          </form>

          <DataTable>
            <TableHead>
              <tr>
                <Th>Batch #</Th>
                <Th>Rule</Th>
                <Th>Posting Date</Th>
                <Th className="text-right">Pool Allocated</Th>
                <Th>Status</Th>
                <Th className="text-right">Action</Th>
              </tr>
            </TableHead>
            <TableBody>
              {batches.map((b) => (
                <tr key={b.id}>
                  <Td className="font-mono text-xs font-medium">{b.batch_number}</Td>
                  <Td className="text-xs">{b.rule_code}</Td>
                  <Td className="text-xs">{b.posting_date}</Td>
                  <Td className="text-right font-mono">
                    {formatDecimalDisplay(b.total_pool_amount, currency)}
                  </Td>
                  <Td>
                    <Badge variant={b.status === "POSTED" ? "success" : "danger"}>{b.status}</Badge>
                  </Td>
                  <Td className="text-right">
                    {b.status === "POSTED" && canApprove ? (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => void handleReverseAllocation(b.id)}
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        Reverse
                      </Button>
                    ) : null}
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
