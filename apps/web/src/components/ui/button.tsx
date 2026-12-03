import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm font-medium transition-colors disabled:pointer-events-none disabled:opacity-50 cursor-pointer",
  {
    variants: {
      variant: {
        primary:
          "bg-[var(--lf-accent)] text-[var(--lf-accent-ink)] hover:bg-[var(--lf-accent-hover)] shadow-xs",
        secondary:
          "bg-[var(--lf-surface-muted)] text-[var(--lf-ink)] hover:bg-[var(--lf-border)] border border-[var(--lf-border)]",
        outline:
          "border border-[var(--lf-border-strong)] bg-[var(--lf-surface)] text-[var(--lf-ink)] hover:bg-[var(--lf-surface-muted)]",
        ghost: "text-[var(--lf-ink-muted)] hover:bg-[var(--lf-surface-muted)] hover:text-[var(--lf-ink)]",
        danger: "bg-[var(--lf-danger)] text-white hover:opacity-90",
      },
      size: {
        sm: "h-8 px-2.5 text-xs",
        md: "h-9 px-3.5 text-sm",
        lg: "h-10 px-5 text-sm",
        icon: "h-8 w-8",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "md",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, ...props }, ref) => (
    <button
      ref={ref}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
);
Button.displayName = "Button";
