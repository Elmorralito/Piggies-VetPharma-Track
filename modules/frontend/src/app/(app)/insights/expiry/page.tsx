import { Suspense } from "react";

import { InsightsView } from "../InsightsView";

export default function ExpiryPage() {
  return (
    <Suspense fallback={null}>
      <InsightsView kind="expiry" />
    </Suspense>
  );
}
