"use client";

import { FormEvent, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";

type CorrectionResult = {
  correction_transaction_id: string;
  original_transaction_id: string;
  quantity: string;
};

export default function LedgerCorrectionsPage() {
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [result, setResult] = useState<CorrectionResult | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setResult(null);
    const form = new FormData(event.currentTarget);
    try {
      const response = await apiFetch<CorrectionResult>("ledger/corrections", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          original_transaction_id: String(form.get("original_transaction_id")).trim(),
          occurred_at: new Date().toISOString(),
        },
      });
      setResult(response);
      event.currentTarget.reset();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <header>
        <h2 className="text-3xl font-semibold">Ledger corrections</h2>
        <p className="text-ink-muted mt-1">
          Insert a full reverse adjustment linked to an existing ledger row. The original
          fact stays immutable; stock is corrected via a new offsetting transaction.
        </p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      {result ? (
        <div className="border border-line bg-surface-raised px-4 py-3 text-sm space-y-1">
          <p className="font-medium text-teal-deep">Correction posted</p>
          <p className="code text-xs">
            original {result.original_transaction_id}
          </p>
          <p className="code text-xs">
            correction {result.correction_transaction_id} · qty {result.quantity}
          </p>
        </div>
      ) : null}

      <form onSubmit={submit} className="grid gap-3 border border-line bg-surface p-4">
        <p className="font-medium">Correct by original transaction id</p>
        <p className="text-sm text-ink-muted">
          Use a ledger transaction id from receive, consume, transfer, or count adjustment.
          Re-correcting the same original is rejected.
        </p>
        <input
          name="original_transaction_id"
          required
          placeholder="Original input_transaction id (UUID)"
          className="border border-line px-2 py-2 code text-xs"
        />
        <button type="submit" className="bg-teal text-surface-raised px-4 py-2 justify-self-start">
          Post linked correction
        </button>
      </form>
    </div>
  );
}
