"use client";

import { FormEvent, useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import type { InventoryItem } from "@/lib/types";

type AnimalGroup = { id: string; code: string; name: string; site_id: string };
type Vfd = {
  id: string;
  authorization_code: string;
  version: number;
  item_id: string;
  animal_group_id: string;
  revoked_at?: string | null;
};

export default function CompliancePage() {
  const { sites } = useSelectedBin();
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [groups, setGroups] = useState<AnimalGroup[]>([]);
  const [vfds, setVfds] = useState<Vfd[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<string | null>(null);
  const [clearance, setClearance] = useState<string | null>(null);

  async function reload() {
    try {
      const siteId = sites[0]?.id;
      const [i, g, v] = await Promise.all([
        apiFetch<{ items: InventoryItem[] }>("items", { searchParams: { limit: "200" } }),
        siteId
          ? apiFetch<{ items: AnimalGroup[] }>("compliance/animal-groups", {
              searchParams: { site_id: siteId, limit: "100" },
            })
          : Promise.resolve({ items: [] as AnimalGroup[] }),
        siteId
          ? apiFetch<{ items: Vfd[] }>("compliance/vfds", {
              searchParams: { site_id: siteId, limit: "100" },
            })
          : Promise.resolve({ items: [] as Vfd[] }),
      ]);
      setItems(i.items ?? []);
      setGroups(g.items ?? []);
      setVfds(v.items ?? []);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  useEffect(() => {
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- reload when site spine changes
  }, [sites]);

  async function createGroup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("compliance/animal-groups", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          site_id: String(form.get("site_id")),
          code: String(form.get("code")),
          name: String(form.get("name")),
        },
      });
      setMessage("Animal group created.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function issueVfd(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("compliance/vfds", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          authorization_code: String(form.get("authorization_code")),
          item_id: String(form.get("item_id")),
          animal_group_id: String(form.get("animal_group_id")),
          dose_limit: String(form.get("dose_limit")),
          dose_uom: String(form.get("dose_uom")),
          valid_from: new Date(String(form.get("valid_from"))).toISOString(),
          valid_to: new Date(String(form.get("valid_to"))).toISOString(),
        },
      });
      setMessage("VFD issued (immutable version row).");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function revoke(id: string) {
    try {
      await apiFetch(`compliance/vfds/${id}/revoke`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { revoked_at: new Date().toISOString() },
      });
      setMessage("VFD revoked (validity window unchanged).");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function loadEvidence(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const data = await apiFetch<unknown>(`compliance/vfds/${String(form.get("vfd_id"))}/evidence`);
      setEvidence(JSON.stringify(data, null, 2));
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function loadClearance(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const data = await apiFetch<unknown>(
        `compliance/animal-groups/${String(form.get("animal_group_id"))}/withdrawal-clearance`,
        { searchParams: { item_id: String(form.get("item_id")) } },
      );
      setClearance(JSON.stringify(data, null, 2));
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-8 max-w-4xl">
      <header>
        <h2 className="text-3xl font-semibold">Compliance</h2>
        <p className="text-ink-muted mt-1">
          Veterinarians issue and revoke VFDs. Consumption must pass an explicit VFD gate — never auto-pick.
        </p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="text-sm text-teal-deep">{message}</p> : null}

      <form onSubmit={createGroup} className="grid sm:grid-cols-4 gap-3 border border-line bg-surface p-4">
        <p className="sm:col-span-4 font-medium">Animal group</p>
        <select name="site_id" required className="border border-line px-2 py-2">
          <option value="">Site</option>
          {sites.map((s) => (
            <option key={s.id} value={s.id}>{s.code}</option>
          ))}
        </select>
        <input name="code" required placeholder="Code" className="border border-line px-2 py-2" />
        <input name="name" required placeholder="Name" className="border border-line px-2 py-2" />
        <button type="submit" className="bg-teal text-surface-raised">Create</button>
      </form>

      <form onSubmit={issueVfd} className="grid sm:grid-cols-2 gap-3 border border-line bg-surface p-4">
        <p className="sm:col-span-2 font-medium">Issue VFD</p>
        <input name="authorization_code" required placeholder="Authorization code" className="border border-line px-2 py-2 code" />
        <select name="item_id" required className="border border-line px-2 py-2">
          <option value="">Medical item</option>
          {items.filter((i) => i.item_class === "medical_product").map((i) => (
            <option key={i.id} value={i.id}>{i.code}</option>
          ))}
        </select>
        <select name="animal_group_id" required className="border border-line px-2 py-2">
          <option value="">Animal group</option>
          {groups.map((g) => (
            <option key={g.id} value={g.id}>{g.code} — {g.name}</option>
          ))}
        </select>
        <input name="dose_limit" required placeholder="Dose limit" className="border border-line px-2 py-2" />
        <input name="dose_uom" required placeholder="Dose UoM" className="border border-line px-2 py-2" />
        <input name="valid_from" required type="datetime-local" className="border border-line px-2 py-2" />
        <input name="valid_to" required type="datetime-local" className="border border-line px-2 py-2" />
        <button type="submit" className="sm:col-span-2 bg-teal text-surface-raised py-2">Issue VFD</button>
      </form>

      <ul className="border border-line bg-surface-raised divide-y divide-line">
        {vfds.map((v) => (
          <li key={v.id} className="px-4 py-3 flex justify-between text-sm gap-3">
            <span className="code text-xs">
              {v.authorization_code} v{v.version}
              {v.revoked_at ? " · revoked" : ""}
            </span>
            {!v.revoked_at ? (
              <button type="button" className="underline text-block" onClick={() => void revoke(v.id)}>
                Revoke
              </button>
            ) : null}
          </li>
        ))}
      </ul>

      <div className="grid lg:grid-cols-2 gap-4">
        <form onSubmit={loadEvidence} className="border border-line bg-surface p-4 space-y-3">
          <p className="font-medium">VFD evidence</p>
          <input name="vfd_id" required placeholder="VFD id" className="w-full border border-line px-2 py-2 code text-xs" />
          <button type="submit" className="bg-teal text-surface-raised px-3 py-2">Load</button>
          {evidence ? <pre className="text-xs overflow-auto max-h-48">{evidence}</pre> : null}
        </form>
        <form onSubmit={loadClearance} className="border border-line bg-surface p-4 space-y-3">
          <p className="font-medium">Withdrawal clearance</p>
          <select name="animal_group_id" required className="w-full border border-line px-2 py-2">
            <option value="">Animal group</option>
            {groups.map((g) => (
              <option key={g.id} value={g.id}>{g.code}</option>
            ))}
          </select>
          <select name="item_id" required className="w-full border border-line px-2 py-2">
            <option value="">Item</option>
            {items.map((i) => (
              <option key={i.id} value={i.id}>{i.code}</option>
            ))}
          </select>
          <button type="submit" className="bg-teal text-surface-raised px-3 py-2">Compute</button>
          {clearance ? <pre className="text-xs overflow-auto max-h-48">{clearance}</pre> : null}
        </form>
      </div>
    </div>
  );
}
