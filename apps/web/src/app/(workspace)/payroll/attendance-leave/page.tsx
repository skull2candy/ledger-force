"use client";

import * as React from "react";
import Link from "next/link";
import { CalendarCheck, Check, Plus, X } from "lucide-react";
import type {
  AttendanceEntry,
  AttendanceStatus,
  EmployeeSummary,
  LeaveRequestSummary,
  LeaveType,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function PayrollAttendanceLeavePage() {
  const { context, hasPermission } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const defaultDate = context?.active_financial_year?.start_date ?? "2026-04-01";
  const canWrite = hasPermission("payroll:write");
  const canApprove = hasPermission("payroll:approve");

  const [employees, setEmployees] = React.useState<EmployeeSummary[]>([]);
  const [leaveTypes, setLeaveTypes] = React.useState<LeaveType[]>([]);
  const [leaveReqs, setLeaveReqs] = React.useState<LeaveRequestSummary[]>([]);
  const [attendance, setAttendance] = React.useState<AttendanceEntry[]>([]);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const [ltCode, setLtCode] = React.useState("");
  const [ltName, setLtName] = React.useState("");
  const [ltPaid, setLtPaid] = React.useState(true);

  const [lrEmpId, setLrEmpId] = React.useState("");
  const [lrTypeId, setLrTypeId] = React.useState("");
  const [lrFrom, setLrFrom] = React.useState(defaultDate);
  const [lrTo, setLrTo] = React.useState(defaultDate);
  const [lrDays, setLrDays] = React.useState("1.00");

  const [attEmpId, setAttEmpId] = React.useState("");
  const [attDate, setAttDate] = React.useState(defaultDate);
  const [attStatus, setAttStatus] = React.useState<AttendanceStatus>("PRESENT");
  const [attOt, setAttOt] = React.useState("0.00");

  const loadAll = React.useCallback(async () => {
    if (!companyId) return;
    setError(null);
    try {
      const [empList, ltList, lrList, attList] = await Promise.all([
        apiClient.listEmployees(companyId),
        apiClient.listLeaveTypes(companyId),
        apiClient.listLeaveRequests(companyId),
        apiClient.listAttendance(companyId),
      ]);
      setEmployees(empList);
      setLeaveTypes(ltList);
      setLeaveReqs(lrList);
      setAttendance(attList);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load attendance & leave.");
    }
  }, [companyId]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreateLeaveType = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId) return;
    setError(null);
    try {
      await apiClient.createLeaveType(companyId, {
        code: ltCode,
        name: ltName,
        is_paid: ltPaid,
        annual_quota_days: "12.00",
      });
      setLtCode("");
      setLtName("");
      setNotice("Leave type created.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create leave type.");
    }
  };

  const handleCreateLeaveReq = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !lrEmpId || !lrTypeId) return;
    setError(null);
    try {
      await apiClient.createLeaveRequest(companyId, {
        employee_id: lrEmpId,
        leave_type_id: lrTypeId,
        from_date: lrFrom,
        to_date: lrTo,
        days_count: lrDays,
      });
      setNotice("Leave request submitted.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to submit leave request.");
    }
  };

  const handleDecideLeave = async (leaveId: string, approve: boolean) => {
    if (!companyId) return;
    setError(null);
    try {
      await apiClient.decideLeaveRequest(companyId, leaveId, approve);
      setNotice(`Leave request ${approve ? "approved" : "rejected"}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to decide leave request.");
    }
  };

  const handleRecordAttendance = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyId || !attEmpId) return;
    setError(null);
    try {
      await apiClient.recordAttendanceBatch(companyId, [
        {
          employee_id: attEmpId,
          attendance_date: attDate,
          status: attStatus,
          overtime_hours: attOt,
        },
      ]);
      setNotice("Attendance logged.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to log attendance.");
    }
  };

  if (!context?.active_company) {
    return <Alert variant="warning">Select an active company to manage Attendance &amp; Leave.</Alert>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-[var(--lf-ink)]">
            Attendance &amp; Leave Management
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Track paid/unpaid leave &amp; daily attendance logs; LOP days automatically prorate payroll runs.
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/payroll/employees">
            <Button variant="secondary" size="sm">
              Employees &amp; Structures
            </Button>
          </Link>
          <Link href="/payroll/runs">
            <Button size="sm">Run Payroll</Button>
          </Link>
        </div>
      </div>

      {error ? <Alert variant="danger">{error}</Alert> : null}
      {notice ? <Alert variant="success">{notice}</Alert> : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Leave Types &amp; Leave Requests</CardTitle>
            <CardDescription>Unpaid approved leave automatically reduces payable days.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleCreateLeaveType} className="grid grid-cols-4 gap-2 text-xs">
              <Input aria-label="Leave type code" required placeholder="CL / LOP" value={ltCode} onChange={(e) => setLtCode(e.target.value)} />
              <Input aria-label="Leave type name" required placeholder="Casual / Loss of Pay" value={ltName} onChange={(e) => setLtName(e.target.value)} />
              <label className="flex items-center gap-1.5">
                <input type="checkbox" checked={ltPaid} onChange={(e) => setLtPaid(e.target.checked)} />
                Paid Leave
              </label>
              <Button type="submit" size="sm" variant="secondary" disabled={!canWrite}>
                Add Type
              </Button>
            </form>

            <form onSubmit={handleCreateLeaveReq} className="grid grid-cols-5 gap-2 text-xs">
              <Select aria-label="Leave request employee" required value={lrEmpId} onChange={(e) => setLrEmpId(e.target.value)}>
                <option value="">Employee</option>
                {employees.map((e) => (
                  <option key={e.id} value={e.id}>{e.employee_code}</option>
                ))}
              </Select>
              <Select aria-label="Leave request type" required value={lrTypeId} onChange={(e) => setLrTypeId(e.target.value)}>
                <option value="">Leave Type</option>
                {leaveTypes.map((lt) => (
                  <option key={lt.id} value={lt.id}>{lt.code} ({lt.is_paid ? "Paid" : "LOP"})</option>
                ))}
              </Select>
              <Input aria-label="Leave from date" type="date" value={lrFrom} onChange={(e) => setLrFrom(e.target.value)} />
              <Input aria-label="Leave to date" type="date" value={lrTo} onChange={(e) => setLrTo(e.target.value)} />
              <div className="flex gap-1">
                <Input aria-label="Leave days count" required value={lrDays} onChange={(e) => setLrDays(e.target.value)} />
                <Button type="submit" size="sm" aria-label="Submit leave request" disabled={!canWrite}>
                  <Plus className="h-3.5 w-3.5" />
                </Button>
              </div>
            </form>

            <DataTable>
              <TableHead>
                <tr>
                  <Th>Employee</Th>
                  <Th>Type / Dates</Th>
                  <Th>Status</Th>
                  <Th className="text-right">Action</Th>
                </tr>
              </TableHead>
              <TableBody>
                {leaveReqs.map((r) => (
                  <tr key={r.id}>
                    <Td className="text-xs">{r.employee_code} — {r.employee_name}</Td>
                    <Td className="text-xs">
                      {r.leave_type_code} ({r.days_count}d) · {r.from_date}
                    </Td>
                    <Td>
                      <Badge variant={r.status === "APPROVED" ? "success" : r.status === "REJECTED" ? "danger" : "warning"}>
                        {r.status}
                      </Badge>
                    </Td>
                    <Td className="text-right">
                      {r.status === "PENDING" && canApprove ? (
                        <div className="inline-flex gap-1">
                          <Button size="sm" variant="secondary" aria-label={`Approve leave for ${r.employee_code}`} onClick={() => void handleDecideLeave(r.id, true)}>
                            <Check className="h-3.5 w-3.5" />
                          </Button>
                          <Button size="sm" variant="ghost" aria-label={`Reject leave for ${r.employee_code}`} onClick={() => void handleDecideLeave(r.id, false)}>
                            <X className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      ) : null}
                    </Td>
                  </tr>
                ))}
              </TableBody>
            </DataTable>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <CalendarCheck className="h-4 w-4 text-[var(--lf-accent)]" />
              Daily Attendance Log
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleRecordAttendance} className="grid grid-cols-5 gap-2 text-xs">
              <Select aria-label="Attendance employee" required value={attEmpId} onChange={(e) => setAttEmpId(e.target.value)}>
                <option value="">Employee</option>
                {employees.map((e) => (
                  <option key={e.id} value={e.id}>{e.employee_code}</option>
                ))}
              </Select>
              <Input aria-label="Attendance date" type="date" value={attDate} onChange={(e) => setAttDate(e.target.value)} />
              <Select aria-label="Attendance status" value={attStatus} onChange={(e) => setAttStatus(e.target.value as AttendanceStatus)}>
                <option value="PRESENT">Present</option>
                <option value="HALF_DAY">Half Day</option>
                <option value="ABSENT">Absent (LOP)</option>
                <option value="PAID_LEAVE">Paid Leave</option>
                <option value="UNPAID_LEAVE">Unpaid Leave</option>
              </Select>
              <Input aria-label="Overtime hours" placeholder="OT Hrs" value={attOt} onChange={(e) => setAttOt(e.target.value)} />
              <Button type="submit" size="sm" disabled={!canWrite}>Log</Button>
            </form>

            <DataTable>
              <TableHead>
                <tr>
                  <Th>Date</Th>
                  <Th>Employee</Th>
                  <Th>Status</Th>
                  <Th className="text-right">OT Hours</Th>
                </tr>
              </TableHead>
              <TableBody>
                {attendance.map((a) => (
                  <tr key={a.id}>
                    <Td className="font-mono text-xs">{a.attendance_date}</Td>
                    <Td className="text-xs">{a.employee_code} — {a.employee_name}</Td>
                    <Td>
                      <Badge variant={a.status === "ABSENT" || a.status === "UNPAID_LEAVE" ? "danger" : "success"}>
                        {a.status}
                      </Badge>
                    </Td>
                    <Td className="text-right font-mono text-xs">{a.overtime_hours}</Td>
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
