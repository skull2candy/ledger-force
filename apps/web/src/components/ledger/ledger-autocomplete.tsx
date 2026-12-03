"use client";

import * as React from "react";
import type { LedgerSummary } from "@ledgerforge/shared";
import { cn } from "@/lib/utils";
import { Input } from "@/components/ui/input";

interface LedgerAutocompleteProps {
  ledgers: LedgerSummary[];
  value: string;
  onChange: (ledgerId: string) => void;
  disabled?: boolean;
  placeholder?: string;
  ariaLabel?: string;
}

export function LedgerAutocomplete({
  ledgers,
  value,
  onChange,
  disabled = false,
  placeholder = "Search ledger code or name...",
  ariaLabel = "Select ledger",
}: LedgerAutocompleteProps) {
  const selected = React.useMemo(
    () => ledgers.find((l) => l.id === value) ?? null,
    [ledgers, value]
  );

  const [query, setQuery] = React.useState(
    selected ? `${selected.code} — ${selected.name}` : ""
  );
  const [open, setOpen] = React.useState(false);
  const [activeIndex, setActiveIndex] = React.useState(0);
  const containerRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    if (!open) {
      setQuery(selected ? `${selected.code} — ${selected.name}` : "");
    }
  }, [selected, open]);

  React.useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const filtered = React.useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q || (selected && q === `${selected.code} — ${selected.name}`.toLowerCase())) {
      return ledgers.slice(0, 20);
    }
    return ledgers
      .filter(
        (l) =>
          l.code.toLowerCase().includes(q) ||
          l.name.toLowerCase().includes(q) ||
          l.account_group_name.toLowerCase().includes(q) ||
          l.ledger_type.toLowerCase().includes(q)
      )
      .slice(0, 20);
  }, [ledgers, query, selected]);

  const handleSelect = (ledger: LedgerSummary) => {
    onChange(ledger.id);
    setQuery(`${ledger.code} — ${ledger.name}`);
    setOpen(false);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open && (e.key === "ArrowDown" || e.key === "Enter")) {
      setOpen(true);
      return;
    }
    if (!open) return;

    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((idx) => Math.min(filtered.length - 1, idx + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((idx) => Math.max(0, idx - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const target = filtered[activeIndex];
      if (target) handleSelect(target);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <Input
        aria-label={ariaLabel}
        role="combobox"
        aria-expanded={open}
        aria-autocomplete="list"
        disabled={disabled}
        value={query}
        placeholder={placeholder}
        onFocus={() => {
          if (!disabled) {
            setOpen(true);
            setActiveIndex(0);
          }
        }}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
          setActiveIndex(0);
        }}
        onKeyDown={handleKeyDown}
        className="h-8 text-xs"
      />
      {open && !disabled ? (
        <div
          role="listbox"
          className="absolute z-30 mt-1 max-h-56 w-full min-w-[280px] overflow-y-auto rounded-md border border-[var(--lf-border-strong)] bg-[var(--lf-surface)] py-1 shadow-lg"
        >
          {filtered.length === 0 ? (
            <div className="px-3 py-2 text-xs text-[var(--lf-ink-muted)]">
              No matching active ledgers
            </div>
          ) : (
            filtered.map((ledger, idx) => (
              <button
                key={ledger.id}
                type="button"
                role="option"
                aria-selected={ledger.id === value}
                onMouseDown={(e) => {
                  e.preventDefault();
                  handleSelect(ledger);
                }}
                className={cn(
                  "flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-left text-xs",
                  idx === activeIndex
                    ? "bg-[var(--lf-accent-soft)] text-[var(--lf-accent)]"
                    : "hover:bg-[var(--lf-surface-muted)]"
                )}
              >
                <span className="min-w-0 truncate">
                  <span className="font-mono-tabular font-semibold">{ledger.code}</span>{" "}
                  <span>— {ledger.name}</span>
                </span>
                <span className="shrink-0 rounded bg-[var(--lf-surface-muted)] px-1.5 py-0.5 text-[10px] text-[var(--lf-ink-muted)]">
                  {ledger.ledger_type}
                </span>
              </button>
            ))
          )}
        </div>
      ) : null}
    </div>
  );
}
