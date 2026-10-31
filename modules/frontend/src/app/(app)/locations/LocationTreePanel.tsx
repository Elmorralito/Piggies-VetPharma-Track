"use client";

import { FormEvent, useDeferredValue, useEffect, useMemo, useState } from "react";

import { AuditStamp } from "@/components/AuditStamp";
import { DetailDialog } from "@/components/DetailDialog";
import { FormField } from "@/components/FormField";
import {
  countries,
  countryLabel,
  timezonesForCountry,
  timezoneLabel,
} from "@/data/reference";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { locationLabel } from "@/lib/locationLabel";
import { stageLabel, type ProductionStage } from "@/lib/productionStage";
import type {
  BarnNode,
  BinNode,
  LocationStageFields,
  PenNode,
  SiteNode,
} from "@/lib/types";

type LocationKind = "sites" | "barns" | "pens" | "bins";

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

function PencilIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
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

function NodeActions({
  busy,
  isActive,
  editing = false,
  onEdit,
  onDeactivate,
  onActivate,
  editLabel,
  deactivateLabel,
  activateLabel,
  activeLabel,
  inactiveLabel,
}: {
  busy: boolean;
  isActive: boolean;
  editing?: boolean;
  onEdit: () => void;
  onDeactivate: () => void;
  onActivate: () => void;
  editLabel: string;
  deactivateLabel: string;
  activateLabel: string;
  activeLabel: string;
  inactiveLabel: string;
}) {
  return (
    <div className="flex flex-nowrap items-center justify-end gap-2 shrink-0">
      <button
        type="button"
        className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border text-ink transition-colors disabled:opacity-40 ${
          editing
            ? "border-teal bg-teal/10 text-teal-deep"
            : "border-line/80 bg-surface-raised/70 hover:bg-teal-soft/70"
        }`}
        aria-expanded={editing}
        aria-label={editLabel}
        title={editLabel}
        disabled={busy}
        onClick={onEdit}
      >
        <PencilIcon className="h-4 w-4" />
      </button>
      <button
        type="button"
        role="switch"
        aria-checked={isActive}
        aria-label={isActive ? deactivateLabel : activateLabel}
        title={isActive ? deactivateLabel : activateLabel}
        disabled={busy}
        onClick={() => (isActive ? onDeactivate() : onActivate())}
        className="inline-flex shrink-0 items-center gap-2 rounded-sm border border-line/80 bg-surface-raised/70 px-2 py-1.5 disabled:opacity-50"
      >
        <span
          className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors ${
            isActive ? "bg-teal" : "bg-line"
          }`}
          aria-hidden
        >
          <span
            className={`inline-block h-4 w-4 rounded-full bg-surface-raised shadow-sm transition-transform ${
              isActive ? "translate-x-4" : "translate-x-0.5"
            }`}
          />
        </span>
        <span className="text-xs text-ink-muted whitespace-nowrap">
          {isActive ? activeLabel : inactiveLabel}
        </span>
      </button>
    </div>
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
  locale,
  advanced,
  onReload,
  onError,
  onMessage,
}: LocationTreePanelProps) {
  const t = useMessages();
  const [filter, setFilter] = useState("");
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [editTarget, setEditTarget] = useState<EditTarget | null>(null);
  const [editCountry, setEditCountry] = useState("");
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const [didSeedExpand, setDidSeedExpand] = useState(false);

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
    if (!filterQuery) return sites;
    return sites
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
  }, [sites, filterQuery]);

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
      await apiFetch(`locations/${kind}/${id}/${action}`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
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
    }
    setEditTarget(target);
  }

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
        await apiFetch(`locations/sites/${editTarget.site.id}`, {
          method: "PATCH",
          idempotencyKey: newIdempotencyKey(),
          body: {
            name,
            code: name,
            timezone: String(form.get("timezone") || "UTC"),
            country_code: country || null,
            ...stageBody,
          },
        });
        onMessage(t.locations.siteUpdated);
      } else if (editTarget.kind === "barns") {
        await apiFetch(`locations/barns/${editTarget.barn.id}`, {
          method: "PATCH",
          idempotencyKey: newIdempotencyKey(),
          body: { name, code: name, ...stageBody },
        });
        onMessage(t.locations.barnUpdated);
      } else if (editTarget.kind === "pens") {
        const code = String(form.get("code") ?? "").trim() || name;
        await apiFetch(`locations/pens/${editTarget.pen.id}`, {
          method: "PATCH",
          idempotencyKey: newIdempotencyKey(),
          body: { name, code, ...stageBody },
        });
        onMessage(t.locations.penUpdated);
      } else {
        const code = String(form.get("code") ?? "").trim() || name;
        const qtyRaw = String(form.get("capacity_quantity") ?? "").trim();
        const uomRaw = String(form.get("capacity_uom") ?? "").trim();
        await apiFetch(`locations/bins/${editTarget.bin.id}`, {
          method: "PATCH",
          idempotencyKey: newIdempotencyKey(),
          body: {
            name,
            code,
            capacity_quantity: qtyRaw || null,
            capacity_uom: uomRaw || null,
            ...stageBody,
          },
        });
        onMessage(t.locations.binUpdated);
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
      <div className="vp-list p-4 space-y-4 min-w-0">
        <div className="space-y-1.5">
          <p className="font-medium">{t.locations.currentTree}</p>
          <p className="text-sm text-ink-muted leading-relaxed max-w-prose">
            {t.locations.currentTreeHelp}
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-3 justify-between">
          <FormField label={t.locations.filterTree}>
            <input
              type="search"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              placeholder={t.locations.filterTreePlaceholder}
              className="w-full max-w-md border border-line px-2.5 py-2 min-w-0"
              aria-label={t.locations.filterTree}
              aria-busy={filterPending || undefined}
            />
          </FormField>
          {sites.length > 0 ? (
            <div className="flex flex-wrap gap-3 pb-0.5">
              <button
                type="button"
                className="underline text-teal-deep min-h-9 disabled:opacity-40"
                disabled={filtering}
                title={filterHint}
                onClick={expandAll}
              >
                {t.locations.expandAll}
              </button>
              <button
                type="button"
                className="underline text-teal-deep min-h-9 disabled:opacity-40"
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
            className={`space-y-3 text-sm min-w-0 divide-y divide-line/60 ${
              filterPending ? "opacity-80" : ""
            }`}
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
              return (
                <li key={site.id} className="space-y-2 min-w-0 pt-3 first:pt-0">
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
                        <p className="font-medium break-words" title={siteLabel}>
                          <span className="text-ink-muted font-normal">
                            {t.locations.siteLabel}{" "}
                          </span>
                          {siteLabel}
                          {!site.is_active ? (
                            <span className="text-ink-muted"> · {t.locations.inactive}</span>
                          ) : null}
                        </p>
                        <p className="text-xs text-ink-muted flex flex-wrap gap-x-3 gap-y-1">
                          <span className="code break-all">{site.code}</span>
                          {country ? <span>{countryLabel(country)}</span> : null}
                          <span>{site.timezone}</span>
                          {(() => {
                            const badge = effectiveStageBadge(
                              site,
                              locale,
                              t.locations.productionStageInheritedSuffix,
                            );
                            return badge ? <span>{badge}</span> : null;
                          })()}
                          <AuditStamp
                            author={site.author_display_name || site.author_email}
                            createdAt={site.created_at}
                          />
                          <span>
                            {t.locations.barnCount.replace(
                              "{count}",
                              String(site.barns.length),
                            )}
                          </span>
                        </p>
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
                      className="ml-4 sm:ml-6 space-y-3 border-l border-line pl-3 min-w-0 [content-visibility:auto] [contain-intrinsic-size:auto_120px]"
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
                            <li key={barn.id} className="space-y-2 min-w-0">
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
                                    <p className="break-words" title={barnLabel}>
                                      {t.locations.barnLabel} {barnLabel}
                                      {!barn.is_active ? (
                                        <span className="text-ink-muted">
                                          {" "}
                                          · {t.locations.inactive}
                                        </span>
                                      ) : null}
                                    </p>
                                    <p className="text-xs text-ink-muted flex flex-wrap gap-x-3 gap-y-1">
                                      <span className="code break-all">{barn.code}</span>
                                      {(() => {
                                        const badge = effectiveStageBadge(
                                          barn,
                                          locale,
                                          t.locations.productionStageInheritedSuffix,
                                        );
                                        return badge ? <span>{badge}</span> : null;
                                      })()}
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
                                  className="ml-4 sm:ml-6 space-y-2 border-l border-line pl-3 min-w-0 [content-visibility:auto] [contain-intrinsic-size:auto_96px]"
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
                                        <li key={pen.id} className="space-y-2 min-w-0">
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
                                              className="ml-4 sm:ml-6 space-y-1 border-l border-line pl-3 min-w-0 [content-visibility:auto] [contain-intrinsic-size:auto_64px]"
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
                                                            const capacity =
                                                              bin.capacity_quantity && bin.capacity_uom
                                                                ? `${t.locations.capacity}: ${bin.capacity_quantity} ${bin.capacity_uom}`
                                                                : null;
                                                            if (!badge && !capacity) return null;
                                                            return (
                                                              <p className="text-xs text-ink-muted flex flex-wrap gap-x-3 gap-y-1">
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
                  <select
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
                  </select>
                </FormField>
                <FormField
                  label={t.locations.timezone}
                  description={t.locations.siteTimezoneHelp}
                >
                  <select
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
                  </select>
                </FormField>
                <FormField
                  label={t.locations.productionStage}
                  description={t.locations.productionStageHelp}
                >
                  <select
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
                  </select>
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
                  <select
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
                  </select>
                </FormField>
              </>
            ) : null}

            {editTarget.kind === "pens" ? (
              <>
                <FormField label={t.common.code} description={t.locations.penCodeHelp}>
                  <input
                    name="code"
                    maxLength={64}
                    defaultValue={editTarget.pen.code}
                    className="w-full border border-line px-2.5 py-2"
                    disabled={saving}
                  />
                </FormField>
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
                  <select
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
                  </select>
                </FormField>
              </>
            ) : null}

            {editTarget.kind === "bins" ? (
              <>
                <FormField label={t.common.code} description={t.locations.binCodeHelp}>
                  <input
                    name="code"
                    maxLength={64}
                    defaultValue={editTarget.bin.code}
                    className="w-full border border-line px-2.5 py-2"
                    disabled={saving}
                  />
                </FormField>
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
                  <select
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
                  </select>
                </FormField>
                <FormField
                  label={t.locations.capacityQuantity}
                  description={t.locations.capacityHelp}
                >
                  <input
                    name="capacity_quantity"
                    inputMode="decimal"
                    defaultValue={editTarget.bin.capacity_quantity ?? ""}
                    className="w-full border border-line px-2.5 py-2"
                    disabled={saving}
                  />
                </FormField>
                <FormField label={t.locations.capacityUom}>
                  <input
                    name="capacity_uom"
                    maxLength={32}
                    defaultValue={editTarget.bin.capacity_uom ?? ""}
                    className="w-full border border-line px-2.5 py-2"
                    disabled={saving}
                  />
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
                className="bg-teal text-surface-raised px-3 py-2 disabled:opacity-40"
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
