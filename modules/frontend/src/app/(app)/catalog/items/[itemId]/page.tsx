"use client";

import Link from "next/link";
import { useMemo } from "react";
import { useParams } from "next/navigation";
import { createQueryKeys } from "@papita/web-core";
import { useQuery } from "@tanstack/react-query";

import { useSelectedBin } from "@/components/AppProviders";
import { AuditStamp } from "@/components/AuditStamp";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { itemSecondaryBits } from "@/lib/itemLabel";
import type { InventoryItem } from "@/lib/types";

export default function CatalogItemDetailPage() {
  const t = useMessages();
  const c = t.common;
  const cat = t.catalog;
  const tt = t.tracking;
  const params = useParams<{ itemId: string }>();
  const itemId = params.itemId;
  const { auth } = useSelectedBin();
  const keys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );

  const itemQuery = useQuery({
    queryKey: keys.resource("items").detail(itemId ?? ""),
    queryFn: () => apiFetch<InventoryItem>(`items/${itemId}`),
    enabled: Boolean(itemId),
  });
  const item = itemQuery.data ?? null;
  const error = itemQuery.error ? formatApiError(itemQuery.error) : null;

  return (
    <div className="space-y-6 w-full min-w-0">
      <header className="space-y-2">
        <p className="text-sm">
          <Link href="/catalog" className="underline text-teal">
            {cat.title}
          </Link>
          <span className="text-ink-muted"> / </span>
          <span className="text-ink-muted">{cat.itemDetailBreadcrumb}</span>
        </p>
        <ModuleTitle
          title={item ? item.name : cat.itemDetailTitle}
          helpSlug="catalog"
          helpAnchor="item-detail"
          helpName={cat.title}
        />
        {item ? (
          <p className="text-ink-muted code text-sm">{item.code}</p>
        ) : (
          <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">
            {cat.itemDetailSubtitle}
          </p>
        )}
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      {!error && !item ? (
        <p className="text-sm text-ink-muted">{c.loading}</p>
      ) : null}

      {item ? (
        <div className="vp-panel space-y-4">
          <dl className="grid sm:grid-cols-2 gap-x-6 gap-y-3 text-sm">
            <div>
              <dt className="text-ink-muted text-xs">{c.code}</dt>
              <dd className="code">{item.code}</dd>
            </div>
            <div>
              <dt className="text-ink-muted text-xs">{cat.classColumn}</dt>
              <dd>{item.item_class}</dd>
            </div>
            <div>
              <dt className="text-ink-muted text-xs">{cat.baseUomPlaceholder}</dt>
              <dd>{item.base_uom}</dd>
            </div>
            <div>
              <dt className="text-ink-muted text-xs">{c.status}</dt>
              <dd>{item.is_active ? c.active : c.inactive}</dd>
            </div>
            <div className="sm:col-span-2">
              <AuditStamp
                author={item.author_display_name || item.author_email}
                createdAt={item.created_at}
              />
            </div>
            {item.presentation ? (
              <div>
                <dt className="text-ink-muted text-xs">{cat.presentation}</dt>
                <dd>{item.presentation}</dd>
              </div>
            ) : null}
            {item.sack_weight != null && item.sack_weight !== "" ? (
              <div>
                <dt className="text-ink-muted text-xs">{cat.sackWeight}</dt>
                <dd>
                  {item.sack_weight} {item.base_uom}
                </dd>
              </div>
            ) : null}
            {item.bulk_density != null && item.bulk_density !== "" ? (
              <div>
                <dt className="text-ink-muted text-xs">{cat.bulkDensity}</dt>
                <dd>{item.bulk_density} kg/L</dd>
              </div>
            ) : null}
            {item.stage_applicability ? (
              <div>
                <dt className="text-ink-muted text-xs">{cat.stageApplicability}</dt>
                <dd>{item.stage_applicability}</dd>
              </div>
            ) : null}
            {item.supplier_sku ? (
              <div>
                <dt className="text-ink-muted text-xs">{cat.supplierSku}</dt>
                <dd className="code">{item.supplier_sku}</dd>
              </div>
            ) : null}
            {item.unit_price != null && item.unit_price !== "" ? (
              <div>
                <dt className="text-ink-muted text-xs">{cat.unitPrice}</dt>
                <dd>
                  {item.unit_price} {item.currency ?? ""}
                </dd>
              </div>
            ) : null}
            {item.medical?.active_ingredient ? (
              <div>
                <dt className="text-ink-muted text-xs">{cat.activeIngredient}</dt>
                <dd>{item.medical.active_ingredient}</dd>
              </div>
            ) : null}
            {item.medical?.requires_vfd != null ? (
              <div>
                <dt className="text-ink-muted text-xs">{cat.requiresVfd}</dt>
                <dd>{item.medical.requires_vfd ? c.yes : c.no}</dd>
              </div>
            ) : null}
            {item.medical?.withdrawal_days != null ? (
              <div>
                <dt className="text-ink-muted text-xs">{cat.withdrawalDays}</dt>
                <dd>{item.medical.withdrawal_days}</dd>
              </div>
            ) : null}
            {item.medical?.storage_condition ? (
              <div>
                <dt className="text-ink-muted text-xs">{cat.storageCondition}</dt>
                <dd>{item.medical.storage_condition}</dd>
              </div>
            ) : null}
          </dl>

          <p className="text-xs text-ink-muted">{itemSecondaryBits(item).join(" · ")}</p>

          <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm border-t border-line pt-3">
            <Link
              href={`/insights/balance?item_id=${encodeURIComponent(item.id)}`}
              className="underline text-teal"
            >
              {tt.viewItem}
            </Link>
            <Link href="/catalog" className="underline text-teal">
              {cat.backToCatalog}
            </Link>
            <Link href="/" className="underline text-teal">
              {tt.title}
            </Link>
          </div>
        </div>
      ) : null}
    </div>
  );
}
