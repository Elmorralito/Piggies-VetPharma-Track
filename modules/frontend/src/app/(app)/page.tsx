import { Suspense } from "react";

import HomeClient from "./HomeClient";
import { InsightsFrame } from "./insights/InsightsFrame";

export default function HomePage() {
  return (
    <Suspense fallback={null}>
      <InsightsFrame>
        <HomeClient />
      </InsightsFrame>
    </Suspense>
  );
}
