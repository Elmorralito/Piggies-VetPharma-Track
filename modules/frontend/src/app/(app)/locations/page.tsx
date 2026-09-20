"use client";

import { FormEvent, useEffect, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import type { LocationTree, SiteNode } from "@/lib/types";

type DeactivateKind = "sites" | "barns" | "pens" | "bins";

export default function LocationsPage() {
  const [sites, setSites] = useState<SiteNode[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function reload() {
    const tree = await apiFetch<LocationTree>("locations/tree", {
      searchParams: { include_inactive: "true" },
    });
    setSites(tree.sites ?? []);
  }

  useEffect(() => {
    void reload().catch((err) => setError(formatApiError(err)));
  }, []);

  async function createSite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("locations/sites", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          code: String(form.get("code")),
          name: String(form.get("name")),
          timezone: String(form.get("timezone") || "UTC"),
        },
      });
      setMessage("Site created.");
      event.currentTarget.reset();
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function createChild(
    event: FormEvent<HTMLFormElement>,
    kind: "barns" | "pens" | "bins",
  ) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    const form = new FormData(event.currentTarget);
    const body: Record<string, string> = {
      code: String(form.get("code")),
      name: String(form.get("name")),
    };
    if (kind === "barns") body.site_id = String(form.get("parent_id"));
    if (kind === "pens") body.barn_id = String(form.get("parent_id"));
    if (kind === "bins") body.pen_id = String(form.get("parent_id"));
    try {
      await apiFetch(`locations/${kind}`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body,
      });
      setMessage(`${kind.slice(0, -1)} created.`);
      event.currentTarget.reset();
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function deactivate(kind: DeactivateKind, id: string, label: string) {
    setError(null);
    setMessage(null);
    try {
      await apiFetch(`locations/${kind}/${id}/deactivate`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {},
      });
      setMessage(`${label} deactivated.`);
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-8 max-w-4xl">
      <header>
        <h2 className="text-3xl font-semibold">Locations</h2>
        <p className="text-ink-muted mt-1">
          Build the site → barn → pen → bin hierarchy. Soft-deactivate retires a node without hard delete.
        </p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="text-sm text-teal-deep">{message}</p> : null}

      <form onSubmit={createSite} className="grid sm:grid-cols-4 gap-3 border border-line bg-surface p-4">
        <p className="sm:col-span-4 font-medium">Create site</p>
        <input name="code" required placeholder="Code" className="border border-line px-2 py-2" />
        <input name="name" required placeholder="Name" className="border border-line px-2 py-2" />
        <input name="timezone" placeholder="UTC" className="border border-line px-2 py-2" />
        <button type="submit" className="bg-teal text-surface-raised px-3 py-2">
          Create site
        </button>
      </form>

      {(
        [
          ["barns", "site", "Create barn"],
          ["pens", "barn", "Create pen"],
          ["bins", "pen", "Create bin"],
        ] as const
      ).map(([kind, parent, label]) => (
        <form
          key={kind}
          onSubmit={(e) => void createChild(e, kind)}
          className="grid sm:grid-cols-4 gap-3 border border-line bg-surface p-4"
        >
          <p className="sm:col-span-4 font-medium">{label}</p>
          <input
            name="parent_id"
            required
            placeholder={`${parent} id`}
            className="border border-line px-2 py-2 code text-xs"
          />
          <input name="code" required placeholder="Code" className="border border-line px-2 py-2" />
          <input name="name" required placeholder="Name" className="border border-line px-2 py-2" />
          <button type="submit" className="bg-teal text-surface-raised px-3 py-2">
            {label}
          </button>
        </form>
      ))}

      <div className="border border-line bg-surface-raised p-4 space-y-4">
        <p className="font-medium">Current tree</p>
        {sites.length === 0 ? (
          <p className="text-sm text-ink-muted">No sites yet. Create the first site above.</p>
        ) : (
          <ul className="space-y-4 text-sm">
            {sites.map((site) => (
              <li key={site.id} className="space-y-2">
                <div className="flex flex-wrap gap-3 justify-between items-center">
                  <p className="font-medium">
                    {site.name}{" "}
                    <span className="code text-xs text-ink-muted">{site.code}</span>
                    {!site.is_active ? (
                      <span className="text-ink-muted"> · inactive</span>
                    ) : null}
                  </p>
                  {site.is_active ? (
                    <button
                      type="button"
                      className="underline text-block"
                      onClick={() => void deactivate("sites", site.id, `Site ${site.code}`)}
                    >
                      Deactivate site
                    </button>
                  ) : null}
                </div>
                <ul className="ml-3 space-y-3 border-l border-line pl-3">
                  {site.barns.map((barn) => (
                    <li key={barn.id} className="space-y-2">
                      <div className="flex flex-wrap gap-3 justify-between items-center">
                        <p>
                          Barn {barn.name}{" "}
                          <span className="code text-xs text-ink-muted">{barn.code}</span>
                          {!barn.is_active ? (
                            <span className="text-ink-muted"> · inactive</span>
                          ) : null}
                        </p>
                        {barn.is_active ? (
                          <button
                            type="button"
                            className="underline text-block"
                            onClick={() => void deactivate("barns", barn.id, `Barn ${barn.code}`)}
                          >
                            Deactivate
                          </button>
                        ) : null}
                      </div>
                      <ul className="ml-3 space-y-2 border-l border-line pl-3">
                        {barn.pens.map((pen) => (
                          <li key={pen.id} className="space-y-2">
                            <div className="flex flex-wrap gap-3 justify-between items-center">
                              <p>
                                Pen {pen.name}{" "}
                                <span className="code text-xs text-ink-muted">{pen.code}</span>
                                {!pen.is_active ? (
                                  <span className="text-ink-muted"> · inactive</span>
                                ) : null}
                              </p>
                              {pen.is_active ? (
                                <button
                                  type="button"
                                  className="underline text-block"
                                  onClick={() => void deactivate("pens", pen.id, `Pen ${pen.code}`)}
                                >
                                  Deactivate
                                </button>
                              ) : null}
                            </div>
                            <ul className="ml-3 space-y-1 border-l border-line pl-3">
                              {pen.bins.map((bin) => (
                                <li
                                  key={bin.id}
                                  className="flex flex-wrap gap-3 justify-between items-center"
                                >
                                  <p>
                                    Bin {bin.name}{" "}
                                    <span className="code text-xs text-ink-muted">{bin.code}</span>
                                    {!bin.is_active ? (
                                      <span className="text-ink-muted"> · inactive</span>
                                    ) : null}
                                  </p>
                                  {bin.is_active ? (
                                    <button
                                      type="button"
                                      className="underline text-block"
                                      onClick={() =>
                                        void deactivate("bins", bin.id, `Bin ${bin.code}`)
                                      }
                                    >
                                      Deactivate
                                    </button>
                                  ) : null}
                                </li>
                              ))}
                            </ul>
                          </li>
                        ))}
                      </ul>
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
