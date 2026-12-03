"use client";

import * as React from "react";
import { KEYBOARD_SHORTCUTS, type KeyboardShortcut } from "@ledgerforge/shared";

const STORAGE_KEY = "ledgerforge.shortcuts.v1";

interface ShortcutsContextValue {
  shortcuts: KeyboardShortcut[];
  getCombo: (id: string) => string;
  updateShortcut: (id: string, nextCombo: string) => { ok: boolean; error?: string };
  resetShortcuts: () => void;
}

const ShortcutsContext = React.createContext<ShortcutsContextValue | undefined>(undefined);

export function ShortcutsProvider({ children }: { children: React.ReactNode }) {
  const [overrides, setOverrides] = React.useState<Record<string, string>>({});

  React.useEffect(() => {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as Record<string, string>;
        if (parsed && typeof parsed === "object") {
          setOverrides(parsed);
        }
      }
    } catch {
      // Ignore invalid persisted shortcuts payload
    }
  }, []);

  const shortcuts = React.useMemo<KeyboardShortcut[]>(
    () =>
      KEYBOARD_SHORTCUTS.map((sc) => ({
        ...sc,
        combo: overrides[sc.id] ?? sc.combo,
      })),
    [overrides]
  );

  const getCombo = React.useCallback(
    (id: string) => overrides[id] ?? KEYBOARD_SHORTCUTS.find((s) => s.id === id)?.combo ?? "",
    [overrides]
  );

  const updateShortcut = React.useCallback(
    (id: string, nextCombo: string): { ok: boolean; error?: string } => {
      const normalized = nextCombo.trim();
      if (!normalized) {
        return { ok: false, error: "Shortcut combo cannot be empty." };
      }
      const conflict = shortcuts.find(
        (s) => s.id !== id && s.combo.toLowerCase() === normalized.toLowerCase()
      );
      if (conflict) {
        return {
          ok: false,
          error: `'${normalized}' is already bound to "${conflict.label}".`,
        };
      }
      setOverrides((prev) => {
        const next = { ...prev, [id]: normalized };
        try {
          window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
        } catch {
          // Ignore storage quota errors
        }
        return next;
      });
      return { ok: true };
    },
    [shortcuts]
  );

  const resetShortcuts = React.useCallback(() => {
    setOverrides({});
    try {
      window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      // Ignore storage errors
    }
  }, []);

  return (
    <ShortcutsContext.Provider value={{ shortcuts, getCombo, updateShortcut, resetShortcuts }}>
      {children}
    </ShortcutsContext.Provider>
  );
}

export function useShortcuts(): ShortcutsContextValue {
  const ctx = React.useContext(ShortcutsContext);
  if (!ctx) {
    throw new Error("useShortcuts must be used inside ShortcutsProvider");
  }
  return ctx;
}
