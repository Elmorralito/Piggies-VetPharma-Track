import { Suspense } from "react";

import { ReceiptIntakeClient } from "./ReceiptIntakeClient";

export default function Page() {
  return (
    <Suspense fallback={<div className="text-ink-muted py-8">Loading…</div>}>
      <ReceiptIntakeClient />
    </Suspense>
  );
}
