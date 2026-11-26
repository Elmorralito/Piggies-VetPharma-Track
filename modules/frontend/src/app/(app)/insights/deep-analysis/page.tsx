import { Suspense } from "react";

import { DeepAnalysisPage } from "./DeepAnalysisPage";

export default function DeepAnalysisRoutePage() {
  return (
    <Suspense fallback={null}>
      <DeepAnalysisPage />
    </Suspense>
  );
}
