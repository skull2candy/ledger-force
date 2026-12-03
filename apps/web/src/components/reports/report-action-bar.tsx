"use client";

import * as React from "react";
import { FileDown, FileSpreadsheet, Printer } from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { Button } from "@/components/ui/button";

interface ReportActionBarProps {
  companyId: string;
  reportSlug: string;
  exportParams?: Record<string, string | undefined>;
}

export function ReportActionBar({
  companyId,
  reportSlug,
  exportParams,
}: ReportActionBarProps) {
  return (
    <div className="no-print flex flex-wrap items-center gap-1.5">
      <Button
        type="button"
        size="sm"
        variant="outline"
        onClick={() => window.print()}
      >
        <Printer className="h-3.5 w-3.5" />
        Print
      </Button>
      <a
        href={apiClient.reportExportUrl(companyId, reportSlug, "xlsx", exportParams)}
        className="inline-flex h-8 items-center gap-1.5 rounded-md border border-[var(--lf-border-strong)] bg-[var(--lf-surface)] px-2.5 text-xs font-medium text-[var(--lf-ink)] hover:bg-[var(--lf-surface-muted)]"
      >
        <FileSpreadsheet className="h-3.5 w-3.5 text-[var(--lf-accent)]" />
        Excel (.xlsx)
      </a>
      <a
        href={apiClient.reportExportUrl(companyId, reportSlug, "pdf", exportParams)}
        className="inline-flex h-8 items-center gap-1.5 rounded-md border border-[var(--lf-border-strong)] bg-[var(--lf-surface)] px-2.5 text-xs font-medium text-[var(--lf-ink)] hover:bg-[var(--lf-surface-muted)]"
      >
        <FileDown className="h-3.5 w-3.5 text-[var(--lf-danger)]" />
        PDF
      </a>
    </div>
  );
}
