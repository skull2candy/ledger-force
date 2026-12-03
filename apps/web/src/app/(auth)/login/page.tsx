"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function LoginPage() {
  const router = useRouter();
  const { context, setContext } = useSession();
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [totpCode, setTotpCode] = React.useState("");
  const [requireMfa, setRequireMfa] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [submitting, setSubmitting] = React.useState(false);

  React.useEffect(() => {
    if (context) {
      router.replace("/");
    }
  }, [context, router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const nextContext = await apiClient.login({
        email,
        password,
        totp_code: totpCode.trim() ? totpCode.trim() : undefined,
      });
      setContext(nextContext);
      router.push("/");
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.code === "MFA_REQUIRED") {
          setRequireMfa(true);
        }
        setError(err.message);
      } else {
        setError("Unexpected error while signing in.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="grid min-h-screen bg-[var(--lf-bg)] lg:grid-cols-2">
      <section className="hidden flex-col justify-between border-r border-[var(--lf-border)] bg-[var(--lf-surface)] p-10 lg:flex">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--lf-accent)] text-sm font-bold text-[var(--lf-accent-ink)] shadow-sm">
            LF
          </div>
          <div>
            <div className="text-base font-semibold tracking-tight text-[var(--lf-ink)]">
              LedgerForge Financial Cloud
            </div>
            <div className="text-xs text-[var(--lf-ink-subtle)]">
              Enterprise Accounting, GST, TDS &amp; Cost Intelligence
            </div>
          </div>
        </div>

        <div className="max-w-md space-y-6">
          <h2 className="text-2xl font-semibold tracking-tight text-[var(--lf-ink)]">
            Built for Chartered Accountants, CFOs, and Multi-Entity Finance Teams.
          </h2>
          <div className="space-y-3 text-xs text-[var(--lf-ink-muted)]">
            <div className="rounded-xl border border-[var(--lf-border)] bg-[var(--lf-bg)] p-3.5">
              <div className="font-semibold text-[var(--lf-ink)]">Strict Double-Entry General Ledger</div>
              <div className="mt-1">Voucher maker-checker approvals, immutable event history, and Schedule III statements.</div>
            </div>
            <div className="rounded-xl border border-[var(--lf-border)] bg-[var(--lf-bg)] p-3.5">
              <div className="font-semibold text-[var(--lf-ink)]">Indian GST, TDS &amp; Treasury BRS</div>
              <div className="mt-1">GSTR-1/3B/2B, Section 194C/194J withholding, and deterministic bank statement matching.</div>
            </div>
          </div>
        </div>

        <div className="text-xs text-[var(--lf-ink-subtle)]">
          Multi-tenant PostgreSQL &amp; Redis architecture · Session cookie CSRF protection
        </div>
      </section>

      <div className="flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-md space-y-5">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--lf-accent)] text-sm font-bold text-[var(--lf-accent-ink)] lg:hidden">
              LF
            </div>
            <div>
              <h1 className="text-xl font-semibold tracking-tight text-[var(--lf-ink)]">
                LedgerForge ERP
              </h1>
              <p className="text-xs text-[var(--lf-ink-muted)]">
                Multi-tenant double-entry accounting &amp; statutory workspace
              </p>
            </div>
          </div>

          <Card className="shadow-sm">
            <CardHeader>
              <CardTitle>Sign in to your workspace</CardTitle>
              <CardDescription>
                Session cookies are HttpOnly and protected with per-session CSRF tokens.
              </CardDescription>
            </CardHeader>
            <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              {error ? <Alert variant="error">{error}</Alert> : null}

              <div className="space-y-1.5">
                <Label htmlFor="login-email">Work email</Label>
                <Input
                  id="login-email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="accountant@company.in"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="login-password">Password</Label>
                <Input
                  id="login-password"
                  type="password"
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>

              {requireMfa ? (
                <div className="space-y-1.5">
                  <Label htmlFor="login-totp">Authenticator 6-digit code</Label>
                  <Input
                    id="login-totp"
                    inputMode="numeric"
                    maxLength={8}
                    required
                    value={totpCode}
                    onChange={(e) => setTotpCode(e.target.value)}
                    placeholder="123456"
                    className="font-mono-tabular"
                  />
                </div>
              ) : null}

              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Signing in..." : "Sign in"}
              </Button>
            </form>

            <div className="mt-4 flex items-center justify-between border-t border-[var(--lf-border)] pt-4 text-xs text-[var(--lf-ink-muted)]">
              <span className="inline-flex items-center gap-1">
                <ShieldCheck className="h-3.5 w-3.5 text-[var(--lf-accent)]" />
                MFA &amp; RBAC enabled
              </span>
              <Link href="/register" className="font-medium text-[var(--lf-accent)] hover:underline">
                Create organization account
              </Link>
            </div>
          </CardContent>
        </Card>
      </div>
      </div>
    </main>
  );
}
