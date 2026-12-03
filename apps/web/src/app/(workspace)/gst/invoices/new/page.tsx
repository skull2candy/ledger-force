"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import type { GstDocumentType } from "@ledgerforge/shared";
import { GstInvoiceWorkspace } from "@/components/gst/gst-invoice-workspace";

const VALID_TYPES: ReadonlySet<string> = new Set([
  "SALES_INVOICE",
  "PURCHASE_BILL",
  "CREDIT_NOTE",
  "DEBIT_NOTE",
]);

function NewGstInvoiceInner() {
  const searchParams = useSearchParams();
  const rawType = searchParams.get("type") ?? "SALES_INVOICE";
  const initialType: GstDocumentType = VALID_TYPES.has(rawType)
    ? (rawType as GstDocumentType)
    : "SALES_INVOICE";
  return <GstInvoiceWorkspace initialDocumentType={initialType} />;
}

export default function NewGstInvoicePage() {
  return (
    <React.Suspense
      fallback={
        <div className="p-6 text-xs text-[var(--lf-ink-muted)]">
          Loading GST invoice composer...
        </div>
      }
    >
      <NewGstInvoiceInner />
    </React.Suspense>
  );
}
