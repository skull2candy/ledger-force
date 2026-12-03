"use client";

import * as React from "react";
import Link from "next/link";
import { CheckCircle2, ClipboardList } from "lucide-react";
import {
  formatDecimalDisplay,
  type WipJobCostingReportResponse,
} from "@ledgerforge/shared";
import { useSession } from "@/components/providers/session-provider";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";

export default function WipJobCostingPage() {
  const { context } = useSession();
  const companyId = context?.active_company?.id ?? "";
  const currency = context?.active_company?.base_currency ?? "INR";

  const [report, setReport] = React.useState<WipJobCostingReportResponse | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!companyId) return;
    setError(null);
    apiClient
      .getWipJobCostingReport(companyId)
      .then(setReport)
      .catch((err) =>
        setError(err instanceof ApiClientError ? err.message : "Failed to load WIP & Job Costing report.")
      );
  }, [companyId]);

  if (!context?.active_company) {
    return <Alert variant="warning">Select an active company to view WIP &amp; Job Costing.</Alert>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-[var(--lf-ink)]">
            WIP Valuation &amp; Job Costing Reconciliation
          </h1>
          <p className="text-xs text-[var(--lf-ink-muted)]">
            Work-order job cost breakdown (Material, Labour, Overhead, Scrap, Wastage, FG Unit Cost) reconciled against GL WIP.
          </p>
        </div>
        <Link href="/manufacturing/orders">
          <Button variant="secondary" size="sm">
            Back to Production Orders
          </Button>
        </Link>
      </div>

      {error ? <Alert variant="danger">{error}</Alert> : null}

      {report ? (
        <>
          <Alert variant={report.reconciled ? "success" : "warning"}>
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="flex items-center gap-1.5 font-medium">
                <CheckCircle2 className="h-4 w-4" />
                WIP Subledger ({formatDecimalDisplay(report.total_wip_subledger, currency)}) vs GL WIP (
                {formatDecimalDisplay(report.gl_wip_closing_balance, currency)}) — Variance:{" "}
                {formatDecimalDisplay(report.gl_difference, currency)}
              </span>
              <Badge variant={report.reconciled ? "success" : "danger"}>
                {report.reconciled ? "RECONCILED" : "VARIANCE DETECTED"}
              </Badge>
            </div>
          </Alert>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-sm">
                <ClipboardList className="h-4 w-4 text-[var(--lf-accent)]" />
                Job Costing Sheet by Production Order
              </CardTitle>
              <CardDescription>{report.orders.length} production work orders tracked.</CardDescription>
            </CardHeader>
            <CardContent>
              <DataTable>
                <TableHead>
                  <tr>
                    <Th>Work Order</Th>
                    <Th>Item</Th>
                    <Th>Status</Th>
                    <Th className="text-right">Material</Th>
                    <Th className="text-right">Labour + Ovh</Th>
                    <Th className="text-right">Scrap / Wastage</Th>
                    <Th className="text-right">FG Cost</Th>
                    <Th className="text-right">Unit Cost</Th>
                    <Th className="text-right">WIP Bal</Th>
                  </tr>
                </TableHead>
                <TableBody>
                  {report.orders.map((o) => (
                    <tr key={o.order_id}>
                      <Td className="font-mono text-xs">{o.order_number}</Td>
                      <Td>
                        <div className="text-xs font-medium">{o.finished_item_name}</div>
                        <div className="font-mono text-[10px] text-[var(--lf-ink-subtle)]">
                          Qty: {o.produced_quantity} / {o.planned_quantity}
                        </div>
                      </Td>
                      <Td>
                        <Badge variant={o.status === "COMPLETED" || o.status === "CLOSED" ? "success" : "warning"}>
                          {o.status}
                        </Badge>
                      </Td>
                      <Td className="text-right font-mono">{formatDecimalDisplay(o.material_cost, currency)}</Td>
                      <Td className="text-right font-mono">
                        {formatDecimalDisplay(
                          (Number(o.labour_cost) + Number(o.overhead_cost)).toFixed(4),
                          currency
                        )}
                      </Td>
                      <Td className="text-right font-mono text-xs">
                        -{o.scrap_credit} / -{o.wastage_cost}
                      </Td>
                      <Td className="text-right font-mono">{formatDecimalDisplay(o.finished_cost, currency)}</Td>
                      <Td className="text-right font-mono">
                        {formatDecimalDisplay(o.unit_finished_cost, currency)}
                      </Td>
                      <Td className="text-right font-mono font-medium">
                        {formatDecimalDisplay(o.wip_balance, currency)}
                      </Td>
                    </tr>
                  ))}
                </TableBody>
              </DataTable>
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
