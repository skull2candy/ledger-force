"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ArrowLeftRight,
  BadgePercent,
  Banknote,
  BarChart3,
  BookOpen,
  Boxes,
  Building2,
  CalendarCheck,
  CalendarRange,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  CreditCard,
  Factory,
  FileBarChart2,
  FileCheck2,
  FileSpreadsheet,
  FileUp,
  FolderTree,
  GitCompareArrows,
  Landmark,
  Layers,
  LayoutDashboard,
  Network,
  Package,
  PieChart,
  Receipt,
  ReceiptText,
  Scale,
  ScaleIcon,
  Settings,
  Settings2,
  ShieldAlert,
  ShieldCheck,
  ShoppingBag,
  ShoppingCart,
  Tags,
  TrendingUp,
  Users,
  Wallet,
  Wrench,
  X,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useSession } from "@/components/providers/session-provider";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

interface NavLeaf {
  href: string;
  label: string;
  shortcut?: string;
  icon: LucideIcon;
  badge?: string;
}

interface NavSection {
  id: string;
  label: string;
  icon: LucideIcon;
  href?: string;
  shortcut?: string;
  items?: NavLeaf[];
}

const NAV_SECTIONS: NavSection[] = [
  {
    id: "overview",
    label: "Overview",
    icon: LayoutDashboard,
    href: "/",
    shortcut: "Alt+1",
  },
  {
    id: "accounting",
    label: "Accounting",
    icon: BookOpen,
    items: [
      { href: "/vouchers", label: "Vouchers & Journals", shortcut: "Alt+V", icon: ReceiptText },
      { href: "/masters/ledgers", label: "Ledgers", shortcut: "Alt+5", icon: Wallet },
      { href: "/masters/account-groups", label: "Account Groups", shortcut: "Alt+6", icon: FolderTree },
      { href: "/masters/cost-centres", label: "Cost Centres", shortcut: "Alt+7", icon: Network },
      { href: "/reports/trial-balance", label: "Trial Balance", shortcut: "Alt+T", icon: FileSpreadsheet },
      { href: "/reports/books", label: "Day Book & Registers", icon: BookOpen },
    ],
  },
  {
    id: "sales",
    label: "Sales",
    icon: ShoppingBag,
    items: [
      { href: "/sales", label: "Sales Overview", icon: TrendingUp },
      { href: "/gst/invoices", label: "Invoices & Credit Notes", icon: Receipt },
    ],
  },
  {
    id: "purchases",
    label: "Purchases",
    icon: ShoppingCart,
    items: [
      { href: "/purchases", label: "Purchases Overview", icon: ShoppingCart },
      { href: "/gst/invoices?tab=purchase", label: "Bills & Debit Notes", icon: FileSpreadsheet },
    ],
  },
  {
    id: "banking",
    label: "Banking",
    icon: Landmark,
    items: [
      { href: "/banking/reconciliation", label: "Statements & BRS", icon: GitCompareArrows },
      { href: "/banking/accounts", label: "Bank Accounts & Cheques", icon: CreditCard },
      { href: "/banking/vouchers", label: "Cash & Bank Vouchers", icon: Wallet },
      { href: "/banking/cash-flow", label: "Liquidity & Cash Flow", icon: TrendingUp },
    ],
  },
  {
    id: "inventory",
    label: "Inventory",
    icon: Package,
    items: [
      { href: "/inventory/masters", label: "Items, UOMs & Godowns", icon: Package },
      { href: "/inventory/operations", label: "Stock Docs & Transfers", icon: ArrowLeftRight },
      { href: "/inventory/reports", label: "Valuation & Ageing", icon: Boxes },
    ],
  },
  {
    id: "taxation",
    label: "GST & Taxation",
    icon: BadgePercent,
    items: [
      { href: "/gst/masters", label: "GST Masters & Tax Rules", icon: Tags },
      { href: "/gst/returns", label: "GSTR-1, 3B & Recon", icon: Landmark },
      { href: "/tds/masters", label: "TAN, Deductees & Rules", icon: BadgePercent },
      { href: "/tds/deductions", label: "TDS Deductions", icon: ClipboardCheck },
      { href: "/tds/challans-returns", label: "Challans, 26Q & Certs", icon: FileCheck2 },
    ],
  },
  {
    id: "payroll",
    label: "Payroll",
    icon: Users,
    items: [
      { href: "/payroll/employees", label: "Employees & Rules", icon: Users },
      { href: "/payroll/attendance-leave", label: "Attendance & Leave", icon: CalendarCheck },
      { href: "/payroll/runs", label: "Payroll Runs & Payslips", shortcut: "Alt+Y", icon: Banknote },
    ],
  },
  {
    id: "manufacturing",
    label: "Manufacturing",
    icon: Factory,
    items: [
      { href: "/inventory/manufacturing", label: "BOMs & Conversions", icon: Factory },
      { href: "/manufacturing/orders", label: "Production Orders & WIP", shortcut: "Alt+M", icon: Wrench },
      { href: "/manufacturing/wip-costing", label: "Job Costing & WIP Recon", icon: BarChart3 },
    ],
  },
  {
    id: "reports",
    label: "Reports & Analytics",
    icon: FileBarChart2,
    items: [
      { href: "/reports/statements", label: "Financial Statements", icon: Scale },
      { href: "/reports/analysis", label: "Cash Flow & Ageing", icon: FileBarChart2 },
      { href: "/costing/overview", label: "Budgets & Allocations", shortcut: "Alt+O", icon: Layers },
      { href: "/costing/analysis", label: "Profitability & Variance", icon: PieChart },
      { href: "/reports/mappings", label: "Report Mappings", icon: Settings2 },
    ],
  },
  {
    id: "suspense",
    label: "Suspense Management",
    icon: ScaleIcon,
    href: "/suspense",
  },
  {
    id: "migration",
    label: "Tally Migration",
    icon: FileUp,
    href: "/tally-migration",
  },
  {
    id: "audit",
    label: "Audit & Compliance",
    icon: ShieldAlert,
    href: "/audit-logs",
  },
  {
    id: "settings",
    label: "Settings",
    icon: Settings,
    items: [
      { href: "/companies", label: "Companies", shortcut: "Alt+2", icon: Building2 },
      { href: "/financial-years", label: "Financial Years", shortcut: "Alt+3", icon: CalendarRange },
      { href: "/organizations", label: "Organizations & RBAC", shortcut: "Alt+4", icon: Users },
      { href: "/settings/security", label: "Security & Governance", icon: ShieldCheck },
    ],
  },
];

function isHrefActive(pathname: string, href: string): boolean {
  const cleanHref = href.split("?")[0];
  if (cleanHref === "/") return pathname === "/";
  return pathname === cleanHref || pathname.startsWith(`${cleanHref}/`);
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const pathname = usePathname();
  const { context } = useSession();

  const [openSections, setOpenSections] = React.useState<Record<string, boolean>>({
    accounting: true,
    banking: true,
    reports: true,
  });

  // Automatically expand the section matching the current route.
  React.useEffect(() => {
    const activeSection = NAV_SECTIONS.find((section) =>
      section.items?.some((item) => isHrefActive(pathname, item.href))
    );
    if (activeSection) {
      setOpenSections((prev) =>
        prev[activeSection.id] ? prev : { ...prev, [activeSection.id]: true }
      );
    }
  }, [pathname]);

  function toggleSection(sectionId: string) {
    setOpenSections((prev) => ({ ...prev, [sectionId]: !prev[sectionId] }));
  }

  const content = (
    <TooltipProvider delayDuration={180}>
      <div className="flex h-full flex-col border-r border-[var(--lf-border)] bg-[var(--lf-surface)]">
        <div className="flex h-14 shrink-0 items-center justify-between border-b border-[var(--lf-border)] px-3.5">
          <Link href="/" onClick={onCloseMobile} className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--lf-accent)] text-xs font-bold tracking-tight text-[var(--lf-accent-ink)] shadow-sm">
              <svg viewBox="0 0 24 24" className="h-4.5 w-4.5" fill="none" stroke="currentColor" strokeWidth="2.2">
                <path d="M5 4v16h7" strokeLinecap="round" strokeLinejoin="round" />
                <path d="M13 8h6M13 13h5M13 18V8" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
            {!collapsed ? (
              <div className="min-w-0">
                <div className="truncate text-sm font-semibold tracking-tight text-[var(--lf-ink)]">
                  LedgerForge
                </div>
                <div className="truncate text-[10px] font-semibold uppercase tracking-widest text-[var(--lf-ink-subtle)]">
                  Financial Cloud
                </div>
              </div>
            ) : null}
          </Link>

          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden rounded-md p-1.5 text-[var(--lf-ink-subtle)] transition-colors hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)] lg:inline-flex"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3" aria-label="Primary navigation">
          {NAV_SECTIONS.map((section) => {
            const SectionIcon = section.icon;

            if (section.href) {
              const active = isHrefActive(pathname, section.href);
              const linkNode = (
                <Link
                  key={section.id}
                  href={section.href}
                  onClick={onCloseMobile}
                  className={cn(
                    "group relative flex items-center justify-between rounded-lg px-2.5 py-2 text-xs font-medium transition-colors",
                    active
                      ? "bg-[var(--lf-accent-soft)] text-[var(--lf-accent)] font-semibold"
                      : "text-[var(--lf-ink-muted)] hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)]"
                  )}
                >
                  {active ? (
                    <span
                      aria-hidden="true"
                      className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-full bg-[var(--lf-accent)]"
                    />
                  ) : null}
                  <span className="flex min-w-0 items-center gap-2.5">
                    <SectionIcon className="h-4 w-4 shrink-0" />
                    {!collapsed ? <span className="truncate">{section.label}</span> : null}
                  </span>
                  {!collapsed && section.shortcut ? (
                    <kbd className="rounded border border-[var(--lf-border)] bg-[var(--lf-bg)] px-1.5 py-0.5 font-mono-tabular text-[10px] text-[var(--lf-ink-subtle)]">
                      {section.shortcut}
                    </kbd>
                  ) : null}
                </Link>
              );

              if (collapsed) {
                return (
                  <Tooltip key={section.id}>
                    <TooltipTrigger asChild>{linkNode}</TooltipTrigger>
                    <TooltipContent side="right">{section.label}</TooltipContent>
                  </Tooltip>
                );
              }
              return linkNode;
            }

            const items = section.items ?? [];
            const sectionActive = items.some((item) => isHrefActive(pathname, item.href));
            const isOpen = !!openSections[section.id];

            if (collapsed) {
              const primaryHref = items[0]?.href ?? "/";
              return (
                <Tooltip key={section.id}>
                  <TooltipTrigger asChild>
                    <Link
                      href={primaryHref}
                      onClick={onCloseMobile}
                      className={cn(
                        "relative flex items-center justify-center rounded-lg p-2 text-xs font-medium transition-colors",
                        sectionActive
                          ? "bg-[var(--lf-accent-soft)] text-[var(--lf-accent)]"
                          : "text-[var(--lf-ink-muted)] hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)]"
                      )}
                    >
                      <SectionIcon className="h-4 w-4 shrink-0" />
                      <span className="sr-only">{section.label}</span>
                    </Link>
                  </TooltipTrigger>
                  <TooltipContent side="right" className="max-w-xs">
                    <div className="font-semibold">{section.label}</div>
                    <div className="mt-1 flex flex-col gap-0.5 text-[11px] opacity-85">
                      {items.map((sub) => sub.label).join(" · ")}
                    </div>
                  </TooltipContent>
                </Tooltip>
              );
            }

            return (
              <div key={section.id} className="space-y-0.5">
                <button
                  type="button"
                  onClick={() => toggleSection(section.id)}
                  aria-expanded={isOpen}
                  className={cn(
                    "flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs font-medium transition-colors",
                    sectionActive
                      ? "text-[var(--lf-ink)] font-semibold"
                      : "text-[var(--lf-ink-muted)] hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)]"
                  )}
                >
                  <span className="flex min-w-0 items-center gap-2.5">
                    <SectionIcon
                      className={cn(
                        "h-4 w-4 shrink-0",
                        sectionActive ? "text-[var(--lf-accent)]" : "text-[var(--lf-ink-subtle)]"
                      )}
                    />
                    <span className="truncate">{section.label}</span>
                  </span>
                  <ChevronDown
                    className={cn(
                      "h-3.5 w-3.5 shrink-0 text-[var(--lf-ink-subtle)] transition-transform duration-150",
                      isOpen ? "rotate-180" : ""
                    )}
                  />
                </button>

                {isOpen ? (
                  <div className="ml-4 space-y-0.5 border-l border-[var(--lf-border)] pl-2.5">
                    {items.map((item) => {
                      const active = isHrefActive(pathname, item.href);
                      const ItemIcon = item.icon;
                      return (
                        <Link
                          key={item.href}
                          href={item.href}
                          onClick={onCloseMobile}
                          className={cn(
                            "flex items-center justify-between rounded-md px-2 py-1.5 text-[12px] transition-colors",
                            active
                              ? "bg-[var(--lf-accent-soft)] font-semibold text-[var(--lf-accent)]"
                              : "text-[var(--lf-ink-muted)] hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)]"
                          )}
                        >
                          <span className="flex min-w-0 items-center gap-2">
                            <ItemIcon className="h-3.5 w-3.5 shrink-0" />
                            <span className="truncate">{item.label}</span>
                          </span>
                          {item.shortcut ? (
                            <kbd className="rounded border border-[var(--lf-border)] bg-[var(--lf-bg)] px-1 py-0.5 font-mono-tabular text-[9px] text-[var(--lf-ink-subtle)]">
                              {item.shortcut}
                            </kbd>
                          ) : null}
                        </Link>
                      );
                    })}
                  </div>
                ) : null}
              </div>
            );
          })}
        </nav>

        <div className="shrink-0 border-t border-[var(--lf-border)] bg-[var(--lf-surface-muted)]/60 p-3 text-[11px] text-[var(--lf-ink-muted)]">
          {!collapsed ? (
            <div className="space-y-1">
              <div className="truncate font-semibold text-[var(--lf-ink)]">
                {context?.active_organization?.name ?? "No organization"}
              </div>
              <div className="flex items-center justify-between gap-2 text-[var(--lf-ink-subtle)]">
                <span className="truncate">
                  {context?.active_company
                    ? `${context.active_company.code} · ${context.active_company.base_currency}`
                    : "No company selected"}
                </span>
                {context?.active_financial_year ? (
                  <span className="shrink-0 rounded bg-[var(--lf-surface)] px-1.5 py-0.5 font-mono-tabular text-[10px] border border-[var(--lf-border)]">
                    {context.active_financial_year.label}
                  </span>
                ) : null}
              </div>
            </div>
          ) : (
            <div className="text-center font-mono-tabular text-[10px] font-semibold">
              {context?.active_company?.code ?? "--"}
            </div>
          )}
        </div>
      </div>
    </TooltipProvider>
  );

  return (
    <>
      <aside
        className={cn(
          "hidden shrink-0 transition-[width] duration-200 lg:block",
          collapsed ? "w-[68px]" : "w-64"
        )}
      >
        <div className="sticky top-0 h-screen">{content}</div>
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/50 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 h-full w-72 shadow-xl">
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="absolute top-3.5 right-3 z-20 rounded-md p-1 text-[var(--lf-ink-subtle)] hover:bg-[var(--lf-surface-muted)]"
            >
              <X className="h-4 w-4" />
            </button>
            {content}
          </div>
        </div>
      ) : null}
    </>
  );
}
