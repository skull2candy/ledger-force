"use client";

import * as React from "react";
import { formatCurrencyAmount } from "@ledgerforge/shared";
import { cn } from "@/lib/utils";

const PAREN_STORAGE_KEY = "ledgerforge.negativeParentheses.v1";

export function useAccountingFormatPreference() {
  const [negativeInParentheses, setNegativeInParentheses] = React.useState(true);

  React.useEffect(() => {
    try {
      const saved = window.localStorage.getItem(PAREN_STORAGE_KEY);
      if (saved === "false") setNegativeInParentheses(false);
    } catch {
      // Ignore storage errors
    }
    const onSync = () => {
      try {
        const saved = window.localStorage.getItem(PAREN_STORAGE_KEY);
        setNegativeInParentheses(saved !== "false");
      } catch {
        // Ignore storage errors
      }
    };
    window.addEventListener("ledgerforge-format-changed", onSync);
    return () => window.removeEventListener("ledgerforge-format-changed", onSync);
  }, []);

  const toggleNegativeParentheses = React.useCallback(() => {
    setNegativeInParentheses((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(PAREN_STORAGE_KEY, String(next));
        window.dispatchEvent(new Event("ledgerforge-format-changed"));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  }, []);

  return { negativeInParentheses, toggleNegativeParentheses };
}

export function AccountingNumber({
  value,
  currencyCode = "INR",
  colorize = false,
  zeroAsDash = false,
  className,
}: {
  value: string | number | null | undefined;
  currencyCode?: string;
  colorize?: boolean;
  zeroAsDash?: boolean;
  className?: string;
}) {
  const { negativeInParentheses } = useAccountingFormatPreference();

  if (value === null || value === undefined || value === "") {
    return <span className={cn("font-mono-tabular text-[var(--lf-ink-subtle)]", className)}>—</span>;
  }

  const numeric = typeof value === "number" ? value : Number(value);
  if (zeroAsDash && Number.isFinite(numeric) && Math.abs(numeric) < 0.005) {
    return <span className={cn("font-mono-tabular text-[var(--lf-ink-subtle)]", className)}>—</span>;
  }

  const formatted = formatCurrencyAmount(value, currencyCode, {
    negativeInParentheses,
  });

  const isNeg = Number.isFinite(numeric) && numeric < 0;
  const isPos = Number.isFinite(numeric) && numeric > 0;

  return (
    <span
      className={cn(
        "font-mono-tabular whitespace-nowrap",
        colorize && isPos && "text-[var(--lf-positive)]",
        colorize && isNeg && "text-[var(--lf-danger)]",
        className
      )}
    >
      {formatted}
    </span>
  );
}
