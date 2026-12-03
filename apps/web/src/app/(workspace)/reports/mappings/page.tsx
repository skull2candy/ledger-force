"use client";

import * as React from "react";
import Link from "next/link";
import { Plus, Settings2 } from "lucide-react";
import type {
  AccountGroup,
  BranchSummary,
  CashFlowActivity,
  ReportAccountMapping,
  ReportStatementSection,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PageHeader } from "@/components/shell/page-header";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

const SECTIONS: ReportStatementSection[] = [
  "EQUITY_SHARE_CAPITAL",
  "EQUITY_RESERVES",
  "NON_CURRENT_LIABILITY",
  "CURRENT_LIABILITY",
  "NON_CURRENT_ASSET",
  "CURRENT_ASSET",
  "REVENUE_OPERATIONS",
  "OTHER_INCOME",
  "COST_OF_GOODS_OR_DIRECT_EXPENSE",
  "OPERATING_INDIRECT_EXPENSE",
  "UNMAPPED",
];

const CF_ACTIVITIES: CashFlowActivity[] = [
  "OPERATING",
  "INVESTING",
  "FINANCING",
  "CASH_EQUIVALENT",
  "NON_CASH",
];

export default function ReportMappingsAndBranchesPage() {
  const { context, hasPermission } = useSession();
  const company = context?.active_company ?? null;
  const canWrite = hasPermission("ledger:write");
  const canManageCompany = hasPermission("company:manage");

  const [mappings, setMappings] = React.useState<ReportAccountMapping[]>([]);
  const [groups, setGroups] = React.useState<AccountGroup[]>([]);
  const [branches, setBranches] = React.useState<BranchSummary[]>([]);
  const [error, setError] = React.useState<string | null>(null);
  const [success, setSuccess] = React.useState<string | null>(null);

  const [targetGroupId, setTargetGroupId] = React.useState("");
  const [section, setSection] = React.useState<ReportStatementSection>("OPERATING_INDIRECT_EXPENSE");
  const [cfActivity, setCfActivity] = React.useState<CashFlowActivity>("OPERATING");
  const [isWc, setIsWc] = React.useState(false);

  const [branchCode, setBranchCode] = React.useState("");
  const [branchName, setBranchName] = React.useState("");
  const [isHo, setIsHo] = React.useState(false);

  const loadAll = React.useCallback(async () => {
    if (!company) return;
    try {
      const [m, g, b] = await Promise.all([
        apiClient.listReportMappings(company.id),
        apiClient.listAccountGroups(company.id),
        apiClient.listBranches(company.id),
      ]);
      setMappings(m);
      setGroups(g);
      setBranches(b);
      if (g.length > 0 && !targetGroupId) setTargetGroupId(g[0].id);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load configuration.");
    }
  }, [company, targetGroupId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  if (!context) return null;

  const handleSaveMapping = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!company || !targetGroupId) return;
    setError(null);
    setSuccess(null);
    try {
      await apiClient.upsertReportMapping(company.id, {
        account_group_id: targetGroupId,
        statement_section: section,
        cash_flow_activity: cfActivity,
        is_working_capital: isWc,
      });
      setSuccess("Report account mapping updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save mapping.");
    }
  };

  const handleCreateBranch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!company) return;
    setError(null);
    setSuccess(null);
    try {
      await apiClient.createBranch(company.id, {
        code: branchCode,
        name: branchName,
        is_head_office: isHo,
      });
      setBranchCode("");
      setBranchName("");
      setIsHo(false);
      setSuccess("Branch created.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create branch.");
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Configurable Report Mappings & Branches"
        description="Explicitly configure Schedule III statement sections, Cash Flow activities, Working Capital flags, and Branches."
      />

      {error ? <Alert variant="error">{error}</Alert> : null}
      {success ? <Alert variant="success">{success}</Alert> : null}

      {!company ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
            <Settings2 className="h-8 w-8 text-[var(--lf-ink-subtle)]" />
            <Link href="/companies">
              <Button size="sm">Select Company</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-5 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Statement &amp; Cash Flow Mappings ({mappings.length})</CardTitle>
              <CardDescription>
                Financial statements consume these explicit rules instead of assuming classifications.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {canWrite ? (
                <form
                  onSubmit={handleSaveMapping}
                  className="grid gap-2.5 rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/40 p-3 sm:grid-cols-4"
                >
                  <div>
                    <Label htmlFor="mp-grp">Account Group</Label>
                    <Select
                      id="mp-grp"
                      value={targetGroupId}
                      onChange={(e) => setTargetGroupId(e.target.value)}
                      className="mt-1 h-8 text-xs"
                    >
                      {groups.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.code} — {g.name}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <Label htmlFor="mp-sec">Statement Section</Label>
                    <Select
                      id="mp-sec"
                      value={section}
                      onChange={(e) => setSection(e.target.value as ReportStatementSection)}
                      className="mt-1 h-8 text-xs"
                    >
                      {SECTIONS.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <Label htmlFor="mp-cf">Cash Flow Activity</Label>
                    <Select
                      id="mp-cf"
                      value={cfActivity}
                      onChange={(e) => setCfActivity(e.target.value as CashFlowActivity)}
                      className="mt-1 h-8 text-xs"
                    >
                      {CF_ACTIVITIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div className="flex flex-col justify-end gap-1.5">
                    <label className="flex items-center gap-1.5 text-[11px]">
                      <input
                        type="checkbox"
                        checked={isWc}
                        onChange={(e) => setIsWc(e.target.checked)}
                      />
                      Working Capital
                    </label>
                    <Button type="submit" size="sm">
                      Save Mapping
                    </Button>
                  </div>
                </form>
              ) : null}

              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Target</Th>
                    <Th>Statement Section</Th>
                    <Th>Cash Flow</Th>
                    <Th>Working Capital</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {mappings.map((m) => (
                    <tr key={m.id}>
                      <Td className="font-medium">
                        {m.ledger_code
                          ? `${m.ledger_code} — ${m.ledger_name}`
                          : `${m.account_group_code} — ${m.account_group_name}`}
                      </Td>
                      <Td className="font-mono-tabular text-[11px]">{m.statement_section}</Td>
                      <Td>
                        <Badge variant="neutral">{m.cash_flow_activity}</Badge>
                      </Td>
                      <Td>{m.is_working_capital ? "Yes" : "No"}</Td>
                    </tr>
                  ))}
                </TableBody>
              </DataTable>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Company Branches ({branches.length})</CardTitle>
              <CardDescription>Segment vouchers &amp; reports by branch</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {canManageCompany ? (
                <form onSubmit={handleCreateBranch} className="space-y-2.5">
                  <div className="grid gap-2 sm:grid-cols-2">
                    <Input
                      required
                      value={branchCode}
                      onChange={(e) => setBranchCode(e.target.value.toUpperCase())}
                      placeholder="BLR_01"
                      className="h-8 font-mono-tabular text-xs uppercase"
                    />
                    <Input
                      required
                      value={branchName}
                      onChange={(e) => setBranchName(e.target.value)}
                      placeholder="Bengaluru Branch"
                      className="h-8 text-xs"
                    />
                  </div>
                  <div className="flex items-center justify-between">
                    <label className="flex items-center gap-1.5 text-xs">
                      <input
                        type="checkbox"
                        checked={isHo}
                        onChange={(e) => setIsHo(e.target.checked)}
                      />
                      Head Office
                    </label>
                    <Button type="submit" size="sm">
                      <Plus className="h-3.5 w-3.5" />
                      Add Branch
                    </Button>
                  </div>
                </form>
              ) : null}

              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Code</Th>
                    <Th>Branch</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {branches.map((b) => (
                    <tr key={b.id}>
                      <Td className="font-mono-tabular font-semibold">{b.code}</Td>
                      <Td>
                        {b.name} {b.is_head_office ? <Badge variant="success">HO</Badge> : null}
                      </Td>
                    </tr>
                  ))}
                </TableBody>
              </DataTable>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
