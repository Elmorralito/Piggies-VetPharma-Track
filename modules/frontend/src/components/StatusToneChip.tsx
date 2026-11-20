import type { ReceiptStatusTone } from "@/lib/receiptStatusTones";

type StatusToneChipProps = {
  label: string;
  tone: ReceiptStatusTone | null;
  struck?: boolean;
};

export function StatusToneChip({ label, tone, struck }: StatusToneChipProps) {
  return (
    <span
      className={`vp-receipt-state${struck ? " line-through text-ink-muted" : ""}`}
      {...(tone ? { "data-tone": tone } : {})}
    >
      {label}
    </span>
  );
}
