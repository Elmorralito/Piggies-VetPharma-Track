import { Suspense, type ReactNode } from "react";

import { InsightsFrame } from "./InsightsFrame";

export default function InsightsLayout({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={null}>
      <InsightsFrame>{children}</InsightsFrame>
    </Suspense>
  );
}
