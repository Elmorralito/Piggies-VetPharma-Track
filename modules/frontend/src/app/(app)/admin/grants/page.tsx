"use client";

import { FormEvent, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";

export default function GrantsPage() {
  const { sites, auth } = useSelectedBin();
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function assign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("authorization/site-role-grants", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          user_id: String(form.get("user_id")),
          role_code: String(form.get("role_code")),
          site_id: String(form.get("site_id")),
        },
      });
      setMessage("Site role grant assigned. Authorization always reloads live grants — not JWT claims.");
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-6 max-w-xl">
      <header>
        <h2 className="text-3xl font-semibold">Role grants</h2>
        <p className="text-ink-muted mt-1">
          Assign <span className="code text-xs">approver</span>,{" "}
          <span className="code text-xs">inventory_manager</span>, or{" "}
          <span className="code text-xs">veterinarian</span> at a site. Display role codes are not authoritative.
        </p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="text-sm text-teal-deep">{message}</p> : null}

      <div className="border border-line bg-surface p-4 text-sm">
        <p className="font-medium mb-2">Your live grants</p>
        <ul className="space-y-1">
          {auth.site_role_grants.map((g) => (
            <li key={`${g.site_id}-${g.role_code}`} className="code text-xs">
              {g.role_code} @ {g.site_id}
            </li>
          ))}
        </ul>
      </div>

      <form onSubmit={assign} className="space-y-3 border border-line bg-surface p-4">
        <input name="user_id" required placeholder="User id" className="w-full border border-line px-2 py-2 code text-xs" />
        <select name="role_code" required className="w-full border border-line px-2 py-2">
          <option value="inventory_manager">inventory_manager</option>
          <option value="approver">approver</option>
          <option value="veterinarian">veterinarian</option>
        </select>
        <select name="site_id" required className="w-full border border-line px-2 py-2">
          <option value="">Site</option>
          {sites.map((s) => (
            <option key={s.id} value={s.id}>{s.code} — {s.name}</option>
          ))}
        </select>
        <button type="submit" className="bg-teal text-surface-raised px-4 py-2">Assign grant</button>
      </form>
    </div>
  );
}
