"use client";

import { Dialog } from "@papita/ui";
import type { ReactNode } from "react";

type DetailDialogProps = {
  open: boolean;
  title: string;
  onClose: () => void;
  closeLabel: string;
  wide?: boolean;
  children: ReactNode;
};

/** App detail modal backed by `@papita/ui`'s accessible portal `Dialog`. */
export function DetailDialog({
  open,
  title,
  onClose,
  closeLabel,
  wide = false,
  children,
}: DetailDialogProps) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={title}
      closeLabel={closeLabel}
      size={wide ? "lg" : "md"}
      className="vp-detail-dialog"
    >
      <div className="space-y-4">{children}</div>
    </Dialog>
  );
}
