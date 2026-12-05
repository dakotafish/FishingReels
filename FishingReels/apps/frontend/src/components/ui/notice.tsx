import * as React from "react"
import { cva } from "class-variance-authority"
import { CircleAlert, CircleCheck, Info, X, type LucideIcon } from "lucide-react"

import { cn } from "@/lib/utils"
import { Icon } from "@/components/ui/icon"

// Inline status message: paper card, ink stroke, hard shadow, and a colored
// leading rule that carries the meaning (seafoam info, moss success, danger
// error). Errors announce assertively (role=alert), the rest politely.
const noticeVariants = cva(
  "flex items-start gap-3 rounded-lg border-[2.5px] border-cl-ink border-l-[8px] bg-cl-paper px-4 py-3 text-[15px] text-cl-ink shadow-card-sm",
  {
    variants: {
      variant: {
        info: "border-l-cl-seafoam",
        success: "border-l-cl-moss",
        error: "border-l-cl-danger",
      },
    },
  },
)

type NoticeVariant = "info" | "success" | "error"

const TONES: Record<NoticeVariant, { icon: LucideIcon; color: string }> = {
  info: { icon: Info, color: "text-cl-deep-blue" },
  success: { icon: CircleCheck, color: "text-cl-moss" },
  error: { icon: CircleAlert, color: "text-cl-danger" },
}

function Notice({
  className,
  variant = "info",
  onDismiss,
  children,
  ...props
}: React.ComponentProps<"div"> & { variant?: NoticeVariant; onDismiss?: () => void }) {
  const tone = TONES[variant]
  return (
    <div
      data-slot="notice"
      role={variant === "error" ? "alert" : "status"}
      className={cn(noticeVariants({ variant }), className)}
      {...props}
    >
      <Icon icon={tone.icon} size={18} className={cn("mt-0.5 shrink-0", tone.color)} />
      <div className="flex-1">{children}</div>
      {onDismiss && (
        <button
          type="button"
          aria-label="Dismiss"
          onClick={onDismiss}
          className="-m-1 cursor-pointer rounded p-1 text-cl-ink/60 transition-colors hover:text-cl-ink"
        >
          <Icon icon={X} size={16} />
        </button>
      )}
    </div>
  )
}

export { Notice, noticeVariants }
