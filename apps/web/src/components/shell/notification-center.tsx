"use client";

import * as React from "react";
import { Bell, CheckCheck, Trash2 } from "lucide-react";
import { useNotifications } from "@/components/providers/notification-provider";
import { cn } from "@/lib/utils";

export function NotificationCenter() {
  const { notifications, unreadCount, markAllRead, clearNotifications } = useNotifications();
  const [open, setOpen] = React.useState(false);
  const headingId = React.useId();
  const panelId = React.useId();
  const trigger = React.useRef<HTMLButtonElement>(null);

  return (
    <div className="relative" onKeyDown={(event) => {
      if (open && event.key === "Escape") {
        event.stopPropagation();
        setOpen(false);
        trigger.current?.focus();
      }
    }}>
      <button
        ref={trigger}
        type="button"
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next && unreadCount > 0) {
            markAllRead();
          }
        }}
        aria-label="Notifications"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        className="relative rounded-lg p-1.5 text-[var(--lf-ink-muted)] transition-colors hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)]"
      >
        <Bell className="h-4 w-4" />
        {unreadCount > 0 ? (
          <span className="absolute -top-0.5 -right-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[var(--lf-accent)] px-1 font-mono-tabular text-[9px] font-bold text-[var(--lf-accent-ink)]">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        ) : null}
      </button>

      {open ? (
        <>
          <div className="fixed inset-0 z-30" onClick={() => setOpen(false)} aria-hidden="true" />
          <div id={panelId} role="region" aria-labelledby={headingId}
            className="fixed inset-x-2 top-14 z-40 rounded-xl border border-[var(--lf-border-strong)] bg-[var(--lf-surface)] shadow-xl sm:absolute sm:inset-x-auto sm:top-auto sm:right-0 sm:mt-2 sm:w-80">
            <div className="flex items-center justify-between border-b border-[var(--lf-border)] px-3.5 py-2.5">
              <span id={headingId} className="text-xs font-semibold text-[var(--lf-ink)]">Workspace Activity</span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={markAllRead}
                  className="inline-flex items-center gap-1 rounded px-1.5 py-1 text-[11px] text-[var(--lf-ink-muted)] hover:bg-[var(--lf-surface-muted)]"
                >
                  <CheckCheck className="h-3 w-3" /> Read
                </button>
                <button
                  type="button"
                  onClick={clearNotifications}
                  className="inline-flex items-center gap-1 rounded px-1.5 py-1 text-[11px] text-[var(--lf-ink-muted)] hover:bg-[var(--lf-surface-muted)]"
                >
                  <Trash2 className="h-3 w-3" /> Clear
                </button>
              </div>
            </div>
            <div className="max-h-72 divide-y divide-[var(--lf-border)] overflow-y-auto">
              {notifications.length === 0 ? (
                <div className="px-4 py-6 text-center text-xs text-[var(--lf-ink-subtle)]">
                  No recent workspace notifications.
                </div>
              ) : (
                notifications.map((n) => (
                  <div
                    key={n.id}
                    className={cn(
                      "px-3.5 py-2.5 text-xs",
                      !n.read && "bg-[var(--lf-accent-soft)]/35"
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--lf-ink)]">{n.title}</span>
                      <span className="font-mono-tabular text-[10px] text-[var(--lf-ink-subtle)]">
                        {n.timestamp}
                      </span>
                    </div>
                    {n.message ? (
                      <div className="mt-0.5 text-[11px] text-[var(--lf-ink-muted)]">
                        {n.message}
                      </div>
                    ) : null}
                  </div>
                ))
              )}
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
