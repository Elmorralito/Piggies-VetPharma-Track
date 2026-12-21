"use client";


import { Select } from "@/components/Select";
import { useEffect, useMemo, useState } from "react";
import { createQueryKeys } from "@papita/web-core";
import { useQuery } from "@tanstack/react-query";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { hasPermission, hasTenantAdmin } from "@/lib/acl";
import { apiFetch, formatApiError } from "@/lib/api";
import { formatFeedQty, type UnitOption } from "@/lib/feedStorage";
import { getInventoryItems } from "@/lib/referenceData";
import type {
  FeedControlSignals,
  FeedStorageMode,
  FeedStorageSummary,
  InventoryItem,
} from "@/lib/types";

import { ConsumptionTab } from "./ConsumptionTab";
import { ControlTab } from "./ControlTab";
import { ReceiptsTab } from "./ReceiptsTab";
import { StorageTab } from "./StorageTab";

type TabId = "storage" | "receipts" | "consumption" | "control";

export default function FeedStoragePage() {
  const t = useMessages();
  const fs = t.feedStorage;
  const { sites, selectedBinId, settings, auth } = useSelectedBin();

  const [tab, setTab] = useState<TabId>("storage");
  const [siteId, setSiteId] = useState("");
  const [barnId, setBarnId] = useState("");
  const [windowDays, setWindowDays] = useState(30);
  const [message, setMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<{ title: string; guidance: string } | null>(null);
  const keys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );

  const activeSites = useMemo(() => sites.filter((s) => s.is_active), [sites]);

  // Default site selection from the working bin spine when available.
  useEffect(() => {
    if (activeSites.length === 0) return;
    if (siteId && activeSites.some((s) => s.id === siteId)) return;
    if (selectedBinId) {
      for (const s of activeSites) {
        if (s.barns.some((b) => b.pens.some((p) => p.bins.some((bin) => bin.id === selectedBinId)))) {
          setSiteId(s.id);
          return;
        }
      }
    }
    setSiteId(activeSites[0].id);
  }, [activeSites, selectedBinId, siteId]);

  const selectedSiteNode = useMemo(
    () => activeSites.find((s) => s.id === siteId) ?? null,
    [activeSites, siteId],
  );

  useEffect(() => {
    if (!barnId) return;
    if (!selectedSiteNode?.barns.some((b) => b.id === barnId && b.is_active)) {
      setBarnId("");
    }
  }, [barnId, selectedSiteNode]);

  const feedStorageQuery = useQuery({
    queryKey: [...keys.resource("feed-storage").detail(siteId || "none"), barnId, windowDays],
    enabled: Boolean(siteId),
    queryFn: async () => {
      const [sumRes, sigRes, itemsRes, uomRes] = await Promise.all([
        apiFetch<FeedStorageSummary>("feed-storage/summary", {
          searchParams: {
            site_id: siteId,
            ...(barnId ? { barn_id: barnId } : {}),
          },
        }),
        apiFetch<FeedControlSignals>("feed-storage/control", {
          searchParams: {
            site_id: siteId,
            ...(barnId ? { barn_id: barnId } : {}),
            days: String(windowDays),
          },
        }),
        getInventoryItems(),
        apiFetch<{ items: UnitOption[] }>("uom/units").catch(() => ({ items: [] as UnitOption[] })),
      ]);
      return {
        summary: sumRes,
        signals: sigRes,
        items: itemsRes as InventoryItem[],
        units: uomRes.items ?? [],
      };
    },
  });

  const reload = async () => {
    await feedStorageQuery.refetch();
  };

  const summary = feedStorageQuery.data?.summary ?? null;
  const signals = feedStorageQuery.data?.signals ?? null;
  const units = feedStorageQuery.data?.units ?? [];
  const items = feedStorageQuery.data?.items ?? [];
  const error =
    actionError ?? (feedStorageQuery.error ? formatApiError(feedStorageQuery.error) : null);

  const itemsById = useMemo(() => new Map(items.map((i) => [i.id, i])), [items]);
  const feedItems = useMemo(
    () => items.filter((i) => i.item_class === "feed_ingredient" && i.is_active),
    [items],
  );

  const summarySite = summary?.sites[0] ?? null;
  const summaryBarn = barnId
    ? summarySite?.barns.find((b) => b.barn_id === barnId) ?? null
    : null;

  const effectiveMode: FeedStorageMode =
    summaryBarn?.effective_feed_storage_mode ??
    summarySite?.feed_storage_mode ??
    selectedSiteNode?.feed_storage_mode ??
    "both";

  const scopedBins = useMemo(() => {
    if (!summarySite) return [];
    if (summaryBarn) return summaryBarn.bins;
    return summarySite.barns.flatMap((b) => b.bins);
  }, [summaryBarn, summarySite]);

  const breakdown = summaryBarn?.breakdown ?? summary?.totals ?? null;
  const weightUom = summary?.weight_uom ?? settings.feed_weight_uom ?? "kg";

  const modeLabel: Record<FeedStorageMode, string> = {
    sacks: fs.modeSacks,
    hoppers: fs.modeHoppers,
    both: fs.modeBoth,
  };

  const canTransfer =
    settings.transfers_module_enabled &&
    (hasTenantAdmin(auth) ||
      hasPermission(auth, "transfers.write", siteId) ||
      hasPermission(auth, "transfers.manage", siteId));

  if (activeSites.length === 0) {
    return (
      <div className="space-y-4 max-w-2xl">
        <ModuleTitle title={fs.title} helpSlug="feed-storage" />
        <p className="text-sm text-ink-muted">{fs.noSites}</p>
      </div>
    );
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header className="space-y-2">
        <ModuleTitle title={fs.title} helpSlug="feed-storage" />
        <p className="text-sm text-ink-muted leading-relaxed max-w-3xl">{fs.subtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <section className="vp-panel flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-wrap gap-4">
          <label className="space-y-1 text-sm min-w-[12rem]">
            <span className="block font-medium">{fs.siteFilter}</span>
            <Select
              value={siteId}
              onChange={(e) => {
                setSiteId(e.target.value);
                setBarnId("");
              }}
              className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
            >
              {activeSites.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} — {s.name}
                </option>
              ))}
            </Select>
          </label>
          <label className="space-y-1 text-sm min-w-[12rem]">
            <span className="block font-medium">{fs.barnFilter}</span>
            <Select
              value={barnId}
              onChange={(e) => setBarnId(e.target.value)}
              className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
            >
              <option value="">{fs.allBarns}</option>
              {(selectedSiteNode?.barns ?? [])
                .filter((b) => b.is_active)
                .map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.code} — {b.name}
                  </option>
                ))}
            </Select>
          </label>
        </div>
        <div className="text-sm">
          <span className="text-xs uppercase tracking-wider text-ink-muted block">
            {fs.effectiveMode}
          </span>
          <span className="inline-flex items-center gap-1.5 font-semibold text-teal-deep">
            {modeLabel[effectiveMode]}
            {summaryBarn?.inherited_mode ? (
              <span className="text-xs font-normal text-ink-muted">({fs.modeInherited})</span>
            ) : null}
          </span>
        </div>
      </section>

      {breakdown ? (
        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="vp-tile">
            <p className="text-xs uppercase tracking-wider text-ink-muted">{fs.totalFeedWeight}</p>
            <p className="text-2xl font-bold tabular-nums text-ink mt-1">
              {formatFeedQty(breakdown.total_weight, 2, "0")}{" "}
              <span className="text-sm font-normal text-ink-muted">{weightUom}</span>
            </p>
          </div>
          {effectiveMode !== "hoppers" ? (
            <div className="vp-tile">
              <p className="text-xs uppercase tracking-wider text-ink-muted">{fs.sackStorageTotal}</p>
              <p className="text-xl font-semibold tabular-nums text-ink mt-1">
                {formatFeedQty(breakdown.sack_storage_weight, 2, "0")}{" "}
                <span className="text-sm font-normal text-ink-muted">{weightUom}</span>
              </p>
            </div>
          ) : null}
          {effectiveMode !== "sacks" ? (
            <>
              <div className="vp-tile">
                <p className="text-xs uppercase tracking-wider text-ink-muted">{fs.weightHopperTotal}</p>
                <p className="text-xl font-semibold tabular-nums text-ink mt-1">
                  {formatFeedQty(breakdown.weight_hopper_weight, 2, "0")}{" "}
                  <span className="text-sm font-normal text-ink-muted">{weightUom}</span>
                </p>
              </div>
              <div className="vp-tile">
                <p className="text-xs uppercase tracking-wider text-ink-muted">{fs.volumeHopperTotal}</p>
                <p className="text-xl font-semibold tabular-nums text-ink mt-1">
                  {formatFeedQty(breakdown.volume_hopper_weight, 2, "0")}{" "}
                  <span className="text-sm font-normal text-ink-muted">{weightUom}</span>
                </p>
              </div>
            </>
          ) : null}
          {Number(breakdown.general_weight) > 0 ? (
            <div className="vp-tile">
              <p className="text-xs uppercase tracking-wider text-ink-muted">{fs.generalTotal}</p>
              <p className="text-xl font-semibold tabular-nums text-ink mt-1">
                {formatFeedQty(breakdown.general_weight, 2, "0")}{" "}
                <span className="text-sm font-normal text-ink-muted">{weightUom}</span>
              </p>
            </div>
          ) : null}
        </section>
      ) : null}

      <nav className="flex flex-wrap gap-2 border-b border-line pb-2" role="tablist">
        {(
          [
            ["storage", fs.tabStorage],
            ["receipts", fs.tabReceipts],
            ["consumption", fs.tabConsumption],
            ["control", fs.tabControl],
          ] as const
        ).map(([id, label]) => {
          const active = tab === id;
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => {
                setTab(id);
                setMessage(null);
                setActionError(null);
              }}
              className={`px-3.5 py-2 text-sm font-medium rounded-sm border transition-colors ${
                active
                  ? "bg-teal text-surface-raised border-teal"
                  : "bg-surface-raised text-ink border-line hover:bg-teal-soft/40"
              }`}
            >
              {label}
            </button>
          );
        })}
      </nav>

      {tab === "storage" ? (
        <StorageTab
          effectiveMode={effectiveMode}
          weightUom={weightUom}
          bins={scopedBins}
          siteTree={selectedSiteNode}
          units={units}
          itemsById={itemsById}
          canTransfer={canTransfer}
          onReload={reload}
          onError={setActionError}
          onSuccess={(m) => {
            setActionError(null);
            setMessage(m);
          }}
        />
      ) : tab === "receipts" ? (
        <ReceiptsTab
          siteTree={selectedSiteNode}
          barnId={barnId}
          units={units}
          itemsById={itemsById}
          onReload={reload}
          onError={setActionError}
          onSuccess={(m) => {
            setActionError(null);
            setMessage(m);
          }}
        />
      ) : tab === "consumption" ? (
        <ConsumptionTab
          bins={scopedBins}
          siteTree={selectedSiteNode}
          units={units}
          feedItems={feedItems}
          itemsById={itemsById}
          fefoEnabled={settings.fefo_consume_enabled !== false}
          onReload={reload}
          onError={setActionError}
          onSuccess={(m) => {
            setActionError(null);
            setMessage(m);
          }}
        />
      ) : (
        <ControlTab
          signals={signals}
          windowDays={windowDays}
          onWindowDaysChange={setWindowDays}
          bins={scopedBins}
          siteTree={selectedSiteNode}
          units={units}
          feedItems={feedItems}
          itemsById={itemsById}
          onReload={reload}
          onError={setActionError}
          onSuccess={(m) => {
            setActionError(null);
            setMessage(m);
          }}
        />
      )}
    </div>
  );
}
