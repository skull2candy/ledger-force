"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  CheckCircle2,
  FileJson,
  Plus,
  Printer,
  Send,
  Trash2,
} from "lucide-react";
import {
  INDIAN_STATE_CODES,
  formatDecimalDisplay,
  type BranchSummary,
  type Godown,
  type GstCompanySettings,
  type GstDocumentType,
  type GstInvoiceSummary,
  type GstItcEligibility,
  type GstParty,
  type GstPricingMode,
  type GstSupplyType,
  type GstTaxRule,
  type HsnSacCode,
  type LedgerSummary,
  type StockItem,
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

interface EditableLine {
  key: string;
  hsn_sac_id: string;
  supply_type: GstSupplyType;
  description: string;
  account_ledger_id: string;
  quantity: string;
  uqc: string;
  unit_price: string;
  discount_percent: string;
  tax_rule_id: string;
  stock_item_id: string;
  godown_id: string;
  txn_unit_id: string;
}

const DOC_TYPE_LABELS: Record<GstDocumentType, string> = {
  SALES_INVOICE: "Tax Sales Invoice",
  PURCHASE_BILL: "Purchase Tax Bill",
  CREDIT_NOTE: "GST Credit Note",
  DEBIT_NOTE: "GST Debit Note",
};

function makeEmptyLine(): EditableLine {
  return {
    key: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    hsn_sac_id: "",
    supply_type: "GOODS",
    description: "",
    account_ledger_id: "",
    quantity: "1.0000",
    uqc: "NOS",
    unit_price: "0.00",
    discount_percent: "0.00",
    tax_rule_id: "",
    stock_item_id: "",
    godown_id: "",
    txn_unit_id: "",
  };
}

function parseScaled4(value: string): bigint {
  const clean = value.trim();
  if (!clean) return 0n;
  const match = /^([+-]?\d+)(?:\.(\d+))?$/.exec(clean);
  if (!match) return 0n;
  const intPart = BigInt(match[1]);
  const fracRaw = (match[2] ?? "").slice(0, 4).padEnd(4, "0");
  const fracPart = BigInt(fracRaw || "0");
  return clean.startsWith("-") ? intPart * 10000n - fracPart : intPart * 10000n + fracPart;
}

function formatScaled4To2(scaled4: bigint): string {
  const rounded2 = (scaled4 >= 0n ? scaled4 + 50n : scaled4 - 50n) / 100n;
  const neg = rounded2 < 0n;
  const abs = neg ? -rounded2 : rounded2;
  const whole = abs / 100n;
  const dec = (abs % 100n).toString().padStart(2, "0");
  return `${neg ? "-" : ""}${whole}.${dec}`;
}

function formatInr(amount: string): string {
  return formatDecimalDisplay(amount, "INR");
}

interface GstInvoiceWorkspaceProps {
  invoiceId?: string;
  initialDocumentType?: GstDocumentType;
}

export function GstInvoiceWorkspace({
  invoiceId,
  initialDocumentType = "SALES_INVOICE",
}: GstInvoiceWorkspaceProps) {
  const router = useRouter();
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const canPostVoucher = hasPermission("voucher:post");

  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const [settings, setSettings] = React.useState<GstCompanySettings | null>(null);
  const [parties, setParties] = React.useState<GstParty[]>([]);
  const [hsnCodes, setHsnCodes] = React.useState<HsnSacCode[]>([]);
  const [taxRules, setTaxRules] = React.useState<GstTaxRule[]>([]);
  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [branches, setBranches] = React.useState<BranchSummary[]>([]);
  const [stockItems, setStockItems] = React.useState<StockItem[]>([]);
  const [godowns, setGodowns] = React.useState<Godown[]>([]);
  const [existingInvoices, setExistingInvoices] = React.useState<GstInvoiceSummary[]>([]);
  const [invoice, setInvoice] = React.useState<GstInvoiceSummary | null>(null);

  // Composer form state
  const [documentType, setDocumentType] = React.useState<GstDocumentType>(initialDocumentType);
  const [documentDate, setDocumentDate] = React.useState(
    context?.active_financial_year?.start_date ?? new Date().toISOString().slice(0, 10)
  );
  const [dueDate, setDueDate] = React.useState("");
  const [branchId, setBranchId] = React.useState("");
  const [partyId, setPartyId] = React.useState("");
  const [originalInvoiceId, setOriginalInvoiceId] = React.useState("");
  const [supplierInvNo, setSupplierInvNo] = React.useState("");
  const [supplierInvDate, setSupplierInvDate] = React.useState("");
  const [placeOfSupply, setPlaceOfSupply] = React.useState("27");
  const [pricingMode, setPricingMode] = React.useState<GstPricingMode>("EXCLUSIVE");
  const [isReverseCharge, setIsReverseCharge] = React.useState(false);
  const [itcEligibility, setItcEligibility] = React.useState<GstItcEligibility>("ELIGIBLE");
  const [applyRoundOff, setApplyRoundOff] = React.useState(true);
  const [notes, setNotes] = React.useState("");
  const [lines, setLines] = React.useState<EditableLine[]>([makeEmptyLine()]);

  const [submitting, setSubmitting] = React.useState(false);
  const [posting, setPosting] = React.useState(false);
  const [gatewayModal, setGatewayModal] = React.useState<{
    title: string;
    status: string;
    message: string;
    payload: Record<string, unknown>;
  } | null>(null);

  const loadWorkspace = React.useCallback(async () => {
    if (!companyId) return;
    setLoading(true);
    setError(null);
    try {
      const [settingsRes, partyRes, hsnRes, ruleRes, ledgerPage, branchList, stockList, gdList, invList, detail] =
        await Promise.all([
          apiClient.getGstSettings(companyId),
          apiClient.listGstParties(companyId),
          apiClient.listHsnSac(companyId),
          apiClient.listTaxRules(companyId),
          apiClient.listLedgers(companyId, { page: 1, page_size: 200, status: "ACTIVE" }),
          apiClient.listBranches(companyId),
          apiClient.listStockItems(companyId),
          apiClient.listGodowns(companyId),
          apiClient.listGstInvoices(companyId),
          invoiceId ? apiClient.getGstInvoice(companyId, invoiceId) : Promise.resolve(null),
        ]);
      setSettings(settingsRes);
      setParties(partyRes);
      setHsnCodes(hsnRes);
      setTaxRules(ruleRes);
      setLedgers(ledgerPage.items);
      setBranches(branchList);
      setStockItems(stockList);
      setGodowns(gdList);
      setExistingInvoices(invList);
      setInvoice(detail);
      if (settingsRes.state_code && !invoiceId) {
        setPlaceOfSupply(settingsRes.state_code);
      }
      if (detail) {
        setDocumentType(detail.document_type);
      }
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to load GST invoice workspace."
      );
    } finally {
      setLoading(false);
    }
  }, [companyId, invoiceId]);

  React.useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const companyStateCode = settings?.state_code ?? "27";
  const supplyScope =
    placeOfSupply === companyStateCode ? "INTRA_STATE" : "INTER_STATE";

  const selectedParty = React.useMemo(
    () => parties.find((p) => p.id === partyId) ?? null,
    [parties, partyId]
  );

  React.useEffect(() => {
    if (selectedParty?.state_code) {
      setPlaceOfSupply(selectedParty.state_code);
    }
  }, [selectedParty]);

  const isPurchaseSide =
    documentType === "PURCHASE_BILL" || documentType === "DEBIT_NOTE";

  React.useEffect(() => {
    if (!invoiceId) {
      setItcEligibility(isPurchaseSide ? "ELIGIBLE" : "NOT_APPLICABLE");
    }
  }, [isPurchaseSide, invoiceId]);

  const resolveEffectiveRule = React.useCallback(
    (line: EditableLine): GstTaxRule | null => {
      if (line.tax_rule_id) {
        return taxRules.find((r) => r.id === line.tax_rule_id) ?? null;
      }
      const candidates = taxRules.filter((r) => {
        if (!r.is_active) return false;
        if (r.effective_from > documentDate) return false;
        if (r.effective_to && r.effective_to < documentDate) return false;
        if (line.hsn_sac_id && r.hsn_sac_id === line.hsn_sac_id) return true;
        if (!r.hsn_sac_id && (r.supply_type === "ALL" || r.supply_type === line.supply_type)) {
          return true;
        }
        return false;
      });
      candidates.sort((a, b) => {
        const hsnScoreA = a.hsn_sac_id === line.hsn_sac_id && line.hsn_sac_id ? 1 : 0;
        const hsnScoreB = b.hsn_sac_id === line.hsn_sac_id && line.hsn_sac_id ? 1 : 0;
        if (hsnScoreA !== hsnScoreB) return hsnScoreB - hsnScoreA;
        if (a.effective_from !== b.effective_from) {
          return a.effective_from > b.effective_from ? -1 : 1;
        }
        return b.version - a.version;
      });
      return candidates[0] ?? null;
    },
    [taxRules, documentDate]
  );

  const previewSummary = React.useMemo(() => {
    let grossScaled = 0n;
    let discountScaled = 0n;
    let taxableScaled = 0n;
    let cgstScaled = 0n;
    let sgstScaled = 0n;
    let igstScaled = 0n;
    let cessScaled = 0n;

    for (const line of lines) {
      const qty = parseScaled4(line.quantity);
      const price = parseScaled4(line.unit_price);
      const discPct = parseScaled4(line.discount_percent);
      const gross = (qty * price) / 10000n;
      const disc = (gross * discPct) / 1000000n;
      const netAmount = gross - disc;
      grossScaled += gross;
      discountScaled += disc;

      const rule = resolveEffectiveRule(line);
      const cgstRate = rule ? parseScaled4(rule.cgst_rate) : 0n;
      const sgstRate = rule ? parseScaled4(rule.sgst_rate) : 0n;
      const igstRate = rule ? parseScaled4(rule.igst_rate) : 0n;
      const cessRate = rule ? parseScaled4(rule.cess_rate) : 0n;
      const gstRateTotal =
        supplyScope === "INTRA_STATE" ? cgstRate + sgstRate : igstRate;
      const combinedRate = gstRateTotal + cessRate;

      let taxable = netAmount;
      if (pricingMode === "INCLUSIVE" && combinedRate > 0n) {
        taxable = (netAmount * 1000000n) / (1000000n + combinedRate);
      }
      taxableScaled += taxable;

      if (supplyScope === "INTRA_STATE") {
        cgstScaled += (taxable * cgstRate) / 1000000n;
        sgstScaled += (taxable * sgstRate) / 1000000n;
      } else {
        igstScaled += (taxable * igstRate) / 1000000n;
      }
      cessScaled += (taxable * cessRate) / 1000000n;
    }

    const totalTax = isReverseCharge
      ? 0n
      : cgstScaled + sgstScaled + igstScaled + cessScaled;
    const rawTotal = taxableScaled + totalTax;
    const roundedRupee = applyRoundOff
      ? ((rawTotal + 5000n) / 10000n) * 10000n
      : rawTotal;
    const roundOff = roundedRupee - rawTotal;

    return {
      gross: formatScaled4To2(grossScaled),
      discount: formatScaled4To2(discountScaled),
      taxable: formatScaled4To2(taxableScaled),
      cgst: formatScaled4To2(cgstScaled),
      sgst: formatScaled4To2(sgstScaled),
      igst: formatScaled4To2(igstScaled),
      cess: formatScaled4To2(cessScaled),
      roundOff: formatScaled4To2(roundOff),
      grandTotal: formatScaled4To2(roundedRupee),
    };
  }, [lines, resolveEffectiveRule, supplyScope, pricingMode, isReverseCharge, applyRoundOff]);

  const updateLine = (key: string, patch: Partial<EditableLine>) => {
    setLines((prev) => prev.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  };

  const handleSaveDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || invoiceId) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createGstInvoice(companyId, {
        financial_year_id: context?.active_financial_year?.id ?? undefined,
        branch_id: branchId || null,
        document_type: documentType,
        document_date: documentDate,
        due_date: dueDate || null,
        party_id: partyId,
        original_invoice_id: originalInvoiceId || null,
        supplier_invoice_number: supplierInvNo.trim() || null,
        supplier_invoice_date: supplierInvDate || null,
        place_of_supply_state_code: placeOfSupply,
        pricing_mode: pricingMode,
        is_reverse_charge: isReverseCharge,
        itc_eligibility: itcEligibility,
        apply_round_off: applyRoundOff,
        notes: notes.trim() || null,
        lines: lines.map((l) => ({
          hsn_sac_id: l.hsn_sac_id || null,
          supply_type: l.supply_type,
          description: l.description.trim(),
          account_ledger_id: l.account_ledger_id,
          quantity: l.quantity.trim(),
          uqc: l.uqc.trim().toUpperCase(),
          unit_price: l.unit_price.trim(),
          discount_percent: l.discount_percent.trim() || "0.00",
          tax_rule_id: l.tax_rule_id || null,
          stock_item_id: l.stock_item_id || null,
          godown_id: l.godown_id || null,
          txn_unit_id: l.txn_unit_id || null,
        })),
      });
      router.push(`/gst/invoices/${created.id}`);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to save GST invoice draft."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handlePost = async () => {
    if (!companyId || !invoice) return;
    setPosting(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiClient.postGstInvoice(companyId, invoice.id);
      setInvoice(updated);
      setNotice(
        `Posted ${updated.document_number ?? DOC_TYPE_LABELS[updated.document_type]} atomically to General Ledger.`
      );
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to post GST invoice to GL."
      );
    } finally {
      setPosting(false);
    }
  };

  const handlePreviewGateway = async (kind: "EINVOICE" | "EWAY") => {
    if (!companyId || !invoice) return;
    setError(null);
    try {
      const res =
        kind === "EINVOICE"
          ? await apiClient.previewEInvoice(companyId, invoice.id)
          : await apiClient.previewEWayBill(companyId, invoice.id);
      setGatewayModal({
        title:
          kind === "EINVOICE"
            ? "NIC E-Invoice IRN Schema Payload Preview"
            : "NIC E-Way Bill Payload Preview",
        status: res.status,
        message: res.message,
        payload: res.payload,
      });
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to build gateway payload."
      );
    }
  };

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select an active company to create or inspect GST documents.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div className="no-print flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link href="/gst/invoices">
            <Button variant="ghost" size="sm">
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Invoices
            </Button>
          </Link>
          <div>
            <h1 className="text-lg font-semibold text-[var(--lf-ink)]">
              {invoice
                ? `${DOC_TYPE_LABELS[invoice.document_type]} — ${invoice.document_number ?? "DRAFT"}`
                : `New ${DOC_TYPE_LABELS[documentType]}`}
            </h1>
            <p className="text-xs text-[var(--lf-ink-muted)]">
              Atomic double-entry GST posting with versioned tax rules, CGST/SGST/IGST/Cess, RCM,
              and ITC tracking.
            </p>
          </div>
        </div>

        {invoice ? (
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={invoice.status === "POSTED" ? "success" : "warning"}>
              {invoice.status}
            </Badge>
            {invoice.voucher_id ? (
              <Link href={`/vouchers/${invoice.voucher_id}`}>
                <Button variant="secondary" size="sm">
                  View Posted GL Voucher
                </Button>
              </Link>
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              onClick={() => handlePreviewGateway("EINVOICE")}
            >
              <FileJson className="h-3.5 w-3.5" />
              E-Invoice Payload
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => handlePreviewGateway("EWAY")}
            >
              <FileJson className="h-3.5 w-3.5" />
              E-Way Bill Payload
            </Button>
            <Button variant="secondary" size="sm" onClick={() => window.print()}>
              <Printer className="h-3.5 w-3.5" />
              Print Tax Invoice
            </Button>
            {invoice.status === "DRAFT" && canPostVoucher ? (
              <Button size="sm" onClick={handlePost} disabled={posting}>
                <Send className="h-3.5 w-3.5" />
                {posting ? "Posting to GL..." : "Post to General Ledger"}
              </Button>
            ) : null}
          </div>
        ) : null}
      </div>

      {error ? <Alert variant="error" title="GST Invoice Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Success">{notice}</Alert> : null}

      {/* View Mode (Persisted & Printable Indian Tax Invoice Template) */}
      {invoice ? (
        <div className="space-y-6">
          <Card className="print:border-black print:shadow-none">
            <CardHeader className="border-b border-[var(--lf-border)]">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <CardTitle className="text-base uppercase tracking-wide">
                    {invoice.document_type === "SALES_INVOICE"
                      ? "TAX INVOICE"
                      : DOC_TYPE_LABELS[invoice.document_type]}
                  </CardTitle>
                  <CardDescription className="mt-1">
                    Supplier GSTIN:{" "}
                    <span className="font-mono-tabular font-semibold text-[var(--lf-ink)]">
                      {settings?.gstin ?? "NOT CONFIGURED"}
                    </span>{" "}
                    | Origin State Code: {invoice.company_state_code}
                  </CardDescription>
                </div>
                <div className="text-right text-xs">
                  <p className="font-semibold text-[var(--lf-ink)]">
                    Document No:{" "}
                    <span className="font-mono-tabular">
                      {invoice.document_number ?? "DRAFT (Unnumbered)"}
                    </span>
                  </p>
                  <p className="text-[var(--lf-ink-muted)]">Date: {invoice.document_date}</p>
                  {invoice.due_date ? (
                    <p className="text-[var(--lf-ink-muted)]">Due Date: {invoice.due_date}</p>
                  ) : null}
                  <p className="mt-1">
                    Supply Type:{" "}
                    <Badge variant="neutral">
                      {invoice.supply_scope} ({invoice.pricing_mode})
                    </Badge>
                  </p>
                </div>
              </div>
            </CardHeader>

            <CardContent className="space-y-5 pt-5">
              <div className="grid gap-4 rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)] p-3.5 md:grid-cols-3 text-xs">
                <div>
                  <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                    Billed To / Counterparty
                  </p>
                  <p className="mt-1 font-semibold text-[var(--lf-ink)]">{invoice.party_name}</p>
                  <p className="font-mono-tabular text-[var(--lf-ink-muted)]">
                    GSTIN: {invoice.party_gstin ?? "Unregistered"}
                  </p>
                  <p className="text-[var(--lf-ink-muted)]">
                    Reg Type: {invoice.party_registration_type}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                    Place of Supply & Statutory Flags
                  </p>
                  <p className="mt-1 text-[var(--lf-ink)]">
                    POS State Code:{" "}
                    <span className="font-mono-tabular font-semibold">
                      {invoice.place_of_supply_state_code}
                    </span>
                  </p>
                  <p className="text-[var(--lf-ink-muted)]">
                    Reverse Charge (RCM): {invoice.is_reverse_charge ? "Yes" : "No"}
                  </p>
                  <p className="text-[var(--lf-ink-muted)]">
                    ITC Eligibility: {invoice.itc_eligibility}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] font-semibold uppercase text-[var(--lf-ink-subtle)]">
                    Compliance & Gateway Status
                  </p>
                  <p className="mt-1 text-[var(--lf-ink-muted)]">
                    E-Invoice: <span className="font-mono-tabular">{invoice.e_invoice_status}</span>
                  </p>
                  <p className="text-[var(--lf-ink-muted)]">
                    E-Way Bill: <span className="font-mono-tabular">{invoice.eway_bill_status}</span>
                  </p>
                  {invoice.supplier_invoice_number ? (
                    <p className="text-[var(--lf-ink-muted)]">
                      Supplier Ref: {invoice.supplier_invoice_number} (
                      {invoice.supplier_invoice_date})
                    </p>
                  ) : null}
                </div>
              </div>

              <DataTable>
                <TableHead>
                  <tr>
                    <Th>#</Th>
                    <Th>Description & Ledger</Th>
                    <Th>HSN/SAC</Th>
                    <Th className="text-right">Qty / UQC</Th>
                    <Th className="text-right">Rate</Th>
                    <Th className="text-right">Disc</Th>
                    <Th className="text-right">Taxable</Th>
                    <Th className="text-right">CGST</Th>
                    <Th className="text-right">SGST</Th>
                    <Th className="text-right">IGST</Th>
                    <Th className="text-right">Total</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {invoice.lines.map((line) => (
                    <tr key={line.id}>
                      <Td className="font-mono-tabular">{line.line_number}</Td>
                      <Td>
                        <div className="font-medium text-[var(--lf-ink)]">{line.description}</div>
                        <div className="text-[11px] text-[var(--lf-ink-muted)]">
                          {line.account_ledger_code} — {line.account_ledger_name} ({line.taxability})
                        </div>
                      </Td>
                      <Td className="font-mono-tabular">{line.hsn_sac_code ?? "—"}</Td>
                      <Td className="text-right font-mono-tabular">
                        {Number(line.quantity)} {line.uqc}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatInr(line.unit_price)}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatInr(line.discount_amount)}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatInr(line.taxable_value)}
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatInr(line.cgst_amount)}
                        <span className="block text-[10px] text-[var(--lf-ink-subtle)]">
                          {Number(line.cgst_rate)}%
                        </span>
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatInr(line.sgst_amount)}
                        <span className="block text-[10px] text-[var(--lf-ink-subtle)]">
                          {Number(line.sgst_rate)}%
                        </span>
                      </Td>
                      <Td className="text-right font-mono-tabular">
                        {formatInr(line.igst_amount)}
                        <span className="block text-[10px] text-[var(--lf-ink-subtle)]">
                          {Number(line.igst_rate)}%
                        </span>
                      </Td>
                      <Td className="text-right font-mono-tabular font-semibold">
                        {formatInr(line.line_total)}
                      </Td>
                    </tr>
                  ))}
                </TableBody>
              </DataTable>

              <div className="flex flex-wrap justify-between gap-4 pt-2">
                <div className="max-w-md text-xs text-[var(--lf-ink-muted)]">
                  {invoice.notes ? <p>Notes: {invoice.notes}</p> : null}
                  <p className="mt-2 text-[11px]">
                    {invoice.is_reverse_charge
                      ? "Tax is payable under Reverse Charge Mechanism (RCM) as configured."
                      : "Certified that particulars given above are true and correct."}
                  </p>
                </div>

                <div className="w-full max-w-xs space-y-1.5 rounded-md border border-[var(--lf-border)] p-3 text-xs">
                  <div className="flex justify-between">
                    <span className="text-[var(--lf-ink-muted)]">Taxable Value</span>
                    <span className="font-mono-tabular">{formatInr(invoice.taxable_value)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--lf-ink-muted)]">CGST</span>
                    <span className="font-mono-tabular">{formatInr(invoice.cgst_total)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--lf-ink-muted)]">SGST</span>
                    <span className="font-mono-tabular">{formatInr(invoice.sgst_total)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--lf-ink-muted)]">IGST</span>
                    <span className="font-mono-tabular">{formatInr(invoice.igst_total)}</span>
                  </div>
                  {Number(invoice.cess_total) > 0 ? (
                    <div className="flex justify-between">
                      <span className="text-[var(--lf-ink-muted)]">Cess</span>
                      <span className="font-mono-tabular">{formatInr(invoice.cess_total)}</span>
                    </div>
                  ) : null}
                  <div className="flex justify-between">
                    <span className="text-[var(--lf-ink-muted)]">Round Off</span>
                    <span className="font-mono-tabular">{formatInr(invoice.round_off_amount)}</span>
                  </div>
                  <div className="flex justify-between border-t border-[var(--lf-border)] pt-1.5 text-sm font-semibold text-[var(--lf-ink)]">
                    <span>Grand Total ({invoice.currency_code})</span>
                    <span className="font-mono-tabular">{formatInr(invoice.grand_total)}</span>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      ) : (
        /* Composer Mode */
        <form onSubmit={handleSaveDraft} className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Document Header & Place of Supply</CardTitle>
              <CardDescription>
                Company Origin State:{" "}
                <span className="font-mono-tabular font-medium">{companyStateCode}</span> →
                Detected Scope:{" "}
                <Badge variant={supplyScope === "INTRA_STATE" ? "success" : "warning"}>
                  {supplyScope === "INTRA_STATE"
                    ? "INTRA_STATE (CGST + SGST)"
                    : "INTER_STATE (IGST)"}
                </Badge>
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 md:grid-cols-4">
              <div>
                <Label htmlFor="doc-type">Document Type</Label>
                <Select
                  id="doc-type"
                  value={documentType}
                  onChange={(e) => setDocumentType(e.target.value as GstDocumentType)}
                >
                  <option value="SALES_INVOICE">Tax Sales Invoice</option>
                  <option value="PURCHASE_BILL">Purchase Tax Bill</option>
                  <option value="CREDIT_NOTE">GST Credit Note</option>
                  <option value="DEBIT_NOTE">GST Debit Note</option>
                </Select>
              </div>
              <div>
                <Label htmlFor="doc-date">Document Date</Label>
                <Input
                  id="doc-date"
                  type="date"
                  required
                  value={documentDate}
                  onChange={(e) => setDocumentDate(e.target.value)}
                />
              </div>
              <div>
                <Label htmlFor="due-date">Due Date (Optional)</Label>
                <Input
                  id="due-date"
                  type="date"
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                />
              </div>
              <div>
                <Label htmlFor="branch-id">Branch (Optional)</Label>
                <Select
                  id="branch-id"
                  value={branchId}
                  onChange={(e) => setBranchId(e.target.value)}
                >
                  <option value="">-- Head Office / All --</option>
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.code} — {b.name}
                    </option>
                  ))}
                </Select>
              </div>

              <div className="md:col-span-2">
                <Label htmlFor="party-id">Customer / Supplier GST Master</Label>
                <Select
                  id="party-id"
                  required
                  value={partyId}
                  onChange={(e) => setPartyId(e.target.value)}
                >
                  <option value="">-- Select GST Party --</option>
                  {parties.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.code} — {p.legal_name} ({p.party_type} |{" "}
                      {p.gstin ?? p.registration_type})
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="pos-state">Place of Supply State</Label>
                <Select
                  id="pos-state"
                  value={placeOfSupply}
                  onChange={(e) => setPlaceOfSupply(e.target.value)}
                >
                  {INDIAN_STATE_CODES.map((s) => (
                    <option key={s.code} value={s.code}>
                      {s.code} — {s.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="pricing-mode">Pricing Mode</Label>
                <Select
                  id="pricing-mode"
                  value={pricingMode}
                  onChange={(e) => setPricingMode(e.target.value as GstPricingMode)}
                >
                  <option value="EXCLUSIVE">Tax Exclusive</option>
                  <option value="INCLUSIVE">Tax Inclusive (Back-calc)</option>
                </Select>
              </div>

              {documentType === "CREDIT_NOTE" || documentType === "DEBIT_NOTE" ? (
                <div className="md:col-span-2">
                  <Label htmlFor="orig-inv">Original Invoice Reference (Optional)</Label>
                  <Select
                    id="orig-inv"
                    value={originalInvoiceId}
                    onChange={(e) => setOriginalInvoiceId(e.target.value)}
                  >
                    <option value="">-- None --</option>
                    {existingInvoices
                      .filter((inv) => inv.status === "POSTED")
                      .map((inv) => (
                        <option key={inv.id} value={inv.id}>
                          {inv.document_number ?? inv.id} — {inv.party_name} (
                          {inv.document_date})
                        </option>
                      ))}
                  </Select>
                </div>
              ) : null}

              {isPurchaseSide ? (
                <>
                  <div>
                    <Label htmlFor="supp-inv-no">Supplier Invoice No.</Label>
                    <Input
                      id="supp-inv-no"
                      value={supplierInvNo}
                      placeholder="SUP-2026-0091"
                      onChange={(e) => setSupplierInvNo(e.target.value)}
                    />
                  </div>
                  <div>
                    <Label htmlFor="supp-inv-date">Supplier Invoice Date</Label>
                    <Input
                      id="supp-inv-date"
                      type="date"
                      value={supplierInvDate}
                      onChange={(e) => setSupplierInvDate(e.target.value)}
                    />
                  </div>
                </>
              ) : null}

              <div>
                <Label htmlFor="itc-elig">ITC Eligibility</Label>
                <Select
                  id="itc-elig"
                  value={itcEligibility}
                  onChange={(e) => setItcEligibility(e.target.value as GstItcEligibility)}
                  disabled={!isPurchaseSide}
                >
                  <option value="NOT_APPLICABLE">NOT_APPLICABLE</option>
                  <option value="ELIGIBLE">ELIGIBLE (Input Credit)</option>
                  <option value="INELIGIBLE">INELIGIBLE (Expense Tax)</option>
                  <option value="BLOCKED">BLOCKED (Sec 17(5))</option>
                </Select>
              </div>

              <div className="flex flex-col justify-end gap-2">
                <label className="flex items-center gap-2 text-xs text-[var(--lf-ink)]">
                  <input
                    type="checkbox"
                    checked={isReverseCharge}
                    onChange={(e) => setIsReverseCharge(e.target.checked)}
                  />
                  Reverse Charge (RCM)
                </label>
                <label className="flex items-center gap-2 text-xs text-[var(--lf-ink)]">
                  <input
                    type="checkbox"
                    checked={applyRoundOff}
                    onChange={(e) => setApplyRoundOff(e.target.checked)}
                  />
                  Auto Rupee Round-Off
                </label>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>Invoice Line Items</CardTitle>
                <CardDescription>
                  Select HSN/SAC, income/expense ledger, quantity, discount %, and tax rule.
                </CardDescription>
              </div>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => setLines((prev) => [...prev, makeEmptyLine()])}
              >
                <Plus className="h-3.5 w-3.5" />
                Add Line
              </Button>
            </CardHeader>
            <CardContent className="space-y-4">
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>SKU (Optional)</Th>
                    <Th>Godown</Th>
                    <Th>HSN / SAC</Th>
                    <Th>Description</Th>
                    <Th>Revenue / Expense Ledger</Th>
                    <Th>Qty</Th>
                    <Th>UQC</Th>
                    <Th>Unit Price</Th>
                    <Th>Disc %</Th>
                    <Th>Tax Rule</Th>
                    <Th></Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {lines.map((line) => (
                    <tr key={line.key}>
                      <Td className="min-w-[140px]">
                        <Select
                          value={line.stock_item_id}
                          onChange={(e) => {
                            const item = stockItems.find((s) => s.id === e.target.value);
                            if (item) {
                              const defaultPrice =
                                documentType === "PURCHASE_BILL" || documentType === "DEBIT_NOTE"
                                  ? item.standard_cost
                                  : item.standard_selling_price;
                              const defaultGd = godowns.find((g) => g.is_default)?.id ?? line.godown_id;
                              updateLine(line.key, {
                                stock_item_id: item.id,
                                description: line.description || item.name,
                                hsn_sac_id: item.hsn_sac_id ?? line.hsn_sac_id,
                                uqc: item.base_unit_symbol,
                                txn_unit_id: item.base_unit_id,
                                unit_price:
                                  Number(line.unit_price) > 0 ? line.unit_price : defaultPrice,
                                godown_id: defaultGd,
                              });
                            } else {
                              updateLine(line.key, { stock_item_id: "", txn_unit_id: "" });
                            }
                          }}
                        >
                          <option value="">-- Non-Stock --</option>
                          {stockItems
                            .filter((s) => s.item_type !== "SERVICE")
                            .map((s) => (
                              <option key={s.id} value={s.id}>
                                {s.sku} — {s.name}
                              </option>
                            ))}
                        </Select>
                      </Td>
                      <Td className="min-w-[120px]">
                        <Select
                          value={line.godown_id}
                          disabled={!line.stock_item_id}
                          onChange={(e) => updateLine(line.key, { godown_id: e.target.value })}
                        >
                          <option value="">Default</option>
                          {godowns.map((g) => (
                            <option key={g.id} value={g.id}>
                              {g.code}
                            </option>
                          ))}
                        </Select>
                      </Td>
                      <Td className="min-w-[140px]">
                        <Select
                          value={line.hsn_sac_id}
                          onChange={(e) => {
                            const selected = hsnCodes.find((h) => h.id === e.target.value);
                            updateLine(line.key, {
                              hsn_sac_id: e.target.value,
                              supply_type: selected?.supply_type ?? line.supply_type,
                              uqc: selected?.uqc ?? line.uqc,
                            });
                          }}
                        >
                          <option value="">-- Optional --</option>
                          {hsnCodes.map((h) => (
                            <option key={h.id} value={h.id}>
                              {h.code} ({h.supply_type})
                            </option>
                          ))}
                        </Select>
                      </Td>
                      <Td className="min-w-[180px]">
                        <Input
                          required
                          value={line.description}
                          placeholder="Item or service description"
                          onChange={(e) =>
                            updateLine(line.key, { description: e.target.value })
                          }
                        />
                      </Td>
                      <Td className="min-w-[190px]">
                        <Select
                          required
                          value={line.account_ledger_id}
                          onChange={(e) =>
                            updateLine(line.key, { account_ledger_id: e.target.value })
                          }
                        >
                          <option value="">-- Select Ledger --</option>
                          {ledgers.map((l) => (
                            <option key={l.id} value={l.id}>
                              {l.code} — {l.name}
                            </option>
                          ))}
                        </Select>
                      </Td>
                      <Td className="w-24">
                        <Input
                          required
                          value={line.quantity}
                          onChange={(e) => updateLine(line.key, { quantity: e.target.value })}
                        />
                      </Td>
                      <Td className="w-20">
                        <Input
                          required
                          value={line.uqc}
                          onChange={(e) =>
                            updateLine(line.key, { uqc: e.target.value.toUpperCase() })
                          }
                        />
                      </Td>
                      <Td className="w-28">
                        <Input
                          required
                          value={line.unit_price}
                          onChange={(e) =>
                            updateLine(line.key, { unit_price: e.target.value })
                          }
                        />
                      </Td>
                      <Td className="w-20">
                        <Input
                          value={line.discount_percent}
                          onChange={(e) =>
                            updateLine(line.key, { discount_percent: e.target.value })
                          }
                        />
                      </Td>
                      <Td className="min-w-[160px]">
                        <Select
                          value={line.tax_rule_id}
                          onChange={(e) =>
                            updateLine(line.key, { tax_rule_id: e.target.value })
                          }
                        >
                          <option value="">Auto-resolve by date</option>
                          {taxRules.map((r) => (
                            <option key={r.id} value={r.id}>
                              {r.rule_code} v{r.version} ({Number(r.igst_rate)}%)
                            </option>
                          ))}
                        </Select>
                      </Td>
                      <Td>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={lines.length === 1}
                          onClick={() =>
                            setLines((prev) => prev.filter((l) => l.key !== line.key))
                          }
                          aria-label="Remove line"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </Td>
                    </tr>
                  ))}
                </TableBody>
              </DataTable>

              <div className="flex flex-wrap items-end justify-between gap-4 pt-2">
                <div className="flex-1 min-w-[260px]">
                  <Label htmlFor="inv-notes">Invoice Narration / Terms</Label>
                  <Input
                    id="inv-notes"
                    value={notes}
                    placeholder="Payment terms, PO reference, or delivery instructions"
                    onChange={(e) => setNotes(e.target.value)}
                  />
                </div>

                <div className="w-full max-w-xs space-y-1.5 rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)] p-3 text-xs">
                  <div className="flex justify-between">
                    <span className="text-[var(--lf-ink-muted)]">Taxable Preview</span>
                    <span className="font-mono-tabular">{formatInr(previewSummary.taxable)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--lf-ink-muted)]">CGST + SGST</span>
                    <span className="font-mono-tabular">
                      {formatInr(previewSummary.cgst)} + {formatInr(previewSummary.sgst)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--lf-ink-muted)]">IGST / Cess</span>
                    <span className="font-mono-tabular">
                      {formatInr(previewSummary.igst)} / {formatInr(previewSummary.cess)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--lf-ink-muted)]">Round Off</span>
                    <span className="font-mono-tabular">{formatInr(previewSummary.roundOff)}</span>
                  </div>
                  <div className="flex justify-between border-t border-[var(--lf-border)] pt-1.5 font-semibold text-[var(--lf-ink)]">
                    <span>Estimated Total</span>
                    <span className="font-mono-tabular">{formatInr(previewSummary.grandTotal)}</span>
                  </div>
                </div>
              </div>

              <div className="flex justify-end">
                <Button type="submit" disabled={submitting || loading}>
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {submitting ? "Saving Draft..." : "Save Draft GST Document"}
                </Button>
              </div>
            </CardContent>
          </Card>
        </form>
      )}

      <Dialog
        open={gatewayModal !== null}
        onClose={() => setGatewayModal(null)}
        title={gatewayModal?.title ?? "Gateway Payload"}
        description={`Status: ${gatewayModal?.status ?? ""}`}
        className="max-w-2xl"
      >
        {gatewayModal ? (
          <div className="space-y-3">
            <Alert variant="info" title={gatewayModal.status}>
              {gatewayModal.message}
            </Alert>
            <pre className="max-h-80 overflow-auto rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)] p-3 text-[11px] font-mono-tabular text-[var(--lf-ink)]">
              {JSON.stringify(gatewayModal.payload, null, 2)}
            </pre>
          </div>
        ) : null}
      </Dialog>
    </div>
  );
}
