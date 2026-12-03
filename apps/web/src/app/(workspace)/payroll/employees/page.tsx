"use client";

import * as React from "react";
import Link from "next/link";
import { Building, Plus, ShieldAlert, Users } from "lucide-react";
import {
  formatDecimalDisplay,
  type CostCentre,
  type EmployeeSalaryAssignment,
  type EmployeeSummary,
  type LedgerSummary,
  type PayCalculationBasis,
  type PayComponent,
  type PayComponentType,
  type PayrollCompanySettings,
  type PayrollDepartment,
  type PayrollStatutoryRule,
  type PayrollStatutoryType,
  type SalaryStructure,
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

export default function PayrollEmployeesPage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const currency = context?.active_company?.base_currency ?? "INR";
  const defaultDate = context?.active_financial_year?.start_date ?? "2026-04-01";
  const canWrite = hasPermission("payroll:write");

  const [settings, setSettings] = React.useState<PayrollCompanySettings | null>(null);
  const [ledgers, setLedgers] = React.useState<LedgerSummary[]>([]);
  const [centres, setCentres] = React.useState<CostCentre[]>([]);
  const [depts, setDepts] = React.useState<PayrollDepartment[]>([]);
  const [employees, setEmployees] = React.useState<EmployeeSummary[]>([]);
  const [components, setComponents] = React.useState<PayComponent[]>([]);
  const [rules, setRules] = React.useState<PayrollStatutoryRule[]>([]);
  const [structures, setStructures] = React.useState<SalaryStructure[]>([]);
  const [assignments, setAssignments] = React.useState<EmployeeSalaryAssignment[]>([]);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  // Settings form
  const [salExpLid, setSalExpLid] = React.useState("");
  const [emprExpLid, setEmprExpLid] = React.useState("");
  const [salPayLid, setSalPayLid] = React.useState("");
  const [pfPayLid, setPfPayLid] = React.useState("");
  const [esiPayLid, setEsiPayLid] = React.useState("");
  const [ptPayLid, setPtPayLid] = React.useState("");
  const [tdsPayLid, setTdsPayLid] = React.useState("");
  const [bankLid, setBankLid] = React.useState("");

  // Department
  const [deptCode, setDeptCode] = React.useState("");
  const [deptName, setDeptName] = React.useState("");
  const [deptCcId, setDeptCcId] = React.useState("");

  // Employee
  const [empCode, setEmpCode] = React.useState("");
  const [empName, setEmpName] = React.useState("");
  const [empDesig, setEmpDesig] = React.useState("");
  const [empDeptId, setEmpDeptId] = React.useState("");
  const [empDoj, setEmpDoj] = React.useState(defaultDate);
  const [empPan, setEmpPan] = React.useState("");
  const [empAcct, setEmpAcct] = React.useState("");
  const [empIfsc, setEmpIfsc] = React.useState("");
  const [empPf, setEmpPf] = React.useState(true);
  const [empEsi, setEmpEsi] = React.useState(false);
  const [empPt, setEmpPt] = React.useState(true);

  // Component
  const [compCode, setCompCode] = React.useState("");
  const [compName, setCompName] = React.useState("");
  const [compType, setCompType] = React.useState<PayComponentType>("EARNING");
  const [compBasis, setCompBasis] = React.useState<PayCalculationBasis>("ATTENDANCE_PRORATED");
  const [compBasic, setCompBasic] = React.useState(false);
  const [compPfWage, setCompPfWage] = React.useState(false);

  // Structure & Assignment
  const [stCode, setStCode] = React.useState("");
  const [stName, setStName] = React.useState("");
  const [stCompId, setStCompId] = React.useState("");
  const [stAmt, setStAmt] = React.useState("0");

  const [asEmpId, setAsEmpId] = React.useState("");
  const [asStructId, setAsStructId] = React.useState("");
  const [asBase, setAsBase] = React.useState("50000.00");

  // Statutory Rule
  const [srCode, setSrCode] = React.useState("");
  const [srName, setSrName] = React.useState("");
  const [srType, setSrType] = React.useState<PayrollStatutoryType>("EPF");
  const [srEmpRate, setSrEmpRate] = React.useState("12.00");
  const [srEmprRate, setSrEmprRate] = React.useState("12.00");
  const [srCeiling, setSrCeiling] = React.useState("15000.00");
  const [srFixedAmt, setSrFixedAmt] = React.useState("0.00");
  const [srRef, setSrRef] = React.useState("");

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [s, ledPage, ccList, deptList, empList, compList, ruleList, stList, asList] =
        await Promise.all([
          apiClient.getPayrollSettings(companyId),
          apiClient.listLedgers(companyId, { page_size: 200 }),
          apiClient.listCostCentres(companyId),
          apiClient.listPayrollDepartments(companyId),
          apiClient.listEmployees(companyId),
          apiClient.listPayComponents(companyId),
          apiClient.listPayrollStatutoryRules(companyId),
          apiClient.listSalaryStructures(companyId),
          apiClient.listSalaryAssignments(companyId),
        ]);
      setSettings(s);
      setSalExpLid(s.salary_expense_ledger_id ?? "");
      setEmprExpLid(s.employer_statutory_expense_ledger_id ?? "");
      setSalPayLid(s.salary_payable_ledger_id ?? "");
      setPfPayLid(s.pf_payable_ledger_id ?? "");
      setEsiPayLid(s.esi_payable_ledger_id ?? "");
      setPtPayLid(s.pt_payable_ledger_id ?? "");
      setTdsPayLid(s.tds_salary_payable_ledger_id ?? "");
      setBankLid(s.default_payment_bank_ledger_id ?? "");
      setLedgers(ledPage.items);
      setCentres(ccList);
      setDepts(deptList);
      setEmployees(empList);
      setComponents(compList);
      setRules(ruleList);
      setStructures(stList);
      setAssignments(asList);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load payroll masters.");
    }
  }, [companyId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    setNotice(null);
    try {
      const updated = await apiClient.upsertPayrollSettings(companyId, {
        salary_expense_ledger_id: salExpLid || null,
        employer_statutory_expense_ledger_id: emprExpLid || null,
        salary_payable_ledger_id: salPayLid || null,
        pf_payable_ledger_id: pfPayLid || null,
        esi_payable_ledger_id: esiPayLid || null,
        pt_payable_ledger_id: ptPayLid || null,
        tds_salary_payable_ledger_id: tdsPayLid || null,
        default_payment_bank_ledger_id: bankLid || null,
      });
      setSettings(updated);
      setNotice("Payroll GL integration settings saved.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save payroll settings.");
    }
  };

  const handleCreateDept = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    try {
      await apiClient.createPayrollDepartment(companyId, {
        code: deptCode,
        name: deptName,
        cost_centre_id: deptCcId || null,
      });
      setDeptCode("");
      setDeptName("");
      setNotice("Department created.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create department.");
    }
  };

  const handleCreateEmp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    try {
      await apiClient.createEmployee(companyId, {
        employee_code: empCode,
        full_name: empName,
        designation: empDesig.trim() || null,
        department_id: empDeptId || null,
        date_of_joining: empDoj,
        pan: empPan.trim() || null,
        bank_account_number: empAcct.trim() || null,
        bank_ifsc: empIfsc.trim() || null,
        pf_applicable: empPf,
        esi_applicable: empEsi,
        pt_applicable: empPt,
      });
      setEmpCode("");
      setEmpName("");
      setEmpPan("");
      setEmpAcct("");
      setNotice("Employee master created.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create employee.");
    }
  };

  const handleCreateComp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    try {
      await apiClient.createPayComponent(companyId, {
        code: compCode,
        name: compName,
        component_type: compType,
        calculation_basis: compBasis,
        is_basic: compBasic,
        is_pf_wage: compPfWage,
      });
      setCompCode("");
      setCompName("");
      setNotice("Pay component added.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create pay component.");
    }
  };

  const handleCreateStruct = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !stCompId) return;
    setError(null);
    try {
      await apiClient.createSalaryStructure(companyId, {
        code: stCode,
        name: stName,
        lines: [{ component_id: stCompId, amount_or_percent: stAmt }],
      });
      setStCode("");
      setStName("");
      setNotice("Salary structure created.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create salary structure.");
    }
  };

  const handleAssignSalary = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !asEmpId || !asStructId) return;
    setError(null);
    try {
      await apiClient.assignEmployeeSalary(companyId, {
        employee_id: asEmpId,
        structure_id: asStructId,
        effective_from: defaultDate,
        monthly_base_amount: asBase,
      });
      setNotice("Employee salary assignment recorded.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to assign salary.");
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    try {
      await apiClient.createPayrollStatutoryRule(companyId, {
        rule_code: srCode,
        name: srName,
        statutory_type: srType,
        effective_from: defaultDate,
        employee_rate_percent: srEmpRate,
        employer_rate_percent: srEmprRate,
        wage_ceiling: srCeiling.trim() || null,
        fixed_employee_amount: srFixedAmt,
        official_reference: srRef.trim() || null,
      });
      setSrCode("");
      setSrName("");
      setNotice("Versioned statutory deduction rule created (marked UNVERIFIED_USER_CONFIGURED until audited).");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create statutory rule.");
    }
  };

  if (!context?.active_company) {
    return <Alert variant="warning">Select an active company to manage Payroll Masters.</Alert>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-[var(--lf-ink)]">
            Payroll Masters, Salary Structures &amp; Configurable Statutory Rules
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Departments (mapped to Cost Centres), Employees (masked bank details &amp; PAN), Components &amp; Statutory rules.
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/payroll/attendance-leave">
            <Button variant="secondary" size="sm">
              Attendance &amp; Leave
            </Button>
          </Link>
          <Link href="/payroll/runs">
            <Button size="sm">Payroll Runs &amp; Payslips</Button>
          </Link>
        </div>
      </div>

      {settings ? (
        <Alert variant="warning">
          <div className="flex items-start gap-2 text-xs">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{settings.compliance_notice}</span>
          </div>
        </Alert>
      ) : null}

      {error ? <Alert variant="danger">{error}</Alert> : null}
      {notice ? <Alert variant="success">{notice}</Alert> : null}

      {/* GL Settings */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Payroll GL Ledger Configuration</CardTitle>
          <CardDescription>Bind salary expenses, net payables &amp; statutory liability ledgers.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveSettings} className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <div>
              <Label htmlFor="ps-exp">Salary Expense</Label>
              <Select id="ps-exp" value={salExpLid} onChange={(e) => setSalExpLid(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>{l.code} — {l.name}</option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ps-empr">Employer Stat. Expense</Label>
              <Select id="ps-empr" value={emprExpLid} onChange={(e) => setEmprExpLid(e.target.value)}>
                <option value="">-- Same as Salary --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>{l.code} — {l.name}</option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ps-pay">Net Salary Payable</Label>
              <Select id="ps-pay" value={salPayLid} onChange={(e) => setSalPayLid(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>{l.code} — {l.name}</option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ps-bank">Default Payout Bank</Label>
              <Select id="ps-bank" value={bankLid} onChange={(e) => setBankLid(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>{l.code} — {l.name}</option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ps-pf">PF Payable</Label>
              <Select id="ps-pf" value={pfPayLid} onChange={(e) => setPfPayLid(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>{l.code} — {l.name}</option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ps-esi">ESI Payable</Label>
              <Select id="ps-esi" value={esiPayLid} onChange={(e) => setEsiPayLid(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>{l.code} — {l.name}</option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="ps-pt">PT Payable</Label>
              <Select id="ps-pt" value={ptPayLid} onChange={(e) => setPtPayLid(e.target.value)}>
                <option value="">-- Select --</option>
                {ledgers.map((l) => (
                  <option key={l.id} value={l.id}>{l.code} — {l.name}</option>
                ))}
              </Select>
            </div>
            <div className="flex gap-2 items-end">
              <div className="flex-1">
                <Label htmlFor="ps-tds">Salary TDS Payable</Label>
                <Select id="ps-tds" value={tdsPayLid} onChange={(e) => setTdsPayLid(e.target.value)}>
                  <option value="">-- Select --</option>
                  {ledgers.map((l) => (
                    <option key={l.id} value={l.id}>{l.code} — {l.name}</option>
                  ))}
                </Select>
              </div>
              <Button type="submit" disabled={!canWrite}>Save</Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Departments & Employees */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Building className="h-4 w-4 text-[var(--lf-accent)]" />
              Departments &amp; Cost Centre Link
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <form onSubmit={handleCreateDept} className="grid grid-cols-3 gap-2">
              <Input aria-label="Department code" required placeholder="ENG" value={deptCode} onChange={(e) => setDeptCode(e.target.value)} />
              <Input aria-label="Department name" required placeholder="Engineering" value={deptName} onChange={(e) => setDeptName(e.target.value)} />
              <div className="flex gap-1">
                <Select aria-label="Department cost centre" value={deptCcId} onChange={(e) => setDeptCcId(e.target.value)}>
                  <option value="">Cost Centre</option>
                  {centres.map((c) => (
                    <option key={c.id} value={c.id}>{c.code}</option>
                  ))}
                </Select>
                <Button type="submit" size="sm" aria-label="Add department" disabled={!canWrite}>
                  <Plus className="h-3.5 w-3.5" />
                </Button>
              </div>
            </form>
            <DataTable>
              <TableHead>
                <tr>
                  <Th>Code</Th>
                  <Th>Department</Th>
                  <Th>Cost Centre</Th>
                </tr>
              </TableHead>
              <TableBody>
                {depts.map((d) => (
                  <tr key={d.id}>
                    <Td className="font-mono text-xs">{d.code}</Td>
                    <Td>{d.name}</Td>
                    <Td className="font-mono text-xs">{d.cost_centre_code ?? "—"}</Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Configurable Statutory Rules (Versioned)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <form onSubmit={handleCreateRule} className="grid grid-cols-4 gap-2 text-xs">
              <Input aria-label="Statutory rule code" required placeholder="EPF-STD" value={srCode} onChange={(e) => setSrCode(e.target.value)} />
              <Input aria-label="Statutory rule name" required placeholder="User-Configured EPF" value={srName} onChange={(e) => setSrName(e.target.value)} />
              <Select aria-label="Statutory type" value={srType} onChange={(e) => setSrType(e.target.value as PayrollStatutoryType)}>
                <option value="EPF">EPF</option>
                <option value="ESI">ESI</option>
                <option value="PT">PT</option>
                <option value="LWF">LWF</option>
                <option value="TDS_SALARY">TDS Salary</option>
              </Select>
              <Input aria-label="Official reference notification" placeholder="Ref Notification" value={srRef} onChange={(e) => setSrRef(e.target.value)} />
              <Input aria-label="Employee rate percent" placeholder="Emp %" value={srEmpRate} onChange={(e) => setSrEmpRate(e.target.value)} />
              <Input aria-label="Employer rate percent" placeholder="Empr %" value={srEmprRate} onChange={(e) => setSrEmprRate(e.target.value)} />
              <Input aria-label="Statutory wage ceiling" placeholder="Wage Ceiling" value={srCeiling} onChange={(e) => setSrCeiling(e.target.value)} />
              <div className="flex gap-1">
                <Input aria-label="Fixed employee amount" placeholder="Fixed Amt" value={srFixedAmt} onChange={(e) => setSrFixedAmt(e.target.value)} />
                <Button type="submit" size="sm" disabled={!canWrite}>Add</Button>
              </div>
            </form>
            <DataTable>
              <TableHead>
                <tr>
                  <Th>Rule</Th>
                  <Th>Type</Th>
                  <Th>Emp / Empr %</Th>
                  <Th>Verification</Th>
                </tr>
              </TableHead>
              <TableBody>
                {rules.map((r) => (
                  <tr key={r.id}>
                    <Td className="font-mono text-xs">{r.rule_code} v{r.version}</Td>
                    <Td><Badge variant="muted">{r.statutory_type}</Badge></Td>
                    <Td className="font-mono text-xs">{r.employee_rate_percent}% / {r.employer_rate_percent}%</Td>
                    <Td><Badge variant={r.verification_status === "USER_VERIFIED" ? "success" : "warning"}>{r.verification_status}</Badge></Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>
      </div>

      {/* Employee Directory */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Users className="h-4 w-4 text-[var(--lf-accent)]" />
            Employee Masters
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleCreateEmp} className="grid grid-cols-1 gap-2 md:grid-cols-6 text-xs">
            <Input aria-label="Employee code" required placeholder="EMP001" value={empCode} onChange={(e) => setEmpCode(e.target.value)} />
            <Input aria-label="Employee full name" required placeholder="Full Name" value={empName} onChange={(e) => setEmpName(e.target.value)} />
            <Input aria-label="Employee designation" placeholder="Designation" value={empDesig} onChange={(e) => setEmpDesig(e.target.value)} />
            <Select aria-label="Employee department" value={empDeptId} onChange={(e) => setEmpDeptId(e.target.value)}>
              <option value="">-- Department --</option>
              {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </Select>
            <Input aria-label="Date of joining" type="date" value={empDoj} onChange={(e) => setEmpDoj(e.target.value)} />
            <Input aria-label="Employee PAN" placeholder="PAN (AAAAA9999A)" value={empPan} onChange={(e) => setEmpPan(e.target.value)} />
            <Input aria-label="Employee bank account number" placeholder="Bank Account #" value={empAcct} onChange={(e) => setEmpAcct(e.target.value)} />
            <Input aria-label="Employee bank IFSC" placeholder="IFSC (SBIN0000123)" value={empIfsc} onChange={(e) => setEmpIfsc(e.target.value)} />
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={empPf} onChange={(e) => setEmpPf(e.target.checked)} /> PF</label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={empEsi} onChange={(e) => setEmpEsi(e.target.checked)} /> ESI</label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={empPt} onChange={(e) => setEmpPt(e.target.checked)} /> PT</label>
            <Button type="submit" disabled={!canWrite}>Add Employee</Button>
          </form>

          <DataTable>
            <TableHead>
              <tr>
                <Th>Code</Th>
                <Th>Name &amp; Designation</Th>
                <Th>Department</Th>
                <Th>PAN</Th>
                <Th>Bank (Masked)</Th>
                <Th>Flags</Th>
              </tr>
            </TableHead>
            <TableBody>
              {employees.map((e) => (
                <tr key={e.id}>
                  <Td className="font-mono text-xs font-medium">{e.employee_code}</Td>
                  <Td>
                    <div className="font-medium text-xs">{e.full_name}</div>
                    <div className="text-[10px] text-[var(--lf-ink-muted)]">{e.designation ?? "—"}</div>
                  </Td>
                  <Td className="text-xs">{e.department_name ?? "—"}</Td>
                  <Td className="font-mono text-xs">{e.pan ?? "—"}</Td>
                  <Td className="font-mono text-xs">{e.bank_account_masked ?? "—"}</Td>
                  <Td className="text-[10px]">
                    {e.pf_applicable ? "PF " : ""}
                    {e.esi_applicable ? "ESI " : ""}
                    {e.pt_applicable ? "PT " : ""}
                    {e.tds_applicable ? "TDS" : ""}
                  </Td>
                </tr>
              ))}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>

      {/* Components, Salary Structures & Assignments */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Pay Components, Structures &amp; Employee Salary Assignment</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleCreateComp} className="grid grid-cols-2 gap-2 md:grid-cols-6 text-xs">
            <Input aria-label="Component code" required placeholder="BASIC" value={compCode} onChange={(e) => setCompCode(e.target.value)} />
            <Input aria-label="Component name" required placeholder="Basic Pay" value={compName} onChange={(e) => setCompName(e.target.value)} />
            <Select aria-label="Component type" value={compType} onChange={(e) => setCompType(e.target.value as PayComponentType)}>
              <option value="EARNING">Earning</option>
              <option value="DEDUCTION">Deduction</option>
              <option value="EMPLOYER_CONTRIBUTION">Employer Contrib</option>
            </Select>
            <Select aria-label="Calculation basis" value={compBasis} onChange={(e) => setCompBasis(e.target.value as PayCalculationBasis)}>
              <option value="ATTENDANCE_PRORATED">Prorated</option>
              <option value="PERCENT_OF_BASIC">% of Basic</option>
              <option value="FIXED">Fixed</option>
            </Select>
            <div className="flex gap-3 items-center">
              <label className="flex items-center gap-1"><input type="checkbox" checked={compBasic} onChange={(e) => setCompBasic(e.target.checked)} /> Basic</label>
              <label className="flex items-center gap-1"><input type="checkbox" checked={compPfWage} onChange={(e) => setCompPfWage(e.target.checked)} /> PF Wage</label>
            </div>
            <Button type="submit" variant="secondary" disabled={!canWrite}>Add Component</Button>
          </form>

          <form onSubmit={handleCreateStruct} className="grid grid-cols-2 gap-2 md:grid-cols-5 text-xs">
            <Input aria-label="Structure code" required placeholder="STR-STD" value={stCode} onChange={(e) => setStCode(e.target.value)} />
            <Input aria-label="Structure name" required placeholder="Standard Monthly Pay" value={stName} onChange={(e) => setStName(e.target.value)} />
            <Select aria-label="Primary salary component" required value={stCompId} onChange={(e) => setStCompId(e.target.value)}>
              <option value="">-- Primary Component --</option>
              {components.map((c) => <option key={c.id} value={c.id}>{c.code} ({c.component_type})</option>)}
            </Select>
            <Input aria-label="Structure component amount or percent" placeholder="Amt or % (0 = Emp Base)" value={stAmt} onChange={(e) => setStAmt(e.target.value)} />
            <Button type="submit" variant="secondary" disabled={!canWrite}>Create Structure</Button>
          </form>

          <form onSubmit={handleAssignSalary} className="grid grid-cols-2 gap-2 md:grid-cols-4 text-xs">
            <Select aria-label="Employee for salary assignment" required value={asEmpId} onChange={(e) => setAsEmpId(e.target.value)}>
              <option value="">-- Employee --</option>
              {employees.map((e) => <option key={e.id} value={e.id}>{e.employee_code} — {e.full_name}</option>)}
            </Select>
            <Select aria-label="Salary structure for assignment" required value={asStructId} onChange={(e) => setAsStructId(e.target.value)}>
              <option value="">-- Salary Structure --</option>
              {structures.map((s) => <option key={s.id} value={s.id}>{s.code} — {s.name}</option>)}
            </Select>
            <Input aria-label="Monthly base salary amount" required placeholder="Monthly Base" value={asBase} onChange={(e) => setAsBase(e.target.value)} />
            <Button type="submit" disabled={!canWrite}>Assign Salary</Button>
          </form>

          <DataTable>
            <TableHead>
              <tr>
                <Th>Employee</Th>
                <Th>Structure</Th>
                <Th>Effective From</Th>
                <Th className="text-right">Monthly Base</Th>
              </tr>
            </TableHead>
            <TableBody>
              {assignments.map((a) => (
                <tr key={a.id}>
                  <Td className="text-xs">{a.employee_code} — {a.employee_name}</Td>
                  <Td className="font-mono text-xs">{a.structure_code}</Td>
                  <Td className="text-xs">{a.effective_from}</Td>
                  <Td className="text-right font-mono">{formatDecimalDisplay(a.monthly_base_amount, currency)}</Td>
                </tr>
              ))}
            </TableBody>
          </DataTable>
        </CardContent>
      </Card>
    </div>
  );
}
