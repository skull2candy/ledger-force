"use client";

import * as React from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatCurrencyAmount, getCurrencySymbol } from "@ledgerforge/shared";
import type {
  ExecutiveAgeingBucket,
  ExecutiveBreakdownItem,
  ExecutiveMonthlyPoint,
} from "@ledgerforge/shared";

const SERIES_COLORS = [
  "var(--lf-chart-1)",
  "var(--lf-chart-2)",
  "var(--lf-chart-3)",
  "var(--lf-chart-4)",
  "var(--lf-chart-5)",
  "var(--lf-chart-6)",
];

function compactAxisValue(val: number, currencyCode: string): string {
  const sym = getCurrencySymbol(currencyCode);
  const abs = Math.abs(val);
  const sign = val < 0 ? "-" : "";
  if (currencyCode === "INR") {
    if (abs >= 10_000_000) return `${sign}${sym}${(abs / 10_000_000).toFixed(1)}Cr`;
    if (abs >= 100_000) return `${sign}${sym}${(abs / 100_000).toFixed(1)}L`;
    if (abs >= 1_000) return `${sign}${sym}${(abs / 1_000).toFixed(0)}K`;
    return `${sign}${sym}${abs.toFixed(0)}`;
  }
  if (abs >= 1_000_000) return `${sign}${sym}${(abs / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `${sign}${sym}${(abs / 1_000).toFixed(0)}K`;
  return `${sign}${sym}${abs.toFixed(0)}`;
}

function makeTooltipFormatter(currencyCode: string) {
  return (value: unknown) => {
    const num = typeof value === "number" ? value : Number(value ?? 0);
    return formatCurrencyAmount(Number.isFinite(num) ? num : 0, currencyCode);
  };
}

const TOOLTIP_STYLE: React.CSSProperties = {
  backgroundColor: "var(--lf-surface)",
  border: "1px solid var(--lf-border-strong)",
  borderRadius: "8px",
  fontSize: "11px",
  color: "var(--lf-ink)",
  boxShadow: "0 4px 12px rgba(15, 23, 42, 0.08)",
};

export function RevenueExpenseBarChart({
  data,
  currencyCode,
}: {
  data: ExecutiveMonthlyPoint[];
  currencyCode: string;
}) {
  const parsed = data.map((d) => ({
    label: d.label,
    Revenue: Number(d.revenue),
    Expenses: Number(d.expenses),
  }));
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={parsed} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--lf-chart-grid)" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }} />
          <YAxis
            tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }}
            tickFormatter={(v) => compactAxisValue(Number(v), currencyCode)}
            width={64}
          />
          <Tooltip contentStyle={TOOLTIP_STYLE} formatter={makeTooltipFormatter(currencyCode)} />
          <Legend wrapperStyle={{ fontSize: "11px" }} />
          <Bar dataKey="Revenue" fill="var(--lf-chart-1)" radius={[4, 4, 0, 0]} maxBarSize={26} />
          <Bar dataKey="Expenses" fill="var(--lf-chart-4)" radius={[4, 4, 0, 0]} maxBarSize={26} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function ProfitTrendAreaChart({
  data,
  currencyCode,
}: {
  data: ExecutiveMonthlyPoint[];
  currencyCode: string;
}) {
  const parsed = data.map((d) => ({
    label: d.label,
    "Gross Profit": Number(d.gross_profit),
    "Net Profit": Number(d.net_profit),
  }));
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={parsed} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--lf-chart-grid)" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }} />
          <YAxis
            tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }}
            tickFormatter={(v) => compactAxisValue(Number(v), currencyCode)}
            width={64}
          />
          <Tooltip contentStyle={TOOLTIP_STYLE} formatter={makeTooltipFormatter(currencyCode)} />
          <Legend wrapperStyle={{ fontSize: "11px" }} />
          <Area
            type="monotone"
            dataKey="Gross Profit"
            stroke="var(--lf-chart-3)"
            fill="var(--lf-chart-3)"
            fillOpacity={0.14}
            strokeWidth={2}
          />
          <Area
            type="monotone"
            dataKey="Net Profit"
            stroke="var(--lf-chart-2)"
            fill="var(--lf-chart-2)"
            fillOpacity={0.18}
            strokeWidth={2}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function CashInflowOutflowChart({
  data,
  currencyCode,
}: {
  data: ExecutiveMonthlyPoint[];
  currencyCode: string;
}) {
  const parsed = data.map((d) => ({
    label: d.label,
    Inflow: Number(d.cash_inflow),
    Outflow: Number(d.cash_outflow),
  }));
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={parsed} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--lf-chart-grid)" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }} />
          <YAxis
            tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }}
            tickFormatter={(v) => compactAxisValue(Number(v), currencyCode)}
            width={64}
          />
          <Tooltip contentStyle={TOOLTIP_STYLE} formatter={makeTooltipFormatter(currencyCode)} />
          <Legend wrapperStyle={{ fontSize: "11px" }} />
          <Bar dataKey="Inflow" fill="var(--lf-positive)" radius={[4, 4, 0, 0]} maxBarSize={24} />
          <Bar dataKey="Outflow" fill="var(--lf-danger)" radius={[4, 4, 0, 0]} maxBarSize={24} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function CashAndWorkingCapitalChart({
  data,
  currencyCode,
  mode = "cash",
}: {
  data: ExecutiveMonthlyPoint[];
  currencyCode: string;
  mode?: "cash" | "working_capital" | "both";
}) {
  const parsed = data.map((d) => ({
    label: d.label,
    "Cash & Bank": Number(d.cash_balance),
    "Working Capital": Number(d.working_capital),
  }));
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={parsed} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--lf-chart-grid)" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }} />
          <YAxis
            tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }}
            tickFormatter={(v) => compactAxisValue(Number(v), currencyCode)}
            width={64}
          />
          <Tooltip contentStyle={TOOLTIP_STYLE} formatter={makeTooltipFormatter(currencyCode)} />
          <Legend wrapperStyle={{ fontSize: "11px" }} />
          {mode === "cash" || mode === "both" ? (
            <Line
              type="monotone"
              dataKey="Cash & Bank"
              stroke="var(--lf-chart-2)"
              strokeWidth={2.2}
              dot={{ r: 2.5 }}
            />
          ) : null}
          {mode === "working_capital" || mode === "both" ? (
            <Line
              type="monotone"
              dataKey="Working Capital"
              stroke="var(--lf-chart-1)"
              strokeWidth={2.2}
              dot={{ r: 2.5 }}
            />
          ) : null}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function CompositionChart({
  items,
  currencyCode,
  variant = "bar",
}: {
  items: ExecutiveBreakdownItem[];
  currencyCode: string;
  variant?: "bar" | "donut";
}) {
  const parsed = items.map((item) => ({
    name: item.name.length > 22 ? `${item.name.slice(0, 20)}…` : item.name,
    fullName: item.name,
    value: Math.abs(Number(item.amount)),
    share: item.share_pct ? `${item.share_pct}%` : undefined,
  }));

  if (variant === "donut") {
    return (
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={parsed}
              dataKey="value"
              nameKey="name"
              innerRadius={56}
              outerRadius={84}
              paddingAngle={2}
            >
              {parsed.map((_, idx) => (
                <Cell key={idx} fill={SERIES_COLORS[idx % SERIES_COLORS.length]} />
              ))}
            </Pie>
            <Tooltip contentStyle={TOOLTIP_STYLE} formatter={makeTooltipFormatter(currencyCode)} />
            <Legend wrapperStyle={{ fontSize: "11px" }} />
          </PieChart>
        </ResponsiveContainer>
      </div>
    );
  }

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={parsed} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 4 }}>
          <CartesianGrid stroke="var(--lf-chart-grid)" strokeDasharray="3 3" horizontal={false} />
          <XAxis
            type="number"
            tick={{ fontSize: 10, fill: "var(--lf-ink-subtle)" }}
            tickFormatter={(v) => compactAxisValue(Number(v), currencyCode)}
          />
          <YAxis
            type="category"
            dataKey="name"
            width={118}
            tick={{ fontSize: 11, fill: "var(--lf-ink)" }}
          />
          <Tooltip contentStyle={TOOLTIP_STYLE} formatter={makeTooltipFormatter(currencyCode)} />
          <Bar dataKey="value" radius={[0, 4, 4, 0]} maxBarSize={20}>
            {parsed.map((_, idx) => (
              <Cell key={idx} fill={SERIES_COLORS[idx % SERIES_COLORS.length]} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function AgeingBucketChart({
  data,
  currencyCode,
  mode = "both",
}: {
  data: ExecutiveAgeingBucket[];
  currencyCode: string;
  mode?: "receivables" | "payables" | "both";
}) {
  const parsed = data.map((d) => ({
    bucket: d.bucket,
    Receivables: Number(d.receivables),
    Payables: Number(d.payables),
  }));
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={parsed} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--lf-chart-grid)" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="bucket" tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }} />
          <YAxis
            tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }}
            tickFormatter={(v) => compactAxisValue(Number(v), currencyCode)}
            width={64}
          />
          <Tooltip contentStyle={TOOLTIP_STYLE} formatter={makeTooltipFormatter(currencyCode)} />
          <Legend wrapperStyle={{ fontSize: "11px" }} />
          {mode === "receivables" || mode === "both" ? (
            <Bar dataKey="Receivables" fill="var(--lf-chart-1)" radius={[4, 4, 0, 0]} maxBarSize={26} />
          ) : null}
          {mode === "payables" || mode === "both" ? (
            <Bar dataKey="Payables" fill="var(--lf-chart-4)" radius={[4, 4, 0, 0]} maxBarSize={26} />
          ) : null}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function BudgetVsActualChart({
  items,
  currencyCode,
}: {
  items: ExecutiveBreakdownItem[];
  currencyCode: string;
}) {
  const parsed = items.map((item) => ({
    name: item.name.length > 16 ? `${item.name.slice(0, 14)}…` : item.name,
    Budget: Number(item.amount),
    Actual: Number(item.secondary_amount ?? 0),
  }));
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={parsed} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--lf-chart-grid)" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="name" tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }} />
          <YAxis
            tick={{ fontSize: 11, fill: "var(--lf-ink-subtle)" }}
            tickFormatter={(v) => compactAxisValue(Number(v), currencyCode)}
            width={64}
          />
          <Tooltip contentStyle={TOOLTIP_STYLE} formatter={makeTooltipFormatter(currencyCode)} />
          <Legend wrapperStyle={{ fontSize: "11px" }} />
          <Bar dataKey="Budget" fill="var(--lf-chart-3)" radius={[4, 4, 0, 0]} maxBarSize={26} />
          <Bar dataKey="Actual" fill="var(--lf-chart-2)" radius={[4, 4, 0, 0]} maxBarSize={26} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
