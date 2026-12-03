"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function RegisterPage() {
  const router = useRouter();
  const { context, setContext } = useSession();
  const [fullName, setFullName] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [organizationName, setOrganizationName] = React.useState("");
  const [password, setPassword] = React.useState("");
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
      const nextContext = await apiClient.register({
        full_name: fullName,
        email,
        organization_name: organizationName,
        password,
      });
      setContext(nextContext);
      router.push("/");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError("Failed to create account.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--lf-bg)] p-6">
      <div className="w-full max-w-md space-y-5">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--lf-accent)] text-sm font-bold text-[var(--lf-accent-ink)] shadow-sm">
            LF
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[var(--lf-ink)]">
              Provision LedgerForge Tenant
            </h1>
            <p className="text-xs text-[var(--lf-ink-muted)]">
              Creates your owner user and isolated SaaS organization atomically
            </p>
          </div>
        </div>

        <Card className="shadow-sm">
          <CardHeader>
            <CardTitle>Register organization &amp; owner</CardTitle>
            <CardDescription>
              Passwords require at least 10 characters and are hashed with Argon2id.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-3.5">
              {error ? <Alert variant="error">{error}</Alert> : null}

              <div className="space-y-1.5">
                <Label htmlFor="reg-name">Full name</Label>
                <Input
                  id="reg-name"
                  required
                  minLength={2}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Aarav Sharma"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="reg-org">Organization name</Label>
                <Input
                  id="reg-org"
                  required
                  minLength={2}
                  value={organizationName}
                  onChange={(e) => setOrganizationName(e.target.value)}
                  placeholder="Sharma Advisory LLP"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="reg-email">Work email</Label>
                <Input
                  id="reg-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="aarav@sharmaadvisory.in"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="reg-password">Password (min 10 characters)</Label>
                <Input
                  id="reg-password"
                  type="password"
                  required
                  minLength={10}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>

              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Provisioning tenant..." : "Create organization"}
              </Button>
            </form>

            <div className="mt-4 border-t border-[var(--lf-border)] pt-4 text-center text-xs text-[var(--lf-ink-muted)]">
              Already registered?{" "}
              <Link href="/login" className="font-medium text-[var(--lf-accent)] hover:underline">
                Sign in instead
              </Link>
            </div>
          </CardContent>
        </Card>
      </div>
    </main>
  );
}
