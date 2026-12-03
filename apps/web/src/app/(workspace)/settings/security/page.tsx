"use client";

import * as React from "react";
import { KeyRound, ShieldCheck, Trash2 } from "lucide-react";
import type { UserSessionInfo } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { formatUtcTimestamp } from "@/lib/utils";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function SecuritySettingsPage() {
  const { context, refreshContext } = useSession();
  const [sessions, setSessions] = React.useState<UserSessionInfo[]>([]);
  const [mfaSecret, setMfaSecret] = React.useState<string | null>(null);
  const [mfaUri, setMfaUri] = React.useState<string | null>(null);
  const [totpCode, setTotpCode] = React.useState("");
  const [statusMessage, setStatusMessage] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  const loadSessions = React.useCallback(async () => {
    try {
      const list = await apiClient.listSessions();
      setSessions(list);
    } catch {
      setSessions([]);
    }
  }, []);

  React.useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  if (!context) return null;

  const handleStartMfa = async () => {
    setError(null);
    setStatusMessage(null);
    try {
      const res = await apiClient.setupMfa();
      setMfaSecret(res.secret);
      setMfaUri(res.provisioning_uri);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to initialize MFA.");
    }
  };

  const handleVerifyMfa = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiClient.verifyMfa(totpCode);
      setStatusMessage("TOTP multi-factor authentication is now active.");
      setMfaSecret(null);
      setMfaUri(null);
      setTotpCode("");
      await refreshContext();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Invalid TOTP code.");
    }
  };

  const handleRevokeSession = async (sessionId: string) => {
    setError(null);
    try {
      await apiClient.revokeSession(sessionId);
      await loadSessions();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to revoke session.");
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-[var(--lf-ink)]">
          Security, Sessions &amp; MFA
        </h1>
        <p className="text-xs text-[var(--lf-ink-muted)]">
          Manage server-side authenticated sessions and TOTP multi-factor protection.
        </p>
      </div>

      {error ? <Alert variant="error">{error}</Alert> : null}
      {statusMessage ? <Alert variant="success">{statusMessage}</Alert> : null}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[var(--lf-accent)]" />
              Multi-Factor Auth (TOTP)
            </CardTitle>
            <CardDescription>
              Protect accounting postings with an authenticator app.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-[var(--lf-ink-muted)]">Current Status</span>
              <Badge variant={context.user.mfa_enabled ? "success" : "warning"}>
                {context.user.mfa_enabled ? "ENABLED" : "NOT ENABLED"}
              </Badge>
            </div>

            {!mfaSecret ? (
              <Button size="sm" variant="outline" onClick={() => void handleStartMfa()}>
                <KeyRound className="h-3.5 w-3.5" />
                {context.user.mfa_enabled ? "Rotate TOTP Secret" : "Configure TOTP MFA"}
              </Button>
            ) : (
              <form onSubmit={handleVerifyMfa} className="space-y-3">
                <div className="rounded border border-[var(--lf-border)] bg-[var(--lf-surface-muted)] p-2.5">
                  <div className="text-[11px] font-medium text-[var(--lf-ink-muted)]">
                    Manual Entry Secret
                  </div>
                  <div className="mt-1 break-all font-mono-tabular text-xs font-semibold text-[var(--lf-ink)]">
                    {mfaSecret}
                  </div>
                  {mfaUri ? (
                    <div className="mt-1.5 break-all text-[10px] text-[var(--lf-ink-subtle)]">
                      {mfaUri}
                    </div>
                  ) : null}
                </div>

                <div className="space-y-1">
                  <Label htmlFor="mfa-code">6-digit authenticator code</Label>
                  <Input
                    id="mfa-code"
                    inputMode="numeric"
                    required
                    value={totpCode}
                    onChange={(e) => setTotpCode(e.target.value)}
                    placeholder="123456"
                    className="font-mono-tabular"
                  />
                </div>
                <Button type="submit" size="sm">
                  Verify &amp; Activate MFA
                </Button>
              </form>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Active Sessions ({sessions.length})</CardTitle>
            <CardDescription>
              Revoke unrecognized sessions immediately; tokens are stored hashed server-side.
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <DataTable>
              <TableHead>
                <tr>
                  <Th>Session</Th>
                  <Th>IP Address</Th>
                  <Th>Last Active</Th>
                  <Th className="text-right">Action</Th>
                </tr>
              </TableHead>
              <TableBody>
                {sessions.map((item) => (
                  <tr key={item.id}>
                    <Td>
                      <div className="flex items-center gap-2">
                        <span className="max-w-xs truncate text-xs text-[var(--lf-ink)]">
                          {item.user_agent ?? "Browser / API client"}
                        </span>
                        {item.is_current ? <Badge variant="success">Current</Badge> : null}
                      </div>
                    </Td>
                    <Td className="font-mono-tabular text-[11px] text-[var(--lf-ink-muted)]">
                      {item.ip_address ?? "—"}
                    </Td>
                    <Td className="font-mono-tabular text-[11px] text-[var(--lf-ink-muted)]">
                      {formatUtcTimestamp(item.last_seen_at)}
                    </Td>
                    <Td className="text-right">
                      {!item.is_current ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void handleRevokeSession(item.id)}
                        >
                          <Trash2 className="h-3.5 w-3.5 text-[var(--lf-danger)]" />
                          Revoke
                        </Button>
                      ) : (
                        <span className="text-[11px] text-[var(--lf-ink-subtle)]">Active</span>
                      )}
                    </Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
