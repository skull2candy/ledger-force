"use client";

import { useParams } from "next/navigation";
import { GstInvoiceWorkspace } from "@/components/gst/gst-invoice-workspace";

export default function GstInvoiceDetailPage() {
  const params = useParams<{ invoiceId: string }>();
  return <GstInvoiceWorkspace invoiceId={params.invoiceId} />;
}
