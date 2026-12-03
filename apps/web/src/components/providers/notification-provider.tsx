"use client";

import * as React from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import { cn } from "@/lib/utils";

export type NotificationVariant = "success" | "error" | "warning" | "info";

export interface AppNotification {
  id: string;
  variant: NotificationVariant;
  title: string;
  message?: string;
  timestamp: string;
  read: boolean;
}

interface NotificationContextValue {
  notifications: AppNotification[];
  unreadCount: number;
  notify: (input: {
    variant?: NotificationVariant;
    title: string;
    message?: string;
  }) => void;
  markAllRead: () => void;
  clearNotifications: () => void;
  dismissToast: (id: string) => void;
}

const NotificationContext = React.createContext<NotificationContextValue | undefined>(undefined);

export function NotificationProvider({ children }: { children: React.ReactNode }) {
  const [notifications, setNotifications] = React.useState<AppNotification[]>([]);
  const [activeToasts, setActiveToasts] = React.useState<AppNotification[]>([]);

  const dismissToast = React.useCallback((id: string) => {
    setActiveToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const notify = React.useCallback(
    ({
      variant = "info",
      title,
      message,
    }: {
      variant?: NotificationVariant;
      title: string;
      message?: string;
    }) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      const entry: AppNotification = {
        id,
        variant,
        title,
        message,
        timestamp: new Date().toLocaleTimeString(),
        read: false,
      };
      setNotifications((prev) => [entry, ...prev].slice(0, 30));
      setActiveToasts((prev) => [entry, ...prev].slice(0, 4));
      window.setTimeout(() => {
        setActiveToasts((prev) => prev.filter((t) => t.id !== id));
      }, 5000);
    },
    []
  );

  const markAllRead = React.useCallback(() => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  }, []);

  const clearNotifications = React.useCallback(() => {
    setNotifications([]);
    setActiveToasts([]);
  }, []);

  const unreadCount = React.useMemo(
    () => notifications.filter((n) => !n.read).length,
    [notifications]
  );

  return (
    <NotificationContext.Provider
      value={{
        notifications,
        unreadCount,
        notify,
        markAllRead,
        clearNotifications,
        dismissToast,
      }}
    >
      {children}

      <div
        role="region"
        aria-live="polite"
        aria-label="Workspace notifications"
        className="no-print pointer-events-none fixed right-4 bottom-4 z-50 flex w-full max-w-sm flex-col gap-2"
      >
        {activeToasts.map((toast) => {
          const Icon =
            toast.variant === "success"
              ? CheckCircle2
              : toast.variant === "error"
                ? AlertCircle
                : toast.variant === "warning"
                  ? AlertTriangle
                  : Info;

          const toneClass =
            toast.variant === "success"
              ? "border-[var(--lf-accent)]/40 bg-[var(--lf-surface)] text-[var(--lf-ink)]"
              : toast.variant === "error"
                ? "border-[var(--lf-danger)]/50 bg-[var(--lf-surface)] text-[var(--lf-danger)]"
                : toast.variant === "warning"
                  ? "border-[var(--lf-warning)]/50 bg-[var(--lf-surface)] text-[var(--lf-warning)]"
                  : "border-[var(--lf-border-strong)] bg-[var(--lf-surface)] text-[var(--lf-ink)]";

          return (
            <div
              key={toast.id}
              role="status"
              className={cn(
                "pointer-events-auto flex items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-xs shadow-lg",
                toneClass
              )}
            >
              <Icon className="mt-0.5 h-4 w-4 shrink-0" />
              <div className="min-w-0 flex-1">
                <div className="font-semibold text-[var(--lf-ink)]">{toast.title}</div>
                {toast.message ? (
                  <p className="mt-0.5 text-[11px] text-[var(--lf-ink-muted)]">{toast.message}</p>
                ) : null}
              </div>
              <button
                type="button"
                aria-label="Dismiss notification"
                onClick={() => dismissToast(toast.id)}
                className="rounded p-0.5 text-[var(--lf-ink-subtle)] hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </NotificationContext.Provider>
  );
}

export function useNotifications(): NotificationContextValue {
  const ctx = React.useContext(NotificationContext);
  if (!ctx) {
    throw new Error("useNotifications must be used inside NotificationProvider");
  }
  return ctx;
}
