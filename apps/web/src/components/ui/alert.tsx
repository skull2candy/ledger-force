import * as React from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, Info } from "lucide-react";
import { cn } from "@/lib/utils";

interface AlertProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: "error" | "danger" | "warning" | "success" | "info";
  title?: string;
}

export function Alert({
  variant = "error",
  title,
  children,
  className,
  ...props
}: AlertProps) {
  const isError = variant === "error" || variant === "danger";
  const isWarning = variant === "warning";
  const isSuccess = variant === "success";

  const styles = isError
    ? "border-[var(--lf-danger)]/35 bg-[var(--lf-danger-soft)] text-[var(--lf-danger)]"
    : isWarning
      ? "border-[var(--lf-warning)]/35 bg-[var(--lf-warning-soft)] text-[var(--lf-warning)]"
      : isSuccess
        ? "border-[var(--lf-accent)]/35 bg-[var(--lf-accent-soft)] text-[var(--lf-accent)]"
        : "border-[var(--lf-border-strong)] bg-[var(--lf-surface-muted)] text-[var(--lf-ink)]";

  const Icon = isError
    ? AlertCircle
    : isWarning
      ? AlertTriangle
      : isSuccess
        ? CheckCircle2
        : Info;

  return (
    <div
      role="alert"
      className={cn(
        "flex items-start gap-2.5 rounded-md border px-3.5 py-2.5 text-xs",
        styles,
        className
      )}
      {...props}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="flex-1">
        {title ? <p className="font-semibold">{title}</p> : null}
        <div>{children}</div>
      </div>
    </div>
  );
}
