"use client";

import * as React from "react";
import Link from "next/link";
import { formatDecimalDisplay, type LedgerStatementResponse } from "@ledgerforge/shared";
import { Dialog } from "@/components/ui/dialog";
import { ErrorState, LoadingBlock } from "@/components/ui/state-blocks";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";
import { apiClient, formatApiError } from "@/lib/api-client";

interface LedgerDrilldownProps {
  companyId: string;
  ledger: { id: string; name: string };
  financialYearId: string;
  fromDate: string;
  toDate: string;
  branchId?: string;
  onClose: () => void;
}

export function LedgerDrilldown({
  companyId, ledger, financialYearId, fromDate, toDate, branchId, onClose,
}: LedgerDrilldownProps) {
  const [statement, setStatement] = React.useState<LedgerStatementResponse | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [reload, setReload] = React.useState(0);
  const ledgerId = ledger.id;
  React.useEffect(() => {
    let ignore = false;
    setError(null);
    apiClient.getGeneralLedgerStatement(companyId, {
      ledgerId, financialYearId, fromDate, toDate, branchId,
    }).then((result) => {
      if (!ignore) setStatement(result);
    }).catch((err: unknown) => {
      if (!ignore) setError(formatApiError(err));
    });
    return () => { ignore = true; };
  }, [companyId, ledgerId, financialYearId, fromDate, toDate, branchId, reload]);

  const display = (value: string) => formatDecimalDisplay(value, statement?.currency_code);
  return (
    <Dialog open onClose={onClose} title={ledger.name} description={`Ledger entries · ${fromDate} to ${toDate}`}
      className="max-w-3xl">
      {error ? <ErrorState message={error} onRetry={() => setReload((value) => value + 1)} /> :
        !statement ? <LoadingBlock label="Loading ledger entries…" /> : (
          <>
            <div className="mb-4 grid gap-2 text-sm sm:grid-cols-2">
              <div className="rounded-lg bg-[var(--lf-surface-muted)] px-3 py-2.5">
                <span className="block text-xs text-[var(--lf-ink-muted)]">Opening balance</span>
                <strong>{statement.currency_code} {display(statement.opening_balance)} {statement.opening_direction === "DEBIT" ? "Dr" : "Cr"}</strong>
              </div>
              <div className="rounded-lg bg-[var(--lf-teal-soft)] px-3 py-2.5">
                <span className="block text-xs text-[var(--lf-ink-muted)]">Closing balance</span>
                <strong>{statement.currency_code} {display(statement.closing_balance)} {statement.closing_direction === "DEBIT" ? "Dr" : "Cr"}</strong>
              </div>
            </div>
            <DataTable aria-label="Ledger entries">
              <TableHead>
                <tr>
                  <Th scope="col">Date</Th><Th scope="col">Voucher</Th>
                  <Th scope="col" className="text-right">Debit</Th><Th scope="col" className="text-right">Credit</Th>
                </tr>
              </TableHead>
              <TableBody>
                {statement.entries.map((entry) => (
                  <tr key={entry.journal_entry_id}>
                    <Td className="whitespace-nowrap">{entry.entry_date}</Td>
                    <Td>
                      <Link href={`/vouchers/${entry.voucher_id}`}
                        className="font-medium text-[var(--lf-accent)] hover:underline">{entry.voucher_number}</Link>
                      <div className="mt-0.5 text-[var(--lf-ink-muted)]">{entry.particulars}</div>
                    </Td>
                    <Td className="text-right tabular-nums">{display(entry.debit_amount)}</Td>
                    <Td className="text-right tabular-nums">{display(entry.credit_amount)}</Td>
                  </tr>
                ))}
                {statement.entries.length === 0 && (
                  <tr><Td colSpan={4} className="py-5 text-[var(--lf-ink-muted)]">No posted movements in this period.</Td></tr>
                )}
              </TableBody>
            </DataTable>
          </>
        )}
    </Dialog>
  );
}
