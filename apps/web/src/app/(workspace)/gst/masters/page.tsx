"use client";

import * as React from "react";
import { ShieldCheck, Plus, Save, CheckCircle2, AlertTriangle } from "lucide-react";
import {
  INDIAN_STATE_CODES,
  validateGstin,
  validatePan,
  type GstCompanySettings,
  type GstParty,
  type GstPartyType,
  type GstRegistrationType,
  type GstSupplyType,
  type GstTaxRule,
  type HsnSacCode,
  type LedgerSummary,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

const REGISTRATION_TYPES: Array<{ value: GstRegistrationType; label: string }> = [
  { value: "REGULAR", label: "Regular Taxpayer" },
  { value: "COMPOSITION", label: "Composition Scheme" },
  { value: "UNREGISTERED", label: "Unregistered / Consumer" },
  { value: "SEZ_WITH_PAY", label: "SEZ (With Payment of Tax)" },
  { value: "SEZ_WITHOUT_PAY", label: "SEZ (Without Payment / LUT)" },
  { value: "OVERSEAS", label: "Overseas / Export" },
  { value: "DEEMED_EXPORT", label: "Deemed Export" },
];

export default function GstMastersPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const canConfigure = hasPermission("tax:configure");
  const canWriteLedger = hasPermission("ledger:write");

  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [parties, setParties] = React.useState<GstParty[]>([]);
  const [hsnCodes, setHsnCodes] = React.useState<HsnSacCode[]>([]);
  const [taxRules, setTaxRules] = React.useState<GstTaxRule[]>([]);

  // Company GST Settings state
  const [gstin, setGstin] = React.useState("");
  const [stateCode, setStateCode] = React.useState("27");
  const [registrationType, setRegistrationType] = React.useState<GstRegistrationType>("REGULAR");
  const [outputCgstLedgerId, setOutputCgstLedgerId] = React.useState("");
  const [outputSgstLedgerId, setOutputSgstLedgerId] = React.useState("");
  const [outputIgstLedgerId, setOutputIgstLedgerId] = React.useState("");
  const [outputCessLedgerId, setOutputCessLedgerId] = React.useState("");
  const [inputCgstLedgerId, setInputCgstLedgerId] = React.useState("");
  const [inputSgstLedgerId, setInputSgstLedgerId] = React.useState("");
  const [inputIgstLedgerId, setInputIgstLedgerId] = React.useState("");
  const [inputCessLedgerId, setInputCessLedgerId] = React.useState("");
  const [rcmCgstLedgerId, setRcmCgstLedgerId] = React.useState("");
  const [rcmSgstLedgerId, setRcmSgstLedgerId] = React.useState("");
  const [rcmIgstLedgerId, setRcmIgstLedgerId] = React.useState("");
  const [rcmCessLedgerId, setRcmCessLedgerId] = React.useState("");
  const [roundOffLedgerId, setRoundOffLedgerId] = React.useState("");
  const [eInvoiceNote, setEInvoiceNote] = React.useState("");
  const [ewayBillNote, setEwayBillNote] = React.useState("");
  const [verificationStatus, setVerificationStatus] = React.useState<
    "UNVERIFIED_USER_CONFIGURED" | "VERIFIED_BY_PRACTITIONER"
  >("UNVERIFIED_USER_CONFIGURED");
  const [verifiedByNote, setVerifiedByNote] = React.useState("");
  const [savingSettings, setSavingSettings] = React.useState(false);

  // Party Master form state
  const [partyLedgerId, setPartyLedgerId] = React.useState("");
  const [partyType, setPartyType] = React.useState<GstPartyType>("CUSTOMER");
  const [partyCode, setPartyCode] = React.useState("");
  const [partyLegalName, setPartyLegalName] = React.useState("");
  const [partyTradeName, setPartyTradeName] = React.useState("");
  const [partyRegType, setPartyRegType] = React.useState<GstRegistrationType>("REGULAR");
  const [partyGstin, setPartyGstin] = React.useState("");
  const [partyPan, setPartyPan] = React.useState("");
  const [partyStateCode, setPartyStateCode] = React.useState("27");
  const [partyAddress, setPartyAddress] = React.useState("");
  const [savingParty, setSavingParty] = React.useState(false);

  // HSN/SAC form state
  const [hsnCode, setHsnCode] = React.useState("");
  const [hsnSupplyType, setHsnSupplyType] = React.useState<GstSupplyType>("GOODS");
  const [hsnDesc, setHsnDesc] = React.useState("");
  const [hsnUqc, setHsnUqc] = React.useState("NOS");
  const [savingHsn, setSavingHsn] = React.useState(false);

  // Versioned Tax Rule form state
  const [ruleCode, setRuleCode] = React.useState("");
  const [ruleVersion, setRuleVersion] = React.useState("1");
  const [ruleHsnId, setRuleHsnId] = React.useState("");
  const [ruleSupplyType, setRuleSupplyType] = React.useState<"GOODS" | "SERVICES" | "ALL">("ALL");
  const [ruleTaxability, setRuleTaxability] = React.useState<
    "TAXABLE" | "EXEMPT" | "NIL_RATED" | "NON_GST"
  >("TAXABLE");
  const [ruleCgst, setRuleCgst] = React.useState("9.0000");
  const [ruleSgst, setRuleSgst] = React.useState("9.0000");
  const [ruleIgst, setRuleIgst] = React.useState("18.0000");
  const [ruleCess, setRuleCess] = React.useState("0.0000");
  const [ruleRcmDefault, setRuleRcmDefault] = React.useState(false);
  const [ruleItcDefault, setRuleItcDefault] = React.useState(true);
  const [ruleEffectiveFrom, setRuleEffectiveFrom] = React.useState(
    context?.active_financial_year?.start_date ?? "2026-04-01"
  );
  const [ruleEffectiveTo, setRuleEffectiveTo] = React.useState("");
  const [ruleNotificationRef, setRuleNotificationRef] = React.useState("");
  const [ruleVerifStatus, setRuleVerifStatus] = React.useState<
    "PENDING_VERIFICATION" | "VERIFIED"
  >("PENDING_VERIFICATION");
  const [savingRule, setSavingRule] = React.useState(false);

  const hydrateSettings = React.useCallback((settings: GstCompanySettings) => {
    setGstin(settings.gstin ?? "");
    setStateCode(settings.state_code ?? "27");
    setRegistrationType(settings.registration_type);
    setOutputCgstLedgerId(settings.output_cgst_ledger_id ?? "");
    setOutputSgstLedgerId(settings.output_sgst_ledger_id ?? "");
    setOutputIgstLedgerId(settings.output_igst_ledger_id ?? "");
    setOutputCessLedgerId(settings.output_cess_ledger_id ?? "");
    setInputCgstLedgerId(settings.input_cgst_ledger_id ?? "");
    setInputSgstLedgerId(settings.input_sgst_ledger_id ?? "");
    setInputIgstLedgerId(settings.input_igst_ledger_id ?? "");
    setInputCessLedgerId(settings.input_cess_ledger_id ?? "");
    setRcmCgstLedgerId(settings.rcm_cgst_payable_ledger_id ?? "");
    setRcmSgstLedgerId(settings.rcm_sgst_payable_ledger_id ?? "");
    setRcmIgstLedgerId(settings.rcm_igst_payable_ledger_id ?? "");
    setRcmCessLedgerId(settings.rcm_cess_payable_ledger_id ?? "");
    setRoundOffLedgerId(settings.round_off_ledger_id ?? "");
    setEInvoiceNote(settings.e_invoice_threshold_note ?? "");
    setEwayBillNote(settings.eway_bill_threshold_note ?? "");
    setVerificationStatus(
      settings.rule_verification_status === "VERIFIED_BY_PRACTITIONER"
        ? "VERIFIED_BY_PRACTITIONER"
        : "UNVERIFIED_USER_CONFIGURED"
    );
    setVerifiedByNote(settings.verified_by_note ?? "");
  }, []);

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setLoading(true);
    setError(null);
    try {
      const [settingsRes, ledgerPage, partyList, hsnList, ruleList] = await Promise.all([
        apiClient.getGstSettings(companyId),
        apiClient.listLedgers(companyId, { page: 1, page_size: 200, status: "ACTIVE" }),
        apiClient.listGstParties(companyId),
        apiClient.listHsnSac(companyId),
        apiClient.listTaxRules(companyId),
      ]);
      hydrateSettings(settingsRes);
      setLedgers(ledgerPage.items);
      setParties(partyList);
      setHsnCodes(hsnList);
      setTaxRules(ruleList);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to load GST configuration."
      );
    } finally {
      setLoading(false);
    }
  }, [companyId, hydrateSettings]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const companyGstinCheck = React.useMemo(() => {
    if (!gstin.trim()) return null;
    return validateGstin(gstin);
  }, [gstin]);

  const partyGstinCheck = React.useMemo(() => {
    if (!partyGstin.trim()) return null;
    return validateGstin(partyGstin);
  }, [partyGstin]);

  const partyPanValid = React.useMemo(() => {
    if (!partyPan.trim()) return null;
    return validatePan(partyPan);
  }, [partyPan]);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canConfigure) return;
    setSavingSettings(true);
    setError(null);
    setNotice(null);
    try {
      const saved = await apiClient.upsertGstSettings(companyId, {
        gstin: gstin.trim() || null,
        state_code: stateCode || null,
        registration_type: registrationType,
        output_cgst_ledger_id: outputCgstLedgerId || null,
        output_sgst_ledger_id: outputSgstLedgerId || null,
        output_igst_ledger_id: outputIgstLedgerId || null,
        output_cess_ledger_id: outputCessLedgerId || null,
        input_cgst_ledger_id: inputCgstLedgerId || null,
        input_sgst_ledger_id: inputSgstLedgerId || null,
        input_igst_ledger_id: inputIgstLedgerId || null,
        input_cess_ledger_id: inputCessLedgerId || null,
        rcm_cgst_payable_ledger_id: rcmCgstLedgerId || null,
        rcm_sgst_payable_ledger_id: rcmSgstLedgerId || null,
        rcm_igst_payable_ledger_id: rcmIgstLedgerId || null,
        rcm_cess_payable_ledger_id: rcmCessLedgerId || null,
        round_off_ledger_id: roundOffLedgerId || null,
        e_invoice_threshold_note: eInvoiceNote.trim() || null,
        eway_bill_threshold_note: ewayBillNote.trim() || null,
        rule_verification_status: verificationStatus,
        verified_by_note: verifiedByNote.trim() || null,
      });
      hydrateSettings(saved);
      setNotice("Company GST settings and statutory ledger mappings saved.");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to update company GST settings."
      );
    } finally {
      setSavingSettings(false);
    }
  };

  const handleCreateParty = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canWriteLedger) return;
    setSavingParty(true);
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createGstParty(companyId, {
        ledger_id: partyLedgerId,
        party_type: partyType,
        code: partyCode.trim().toUpperCase(),
        legal_name: partyLegalName.trim(),
        trade_name: partyTradeName.trim() || null,
        registration_type: partyRegType,
        gstin: partyGstin.trim() || null,
        pan: partyPan.trim() || null,
        state_code: partyStateCode || null,
        billing_address: partyAddress.trim() || null,
      });
      setParties((prev) => [created, ...prev]);
      setPartyCode("");
      setPartyLegalName("");
      setPartyTradeName("");
      setPartyGstin("");
      setPartyPan("");
      setPartyAddress("");
      setNotice(`GST Party ${created.code} (${created.legal_name}) created.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create GST party.");
    } finally {
      setSavingParty(false);
    }
  };

  const handleCreateHsn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canConfigure) return;
    setSavingHsn(true);
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createHsnSac(companyId, {
        code: hsnCode.trim(),
        supply_type: hsnSupplyType,
        description: hsnDesc.trim(),
        uqc: hsnUqc.trim().toUpperCase(),
      });
      setHsnCodes((prev) => [...prev, created]);
      setHsnCode("");
      setHsnDesc("");
      setNotice(`HSN/SAC ${created.code} created.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create HSN/SAC code.");
    } finally {
      setSavingHsn(false);
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canConfigure) return;
    setSavingRule(true);
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createTaxRule(companyId, {
        rule_code: ruleCode.trim().toUpperCase(),
        version: Number(ruleVersion) || 1,
        hsn_sac_id: ruleHsnId || null,
        supply_type: ruleSupplyType,
        taxability: ruleTaxability,
        cgst_rate: ruleCgst.trim(),
        sgst_rate: ruleSgst.trim(),
        igst_rate: ruleIgst.trim(),
        cess_rate: ruleCess.trim(),
        is_reverse_charge_default: ruleRcmDefault,
        itc_eligible_default: ruleItcDefault,
        effective_from: ruleEffectiveFrom,
        effective_to: ruleEffectiveTo || null,
        notification_reference: ruleNotificationRef.trim() || null,
        verification_status: ruleVerifStatus,
      });
      setTaxRules((prev) => [created, ...prev]);
      setRuleCode("");
      setRuleNotificationRef("");
      setNotice(`Versioned Tax Rule ${created.rule_code} v${created.version} created.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create tax rule.");
    } finally {
      setSavingRule(false);
    }
  };

  const ledgerOptions = (
    <>
      <option value="">-- Select Ledger --</option>
      {ledgers.map((l) => (
        <option key={l.id} value={l.id}>
          {l.code} — {l.name} ({l.ledger_type})
        </option>
      ))}
    </>
  );

  if (!companyId) {
    return (
      <Alert variant="info" title="No active company selected">
        Select or create a company first to configure Indian GST settings and masters.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-[var(--lf-ink)]">
            Indian GST Setup, Parties & Versioned Tax Rules
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Configure GSTIN, statutory Output/Input/RCM ledgers, Customer & Supplier masters,
            HSN/SAC codes, and effective-dated CGST/SGST/IGST/Cess tax rules.
          </p>
        </div>
        <Badge
          variant={
            verificationStatus === "VERIFIED_BY_PRACTITIONER" ? "success" : "warning"
          }
        >
          <ShieldCheck className="h-3.5 w-3.5" />
          {verificationStatus === "VERIFIED_BY_PRACTITIONER"
            ? "Verified by Practitioner"
            : "Requires Statutory Verification"}
        </Badge>
      </div>

      <Alert variant="info" title="Official Statutory Verification Notice">
        LedgerForge does not hardcode current Indian GST slabs, turnover thresholds (e-invoice /
        e-way bill / composition), or CBIC exemptions. Verify every HSN/SAC rate, reverse charge
        eligibility, and threshold against official CBIC notifications and GST Council circulars
        prior to filing.
      </Alert>

      {error ? <Alert variant="error" title="GST Configuration Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Updated">{notice}</Alert> : null}

      {/* 1. Company GST Settings */}
      <Card>
        <CardHeader>
          <CardTitle>Company GST Registration & GL Ledger Mappings</CardTitle>
          <CardDescription>
            GST invoices post atomically to the General Ledger using these mapped Output, Input,
            RCM Payable, and Round-off ledgers.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveSettings} className="space-y-4">
            <div className="grid gap-4 md:grid-cols-3">
              <div>
                <Label htmlFor="company-reg-type">Registration Type</Label>
                <Select
                  id="company-reg-type"
                  value={registrationType}
                  onChange={(e) => setRegistrationType(e.target.value as GstRegistrationType)}
                  disabled={!canConfigure || loading}
                >
                  {REGISTRATION_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="company-gstin">Company GSTIN (15-char)</Label>
                <Input
                  id="company-gstin"
                  value={gstin}
                  maxLength={15}
                  placeholder="27AAACL1234F1Z5"
                  onChange={(e) => {
                    const next = e.target.value.toUpperCase();
                    setGstin(next);
                    const check = validateGstin(next);
                    if (check.valid && check.stateCode) {
                      setStateCode(check.stateCode);
                    }
                  }}
                  disabled={!canConfigure || loading}
                />
                {companyGstinCheck ? (
                  <p
                    className={`mt-1 flex items-center gap-1 text-[11px] ${
                      companyGstinCheck.valid
                        ? "text-[var(--lf-accent)]"
                        : "text-[var(--lf-danger)]"
                    }`}
                  >
                    {companyGstinCheck.valid ? (
                      <>
                        <CheckCircle2 className="h-3 w-3" /> Valid GSTIN (State{" "}
                        {companyGstinCheck.stateCode}, PAN {companyGstinCheck.pan})
                      </>
                    ) : (
                      <>
                        <AlertTriangle className="h-3 w-3" /> {companyGstinCheck.reason}
                      </>
                    )}
                  </p>
                ) : null}
              </div>
              <div>
                <Label htmlFor="company-state">Principal Place State</Label>
                <Select
                  id="company-state"
                  value={stateCode}
                  onChange={(e) => setStateCode(e.target.value)}
                  disabled={!canConfigure || loading}
                >
                  {INDIAN_STATE_CODES.map((s) => (
                    <option key={s.code} value={s.code}>
                      {s.code} — {s.name}
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-4">
              <div>
                <Label htmlFor="out-cgst">Output CGST Ledger</Label>
                <Select
                  id="out-cgst"
                  value={outputCgstLedgerId}
                  onChange={(e) => setOutputCgstLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>
              <div>
                <Label htmlFor="out-sgst">Output SGST Ledger</Label>
                <Select
                  id="out-sgst"
                  value={outputSgstLedgerId}
                  onChange={(e) => setOutputSgstLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>
              <div>
                <Label htmlFor="out-igst">Output IGST Ledger</Label>
                <Select
                  id="out-igst"
                  value={outputIgstLedgerId}
                  onChange={(e) => setOutputIgstLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>
              <div>
                <Label htmlFor="out-cess">Output Cess Ledger</Label>
                <Select
                  id="out-cess"
                  value={outputCessLedgerId}
                  onChange={(e) => setOutputCessLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>

              <div>
                <Label htmlFor="in-cgst">Input ITC CGST Ledger</Label>
                <Select
                  id="in-cgst"
                  value={inputCgstLedgerId}
                  onChange={(e) => setInputCgstLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>
              <div>
                <Label htmlFor="in-sgst">Input ITC SGST Ledger</Label>
                <Select
                  id="in-sgst"
                  value={inputSgstLedgerId}
                  onChange={(e) => setInputSgstLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>
              <div>
                <Label htmlFor="in-igst">Input ITC IGST Ledger</Label>
                <Select
                  id="in-igst"
                  value={inputIgstLedgerId}
                  onChange={(e) => setInputIgstLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>
              <div>
                <Label htmlFor="in-cess">Input ITC Cess Ledger</Label>
                <Select
                  id="in-cess"
                  value={inputCessLedgerId}
                  onChange={(e) => setInputCessLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>

              <div>
                <Label htmlFor="rcm-cgst">RCM CGST Payable Ledger</Label>
                <Select
                  id="rcm-cgst"
                  value={rcmCgstLedgerId}
                  onChange={(e) => setRcmCgstLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>
              <div>
                <Label htmlFor="rcm-sgst">RCM SGST Payable Ledger</Label>
                <Select
                  id="rcm-sgst"
                  value={rcmSgstLedgerId}
                  onChange={(e) => setRcmSgstLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>
              <div>
                <Label htmlFor="rcm-igst">RCM IGST Payable Ledger</Label>
                <Select
                  id="rcm-igst"
                  value={rcmIgstLedgerId}
                  onChange={(e) => setRcmIgstLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>
              <div>
                <Label htmlFor="round-off-ledger">Invoice Round-Off Ledger</Label>
                <Select
                  id="round-off-ledger"
                  value={roundOffLedgerId}
                  onChange={(e) => setRoundOffLedgerId(e.target.value)}
                  disabled={!canConfigure}
                >
                  {ledgerOptions}
                </Select>
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-3">
              <div>
                <Label htmlFor="einv-note">E-Invoice Applicability Note (Verify CBIC)</Label>
                <Input
                  id="einv-note"
                  value={eInvoiceNote}
                  placeholder="Verify current aggregate turnover threshold before enabling IRP"
                  onChange={(e) => setEInvoiceNote(e.target.value)}
                  disabled={!canConfigure}
                />
              </div>
              <div>
                <Label htmlFor="ewb-note">E-Way Bill Threshold Note (Verify State/Central)</Label>
                <Input
                  id="ewb-note"
                  value={ewayBillNote}
                  placeholder="Verify consignment value & state exemptions"
                  onChange={(e) => setEwayBillNote(e.target.value)}
                  disabled={!canConfigure}
                />
              </div>
              <div>
                <Label htmlFor="verif-status">Rule Verification Sign-Off</Label>
                <Select
                  id="verif-status"
                  value={verificationStatus}
                  onChange={(e) =>
                    setVerificationStatus(
                      e.target.value as
                        | "UNVERIFIED_USER_CONFIGURED"
                        | "VERIFIED_BY_PRACTITIONER"
                    )
                  }
                  disabled={!canConfigure}
                >
                  <option value="UNVERIFIED_USER_CONFIGURED">
                    Unverified (User Configured)
                  </option>
                  <option value="VERIFIED_BY_PRACTITIONER">
                    Verified by Chartered Accountant / Tax Practitioner
                  </option>
                </Select>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex-1 min-w-[240px]">
                <Label htmlFor="verified-by-note">Practitioner / Notification Sign-off Note</Label>
                <Input
                  id="verified-by-note"
                  value={verifiedByNote}
                  placeholder="e.g., Reviewed against CBIC notifications on 2026-04-01"
                  onChange={(e) => setVerifiedByNote(e.target.value)}
                  disabled={!canConfigure}
                />
              </div>
              <Button type="submit" disabled={!canConfigure || savingSettings} className="mt-5">
                <Save className="h-3.5 w-3.5" />
                {savingSettings ? "Saving..." : "Save GST Settings"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* 2. Customer & Supplier GST Masters */}
      <Card>
        <CardHeader>
          <CardTitle>Customer & Supplier GST Masters</CardTitle>
          <CardDescription>
            Link Sundry Debtor / Creditor ledgers to counterparty GSTIN, PAN, registration type,
            and state code for Place of Supply determination.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <form onSubmit={handleCreateParty} className="grid gap-3 md:grid-cols-4">
            <div>
              <Label htmlFor="party-ledger">Accounting Ledger</Label>
              <Select
                id="party-ledger"
                required
                value={partyLedgerId}
                onChange={(e) => setPartyLedgerId(e.target.value)}
                disabled={!canWriteLedger}
              >
                {ledgerOptions}
              </Select>
            </div>
            <div>
              <Label htmlFor="party-type">Party Role</Label>
              <Select
                id="party-type"
                value={partyType}
                onChange={(e) => setPartyType(e.target.value as GstPartyType)}
                disabled={!canWriteLedger}
              >
                <option value="CUSTOMER">Customer (Debtor)</option>
                <option value="SUPPLIER">Supplier (Creditor)</option>
                <option value="BOTH">Both</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="party-code">Party Code</Label>
              <Input
                id="party-code"
                required
                value={partyCode}
                placeholder="CUST-MH-01"
                onChange={(e) => setPartyCode(e.target.value.toUpperCase())}
                disabled={!canWriteLedger}
              />
            </div>
            <div>
              <Label htmlFor="party-legal">Legal Name</Label>
              <Input
                id="party-legal"
                required
                value={partyLegalName}
                placeholder="Apex Manufacturing Pvt Ltd"
                onChange={(e) => setPartyLegalName(e.target.value)}
                disabled={!canWriteLedger}
              />
            </div>
            <div>
              <Label htmlFor="party-reg">Registration Type</Label>
              <Select
                id="party-reg"
                value={partyRegType}
                onChange={(e) => setPartyRegType(e.target.value as GstRegistrationType)}
                disabled={!canWriteLedger}
              >
                {REGISTRATION_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="party-gstin">GSTIN</Label>
              <Input
                id="party-gstin"
                value={partyGstin}
                maxLength={15}
                placeholder="27AABCU9603R1ZM"
                onChange={(e) => {
                  const val = e.target.value.toUpperCase();
                  setPartyGstin(val);
                  const res = validateGstin(val);
                  if (res.valid) {
                    if (res.stateCode) setPartyStateCode(res.stateCode);
                    if (res.pan) setPartyPan(res.pan);
                  }
                }}
                disabled={!canWriteLedger}
              />
              {partyGstinCheck ? (
                <p
                  className={`mt-1 text-[11px] ${
                    partyGstinCheck.valid
                      ? "text-[var(--lf-accent)]"
                      : "text-[var(--lf-danger)]"
                  }`}
                >
                  {partyGstinCheck.valid
                    ? `Checksum OK (${partyGstinCheck.stateCode})`
                    : partyGstinCheck.reason}
                </p>
              ) : null}
            </div>
            <div>
              <Label htmlFor="party-pan">PAN (10-char)</Label>
              <Input
                id="party-pan"
                value={partyPan}
                maxLength={10}
                placeholder="AABCU9603R"
                onChange={(e) => setPartyPan(e.target.value.toUpperCase())}
                disabled={!canWriteLedger}
              />
              {partyPanValid !== null ? (
                <p
                  className={`mt-1 text-[11px] ${
                    partyPanValid ? "text-[var(--lf-accent)]" : "text-[var(--lf-danger)]"
                  }`}
                >
                  {partyPanValid ? "Valid PAN format" : "Invalid PAN format (AAAAA9999A)"}
                </p>
              ) : null}
            </div>
            <div>
              <Label htmlFor="party-state">State Code</Label>
              <Select
                id="party-state"
                value={partyStateCode}
                onChange={(e) => setPartyStateCode(e.target.value)}
                disabled={!canWriteLedger}
              >
                {INDIAN_STATE_CODES.map((s) => (
                  <option key={s.code} value={s.code}>
                    {s.code} — {s.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="md:col-span-2">
              <Label htmlFor="party-trade">Trade Name (Optional)</Label>
              <Input
                id="party-trade"
                value={partyTradeName}
                onChange={(e) => setPartyTradeName(e.target.value)}
                disabled={!canWriteLedger}
              />
            </div>
            <div className="md:col-span-2 flex items-end gap-2">
              <div className="flex-1">
                <Label htmlFor="party-addr">Billing Address</Label>
                <Input
                  id="party-addr"
                  value={partyAddress}
                  placeholder="Plot 42, MIDC, Pune 411018"
                  onChange={(e) => setPartyAddress(e.target.value)}
                  disabled={!canWriteLedger}
                />
              </div>
              <Button type="submit" disabled={!canWriteLedger || savingParty}>
                <Plus className="h-3.5 w-3.5" />
                {savingParty ? "Adding..." : "Add Party"}
              </Button>
            </div>
          </form>

          <DataTable>
            <TableHead>
              <tr>
                <Th>Code</Th>
                <Th>Legal Name</Th>
                <Th>Role</Th>
                <Th>Reg Type</Th>
                <Th>GSTIN</Th>
                <Th>PAN</Th>
                <Th>State</Th>
                <Th>Linked Ledger</Th>
              </tr>
            </TableHead>
            <TableBody>
              {parties.length === 0 ? (
                <tr>
                  <Td colSpan={8} className="text-center text-[var(--lf-ink-muted)] py-6">
                    No Customer or Supplier GST masters configured yet.
                  </Td>
                </tr>
              ) : (
                parties.map((p) => (
                  <tr key={p.id}>
                    <Td className="font-mono-tabular font-medium">{p.code}</Td>
                    <Td>{p.legal_name}</Td>
                    <Td>
                      <Badge variant="neutral">{p.party_type}</Badge>
                    </Td>
                    <Td>{p.registration_type}</Td>
                    <Td className="font-mono-tabular">{p.gstin ?? "Unregistered"}</Td>
                    <Td className="font-mono-tabular">{p.pan ?? "—"}</Td>
                    <Td className="font-mono-tabular">{p.state_code ?? "—"}</Td>
                    <Td className="text-xs text-[var(--lf-ink-muted)]">
                      {p.ledger_code} — {p.ledger_name}
                    </Td>
                  </tr>
                ))
              )}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>

      {/* 3. HSN/SAC & Versioned Tax Rules */}
      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>HSN / SAC Codes</CardTitle>
            <CardDescription>Classify Goods (HSN) and Services (SAC) with UQC.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleCreateHsn} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <Label htmlFor="hsn-code">HSN / SAC Code</Label>
                  <Input
                    id="hsn-code"
                    required
                    value={hsnCode}
                    placeholder="84713010"
                    onChange={(e) => setHsnCode(e.target.value)}
                    disabled={!canConfigure}
                  />
                </div>
                <div>
                  <Label htmlFor="hsn-supply">Supply Type</Label>
                  <Select
                    id="hsn-supply"
                    value={hsnSupplyType}
                    onChange={(e) => setHsnSupplyType(e.target.value as GstSupplyType)}
                    disabled={!canConfigure}
                  >
                    <option value="GOODS">GOODS (HSN)</option>
                    <option value="SERVICES">SERVICES (SAC)</option>
                  </Select>
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div className="col-span-2">
                  <Label htmlFor="hsn-desc">Description</Label>
                  <Input
                    id="hsn-desc"
                    required
                    value={hsnDesc}
                    placeholder="Portable data processing machines"
                    onChange={(e) => setHsnDesc(e.target.value)}
                    disabled={!canConfigure}
                  />
                </div>
                <div>
                  <Label htmlFor="hsn-uqc">UQC</Label>
                  <Input
                    id="hsn-uqc"
                    required
                    value={hsnUqc}
                    placeholder="NOS"
                    onChange={(e) => setHsnUqc(e.target.value.toUpperCase())}
                    disabled={!canConfigure}
                  />
                </div>
              </div>
              <Button type="submit" disabled={!canConfigure || savingHsn} className="w-full">
                <Plus className="h-3.5 w-3.5" />
                {savingHsn ? "Adding..." : "Add HSN / SAC"}
              </Button>
            </form>

            <DataTable>
              <TableHead>
                <tr>
                  <Th>Code</Th>
                  <Th>Type</Th>
                  <Th>UQC</Th>
                  <Th>Description</Th>
                </tr>
              </TableHead>
              <TableBody>
                {hsnCodes.length === 0 ? (
                  <tr>
                    <Td colSpan={4} className="text-center text-[var(--lf-ink-muted)] py-4">
                      No HSN/SAC codes defined.
                    </Td>
                  </tr>
                ) : (
                  hsnCodes.map((h) => (
                    <tr key={h.id}>
                      <Td className="font-mono-tabular font-medium">{h.code}</Td>
                      <Td>{h.supply_type}</Td>
                      <Td className="font-mono-tabular">{h.uqc}</Td>
                      <Td className="max-w-[180px] truncate" title={h.description}>
                        {h.description}
                      </Td>
                    </tr>
                  ))
                )}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>

        <Card className="lg:col-span-3">
          <CardHeader>
            <CardTitle>Versioned Effective-Dated Tax Rules</CardTitle>
            <CardDescription>
              Explicit rate schedules resolved by document date. IGST must equal CGST + SGST.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleCreateRule} className="grid gap-3 sm:grid-cols-3">
              <div>
                <Label htmlFor="rule-code">Rule Code</Label>
                <Input
                  id="rule-code"
                  required
                  value={ruleCode}
                  placeholder="GST-USER-SLAB-A"
                  onChange={(e) => setRuleCode(e.target.value.toUpperCase())}
                  disabled={!canConfigure}
                />
              </div>
              <div>
                <Label htmlFor="rule-version">Version</Label>
                <Input
                  id="rule-version"
                  type="number"
                  min={1}
                  required
                  value={ruleVersion}
                  onChange={(e) => setRuleVersion(e.target.value)}
                  disabled={!canConfigure}
                />
              </div>
              <div>
                <Label htmlFor="rule-hsn">HSN/SAC (Optional)</Label>
                <Select
                  id="rule-hsn"
                  value={ruleHsnId}
                  onChange={(e) => setRuleHsnId(e.target.value)}
                  disabled={!canConfigure}
                >
                  <option value="">-- Generic / Any HSN --</option>
                  {hsnCodes.map((h) => (
                    <option key={h.id} value={h.id}>
                      {h.code} ({h.supply_type})
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="rule-supply">Supply Scope</Label>
                <Select
                  id="rule-supply"
                  value={ruleSupplyType}
                  onChange={(e) =>
                    setRuleSupplyType(e.target.value as "GOODS" | "SERVICES" | "ALL")
                  }
                  disabled={!canConfigure}
                >
                  <option value="ALL">ALL</option>
                  <option value="GOODS">GOODS</option>
                  <option value="SERVICES">SERVICES</option>
                </Select>
              </div>
              <div>
                <Label htmlFor="rule-taxability">Taxability</Label>
                <Select
                  id="rule-taxability"
                  value={ruleTaxability}
                  onChange={(e) => {
                    const next = e.target.value as
                      | "TAXABLE"
                      | "EXEMPT"
                      | "NIL_RATED"
                      | "NON_GST";
                    setRuleTaxability(next);
                    if (next !== "TAXABLE") {
                      setRuleCgst("0.0000");
                      setRuleSgst("0.0000");
                      setRuleIgst("0.0000");
                      setRuleCess("0.0000");
                    }
                  }}
                  disabled={!canConfigure}
                >
                  <option value="TAXABLE">TAXABLE</option>
                  <option value="EXEMPT">EXEMPT</option>
                  <option value="NIL_RATED">NIL_RATED</option>
                  <option value="NON_GST">NON_GST</option>
                </Select>
              </div>
              <div>
                <Label htmlFor="rule-verif">Verification Status</Label>
                <Select
                  id="rule-verif"
                  value={ruleVerifStatus}
                  onChange={(e) =>
                    setRuleVerifStatus(e.target.value as "PENDING_VERIFICATION" | "VERIFIED")
                  }
                  disabled={!canConfigure}
                >
                  <option value="PENDING_VERIFICATION">PENDING_VERIFICATION</option>
                  <option value="VERIFIED">VERIFIED</option>
                </Select>
              </div>
              <div>
                <Label htmlFor="rule-cgst">CGST %</Label>
                <Input
                  id="rule-cgst"
                  value={ruleCgst}
                  onChange={(e) => {
                    const next = e.target.value;
                    setRuleCgst(next);
                    const c = Number(next) || 0;
                    const s = Number(ruleSgst) || 0;
                    setRuleIgst((c + s).toFixed(4));
                  }}
                  disabled={!canConfigure || ruleTaxability !== "TAXABLE"}
                />
              </div>
              <div>
                <Label htmlFor="rule-sgst">SGST %</Label>
                <Input
                  id="rule-sgst"
                  value={ruleSgst}
                  onChange={(e) => {
                    const next = e.target.value;
                    setRuleSgst(next);
                    const c = Number(ruleCgst) || 0;
                    const s = Number(next) || 0;
                    setRuleIgst((c + s).toFixed(4));
                  }}
                  disabled={!canConfigure || ruleTaxability !== "TAXABLE"}
                />
              </div>
              <div>
                <Label htmlFor="rule-igst">IGST % (CGST + SGST)</Label>
                <Input
                  id="rule-igst"
                  value={ruleIgst}
                  onChange={(e) => setRuleIgst(e.target.value)}
                  disabled={!canConfigure || ruleTaxability !== "TAXABLE"}
                />
              </div>
              <div>
                <Label htmlFor="rule-cess">Cess %</Label>
                <Input
                  id="rule-cess"
                  value={ruleCess}
                  onChange={(e) => setRuleCess(e.target.value)}
                  disabled={!canConfigure || ruleTaxability !== "TAXABLE"}
                />
              </div>
              <div>
                <Label htmlFor="rule-from">Effective From</Label>
                <Input
                  id="rule-from"
                  type="date"
                  required
                  value={ruleEffectiveFrom}
                  onChange={(e) => setRuleEffectiveFrom(e.target.value)}
                  disabled={!canConfigure}
                />
              </div>
              <div>
                <Label htmlFor="rule-to">Effective To (Optional)</Label>
                <Input
                  id="rule-to"
                  type="date"
                  value={ruleEffectiveTo}
                  onChange={(e) => setRuleEffectiveTo(e.target.value)}
                  disabled={!canConfigure}
                />
              </div>
              <div className="sm:col-span-2">
                <Label htmlFor="rule-notif">CBIC Notification / Reference</Label>
                <Input
                  id="rule-notif"
                  value={ruleNotificationRef}
                  placeholder="Notification No. / Internal CA Reference"
                  onChange={(e) => setRuleNotificationRef(e.target.value)}
                  disabled={!canConfigure}
                />
              </div>
              <div className="flex flex-col justify-end gap-2">
                <label className="flex items-center gap-2 text-xs text-[var(--lf-ink)]">
                  <input
                    type="checkbox"
                    checked={ruleRcmDefault}
                    onChange={(e) => setRuleRcmDefault(e.target.checked)}
                    disabled={!canConfigure}
                  />
                  RCM Default
                </label>
                <label className="flex items-center gap-2 text-xs text-[var(--lf-ink)]">
                  <input
                    type="checkbox"
                    checked={ruleItcDefault}
                    onChange={(e) => setRuleItcDefault(e.target.checked)}
                    disabled={!canConfigure}
                  />
                  ITC Eligible Default
                </label>
              </div>
              <div className="sm:col-span-3 flex justify-end">
                <Button type="submit" disabled={!canConfigure || savingRule}>
                  <Plus className="h-3.5 w-3.5" />
                  {savingRule ? "Saving..." : "Create Versioned Rule"}
                </Button>
              </div>
            </form>

            <DataTable>
              <TableHead>
                <tr>
                  <Th>Rule</Th>
                  <Th>HSN/SAC</Th>
                  <Th>Rates (C/S/I/Cess)</Th>
                  <Th>Effective Dates</Th>
                  <Th>Flags</Th>
                  <Th>Status</Th>
                </tr>
              </TableHead>
              <TableBody>
                {taxRules.length === 0 ? (
                  <tr>
                    <Td colSpan={6} className="text-center text-[var(--lf-ink-muted)] py-4">
                      No effective-dated GST tax rules configured yet.
                    </Td>
                  </tr>
                ) : (
                  taxRules.map((r) => (
                    <tr key={r.id}>
                      <Td>
                        <div className="font-mono-tabular font-medium">
                          {r.rule_code} <span className="text-[var(--lf-ink-subtle)]">v{r.version}</span>
                        </div>
                        <div className="text-[11px] text-[var(--lf-ink-muted)]">
                          {r.taxability} ({r.supply_type})
                        </div>
                      </Td>
                      <Td className="font-mono-tabular">{r.hsn_sac_code ?? "Generic"}</Td>
                      <Td className="font-mono-tabular">
                        {Number(r.cgst_rate)}% / {Number(r.sgst_rate)}% / {Number(r.igst_rate)}%
                        {Number(r.cess_rate) > 0 ? ` + ${Number(r.cess_rate)}% cess` : ""}
                      </Td>
                      <Td className="font-mono-tabular text-[11px]">
                        {r.effective_from} → {r.effective_to ?? "Open"}
                      </Td>
                      <Td>
                        <div className="flex flex-wrap gap-1">
                          {r.is_reverse_charge_default ? (
                            <Badge variant="warning">RCM</Badge>
                          ) : null}
                          <Badge variant={r.itc_eligible_default ? "success" : "neutral"}>
                            {r.itc_eligible_default ? "ITC" : "No-ITC"}
                          </Badge>
                        </div>
                      </Td>
                      <Td>
                        <Badge
                          variant={
                            r.verification_status === "VERIFIED" ? "success" : "warning"
                          }
                        >
                          {r.verification_status}
                        </Badge>
                      </Td>
                    </tr>
                  ))
                )}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
