"use client";

import { FormEvent, useEffect, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useSelectedBin } from "@/components/AppProviders";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { hasTenantAdmin } from "@/lib/acl";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { stageLabel, type ProductionStage } from "@/lib/productionStage";

type FormFeedback = { tone: "ok" | "exists"; text: string };

export default function AdminProductionStagesPage() {
  const { auth } = useSelectedBin();
  const t = useMessages();
  const a = t.admin;
  const { locale } = useLocale();
  const [stages, setStages] = useState<ProductionStage[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [feedback, setFeedback] = useState<FormFeedback | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [editNameEs, setEditNameEs] = useState("");

  async function reload() {
    const data = await apiFetch<{ items: ProductionStage[] }>("admin/production-stages");
    setStages(data.items ?? []);
  }

  useEffect(() => {
    if (!hasTenantAdmin(auth)) return;
    void reload().catch((err) => setError(formatApiError(err)));
  }, [auth]);

  if (!hasTenantAdmin(auth)) {
    return (
      <div className="max-w-xl">
        <ErrorPanel title={a.accessDeniedTitle} guidance={a.accessDeniedGuidance} />
      </div>
    );
  }

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setFeedback(null);
    const form = event.currentTarget;
    const data = new FormData(form);
    const nameEs = String(data.get("name_es") || "").trim();
    try {
      await apiFetch("admin/production-stages", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          code: String(data.get("code") || ""),
          name: String(data.get("name") || ""),
          name_es: nameEs || null,
          applies_to_all: data.get("applies_to_all") === "on",
        },
      });
      form.reset();
      setFeedback({ tone: "ok", text: a.productionStageCreated });
      await reload();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "DUPLICATE_PRODUCTION_STAGE") {
        setFeedback({ tone: "exists", text: a.productionStageExists });
        return;
      }
      setError(formatApiError(err));
    }
  }

  async function patch(
    stage: ProductionStage,
    body: Record<string, unknown>,
    message: string,
  ): Promise<boolean> {
    setError(null);
    setFeedback(null);
    try {
      await apiFetch(`admin/production-stages/${stage.id}`, {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body,
      });
      setFeedback({ tone: "ok", text: message });
      await reload();
      return true;
    } catch (err) {
      setError(formatApiError(err));
      return false;
    }
  }

  function startEdit(stage: ProductionStage) {
    setEditingId(stage.id);
    setEditName(stage.name);
    setEditNameEs(stage.name_es ?? "");
    setFeedback(null);
    setError(null);
  }

  async function saveLabels(stage: ProductionStage) {
    const ok = await patch(
      stage,
      { name: editName.trim(), name_es: editNameEs.trim() || null },
      a.productionStageUpdated,
    );
    if (ok) setEditingId(null);
  }

  return (
    <div className="space-y-8 w-full min-w-0">
      <header>
        <ModuleTitle title={a.productionStagesTitle} helpSlug="admin" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{a.productionStagesSubtitle}</p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {feedback ? (
        <p className={feedback.tone === "ok" ? "vp-success text-sm font-medium" : "text-sm text-block"}>
          {feedback.text}
        </p>
      ) : null}
      <form onSubmit={(event) => void onCreate(event)} className="grid sm:grid-cols-2 gap-4 vp-panel">
        <FormField label={a.productionStageCode} description={a.productionStageCodeHelp}>
          <input name="code" required maxLength={32} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={a.productionStageName} description={a.productionStageNameHelp}>
          <input name="name" required maxLength={128} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={a.productionStageNameEs} description={a.productionStageNameEsHelp}>
          <input name="name_es" maxLength={128} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={a.productionStageAppliesToAll} description={a.productionStageAppliesToAllHelp}>
          <label className="flex items-center gap-2 text-sm border border-line px-2.5 py-2">
            <input name="applies_to_all" type="checkbox" />
            {a.productionStageAppliesToAll}
          </label>
        </FormField>
        <button type="submit" className="vp-btn-primary px-3 py-2 sm:col-span-2 w-fit">
          {a.productionStageCreate}
        </button>
      </form>
      <section className="space-y-3">
        <h2 className="font-medium">{a.productionStagesHeading}</h2>
        {stages.length === 0 ? <p className="text-sm text-ink-muted">{a.productionStagesEmpty}</p> : null}
        <ul className="space-y-2">
          {stages.map((stage) => (
            <li key={stage.id} className="vp-panel space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-medium">{stageLabel(stage, locale)}</p>
                  <p className="text-xs text-ink-muted">
                    <span className="code">{stage.code}</span>
                    {stage.applies_to_all ? ` · ${a.productionStageAppliesToAll}` : ""}
                    {stage.is_active ? "" : ` · ${a.productionStageInactive}`}
                  </p>
                  <p className="text-xs text-ink-muted mt-1">{a.productionStageCodeImmutableHelp}</p>
                </div>
                <div className="flex flex-wrap gap-3">
                  <button
                    type="button"
                    className="text-sm underline"
                    onClick={() => startEdit(stage)}
                  >
                    {a.productionStageEditLabels}
                  </button>
                  <button
                    type="button"
                    className="text-sm underline"
                    onClick={() =>
                      void patch(
                        stage,
                        { is_active: !stage.is_active },
                        a.productionStageUpdated,
                      )
                    }
                  >
                    {stage.is_active ? a.productionStageDeactivate : a.productionStageActivate}
                  </button>
                </div>
              </div>
              {editingId === stage.id ? (
                <div className="grid sm:grid-cols-2 gap-3 border-t border-line pt-3">
                  <FormField label={a.productionStageName} description={a.productionStageNameHelp}>
                    <input
                      value={editName}
                      onChange={(event) => setEditName(event.target.value)}
                      className="w-full border border-line px-2.5 py-2"
                    />
                  </FormField>
                  <FormField label={a.productionStageNameEs} description={a.productionStageNameEsHelp}>
                    <input
                      value={editNameEs}
                      onChange={(event) => setEditNameEs(event.target.value)}
                      className="w-full border border-line px-2.5 py-2"
                    />
                  </FormField>
                  <button
                    type="button"
                    className="vp-btn-primary px-3 py-2 w-fit"
                    onClick={() => void saveLabels(stage)}
                  >
                    {a.productionStageSaveLabels}
                  </button>
                </div>
              ) : null}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
