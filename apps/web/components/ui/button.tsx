"use client";

import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";
import { useState, type ComponentProps } from "react";
import { cn } from "@/lib/utils";

const styles = cva(
  "inline-flex shrink-0 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 [&_svg]:size-3.5",
  {
    variants: {
      variant: {
        primary: "bg-accent text-on-accent hover:bg-accent-strong",
        outline: "border border-line-strong bg-surface hover:bg-sunken",
        ghost: "text-muted hover:bg-sunken hover:text-ink",
        danger: "border border-bad/50 bg-surface text-bad hover:bg-bad/10",
      },
      size: { sm: "h-7 px-2.5 text-xs", md: "h-8 px-3 text-sm" },
    },
    defaultVariants: { variant: "outline", size: "sm" },
  },
);

type Props = ComponentProps<"button"> & VariantProps<typeof styles> & { asChild?: boolean };

export function Button({ className, variant, size, asChild, type = "button", ...props }: Props) {
  const Component = asChild ? Slot.Root : "button";
  return <Component className={cn(styles({ variant, size }), className)} {...(asChild ? {} : { type })} {...props} />;
}

/** Needs a second click for actions that cannot be undone. */
export function ConfirmButton({ onConfirm, confirm, children, ...props }: Omit<Props, "onClick"> & { onConfirm: () => void; confirm: string }) {
  const [armed, setArmed] = useState(false);
  return (
    <Button
      variant="danger"
      {...props}
      onBlur={() => setArmed(false)}
      onClick={() => {
        if (armed) onConfirm();
        setArmed(!armed);
      }}
    >
      {armed ? confirm : children}
    </Button>
  );
}
