import { Suspense } from "react";

import { InsightsView } from "./InsightsView";

/** Overview strip at `/insights` (strategy §7.1). Directors land here after tenant selection. */
export default function InsightsOverviewPage() {
  return (
    <Suspense fallback={null}>
      <InsightsView kind="overview" />
    </Suspense>
  );
}
