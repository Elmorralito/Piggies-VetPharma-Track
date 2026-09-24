import { Suspense } from "react";

import ProcurementClient from "./ProcurementClient";

export default function Page() {
  return (
    <Suspense
      fallback={
        <div className="text-ink-muted py-8">Loading…</div>
      }
    >
      <ProcurementClient />
    </Suspense>
  );
}
