import { Suspense } from "react";

import CountsClient from "./CountsClient";

export default function Page() {
  return (
    <Suspense fallback={<div className="text-ink-muted py-8">Loading…</div>}>
      <CountsClient />
    </Suspense>
  );
}
