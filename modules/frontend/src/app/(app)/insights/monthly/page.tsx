import { Suspense } from "react";

import { MonthlyReport } from "../MonthlyReport";

export default function MonthlyPage() {
  return (
    <Suspense fallback={null}>
      <MonthlyReport />
    </Suspense>
  );
}
