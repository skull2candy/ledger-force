"use client";

import * as React from "react";
import { Building2, Check, Plus } from "lucide-react";
import {
  DEFAULT_CURRENCY,
  DEFAULT_INDIAN_TIMEZONE,
  SUPPORTED_CURRENCIES,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function CompaniesPage() {
  const { context, refreshContext, switchCompany, hasPermission } = useSession();
  const [createOpen, setCreateOpen] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [submitting, setSubmitting] = React.useState(false);

  const [name, setName] = React.useState("");
  const [code, setCode] = React.useState("");
  const [legalName, setLegalName] = React.useState("");
  const [countryCode, setCountryCode] = React.useState("IN");
  const [baseCurrency, setBaseCurrency] = React.useState(DEFAULT_CURRENCY);
  const [timezone, setTimezone] = React.useState(DEFAULT_INDIAN_TIMEZONE);
  const [accountingMethod, setAccountingMethod] = React.useState<"ACCRUAL" | "CASH">("ACCRUAL");
  const [booksFrom, setBooksFrom] = React.useState("2026-04-01");
  const [taxId, setTaxId] = React.useState("");
  const [pan, setPan] = React.useState("");
  const [stateCode, setStateCode] = React.useState("");

  if (!context) return null;

  const canCreate = hasPermission("company:create");

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await apiClient.createCompany({
        name,
        code,
        legal_name: legalName.trim() || undefined,
        country_code: countryCode,
        base_currency: baseCurrency,
        timezone,
        accounting_method: accountingMethod,
        books_beginning_from: booksFrom,
        tax_registration_id: taxId.trim() || undefined,
        pan: pan.trim() || undefined,
        state_code: stateCode.trim() || undefined,
      });
      await refreshContext();
      setCreateOpen(false);
      setName("");
      setCode("");
      setLegalName("");
      setTaxId("");
      setPan("");
      setStateCode("");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to create company."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-[var(--lf-ink)]">
            Companies
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Each company maintains isolated books, base currency, timezone, and financial periods inside{" "}
            <span className="font-medium text-[var(--lf-ink)]">
              {context.active_organization?.name}
            </span>
            .
          </p>
        </div>
        {canCreate ? (
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" />
            New Company
          </Button>
        ) : null}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Company Directory</CardTitle>
          <CardDescription>
            Select any authorized company to switch your active accounting workspace.
          </CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          {context.companies.length === 0 ? (
            <div className="flex flex-col items-center justify-center gap-3 px-6 py-10 text-center">
              <Building2 className="h-8 w-8 text-[var(--lf-ink-subtle)]" />
              <div>
                <p className="text-sm font-medium text-[var(--lf-ink)]">
                  No companies configured yet
                </p>
                <p className="mt-0.5 text-xs text-[var(--lf-ink-muted)]">
                  Create your first accounting entity to begin configuring financial years and ledgers.
                </p>
              </div>
              {canCreate ? (
                <Button size="sm" onClick={() => setCreateOpen(true)}>
                  <Plus className="h-4 w-4" />
                  Create First Company
                </Button>
              ) : null}
            </div>
          ) : (
            <DataTable>
              <TableHead>
                <tr>
                  <Th>Code</Th>
                  <Th>Company Name</Th>
                  <Th>Currency</Th>
                  <Th>Books From</Th>
                  <Th>Tax Reg / GSTIN</Th>
                  <Th>Role</Th>
                  <Th className="text-right">Action</Th>
                </tr>
              </TableHead>
              <TableBody>
                {context.companies.map((company) => {
                  const isActive = context.active_company?.id === company.id;
                  return (
                    <tr
                      key={company.id}
                      className={
                        isActive
                          ? "bg-[var(--lf-accent-soft)]/40"
                          : "hover:bg-[var(--lf-surface-muted)]/50"
                      }
                    >
                      <Td className="font-mono-tabular font-semibold">{company.code}</Td>
                      <Td>
                        <div className="font-medium text-[var(--lf-ink)]">
                          {company.name}
                        </div>
                        {company.legal_name ? (
                          <div className="text-[11px] text-[var(--lf-ink-subtle)]">
                            {company.legal_name}
                          </div>
                        ) : null}
                      </Td>
                      <Td className="font-mono-tabular">
                        {company.base_currency} · {company.accounting_method}
                      </Td>
                      <Td className="font-mono-tabular">{company.books_beginning_from}</Td>
                      <Td className="font-mono-tabular text-[var(--lf-ink-muted)]">
                        {company.tax_registration_id ?? "—"}
                      </Td>
                      <Td>
                        <Badge variant="neutral">{company.role}</Badge>
                      </Td>
                      <Td className="text-right">
                        {isActive ? (
                          <Badge variant="success">
                            <Check className="h-3 w-3" />
                            Active
                          </Badge>
                        ) : (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void switchCompany(company.id)}
                          >
                            Activate
                          </Button>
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

      <Dialog
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create Accounting Company"
        description="Configure legal identity, base currency, timezone, and books-beginning date."
      >
        <form onSubmit={handleCreate} className="space-y-3.5">
          {error ? <Alert variant="error">{error}</Alert> : null}

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1 sm:col-span-2">
              <Label htmlFor="comp-name">Display Name *</Label>
              <Input
                id="comp-name"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Apex Manufacturing Pvt Ltd"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="comp-code">Short Code *</Label>
              <Input
                id="comp-code"
                required
                pattern="^[A-Za-z0-9_-]+$"
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
                placeholder="APEX"
                className="font-mono-tabular uppercase"
              />
            </div>
          </div>

          <div className="space-y-1">
            <Label htmlFor="comp-legal">Registered Legal Name</Label>
            <Input
              id="comp-legal"
              value={legalName}
              onChange={(e) => setLegalName(e.target.value)}
              placeholder="Apex Precision Manufacturing Private Limited"
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1">
              <Label htmlFor="comp-country">Country</Label>
              <Input
                id="comp-country"
                maxLength={2}
                required
                value={countryCode}
                onChange={(e) => setCountryCode(e.target.value.toUpperCase())}
                className="font-mono-tabular uppercase"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="comp-currency">Base Currency</Label>
              <Select
                id="comp-currency"
                value={baseCurrency}
                onChange={(e) => setBaseCurrency(e.target.value)}
              >
                {SUPPORTED_CURRENCIES.map((cur) => (
                  <option key={cur.code} value={cur.code}>
                    {cur.code} ({cur.symbol})
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="comp-method">Basis</Label>
              <Select
                id="comp-method"
                value={accountingMethod}
                onChange={(e) =>
                  setAccountingMethod(e.target.value as "ACCRUAL" | "CASH")
                }
              >
                <option value="ACCRUAL">Accrual</option>
                <option value="CASH">Cash</option>
              </Select>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor="comp-tz">Company Timezone</Label>
              <Input
                id="comp-tz"
                required
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="comp-books">Books Beginning From *</Label>
              <Input
                id="comp-books"
                type="date"
                required
                value={booksFrom}
                onChange={(e) => setBooksFrom(e.target.value)}
                className="font-mono-tabular"
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1 sm:col-span-1">
              <Label htmlFor="comp-pan">PAN (optional)</Label>
              <Input
                id="comp-pan"
                value={pan}
                onChange={(e) => setPan(e.target.value.toUpperCase())}
                placeholder="AABCA1234F"
                className="font-mono-tabular uppercase"
              />
            </div>
            <div className="space-y-1 sm:col-span-1">
              <Label htmlFor="comp-tax">GSTIN / Tax ID</Label>
              <Input
                id="comp-tax"
                value={taxId}
                onChange={(e) => setTaxId(e.target.value.toUpperCase())}
                placeholder="27AABCA1234F1Z5"
                className="font-mono-tabular uppercase"
              />
            </div>
            <div className="space-y-1 sm:col-span-1">
              <Label htmlFor="comp-state">State Code</Label>
              <Input
                id="comp-state"
                value={stateCode}
                onChange={(e) => setStateCode(e.target.value)}
                placeholder="27"
                className="font-mono-tabular"
              />
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setCreateOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Creating..." : "Create Company"}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
