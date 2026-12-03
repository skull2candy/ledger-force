"use client";

import * as React from "react";
import Link from "next/link";
import { Plus, Receipt, Eye } from "lucide-react";
import {
  formatDecimalDisplay,
  type GstDocumentType,
  type GstInvoiceSummary,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

function formatInr(val: string): string {
  return formatDecimalDisplay(val, "INR");
}

export default function GstInvoicesPage() {
  const { context } = useSession();
  const companyId = context?.active_company?.id ?? "";

  const [docTypeFilter, setDocTypeFilter] = React.useState<GstDocumentType | "ALL">("ALL");
  const [invoices, setInvoices] = React.useState<GstInvoiceSummary[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const loadInvoices = React.useCallback(async () => {
    if (!companyId) return;
    setLoading(true);
    setError(null);
    try {
      const list = await apiClient.listGstInvoices(
        companyId,
        docTypeFilter === "ALL" ? undefined : docTypeFilter
      );
      setInvoices(list);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to load GST documents."
      );
    } finally {
      setLoading(false);
    }
  }, [companyId, docTypeFilter]);

  React.useEffect(() => {
    void loadInvoices();
  }, [loadInvoices]);

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to view GST Sales Invoices, Purchase Bills, and Notes.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-[var(--lf-ink)]">
            GST Sales, Purchase & Tax Notes
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Create, preview, print, and atomically post Indian GST documents to the General Ledger.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link href="/gst/invoices/new?type=SALES_INVOICE">
            <Button size="sm">
              <Plus className="h-3.5 w-3.5" />
              Sales Invoice
            </Button>
          </Link>
          <Link href="/gst/invoices/new?type=PURCHASE_BILL">
            <Button size="sm" variant="secondary">
              <Plus className="h-3.5 w-3.5" />
              Purchase Bill
            </Button>
          </Link>
          <Link href="/gst/invoices/new?type=CREDIT_NOTE">
            <Button size="sm" variant="secondary">
              Credit Note
            </Button>
          </Link>
          <Link href="/gst/invoices/new?type=DEBIT_NOTE">
            <Button size="sm" variant="secondary">
              Debit Note
            </Button>
          </Link>
        </div>
      </div>

      {error ? <Alert variant="error" title="Error">{error}</Alert> : null}

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Receipt className="h-4 w-4 text-[var(--lf-accent)]" />
              GST Document Register
            </CardTitle>
            <CardDescription>
              Drafts remain unnumbered until posted atomically into General Ledger vouchers.
            </CardDescription>
          </div>
          <div className="w-52">
            <Select
              aria-label="Filter by document type"
              value={docTypeFilter}
              onChange={(e) => setDocTypeFilter(e.target.value as GstDocumentType | "ALL")}
            >
              <option value="ALL">All GST Documents</option>
              <option value="SALES_INVOICE">Sales Invoices</option>
              <option value="PURCHASE_BILL">Purchase Bills</option>
              <option value="CREDIT_NOTE">Credit Notes</option>
              <option value="DEBIT_NOTE">Debit Notes</option>
            </Select>
          </div>
        </CardHeader>
        <CardContent>
          <DataTable>
            <TableHead>
              <tr>
                <Th>Doc No</Th>
                <Th>Type</Th>
                <Th>Date</Th>
                <Th>Party</Th>
                <Th>POS / Scope</Th>
                <Th className="text-right">Taxable</Th>
                <Th className="text-right">GST + Cess</Th>
                <Th className="text-right">Grand Total</Th>
                <Th>Status</Th>
                <Th className="text-right">Action</Th>
              </tr>
            </TableHead>
            <TableBody>
              {loading ? (
                <tr>
                  <Td colSpan={10} className="py-6 text-center text-[var(--lf-ink-muted)]">
                    Loading GST register...
                  </Td>
                </tr>
              ) : invoices.length === 0 ? (
                <tr>
                  <Td colSpan={10} className="py-6 text-center text-[var(--lf-ink-muted)]">
                    No GST invoices or bills recorded yet.
                  </Td>
                </tr>
              ) : (
                invoices.map((inv) => {
                  const totalTax = (
                    Number(inv.cgst_total) +
                    Number(inv.sgst_total) +
                    Number(inv.igst_total) +
                    Number(inv.cess_total)
                  ).toFixed(2);
                  return (
                    <tr key={inv.id}>
                      <Td className="font-mono-tabular font-medium">
                        {inv.document_number ?? "DRAFT"}
                      </Td>
                      <Td>
                        <div className="flex items-center gap-1.5">
                          <span className="text-xs">{inv.document_type}</span>
                          {inv.is_reverse_charge ? <Badge variant="warning">RCM</Badge> : null}
                        </div>
                      </Td>
                      <Td className="font-mono-tabular">{inv.document_date}</Td>
                      <Td>
                        <div>{inv.party_name}</div>
                        <div className="font-mono-tabular text-[11px] text-[var(--lf-ink-muted)]">
                          {inv.party_gstin ?? inv.party_registration_type}
                        </div>
                      </Td>
                      <Td className="font-mono-tabular text-[11px]">
                        {inv.place_of_supply_state_code} ({inv.supply_scope})
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatInr(inv.taxable_value)}
                      </Td>
                      <Td className="text-right font-mono-tabular">{formatInr(totalTax)}</Td>
                      <Td className="text-right font-mono-tabular font-semibold">
                        {formatInr(inv.grand_total)}
                      </Td>
                      <Td>
                        <Badge variant={inv.status === "POSTED" ? "success" : "warning"}>
                          {inv.status}
                        </Badge>
                      </Td>
                      <Td className="text-right">
                        <Link href={`/gst/invoices/${inv.id}`}>
                          <Button variant="ghost" size="sm">
                            <Eye className="h-3.5 w-3.5" />
                            Open
                          </Button>
                        </Link>
                      </Td>
                    </tr>
                  );
                })
              )}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>
    </div>
  );
}
