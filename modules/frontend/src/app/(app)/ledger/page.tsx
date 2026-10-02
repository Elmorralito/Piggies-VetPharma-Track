"use client";

import { FormEvent, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";

type CorrectionResult = {
  correction_transaction_id: string;
  original_transaction_id: string;
  quantity: string;
};

export default function LedgerCorrectionsPage() {
  const t = useMessages();
  const lg = t.ledger;
  const { settings } = useSelectedBin();
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [result, setResult] = useState<CorrectionResult | null>(null);

  if (!settings.ledger_module_enabled) {
    return (
      <div className="max-w-xl">
        <ErrorPanel
          title={t.admin.moduleDisabledTitle}
          guidance={t.admin.ledgerModuleDisabled}
        />
      </div>
    );
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setResult(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    try {
      const response = await apiFetch<CorrectionResult>("ledger/corrections", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          original_transaction_id: String(form.get("original_transaction_id")).trim(),
                  },
      });
      setResult(response);
      formEl.reset();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <h2 className="text-3xl font-bold tracking-tight">{lg.title}</h2>
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{lg.subtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      {result ? (
        <div className="vp-list px-4 py-3 text-sm space-y-1">
          <p className="font-medium text-teal-deep">{lg.correctionPosted}</p>
          <p className="code text-xs">
            {lg.originalPrefix} {result.original_transaction_id}
          </p>
          <p className="code text-xs">
            {lg.correctionPrefix} {result.correction_transaction_id} · {lg.qtyPrefix}{" "}
            {result.quantity}
          </p>
        </div>
      ) : null}

      <form onSubmit={submit} className="grid gap-4 vp-panel">
        <p className="font-medium">{lg.formTitle}</p>
        <p className="text-sm text-ink-muted">{lg.formHint}</p>
        <FormField label={lg.originalTxPlaceholder} description={lg.originalTxHelp}>
          <input
            name="original_transaction_id"
            required
            placeholder={lg.originalTxPlaceholder}
            className="w-full border border-line px-2.5 py-2 code text-xs"
          />
        </FormField>
        <button type="submit" className="bg-teal text-surface-raised px-4 py-2 justify-self-start">
          {lg.postCorrection}
        </button>
      </form>
    </div>
  );
}
