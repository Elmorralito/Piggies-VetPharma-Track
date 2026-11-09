"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import type { BinContents } from "@/lib/types";

type Props = {
  /** Hide the section title when a parent already labels the panel. */
  showHeader?: boolean;
};

type ItemLabel = { code: string; name: string };

/**
 * Location-scoped on-hand rail. Cross-entity search lives in the header
 * command bar; this panel stays focused on what is physically at the
 * working location, with a quick client-side filter over those lines.
 */
export function WorkingStockPanel({ showHeader = true }: Props) {
  const t = useMessages();
  const h = t.home;
  const { locale } = useLocale();
  const qty = useMemo(
    () => new Intl.NumberFormat(locale === "es_LATAM" ? "es-CO" : "en-US", { maximumFractionDigits: 3 }),
    [locale],
  );
  const { selectedBinId } = useSelectedBin();
  const [contents, setContents] = useState<BinContents | null>(null);
  const [itemLabels, setItemLabels] = useState<Record<string, ItemLabel>>({});
  const [filter, setFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{
    title: string;
    guidance: string;
  } | null>(null);

  useEffect(() => {
    if (!selectedBinId) {
      setContents(null);
      setFilter("");
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setContents(null);
    void (async () => {
      try {
        const data = await apiFetch<BinContents>(
          `stock/bins/${selectedBinId}/contents`,
        );
        if (cancelled) return;
        setContents(data);
        setError(null);
        if ((data.lines ?? []).length === 0) return;
        const list = await apiFetch<{
          items: Array<{ id: string; code: string; name: string }>;
        }>("items", { searchParams: { limit: "200" } });
        if (cancelled) return;
        setItemLabels((prev) => {
          const next = { ...prev };
          for (const item of list.items ?? [])
            next[item.id] = { code: item.code, name: item.name };
          return next;
        });
      } catch (err) {
        if (!cancelled) setError(formatApiError(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selectedBinId]);

  const lines = useMemo(() => contents?.lines ?? [], [contents]);
  const needle = filter.trim().toLowerCase();
  const visibleLines = useMemo(() => {
    if (!needle) return lines;
    return lines.filter((line) => {
      const label = itemLabels[line.item_id];
      return (
        label?.code.toLowerCase().includes(needle) ||
        label?.name.toLowerCase().includes(needle) ||
        line.item_id.toLowerCase().startsWith(needle)
      );
    });
  }, [lines, itemLabels, needle]);

  return (
    <div className="space-y-3">
      {showHeader ? (
        <header className="space-y-1">
          <h3
            id="home-stock-heading"
            className="text-base font-semibold tracking-tight"
          >
            {h.stockSectionTitle}
          </h3>
          <p className="text-xs text-ink-muted leading-relaxed">
            {h.stockSectionSubtitle}
          </p>
        </header>
      ) : (
        <p className="text-xs text-ink-muted leading-relaxed">
          {h.stockSectionSubtitle}
        </p>
      )}

      {error ? (
        <ErrorPanel title={error.title} guidance={error.guidance} />
      ) : null}

      {!selectedBinId ? (
        <p className="text-sm text-ink-muted py-1 text-pretty">{h.selectBinPrompt}</p>
      ) : null}

      {selectedBinId && loading && !contents ? (
        <p className="text-sm text-ink-muted" role="status">
          {t.common.loading}
        </p>
      ) : null}

      {contents ? (
        <div className="space-y-3">
          <div className="flex items-baseline justify-between gap-2">
            <p className="font-medium text-sm">
              {h.binContents}
              <span className="text-ink-muted font-normal tabular-nums ml-2">
                {h.stockLineCount.replace("{count}", String(lines.length))}
              </span>
            </p>
          </div>
          {lines.length > 0 ? (
            <label className="block">
              <span className="sr-only">{h.filterStock}</span>
              <input
                type="search"
                value={filter}
                onChange={(event) => setFilter(event.target.value)}
                placeholder={h.filterStock}
                autoComplete="off"
                className="vp-input w-full min-h-10 px-2.5 py-2 text-base sm:text-sm"
              />
            </label>
          ) : null}
          {lines.length === 0 ? (
            <p className="text-ink-muted text-sm leading-relaxed text-pretty">{h.noPositiveLines}</p>
          ) : visibleLines.length === 0 ? (
            <p className="text-ink-muted text-sm leading-relaxed text-pretty">{h.filterNoMatch}</p>
          ) : (
            <ul className="divide-y divide-line border-y border-line/70 max-h-[min(26rem,55vh)] overflow-y-auto">
              {visibleLines.map((line) => {
                const label = itemLabels[line.item_id];
                return (
                  <li key={line.item_id}>
                    <Link
                      href={`/catalog/items/${encodeURIComponent(line.item_id)}`}
                      className="py-2.5 flex items-start justify-between gap-3 text-sm rounded-sm hover:bg-teal-soft/50 active:bg-teal-soft transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
                      title={h.openInCatalog}
                    >
                      <div className="min-w-0">
                        <p className="code text-xs text-ink-muted truncate">
                          {label?.code ?? line.item_id.slice(0, 8)}
                        </p>
                        <p className="truncate">{label?.name ?? h.itemFallback}</p>
                      </div>
                      <p className="shrink-0 tabular-nums code text-right">
                        {qty.format(Number(line.quantity))}
                        <span className="text-ink-muted font-sans text-xs ml-1">
                          {line.quantity_uom ?? ""}
                        </span>
                      </p>
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
          <p className="text-sm text-ink-muted leading-relaxed text-pretty">{h.searchElsewhereHint}</p>
        </div>
      ) : null}
    </div>
  );
}
