"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import type { InventoryItem } from "@/lib/types";

type Supplier = { id: string; code: string; name: string; is_active: boolean };

type ReferenceProduct = {
  id: string;
  code: string;
  name: string;
  item_class: string;
  base_uom: string;
  is_active: boolean;
  presentation?: string | null;
  stage_applicability?: string | null;
};

export default function CatalogPage() {
  const t = useMessages();
  const c = t.common;
  const cat = t.catalog;
  const [products, setProducts] = useState<ReferenceProduct[]>([]);
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [units, setUnits] = useState<{ code: string; name: string; type_code: string }[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [itemClass, setItemClass] = useState("supply");

  const supplierById = useMemo(() => {
    const map: Record<string, Supplier> = {};
    for (const s of suppliers) map[s.id] = s;
    return map;
  }, [suppliers]);

  const productById = useMemo(() => {
    const map: Record<string, ReferenceProduct> = {};
    for (const p of products) map[p.id] = p;
    return map;
  }, [products]);

  async function reloadProducts() {
    const data = await apiFetch<{ items: ReferenceProduct[] }>("products", {
      searchParams: { limit: "200" },
    });
    setProducts(data.items ?? []);
  }

  async function reloadItems() {
    const data = await apiFetch<{ items: InventoryItem[] }>("items", {
      searchParams: { limit: "200" },
    });
    setItems(data.items ?? []);
  }

  async function reloadSuppliers() {
    const data = await apiFetch<{ items: Supplier[] }>("procurement/suppliers", {
      searchParams: { limit: "200" },
    });
    setSuppliers((data.items ?? []).filter((s) => s.is_active));
  }

  useEffect(() => {
    void reloadProducts().catch((err) => setError(formatApiError(err)));
    void reloadItems().catch((err) => setError(formatApiError(err)));
    void reloadSuppliers().catch(() => setSuppliers([]));
    void apiFetch<{ items: { code: string; name: string; type_code: string }[] }>("uom/units")
      .then((data) => setUnits(data.items ?? []))
      .catch(() => setUnits([]));
  }, []);

  async function onCreateSupplier(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    try {
      await apiFetch("procurement/suppliers", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { code: String(form.get("code")), name: String(form.get("name")) },
      });
      formEl.reset();
      setMessage(cat.supplierCreated);
      await reloadSuppliers();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function onCreateProduct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const body: Record<string, unknown> = {
      code: String(form.get("code")),
      name: String(form.get("name")),
      item_class: itemClass,
      base_uom: String(form.get("base_uom")),
    };
    const presentation = String(form.get("presentation") || "").trim();
    if (presentation) body.presentation = presentation;
    const stage = String(form.get("stage_applicability") || "").trim();
    if (stage) body.stage_applicability = stage;
    if (itemClass === "medical_product") {
      const activeIngredient = String(form.get("active_ingredient") || "").trim();
      body.medical = {
        requires_vfd: form.get("requires_vfd") === "on",
        withdrawal_days: Number(form.get("withdrawal_days") || 0),
        storage_condition: String(form.get("storage_condition") || "ambient"),
        controlled_schedule: String(form.get("controlled_schedule") || "") || null,
        ...(activeIngredient ? { active_ingredient: activeIngredient } : {}),
      };
    }
    try {
      await apiFetch("products", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body,
      });
      formEl.reset();
      setItemClass("supply");
      setMessage(cat.productCreated);
      await reloadProducts();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function onCreateItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const body: Record<string, unknown> = {
      reference_product_id: String(form.get("reference_product_id")),
    };
    const code = String(form.get("code") || "").trim();
    if (code) body.code = code;
    const name = String(form.get("name") || "").trim();
    if (name) body.name = name;
    const supplierSku = String(form.get("supplier_sku") || "").trim();
    if (supplierSku) body.supplier_sku = supplierSku;
    const supplierId = String(form.get("supplier_id") || "").trim();
    if (supplierId) body.supplier_id = supplierId;
    try {
      await apiFetch("items", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body,
      });
      formEl.reset();
      setMessage(cat.itemCreated);
      await reloadItems();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function deactivate(itemId: string) {
    setError(null);
    try {
      await apiFetch(`items/${itemId}/deactivate`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {},
      });
      await reloadItems();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={cat.title} helpSlug="catalog" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{cat.subtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="text-sm text-teal">{message}</p> : null}

      <form onSubmit={onCreateSupplier} className="space-y-4 vp-panel">
        <p className="font-medium">{cat.registerSupplier}</p>
        <p className="text-sm text-ink-muted">{cat.registerSupplierHelp}</p>
        <div className="grid sm:grid-cols-2 gap-4">
          <FormField label={c.code} description={c.codeHelp}>
            <input name="code" placeholder={cat.supplierCodePlaceholder} className="w-full border border-line px-2.5 py-2" />
          </FormField>
          <FormField label={c.name} description={c.nameHelp}>
            <input name="name" required placeholder={cat.supplierNamePlaceholder} className="w-full border border-line px-2.5 py-2" />
          </FormField>
        </div>
        <button type="submit" className="bg-teal text-surface-raised px-4 py-2">
          {cat.registerSupplier}
        </button>
      </form>

      <form onSubmit={onCreateProduct} className="space-y-4 vp-panel">
        <p className="font-medium">{cat.createProduct}</p>
        <p className="text-sm text-ink-muted">{cat.createProductHelp}</p>
        <div className="grid sm:grid-cols-2 gap-4">
          <FormField label={c.code} description={c.codeHelp}>
            <input name="code" placeholder={c.codeOptional} className="w-full border border-line px-2.5 py-2" />
          </FormField>
          <FormField label={c.name} description={c.nameHelp}>
            <input name="name" required placeholder={c.name} className="w-full border border-line px-2.5 py-2" />
          </FormField>
          <FormField label={cat.classColumn} description={cat.itemClassHelp}>
            <select value={itemClass} onChange={(e) => setItemClass(e.target.value)} className="w-full border border-line px-2.5 py-2">
              <option value="supply">{cat.itemClassSupply}</option>
              <option value="feed_ingredient">{cat.itemClassFeedIngredient}</option>
              <option value="medical_product">{cat.itemClassMedicalProduct}</option>
            </select>
          </FormField>
          <FormField label={cat.baseUomPlaceholder} description={cat.baseUomHelp}>
            <select
              name="base_uom"
              required
              disabled={units.length === 0}
              className="w-full border border-line px-2.5 py-2 disabled:opacity-60"
            >
              <option value="">
                {units.length === 0 ? cat.baseUomEmptyOption : c.select}
              </option>
              {units.map((unit) => (
                <option key={unit.code} value={unit.code}>
                  {unit.code} ({unit.type_code}) — {unit.name}
                </option>
              ))}
            </select>
            {units.length === 0 ? (
              <p className="text-sm text-ink-muted">
                {cat.baseUomEmptyHint}{" "}
                <Link href="/admin/uom" className="text-teal underline underline-offset-2">
                  {cat.baseUomManageLink}
                </Link>
              </p>
            ) : null}
          </FormField>
          <FormField label={cat.presentation} description={cat.presentationHelp}>
            <input name="presentation" placeholder={cat.presentationPlaceholder} className="w-full border border-line px-2.5 py-2" />
          </FormField>
          <FormField label={cat.stageApplicability} description={cat.stageApplicabilityHelp}>
            <select name="stage_applicability" className="w-full border border-line px-2.5 py-2" defaultValue="">
              <option value="">{c.optional}</option>
              <option value="ambos">{cat.stageAmbos}</option>
              <option value="ceba">{cat.stageCeba}</option>
              <option value="cria">{cat.stageCria}</option>
            </select>
          </FormField>
        </div>
        {itemClass === "medical_product" ? (
          <div className="grid sm:grid-cols-2 gap-4 border-t border-line pt-4">
            <FormField label={cat.activeIngredient} description={cat.activeIngredientHelp}>
              <input name="active_ingredient" placeholder={cat.activeIngredient} className="w-full border border-line px-2.5 py-2" />
            </FormField>
            <FormField label={cat.requiresVfd} description={cat.requiresVfdHelp}>
              <label className="flex items-center gap-2 text-sm border border-line px-2 py-2">
                <input name="requires_vfd" type="checkbox" /> {cat.requiresVfd}
              </label>
            </FormField>
            <FormField label={cat.withdrawalDays} description={cat.withdrawalDaysHelp}>
              <input name="withdrawal_days" type="number" min={0} defaultValue={0} className="w-full border border-line px-2.5 py-2" />
            </FormField>
            <FormField label={cat.storageCondition} description={cat.storageConditionHelp}>
              <select name="storage_condition" className="w-full border border-line px-2.5 py-2" defaultValue="ambient">
                <option value="ambient">{cat.storageAmbient}</option>
                <option value="refrigerated">{cat.storageRefrigerated}</option>
                <option value="frozen">{cat.storageFrozen}</option>
              </select>
            </FormField>
            <FormField label={cat.controlledScheduleOptional} description={cat.controlledScheduleHelp}>
              <input name="controlled_schedule" placeholder={cat.controlledScheduleOptional} className="w-full border border-line px-2.5 py-2" />
            </FormField>
          </div>
        ) : null}
        <button
          type="submit"
          disabled={units.length === 0}
          className="bg-teal text-surface-raised px-4 py-2 disabled:opacity-60"
        >
          {cat.createProductButton}
        </button>
      </form>

      <form onSubmit={onCreateItem} className="space-y-4 vp-panel">
        <p className="font-medium">{cat.createItem}</p>
        <p className="text-sm text-ink-muted">{cat.createItemHelp}</p>
        <div className="grid sm:grid-cols-2 gap-4">
          <FormField label={cat.referenceProduct} description={cat.referenceProductHelp}>
            <select name="reference_product_id" required className="w-full border border-line px-2.5 py-2">
              <option value="">{c.select}</option>
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code} — {p.name}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label={cat.supplier} description={cat.supplierHelp}>
            <select name="supplier_id" className="w-full border border-line px-2.5 py-2" defaultValue="">
              <option value="">{cat.supplierOptional}</option>
              {suppliers.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} — {s.name}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label={cat.supplierSku} description={cat.supplierSkuHelp}>
            <input name="supplier_sku" placeholder={cat.supplierSku} className="w-full border border-line px-2.5 py-2" />
          </FormField>
          <FormField label={c.code} description={cat.itemCodeHelp}>
            <input name="code" placeholder={c.codeOptional} className="w-full border border-line px-2.5 py-2" />
          </FormField>
        </div>
        <button type="submit" className="bg-teal text-surface-raised px-4 py-2">
          {cat.createItemButton}
        </button>
      </form>

      <div className="space-y-2">
        <p className="font-medium">{cat.productsHeading}</p>
        <table className="w-full text-sm vp-list">
          <thead className="text-left text-ink-muted">
            <tr>
              <th className="px-3 py-2">{c.code}</th>
              <th className="px-3 py-2">{c.name}</th>
              <th className="px-3 py-2">{cat.classColumn}</th>
              <th className="px-3 py-2">{c.uom}</th>
            </tr>
          </thead>
          <tbody>
            {products.map((p) => (
              <tr key={p.id} className="border-t border-line">
                <td className="px-3 py-2 code text-xs">{p.code}</td>
                <td className="px-3 py-2">{p.name}</td>
                <td className="px-3 py-2">{p.item_class}</td>
                <td className="px-3 py-2">{p.base_uom}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="space-y-2">
        <p className="font-medium">{cat.itemsHeading}</p>
        <table className="w-full text-sm vp-list">
          <thead className="text-left text-ink-muted">
            <tr>
              <th className="px-3 py-2">{c.code}</th>
              <th className="px-3 py-2">{cat.referenceProduct}</th>
              <th className="px-3 py-2">{cat.supplier}</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {items.map((item) => {
              const product = item.reference_product_id ? productById[item.reference_product_id] : null;
              const supplier = item.supplier_id ? supplierById[item.supplier_id] : null;
              return (
                <tr key={item.id} className="border-t border-line">
                  <td className="px-3 py-2 code text-xs">{item.code}</td>
                  <td className="px-3 py-2">{product ? `${product.code}` : "—"}</td>
                  <td className="px-3 py-2">{supplier ? supplier.code : "—"}</td>
                  <td className="px-3 py-2 text-right space-x-3">
                    <Link href={`/catalog/items/${item.id}`} className="text-xs underline text-teal">
                      {cat.viewItem}
                    </Link>
                    {item.is_active ? (
                      <button type="button" onClick={() => void deactivate(item.id)} className="text-block text-xs underline">
                        {c.deactivate}
                      </button>
                    ) : (
                      <span className="text-xs text-ink-muted">{c.inactive}</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
