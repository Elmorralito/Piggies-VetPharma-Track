import { Suspense } from "react";

import { InsightsView } from "../InsightsView";

export default function StockPage() {
  return (
    <Suspense fallback={null}>
      <InsightsView kind="stock" />
    </Suspense>
  );
}
