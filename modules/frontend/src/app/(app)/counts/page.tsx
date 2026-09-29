import { Suspense } from "react";

import TrackingClient from "./TrackingClient";

export default function Page() {
  return (
    <Suspense fallback={<div className="text-ink-muted py-8">Loading…</div>}>
      <TrackingClient />
    </Suspense>
  );
}
