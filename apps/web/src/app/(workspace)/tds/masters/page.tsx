"use client";

import * as React from "react";
import { AlertTriangle, BadgePercent, CheckCircle2, Plus, Save, ShieldCheck } from "lucide-react";
import {
  formatDecimalDisplay,
  validatePan,
  validateTan,
  type LedgerSummary,
  type TdsDeducteeType,
  type TdsDeductorCategory,
  type TdsPanStatus,
  type TdsParty,
  type TdsPartyRole,
  type TdsReturnForm,
  type TdsRuleDeducteeType,
  type TdsSectionRule,
  type TdsTaxType,
  type TdsThresholdMode,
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

export default function TdsMastersPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const canConfigure = hasPermission("tax:configure");
  const canWrite = hasPermission("tds:write");

  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [parties, setParties] = React.useState<TdsParty[]>([]);
  const [rules, setRules] = React.useState<TdsSectionRule[]>([]);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  // Settings
  const [tan, setTan] = React.useState("");
  const [pan, setPan] = React.useState("");
  const [category, setCategory] = React.useState<TdsDeductorCategory>("COMPANY");
  const [respName, setRespName] = React.useState("");
  const [respPan, setRespPan] = React.useState("");
  const [tdsLiabLid, setTdsLiabLid] = React.useState("");
  const [tcsLiabLid, setTcsLiabLid] = React.useState("");
  const [intFeeLid, setIntFeeLid] = React.useState("");
  const [verifStatus, setVerifStatus] = React.useState<
    "UNVERIFIED_USER_CONFIGURED" | "VERIFIED_BY_PRACTITIONER"
  >("UNVERIFIED_USER_CONFIGURED");
  const [verifNote, setVerifNote] = React.useState("");

  // Party form
  const [pLedgerId, setPLedgerId] = React.useState("");
  const [pRole, setPRole] = React.useState<TdsPartyRole>("DEDUCTEE");
  const [pCode, setPCode] = React.useState("");
  const [pName, setPName] = React.useState("");
  const [pType, setPType] = React.useState<TdsDeducteeType>("COMPANY");
  const [pPan, setPPan] = React.useState("");
  const [pPanStatus, setPPanStatus] = React.useState<TdsPanStatus>("VALID_FORMAT");
  const [certNo, setCertNo] = React.useState("");
  const [certRate, setCertRate] = React.useState("");
  const [certLimit, setCertLimit] = React.useState("");

  // Rule form
  const [rTaxType, setRTaxType] = React.useState<TdsTaxType>("TDS");
  const [rSec, setRSec] = React.useState("");
  const [rVer, setRVer] = React.useState("1");
  const [rForm, setRForm] = React.useState<TdsReturnForm>("26Q");
  const [rDedType, setRDedType] = React.useState<TdsRuleDeducteeType>("ALL");
  const [rNature, setRNature] = React.useState("");
  const [rBaseRate, setRBaseRate] = React.useState("2.0000");
  const [rSurRate, setRSurRate] = React.useState("0.0000");
  const [rCessRate, setRCessRate] = React.useState("0.0000");
  const [rNoPanRate, setRNoPanRate] = React.useState("");
  const [rSingleThresh, setRSingleThresh] = React.useState("0.00");
  const [rCumThresh, setRCumThresh] = React.useState("0.00");
  const [rThreshMode, setRThreshMode] = React.useState<TdsThresholdMode>("NONE");
  const [rEffFrom, setREffFrom] = React.useState(
    context?.active_financial_year?.start_date ?? "2026-04-01"
  );
  const [rEffTo, setREffTo] = React.useState("");
  const [rRef, setRRef] = React.useState("");
  const [rVerif, setRVerif] = React.useState<"PENDING_VERIFICATION" | "VERIFIED">(
    "PENDING_VERIFICATION"
  );

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [sRes, ledRes, pRes, rRes] = await Promise.all([
        apiClient.getTdsSettings(companyId),
        apiClient.listLedgers(companyId, { page: 1, page_size: 200, status: "ACTIVE" }),
        apiClient.listTdsParties(companyId),
        apiClient.listTdsSectionRules(companyId),
      ]);
      setTan(sRes.tan ?? "");
      setPan(sRes.pan ?? "");
      setCategory(sRes.deductor_category);
      setRespName(sRes.responsible_person_name ?? "");
      setRespPan(sRes.responsible_person_pan ?? "");
      setTdsLiabLid(sRes.default_tds_payable_ledger_id ?? "");
      setTcsLiabLid(sRes.default_tcs_payable_ledger_id ?? "");
      setIntFeeLid(sRes.default_interest_late_fee_ledger_id ?? "");
      setVerifStatus(
        sRes.verification_status === "VERIFIED_BY_PRACTITIONER"
          ? "VERIFIED_BY_PRACTITIONER"
          : "UNVERIFIED_USER_CONFIGURED"
      );
      setVerifNote(sRes.verified_by_note ?? "");
      setLedgers(ledRes.items);
      setParties(pRes);
      setRules(rRes);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load TDS/TCS masters.");
    }
  }, [companyId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canConfigure) return;
    setError(null);
    setNotice(null);
    try {
      await apiClient.upsertTdsSettings(companyId, {
        tan: tan.trim().toUpperCase() || null,
        pan: pan.trim().toUpperCase() || null,
        deductor_category: category,
        responsible_person_name: respName.trim() || null,
        responsible_person_pan: respPan.trim().toUpperCase() || null,
        default_tds_payable_ledger_id: tdsLiabLid || null,
        default_tcs_payable_ledger_id: tcsLiabLid || null,
        default_interest_late_fee_ledger_id: intFeeLid || null,
        verification_status: verifStatus,
        verified_by_note: verifNote.trim() || null,
      });
      setNotice("Deductor / Collector profile and liability ledger mappings saved.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save TDS settings.");
    }
  };

  const handleCreateParty = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canWrite) return;
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createTdsParty(companyId, {
        ledger_id: pLedgerId,
        party_role: pRole,
        code: pCode.trim().toUpperCase(),
        legal_name: pName.trim(),
        deductee_type: pType,
        pan: pPan.trim().toUpperCase() || null,
        pan_status: pPanStatus,
        lower_deduction_cert_no: certNo.trim() || null,
        lower_deduction_rate: certNo.trim() && certRate.trim() ? certRate.trim() : null,
        lower_cert_limit: certNo.trim() && certLimit.trim() ? certLimit.trim() : null,
      });
      setParties((prev) => [...prev, created]);
      setPCode("");
      setPName("");
      setPPan("");
      setCertNo("");
      setCertRate("");
      setCertLimit("");
      setNotice(`Party ${created.code} (${created.legal_name}) added.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to add deductee/collectee.");
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !canConfigure) return;
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.createTdsSectionRule(companyId, {
        tax_type: rTaxType,
        section_code: rSec.trim().toUpperCase(),
        version: Number(rVer) || 1,
        return_form_type: rForm,
        deductee_type: rDedType,
        nature_of_payment: rNature.trim(),
        base_rate_percent: rBaseRate.trim(),
        surcharge_percent: rSurRate.trim() || "0.0000",
        health_education_cess_percent: rCessRate.trim() || "0.0000",
        higher_rate_no_pan_percent: rNoPanRate.trim() || null,
        single_txn_threshold: rSingleThresh.trim() || "0.00",
        cumulative_fy_threshold: rCumThresh.trim() || "0.00",
        threshold_mode: rThreshMode,
        effective_from: rEffFrom,
        effective_to: rEffTo || null,
        official_reference: rRef.trim() || null,
        verification_status: rVerif,
      });
      setRules((prev) => [created, ...prev]);
      setRSec("");
      setRNature("");
      setRRef("");
      setNotice(`Section Rule ${created.section_code} v${created.version} saved.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save section rule.");
    }
  };

  const ledgerOpts = (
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
        Select an active company to configure TDS &amp; TCS statutory masters.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-[var(--lf-ink)]">
            TDS &amp; TCS Deductor Profile, Deductees &amp; Section Rules
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Configure company TAN/PAN, party PAN &amp; Sec 197 certificates, and versioned
            effective-dated TDS/TCS section rates and thresholds.
          </p>
        </div>
        <Badge variant={verifStatus === "VERIFIED_BY_PRACTITIONER" ? "success" : "warning"}>
          <ShieldCheck className="h-3.5 w-3.5" />
          {verifStatus}
        </Badge>
      </div>

      <Alert variant="info" title="Official Statutory Verification Checkpoint">
        LedgerForge never hardcodes Income Tax Act TDS/TCS section rates, surcharge/cess slabs, or
        annual thresholds. Every rule carries an effective period, official CBDT/Finance Act
        reference, and verification checkpoint prior to TRACES / TIN-NSDL return filing.
      </Alert>

      {error ? <Alert variant="error" title="TDS/TCS Configuration Error">{error}</Alert> : null}
      {notice ? <Alert variant="success" title="Updated">{notice}</Alert> : null}

      {/* Deductor Profile */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Deductor / Collector Profile &amp; Liability Ledgers</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveSettings} className="grid gap-3 md:grid-cols-4">
            <div>
              <Label htmlFor="tds-tan">TAN (10-char)</Label>
              <Input
                id="tds-tan"
                maxLength={10}
                placeholder="MUMT12345E"
                value={tan}
                onChange={(e) => setTan(e.target.value.toUpperCase())}
                disabled={!canConfigure}
              />
              {tan ? (
                <p
                  className={`mt-1 flex items-center gap-1 text-[11px] ${
                    validateTan(tan) ? "text-[var(--lf-accent)]" : "text-[var(--lf-danger)]"
                  }`}
                >
                  {validateTan(tan) ? (
                    <>
                      <CheckCircle2 className="h-3 w-3" /> Valid TAN format
                    </>
                  ) : (
                    <>
                      <AlertTriangle className="h-3 w-3" /> Invalid TAN (AAAA99999A)
                    </>
                  )}
                </p>
              ) : null}
            </div>
            <div>
              <Label htmlFor="tds-pan">Company PAN</Label>
              <Input
                id="tds-pan"
                maxLength={10}
                placeholder="AAACI1234F"
                value={pan}
                onChange={(e) => setPan(e.target.value.toUpperCase())}
                disabled={!canConfigure}
              />
            </div>
            <div>
              <Label htmlFor="tds-cat">Deductor Category</Label>
              <Select
                id="tds-cat"
                value={category}
                onChange={(e) => setCategory(e.target.value as TdsDeductorCategory)}
                disabled={!canConfigure}
              >
                <option value="COMPANY">Company</option>
                <option value="PARTNERSHIP_FIRM">Partnership Firm / LLP</option>
                <option value="INDIVIDUAL_HUF">Individual / HUF (Tax Audit)</option>
                <option value="GOVERNMENT">Government</option>
                <option value="LOCAL_AUTHORITY">Local Authority</option>
                <option value="AOP_BOI">AOP / BOI</option>
                <option value="TRUST">Trust</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="tds-resp">Responsible Person</Label>
              <Input
                id="tds-resp"
                placeholder="Director / CFO Name"
                value={respName}
                onChange={(e) => setRespName(e.target.value)}
                disabled={!canConfigure}
              />
            </div>
            <div>
              <Label htmlFor="tds-resp-pan">Responsible Person PAN</Label>
              <Input
                id="tds-resp-pan"
                maxLength={10}
                value={respPan}
                onChange={(e) => setRespPan(e.target.value.toUpperCase())}
                disabled={!canConfigure}
              />
            </div>
            <div>
              <Label htmlFor="tds-liab">Default TDS Payable Ledger</Label>
              <Select
                id="tds-liab"
                value={tdsLiabLid}
                onChange={(e) => setTdsLiabLid(e.target.value)}
                disabled={!canConfigure}
              >
                {ledgerOpts}
              </Select>
            </div>
            <div>
              <Label htmlFor="tcs-liab">Default TCS Payable Ledger</Label>
              <Select
                id="tcs-liab"
                value={tcsLiabLid}
                onChange={(e) => setTcsLiabLid(e.target.value)}
                disabled={!canConfigure}
              >
                {ledgerOpts}
              </Select>
            </div>
            <div>
              <Label htmlFor="tds-int-led">Interest / Late Fee Ledger</Label>
              <Select
                id="tds-int-led"
                value={intFeeLid}
                onChange={(e) => setIntFeeLid(e.target.value)}
                disabled={!canConfigure}
              >
                {ledgerOpts}
              </Select>
            </div>
            <div>
              <Label htmlFor="tds-verif">Verification Sign-Off</Label>
              <Select
                id="tds-verif"
                value={verifStatus}
                onChange={(e) =>
                  setVerifStatus(
                    e.target.value as "UNVERIFIED_USER_CONFIGURED" | "VERIFIED_BY_PRACTITIONER"
                  )
                }
                disabled={!canConfigure}
              >
                <option value="UNVERIFIED_USER_CONFIGURED">Unverified (User Configured)</option>
                <option value="VERIFIED_BY_PRACTITIONER">Verified by CA / Practitioner</option>
              </Select>
            </div>
            <div className="md:col-span-2">
              <Label htmlFor="tds-verif-note">Verification Reference / Note</Label>
              <Input
                id="tds-verif-note"
                value={verifNote}
                placeholder="Finance Act / CBDT Circular verification reference"
                onChange={(e) => setVerifNote(e.target.value)}
                disabled={!canConfigure}
              />
            </div>
            <div className="flex items-end justify-end">
              <Button type="submit" disabled={!canConfigure}>
                <Save className="h-3.5 w-3.5" />
                Save Profile
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Deductee / Collectee Masters */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Deductee &amp; Collectee Masters</CardTitle>
          <CardDescription>
            Track vendor/buyer PAN status and Lower/Nil deduction certificates (Sec 197 / 206C(9)).
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleCreateParty} className="grid gap-3 md:grid-cols-5">
            <div>
              <Label htmlFor="tp-led">Ledger</Label>
              <Select
                id="tp-led"
                required
                value={pLedgerId}
                onChange={(e) => setPLedgerId(e.target.value)}
              >
                {ledgerOpts}
              </Select>
            </div>
            <div>
              <Label htmlFor="tp-role">Role</Label>
              <Select
                id="tp-role"
                value={pRole}
                onChange={(e) => setPRole(e.target.value as TdsPartyRole)}
              >
                <option value="DEDUCTEE">DEDUCTEE (TDS)</option>
                <option value="COLLECTEE">COLLECTEE (TCS)</option>
                <option value="BOTH">BOTH</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="tp-code">Code</Label>
              <Input
                id="tp-code"
                required
                placeholder="VEND-CON-01"
                value={pCode}
                onChange={(e) => setPCode(e.target.value.toUpperCase())}
              />
            </div>
            <div>
              <Label htmlFor="tp-name">Legal Name</Label>
              <Input
                id="tp-name"
                required
                placeholder="Apex Contractors Pvt Ltd"
                value={pName}
                onChange={(e) => setPName(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="tp-type">Entity Status</Label>
              <Select
                id="tp-type"
                value={pType}
                onChange={(e) => setPType(e.target.value as TdsDeducteeType)}
              >
                <option value="COMPANY">Company</option>
                <option value="INDIVIDUAL_HUF">Individual / HUF</option>
                <option value="PARTNERSHIP_LLP">Partnership / LLP</option>
                <option value="GOVT_BODY">Govt Body</option>
                <option value="NON_RESIDENT">Non-Resident</option>
                <option value="OTHER">Other</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="tp-pan">PAN (Optional)</Label>
              <Input
                id="tp-pan"
                maxLength={10}
                placeholder="AAACA1111B"
                value={pPan}
                onChange={(e) => {
                  const v = e.target.value.toUpperCase();
                  setPPan(v);
                  setPPanStatus(validatePan(v) ? "VALID_FORMAT" : "NO_PAN_OR_INVALID");
                }}
              />
            </div>
            <div>
              <Label htmlFor="tp-pan-st">PAN Verification Status</Label>
              <Select
                id="tp-pan-st"
                value={pPanStatus}
                onChange={(e) => setPPanStatus(e.target.value as TdsPanStatus)}
              >
                <option value="VALID_FORMAT">VALID_FORMAT</option>
                <option value="USER_VERIFIED">USER_VERIFIED</option>
                <option value="INOPERATIVE_PAN">INOPERATIVE_PAN</option>
                <option value="NO_PAN_OR_INVALID">NO_PAN_OR_INVALID</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="tp-cert">Lower Cert No.</Label>
              <Input
                id="tp-cert"
                placeholder="Sec 197 Cert No."
                value={certNo}
                onChange={(e) => setCertNo(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="tp-crate">Cert Rate %</Label>
              <Input
                id="tp-crate"
                placeholder="0.50"
                value={certRate}
                onChange={(e) => setCertRate(e.target.value)}
              />
            </div>
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <Label htmlFor="tp-clim">Cert Cap</Label>
                <Input
                  id="tp-clim"
                  placeholder="500000"
                  value={certLimit}
                  onChange={(e) => setCertLimit(e.target.value)}
                />
              </div>
              <Button type="submit" disabled={!canWrite}>
                <Plus className="h-3.5 w-3.5" />
                Add
              </Button>
            </div>
          </form>

          <DataTable>
            <TableHead>
              <tr>
                <Th>Code / Name</Th>
                <Th>Role / Type</Th>
                <Th>PAN / Status</Th>
                <Th>Lower Deduction Cert</Th>
                <Th>Linked Ledger</Th>
              </tr>
            </TableHead>
            <TableBody>
              {parties.map((p) => (
                <tr key={p.id}>
                  <Td>
                    <div className="font-mono-tabular font-medium">{p.code}</div>
                    <div className="text-xs text-[var(--lf-ink-muted)]">{p.legal_name}</div>
                  </Td>
                  <Td>
                    <Badge variant="neutral">{p.party_role}</Badge>{" "}
                    <span className="text-xs">{p.deductee_type}</span>
                  </Td>
                  <Td>
                    <div className="font-mono-tabular">{p.pan ?? "NO PAN"}</div>
                    <Badge
                      variant={
                        p.pan_status === "VALID_FORMAT" || p.pan_status === "USER_VERIFIED"
                          ? "success"
                          : "danger"
                      }
                    >
                      {p.pan_status}
                    </Badge>
                  </Td>
                  <Td className="text-xs">
                    {p.lower_deduction_cert_no
                      ? `${p.lower_deduction_cert_no} (${Number(p.lower_deduction_rate)}%)`
                      : "—"}
                  </Td>
                  <Td className="text-xs">
                    {p.ledger_code} — {p.ledger_name}
                  </Td>
                </tr>
              ))}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>

      {/* Versioned Section Rules */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <BadgePercent className="h-4 w-4 text-[var(--lf-accent)]" />
            Versioned Effective-Dated Section Rules
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleCreateRule} className="grid gap-3 md:grid-cols-4">
            <div>
              <Label htmlFor="tr-type">Tax Type</Label>
              <Select
                id="tr-type"
                value={rTaxType}
                onChange={(e) => {
                  const t = e.target.value as TdsTaxType;
                  setRTaxType(t);
                  setRForm(t === "TCS" ? "27EQ" : "26Q");
                }}
              >
                <option value="TDS">TDS</option>
                <option value="TCS">TCS</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="tr-sec">Section Code</Label>
              <Input
                id="tr-sec"
                required
                placeholder="194C / 194J / 206C"
                value={rSec}
                onChange={(e) => setRSec(e.target.value.toUpperCase())}
              />
            </div>
            <div>
              <Label htmlFor="tr-ver">Version</Label>
              <Input
                id="tr-ver"
                type="number"
                min={1}
                value={rVer}
                onChange={(e) => setRVer(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="tr-form">Return Form</Label>
              <Select
                id="tr-form"
                value={rForm}
                onChange={(e) => setRForm(e.target.value as TdsReturnForm)}
              >
                <option value="26Q">26Q (Resident TDS)</option>
                <option value="27Q">27Q (Non-Resident TDS)</option>
                <option value="27EQ">27EQ (TCS)</option>
                <option value="24Q">24Q (Salary)</option>
                <option value="OTHER">OTHER</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="tr-nature">Nature of Payment / Receipt</Label>
              <Input
                id="tr-nature"
                required
                placeholder="Payments to Contractors"
                value={rNature}
                onChange={(e) => setRNature(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="tr-ded">Deductee Scope</Label>
              <Select
                id="tr-ded"
                value={rDedType}
                onChange={(e) => setRDedType(e.target.value as TdsRuleDeducteeType)}
              >
                <option value="ALL">ALL</option>
                <option value="COMPANY">COMPANY</option>
                <option value="INDIVIDUAL_HUF">INDIVIDUAL_HUF</option>
                <option value="PARTNERSHIP_LLP">PARTNERSHIP_LLP</option>
                <option value="NON_RESIDENT">NON_RESIDENT</option>
              </Select>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <Label htmlFor="tr-rate">Base %</Label>
                <Input
                  id="tr-rate"
                  required
                  value={rBaseRate}
                  onChange={(e) => setRBaseRate(e.target.value)}
                />
              </div>
              <div>
                <Label htmlFor="tr-nopan">No-PAN %</Label>
                <Input
                  id="tr-nopan"
                  placeholder="Optional"
                  value={rNoPanRate}
                  onChange={(e) => setRNoPanRate(e.target.value)}
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <Label htmlFor="tr-sur">Surcharge %</Label>
                <Input
                  id="tr-sur"
                  value={rSurRate}
                  onChange={(e) => setRSurRate(e.target.value)}
                />
              </div>
              <div>
                <Label htmlFor="tr-cess">Cess %</Label>
                <Input
                  id="tr-cess"
                  value={rCessRate}
                  onChange={(e) => setRCessRate(e.target.value)}
                />
              </div>
            </div>
            <div>
              <Label htmlFor="tr-tmode">Threshold Mode</Label>
              <Select
                id="tr-tmode"
                value={rThreshMode}
                onChange={(e) => setRThreshMode(e.target.value as TdsThresholdMode)}
              >
                <option value="NONE">NONE (No Threshold)</option>
                <option value="SINGLE_OR_CUMULATIVE_WHOLE">
                  SINGLE_OR_CUMULATIVE_WHOLE
                </option>
                <option value="CUMULATIVE_EXCESS_ONLY">CUMULATIVE_EXCESS_ONLY</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="tr-single">Single Txn Threshold</Label>
              <Input
                id="tr-single"
                value={rSingleThresh}
                onChange={(e) => setRSingleThresh(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="tr-cum">Cumulative FY Threshold</Label>
              <Input
                id="tr-cum"
                value={rCumThresh}
                onChange={(e) => setRCumThresh(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="tr-verif">Verification Checkpoint</Label>
              <Select
                id="tr-verif"
                value={rVerif}
                onChange={(e) =>
                  setRVerif(e.target.value as "PENDING_VERIFICATION" | "VERIFIED")
                }
              >
                <option value="PENDING_VERIFICATION">PENDING_VERIFICATION</option>
                <option value="VERIFIED">VERIFIED</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="tr-from">Effective From</Label>
              <Input
                id="tr-from"
                type="date"
                required
                value={rEffFrom}
                onChange={(e) => setREffFrom(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="tr-to">Effective To (Optional)</Label>
              <Input
                id="tr-to"
                type="date"
                value={rEffTo}
                onChange={(e) => setREffTo(e.target.value)}
              />
            </div>
            <div className="md:col-span-2 flex items-end gap-2">
              <div className="flex-1">
                <Label htmlFor="tr-ref">Official Finance Act / CBDT Reference</Label>
                <Input
                  id="tr-ref"
                  placeholder="Notification / Act Section Reference"
                  value={rRef}
                  onChange={(e) => setRRef(e.target.value)}
                />
              </div>
              <Button type="submit" disabled={!canConfigure}>
                <Plus className="h-3.5 w-3.5" />
                Save Rule
              </Button>
            </div>
          </form>

          <DataTable>
            <TableHead>
              <tr>
                <Th>Section / Form</Th>
                <Th>Nature</Th>
                <Th>Rates (Base / No-PAN)</Th>
                <Th>Thresholds</Th>
                <Th>Effective Dates</Th>
                <Th>Checkpoint</Th>
              </tr>
            </TableHead>
            <TableBody>
              {rules.map((r) => (
                <tr key={r.id}>
                  <Td>
                    <div className="font-mono-tabular font-medium">
                      {r.tax_type} · {r.section_code} v{r.version}
                    </div>
                    <div className="text-[11px] text-[var(--lf-ink-muted)]">
                      Form {r.return_form_type}
                    </div>
                  </Td>
                  <Td className="text-xs">{r.nature_of_payment}</Td>
                  <Td className="font-mono-tabular text-xs">
                    {Number(r.base_rate_percent)}%
                    {r.higher_rate_no_pan_percent
                      ? ` / ${Number(r.higher_rate_no_pan_percent)}%`
                      : ""}
                  </Td>
                  <Td className="text-xs">
                    <div>{r.threshold_mode}</div>
                    <div className="font-mono-tabular text-[11px] text-[var(--lf-ink-muted)]">
                      Single: {formatDecimalDisplay(r.single_txn_threshold, "INR")} | FY:{" "}
                      {formatDecimalDisplay(r.cumulative_fy_threshold, "INR")}
                    </div>
                  </Td>
                  <Td className="font-mono-tabular text-[11px]">
                    {r.effective_from} → {r.effective_to ?? "Open"}
                  </Td>
                  <Td>
                    <Badge
                      variant={r.verification_status === "VERIFIED" ? "success" : "warning"}
                    >
                      {r.verification_status}
                    </Badge>
                  </Td>
                </tr>
              ))}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>
    </div>
  );
}
