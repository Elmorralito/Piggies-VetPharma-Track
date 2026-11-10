import { Suspense } from "react";

import { InsightsView } from "../InsightsView";

export default function WastePage() {
  return (
    <Suspense fallback={null}>
      <InsightsView kind="waste" />
    </Suspense>
  );
}
