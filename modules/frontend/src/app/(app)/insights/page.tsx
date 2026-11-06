import { Suspense } from "react";

import { InsightsView } from "./InsightsView";

export default function InsightsOverviewPage() {
  return (
    <Suspense fallback={null}>
      <InsightsView kind="overview" />
    </Suspense>
  );
}
