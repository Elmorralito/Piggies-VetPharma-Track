import { Suspense } from "react";

import SelectTenantClient from "./SelectTenantClient";

export default function Page() {
  return (
    <Suspense fallback={<div className="min-h-screen grid place-items-center text-ink-muted">Loading…</div>}>
      <SelectTenantClient />
    </Suspense>
  );
}
