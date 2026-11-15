/**
 * Shared catalog reference loads (suppliers / items / products).
 * Longer TTL than apiFetch GET cache so module hops reuse one round-trip;
 * cleared with clearApiGetCache (logout, tenant switch, mutations).
 */
import { apiFetch, onApiGetCacheClear } from "@/lib/api";
import type { InventoryItem } from "@/lib/types";

const REF_TTL_MS = 60_000;

export type ReferenceSupplier = {
  id: string;
  code: string;
  name: string;
  is_active?: boolean;
};

export type ReferenceProduct = {
  id: string;
  code: string;
  name: string;
  base_uom: string;
  item_class?: string;
  is_active?: boolean;
};

type CacheEntry<T> = { expiresAt: number; promise: Promise<T> };

let suppliersCache: CacheEntry<ReferenceSupplier[]> | null = null;
let itemsCache: CacheEntry<InventoryItem[]> | null = null;
let productsCache: CacheEntry<ReferenceProduct[]> | null = null;

function readCache<T>(entry: CacheEntry<T> | null): Promise<T> | null {
  if (!entry) return null;
  if (entry.expiresAt <= Date.now()) return null;
  return entry.promise;
}

function writeCache<T>(value: Promise<T>): CacheEntry<T> {
  return { expiresAt: Date.now() + REF_TTL_MS, promise: value };
}

/** Drop shared reference caches (identity change or after writes). */
export function clearReferenceDataCache(): void {
  suppliersCache = null;
  itemsCache = null;
  productsCache = null;
}

onApiGetCacheClear(clearReferenceDataCache);

export function getSuppliers(): Promise<ReferenceSupplier[]> {
  const hit = readCache(suppliersCache);
  if (hit) return hit;
  const promise = apiFetch<{ items: ReferenceSupplier[] }>("procurement/suppliers", {
    searchParams: { limit: "200" },
  }).then((body) => body.items ?? []);
  suppliersCache = writeCache(promise);
  promise.catch(() => {
    if (suppliersCache?.promise === promise) suppliersCache = null;
  });
  return promise;
}

export function getInventoryItems(): Promise<InventoryItem[]> {
  const hit = readCache(itemsCache);
  if (hit) return hit;
  const promise = apiFetch<{ items: InventoryItem[] }>("items", {
    searchParams: { limit: "200" },
  }).then((body) => body.items ?? []);
  itemsCache = writeCache(promise);
  promise.catch(() => {
    if (itemsCache?.promise === promise) itemsCache = null;
  });
  return promise;
}

export function getReferenceProducts(): Promise<ReferenceProduct[]> {
  const hit = readCache(productsCache);
  if (hit) return hit;
  const promise = apiFetch<{ items: ReferenceProduct[] }>("products", {
    searchParams: { limit: "200" },
  }).then((body) => body.items ?? []);
  productsCache = writeCache(promise);
  promise.catch(() => {
    if (productsCache?.promise === promise) productsCache = null;
  });
  return promise;
}
