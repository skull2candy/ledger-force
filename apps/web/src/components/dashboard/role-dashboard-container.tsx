"use client";

import * as React from "react";
import { Briefcase, ClipboardCheck, Landmark, SlidersHorizontal } from "lucide-react";
import type { ExecutiveSummaryResponse } from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ExecutiveCfoView } from "@/components/dashboard/executive-cfo-view";
import { AccountantCommandView } from "@/components/dashboard/accountant-command-view";
import { BoardDirectorsView } from "@/components/dashboard/board-directors-view";

type DashboardPersona = "cfo" | "accountant" | "board";

const WIDGET_DEFINITIONS = [
  { id: "kpis", label: "Top Financial KPIs (10 Metrics)" },
  { id: "ratios_alerts", label: "Health Ratios & Alerts" },
  { id: "trend_charts", label: "Revenue, Profit & Cash Flow Trends" },
  { id: "composition_ageing", label: "Income/Expense Mix & AR/AP Ageing" },
  { id: "capital_concentration", label: "Working Capital, Budget & Concentration" },
];

const STORAGE_KEY_WIDGETS = "lf_dashboard_widgets_v1";

function defaultPersonaForRole(role?: string): DashboardPersona {
  if (role === "accountant") return "accountant";
  if (role === "auditor" || role === "viewer") return "board";
  return "cfo";
}

interface RoleDashboardContainerProps {
  summary: ExecutiveSummaryResponse;
  onRefresh: () => void | Promise<void>;
}

export function RoleDashboardContainer({ summary, onRefresh }: RoleDashboardContainerProps) {
  const { context } = useSession();
  const role = context?.active_company?.role ?? context?.active_organization?.role ?? "org_owner";

  const [persona, setPersona] = React.useState<DashboardPersona>(() =>
    defaultPersonaForRole(role)
  );
  const [customizing, setCustomizing] = React.useState(false);
  const [visibleWidgets, setVisibleWidgets] = React.useState<Record<string, boolean>>({});

  React.useEffect(() => {
    setPersona(defaultPersonaForRole(role));
  }, [role]);

  React.useEffect(() => {
    if (typeof window === "undefined") return;
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY_WIDGETS);
      if (raw) {
        const parsed = JSON.parse(raw) as Record<string, boolean>;
        setVisibleWidgets(parsed);
      }
    } catch {
      // ignore invalid storage payload
    }
  }, []);

  function toggleWidget(id: string) {
    setVisibleWidgets((prev) => {
      const next = { ...prev, [id]: prev[id] === false };
      try {
        window.localStorage.setItem(STORAGE_KEY_WIDGETS, JSON.stringify(next));
      } catch {
        // ignore storage write failure
      }
      return next;
    });
  }

  return (
    <div className="space-y-4">
      <Tabs value={persona} onValueChange={(v) => setPersona(v as DashboardPersona)}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <TabsList>
            <TabsTrigger value="cfo" className="gap-1.5">
              <Briefcase className="h-3.5 w-3.5" />
              <span>CFO Executive</span>
            </TabsTrigger>
            <TabsTrigger value="accountant" className="gap-1.5">
              <ClipboardCheck className="h-3.5 w-3.5" />
              <span>Accountant Command</span>
            </TabsTrigger>
            <TabsTrigger value="board" className="gap-1.5">
              <Landmark className="h-3.5 w-3.5" />
              <span>Board of Directors</span>
            </TabsTrigger>
          </TabsList>

          <div className="flex items-center gap-2">
            <Badge variant="outline" className="hidden sm:inline-flex">
              Role default: {role.replaceAll("_", " ")}
            </Badge>
            {persona === "cfo" ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setCustomizing((prev) => !prev)}
                aria-expanded={customizing}
              >
                <SlidersHorizontal className="mr-1.5 h-3.5 w-3.5" />
                Customize Widgets
              </Button>
            ) : null}
          </div>
        </div>

        {customizing && persona === "cfo" ? (
          <div className="mt-3 rounded-xl border border-[var(--lf-border)] bg-[var(--lf-surface)] p-4">
            <div className="mb-2 text-xs font-semibold text-[var(--lf-ink)]">
              Visible CFO Executive Sections
            </div>
            <div className="flex flex-wrap gap-2">
              {WIDGET_DEFINITIONS.map((w) => {
                const enabled = visibleWidgets[w.id] !== false;
                return (
                  <button
                    key={w.id}
                    type="button"
                    onClick={() => toggleWidget(w.id)}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                      enabled
                        ? "border-[var(--lf-accent)] bg-[var(--lf-accent-soft)] text-[var(--lf-accent)]"
                        : "border-[var(--lf-border)] bg-[var(--lf-bg)] text-[var(--lf-ink-muted)]"
                    }`}
                  >
                    {enabled ? "✓ " : ""}
                    {w.label}
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}

        <TabsContent value="cfo">
          <ExecutiveCfoView summary={summary} visibleWidgets={visibleWidgets} />
        </TabsContent>
        <TabsContent value="accountant">
          <AccountantCommandView summary={summary} onRefresh={onRefresh} />
        </TabsContent>
        <TabsContent value="board">
          <BoardDirectorsView summary={summary} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
