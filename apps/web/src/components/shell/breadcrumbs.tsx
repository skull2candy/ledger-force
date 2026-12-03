"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronRight, Home } from "lucide-react";

const SEGMENT_LABELS: Record<string, string> = {
  companies: "Companies",
  "financial-years": "Financial Years",
  organizations: "Organization & RBAC",
  "audit-logs": "Audit Trail",
  settings: "Settings",
  security: "Security & MFA",
  masters: "Accounting Masters",
  ledgers: "Ledgers & Opening Balances",
  "account-groups": "Account Groups",
  "cost-centres": "Cost Centres & Categories",
  vouchers: "Vouchers & Journal Register",
  new: "New Entry",
  reports: "Financial Reports",
  "trial-balance": "Trial Balance",
  statements: "Financial Statements",
  books: "Books & Registers",
  analysis: "Analysis",
  mappings: "Report Mappings",
  gst: "GST & Compliance",
  invoices: "Invoices & Bills",
  returns: "GSTR-1, 3B & Recon",
  inventory: "Inventory & Warehousing",
  operations: "Stock Operations",
  manufacturing: "Manufacturing",
  orders: "Production Orders & WIP",
  "wip-costing": "WIP & Job Costing",
  banking: "Banking & Treasury",
  accounts: "Bank Accounts & Cheques",
  reconciliation: "Statements & BRS",
  "cash-flow": "Liquidity & Cash Flow",
  tds: "TDS & TCS Statutory",
  deductions: "Deductions & Calculation",
  "challans-returns": "Challans, 26Q & Certs",
  costing: "Cost & Budgets",
  overview: "Budgets & Allocations",
  payroll: "Payroll & Statutory",
  employees: "Employees & Rules",
  "attendance-leave": "Attendance & Leave",
  runs: "Payroll Runs & Payslips",
  sales: "Sales Overview",
  purchases: "Purchases Overview",
  suspense: "Suspense Management",
  "tally-migration": "Tally Migration",
};

const NON_LINK_PARENTS = new Set([
  "masters",
  "reports",
  "gst",
  "inventory",
  "banking",
  "tds",
  "costing",
  "manufacturing",
  "payroll",
  "settings",
]);

export function Breadcrumbs() {
  const pathname = usePathname();
  const segments = React.useMemo(
    () => pathname.split("/").filter(Boolean),
    [pathname]
  );

  return (
    <nav aria-label="Breadcrumb" className="no-print flex items-center gap-1.5 text-[11px] text-[var(--lf-ink-muted)]">
      <Link
        href="/"
        className="inline-flex items-center gap-1 rounded px-1 py-0.5 hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)]"
      >
        <Home className="h-3 w-3" />
        <span>Workspace</span>
      </Link>
      {segments.map((seg, idx) => {
        const href = `/${segments.slice(0, idx + 1).join("/")}`;
        const label = SEGMENT_LABELS[seg] ?? (seg.length > 20 ? `${seg.slice(0, 8)}...` : seg);
        const isLast = idx === segments.length - 1;
        const canLink = !isLast && !NON_LINK_PARENTS.has(seg);

        return (
          <React.Fragment key={href}>
            <ChevronRight className="h-3 w-3 text-[var(--lf-ink-subtle)]" />
            {isLast ? (
              <span aria-current="page" className="font-medium text-[var(--lf-ink)]">
                {label}
              </span>
            ) : canLink ? (
              <Link
                href={href}
                className="rounded px-1 py-0.5 hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)]"
              >
                {label}
              </Link>
            ) : (
              <span className="px-1 py-0.5">{label}</span>
            )}
          </React.Fragment>
        );
      })}
    </nav>
  );
}
