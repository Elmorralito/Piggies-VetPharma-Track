"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import {
  countries,
  countryLabel,
  timezonesForCountry,
  timezoneLabel,
} from "@/data/reference";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { locationLabel } from "@/lib/locationLabel";
import type { LocationTree, SiteNode } from "@/lib/types";

type LocationKind = "sites" | "barns" | "pens" | "bins";

export default function LocationsPage() {
  const t = useMessages();
  const { settings, refreshSites } = useSelectedBin();
  const advanced = settings.pen_bin_hierarchy_enabled;
  const [sites, setSites] = useState<SiteNode[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [barnSiteId, setBarnSiteId] = useState("");
  const [penBarnId, setPenBarnId] = useState("");
  const [binPenId, setBinPenId] = useState("");
  const [siteCountryCode, setSiteCountryCode] = useState("");

  const siteTimezones = useMemo(
    () => timezonesForCountry(siteCountryCode),
    [siteCountryCode],
  );
  const siteTimezoneDefault = siteTimezones[0]?.id ?? "UTC";

  const activeSites = sites.filter((site) => site.is_active);
  const activeBarns = activeSites.flatMap((site) =>
    site.barns
      .filter((barn) => barn.is_active)
      .map((barn) => ({ ...barn, siteLabel: locationLabel(site) })),
  );
  const activePens = activeBarns.flatMap((barn) =>
    barn.pens
      .filter((pen) => pen.is_active)
      .map((pen) => ({ ...pen, barnLabel: `${barn.siteLabel} · ${locationLabel(barn)}` })),
  );

  async function reload() {
    const tree = await apiFetch<LocationTree>("locations/tree", {
      searchParams: { include_inactive: "true" },
    });
    setSites(tree.sites ?? []);
    await refreshSites().catch(() => undefined);
  }

  useEffect(() => {
    void reload().catch((err) => setError(formatApiError(err)));
  }, []);

  async function createSite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const name = String(form.get("name")).trim();
    try {
      await apiFetch("locations/sites", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          code: name,
          name,
          timezone: String(form.get("timezone") || "UTC"),
          country_code: String(form.get("country_code") || "").trim().toUpperCase() || null,
        },
      });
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
    try {
      await apiFetch("locations/barns", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          site_id: String(form.get("parent_id")),
          code: name,
          name,
        },
      });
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
    const body: Record<string, string> = {
      code: String(form.get("code")),
      name: String(form.get("name")),
    };
    if (kind === "pens") body.barn_id = String(form.get("parent_id"));
    if (kind === "bins") body.pen_id = String(form.get("parent_id"));
    try {
      await apiFetch(`locations/${kind}`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body,
      });
      setMessage(kind === "pens" ? t.locations.penCreated : t.locations.binCreated);
      formEl.reset();
      if (kind === "pens") setPenBarnId("");
      if (kind === "bins") setBinPenId("");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function setActive(
    kind: LocationKind,
    id: string,
    label: string,
    active: boolean,
  ) {
    setError(null);
    setMessage(null);
    const action = active ? "activate" : "deactivate";
    try {
      await apiFetch(`locations/${kind}/${id}/${action}`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {},
      });
      setMessage(
        (active ? t.locations.activated : t.locations.deactivated).replace(
          "{label}",
          label,
        ),
      );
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
          <select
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
          </select>
        </FormField>
        <FormField label={t.locations.timezone} description={t.locations.siteTimezoneHelp}>
          <select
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
          </select>
        </FormField>
        <button type="submit" className="bg-teal text-surface-raised px-3 py-2 h-[42px]">
          {t.locations.createSite}
        </button>
      </form>

      <form onSubmit={createBarn} className="grid sm:grid-cols-3 gap-4 vp-panel items-end">
        <p className="sm:col-span-3 font-medium">{t.locations.createBarn}</p>
        <FormField label={t.locations.parentSiteId} description={t.locations.barnSiteHelp}>
          <select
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
          </select>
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
        <button type="submit" className="bg-teal text-surface-raised px-3 py-2 h-[42px]">
          {t.locations.createBarn}
        </button>
      </form>

      {advanced ? (
        <>
          <form
            onSubmit={(e) => void createChild(e, "pens")}
            className="grid sm:grid-cols-4 gap-4 vp-panel items-end"
          >
            <p className="sm:col-span-4 font-medium">{t.locations.createPen}</p>
            <FormField label={t.locations.parentBarnId} description={t.locations.penBarnHelp}>
              <select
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
              </select>
            </FormField>
            <FormField label={t.common.code} description={t.locations.penCodeHelp}>
              <input
                name="code"
                placeholder={t.common.codeOptional}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={t.locations.name} description={t.locations.penNameHelp}>
              <input
                name="name"
                required
                placeholder={t.locations.name}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <button type="submit" className="bg-teal text-surface-raised px-3 py-2 h-[42px]">
              {t.locations.createPen}
            </button>
          </form>
          <form
            onSubmit={(e) => void createChild(e, "bins")}
            className="grid sm:grid-cols-4 gap-4 vp-panel items-end"
          >
            <p className="sm:col-span-4 font-medium">{t.locations.createBin}</p>
            <FormField label={t.locations.parentPenId} description={t.locations.binPenHelp}>
              <select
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
              </select>
            </FormField>
            <FormField label={t.common.code} description={t.locations.binCodeHelp}>
              <input
                name="code"
                placeholder={t.common.codeOptional}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={t.locations.name} description={t.locations.binNameHelp}>
              <input
                name="name"
                required
                placeholder={t.locations.name}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <button type="submit" className="bg-teal text-surface-raised px-3 py-2 h-[42px]">
              {t.locations.createBin}
            </button>
          </form>
        </>
      ) : null}

      <div className="vp-list p-4 space-y-4">
        <p className="font-medium">{t.locations.currentTree}</p>
        {sites.length === 0 ? (
          <p className="text-sm text-ink-muted">{t.locations.noSites}</p>
        ) : (
          <ul className="space-y-4 text-sm">
            {sites.map((site) => (
              <li key={site.id} className="space-y-2">
                <div className="flex flex-wrap gap-3 justify-between items-center">
                  <p className="font-medium">
                    {locationLabel(site)}
                    {!site.is_active ? (
                      <span className="text-ink-muted"> · {t.locations.inactive}</span>
                    ) : null}
                  </p>
                  {site.is_active ? (
                    <button
                      type="button"
                      className="underline text-block"
                      onClick={() =>
                        void setActive("sites", site.id, locationLabel(site), false)
                      }
                    >
                      {t.locations.deactivateSite}
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="underline text-teal-deep"
                      onClick={() =>
                        void setActive("sites", site.id, locationLabel(site), true)
                      }
                    >
                      {t.locations.activateSite}
                    </button>
                  )}
                </div>
                <ul className="ml-3 space-y-3 border-l border-line pl-3">
                  {site.barns.map((barn) => (
                    <li key={barn.id} className="space-y-2">
                      <div className="flex flex-wrap gap-3 justify-between items-center">
                        <p>
                          {t.locations.barnLabel} {locationLabel(barn)}
                          {!barn.is_active ? (
                            <span className="text-ink-muted"> · {t.locations.inactive}</span>
                          ) : null}
                        </p>
                        {barn.is_active ? (
                          <button
                            type="button"
                            className="underline text-block"
                            onClick={() =>
                              void setActive("barns", barn.id, locationLabel(barn), false)
                            }
                          >
                            {t.locations.deactivate}
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="underline text-teal-deep"
                            onClick={() =>
                              void setActive("barns", barn.id, locationLabel(barn), true)
                            }
                          >
                            {t.locations.activate}
                          </button>
                        )}
                      </div>
                      {advanced ? (
                        <ul className="ml-3 space-y-2 border-l border-line pl-3">
                          {barn.pens.map((pen) => (
                            <li key={pen.id} className="space-y-2">
                              <div className="flex flex-wrap gap-3 justify-between items-center">
                                <p>
                                  {t.locations.penLabel} {pen.name}{" "}
                                  <span className="code text-xs text-ink-muted">{pen.code}</span>
                                  {!pen.is_active ? (
                                    <span className="text-ink-muted"> · {t.locations.inactive}</span>
                                  ) : null}
                                </p>
                                {pen.is_active ? (
                                  <button
                                    type="button"
                                    className="underline text-block"
                                    onClick={() =>
                                      void setActive("pens", pen.id, pen.code, false)
                                    }
                                  >
                                    {t.locations.deactivate}
                                  </button>
                                ) : (
                                  <button
                                    type="button"
                                    className="underline text-teal-deep"
                                    onClick={() =>
                                      void setActive("pens", pen.id, pen.code, true)
                                    }
                                  >
                                    {t.locations.activate}
                                  </button>
                                )}
                              </div>
                              <ul className="ml-3 space-y-1 border-l border-line pl-3">
                                {pen.bins.map((bin) => (
                                  <li
                                    key={bin.id}
                                    className="flex flex-wrap gap-3 justify-between items-center"
                                  >
                                    <p>
                                      {t.locations.binLabel} {bin.name}{" "}
                                      <span className="code text-xs text-ink-muted">{bin.code}</span>
                                      {!bin.is_active ? (
                                        <span className="text-ink-muted">
                                          {" "}
                                          · {t.locations.inactive}
                                        </span>
                                      ) : null}
                                    </p>
                                    {bin.is_active ? (
                                      <button
                                        type="button"
                                        className="underline text-block"
                                        onClick={() =>
                                          void setActive("bins", bin.id, bin.code, false)
                                        }
                                      >
                                        {t.locations.deactivate}
                                      </button>
                                    ) : (
                                      <button
                                        type="button"
                                        className="underline text-teal-deep"
                                        onClick={() =>
                                          void setActive("bins", bin.id, bin.code, true)
                                        }
                                      >
                                        {t.locations.activate}
                                      </button>
                                    )}
                                  </li>
                                ))}
                              </ul>
                            </li>
                          ))}
                        </ul>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
