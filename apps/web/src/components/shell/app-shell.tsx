"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Building2 } from "lucide-react";
import { normalizeShortcutCombo } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { useTheme } from "@/components/providers/theme-provider";
import { useShortcuts } from "@/components/providers/shortcuts-provider";
import { useNotifications } from "@/components/providers/notification-provider";
import { Sidebar } from "@/components/shell/sidebar";
import { Topbar } from "@/components/shell/topbar";
import { Breadcrumbs } from "@/components/shell/breadcrumbs";
import { CommandPalette, ShortcutsDialog } from "@/components/shell/command-palette";
import { Dialog } from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

const SIDEBAR_STORAGE_KEY = "ledgerforge.sidebarCollapsed.v1";

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { context, loading, switchCompany } = useSession();
  const { toggleTheme } = useTheme();
  const { shortcuts } = useShortcuts();
  const { notify } = useNotifications();
  const [collapsed, setCollapsed] = React.useState(false);
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [commandOpen, setCommandOpen] = React.useState(false);
  const [companyDialogOpen, setCompanyDialogOpen] = React.useState(false);
  const [shortcutsOpen, setShortcutsOpen] = React.useState(false);

  React.useEffect(() => {
    try {
      const saved = window.localStorage.getItem(SIDEBAR_STORAGE_KEY);
      if (saved === "true") setCollapsed(true);
    } catch {
      // Ignore storage access errors
    }
  }, []);

  const toggleCollapsed = React.useCallback(() => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  }, []);

  React.useEffect(() => {
    if (!loading && !context) {
      router.replace("/login");
    }
  }, [loading, context, router]);

  React.useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (shortcutsOpen) return;
      const combo = normalizeShortcutCombo(e);
      if (!combo) return;

      const matched = shortcuts.find(
        (s) => s.combo.toLowerCase() === combo.toLowerCase()
      );
      if (!matched) return;

      if (matched.id === "command-palette") {
        e.preventDefault();
        setCommandOpen((prev) => !prev);
      } else if (matched.id === "company-switcher") {
        e.preventDefault();
        setCompanyDialogOpen((prev) => !prev);
      } else if (matched.id === "shortcut-help") {
        e.preventDefault();
        setShortcutsOpen((prev) => !prev);
      } else if (matched.id === "toggle-theme") {
        e.preventDefault();
        toggleTheme();
      } else if (matched.href) {
        e.preventDefault();
        router.push(matched.href);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [router, shortcuts, shortcutsOpen, toggleTheme]);

  if (loading || !context) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="flex min-h-screen items-center justify-center bg-[var(--lf-bg)] text-xs text-[var(--lf-ink-muted)]"
      >
        Loading workspace context...
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-[var(--lf-bg)] text-[var(--lf-ink)]">
      <a
        href="#lf-main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-[var(--lf-accent)] focus:px-3 focus:py-1.5 focus:text-xs focus:font-semibold focus:text-[var(--lf-accent-ink)]"
      >
        Skip to workspace content
      </a>

      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={toggleCollapsed}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          onOpenMobileMenu={() => setMobileOpen(true)}
          onOpenCommandPalette={() => setCommandOpen(true)}
          onOpenCompanySwitcher={() => setCompanyDialogOpen(true)}
          onOpenShortcuts={() => setShortcutsOpen(true)}
        />

        <main id="lf-main-content" className="flex-1 overflow-y-auto px-4 pb-8 pt-3 sm:px-6">
          <div className="mx-auto max-w-[1600px] space-y-5">
            <Breadcrumbs />
            {children}
          </div>
        </main>
      </div>

      <CommandPalette open={commandOpen} onClose={() => setCommandOpen(false)} />
      <ShortcutsDialog open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} />

      <Dialog
        open={companyDialogOpen}
        onClose={() => setCompanyDialogOpen(false)}
        title="Switch Active Company"
        description="Choose the company whose books and financial periods you are operating in."
      >
        <div className="space-y-2">
          {context.companies.length === 0 ? (
            <div className="space-y-3 text-xs text-[var(--lf-ink-muted)]">
              <p>No companies created yet in {context.active_organization?.name}.</p>
              <Button
                onClick={() => {
                  setCompanyDialogOpen(false);
                  router.push("/companies");
                }}
              >
                Create First Company
              </Button>
            </div>
          ) : (
            context.companies.map((company) => (
              <button
                key={company.id}
                type="button"
                onClick={async () => {
                  await switchCompany(company.id);
                  notify({
                    variant: "success",
                    title: "Active company switched",
                    message: `${company.code} — ${company.name}`,
                  });
                  setCompanyDialogOpen(false);
                }}
                className="flex w-full items-center justify-between rounded-md border border-[var(--lf-border)] px-3.5 py-2.5 text-left text-xs hover:bg-[var(--lf-surface-muted)]"
              >
                <div className="flex items-center gap-2.5">
                  <Building2 className="h-4 w-4 text-[var(--lf-ink-subtle)]" />
                  <div>
                    <div className="font-medium text-[var(--lf-ink)]">
                      {company.name}
                    </div>
                    <div className="font-mono-tabular text-[11px] text-[var(--lf-ink-subtle)]">
                      {company.code} · {company.base_currency} · {company.timezone}
                    </div>
                  </div>
                </div>
                {context.active_company?.id === company.id ? (
                  <Badge variant="success">Active</Badge>
                ) : (
                  <Badge variant="neutral">{company.role}</Badge>
                )}
              </button>
            ))
          )}
        </div>
      </Dialog>
    </div>
  );
}
