import { Suspense } from "react";

import { InsightsView } from "../InsightsView";

export default function PurchasingPage() {
  return (
    <Suspense fallback={null}>
      <InsightsView kind="purchasing" />
    </Suspense>
  );
}
