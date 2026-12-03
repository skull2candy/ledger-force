"use client";

import * as React from "react";
import { ShieldAlert, ShieldCheck } from "lucide-react";
import type { AuditChainVerificationReport, AuditLogEntry } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { formatUtcTimestamp } from "@/lib/utils";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function AuditLogsPage() {
  const { context, hasPermission } = useSession();
  const [scopeCompanyOnly, setScopeCompanyOnly] = React.useState(false);
  const [entityTypeFilter, setEntityTypeFilter] = React.useState("");
  const [actionFilter, setActionFilter] = React.useState("");
  const [logs, setLogs] = React.useState<AuditLogEntry[]>([]);
  const [integrityReport, setIntegrityReport] =
    React.useState<AuditChainVerificationReport | null>(null);
  const [verifying, setVerifying] = React.useState(false);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const canReadAudit = hasPermission("audit:read");

  React.useEffect(() => {
    if (!context || !canReadAudit) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    apiClient
      .listAuditLogs({
        company_id: scopeCompanyOnly ? context.active_company?.id : undefined,
        entity_type: entityTypeFilter.trim() || undefined,
        action: actionFilter.trim() || undefined,
        limit: 100,
      })
      .then((rows) => {
        if (active) setLogs(rows);
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof ApiClientError ? err.message : "Failed to load audit logs."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [context, canReadAudit, scopeCompanyOnly, entityTypeFilter, actionFilter]);

  const handleVerifyIntegrity = async () => {
    setVerifying(true);
    setError(null);
    try {
      const report = await apiClient.verifyAuditChainIntegrity();
      setIntegrityReport(report);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Integrity verification failed."
      );
    } finally {
      setVerifying(false);
    }
  };

  if (!context) return null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-[var(--lf-ink)]">
            Audit Trail &amp; Integrity Chain
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Append-only SHA-256 hash-chained log of security, tenant, voucher, and fiscal period actions.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {canReadAudit ? (
            <Button
              size="sm"
              variant="secondary"
              disabled={verifying}
              onClick={() => void handleVerifyIntegrity()}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              {verifying ? "Verifying..." : "Verify Hash Chain"}
            </Button>
          ) : null}
          {context.active_company ? (
            <>
              <Button
                size="sm"
                variant={!scopeCompanyOnly ? "primary" : "outline"}
                onClick={() => setScopeCompanyOnly(false)}
              >
                Organization Scope
              </Button>
              <Button
                size="sm"
                variant={scopeCompanyOnly ? "primary" : "outline"}
                onClick={() => setScopeCompanyOnly(true)}
              >
                {context.active_company.code} Only
              </Button>
            </>
          ) : null}
        </div>
      </div>

      {integrityReport ? (
        <Alert variant={integrityReport.valid ? "success" : "error"}>
          <div className="flex flex-wrap items-center gap-2">
            {integrityReport.valid ? (
              <ShieldCheck className="h-4 w-4 shrink-0" />
            ) : (
              <ShieldAlert className="h-4 w-4 shrink-0" />
            )}
            <span>
              {integrityReport.valid
                ? `Hash chain verified: ${integrityReport.verified_events} / ${integrityReport.total_events} events intact (latest seq #${integrityReport.latest_sequence_no}, digest ${integrityReport.latest_event_hash?.slice(0, 12) ?? "—"}...).`
                : `Integrity failure at sequence #${integrityReport.first_broken_sequence_no}: ${integrityReport.failure_reason}`}
            </span>
          </div>
        </Alert>
      ) : null}

      {canReadAudit ? (
        <div className="flex flex-wrap gap-2">
          <Input
            value={entityTypeFilter}
            onChange={(e) => setEntityTypeFilter(e.target.value)}
            placeholder="Filter entity type (e.g. voucher, user)..."
            aria-label="Filter entity type"
            className="max-w-xs"
          />
          <Input
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            placeholder="Filter action (e.g. auth.login, voucher.posted)..."
            aria-label="Filter action"
            className="max-w-xs"
          />
        </div>
      ) : null}

      {!canReadAudit ? (
        <Alert variant="error">
          Your current role does not include the <code>audit:read</code> permission.
        </Alert>
      ) : error ? (
        <Alert variant="error">{error}</Alert>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Recorded Events ({logs.length})</CardTitle>
            <CardDescription>
              Every record is scoped strictly to {context.active_organization?.name}.
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {loading ? (
              <div className="px-5 py-8 text-xs text-[var(--lf-ink-muted)]">
                Loading audit events...
              </div>
            ) : logs.length === 0 ? (
              <div className="px-5 py-8 text-xs text-[var(--lf-ink-muted)]">
                No audit events matched the selected scope.
              </div>
            ) : (
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Seq</Th>
                    <Th>Time (Local)</Th>
                    <Th>Action</Th>
                    <Th>Actor</Th>
                    <Th>Entity</Th>
                    <Th>Event Hash</Th>
                    <Th>Metadata</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {logs.map((entry) => (
                    <tr key={entry.id} className="hover:bg-[var(--lf-surface-muted)]/50">
                      <Td className="font-mono-tabular text-[11px] text-[var(--lf-ink-muted)]">
                        #{entry.sequence_no ?? "—"}
                      </Td>
                      <Td className="font-mono-tabular text-[11px] whitespace-nowrap text-[var(--lf-ink-muted)]">
                        {formatUtcTimestamp(entry.created_at)}
                      </Td>
                      <Td>
                        <Badge variant="neutral" className="font-mono-tabular">
                          {entry.action}
                        </Badge>
                      </Td>
                      <Td>{entry.actor_email ?? "system"}</Td>
                      <Td className="font-mono-tabular text-[11px]">
                        {entry.entity_type}
                        {entry.entity_id ? ` · ${entry.entity_id.slice(0, 8)}` : ""}
                      </Td>
                      <Td className="font-mono-tabular text-[11px] text-[var(--lf-ink-muted)]">
                        {entry.event_hash ? `${entry.event_hash.slice(0, 12)}...` : "—"}
                      </Td>
                      <Td className="max-w-xs truncate font-mono-tabular text-[11px] text-[var(--lf-ink-muted)]">
                        {JSON.stringify(entry.metadata)}
                      </Td>
                    </tr>
                  ))}
                </TableBody>
              </DataTable>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
