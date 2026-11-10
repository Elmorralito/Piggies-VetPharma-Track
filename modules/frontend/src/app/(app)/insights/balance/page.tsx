import { Suspense } from "react";

import TrackingClient from "./TrackingClient";

export default function BalancePage() {
  return (
    <Suspense fallback={null}>
      <TrackingClient framed />
    </Suspense>
  );
}
