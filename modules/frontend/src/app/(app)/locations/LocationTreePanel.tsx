"use client";


import { Select } from "@/components/Select";
import { idempotentMutation } from "@papita/web-data";
import { useMutation } from "@tanstack/react-query";
import { FormEvent, useDeferredValue, useEffect, useMemo, useState, type ReactNode } from "react";

import { AuditStamp } from "@/components/AuditStamp";
import { CustomCodeField } from "@/components/CustomCodeField";
import { DetailDialog } from "@/components/DetailDialog";
import { FormField } from "@/components/FormField";
import { NodeActions } from "@/components/NodeActions";
import {
  countries,
  countryLabel,
  timezonesForCountry,
  timezoneLabel,
} from "@/data/reference";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { saveCustomCode, useCustomCodes } from "@/lib/customCodes";
import { locationLabel } from "@/lib/locationLabel";
import { stageLabel, type ProductionStage } from "@/lib/productionStage";
import type {
  BarnNode,
  BinNode,
  BinStorageKind,
  FeedStorageMode,
  LocationStageFields,
  PenNode,
  SiteNode,
} from "@/lib/types";

type LocationKind = "sites" | "barns" | "pens" | "bins";

/** One location write: the path and verb are fixed per call; the body is the API payload. */
type LocationWrite = {
  path: string;
  method: "POST" | "PATCH";
  body: Record<string, unknown>;
};

function effectiveStageBadge(
  node: LocationStageFields,
  locale: string,
  inheritedSuffix: string,
): string | null {
  if (!node.production_stage_code) return null;
  const label = stageLabel(
    {
      code: node.production_stage_code,
      name: node.production_stage_name ?? node.production_stage_code,
      name_es: node.production_stage_name_es,
    },
    locale,
  );
  return node.production_stage_inherited ? `${label} (${inheritedSuffix})` : label;
}

type EditTarget =
  | { kind: "sites"; site: SiteNode }
  | { kind: "barns"; barn: BarnNode }
  | { kind: "pens"; pen: PenNode }
  | { kind: "bins"; bin: BinNode };

type LocationTreePanelProps = {
  sites: SiteNode[];
  stages: ProductionStage[];
  uomUnits: { code: string; name: string; type_code: string }[];
  locale: string;
  advanced: boolean;
  onReload: () => Promise<void>;
  onError: (error: { title: string; guidance: string }) => void;
  onMessage: (message: string) => void;
};

function matchesFilter(query: string, ...parts: Array<string | null | undefined>): boolean {
  if (!query) return true;
  const hay = parts.filter(Boolean).join(" ").toLowerCase();
  return hay.includes(query);
}

function siteKey(id: string) {
  return `site:${id}`;
}
function barnKey(id: string) {
  return `barn:${id}`;
}
function penKey(id: string) {
  return `pen:${id}`;
}

function childrenId(key: string) {
  return `loc-children-${key.replace(":", "-")}`;
}

type NamedNode = { name: string; code: string; is_active: boolean };

/** Active nodes first, then name, then code. Numeric so “2” stays before “10”. */
function sortLocationTree(sites: SiteNode[], locale: string): SiteNode[] {
  const collator = new Intl.Collator(locale.startsWith("es") ? "es" : "en", {
    numeric: true,
    sensitivity: "base",
  });
  const compare = (a: NamedNode, b: NamedNode) => {
    if (a.is_active !== b.is_active) return a.is_active ? -1 : 1;
    const byName = collator.compare(a.name, b.name);
    if (byName !== 0) return byName;
    return collator.compare(a.code, b.code);
  };
  const byOrder = <T extends NamedNode>(nodes: readonly T[]): T[] => [...nodes].sort(compare);
  return byOrder(sites).map((site) => ({
    ...site,
    barns: byOrder(site.barns).map((barn) => ({
      ...barn,
      pens: byOrder(barn.pens).map((pen) => ({
        ...pen,
        bins: byOrder(pen.bins),
      })),
    })),
  }));
}

type FactRow = {
  key: string;
  label?: string;
  value: ReactNode;
  mono?: boolean;
  separated?: boolean;
};

/** One fact per row. Labeled fields share a column; sentence facts sit full width. */
function LocationFacts({ rows }: { rows: FactRow[] }) {
  return (
    <dl className="vp-location-tree__facts m-0 grid items-baseline leading-5">
      {rows.map((row) =>
        row.label ? (
          <div key={row.key} className="contents">
            <dt className="m-0">{row.label}</dt>
            <dd
              className={`m-0 min-w-0 break-words text-ink ${row.mono ? "code break-all" : ""}`}
            >
              {row.value}
            </dd>
          </div>
        ) : (
          <dd
            key={row.key}
            className={`col-span-2 m-0 min-w-0 break-words text-ink-muted ${
              row.separated ? "mt-1.5 pt-1.5 border-t border-line/50" : ""
            }`}
          >
            {row.value}
          </dd>
        ),
      )}
    </dl>
  );
}

function ChevronIcon({ open, className }: { open: boolean; className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 16 16"
      fill="none"
      className={`${className ?? ""} transition-transform duration-150 ${
        open ? "rotate-90" : ""
      }`}
      aria-hidden
    >
      <path
        d="M6 3.5 10.5 8 6 12.5"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function DisclosureToggle({
  open,
  label,
  expandLabel,
  collapseLabel,
  controlsId,
  onToggle,
  disabled,
}: {
  open: boolean;
  label: string;
  expandLabel: string;
  collapseLabel: string;
  controlsId: string;
  onToggle: () => void;
  disabled?: boolean;
}) {
  const aria = (open ? collapseLabel : expandLabel).replace("{label}", label);
  return (
    <button
      type="button"
      className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-[background-color,border-color] duration-150 hover:bg-teal-soft/70 hover:border-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:opacity-40"
      aria-expanded={open}
      aria-controls={controlsId}
      aria-label={aria}
      title={aria}
      disabled={disabled}
      onClick={onToggle}
    >
      <ChevronIcon open={open} className="h-3.5 w-3.5" />
    </button>
  );
}

function nodeBusy(busyKey: string | null, kind: LocationKind, id: string): boolean {
  return (
    busyKey === `${kind}:${id}:on` ||
    busyKey === `${kind}:${id}:off` ||
    busyKey === `edit:${kind}:${id}`
  );
}

export function LocationTreePanel({
  sites,
  stages,
  uomUnits,
  locale,
  advanced,
  onReload,
  onError,
  onMessage,
}: LocationTreePanelProps) {
  const t = useMessages();
  const writeLocation = useMutation({
    mutationFn: idempotentMutation<LocationWrite, unknown>(({ path, method, body }, idempotencyKey) =>
      apiFetch(path, { method, idempotencyKey, body }),
    ),
  });
  const [filter, setFilter] = useState("");
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [editTarget, setEditTarget] = useState<EditTarget | null>(null);
  const [editCountry, setEditCountry] = useState("");
  const [editBinKind, setEditBinKind] = useState<BinStorageKind>("general");
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const [didSeedExpand, setDidSeedExpand] = useState(false);
  const siteCodes = useCustomCodes("site");
  const barnCodes = useCustomCodes("barn");
  const penCodes = useCustomCodes("pen");
  const binCodes = useCustomCodes("bin");
  const reloadSiteCodes = siteCodes.reload;
  const reloadBarnCodes = barnCodes.reload;
  const reloadPenCodes = penCodes.reload;
  const reloadBinCodes = binCodes.reload;
  useEffect(() => {
    // The tree reloads after every create/edit; custom codes follow it.
    void reloadSiteCodes();
    void reloadBarnCodes();
    void reloadPenCodes();
    void reloadBinCodes();
  }, [sites, reloadSiteCodes, reloadBarnCodes, reloadPenCodes, reloadBinCodes]);

  const filterQuery = useDeferredValue(filter.trim().toLowerCase());
  const filtering = filterQuery.length > 0;
  const filterPending = filter.trim().toLowerCase() !== filterQuery;
  const editTimezones = useMemo(
    () => timezonesForCountry(editCountry),
    [editCountry],
  );
  const countryByCode = useMemo(
    () => new Map(countries.map((country) => [country.code, country])),
    [],
  );

  const visibleSites = useMemo(() => {
    const matched = !filterQuery
      ? sites
      : sites
      .map((site) => {
        const siteMatch = matchesFilter(
          filterQuery,
          site.name,
          site.code,
          site.timezone,
          site.country_code,
        );
        const barns = site.barns
          .map((barn) => {
            const barnMatch = matchesFilter(filterQuery, barn.name, barn.code);
            const pens = barn.pens
              .map((pen) => {
                const penMatch = matchesFilter(filterQuery, pen.name, pen.code);
                const bins = pen.bins.filter((bin) =>
                  matchesFilter(filterQuery, bin.name, bin.code),
                );
                if (siteMatch || barnMatch || penMatch || bins.length > 0) {
                  return { ...pen, bins: penMatch || siteMatch || barnMatch ? pen.bins : bins };
                }
                return null;
              })
              .filter((pen): pen is PenNode => pen != null);
            if (siteMatch || barnMatch || pens.length > 0) {
              return {
                ...barn,
                pens: barnMatch || siteMatch ? barn.pens : pens,
              };
            }
            return null;
          })
          .filter((barn): barn is BarnNode => barn != null);
        if (siteMatch || barns.length > 0) {
          return { ...site, barns: siteMatch ? site.barns : barns };
        }
        return null;
      })
      .filter((site): site is SiteNode => site != null);
    return sortLocationTree(matched, locale);
  }, [sites, filterQuery, locale]);

  const filterExpandedKeys = useMemo(() => {
    if (!filtering) return null;
    const keys = new Set<string>();
    for (const site of visibleSites) {
      keys.add(siteKey(site.id));
      for (const barn of site.barns) {
        keys.add(barnKey(barn.id));
        for (const pen of barn.pens) {
          keys.add(penKey(pen.id));
        }
      }
    }
    return keys;
  }, [filtering, visibleSites]);

  useEffect(() => {
    if (didSeedExpand || sites.length === 0) return;
    setExpanded(new Set(sites.map((site) => siteKey(site.id))));
    setDidSeedExpand(true);
  }, [sites, didSeedExpand]);

  function isOpen(key: string): boolean {
    if (filterExpandedKeys) return filterExpandedKeys.has(key);
    return expanded.has(key);
  }

  function toggleExpanded(key: string) {
    if (filtering) return;
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  function expandAll() {
    const keys = new Set<string>();
    for (const site of sites) {
      keys.add(siteKey(site.id));
      for (const barn of site.barns) {
        keys.add(barnKey(barn.id));
        for (const pen of barn.pens) {
          keys.add(penKey(pen.id));
        }
      }
    }
    setExpanded(keys);
  }

  function collapseAll() {
    setExpanded(new Set());
  }

  async function setActive(kind: LocationKind, id: string, label: string, active: boolean) {
    if (!active) {
      const ok = window.confirm(
        t.locations.confirmDeactivate.replace("{label}", label),
      );
      if (!ok) return;
    }
    const key = `${kind}:${id}:${active ? "on" : "off"}`;
    setBusyKey(key);
    try {
      const action = active ? "activate" : "deactivate";
      await writeLocation.mutateAsync({
        path: `locations/${kind}/${id}/${action}`,
        method: "POST",
        body: {},
      });
      onMessage(
        (active ? t.locations.activated : t.locations.deactivated).replace(
          "{label}",
          label,
        ),
      );
      await onReload();
    } catch (err) {
      onError(formatApiError(err));
    } finally {
      setBusyKey(null);
    }
  }

  function openEdit(target: EditTarget) {
    if (target.kind === "sites") {
      setEditCountry(target.site.country_code ?? "");
    } else if (target.kind === "bins") {
      setEditBinKind(target.bin.storage_kind ?? "general");
    }
    setEditTarget(target);
  }

  const editEntity =
    editTarget === null
      ? null
      : editTarget.kind === "sites"
        ? ({ entity: "site", id: editTarget.site.id } as const)
        : editTarget.kind === "barns"
          ? ({ entity: "barn", id: editTarget.barn.id } as const)
          : editTarget.kind === "pens"
            ? ({ entity: "pen", id: editTarget.pen.id } as const)
            : ({ entity: "bin", id: editTarget.bin.id } as const);
  const editCodes =
    editEntity === null
      ? null
      : editEntity.entity === "site"
        ? siteCodes.codes
        : editEntity.entity === "barn"
          ? barnCodes.codes
          : editEntity.entity === "pen"
            ? penCodes.codes
            : binCodes.codes;

  async function saveEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editTarget) return;
    const form = new FormData(event.currentTarget);
    const name = String(form.get("name") ?? "").trim();
    if (!name) return;

    const key = `edit:${editTarget.kind}:${
      editTarget.kind === "sites"
        ? editTarget.site.id
        : editTarget.kind === "barns"
          ? editTarget.barn.id
          : editTarget.kind === "pens"
            ? editTarget.pen.id
            : editTarget.bin.id
    }`;
    setBusyKey(key);
    try {
      const stageId = String(form.get("production_stage_id") || "").trim();
      const stageBody = { production_stage_id: stageId || null };
      if (editTarget.kind === "sites") {
        const country = String(form.get("country_code") ?? "").trim().toUpperCase();
        const modeRaw = String(form.get("feed_storage_mode") ?? "").trim();
        await writeLocation.mutateAsync({
          path: `locations/sites/${editTarget.site.id}`,
          method: "PATCH",
          body: {
            name,
            code: editTarget.site.code,
            timezone: String(form.get("timezone") || "UTC"),
            country_code: country || null,
            ...(modeRaw ? { feed_storage_mode: modeRaw as FeedStorageMode } : {}),
            ...stageBody,
          },
        });
        onMessage(t.locations.siteUpdated);
      } else if (editTarget.kind === "barns") {
        const modeRaw = String(form.get("feed_storage_mode") ?? "").trim();
        await writeLocation.mutateAsync({
          path: `locations/barns/${editTarget.barn.id}`,
          method: "PATCH",
          body: {
            name,
            code: editTarget.barn.code,
            feed_storage_mode: modeRaw ? (modeRaw as FeedStorageMode) : null,
            ...stageBody,
          },
        });
        onMessage(t.locations.barnUpdated);
      } else if (editTarget.kind === "pens") {
        await writeLocation.mutateAsync({
          path: `locations/pens/${editTarget.pen.id}`,
          method: "PATCH",
          body: { name, code: editTarget.pen.code, ...stageBody },
        });
        onMessage(t.locations.penUpdated);
      } else {
        const qtyRaw = String(form.get("capacity_quantity") ?? "").trim();
        const uomRaw = String(form.get("capacity_uom") ?? "").trim();
        const kindRaw = String(form.get("storage_kind") ?? editTarget.bin.storage_kind ?? "general").trim();
        await writeLocation.mutateAsync({
          path: `locations/bins/${editTarget.bin.id}`,
          method: "PATCH",
          body: {
            name,
            code: editTarget.bin.code,
            storage_kind: kindRaw as BinStorageKind,
            capacity_quantity: qtyRaw || null,
            capacity_uom: uomRaw || null,
            ...stageBody,
          },
        });
        onMessage(t.locations.binUpdated);
      }
      const customCode = String(form.get("custom_code") ?? "").trim();
      const previousCode = editCodes?.[editEntity?.id ?? ""] ?? "";
      if (editEntity && customCode !== previousCode) {
        await saveCustomCode(editEntity.entity, editEntity.id, customCode);
      }
      setEditTarget(null);
      await onReload();
    } catch (err) {
      onError(formatApiError(err));
    } finally {
      setBusyKey(null);
    }
  }

  const editTitle =
    editTarget?.kind === "sites"
      ? t.locations.editSite
      : editTarget?.kind === "barns"
        ? t.locations.editBarn
        : editTarget?.kind === "pens"
          ? t.locations.editPen
          : editTarget?.kind === "bins"
            ? t.locations.editBin
            : "";

  const saving = busyKey?.startsWith("edit:") ?? false;
  const filterHint = filtering ? t.locations.expandCollapseWhileFiltering : undefined;

  return (
    <>
      <div className="vp-location-tree">
        <div className="vp-location-tree__head space-y-1.5">
          <p className="vp-location-tree__title">{t.locations.currentTree}</p>
          <p className="text-sm text-ink-muted leading-relaxed max-w-prose">
            {t.locations.currentTreeHelp}
          </p>
        </div>

        <div className="vp-location-tree__toolbar">
          <FormField label={t.locations.filterTree}>
            <input
              type="search"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              placeholder={t.locations.filterTreePlaceholder}
              className="vp-input w-full max-w-md min-h-10 px-2.5 py-2 min-w-0 text-base sm:text-sm"
              aria-label={t.locations.filterTree}
              aria-busy={filterPending || undefined}
            />
          </FormField>
          {sites.length > 0 ? (
            <div className="vp-location-tree__expand" role="group" aria-label={t.locations.currentTree}>
              <button
                type="button"
                className="vp-location-tree__expand-btn"
                disabled={filtering}
                title={filterHint}
                onClick={expandAll}
              >
                {t.locations.expandAll}
              </button>
              <button
                type="button"
                className="vp-location-tree__expand-btn"
                disabled={filtering}
                title={filterHint}
                onClick={collapseAll}
              >
                {t.locations.collapseAll}
              </button>
            </div>
          ) : null}
        </div>

        {sites.length === 0 ? (
          <p className="text-sm text-ink-muted">{t.locations.noSites}</p>
        ) : visibleSites.length === 0 ? (
          <p className="text-sm text-ink-muted">{t.locations.filterTreeNoMatch}</p>
        ) : (
          <ul
            className={`vp-location-tree__sites text-sm ${filterPending ? "opacity-80" : ""}`}
          >
            {visibleSites.map((site) => {
              const siteLabel = locationLabel(site);
              const sKey = siteKey(site.id);
              const siteOpen = isOpen(sKey);
              const siteChildren = childrenId(sKey);
              const siteBusy = nodeBusy(busyKey, "sites", site.id);
              const country = site.country_code
                ? (countryByCode.get(site.country_code) ?? {
                    code: site.country_code,
                    name: site.country_code,
                  })
                : null;
              const stage = effectiveStageBadge(
                site,
                locale,
                t.locations.productionStageInheritedSuffix,
              );
              const siteFacts: FactRow[] = [
                { key: "code", label: t.locations.code, value: site.code, mono: true },
              ];
              if (siteCodes.codes[site.id]) {
                siteFacts.push({
                  key: "custom_code",
                  label: t.common.customCode,
                  value: siteCodes.codes[site.id],
                  mono: true,
                });
              }
              if (country) {
                siteFacts.push({
                  key: "country",
                  label: t.locations.country,
                  value: countryLabel(country),
                });
              }
              siteFacts.push({
                key: "timezone",
                label: t.locations.timezone,
                value: site.timezone,
              });
              if (stage) {
                siteFacts.push({
                  key: "stage",
                  label: t.locations.productionStage,
                  value: stage,
                });
              }
              if (site.feed_storage_mode) {
                siteFacts.push({
                  key: "feed_storage_mode",
                  label: t.locations.feedStorageMode,
                  value: t.locations.feedStorageModeOptions[site.feed_storage_mode],
                });
              }
              if (site.author_display_name || site.author_email || site.created_at) {
                siteFacts.push({
                  key: "audit",
                  separated: true,
                  value: (
                    <AuditStamp
                      author={site.author_display_name || site.author_email}
                      createdAt={site.created_at}
                    />
                  ),
                });
              }
              siteFacts.push({
                key: "barns",
                value: t.locations.barnCount.replace("{count}", String(site.barns.length)),
              });
              return (
                <li
                  key={site.id}
                  className="vp-location-tree__site"
                  data-inactive={site.is_active ? undefined : "true"}
                >
                  <div className="flex flex-wrap gap-3 justify-between items-start">
                    <div className="flex gap-2 min-w-0 items-start">
                      <DisclosureToggle
                        open={siteOpen}
                        label={siteLabel}
                        expandLabel={t.locations.expandNode}
                        collapseLabel={t.locations.collapseNode}
                        controlsId={siteChildren}
                        disabled={filtering}
                        onToggle={() => toggleExpanded(sKey)}
                      />
                      <div className="min-w-0 space-y-1 pt-1">
                        <p className="vp-location-tree__site-title break-words" title={siteLabel}>
                          <span className="vp-location-tree__kind">{t.locations.siteLabel}</span>
                          {siteLabel}
                          {!site.is_active ? (
                            <span className="text-ink-muted font-normal"> · {t.locations.inactive}</span>
                          ) : null}
                        </p>
                        {siteOpen ? <LocationFacts rows={siteFacts} /> : null}
                      </div>
                    </div>
                    <NodeActions
                      busy={siteBusy}
                      isActive={site.is_active}
                      editing={editTarget?.kind === "sites" && editTarget.site.id === site.id}
                      editLabel={t.locations.editSite}
                      deactivateLabel={t.locations.deactivateSite}
                      activateLabel={t.locations.activateSite}
                      activeLabel={t.common.active}
                      inactiveLabel={t.common.inactive}
                      onEdit={() => openEdit({ kind: "sites", site })}
                      onDeactivate={() =>
                        void setActive("sites", site.id, siteLabel, false)
                      }
                      onActivate={() =>
                        void setActive("sites", site.id, siteLabel, true)
                      }
                    />
                  </div>

                  {siteOpen ? (
                    <ul
                      id={siteChildren}
                      className="vp-location-tree__children [content-visibility:auto] [contain-intrinsic-size:auto_120px]"
                    >
                      {site.barns.length === 0 ? (
                        <li className="text-ink-muted text-xs">{t.locations.noBarns}</li>
                      ) : (
                        site.barns.map((barn) => {
                          const barnLabel = locationLabel(barn);
                          const bKey = barnKey(barn.id);
                          const barnOpen = isOpen(bKey);
                          const barnChildren = childrenId(bKey);
                          const barnBusy = nodeBusy(busyKey, "barns", barn.id);
                          return (
                            <li
                              key={barn.id}
                              className="vp-location-tree__child"
                              data-inactive={barn.is_active ? undefined : "true"}
                            >
                              <div className="flex flex-wrap gap-3 justify-between items-start">
                                <div className="flex gap-2 min-w-0 items-start">
                                  {advanced ? (
                                    <DisclosureToggle
                                      open={barnOpen}
                                      label={barnLabel}
                                      expandLabel={t.locations.expandNode}
                                      collapseLabel={t.locations.collapseNode}
                                      controlsId={barnChildren}
                                      disabled={filtering}
                                      onToggle={() => toggleExpanded(bKey)}
                                    />
                                  ) : (
                                    <span
                                      className="inline-block h-9 w-9 shrink-0"
                                      aria-hidden
                                    />
                                  )}
                                  <div className="min-w-0 space-y-1 pt-1">
                                    <p className="vp-location-tree__child-title break-words" title={barnLabel}>
                                      <span className="vp-location-tree__kind">{t.locations.barnLabel}</span>
                                      {barnLabel}
                                      {!barn.is_active ? (
                                        <span className="text-ink-muted font-normal">
                                          {" "}
                                          · {t.locations.inactive}
                                        </span>
                                      ) : null}
                                    </p>
                                    <p className="vp-location-tree__meta">
                                      <span className="code break-all">{barn.code}</span>
                                      {barnCodes.codes[barn.id] ? (
                                        <span className="break-all text-ink">{barnCodes.codes[barn.id]}</span>
                                      ) : null}
                                      {(() => {
                                        const badge = effectiveStageBadge(
                                          barn,
                                          locale,
                                          t.locations.productionStageInheritedSuffix,
                                        );
                                        return badge ? <span>{badge}</span> : null;
                                      })()}
                                      {barn.effective_feed_storage_mode ? (
                                        <span>
                                          {t.locations.feedStorageModeOptions[barn.effective_feed_storage_mode]}
                                          {barn.feed_storage_mode_inherited
                                            ? ` (${t.locations.productionStageInheritedSuffix})`
                                            : ""}
                                        </span>
                                      ) : null}
                                      {advanced ? (
                                        <span>
                                          {t.locations.penCount.replace(
                                            "{count}",
                                            String(barn.pens.length),
                                          )}
                                        </span>
                                      ) : null}
                                    </p>
                                  </div>
                                </div>
                                <NodeActions
                                  busy={barnBusy}
                                  isActive={barn.is_active}
                                  editing={
                                    editTarget?.kind === "barns" && editTarget.barn.id === barn.id
                                  }
                                  editLabel={t.locations.editBarn}
                                  deactivateLabel={t.locations.deactivate}
                                  activateLabel={t.locations.activate}
                                  activeLabel={t.common.active}
                                  inactiveLabel={t.common.inactive}
                                  onEdit={() => openEdit({ kind: "barns", barn })}
                                  onDeactivate={() =>
                                    void setActive("barns", barn.id, barnLabel, false)
                                  }
                                  onActivate={() =>
                                    void setActive("barns", barn.id, barnLabel, true)
                                  }
                                />
                              </div>

                              {advanced && barnOpen ? (
                                <ul
                                  id={barnChildren}
                                  className="vp-location-tree__children [content-visibility:auto] [contain-intrinsic-size:auto_96px]"
                                >
                                  {barn.pens.length === 0 ? (
                                    <li className="text-ink-muted text-xs">
                                      {t.locations.noPens}
                                    </li>
                                  ) : (
                                    barn.pens.map((pen) => {
                                      const pKey = penKey(pen.id);
                                      const penOpen = isOpen(pKey);
                                      const penChildren = childrenId(pKey);
                                      const penBusy = nodeBusy(busyKey, "pens", pen.id);
                                      return (
                                        <li key={pen.id} className="vp-location-tree__child">
                                          <div className="flex flex-wrap gap-3 justify-between items-start">
                                            <div className="flex gap-2 min-w-0 items-start">
                                              <DisclosureToggle
                                                open={penOpen}
                                                label={pen.name}
                                                expandLabel={t.locations.expandNode}
                                                collapseLabel={t.locations.collapseNode}
                                                controlsId={penChildren}
                                                disabled={filtering}
                                                onToggle={() => toggleExpanded(pKey)}
                                              />
                                              <div className="min-w-0 space-y-1 pt-1">
                                                <p
                                                  className="break-words"
                                                  title={pen.name}
                                                >
                                                  {t.locations.penLabel} {pen.name}{" "}
                                                  <span className="code text-xs text-ink-muted break-all">
                                                    {pen.code}
                                                  </span>
                                                  {penCodes.codes[pen.id] ? (
                                                    <span className="text-xs text-ink break-all">
                                                      {penCodes.codes[pen.id]}{" "}
                                                    </span>
                                                  ) : null}
                                                  {!pen.is_active ? (
                                                    <span className="text-ink-muted">
                                                      {" "}
                                                      · {t.locations.inactive}
                                                    </span>
                                                  ) : null}
                                                </p>
                                                <p className="text-xs text-ink-muted flex flex-wrap gap-x-3 gap-y-1">
                                                  {(() => {
                                                    const badge = effectiveStageBadge(
                                                      pen,
                                                      locale,
                                                      t.locations.productionStageInheritedSuffix,
                                                    );
                                                    return badge ? <span>{badge}</span> : null;
                                                  })()}
                                                  <span>
                                                    {t.locations.binCount.replace(
                                                      "{count}",
                                                      String(pen.bins.length),
                                                    )}
                                                  </span>
                                                </p>
                                              </div>
                                            </div>
                                            <NodeActions
                                              busy={penBusy}
                                              isActive={pen.is_active}
                                              editing={
                                                editTarget?.kind === "pens" &&
                                                editTarget.pen.id === pen.id
                                              }
                                              editLabel={t.locations.editPen}
                                              deactivateLabel={t.locations.deactivate}
                                              activateLabel={t.locations.activate}
                                              activeLabel={t.common.active}
                                              inactiveLabel={t.common.inactive}
                                              onEdit={() =>
                                                openEdit({ kind: "pens", pen })
                                              }
                                              onDeactivate={() =>
                                                void setActive(
                                                  "pens",
                                                  pen.id,
                                                  pen.name,
                                                  false,
                                                )
                                              }
                                              onActivate={() =>
                                                void setActive(
                                                  "pens",
                                                  pen.id,
                                                  pen.name,
                                                  true,
                                                )
                                              }
                                            />
                                          </div>
                                          {penOpen ? (
                                            <ul
                                              id={penChildren}
                                              className="vp-location-tree__children [content-visibility:auto] [contain-intrinsic-size:auto_64px]"
                                            >
                                              {pen.bins.length === 0 ? (
                                                <li className="text-ink-muted text-xs">
                                                  {t.locations.noBins}
                                                </li>
                                              ) : (
                                                pen.bins.map((bin) => {
                                                  const binBusy = nodeBusy(
                                                    busyKey,
                                                    "bins",
                                                    bin.id,
                                                  );
                                                  return (
                                                    <li
                                                      key={bin.id}
                                                      className="flex flex-wrap gap-3 justify-between items-start min-w-0"
                                                    >
                                                      <div className="flex gap-2 min-w-0 items-start">
                                                        <span
                                                          className="inline-block h-9 w-9 shrink-0"
                                                          aria-hidden
                                                        />
                                                        <div className="min-w-0 space-y-1 pt-1">
                                                          <p
                                                            className="break-words"
                                                            title={bin.name}
                                                          >
                                                            {t.locations.binLabel}{" "}
                                                            {bin.name}{" "}
                                                            <span className="code text-xs text-ink-muted break-all">
                                                              {bin.code}
                                                            </span>
                                                            {binCodes.codes[bin.id] ? (
                                                              <span className="text-xs text-ink break-all">
                                                                {binCodes.codes[bin.id]}{" "}
                                                              </span>
                                                            ) : null}
                                                            {!bin.is_active ? (
                                                              <span className="text-ink-muted">
                                                                {" "}
                                                                · {t.locations.inactive}
                                                              </span>
                                                            ) : null}
                                                          </p>
                                                          {(() => {
                                                            const badge = effectiveStageBadge(
                                                              bin,
                                                              locale,
                                                              t.locations.productionStageInheritedSuffix,
                                                            );
                                                            const kindBadge =
                                                              bin.storage_kind && bin.storage_kind !== "general"
                                                                ? t.locations.storageKindOptions[bin.storage_kind]
                                                                : null;
                                                            const capacity =
                                                              bin.capacity_quantity && bin.capacity_uom
                                                                ? `${t.locations.capacity}: ${bin.capacity_quantity} ${bin.capacity_uom}`
                                                                : null;
                                                            if (!badge && !kindBadge && !capacity) return null;
                                                            return (
                                                              <p className="text-xs text-ink-muted flex flex-wrap gap-x-3 gap-y-1">
                                                                {kindBadge ? <span>{kindBadge}</span> : null}
                                                                {badge ? <span>{badge}</span> : null}
                                                                {capacity ? <span>{capacity}</span> : null}
                                                              </p>
                                                            );
                                                          })()}
                                                        </div>
                                                      </div>
                                                      <NodeActions
                                                        busy={binBusy}
                                                        isActive={bin.is_active}
                                                        editing={
                                                          editTarget?.kind === "bins" &&
                                                          editTarget.bin.id === bin.id
                                                        }
                                                        editLabel={t.locations.editBin}
                                                        deactivateLabel={
                                                          t.locations.deactivate
                                                        }
                                                        activateLabel={t.locations.activate}
                                                        activeLabel={t.common.active}
                                                        inactiveLabel={t.common.inactive}
                                                        onEdit={() =>
                                                          openEdit({
                                                            kind: "bins",
                                                            bin,
                                                          })
                                                        }
                                                        onDeactivate={() =>
                                                          void setActive(
                                                            "bins",
                                                            bin.id,
                                                            bin.name,
                                                            false,
                                                          )
                                                        }
                                                        onActivate={() =>
                                                          void setActive(
                                                            "bins",
                                                            bin.id,
                                                            bin.name,
                                                            true,
                                                          )
                                                        }
                                                      />
                                                    </li>
                                                  );
                                                })
                                              )}
                                            </ul>
                                          ) : null}
                                        </li>
                                      );
                                    })
                                  )}
                                </ul>
                              ) : null}
                            </li>
                          );
                        })
                      )}
                    </ul>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
        {busyKey ? (
          <p className="text-xs text-ink-muted" aria-live="polite">
            {t.locations.busyWorking}
          </p>
        ) : null}
      </div>

      <DetailDialog
        open={editTarget != null}
        title={editTitle}
        onClose={() => {
          if (!saving) setEditTarget(null);
        }}
        closeLabel={t.common.close}
      >
        {editTarget ? (
          <form onSubmit={(event) => void saveEdit(event)} className="space-y-4">
            <CustomCodeField
              key={`${editEntity?.id}:${editCodes?.[editEntity?.id ?? ""] ?? ""}`}
              defaultValue={editCodes?.[editEntity?.id ?? ""] ?? ""}
            />
            {editTarget.kind === "sites" ? (
              <>
                <FormField
                  label={t.locations.nameAsCode}
                  description={t.locations.siteNameHelp}
                >
                  <input
                    name="name"
                    required
                    maxLength={64}
                    defaultValue={editTarget.site.name}
                    className="w-full border border-line px-2.5 py-2"
                    disabled={saving}
                  />
                </FormField>
                <FormField
                  label={t.locations.country}
                  description={t.locations.siteCountryHelp}
                >
                  <Select
                    name="country_code"
                    required
                    className="w-full border border-line px-2.5 py-2"
                    value={editCountry}
                    onChange={(event) => setEditCountry(event.target.value)}
                    disabled={saving}
                  >
                    <option value="">{t.locations.country}</option>
                    {countries.map((country) => (
                      <option key={country.code} value={country.code}>
                        {countryLabel(country)}
                      </option>
                    ))}
                  </Select>
                </FormField>
                <FormField
                  label={t.locations.timezone}
                  description={t.locations.siteTimezoneHelp}
                >
                  <Select
                    name="timezone"
                    required
                    disabled={!editCountry || saving}
                    key={`${editCountry}:${editTarget.site.id}`}
                    defaultValue={
                      editTimezones.some((tz) => tz.id === editTarget.site.timezone)
                        ? editTarget.site.timezone
                        : (editTimezones[0]?.id ?? "UTC")
                    }
                    className="w-full border border-line px-2.5 py-2 disabled:opacity-40"
                  >
                    {editTimezones.map((tz) => (
                      <option key={tz.id} value={tz.id}>
                        {timezoneLabel(tz)}
                      </option>
                    ))}
                  </Select>
                </FormField>
                <FormField
                  label={t.locations.productionStage}
                  description={t.locations.productionStageHelp}
                >
                  <Select
                    name="production_stage_id"
                    className="w-full border border-line px-2.5 py-2"
                    defaultValue={editTarget.site.production_stage_id ?? ""}
                    disabled={saving}
                  >
                    <option value="">{t.locations.productionStageNone}</option>
                    {stages.map((stage) => (
                      <option key={stage.id} value={stage.id}>
                        {stageLabel(stage, locale)}
                      </option>
                    ))}
                  </Select>
                </FormField>
                <FormField
                  label={t.locations.feedStorageMode}
                  description={t.locations.feedStorageModeHelp}
                >
                  <Select
                    name="feed_storage_mode"
                    className="w-full border border-line px-2.5 py-2"
                    defaultValue={editTarget.site.feed_storage_mode ?? "both"}
                    disabled={saving}
                  >
                    <option value="both">{t.locations.feedStorageModeOptions.both}</option>
                    <option value="sacks">{t.locations.feedStorageModeOptions.sacks}</option>
                    <option value="hoppers">{t.locations.feedStorageModeOptions.hoppers}</option>
                  </Select>
                </FormField>
              </>
            ) : null}

            {editTarget.kind === "barns" ? (
              <>
                <FormField
                  label={t.locations.nameAsCode}
                  description={t.locations.barnNameHelp}
                >
                  <input
                    name="name"
                    required
                    maxLength={64}
                    defaultValue={editTarget.barn.name}
                    className="w-full border border-line px-2.5 py-2"
                    disabled={saving}
                  />
                </FormField>
                <FormField
                  label={t.locations.productionStage}
                  description={t.locations.productionStageHelp}
                >
                  <Select
                    name="production_stage_id"
                    className="w-full border border-line px-2.5 py-2"
                    defaultValue={editTarget.barn.production_stage_id ?? ""}
                    disabled={saving}
                  >
                    <option value="">{t.locations.productionStageInherit}</option>
                    {stages.map((stage) => (
                      <option key={stage.id} value={stage.id}>
                        {stageLabel(stage, locale)}
                      </option>
                    ))}
                  </Select>
                </FormField>
                <FormField
                  label={t.locations.feedStorageMode}
                  description={t.locations.feedStorageModeHelp}
                >
                  <Select
                    name="feed_storage_mode"
                    className="w-full border border-line px-2.5 py-2"
                    defaultValue={editTarget.barn.feed_storage_mode ?? ""}
                    disabled={saving}
                  >
                    <option value="">{t.locations.feedStorageModeInherit}</option>
                    <option value="both">{t.locations.feedStorageModeOptions.both}</option>
                    <option value="sacks">{t.locations.feedStorageModeOptions.sacks}</option>
                    <option value="hoppers">{t.locations.feedStorageModeOptions.hoppers}</option>
                  </Select>
                </FormField>
              </>
            ) : null}

            {editTarget.kind === "pens" ? (
              <>
                <FormField label={t.locations.name} description={t.locations.penNameHelp}>
                  <input
                    name="name"
                    required
                    maxLength={255}
                    defaultValue={editTarget.pen.name}
                    className="w-full border border-line px-2.5 py-2"
                    disabled={saving}
                  />
                </FormField>
                <FormField
                  label={t.locations.productionStage}
                  description={t.locations.productionStageHelp}
                >
                  <Select
                    name="production_stage_id"
                    className="w-full border border-line px-2.5 py-2"
                    defaultValue={editTarget.pen.production_stage_id ?? ""}
                    disabled={saving}
                  >
                    <option value="">{t.locations.productionStageInherit}</option>
                    {stages.map((stage) => (
                      <option key={stage.id} value={stage.id}>
                        {stageLabel(stage, locale)}
                      </option>
                    ))}
                  </Select>
                </FormField>
              </>
            ) : null}

            {editTarget.kind === "bins" ? (
              <>
                <FormField label={t.locations.name} description={t.locations.binNameHelp}>
                  <input
                    name="name"
                    required
                    maxLength={255}
                    defaultValue={editTarget.bin.name}
                    className="w-full border border-line px-2.5 py-2"
                    disabled={saving}
                  />
                </FormField>
                <FormField
                  label={t.locations.productionStage}
                  description={t.locations.productionStageHelp}
                >
                  <Select
                    name="production_stage_id"
                    className="w-full border border-line px-2.5 py-2"
                    defaultValue={editTarget.bin.production_stage_id ?? ""}
                    disabled={saving}
                  >
                    <option value="">{t.locations.productionStageInherit}</option>
                    {stages.map((stage) => (
                      <option key={stage.id} value={stage.id}>
                        {stageLabel(stage, locale)}
                      </option>
                    ))}
                  </Select>
                </FormField>
                <FormField label={t.locations.storageKind} description={t.locations.storageKindHelp}>
                  <Select
                    name="storage_kind"
                    className="w-full border border-line px-2.5 py-2"
                    value={editBinKind}
                    onChange={(event) => setEditBinKind(event.target.value as BinStorageKind)}
                    disabled={saving}
                  >
                    <option value="general">{t.locations.storageKindOptions.general}</option>
                    <option value="sack_storage">{t.locations.storageKindOptions.sack_storage}</option>
                    <option value="hopper">{t.locations.storageKindOptions.hopper}</option>
                  </Select>
                </FormField>
                <FormField
                  label={t.locations.capacityQuantity}
                  description={t.locations.capacityHelp}
                >
                  <input
                    name="capacity_quantity"
                    required={editBinKind === "hopper"}
                    inputMode="decimal"
                    defaultValue={editTarget.bin.capacity_quantity ?? ""}
                    className="w-full border border-line px-2.5 py-2"
                    disabled={saving}
                  />
                </FormField>
                <FormField
                  label={t.locations.capacityUom}
                  description={
                    editBinKind === "hopper" ? t.locations.hopperUnitImmutableHint : undefined
                  }
                >
                  {editBinKind === "hopper" ? (
                    <Select
                      name="capacity_uom"
                      required
                      defaultValue={editTarget.bin.capacity_uom ?? ""}
                      className="w-full border border-line px-2.5 py-2"
                      disabled={saving}
                    >
                      <option value="">{t.common.select}</option>
                      {uomUnits
                        .filter((u) => u.type_code === "mass" || u.type_code === "volume")
                        .map((u) => (
                          <option key={u.code} value={u.code}>
                            {u.code} ({u.type_code}) — {u.name}
                          </option>
                        ))}
                    </Select>
                  ) : (
                    <input
                      name="capacity_uom"
                      maxLength={32}
                      defaultValue={editTarget.bin.capacity_uom ?? ""}
                      className="w-full border border-line px-2.5 py-2"
                      disabled={saving}
                    />
                  )}
                </FormField>
              </>
            ) : null}

            <div className="flex flex-wrap gap-3 justify-end pt-1">
              <button
                type="button"
                className="border border-line px-3 py-2 disabled:opacity-40"
                disabled={saving}
                onClick={() => setEditTarget(null)}
              >
                {t.common.cancel}
              </button>
              <button
                type="submit"
                className="vp-btn-primary px-3 py-2 disabled:opacity-40"
                disabled={saving}
              >
                {saving ? t.common.saving : t.common.save}
              </button>
            </div>
          </form>
        ) : null}
      </DetailDialog>
    </>
  );
}
