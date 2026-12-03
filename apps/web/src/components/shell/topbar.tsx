"use client";

import * as React from "react";
import {
  Building2,
  CalendarRange,
  ChevronDown,
  Keyboard,
  LogOut,
  Menu,
  Moon,
  Search,
  Shield,
  Sun,
} from "lucide-react";
import { useSession } from "@/components/providers/session-provider";
import { useTheme } from "@/components/providers/theme-provider";
import { useNotifications } from "@/components/providers/notification-provider";
import { Badge } from "@/components/ui/badge";
import { NotificationCenter } from "@/components/shell/notification-center";
import { useAccountingFormatPreference } from "@/components/ui/accounting-number";

interface TopbarProps {
  onOpenMobileMenu: () => void;
  onOpenCommandPalette: () => void;
  onOpenCompanySwitcher: () => void;
  onOpenShortcuts: () => void;
}

export function Topbar({
  onOpenMobileMenu,
  onOpenCommandPalette,
  onOpenCompanySwitcher,
  onOpenShortcuts,
}: TopbarProps) {
  const { context, switchFinancialYear, logout } = useSession();
  const { theme, toggleTheme } = useTheme();
  const { notify } = useNotifications();
  const { negativeInParentheses, toggleNegativeParentheses } = useAccountingFormatPreference();

  const activeRole =
    context?.active_company?.role ?? context?.active_organization?.role ?? "member";

  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center justify-between gap-2 border-b border-[var(--lf-border)] bg-[var(--lf-surface)]/95 px-3 backdrop-blur supports-[backdrop-filter]:bg-[var(--lf-surface)]/85 lg:px-6">
      <div className="flex min-w-0 items-center gap-2">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="inline-flex rounded-lg p-1.5 text-[var(--lf-ink-muted)] hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)] lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>

        <button
          type="button"
          onClick={onOpenCompanySwitcher}
          aria-haspopup="dialog"
          className="flex min-w-0 items-center gap-2 rounded-lg border border-[var(--lf-border)] bg-[var(--lf-surface)] px-2.5 py-1.5 text-left text-xs transition-colors hover:bg-[var(--lf-surface-muted)]"
        >
          <Building2 aria-hidden className="h-3.5 w-3.5 shrink-0 text-[var(--lf-accent)]" />
          {context?.active_company && <span className="sr-only">Active company</span>}
          <span className="max-w-[140px] truncate font-semibold text-[var(--lf-ink)] sm:max-w-[210px]">
            {context?.active_company?.name ?? "Select Company"}
          </span>
          {context?.active_company ? (
            <span className="hidden rounded bg-[var(--lf-surface-muted)] px-1.5 py-0.5 font-mono-tabular text-[10px] font-medium text-[var(--lf-ink-muted)] sm:inline">
              {context.active_company.code}
            </span>
          ) : null}
          <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[var(--lf-ink-subtle)]" />
        </button>

        {context?.financial_years && context.financial_years.length > 0 ? (
          <div className="hidden items-center gap-1.5 rounded-lg border border-[var(--lf-border)] bg-[var(--lf-surface)] px-2.5 py-1 text-xs md:flex">
            <CalendarRange className="h-3.5 w-3.5 text-[var(--lf-teal)]" />
            <select
              aria-label="Active financial year"
              value={context.active_financial_year?.id ?? ""}
              onChange={async (e) => {
                const fyId = e.target.value;
                if (!fyId) return;
                await switchFinancialYear(fyId);
                notify({
                  variant: "success",
                  title: "Financial year switched",
                });
              }}
              className="bg-transparent pr-1 font-mono-tabular text-xs font-medium text-[var(--lf-ink)] focus:outline-none"
            >
              {context.financial_years.map((fy) => (
                <option key={fy.id} value={fy.id}>
                  {fy.label} {fy.status === "CLOSED" ? "(Closed)" : ""}
                </option>
              ))}
            </select>
          </div>
        ) : (
          <Badge variant="warning" className="hidden md:inline-flex">
            No active FY
          </Badge>
        )}
      </div>

      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={onOpenCommandPalette}
          className="hidden items-center gap-2 rounded-lg border border-[var(--lf-border)] bg-[var(--lf-bg)] px-2.5 py-1.5 text-xs text-[var(--lf-ink-subtle)] transition-colors hover:border-[var(--lf-border-strong)] hover:text-[var(--lf-ink)] md:flex md:w-52 lg:w-64"
        >
          <Search className="h-3.5 w-3.5 shrink-0" />
          <span className="flex-1 truncate text-left">Jump to page or action…</span>
          <kbd className="rounded border border-[var(--lf-border)] bg-[var(--lf-surface)] px-1.5 py-0.5 font-mono-tabular text-[10px]">
            Ctrl+K
          </kbd>
        </button>

        <button
          type="button"
          onClick={toggleNegativeParentheses}
          aria-label="Toggle negative number parentheses format"
          title={
            negativeInParentheses
              ? "Negative numbers shown as (₹1,000.00) — click for -₹1,000.00"
              : "Negative numbers shown as -₹1,000.00 — click for (₹1,000.00)"
          }
          className="hidden h-8 items-center rounded-lg border border-[var(--lf-border)] px-2 font-mono-tabular text-[11px] font-medium text-[var(--lf-ink-muted)] transition-colors hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)] xl:inline-flex"
        >
          {negativeInParentheses ? "(₹)" : "-₹"}
        </button>

        <NotificationCenter />

        <button
          type="button"
          onClick={onOpenShortcuts}
          aria-label="Keyboard shortcuts"
          title="Keyboard shortcuts (?)"
          className="hidden rounded-lg p-1.5 text-[var(--lf-ink-muted)] transition-colors hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)] sm:inline-flex"
        >
          <Keyboard className="h-4 w-4" />
        </button>

        <button
          type="button"
          onClick={toggleTheme}
          aria-label="Toggle color theme"
          title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          className="rounded-lg p-1.5 text-[var(--lf-ink-muted)] transition-colors hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)]"
        >
          {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>

        <div className="hidden items-center gap-2 border-l border-[var(--lf-border)] pl-2.5 sm:flex">
          <div className="text-right">
            <div className="max-w-[130px] truncate text-xs font-semibold text-[var(--lf-ink)]">
              {context?.user.full_name}
            </div>
            <div className="flex items-center justify-end gap-1 text-[10px] text-[var(--lf-ink-subtle)]">
              <Shield className="h-2.5 w-2.5 text-[var(--lf-teal)]" />
              <span className="capitalize">{activeRole.replaceAll("_", " ")}</span>
            </div>
          </div>
          <button
            type="button"
            onClick={() => logout()}
            aria-label="Sign out"
            title="Sign out"
            className="rounded-lg p-1.5 text-[var(--lf-ink-muted)] transition-colors hover:bg-[var(--lf-danger-soft)] hover:text-[var(--lf-danger)]"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </header>
  );
}
