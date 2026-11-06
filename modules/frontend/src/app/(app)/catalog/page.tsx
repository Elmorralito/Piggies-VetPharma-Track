import { Suspense } from "react";

import CatalogClient from "./CatalogClient";

export default function CatalogPage() {
  return (
    <Suspense fallback={<div className="text-ink-muted py-8">Loading…</div>}>
      <CatalogClient />
    </Suspense>
  );
}
