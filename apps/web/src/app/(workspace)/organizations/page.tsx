"use client";

import * as React from "react";
import {
  Check,
  Download,
  Layers,
  MailPlus,
  Plus,
  ShieldCheck,
  Trash2,
  UserPlus,
} from "lucide-react";
import type {
  OrgRole,
  OrganizationInvitation,
  OrganizationSettings,
  RetentionCleanupResult,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient, type OrganizationMember } from "@/lib/api-client";
import { formatUtcTimestamp } from "@/lib/utils";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function OrganizationsPage() {
  const { context, refreshContext, switchOrganization, setContext, hasPermission } =
    useSession();
  const [members, setMembers] = React.useState<OrganizationMember[]>([]);
  const [invitations, setInvitations] = React.useState<OrganizationInvitation[]>([]);
  const [orgSettings, setOrgSettings] = React.useState<OrganizationSettings | null>(null);
  const [createOrgOpen, setCreateOrgOpen] = React.useState(false);
  const [orgName, setOrgName] = React.useState("");
  const [memberEmail, setMemberEmail] = React.useState("");
  const [memberRole, setMemberRole] = React.useState("org_member");
  const [inviteEmail, setInviteEmail] = React.useState("");
  const [inviteRole, setInviteRole] = React.useState<OrgRole>("org_member");
  const [createdToken, setCreatedToken] = React.useState<string | null>(null);
  const [requireMfaAdmins, setRequireMfaAdmins] = React.useState(false);
  const [requireMakerChecker, setRequireMakerChecker] = React.useState(false);
  const [makerCheckerThreshold, setMakerCheckerThreshold] = React.useState("0.00");
  const [retentionDays, setRetentionDays] = React.useState("2555");
  const [retentionResult, setRetentionResult] = React.useState<RetentionCleanupResult | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [memberError, setMemberError] = React.useState<string | null>(null);
  const [inviteError, setInviteError] = React.useState<string | null>(null);
  const [settingsMessage, setSettingsMessage] = React.useState<string | null>(null);
  const [settingsError, setSettingsError] = React.useState<string | null>(null);
  const [submitting, setSubmitting] = React.useState(false);
  const [savingSettings, setSavingSettings] = React.useState(false);

  const canManageMembers = hasPermission("org:members:manage");
  const canGovernOrg = hasPermission("org:governance");

  const loadOrganizationGovernance = React.useCallback(async () => {
    try {
      const [memberList, settingsPayload] = await Promise.all([
        apiClient.listOrganizationMembers(),
        apiClient.getOrganizationSettings(),
      ]);
      setMembers(memberList);
      setOrgSettings(settingsPayload);
      setRequireMfaAdmins(settingsPayload.require_mfa_for_admins);
      setRequireMakerChecker(settingsPayload.require_maker_checker_vouchers);
      setMakerCheckerThreshold(settingsPayload.maker_checker_threshold);
      setRetentionDays(String(settingsPayload.data_retention_days));
    } catch {
      setMembers([]);
    }

    if (canManageMembers) {
      try {
        const inviteList = await apiClient.listOrganizationInvitations();
        setInvitations(inviteList);
      } catch {
        setInvitations([]);
      }
    } else {
      setInvitations([]);
    }
  }, [canManageMembers]);

  React.useEffect(() => {
    if (context?.active_organization) {
      void loadOrganizationGovernance();
    }
  }, [context?.active_organization, loadOrganizationGovernance]);

  if (!context) return null;

  const handleCreateOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const next = await apiClient.createOrganization(orgName);
      setContext(next);
      setOrgName("");
      setCreateOrgOpen(false);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to create organization."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    setMemberError(null);
    try {
      await apiClient.addOrganizationMember({ email: memberEmail, role: memberRole });
      setMemberEmail("");
      await loadOrganizationGovernance();
      await refreshContext();
    } catch (err) {
      setMemberError(
        err instanceof ApiClientError ? err.message : "Failed to add member."
      );
    }
  };

  const handleRemoveMember = async (membershipId: string) => {
    setMemberError(null);
    try {
      await apiClient.removeOrganizationMember(membershipId);
      await loadOrganizationGovernance();
      await refreshContext();
    } catch (err) {
      setMemberError(
        err instanceof ApiClientError ? err.message : "Failed to deactivate member."
      );
    }
  };

  const handleCreateInvitation = async (e: React.FormEvent) => {
    e.preventDefault();
    setInviteError(null);
    setCreatedToken(null);
    try {
      const created = await apiClient.createOrganizationInvitation({
        email: inviteEmail,
        role: inviteRole,
        expires_in_hours: 72,
      });
      setInviteEmail("");
      if (created.invitation_token) {
        setCreatedToken(created.invitation_token);
      }
      await loadOrganizationGovernance();
    } catch (err) {
      setInviteError(
        err instanceof ApiClientError ? err.message : "Failed to issue invitation."
      );
    }
  };

  const handleRevokeInvitation = async (invitationId: string) => {
    setInviteError(null);
    try {
      await apiClient.revokeOrganizationInvitation(invitationId);
      await loadOrganizationGovernance();
    } catch (err) {
      setInviteError(
        err instanceof ApiClientError ? err.message : "Failed to revoke invitation."
      );
    }
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSettingsError(null);
    setSettingsMessage(null);
    setSavingSettings(true);
    try {
      const updated = await apiClient.updateOrganizationSettings({
        require_mfa_for_admins: requireMfaAdmins,
        require_maker_checker_vouchers: requireMakerChecker,
        maker_checker_threshold: makerCheckerThreshold || "0.00",
        data_retention_days: Number(retentionDays) || 2555,
      });
      setOrgSettings(updated);
      setSettingsMessage("Organization governance policies saved.");
    } catch (err) {
      setSettingsError(
        err instanceof ApiClientError ? err.message : "Failed to save settings."
      );
    } finally {
      setSavingSettings(false);
    }
  };

  const handleExportOrg = async () => {
    setSettingsError(null);
    try {
      const bundle = await apiClient.exportOrganizationData();
      const blob = new Blob([JSON.stringify(bundle, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${context.active_organization?.slug ?? "organization"}-export.json`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setSettingsError(
        err instanceof ApiClientError ? err.message : "Failed to export organization bundle."
      );
    }
  };

  const handleRetentionCleanup = async () => {
    setSettingsError(null);
    try {
      const result = await apiClient.runRetentionCleanup();
      setRetentionResult(result);
    } catch (err) {
      setSettingsError(
        err instanceof ApiClientError ? err.message : "Failed to run retention cleanup."
      );
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-[var(--lf-ink)]">
            Organizations &amp; RBAC
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Switch tenant workspaces or manage organization-level role assignments.
          </p>
        </div>
        <Button size="sm" onClick={() => setCreateOrgOpen(true)}>
          <Plus className="h-4 w-4" />
          New Organization
        </Button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Your Organizations</CardTitle>
            <CardDescription>
              Each organization enforces hard tenant isolation across all companies and ledgers.
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <DataTable>
              <TableHead>
                <tr>
                  <Th>Organization</Th>
                  <Th>Slug</Th>
                  <Th>Role</Th>
                  <Th className="text-right">Status</Th>
                </tr>
              </TableHead>
              <TableBody>
                {context.organizations.map((org) => {
                  const active = context.active_organization?.id === org.id;
                  return (
                    <tr key={org.id}>
                      <Td className="font-medium">
                        <span className="inline-flex items-center gap-2">
                          <Layers className="h-3.5 w-3.5 text-[var(--lf-ink-subtle)]" />
                          {org.name}
                        </span>
                      </Td>
                      <Td className="font-mono-tabular text-[var(--lf-ink-muted)]">
                        {org.slug}
                      </Td>
                      <Td>
                        <Badge variant="neutral">{org.role}</Badge>
                      </Td>
                      <Td className="text-right">
                        {active ? (
                          <Badge variant="success">
                            <Check className="h-3 w-3" />
                            Active
                          </Badge>
                        ) : (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void switchOrganization(org.id)}
                          >
                            Switch
                          </Button>
                        )}
                      </Td>
                    </tr>
                  );
                })}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>
              Members — {context.active_organization?.name ?? "Organization"}
            </CardTitle>
            <CardDescription>
              Grant least-privilege roles to existing registered users.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {canManageMembers ? (
              <form onSubmit={handleAddMember} className="space-y-2.5">
                {memberError ? <Alert variant="error">{memberError}</Alert> : null}
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Input
                    type="email"
                    required
                    value={memberEmail}
                    onChange={(e) => setMemberEmail(e.target.value)}
                    placeholder="user@company.in"
                    aria-label="Member email"
                  />
                  <Select
                    value={memberRole}
                    onChange={(e) => setMemberRole(e.target.value)}
                    aria-label="Member role"
                    className="sm:w-40"
                  >
                    <option value="org_member">org_member</option>
                    <option value="org_admin">org_admin</option>
                    {context.active_organization?.role === "org_owner" ? (
                      <option value="org_owner">org_owner</option>
                    ) : null}
                  </Select>
                  <Button type="submit" size="md" className="shrink-0">
                    <UserPlus className="h-3.5 w-3.5" />
                    Add
                  </Button>
                </div>
              </form>
            ) : null}

            <DataTable>
              <TableHead>
                <tr>
                  <Th>Name</Th>
                  <Th>Email</Th>
                  <Th>Role</Th>
                  <Th>Status</Th>
                  {canManageMembers ? <Th className="text-right">Action</Th> : null}
                </tr>
              </TableHead>
              <TableBody>
                {members.map((member) => (
                  <tr key={member.membership_id}>
                    <Td className="font-medium">{member.full_name}</Td>
                    <Td className="text-[var(--lf-ink-muted)]">{member.email}</Td>
                    <Td>
                      <Badge variant="neutral">{member.role}</Badge>
                    </Td>
                    <Td>
                      <Badge variant={member.is_active ? "success" : "neutral"}>
                        {member.is_active ? "Active" : "Inactive"}
                      </Badge>
                    </Td>
                    {canManageMembers ? (
                      <Td className="text-right">
                        {member.is_active && member.user_id !== context.user.id ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void handleRemoveMember(member.membership_id)}
                          >
                            <Trash2 className="h-3 w-3" />
                            Remove
                          </Button>
                        ) : (
                          "—"
                        )}
                      </Td>
                    ) : null}
                  </tr>
                ))}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {canManageMembers ? (
          <Card>
            <CardHeader>
              <CardTitle>Onboarding Invitations</CardTitle>
              <CardDescription>
                Issue single-use, SHA-256 token-hashed expiring invitations for team onboarding.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <form onSubmit={handleCreateInvitation} className="space-y-2.5">
                {inviteError ? <Alert variant="error">{inviteError}</Alert> : null}
                {createdToken ? (
                  <Alert variant="success">
                    Invitation created. Share this one-time token securely with the invitee:{" "}
                    <code className="font-mono-tabular break-all">{createdToken}</code>
                  </Alert>
                ) : null}
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Input
                    type="email"
                    required
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    placeholder="new.accountant@company.in"
                    aria-label="Invitee email"
                  />
                  <Select
                    value={inviteRole}
                    onChange={(e) => setInviteRole(e.target.value as OrgRole)}
                    aria-label="Invitee role"
                    className="sm:w-40"
                  >
                    <option value="org_member">org_member</option>
                    <option value="org_admin">org_admin</option>
                    {context.active_organization?.role === "org_owner" ? (
                      <option value="org_owner">org_owner</option>
                    ) : null}
                  </Select>
                  <Button type="submit" size="md" className="shrink-0">
                    <MailPlus className="h-3.5 w-3.5" />
                    Invite
                  </Button>
                </div>
              </form>

              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Email</Th>
                    <Th>Role</Th>
                    <Th>Status</Th>
                    <Th>Expires</Th>
                    <Th className="text-right">Action</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {invitations.length === 0 ? (
                    <tr>
                      <Td colSpan={5} className="text-center text-xs text-[var(--lf-ink-muted)]">
                        No invitations issued yet.
                      </Td>
                    </tr>
                  ) : (
                    invitations.map((inv) => (
                      <tr key={inv.id}>
                        <Td className="font-medium">{inv.email}</Td>
                        <Td>
                          <Badge variant="neutral">{inv.role}</Badge>
                        </Td>
                        <Td>
                          <Badge
                            variant={
                              inv.status === "ACCEPTED"
                                ? "success"
                                : inv.status === "PENDING"
                                  ? "warning"
                                  : "neutral"
                            }
                          >
                            {inv.status}
                          </Badge>
                        </Td>
                        <Td className="font-mono-tabular text-[11px] text-[var(--lf-ink-muted)]">
                          {formatUtcTimestamp(inv.expires_at)}
                        </Td>
                        <Td className="text-right">
                          {inv.status === "PENDING" ? (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => void handleRevokeInvitation(inv.id)}
                            >
                              Revoke
                            </Button>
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
        ) : null}

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[var(--lf-accent)]" />
              Security Governance, Quotas &amp; Retention
            </CardTitle>
            <CardDescription>
              Plan utilization, admin MFA enforcement, voucher maker-checker controls, and export.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {orgSettings ? (
              <div className="grid grid-cols-3 gap-2 rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/40 p-3 text-xs">
                <div>
                  <div className="text-[var(--lf-ink-muted)]">Plan / Status</div>
                  <div className="font-semibold uppercase">
                    {orgSettings.plan_tier} ({orgSettings.subscription_status})
                  </div>
                </div>
                <div>
                  <div className="text-[var(--lf-ink-muted)]">Companies Quota</div>
                  <div className="font-mono-tabular font-semibold">
                    {orgSettings.active_companies_count} / {orgSettings.max_companies}
                  </div>
                </div>
                <div>
                  <div className="text-[var(--lf-ink-muted)]">Users Quota</div>
                  <div className="font-mono-tabular font-semibold">
                    {orgSettings.active_users_count} / {orgSettings.max_users}
                  </div>
                </div>
              </div>
            ) : null}

            {settingsError ? <Alert variant="error">{settingsError}</Alert> : null}
            {settingsMessage ? <Alert variant="success">{settingsMessage}</Alert> : null}
            {retentionResult ? (
              <Alert variant="info">
                Retention executed ({retentionResult.retention_days} days policy): purged{" "}
                {retentionResult.expired_sessions_purged} expired sessions and marked{" "}
                {retentionResult.expired_invitations_marked} expired invitations. Accounting &amp;
                audit logs preserved.
              </Alert>
            ) : null}

            <form onSubmit={handleSaveSettings} className="space-y-3">
              <label className="flex items-center gap-2 text-xs text-[var(--lf-ink)]">
                <input
                  type="checkbox"
                  checked={requireMfaAdmins}
                  disabled={!canGovernOrg}
                  onChange={(e) => setRequireMfaAdmins(e.target.checked)}
                  className="h-4 w-4 rounded border-[var(--lf-border-strong)]"
                />
                Require TOTP MFA for organization &amp; company administrators
              </label>

              <label className="flex items-center gap-2 text-xs text-[var(--lf-ink)]">
                <input
                  type="checkbox"
                  checked={requireMakerChecker}
                  disabled={!canGovernOrg}
                  onChange={(e) => setRequireMakerChecker(e.target.checked)}
                  className="h-4 w-4 rounded border-[var(--lf-border-strong)]"
                />
                Enforce Maker-Checker approval on posted vouchers
              </label>

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label htmlFor="mc-threshold">Maker-Checker Threshold</Label>
                  <Input
                    id="mc-threshold"
                    value={makerCheckerThreshold}
                    disabled={!canGovernOrg}
                    onChange={(e) => setMakerCheckerThreshold(e.target.value)}
                    className="font-mono-tabular"
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="retention-days">Retention Policy (Days)</Label>
                  <Input
                    id="retention-days"
                    type="number"
                    min={365}
                    max={36500}
                    value={retentionDays}
                    disabled={!canGovernOrg}
                    onChange={(e) => setRetentionDays(e.target.value)}
                    className="font-mono-tabular"
                  />
                </div>
              </div>

              {canGovernOrg ? (
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Button type="submit" size="sm" disabled={savingSettings}>
                    {savingSettings ? "Saving..." : "Save Governance Policy"}
                  </Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => void handleExportOrg()}>
                    <Download className="h-3.5 w-3.5" />
                    Export Tenant Bundle
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    onClick={() => void handleRetentionCleanup()}
                  >
                    Run Retention Hygiene
                  </Button>
                </div>
              ) : null}
            </form>
          </CardContent>
        </Card>
      </div>

      <Dialog
        open={createOrgOpen}
        onClose={() => setCreateOrgOpen(false)}
        title="Create New Organization"
        description="Creates an isolated SaaS tenant and switches your active workspace to it."
      >
        <form onSubmit={handleCreateOrg} className="space-y-3.5">
          {error ? <Alert variant="error">{error}</Alert> : null}
          <div className="space-y-1">
            <Label htmlFor="new-org-name">Organization Name *</Label>
            <Input
              id="new-org-name"
              required
              minLength={2}
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              placeholder="Vikram Textiles Group"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setCreateOrgOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Creating..." : "Create Organization"}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
