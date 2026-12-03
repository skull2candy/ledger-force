"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  CheckCircle2,
  Lock,
  Plus,
  RotateCcw,
  Save,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  formatDecimalDisplay,
  normalizeShortcutCombo,
  type CostCentre,
  type LedgerSummary,
  type VoucherSummary,
  type VoucherType,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { useShortcuts } from "@/components/providers/shortcuts-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { LedgerAutocomplete } from "@/components/ledger/ledger-autocomplete";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

const VOUCHER_TYPES: VoucherType[] = [
  "JOURNAL",
  "CONTRA",
  "PAYMENT",
  "RECEIPT",
  "SALES",
  "PURCHASE",
  "DEBIT_NOTE",
  "CREDIT_NOTE",
];

const VOUCHER_TYPE_RULES: Record<VoucherType, string> = {
  JOURNAL: "General adjustment or accrual entry across any active ledgers.",
  CONTRA: "Cash/Bank fund transfer only — all lines must use CASH or BANK ledgers.",
  PAYMENT: "Requires at least one CREDIT line on a CASH or BANK ledger.",
  RECEIPT: "Requires at least one DEBIT line on a CASH or BANK ledger.",
  SALES: "Requires at least one DEBTOR/CASH/BANK DEBIT and at least one INCOME CREDIT.",
  PURCHASE: "Requires at least one CREDITOR/CASH/BANK CREDIT and an EXPENSE/ASSET/TAX DEBIT.",
  DEBIT_NOTE: "Requires at least one DEBIT line on a CREDITOR or DEBTOR ledger.",
  CREDIT_NOTE: "Requires at least one CREDIT line on a DEBTOR or CREDITOR ledger.",
};

interface EditableLine {
  key: string;
  ledger_id: string;
  cost_centre_id: string;
  debit_amount: string;
  credit_amount: string;
  line_narration: string;
  party_reference: string;
}

function emptyLine(seed: number): EditableLine {
  return {
    key: `line-${seed}-${Math.random().toString(36).slice(2, 7)}`,
    ledger_id: "",
    cost_centre_id: "",
    debit_amount: "",
    credit_amount: "",
    line_narration: "",
    party_reference: "",
  };
}

function parseScaledUnits(raw: string): bigint | null {
  const trimmed = raw.trim();
  if (!trimmed) return BigInt(0);
  const match = /^(\d+)(?:\.(\d{1,4}))?$/.exec(trimmed);
  if (!match) return null;
  const intPart = BigInt(match[1]);
  const fracPart = BigInt((match[2] ?? "").padEnd(4, "0"));
  return intPart * BigInt(10000) + fracPart;
}

function formatScaledUnits(units: bigint): string {
  const negative = units < BigInt(0);
  const abs = negative ? -units : units;
  const whole = abs / BigInt(10000);
  const frac = (abs % BigInt(10000)).toString().padStart(4, "0");
  return `${negative ? "-" : ""}${whole.toString()}.${frac}`;
}

export function VoucherEditor({ voucherId }: { voucherId?: string }) {
  const router = useRouter();
  const { context, hasPermission } = useSession();
  const { getCombo } = useShortcuts();

  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [costCentres, setCostCentres] = React.useState<CostCentre[]>([]);
  const [existingVoucher, setExistingVoucher] = React.useState<VoucherSummary | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [successMsg, setSuccessMsg] = React.useState<string | null>(null);

  const today = React.useMemo(() => new Date().toISOString().slice(0, 10), []);
  const [voucherType, setVoucherType] = React.useState<VoucherType>("JOURNAL");
  const [voucherDate, setVoucherDate] = React.useState(today);
  const [postingDate, setPostingDate] = React.useState(today);
  const [currencyCode, setCurrencyCode] = React.useState("INR");
  const [exchangeRate, setExchangeRate] = React.useState("1.000000");
  const [referenceNumber, setReferenceNumber] = React.useState("");
  const [referenceDate, setReferenceDate] = React.useState("");
  const [narration, setNarration] = React.useState("");
  const [lines, setLines] = React.useState<EditableLine[]>(() => [emptyLine(1), emptyLine(2)]);
  const [focusedRowIdx, setFocusedRowIdx] = React.useState<number>(1);

  const [postConfirmOpen, setPostConfirmOpen] = React.useState(false);
  const [postIdempotencyKey, setPostIdempotencyKey] = React.useState("");
  const [reverseOpen, setReverseOpen] = React.useState(false);
  const [reverseReason, setReverseReason] = React.useState("");
  const [reverseDate, setReverseDate] = React.useState(today);

  const company = context?.active_company ?? null;
  const activeFy = context?.active_financial_year ?? null;
  const canPost = hasPermission("voucher:post");
  const canReverse = hasPermission("voucher:reverse");

  const isImmutable =
    existingVoucher?.status === "POSTED" || existingVoucher?.status === "REVERSED";

  const applyVoucherToForm = React.useCallback((v: VoucherSummary) => {
    setExistingVoucher(v);
    setVoucherType(v.voucher_type);
    setVoucherDate(v.voucher_date);
    setPostingDate(v.posting_date);
    setCurrencyCode(v.currency_code);
    setExchangeRate(v.exchange_rate);
    setReferenceNumber(v.reference_number ?? "");
    setReferenceDate(v.reference_date ?? "");
    setNarration(v.narration ?? "");
    setLines(
      v.lines.map((l, idx) => ({
        key: `${l.id}-${idx}`,
        ledger_id: l.ledger_id,
        cost_centre_id: l.cost_centre_id ?? "",
        debit_amount: Number(l.debit_amount) > 0 ? l.debit_amount : "",
        credit_amount: Number(l.credit_amount) > 0 ? l.credit_amount : "",
        line_narration: l.line_narration ?? "",
        party_reference: l.party_reference ?? "",
      }))
    );
    setReverseDate(v.posting_date);
  }, []);

  React.useEffect(() => {
    if (!company) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);

    Promise.all([
      apiClient.listLedgers(company.id, { status: "ACTIVE", page: 1, page_size: 100 }),
      apiClient.listCostCentres(company.id),
      voucherId ? apiClient.getVoucher(company.id, voucherId) : Promise.resolve(null),
    ])
      .then(([ledgerRes, ccRes, voucherRes]) => {
        if (!active) return;
        setLedgers(ledgerRes.items);
        setCostCentres(ccRes.filter((c) => c.is_active));
        if (voucherRes) {
          applyVoucherToForm(voucherRes);
        } else {
          setCurrencyCode(company.base_currency);
          if (activeFy) {
            const clamped =
              today >= activeFy.start_date && today <= activeFy.end_date
                ? today
                : activeFy.start_date;
            setVoucherDate(clamped);
            setPostingDate(clamped);
          }
        }
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiClientError ? err.message : "Failed to load voucher data.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [company, activeFy, voucherId, today, applyVoucherToForm]);

  // Exact scaled-integer totals
  const totals = React.useMemo(() => {
    let debit = BigInt(0);
    let credit = BigInt(0);
    let invalidNumber = false;
    for (const line of lines) {
      const dr = parseScaledUnits(line.debit_amount);
      const cr = parseScaledUnits(line.credit_amount);
      if (dr === null || cr === null) {
        invalidNumber = true;
      } else {
        debit += dr;
        credit += cr;
      }
    }
    const diff = debit - credit;
    return {
      debit,
      credit,
      diff,
      invalidNumber,
      isBalanced: !invalidNumber && debit > BigInt(0) && debit === credit,
    };
  }, [lines]);

  const addLine = React.useCallback(() => {
    setLines((prev) => [...prev, emptyLine(prev.length + 1)]);
  }, []);

  const autoBalanceRow = React.useCallback(
    (rowIdx: number) => {
      if (isImmutable) return;
      setLines((prev) => {
        let otherDr = BigInt(0);
        let otherCr = BigInt(0);
        prev.forEach((l, i) => {
          if (i === rowIdx) return;
          otherDr += parseScaledUnits(l.debit_amount) ?? BigInt(0);
          otherCr += parseScaledUnits(l.credit_amount) ?? BigInt(0);
        });
        const diff = otherDr - otherCr;
        if (diff === BigInt(0)) return prev;
        return prev.map((l, i) => {
          if (i !== rowIdx) return l;
          if (diff > BigInt(0)) {
            return { ...l, debit_amount: "", credit_amount: formatScaledUnits(diff) };
          }
          return { ...l, debit_amount: formatScaledUnits(-diff), credit_amount: "" };
        });
      });
    },
    [isImmutable]
  );

  React.useEffect(() => {
    const addCombo = getCombo("voucher-add-line").toLowerCase();
    const balanceCombo = getCombo("voucher-auto-balance").toLowerCase();
    const onKeyDown = (e: KeyboardEvent) => {
      if (isImmutable) return;
      const combo = normalizeShortcutCombo(e)?.toLowerCase();
      if (!combo) return;
      if (combo === addCombo) {
        e.preventDefault();
        addLine();
      } else if (combo === balanceCombo) {
        e.preventDefault();
        autoBalanceRow(Math.min(focusedRowIdx, lines.length - 1));
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isImmutable, addLine, autoBalanceRow, focusedRowIdx, lines.length, getCombo]);

  if (!context) return null;
  if (!company) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-xs text-[var(--lf-ink-muted)]">
          Select or create an active company first.{" "}
          <Link href="/companies" className="font-medium text-[var(--lf-accent)] underline">
            Go to Companies
          </Link>
        </CardContent>
      </Card>
    );
  }

  const ledgersById = new Map(ledgers.map((l) => [l.id, l]));

  const buildLinePayload = () => {
    if (lines.length < 2) {
      throw new Error("At least two posting lines are required.");
    }
    return lines.map((l, idx) => {
      if (!l.ledger_id) {
        throw new Error(`Row ${idx + 1}: Please select a ledger.`);
      }
      const drUnits = parseScaledUnits(l.debit_amount);
      const crUnits = parseScaledUnits(l.credit_amount);
      if (drUnits === null || crUnits === null) {
        throw new Error(`Row ${idx + 1}: Invalid monetary amount.`);
      }
      if ((drUnits > BigInt(0) && crUnits > BigInt(0)) || (drUnits === BigInt(0) && crUnits === BigInt(0))) {
        throw new Error(`Row ${idx + 1}: Enter either a positive Debit or positive Credit.`);
      }
      return {
        ledger_id: l.ledger_id,
        cost_centre_id: l.cost_centre_id || null,
        debit_amount: formatScaledUnits(drUnits),
        credit_amount: formatScaledUnits(crUnits),
        line_narration: l.line_narration.trim() || null,
        party_reference: l.party_reference.trim() || null,
      };
    });
  };

  const saveDraft = async (): Promise<VoucherSummary | null> => {
    setError(null);
    setSuccessMsg(null);
    let linePayload;
    try {
      linePayload = buildLinePayload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid voucher lines.");
      return null;
    }

    setSaving(true);
    try {
      let saved: VoucherSummary;
      if (existingVoucher) {
        saved = await apiClient.updateVoucher(company.id, existingVoucher.id, {
          voucher_type: voucherType,
          voucher_date: voucherDate,
          posting_date: postingDate,
          currency_code: currencyCode,
          exchange_rate: exchangeRate,
          reference_number: referenceNumber.trim() || null,
          reference_date: referenceDate || null,
          narration: narration.trim() || null,
          lines: linePayload,
        });
        applyVoucherToForm(saved);
        setSuccessMsg("Draft voucher updated.");
      } else {
        saved = await apiClient.createVoucher(company.id, {
          financial_year_id: activeFy?.id,
          voucher_type: voucherType,
          voucher_date: voucherDate,
          posting_date: postingDate,
          currency_code: currencyCode,
          exchange_rate: exchangeRate,
          reference_number: referenceNumber.trim() || null,
          reference_date: referenceDate || null,
          narration: narration.trim() || null,
          lines: linePayload,
        });
        applyVoucherToForm(saved);
        setSuccessMsg("Draft voucher saved.");
        router.replace(`/vouchers/${saved.id}`);
      }
      return saved;
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save voucher.");
      return null;
    } finally {
      setSaving(false);
    }
  };

  const handleValidate = async () => {
    const saved = await saveDraft();
    if (!saved) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await apiClient.validateVoucher(company.id, saved.id);
      applyVoucherToForm(updated);
      setSuccessMsg("Voucher validated against all accounting invariants.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Validation failed.");
    } finally {
      setSaving(false);
    }
  };

  const handleApprove = async () => {
    const saved = await saveDraft();
    if (!saved) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await apiClient.approveVoucher(company.id, saved.id);
      applyVoucherToForm(updated);
      setSuccessMsg("Voucher approved and ready to post.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Approval failed.");
    } finally {
      setSaving(false);
    }
  };

  const handleOpenPostConfirm = async () => {
    const saved = await saveDraft();
    if (!saved) return;
    setPostIdempotencyKey(`post-${saved.id}-v${saved.version}-${Date.now()}`);
    setPostConfirmOpen(true);
  };

  const handleConfirmPost = async () => {
    if (!existingVoucher) return;
    setSaving(true);
    setError(null);
    try {
      const posted = await apiClient.postVoucher(
        company.id,
        existingVoucher.id,
        postIdempotencyKey
      );
      applyVoucherToForm(posted);
      setPostConfirmOpen(false);
      setSuccessMsg(`Posted atomically as ${posted.voucher_number}.`);
    } catch (err) {
      setPostConfirmOpen(false);
      setError(err instanceof ApiClientError ? err.message : "Posting failed.");
    } finally {
      setSaving(false);
    }
  };

  const handleConfirmReverse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!existingVoucher) return;
    setSaving(true);
    setError(null);
    try {
      const reversal = await apiClient.reverseVoucher(company.id, existingVoucher.id, {
        reason: reverseReason,
        reversal_date: reverseDate,
        idempotency_key: `rev-${existingVoucher.id}-${Date.now()}`,
      });
      setReverseOpen(false);
      router.push(`/vouchers/${reversal.id}`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Reversal failed.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link href="/vouchers">
            <Button variant="outline" size="sm">
              <ArrowLeft className="h-3.5 w-3.5" />
              Register
            </Button>
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-semibold tracking-tight text-[var(--lf-ink)]">
                {existingVoucher?.voucher_number
                  ? existingVoucher.voucher_number
                  : existingVoucher
                    ? "Draft Voucher"
                    : "New Voucher Entry"}
              </h1>
              {existingVoucher ? (
                <Badge
                  variant={
                    existingVoucher.status === "POSTED"
                      ? "success"
                      : existingVoucher.status === "REVERSED"
                        ? "danger"
                        : existingVoucher.status === "APPROVED"
                          ? "success"
                          : "warning"
                  }
                >
                  {existingVoucher.status}
                </Badge>
              ) : (
                <Badge variant="neutral">NEW DRAFT</Badge>
              )}
              {existingVoucher?.is_reversal ? <Badge variant="warning">REVERSAL</Badge> : null}
            </div>
            <p className="text-xs text-[var(--lf-ink-muted)]">
              {VOUCHER_TYPE_RULES[voucherType]}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!isImmutable && canPost ? (
            <>
              <Button variant="outline" size="sm" disabled={saving} onClick={() => void saveDraft()}>
                <Save className="h-3.5 w-3.5" />
                Save Draft
              </Button>
              <Button variant="secondary" size="sm" disabled={saving} onClick={() => void handleValidate()}>
                <CheckCircle2 className="h-3.5 w-3.5" />
                Validate
              </Button>
              <Button variant="secondary" size="sm" disabled={saving} onClick={() => void handleApprove()}>
                <ShieldCheck className="h-3.5 w-3.5" />
                Approve
              </Button>
              <Button
                size="sm"
                disabled={saving || !totals.isBalanced}
                onClick={() => void handleOpenPostConfirm()}
              >
                <Lock className="h-3.5 w-3.5" />
                Post to GL
              </Button>
            </>
          ) : null}

          {existingVoucher?.status === "POSTED" && canReverse ? (
            <Button variant="danger" size="sm" onClick={() => setReverseOpen(true)}>
              <RotateCcw className="h-3.5 w-3.5" />
              Reverse Voucher
            </Button>
          ) : null}
        </div>
      </div>

      {error ? <Alert variant="error">{error}</Alert> : null}
      {successMsg ? <Alert variant="success">{successMsg}</Alert> : null}

      {existingVoucher?.reversed_voucher_id ? (
        <Alert variant="info">
          This entry is a reversal of{" "}
          <Link
            href={`/vouchers/${existingVoucher.reversed_voucher_id}`}
            className="font-semibold underline"
          >
            original voucher
          </Link>
          . Reason: {existingVoucher.reversal_reason}
        </Alert>
      ) : null}

      {existingVoucher?.reversal_voucher_id ? (
        <Alert variant="error">
          This voucher has been reversed ({existingVoucher.reversal_reason}). View{" "}
          <Link
            href={`/vouchers/${existingVoucher.reversal_voucher_id}`}
            className="font-semibold underline"
          >
            reversal entry
          </Link>
          .
        </Alert>
      ) : null}

      {loading ? (
        <Card>
          <CardContent className="py-10 text-xs text-[var(--lf-ink-muted)]">
            Loading voucher workspace...
          </CardContent>
        </Card>
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Voucher Header</CardTitle>
              <CardDescription>
                Company-local dates and currency basis ({company.code} · {activeFy?.label ?? "Auto FY"})
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3.5">
              <div className="grid gap-3 sm:grid-cols-6">
                <div className="space-y-1 sm:col-span-2">
                  <Label htmlFor="v-type">Voucher Type</Label>
                  <Select
                    id="v-type"
                    disabled={isImmutable}
                    value={voucherType}
                    onChange={(e) => setVoucherType(e.target.value as VoucherType)}
                  >
                    {VOUCHER_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="v-date">Voucher Date</Label>
                  <Input
                    id="v-date"
                    type="date"
                    disabled={isImmutable}
                    value={voucherDate}
                    onChange={(e) => {
                      setVoucherDate(e.target.value);
                      if (!existingVoucher) setPostingDate(e.target.value);
                    }}
                    className="font-mono-tabular"
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="v-pdate">Posting Date</Label>
                  <Input
                    id="v-pdate"
                    type="date"
                    disabled={isImmutable}
                    value={postingDate}
                    onChange={(e) => setPostingDate(e.target.value)}
                    className="font-mono-tabular"
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="v-cur">Currency</Label>
                  <Input
                    id="v-cur"
                    maxLength={3}
                    disabled={isImmutable}
                    value={currencyCode}
                    onChange={(e) => setCurrencyCode(e.target.value.toUpperCase())}
                    className="font-mono-tabular uppercase"
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="v-rate">FX Rate</Label>
                  <Input
                    id="v-rate"
                    disabled={isImmutable}
                    value={exchangeRate}
                    onChange={(e) => setExchangeRate(e.target.value)}
                    className="font-mono-tabular"
                  />
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-4">
                <div className="space-y-1">
                  <Label htmlFor="v-ref">Reference / Bill #</Label>
                  <Input
                    id="v-ref"
                    disabled={isImmutable}
                    value={referenceNumber}
                    onChange={(e) => setReferenceNumber(e.target.value)}
                    placeholder="INV-2026-041"
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="v-ref-date">Reference Date</Label>
                  <Input
                    id="v-ref-date"
                    type="date"
                    disabled={isImmutable}
                    value={referenceDate}
                    onChange={(e) => setReferenceDate(e.target.value)}
                    className="font-mono-tabular"
                  />
                </div>
                <div className="space-y-1 sm:col-span-2">
                  <Label htmlFor="v-narr">Narration</Label>
                  <Input
                    id="v-narr"
                    disabled={isImmutable}
                    value={narration}
                    onChange={(e) => setNarration(e.target.value)}
                    placeholder="Being entry recorded for..."
                  />
                </div>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 space-y-0">
              <div>
                <CardTitle>Posting Lines ({lines.length})</CardTitle>
                <CardDescription>
                  Use <kbd className="rounded border px-1 font-mono-tabular">Ctrl+Enter</kbd> to add a row,{" "}
                  <kbd className="rounded border px-1 font-mono-tabular">Alt+B</kbd> to auto-balance focused row.
                </CardDescription>
              </div>
              {!isImmutable ? (
                <Button size="sm" variant="outline" onClick={addLine}>
                  <Plus className="h-3.5 w-3.5" />
                  Add Row
                </Button>
              ) : null}
            </CardHeader>
            <CardContent className="p-0">
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>#</Th>
                    <Th className="min-w-[260px]">Ledger</Th>
                    <Th>Cost Centre</Th>
                    <Th className="w-36 text-right">Debit ({currencyCode})</Th>
                    <Th className="w-36 text-right">Credit ({currencyCode})</Th>
                    <Th>Line Narration</Th>
                    {!isImmutable ? <Th className="text-right">Row</Th> : null}
                  </tr>
                </TableHead>
                <TableBody>
                  {lines.map((line, idx) => {
                    const selectedLedger = ledgersById.get(line.ledger_id);
                    return (
                      <tr
                        key={line.key}
                        onFocus={() => setFocusedRowIdx(idx)}
                        className="hover:bg-[var(--lf-surface-muted)]/35"
                      >
                        <Td className="font-mono-tabular text-[var(--lf-ink-muted)]">
                          {idx + 1}
                        </Td>
                        <Td>
                          <LedgerAutocomplete
                            ledgers={ledgers}
                            value={line.ledger_id}
                            disabled={isImmutable}
                            ariaLabel={`Ledger for line ${idx + 1}`}
                            onChange={(ledgerId) =>
                              setLines((prev) =>
                                prev.map((l, i) =>
                                  i === idx ? { ...l, ledger_id: ledgerId, cost_centre_id: "" } : l
                                )
                              )
                            }
                          />
                        </Td>
                        <Td>
                          <Select
                            aria-label={`Cost centre for line ${idx + 1}`}
                            disabled={isImmutable || !selectedLedger?.allow_cost_centre}
                            value={line.cost_centre_id}
                            onChange={(e) =>
                              setLines((prev) =>
                                prev.map((l, i) =>
                                  i === idx ? { ...l, cost_centre_id: e.target.value } : l
                                )
                              )
                            }
                            className="h-8 w-36 text-xs"
                          >
                            <option value="">
                              {selectedLedger?.allow_cost_centre ? "None" : "N/A"}
                            </option>
                            {costCentres.map((cc) => (
                              <option key={cc.id} value={cc.id}>
                                {cc.code} — {cc.name}
                              </option>
                            ))}
                          </Select>
                        </Td>
                        <Td>
                          <Input
                            aria-label={`Debit amount line ${idx + 1}`}
                            disabled={isImmutable}
                            value={line.debit_amount}
                            placeholder="0.00"
                            onChange={(e) => {
                              const val = e.target.value;
                              setLines((prev) =>
                                prev.map((l, i) =>
                                  i === idx
                                    ? {
                                        ...l,
                                        debit_amount: val,
                                        credit_amount: val.trim() ? "" : l.credit_amount,
                                      }
                                    : l
                                )
                              );
                            }}
                            className="h-8 text-right font-mono-tabular text-xs"
                          />
                        </Td>
                        <Td>
                          <Input
                            aria-label={`Credit amount line ${idx + 1}`}
                            disabled={isImmutable}
                            value={line.credit_amount}
                            placeholder="0.00"
                            onChange={(e) => {
                              const val = e.target.value;
                              setLines((prev) =>
                                prev.map((l, i) =>
                                  i === idx
                                    ? {
                                        ...l,
                                        credit_amount: val,
                                        debit_amount: val.trim() ? "" : l.debit_amount,
                                      }
                                    : l
                                )
                              );
                            }}
                            className="h-8 text-right font-mono-tabular text-xs"
                          />
                        </Td>
                        <Td>
                          <Input
                            aria-label={`Narration line ${idx + 1}`}
                            disabled={isImmutable}
                            value={line.line_narration}
                            onChange={(e) =>
                              setLines((prev) =>
                                prev.map((l, i) =>
                                  i === idx ? { ...l, line_narration: e.target.value } : l
                                )
                              )
                            }
                            className="h-8 text-xs"
                          />
                        </Td>
                        {!isImmutable ? (
                          <Td className="text-right">
                            <div className="inline-flex items-center gap-1">
                              <Button
                                type="button"
                                size="icon"
                                variant="ghost"
                                title="Auto-balance row (Alt+B)"
                                onClick={() => autoBalanceRow(idx)}
                              >
                                <Sparkles className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                type="button"
                                size="icon"
                                variant="ghost"
                                disabled={lines.length <= 2}
                                title="Remove line"
                                onClick={() =>
                                  setLines((prev) => prev.filter((_, i) => i !== idx))
                                }
                              >
                                <Trash2 className="h-3.5 w-3.5 text-[var(--lf-danger)]" />
                              </Button>
                            </div>
                          </Td>
                        ) : null}
                      </tr>
                    );
                  })}
                </TableBody>
              </DataTable>

              <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/50 px-4 py-3 text-xs">
                <div className="flex items-center gap-2">
                  <Badge variant={totals.isBalanced ? "success" : "warning"}>
                    {totals.isBalanced ? "BALANCED" : "UNBALANCED"}
                  </Badge>
                  {totals.diff !== BigInt(0) ? (
                    <span className="font-mono-tabular text-[var(--lf-warning)]">
                      Difference: {formatDecimalDisplay(formatScaledUnits(totals.diff < BigInt(0) ? -totals.diff : totals.diff), currencyCode)}
                    </span>
                  ) : null}
                </div>
                <div className="flex items-center gap-6 font-mono-tabular">
                  <div>
                    <span className="text-[var(--lf-ink-muted)]">Total Debit: </span>
                    <span className="font-semibold">
                      {currencyCode} {formatDecimalDisplay(formatScaledUnits(totals.debit), currencyCode)}
                    </span>
                  </div>
                  <div>
                    <span className="text-[var(--lf-ink-muted)]">Total Credit: </span>
                    <span className="font-semibold">
                      {currencyCode} {formatDecimalDisplay(formatScaledUnits(totals.credit), currencyCode)}
                    </span>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          {existingVoucher && existingVoucher.journal_entries.length > 0 ? (
            <Card>
              <CardHeader>
                <CardTitle>Posted General Ledger Entries (Immutable)</CardTitle>
                <CardDescription>
                  Committed atomically under voucher {existingVoucher.voucher_number}
                </CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                <DataTable>
                  <TableHead>
                    <tr>
                      <Th>Entry Date</Th>
                      <Th>Ledger</Th>
                      <Th className="text-right">Tx Debit</Th>
                      <Th className="text-right">Tx Credit</Th>
                      <Th className="text-right">Base Debit ({company.base_currency})</Th>
                      <Th className="text-right">Base Credit ({company.base_currency})</Th>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {existingVoucher.journal_entries.map((je) => (
                      <tr key={je.id}>
                        <Td className="font-mono-tabular">{je.entry_date}</Td>
                        <Td>
                          <span className="font-mono-tabular font-semibold">{je.ledger_code}</span>{" "}
                          — {je.ledger_name}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {Number(je.debit_amount) > 0
                            ? formatDecimalDisplay(je.debit_amount, je.currency_code)
                            : "—"}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {Number(je.credit_amount) > 0
                            ? formatDecimalDisplay(je.credit_amount, je.currency_code)
                            : "—"}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {Number(je.base_debit_amount) > 0
                            ? formatDecimalDisplay(je.base_debit_amount, company.base_currency)
                            : "—"}
                        </Td>
                        <Td className="text-right font-mono-tabular">
                          {Number(je.base_credit_amount) > 0
                            ? formatDecimalDisplay(je.base_credit_amount, company.base_currency)
                            : "—"}
                        </Td>
                      </tr>
                    ))}
                  </TableBody>
                </DataTable>
              </CardContent>
            </Card>
          ) : null}
        </>
      )}

      <Dialog
        open={postConfirmOpen}
        onClose={() => setPostConfirmOpen(false)}
        title="Confirm Atomic General Ledger Posting"
        description="Once posted, voucher lines become immutable. Future corrections require a documented reversal."
      >
        <div className="space-y-3 text-xs">
          <div className="rounded-md border border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/50 p-3 space-y-1">
            <div>
              <span className="text-[var(--lf-ink-muted)]">Type:</span>{" "}
              <span className="font-semibold">{voucherType}</span>
            </div>
            <div>
              <span className="text-[var(--lf-ink-muted)]">Posting Date:</span>{" "}
              <span className="font-mono-tabular">{postingDate}</span>
            </div>
            <div>
              <span className="text-[var(--lf-ink-muted)]">Total Debits / Credits:</span>{" "}
              <span className="font-mono-tabular font-semibold">
                {currencyCode} {formatDecimalDisplay(formatScaledUnits(totals.debit), currencyCode)}
              </span>
            </div>
            <div className="truncate font-mono-tabular text-[11px] text-[var(--lf-ink-subtle)]">
              Idempotency-Key: {postIdempotencyKey}
            </div>
          </div>

          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setPostConfirmOpen(false)}>
              Cancel
            </Button>
            <Button disabled={saving} onClick={() => void handleConfirmPost()}>
              {saving ? "Posting..." : "Confirm & Post"}
            </Button>
          </div>
        </div>
      </Dialog>

      <Dialog
        open={reverseOpen}
        onClose={() => setReverseOpen(false)}
        title="Reverse Posted Voucher"
        description="Creates an immutable mirror reversal voucher and marks this voucher REVERSED."
      >
        <form onSubmit={handleConfirmReverse} className="space-y-3.5">
          <div className="space-y-1">
            <Label htmlFor="rev-date">Reversal Posting Date *</Label>
            <Input
              id="rev-date"
              type="date"
              required
              value={reverseDate}
              onChange={(e) => setReverseDate(e.target.value)}
              className="font-mono-tabular"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="rev-reason">Audit Reason *</Label>
            <Input
              id="rev-reason"
              required
              minLength={3}
              value={reverseReason}
              onChange={(e) => setReverseReason(e.target.value)}
              placeholder="Duplicate entry / Incorrect party ledger selected"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setReverseOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="danger" disabled={saving}>
              {saving ? "Reversing..." : "Confirm Reversal"}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
