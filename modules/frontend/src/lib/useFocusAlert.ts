"use client";

import { useEffect, useRef } from "react";

/** Scroll + focus a banner when it appears or its identity string changes. */
export function useFocusAlert(active: boolean, identity: string) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!active) return;
    const node = ref.current;
    if (!node) return;
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    node.scrollIntoView({ block: "nearest", behavior: reduceMotion ? "auto" : "smooth" });
    node.focus({ preventScroll: true });
  }, [active, identity]);

  return ref;
}
