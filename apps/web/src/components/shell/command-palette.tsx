"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Building2, RotateCcw, Search } from "lucide-react";
import { normalizeShortcutCombo } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { useShortcuts } from "@/components/providers/shortcuts-provider";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
}

const ROUTES = [
  { label: "Workspace Overview", href: "/", keyword: "dashboard home health cfo accountant board" },
  { label: "Sales Overview", href: "/sales", keyword: "sales revenue invoices receivables customer ageing collections" },
  { label: "Purchases Overview", href: "/purchases", keyword: "purchases expenses bills payables supplier ageing itc" },
  { label: "Suspense Management", href: "/suspense", keyword: "suspense clearance unreconciled bank discrepancy journal adjustment" },
  { label: "Tally Migration", href: "/tally-migration", keyword: "tally migration import csv ledgers opening balances" },
  { label: "Vouchers & Journal Register", href: "/vouchers", keyword: "voucher journal contra payment receipt sales purchase debit credit note post" },
  { label: "New Voucher Entry", href: "/vouchers/new", keyword: "create voucher entry journal" },
  { label: "Trial Balance Report", href: "/reports/trial-balance", keyword: "trial balance debit credit closing" },
  { label: "Financial Statements", href: "/reports/statements", keyword: "balance sheet profit loss p&l cash flow trial balance accounts pack year-end close comparative" },
  { label: "Books (Day Book, GL, Cash & Bank)", href: "/reports/books", keyword: "day book general ledger cash book bank book journal register" },
  { label: "Cash Flow, Fund Flow, Ageing & Cost Centres", href: "/reports/analysis", keyword: "cash flow direct indirect fund flow receivables payables ageing group summary cost centre" },
  { label: "Report Account Mappings & Branches", href: "/reports/mappings", keyword: "mapping branch schedule iii working capital" },
  { label: "Cost Accounting, Budgets & Allocations", href: "/costing/overview", keyword: "cost centre budget overhead allocation pool profile department project" },
  { label: "Project Profitability & Budget Variance", href: "/costing/analysis", keyword: "project profitability budget variance cost analysis margin" },
  { label: "Production Orders, Labour, Scrap & WIP", href: "/manufacturing/orders", keyword: "production order work order manufacturing wip material issue labour overhead scrap wastage" },
  { label: "WIP Valuation & Job Costing Report", href: "/manufacturing/wip-costing", keyword: "wip job costing variance reconciliation finished unit cost" },
  { label: "Payroll Employees, Structures & Statutory Rules", href: "/payroll/employees", keyword: "payroll employee department pan salary structure component epf esi pt tds" },
  { label: "Payroll Attendance & Leave Management", href: "/payroll/attendance-leave", keyword: "attendance leave lop overtime paid unpaid approval" },
  { label: "Payroll Runs, Payslips & GL Settlement", href: "/payroll/runs", keyword: "payroll run payslip salary payable epf challan payment voucher" },
  { label: "GST Sales, Purchase & Notes", href: "/gst/invoices", keyword: "gst invoice purchase bill credit debit note e-invoice eway" },
  { label: "GST Masters, HSN/SAC & Versioned Rules", href: "/gst/masters", keyword: "gstin pan hsn sac tax rule rcm itc" },
  { label: "GSTR-1, GSTR-3B & 2B Reconciliation", href: "/gst/returns", keyword: "gstr1 gstr3b gstr2b reconciliation return" },
  { label: "Inventory Masters (Items, UOMs & Godowns)", href: "/inventory/masters", keyword: "inventory sku stock item godown warehouse unit conversion valuation" },
  { label: "Stock Operations (Receipts, Issues, Transfers & Counts)", href: "/inventory/operations", keyword: "stock receipt issue transfer adjustment physical verification journal opening" },
  { label: "Bills of Materials & Mfg Journals", href: "/inventory/manufacturing", keyword: "bom bill of materials manufacturing journal consumption" },
  { label: "Stock Valuation, Ageing, Movements & Reorder", href: "/inventory/reports", keyword: "fifo weighted average ageing movement reorder serial gl reconciliation" },
  { label: "Bank Accounts, Cheque Books & Mappings", href: "/banking/accounts", keyword: "bank account ifsc masked cheque book leaf import mapping csv xlsx" },
  { label: "Cash & Bank Vouchers", href: "/banking/vouchers", keyword: "cash bank payment receipt contra cheque neft rtgs utr upi" },
  { label: "Bank Statement Import, Matching & BRS", href: "/banking/reconciliation", keyword: "bank reconciliation statement brs import csv xlsx match partial exception" },
  { label: "Treasury Cash Flow & Liquidity Analysis", href: "/banking/cash-flow", keyword: "cash flow liquidity uncleared deposits cheques bank balance" },
  { label: "TDS/TCS Deductor, Deductees & Section Rules", href: "/tds/masters", keyword: "tan pan deductor deductee collectee section rule lower deduction certificate" },
  { label: "TDS/TCS Withholding & Deduction Register", href: "/tds/deductions", keyword: "tds tcs deduction collection threshold calculation gl voucher" },
  { label: "TDS/TCS Challans, 26Q/27EQ Returns & Certs", href: "/tds/challans-returns", keyword: "challan bsr cin 26q 27q 27eq 16a 27d reconciliation exception" },
  { label: "Ledgers & Opening Balances", href: "/masters/ledgers", keyword: "ledger cash bank debtor creditor tax expense opening balance import export" },
  { label: "Account Groups", href: "/masters/account-groups", keyword: "coa chart of accounts subgroup asset liability equity income expense" },
  { label: "Cost Centres & Categories", href: "/masters/cost-centres", keyword: "cost centre category department project" },
  { label: "Companies Directory", href: "/companies", keyword: "company gstin create switch" },
  { label: "Financial Years & Periods", href: "/financial-years", keyword: "fy period close lock migrate" },
  { label: "Organizations & RBAC", href: "/organizations", keyword: "tenant members roles" },
  { label: "Audit Trail", href: "/audit-logs", keyword: "logs history compliance" },
  { label: "Security & MFA Settings", href: "/settings/security", keyword: "sessions totp mfa" },
];

export function CommandPalette({ open, onClose }: CommandPaletteProps) {
  const router = useRouter();
  const { context, switchCompany } = useSession();
  const [query, setQuery] = React.useState("");
  const [selectedIndex, setSelectedIndex] = React.useState(0);

  React.useEffect(() => {
    if (open) {
      setQuery("");
      setSelectedIndex(0);
    }
  }, [open]);

  const q = query.trim().toLowerCase();
  const filteredRoutes = ROUTES.filter(
    (r) => !q || r.label.toLowerCase().includes(q) || r.keyword.includes(q)
  );
  const filteredCompanies = (context?.companies ?? []).filter(
    (c) =>
      !q ||
      c.name.toLowerCase().includes(q) ||
      c.code.toLowerCase().includes(q)
  );

  React.useEffect(() => {
    setSelectedIndex(0);
  }, [q]);

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (filteredRoutes.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((prev) => (prev + 1) % filteredRoutes.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((prev) => (prev - 1 + filteredRoutes.length) % filteredRoutes.length);
    } else if (e.key === "Enter") {
      const target = filteredRoutes[selectedIndex];
      if (target) {
        e.preventDefault();
        onClose();
        router.push(target.href);
      }
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Quick Command & Navigation"
      description="Jump to any ERP screen or switch your active company with keyboard arrows and Enter."
    >
      <div className="space-y-3">
        <div className="relative">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-[var(--lf-ink-subtle)]" />
          <Input
            autoFocus
            aria-label="Search screens or companies"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleInputKeyDown}
            placeholder="Type a module, report, screen, or company name..."
            className="pl-9"
          />
        </div>

        <div className="max-h-72 space-y-3 overflow-y-auto pr-1">
          {filteredRoutes.length > 0 ? (
            <div>
              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--lf-ink-subtle)]">
                Navigation ({filteredRoutes.length})
              </div>
              <div className="space-y-1">
                {filteredRoutes.map((route, idx) => (
                  <button
                    key={route.href}
                    type="button"
                    onClick={() => {
                      onClose();
                      router.push(route.href);
                    }}
                    className={`flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-xs text-[var(--lf-ink)] ${
                      idx === selectedIndex
                        ? "bg-[var(--lf-accent-soft)] text-[var(--lf-accent)]"
                        : "hover:bg-[var(--lf-surface-muted)]"
                    }`}
                  >
                    <span>{route.label}</span>
                    <ArrowRight className="h-3.5 w-3.5 text-[var(--lf-ink-subtle)]" />
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          {filteredCompanies.length > 0 ? (
            <div>
              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--lf-ink-subtle)]">
                Switch Active Company
              </div>
              <div className="space-y-1">
                {filteredCompanies.map((company) => (
                  <button
                    key={company.id}
                    type="button"
                    onClick={async () => {
                      await switchCompany(company.id);
                      onClose();
                    }}
                    className="flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-xs text-[var(--lf-ink)] hover:bg-[var(--lf-surface-muted)]"
                  >
                    <span className="flex items-center gap-2">
                      <Building2 className="h-3.5 w-3.5 text-[var(--lf-ink-subtle)]" />
                      <span className="font-mono-tabular font-semibold">{company.code}</span>
                      <span>{company.name}</span>
                    </span>
                    {context?.active_company?.id === company.id ? (
                      <Badge variant="success">Active</Badge>
                    ) : null}
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          {filteredRoutes.length === 0 && filteredCompanies.length === 0 ? (
            <p className="py-6 text-center text-xs text-[var(--lf-ink-muted)]">
              No matching screens or companies found.
            </p>
          ) : null}
        </div>
      </div>
    </Dialog>
  );
}

export function ShortcutsDialog({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { shortcuts, updateShortcut, resetShortcuts } = useShortcuts();
  const [capturingId, setCapturingId] = React.useState<string | null>(null);
  const [bindError, setBindError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!open) {
      setCapturingId(null);
      setBindError(null);
      return;
    }
    if (!capturingId) return;

    const handleCapture = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setCapturingId(null);
        return;
      }
      const combo = normalizeShortcutCombo(e);
      if (!combo) return;
      e.preventDefault();
      const res = updateShortcut(capturingId, combo);
      if (!res.ok) {
        setBindError(res.error ?? "Unable to update shortcut.");
      } else {
        setBindError(null);
        setCapturingId(null);
      }
    };

    window.addEventListener("keydown", handleCapture);
    return () => window.removeEventListener("keydown", handleCapture);
  }, [open, capturingId, updateShortcut]);

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Keyboard Shortcuts & Configurable Keybindings"
      description="Navigate LedgerForge ERP keyboard-first. Click Rebind on any shortcut and press a new Ctrl/Alt key combination."
      className="max-w-xl"
    >
      <div className="space-y-3">
        {bindError ? <Alert variant="warning">{bindError}</Alert> : null}

        <div className="max-h-80 divide-y divide-[var(--lf-border)] overflow-y-auto pr-1 text-xs">
          {shortcuts.map((shortcut) => {
            const isCapturing = capturingId === shortcut.id;
            return (
              <div key={shortcut.id} className="flex items-center justify-between gap-2 py-2">
                <div>
                  <div className="font-medium text-[var(--lf-ink)]">{shortcut.label}</div>
                  <div className="text-[10px] uppercase tracking-wider text-[var(--lf-ink-subtle)]">
                    {shortcut.scope}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <kbd className="rounded border border-[var(--lf-border-strong)] bg-[var(--lf-surface-muted)] px-2 py-0.5 font-mono-tabular text-[11px] font-semibold text-[var(--lf-ink)]">
                    {isCapturing ? "Press Ctrl/Alt + Key..." : shortcut.combo}
                  </kbd>
                  <Button
                    type="button"
                    size="sm"
                    variant={isCapturing ? "primary" : "outline"}
                    onClick={() => {
                      setBindError(null);
                      setCapturingId(isCapturing ? null : shortcut.id);
                    }}
                    className="h-7 px-2 text-[11px]"
                  >
                    {isCapturing ? "Listening" : "Rebind"}
                  </Button>
                </div>
              </div>
            );
          })}
        </div>

        <div className="flex items-center justify-between border-t border-[var(--lf-border)] pt-3">
          <span className="text-[11px] text-[var(--lf-ink-muted)]">
            Custom bindings persist per browser workspace.
          </span>
          <Button
            type="button"
            size="sm"
            variant="secondary"
            onClick={() => {
              resetShortcuts();
              setBindError(null);
              setCapturingId(null);
            }}
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Defaults
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
