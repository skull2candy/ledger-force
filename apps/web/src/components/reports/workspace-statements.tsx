"use client";

import * as React from "react";
import { ArrowUpRight, ChevronDown, Search } from "lucide-react";
import {
  formatDecimalDisplay,
  type BalanceSheetResponse,
  type CashFlowResponse,
  type ProfitAndLossResponse,
  type StatementSectionGroup,
  type TrialBalanceResponse,
} from "@ledgerforge/shared";
import { Input } from "@/components/ui/input";
import { DataTable, TableBody, TableHead, Td, Th } from "@/components/ui/table";
import { cn } from "@/lib/utils";

export type OpenLedger = (id: string, name: string) => void;

function amount(value: string | null, currency: string) {
  return value === null ? "—" : formatDecimalDisplay(value, currency);
}

const numbers = "whitespace-nowrap text-right tabular-nums";

function LedgerLink({
  id,
  name,
  onOpen,
}: {
  id: string | null;
  name: string;
  onOpen: OpenLedger;
}) {
  return id ? (
    <button
      type="button"
      aria-label={`View ledger: ${name}`}
      onClick={() => onOpen(id, name)}
      className="inline-flex items-center gap-1.5 text-left font-medium text-[var(--lf-accent)] hover:underline"
    >
      {name}
      <ArrowUpRight aria-hidden className="no-print h-3 w-3 shrink-0 opacity-65" />
    </button>
  ) : name;
}

function SectionRows({
  section,
  currency,
  comparison,
  onOpen,
  startOpen,
}: {
  section: StatementSectionGroup;
  currency: string;
  comparison: boolean;
  onOpen: OpenLedger;
  startOpen: boolean;
}) {
  const [expanded, setExpanded] = React.useState(startOpen);
  return (
    <>
      <tr className="font-semibold">
        <Td>
          <button
            type="button"
            aria-expanded={expanded}
            onClick={() => setExpanded((open) => !open)}
            className="flex items-center gap-2 text-left hover:text-[var(--lf-accent)]"
          >
            <ChevronDown
              aria-hidden
              className={cn("no-print h-3.5 w-3.5 shrink-0 transition-transform", !expanded && "-rotate-90")}
            />
            {section.label}
          </button>
        </Td>
        <Td className={numbers}>{amount(section.total, currency)}</Td>
        {comparison && <Td className={numbers}>{amount(section.comparative_total, currency)}</Td>}
      </tr>
      {section.items.map((item, index) => (
        <tr key={item.ledger_id ?? index} className={expanded ? "" : "hidden print:table-row"}>
          <Td className="pl-8">
            <LedgerLink id={item.ledger_id} name={item.ledger_name} onOpen={onOpen} />
            {item.ledger_code && (
              <span className="ml-1.5 text-[var(--lf-ink-subtle)]">{item.ledger_code}</span>
            )}
          </Td>
          <Td className={numbers}>{amount(item.amount, currency)}</Td>
          {comparison && (
            <Td className={cn(numbers, "text-[var(--lf-ink-muted)]")}>
              {amount(item.comparative_amount, currency)}
            </Td>
          )}
        </tr>
      ))}
    </>
  );
}

function StatementTable({
  title,
  sections,
  currency,
  comparison,
  total,
  comparisonTotal,
  onOpen,
}: {
  title: string;
  sections: StatementSectionGroup[];
  currency: string;
  comparison: boolean;
  total: string;
  comparisonTotal?: string | null;
  onOpen: OpenLedger;
}) {
  return (
    <div className="min-w-0">
      <h3 className="mb-2.5 text-sm font-semibold">{title}</h3>
      <DataTable aria-label={title}>
        <TableHead>
          <tr>
            <Th scope="col">Account</Th>
            <Th scope="col" className="text-right">Current</Th>
            {comparison && <Th scope="col" className="text-right">Comparative</Th>}
          </tr>
        </TableHead>
        <TableBody>
          {sections.map((section, index) => (
            <SectionRows
              key={section.section}
              section={section}
              currency={currency}
              comparison={comparison}
              onOpen={onOpen}
              startOpen={index === 0}
            />
          ))}
          {sections.length === 0 && (
            <tr>
              <Td colSpan={comparison ? 3 : 2} className="py-5 text-[var(--lf-ink-muted)]">
                No balances for this period.
              </Td>
            </tr>
          )}
        </TableBody>
        <tfoot className="border-t border-[var(--lf-border)] bg-[var(--lf-teal-soft)] font-semibold">
          <tr>
            <Td>Total</Td>
            <Td className={numbers}>{amount(total, currency)}</Td>
            {comparison && <Td className={numbers}>{amount(comparisonTotal ?? null, currency)}</Td>}
          </tr>
        </tfoot>
      </DataTable>
    </div>
  );
}

function TieOut({ good, label, detail }: { good: boolean; label: string; detail: string }) {
  return (
    <div className={cn(
      "mb-5 flex flex-wrap items-center justify-between gap-2 rounded-xl border px-4 py-2.5 text-sm",
      good
        ? "border-[var(--lf-positive)]/20 bg-[var(--lf-positive-soft)]"
        : "border-[var(--lf-danger)]/25 bg-[var(--lf-danger-soft)]",
    )}>
      <span className={cn("font-semibold", good ? "text-[var(--lf-positive)]" : "text-[var(--lf-danger)]")}>
        {label}
      </span>
      <span className="text-xs text-[var(--lf-ink-muted)]">{detail}</span>
    </div>
  );
}

export function BalanceStatement({ report, onOpen }: { report: BalanceSheetResponse; onOpen: OpenLedger }) {
  const currency = report.currency_code;
  const comparison = Boolean(report.comparative_as_of_date);
  return (
    <>
      <TieOut
        good={report.is_reconciled}
        label={report.is_reconciled ? "Balance Sheet reconciled" : "Balance Sheet out of balance"}
        detail={report.is_reconciled
          ? "Assets equal equity and liabilities"
          : `Difference ${currency} ${amount(report.difference, currency)}`}
      />
      <div className="grid gap-5 xl:grid-cols-2">
        <StatementTable
          title="Assets"
          sections={report.assets}
          currency={currency}
          comparison={comparison}
          total={report.total_assets}
          comparisonTotal={report.comparative_total_assets}
          onOpen={onOpen}
        />
        <StatementTable
          title="Equity & liabilities"
          sections={report.equity_and_liabilities}
          currency={currency}
          comparison={comparison}
          total={report.total_equity_and_liabilities}
          comparisonTotal={report.comparative_total_equity_and_liabilities}
          onOpen={onOpen}
        />
      </div>
    </>
  );
}

export function ProfitStatement({ report, onOpen }: { report: ProfitAndLossResponse; onOpen: OpenLedger }) {
  const currency = report.currency_code;
  const comparison = Boolean(report.comparative_from_date);
  const summary = [
    { label: "Gross profit", value: report.gross_profit },
    { label: "Total expenses", value: report.total_expense },
    { label: "Net profit / loss", value: report.net_profit },
  ];
  return (
    <>
      <div className="mb-5 grid gap-2.5 sm:grid-cols-3">
        {summary.map(({ label, value }) => (
          <div key={label} className="rounded-xl border border-[var(--lf-border)] bg-[var(--lf-surface-muted)] px-4 py-3">
            <div className="text-xs text-[var(--lf-ink-muted)]">{label}</div>
            <div className="mt-1 font-semibold tabular-nums">{currency} {amount(value, currency)}</div>
          </div>
        ))}
      </div>
      <div className="grid gap-5 xl:grid-cols-2">
        <StatementTable title="Income" sections={report.income_sections} currency={currency}
          comparison={comparison} total={report.total_income} onOpen={onOpen} />
        <StatementTable title="Expenses" sections={report.expense_sections} currency={currency}
          comparison={comparison} total={report.total_expense} onOpen={onOpen} />
      </div>
    </>
  );
}

export function CashFlowStatement({ report, onOpen }: { report: CashFlowResponse; onOpen: OpenLedger }) {
  const [activity, setActivity] = React.useState(0);
  const currency = report.currency_code;
  const groups = [
    { label: "Operating", items: report.operating_items, net: report.net_operating },
    { label: "Investing", items: report.investing_items, net: report.net_investing },
    { label: "Financing", items: report.financing_items, net: report.net_financing },
  ];
  const maximum = Math.max(1, ...groups.map((group) => Math.abs(Number(group.net))));
  return (
    <>
      <TieOut
        good={report.is_reconciled}
        label={report.is_reconciled ? "Cash Flow reconciled" : "Cash Flow difference"}
        detail={`Opening ${currency} ${amount(report.opening_cash_and_equivalents, currency)} · Net change ${currency} ${amount(report.net_change_in_cash, currency)}`}
      />
      <div className="no-print mb-4 grid gap-2.5 sm:grid-cols-3">
        {groups.map((group, index) => (
          <button
            key={group.label}
            type="button"
            aria-pressed={activity === index}
            onClick={() => setActivity(index)}
            className={cn(
              "rounded-xl border p-3.5 text-left transition-colors",
              activity === index
                ? "border-[var(--lf-teal)] bg-[var(--lf-teal-soft)]"
                : "border-[var(--lf-border)] hover:bg-[var(--lf-surface-muted)]",
            )}
          >
            <span className="block text-xs font-semibold">{group.label}</span>
            <span className="mt-1 block text-lg font-semibold tabular-nums">{amount(group.net, currency)}</span>
            <span aria-hidden className="mt-3 block h-1.5 overflow-hidden rounded-full bg-[var(--lf-border)]">
              <span
                className={cn("block h-full rounded-full", Number(group.net) < 0
                  ? "bg-[var(--lf-warning)]" : "bg-[var(--lf-teal)]")}
                style={{ width: `${(Math.abs(Number(group.net)) / maximum) * 100}%` }}
              />
            </span>
          </button>
        ))}
      </div>
      {groups.map((group, index) => (
        <div key={group.label} className={activity === index ? "print:mb-4" : "hidden print:mb-4 print:block"}>
          <DataTable aria-label={`${group.label} cash flows`}>
            <TableHead>
              <tr>
                <Th scope="col">{group.label} cash flows</Th>
                <Th scope="col" className="text-right">Amount</Th>
              </tr>
            </TableHead>
            <TableBody>
              {group.items.map((item) => (
                <tr key={item.ledger_id ?? item.label}>
                  <Td><LedgerLink id={item.ledger_id} name={item.label} onOpen={onOpen} /></Td>
                  <Td className={numbers}>{amount(item.amount, currency)}</Td>
                </tr>
              ))}
              {group.items.length === 0 && (
                <tr><Td colSpan={2} className="py-5 text-[var(--lf-ink-muted)]">No cash movement.</Td></tr>
              )}
            </TableBody>
            <tfoot className="bg-[var(--lf-teal-soft)] font-semibold">
              <tr><Td>Net {group.label.toLowerCase()} cash</Td><Td className={numbers}>{amount(group.net, currency)}</Td></tr>
            </tfoot>
          </DataTable>
        </div>
      ))}
    </>
  );
}

export function TrialBalanceStatement({ report, onOpen }: { report: TrialBalanceResponse; onOpen: OpenLedger }) {
  const [search, setSearch] = React.useState("");
  const query = search.trim().toLowerCase();
  const rows = query ? report.rows.filter((row) =>
    [row.ledger_code, row.ledger_name, row.account_group_name].some((text) => text.toLowerCase().includes(query))
  ) : report.rows;
  const values = [
    report.total_opening_debit, report.total_opening_credit, report.total_period_debit,
    report.total_period_credit, report.total_closing_debit, report.total_closing_credit,
  ];
  return (
    <>
      <TieOut good={report.is_balanced}
        label={report.is_balanced ? "Trial Balance reconciled" : "Trial Balance out of balance"}
        detail={`Closing debit ${amount(report.total_closing_debit, report.currency_code)} · Closing credit ${amount(report.total_closing_credit, report.currency_code)}`}
      />
      <div className="no-print relative mb-3 max-w-xs">
        <Search aria-hidden className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[var(--lf-ink-subtle)]" />
        <Input className="pl-9" aria-label="Search trial balance" placeholder="Find a ledger or group"
          value={search} onChange={(event) => setSearch(event.target.value)} />
      </div>
      <DataTable aria-label="Trial Balance">
        <TableHead>
          <tr>
            <Th scope="col">Ledger</Th>
            {["Open Dr", "Open Cr", "Movement Dr", "Movement Cr", "Close Dr", "Close Cr"].map((header) => (
              <Th key={header} scope="col" className="text-right">{header}</Th>
            ))}
          </tr>
        </TableHead>
        <TableBody>
          {rows.map((row) => (
            <tr key={row.ledger_id}>
              <Td>
                <LedgerLink id={row.ledger_id} name={row.ledger_name} onOpen={onOpen} />
                <div className="mt-0.5 text-[var(--lf-ink-muted)]">{row.ledger_code} · {row.account_group_name}</div>
              </Td>
              {[row.opening_debit, row.opening_credit, row.period_debit, row.period_credit,
                row.closing_debit, row.closing_credit].map((value, index) => (
                <Td key={index} className={numbers}>{amount(value, report.currency_code)}</Td>
              ))}
            </tr>
          ))}
          {rows.length === 0 && (
            <tr><Td colSpan={7} className="py-5 text-[var(--lf-ink-muted)]">No matching ledger balances.</Td></tr>
          )}
        </TableBody>
        <tfoot className="bg-[var(--lf-teal-soft)] font-semibold">
          <tr>
            <Td>{query ? "Full report totals" : "Totals"}</Td>
            {values.map((value, index) => <Td key={index} className={numbers}>{amount(value, report.currency_code)}</Td>)}
          </tr>
        </tfoot>
      </DataTable>
    </>
  );
}
