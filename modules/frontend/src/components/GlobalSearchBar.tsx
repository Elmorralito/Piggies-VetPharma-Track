"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { FocusAlert } from "@/components/FocusAlert";
import { GlobalSearchBox } from "@/components/GlobalSearchBox";
import { useMessages } from "@/i18n/LocaleProvider";
import {
  type GlobalSearchHit,
  type GlobalSearchKind,
  hitHref,
} from "@/lib/globalSearch";
import type { SiteNode } from "@/lib/types";

type Scope = "all" | "site";

type Props = {
  sites: SiteNode[];
  selectedBinId: string | null;
  className?: string;
};

function siteOfBin(sites: SiteNode[], binId: string | null): SiteNode | null {
  if (!binId) return null;
  for (const site of sites) {
    for (const barn of site.barns) {
      for (const pen of barn.pens) {
        if (pen.bins.some((bin) => bin.id === binId)) return site;
      }
    }
  }
  return null;
}

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return (
    tag === "INPUT" ||
    tag === "TEXTAREA" ||
    tag === "SELECT" ||
    target.isContentEditable
  );
}

/** True when the node participates in layout (rules out `display: none`). */
function isElementVisible(el: HTMLElement | null): boolean {
  return !!el && el.getClientRects().length > 0;
}

/**
 * Header command bar: one search over every entity the caller may read, across
 * all granted locations. The working location only biases ranking unless the
 * user narrows the scope to it. Press `/` anywhere to focus.
 *
 * On `/catalog`, typing syncs to `?tab=browse&q=` (debounced) and scopes remote
 * hits to the selected entity view (`view=items` → item kinds; `view=products`
 * → list filter only, no remote dropdown).
 */
export function GlobalSearchBar({ sites, selectedBinId, className }: Props) {
  const t = useMessages();
  const s = t.search;
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const inputRef = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState("");
  const [scope, setScope] = useState<Scope>("all");
  const [error, setError] = useState<string | null>(null);
  const [allowedSiteIds, setAllowedSiteIds] = useState<
    string[] | null | undefined
  >(undefined);

  const onCatalog = pathname === "/catalog";
  const catalogView = searchParams.get("view") === "items" ? "items" : "products";
  const catalogQ = onCatalog ? (searchParams.get("q") ?? "") : null;

  const workingSite = useMemo(
    () => siteOfBin(sites, selectedBinId),
    [sites, selectedBinId],
  );
  const siteById = useMemo(
    () => new Map(sites.map((site) => [site.id, site])),
    [sites],
  );
  // Once the API has told us which sites we may read, a working site outside
  // that list cannot be used as a scope (searching it would always be empty).
  const workingSiteReachable =
    !workingSite || allowedSiteIds === undefined || allowedSiteIds === null
      ? true
      : allowedSiteIds.includes(workingSite.id);
  const effectiveScope: Scope =
    workingSite && workingSiteReachable ? scope : "all";

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey)
        return;
      if (isTypingTarget(event.target)) return;
      const input = inputRef.current;
      if (input == null || !isElementVisible(input)) return;
      event.preventDefault();
      input.focus();
      input.select();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  // Mirror Catalog URL `q` into the box (e.g. after create → browse with code).
  useEffect(() => {
    if (catalogQ === null) return;
    setValue((prev) => (prev === catalogQ ? prev : catalogQ));
  }, [catalogQ]);

  const siteLabelFor = useCallback(
    (siteId: string) => siteById.get(siteId)?.code ?? null,
    [siteById],
  );

  const handleError = useCallback(
    (next: { title: string; guidance: string } | null) =>
      setError(next ? next.guidance || next.title : null),
    [],
  );

  const handleResult = useCallback(
    (response: { site_ids: string[] | null }) =>
      setAllowedSiteIds(response.site_ids),
    [],
  );

  const syncCatalogQuery = useCallback(
    (nextQ: string) => {
      const params = new URLSearchParams(searchParams.toString());
      params.set("tab", "browse");
      if (params.get("view") !== "items" && params.get("view") !== "products") {
        params.set("view", catalogView);
      }
      const trimmed = nextQ.trim();
      if (trimmed) params.set("q", nextQ);
      else params.delete("q");
      // Free-text search replaces an exact tag chip filter.
      params.delete("tag");
      const qs = params.toString();
      router.replace(qs ? `/catalog?${qs}` : "/catalog");
    },
    [catalogView, router, searchParams],
  );

  // Debounce catalog URL writes so each keystroke does not replace history.
  useEffect(() => {
    if (!onCatalog) return;
    if (value === (catalogQ ?? "")) return;
    const handle = window.setTimeout(() => syncCatalogQuery(value), 280);
    return () => window.clearTimeout(handle);
  }, [catalogQ, onCatalog, syncCatalogQuery, value]);

  function onValueChange(next: string) {
    setValue(next);
  }

  function pick(hit: GlobalSearchHit) {
    setValue("");
    inputRef.current?.blur();
    router.push(hitHref(hit));
  }

  const catalogKinds: GlobalSearchKind[] | undefined =
    onCatalog && catalogView === "items" ? ["item"] : undefined;
  const remoteSearch = !onCatalog || catalogView === "items";
  const placeholder = onCatalog
    ? catalogView === "items"
      ? s.catalogItemsPlaceholder
      : s.catalogProductsPlaceholder
    : s.placeholder;

  // Count of locations the API let us read from, for the scope label.
  const reachableCount =
    allowedSiteIds === undefined
      ? null
      : allowedSiteIds === null
        ? sites.filter((site) => site.is_active).length
        : allowedSiteIds.length;

  const allLabel =
    reachableCount == null
      ? s.scopeAll
      : s.scopeAllCount.replace("{count}", String(reachableCount));

  return (
    <div className={className}>
      <div className="flex items-center gap-2">
        <div className="min-w-0 flex-1">
          <GlobalSearchBox
            label={onCatalog ? s.catalogLabel : s.label}
            tone="dark"
            inputRef={inputRef}
            value={value}
            onValueChange={onValueChange}
            onPick={pick}
            onError={handleError}
            onResult={handleResult}
            binId={selectedBinId}
            siteId={
              effectiveScope === "site" ? (workingSite?.id ?? null) : null
            }
            siteLabelFor={siteLabelFor}
            placeholder={placeholder}
            echoPick={false}
            kinds={catalogKinds}
            remoteSearch={remoteSearch}
          />
        </div>
        {workingSite && !onCatalog ? (
          <div
            role="group"
            aria-label={s.scopeLabel}
            className="hidden sm:inline-flex shrink-0 rounded-sm border border-surface-raised/25 text-[11px] overflow-hidden"
          >
            <button
              type="button"
              aria-pressed={effectiveScope === "all"}
              title={allLabel}
              onClick={() => setScope("all")}
              className={`max-w-[11rem] truncate px-2 py-1 transition-colors ${
                effectiveScope === "all"
                  ? "bg-surface-raised text-ink font-medium"
                  : "text-surface-raised/75 hover:bg-surface-raised/10"
              }`}
            >
              {allLabel}
            </button>
            <button
              type="button"
              aria-pressed={effectiveScope === "site"}
              disabled={!workingSiteReachable}
              onClick={() => setScope("site")}
              title={
                workingSiteReachable
                  ? s.scopeSiteTitle.replace("{site}", workingSite.name)
                  : s.scopeSiteNoAccess.replace("{site}", workingSite.name)
              }
              className={`max-w-[7rem] truncate px-2 py-1 border-l border-surface-raised/25 code transition-colors disabled:opacity-40 disabled:line-through disabled:cursor-not-allowed ${
                effectiveScope === "site"
                  ? "bg-surface-raised text-ink font-medium"
                  : "text-surface-raised/75 hover:bg-surface-raised/10"
              }`}
            >
              {workingSite.code}
            </button>
          </div>
        ) : null}
        <kbd
          aria-hidden
          className="hidden lg:inline-flex shrink-0 h-6 min-w-6 items-center justify-center rounded-sm border border-surface-raised/25 px-1.5 text-[11px] text-surface-raised/60"
          title={s.shortcutHint}
        >
          /
        </kbd>
      </div>
      {error ? (
        <FocusAlert
          focusKey={error}
          className="mt-1 text-[11px] leading-snug vp-warn break-words"
        >
          {error}
        </FocusAlert>
      ) : null}
    </div>
  );
}
