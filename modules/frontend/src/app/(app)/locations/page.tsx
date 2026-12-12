"use client";


import { Select } from "@/components/Select";
import { FormEvent, useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { CustomCodeField } from "@/components/CustomCodeField";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import {
  countries,
  countryLabel,
  timezonesForCountry,
  timezoneLabel,
} from "@/data/reference";
import { ChevronDownIcon } from "@/components/icons/NavIcons";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { type CustomCodeEntity, saveCustomCode } from "@/lib/customCodes";
import { locationLabel } from "@/lib/locationLabel";
import { stageLabel, type ProductionStage } from "@/lib/productionStage";
import type {
  BinStorageKind,
  FeedStorageMode,
  LocationTree,
  SiteNode,
} from "@/lib/types";

import { LocationTreePanel } from "./LocationTreePanel";

export default function LocationsPage() {
  const t = useMessages();
  const { locale } = useLocale();
  const { settings, refreshSites } = useSelectedBin();
  const advanced = settings.pen_bin_hierarchy_enabled;
  const [sites, setSites] = useState<SiteNode[]>([]);
  const [stages, setStages] = useState<ProductionStage[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [barnSiteId, setBarnSiteId] = useState("");
  const [penBarnId, setPenBarnId] = useState("");
  const [binPenId, setBinPenId] = useState("");
  const [createBinKind, setCreateBinKind] = useState<BinStorageKind>("general");
  const [siteCountryCode, setSiteCountryCode] = useState("");
  const [uomUnits, setUomUnits] = useState<{ code: string; name: string; type_code: string }[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [createPreferenceSet, setCreatePreferenceSet] = useState(false);
  const [treeReady, setTreeReady] = useState(false);

  const siteTimezones = useMemo(
    () => timezonesForCountry(siteCountryCode),
    [siteCountryCode],
  );
  const siteTimezoneDefault = siteTimezones[0]?.id ?? "UTC";

  const activeSites = useMemo(
    () => sites.filter((site) => site.is_active),
    [sites],
  );
  const activeBarns = useMemo(
    () =>
      activeSites.flatMap((site) =>
        site.barns
          .filter((barn) => barn.is_active)
          .map((barn) => ({ ...barn, siteLabel: locationLabel(site) })),
      ),
    [activeSites],
  );
  const activePens = useMemo(
    () =>
      activeBarns.flatMap((barn) =>
        barn.pens
          .filter((pen) => pen.is_active)
          .map((pen) => ({
            ...pen,
            barnLabel: `${barn.siteLabel} · ${locationLabel(barn)}`,
          })),
      ),
    [activeBarns],
  );

  async function reload() {
    const [tree, stageData, uomData] = await Promise.all([
      apiFetch<LocationTree>("locations/tree", {
        searchParams: { include_inactive: "true" },
      }),
      apiFetch<{ items: ProductionStage[] }>("production-stages"),
      apiFetch<{ items: { code: string; name: string; type_code: string }[] }>("uom/units").catch(
        () => ({ items: [] }),
      ),
    ]);
    setSites(tree.sites ?? []);
    setStages(stageData.items ?? []);
    setUomUnits(uomData.items ?? []);
    await refreshSites().catch(() => undefined);
  }

  useEffect(() => {
    void reload()
      .then(() => setTreeReady(true))
      .catch((err) => {
        setTreeReady(true);
        setError(formatApiError(err));
      });
  }, []);

  useEffect(() => {
    if (!treeReady || createPreferenceSet) return;
    setShowCreate(sites.length === 0);
  }, [treeReady, sites.length, createPreferenceSet]);

  async function createSite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const name = String(form.get("name")).trim();
    const stageId = String(form.get("production_stage_id") || "").trim();
    const customCode = String(form.get("custom_code") || "").trim();
    try {
      const created = await apiFetch<{ id: string }>("locations/sites", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          name,
          timezone: String(form.get("timezone") || "UTC"),
          country_code: String(form.get("country_code") || "").trim().toUpperCase() || null,
          production_stage_id: stageId || null,
          feed_storage_mode: (String(form.get("feed_storage_mode") || "both") as FeedStorageMode),
        },
      });
      if (customCode) await saveCustomCode("site", created.id, customCode);
      setMessage(t.locations.siteCreated);
      formEl.reset();
      setSiteCountryCode("");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function createBarn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const name = String(form.get("name")).trim();
    const stageId = String(form.get("production_stage_id") || "").trim();
    const customCode = String(form.get("custom_code") || "").trim();
    const modeRaw = String(form.get("feed_storage_mode") || "").trim();
    try {
      const created = await apiFetch<{ id: string }>("locations/barns", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          site_id: String(form.get("parent_id")),
          name,
          production_stage_id: stageId || null,
          feed_storage_mode: modeRaw ? (modeRaw as FeedStorageMode) : null,
        },
      });
      if (customCode) await saveCustomCode("barn", created.id, customCode);
      setMessage(
        advanced ? t.locations.barnCreatedAdvanced : t.locations.barnCreated,
      );
      formEl.reset();
      setBarnSiteId("");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function createChild(
    event: FormEvent<HTMLFormElement>,
    kind: "pens" | "bins",
  ) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const stageId = String(form.get("production_stage_id") || "").trim();
    const customCode = String(form.get("custom_code") || "").trim();
    const body: Record<string, string | null> = {
      name: String(form.get("name")),
      production_stage_id: stageId || null,
    };
    if (kind === "pens") body.barn_id = String(form.get("parent_id"));
    if (kind === "bins") {
      body.pen_id = String(form.get("parent_id"));
      const storageKind = (String(form.get("storage_kind") || "general") as BinStorageKind);
      body.storage_kind = storageKind;
      const capQty = String(form.get("capacity_quantity") || "").trim();
      const capUom = String(form.get("capacity_uom") || "").trim();
      if (capQty) body.capacity_quantity = capQty;
      if (capUom) body.capacity_uom = capUom;
    }
    try {
      const created = await apiFetch<{ id: string }>(`locations/${kind}`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body,
      });
      const entity: CustomCodeEntity = kind === "pens" ? "pen" : "bin";
      if (customCode) await saveCustomCode(entity, created.id, customCode);
      setMessage(kind === "pens" ? t.locations.penCreated : t.locations.binCreated);
      formEl.reset();
      if (kind === "pens") setPenBarnId("");
      if (kind === "bins") {
        setBinPenId("");
        setCreateBinKind("general");
      }
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-8 w-full min-w-0">
      <header>
        <ModuleTitle title={t.locations.title} helpSlug="locations" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">
          {advanced ? t.locations.subtitle : t.locations.subtitleSimple}
        </p>
        <p className="text-sm text-ink-muted mt-2">
          {advanced ? t.locations.glossary : t.locations.glossarySimple}
        </p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <LocationTreePanel
        sites={sites}
        stages={stages}
        uomUnits={uomUnits}
        locale={locale}
        advanced={advanced}
        onReload={reload}
        onError={(err) => {
          setMessage(null);
          setError(err);
        }}
        onMessage={(msg) => {
          setError(null);
          setMessage(msg);
        }}
      />

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="vp-btn-ghost inline-flex w-fit max-w-full items-center gap-2 border border-line min-h-11 px-3 py-2 text-sm font-medium text-ink"
          aria-expanded={showCreate}
          aria-controls="location-create-forms"
          onClick={() => {
            setCreatePreferenceSet(true);
            setShowCreate((open) => !open);
          }}
        >
          <span className="text-balance text-left">
            {showCreate ? t.locations.hideCreateForms : t.locations.showCreateForms}
          </span>
          <ChevronDownIcon
            className={`h-4 w-4 shrink-0 text-teal transition-transform duration-150 ${
              showCreate ? "rotate-180" : ""
            }`}
          />
        </button>
      </div>

      {showCreate ? (
      <div id="location-create-forms" className="space-y-8">
      <form onSubmit={createSite} className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 vp-panel items-end">
        <p className="sm:col-span-2 lg:col-span-4 font-medium">{t.locations.createSite}</p>
        <FormField label={t.locations.nameAsCode} description={t.locations.siteNameHelp}>
          <input
            name="name"
            required
            maxLength={64}
            placeholder={t.locations.nameAsCode}
            className="w-full border border-line px-2.5 py-2"
          />
        </FormField>
        <FormField label={t.locations.country} description={t.locations.siteCountryHelp}>
          <Select
            name="country_code"
            required
            className="w-full border border-line px-2.5 py-2"
            value={siteCountryCode}
            onChange={(event) => setSiteCountryCode(event.target.value)}
          >
            <option value="">{t.locations.country}</option>
            {countries.map((country) => (
              <option key={country.code} value={country.code}>
                {countryLabel(country)}
              </option>
            ))}
          </Select>
        </FormField>
        <FormField label={t.locations.timezone} description={t.locations.siteTimezoneHelp}>
          <Select
            name="timezone"
            required
            disabled={!siteCountryCode}
            key={`${siteCountryCode}:${siteTimezoneDefault}`}
            defaultValue={siteTimezoneDefault}
            className="w-full border border-line px-2.5 py-2 disabled:opacity-40"
          >
            {siteTimezones.map((tz) => (
              <option key={tz.id} value={tz.id}>
                {timezoneLabel(tz)}
              </option>
            ))}
          </Select>
        </FormField>
        <FormField label={t.locations.productionStage} description={t.locations.productionStageHelp}>
          <Select name="production_stage_id" className="w-full border border-line px-2.5 py-2" defaultValue="">
            <option value="">{t.locations.productionStageNone}</option>
            {stages.map((stage) => (
              <option key={stage.id} value={stage.id}>
                {stageLabel(stage, locale)}
              </option>
            ))}
          </Select>
        </FormField>
        <FormField label={t.locations.feedStorageMode} description={t.locations.feedStorageModeHelp}>
          <Select name="feed_storage_mode" className="w-full border border-line px-2.5 py-2" defaultValue="both">
            <option value="both">{t.locations.feedStorageModeOptions.both}</option>
            <option value="sacks">{t.locations.feedStorageModeOptions.sacks}</option>
            <option value="hoppers">{t.locations.feedStorageModeOptions.hoppers}</option>
          </Select>
        </FormField>
        <CustomCodeField />
        <button type="submit" className="vp-btn-primary px-3 py-2 h-[42px]">
          {t.locations.createSite}
        </button>
      </form>

      <form onSubmit={createBarn} className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4 vp-panel items-end">
        <p className="sm:col-span-2 xl:col-span-4 font-medium">{t.locations.createBarn}</p>
        <FormField label={t.locations.parentSiteId} description={t.locations.barnSiteHelp}>
          <Select
            name="parent_id"
            required
            className="w-full border border-line px-2.5 py-2"
            value={barnSiteId}
            onChange={(event) => setBarnSiteId(event.target.value)}
          >
            <option value="" disabled>
              {t.locations.parentSiteId}
            </option>
            {activeSites.map((site) => (
              <option key={site.id} value={site.id}>
                {locationLabel(site)}
              </option>
            ))}
          </Select>
        </FormField>
        <FormField label={t.locations.nameAsCode} description={t.locations.barnNameHelp}>
          <input
            name="name"
            required
            maxLength={64}
            placeholder={t.locations.nameAsCode}
            className="w-full border border-line px-2.5 py-2"
          />
        </FormField>
        <FormField label={t.locations.productionStage} description={t.locations.productionStageHelp}>
          <Select name="production_stage_id" className="w-full border border-line px-2.5 py-2" defaultValue="">
            <option value="">{t.locations.productionStageInherit}</option>
            {stages.map((stage) => (
              <option key={stage.id} value={stage.id}>
                {stageLabel(stage, locale)}
              </option>
            ))}
          </Select>
        </FormField>
        <FormField label={t.locations.feedStorageMode} description={t.locations.feedStorageModeHelp}>
          <Select name="feed_storage_mode" className="w-full border border-line px-2.5 py-2" defaultValue="">
            <option value="">{t.locations.feedStorageModeInherit}</option>
            <option value="both">{t.locations.feedStorageModeOptions.both}</option>
            <option value="sacks">{t.locations.feedStorageModeOptions.sacks}</option>
            <option value="hoppers">{t.locations.feedStorageModeOptions.hoppers}</option>
          </Select>
        </FormField>
        <CustomCodeField />
        <button type="submit" className="vp-btn-primary px-3 py-2 h-[42px]">
          {t.locations.createBarn}
        </button>
      </form>

      {advanced ? (
        <>
          <form
            onSubmit={(e) => void createChild(e, "pens")}
            className="grid sm:grid-cols-2 xl:grid-cols-5 gap-4 vp-panel items-end"
          >
            <p className="sm:col-span-2 xl:col-span-5 font-medium">{t.locations.createPen}</p>
            <FormField label={t.locations.parentBarnId} description={t.locations.penBarnHelp}>
              <Select
                name="parent_id"
                required
                className="w-full border border-line px-2.5 py-2"
                value={penBarnId}
                onChange={(event) => setPenBarnId(event.target.value)}
              >
                <option value="" disabled>
                  {t.locations.parentBarnId}
                </option>
                {activeBarns.map((barn) => (
                  <option key={barn.id} value={barn.id}>
                    {barn.siteLabel} · {locationLabel(barn)}
                  </option>
                ))}
              </Select>
            </FormField>
            <CustomCodeField />
            <FormField label={t.locations.name} description={t.locations.penNameHelp}>
              <input
                name="name"
                required
                placeholder={t.locations.name}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={t.locations.productionStage} description={t.locations.productionStageHelp}>
              <Select name="production_stage_id" className="w-full border border-line px-2.5 py-2" defaultValue="">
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
                value={createBinKind}
                onChange={(event) => setCreateBinKind(event.target.value as BinStorageKind)}
              >
                <option value="general">{t.locations.storageKindOptions.general}</option>
                <option value="sack_storage">{t.locations.storageKindOptions.sack_storage}</option>
                <option value="hopper">{t.locations.storageKindOptions.hopper}</option>
              </Select>
            </FormField>
            {createBinKind === "hopper" ? (
              <>
                <FormField label={t.locations.capacityQuantity} description={t.locations.capacityHelp}>
                  <input
                    name="capacity_quantity"
                    required
                    inputMode="decimal"
                    className="w-full border border-line px-2.5 py-2"
                  />
                </FormField>
                <FormField label={t.locations.capacityUom} description={t.locations.hopperUnitImmutableHint}>
                  <Select name="capacity_uom" required className="w-full border border-line px-2.5 py-2" defaultValue="">
                    <option value="">{t.common.select}</option>
                    {uomUnits
                      .filter((u) => u.type_code === "mass" || u.type_code === "volume")
                      .map((u) => (
                        <option key={u.code} value={u.code}>
                          {u.code} ({u.type_code}) — {u.name}
                        </option>
                      ))}
                  </Select>
                </FormField>
              </>
            ) : null}
            <button type="submit" className="vp-btn-primary px-3 py-2 h-[42px]">
              {t.locations.createPen}
            </button>
          </form>
          <form
            onSubmit={(e) => void createChild(e, "bins")}
            className="grid sm:grid-cols-2 xl:grid-cols-5 gap-4 vp-panel items-end"
          >
            <p className="sm:col-span-2 xl:col-span-5 font-medium">{t.locations.createBin}</p>
            <FormField label={t.locations.parentPenId} description={t.locations.binPenHelp}>
              <Select
                name="parent_id"
                required
                className="w-full border border-line px-2.5 py-2"
                value={binPenId}
                onChange={(event) => setBinPenId(event.target.value)}
              >
                <option value="" disabled>
                  {t.locations.parentPenId}
                </option>
                {activePens.map((pen) => (
                  <option key={pen.id} value={pen.id}>
                    {pen.barnLabel} · {locationLabel(pen)}
                  </option>
                ))}
              </Select>
            </FormField>
            <CustomCodeField />
            <FormField label={t.locations.name} description={t.locations.binNameHelp}>
              <input
                name="name"
                required
                placeholder={t.locations.name}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={t.locations.productionStage} description={t.locations.productionStageHelp}>
              <Select name="production_stage_id" className="w-full border border-line px-2.5 py-2" defaultValue="">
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
                value={createBinKind}
                onChange={(event) => setCreateBinKind(event.target.value as BinStorageKind)}
              >
                <option value="general">{t.locations.storageKindOptions.general}</option>
                <option value="sack_storage">{t.locations.storageKindOptions.sack_storage}</option>
                <option value="hopper">{t.locations.storageKindOptions.hopper}</option>
              </Select>
            </FormField>
            {createBinKind === "hopper" ? (
              <>
                <FormField label={t.locations.capacityQuantity} description={t.locations.capacityHelp}>
                  <input
                    name="capacity_quantity"
                    required
                    inputMode="decimal"
                    className="w-full border border-line px-2.5 py-2"
                  />
                </FormField>
                <FormField label={t.locations.capacityUom} description={t.locations.hopperUnitImmutableHint}>
                  <Select name="capacity_uom" required className="w-full border border-line px-2.5 py-2" defaultValue="">
                    <option value="">{t.common.select}</option>
                    {uomUnits
                      .filter((u) => u.type_code === "mass" || u.type_code === "volume")
                      .map((u) => (
                        <option key={u.code} value={u.code}>
                          {u.code} ({u.type_code}) — {u.name}
                        </option>
                      ))}
                  </Select>
                </FormField>
              </>
            ) : null}
            <button type="submit" className="vp-btn-primary px-3 py-2 h-[42px]">
              {t.locations.createBin}
            </button>
          </form>
        </>
      ) : null}
      </div>
      ) : null}
    </div>
  );
}
