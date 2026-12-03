import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium tracking-wide border whitespace-nowrap",
  {
    variants: {
      variant: {
        neutral:
          "bg-[var(--lf-surface-muted)] text-[var(--lf-ink-muted)] border-[var(--lf-border)]",
        muted:
          "bg-[var(--lf-surface-muted)] text-[var(--lf-ink-muted)] border-[var(--lf-border)]",
        outline:
          "bg-transparent text-[var(--lf-ink)] border-[var(--lf-border-strong)]",
        success:
          "bg-[var(--lf-positive-soft)] text-[var(--lf-positive)] border-[var(--lf-positive)]/25",
        positive:
          "bg-[var(--lf-positive-soft)] text-[var(--lf-positive)] border-[var(--lf-positive)]/25",
        teal:
          "bg-[var(--lf-teal-soft)] text-[var(--lf-teal)] border-[var(--lf-teal)]/25",
        info:
          "bg-[var(--lf-info-soft)] text-[var(--lf-info)] border-[var(--lf-info)]/25",
        accent:
          "bg-[var(--lf-accent-soft)] text-[var(--lf-accent)] border-[var(--lf-accent)]/25",
        warning:
          "bg-[var(--lf-warning-soft)] text-[var(--lf-warning)] border-[var(--lf-warning)]/25",
        danger:
          "bg-[var(--lf-danger-soft)] text-[var(--lf-danger)] border-[var(--lf-danger)]/25",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant, className }))} {...props} />;
}
