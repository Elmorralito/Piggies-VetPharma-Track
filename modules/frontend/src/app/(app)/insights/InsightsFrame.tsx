"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useEffect, useState, type ReactNode } from "react";

import { ModuleTitle } from "@/components/ModuleTitle";
import { useSelectedBin } from "@/components/AppProviders";
import { useMessages } from "@/i18n/LocaleProvider";

const VIEWS_KEY = "vp.insights.savedViews";

type SavedView = { name: string; href: string };

const CLASSES = [
  ["supply", "itemClassSupply"],
  ["feed_ingredient", "itemClassFeedIngredient"],
  ["supervised_supply", "itemClassSupervisedSupply"],
  ["medical_product", "itemClassMedicalProduct"],
] as const;

function readViews(): SavedView[] {
  try {
    const raw = localStorage.getItem(VIEWS_KEY);
    const parsed = raw ? (JSON.parse(raw) as SavedView[]) : [];
    return Array.isArray(parsed) ? parsed.filter((row) => row.name && row.href.startsWith("/insights")) : [];
  } catch {
    return [];
  }
}

export function InsightsFrame({ children }: { children: ReactNode }) {
  const t = useMessages();
  const copy = t.insights;
  const cat = t.catalog;
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { sites } = useSelectedBin();
  const balance = pathname === "/insights/balance";
  const [views, setViews] = useState<SavedView[]>([]);
  const [name, setName] = useState("");

  useEffect(() => {
    setViews(readViews());
  }, [pathname, searchParams]);

  const links = [
    ["/insights", copy.overview],
    ["/insights/purchasing", copy.purchasing],
    ["/insights/stock", copy.stock],
    ["/insights/waste", copy.waste],
    ["/insights/expiry", copy.expiry],
    ["/insights/balance", copy.balance],
  ] as const;

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const next = new URLSearchParams();
    for (const key of ["site_id", "item_class", "group_by", "from", "to"]) {
      const value = String(data.get(key) ?? "");
      if (value) next.set(key, value);
    }
    const qs = next.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname);
  }

  function saveView(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    const href = `${pathname}${searchParams.toString() ? `?${searchParams}` : ""}`;
    const next = [...readViews().filter((row) => row.name !== trimmed), { name: trimmed, href }];
    localStorage.setItem(VIEWS_KEY, JSON.stringify(next));
    setViews(next);
    setName("");
  }

  return (
    <div className="space-y-5">
      <header className="vp-page-header max-w-3xl space-y-1.5">
        <ModuleTitle
          title={copy.title}
          helpSlug="insights"
          headingClassName="text-3xl font-semibold text-ink tracking-tight"
        />
        <p className="text-ink-muted leading-relaxed text-pretty text-sm sm:text-base">{copy.subtitle}</p>
      </header>

      <nav aria-label={copy.title} className="flex flex-wrap gap-2 text-sm">
        {links.map(([href, label]) => {
          const current = href === "/insights" ? pathname === "/insights" : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={searchParams.toString() ? `${href}?${searchParams}` : href}
              className={current ? "bg-teal text-white px-3 py-1.5" : "underline text-teal px-1 py-1.5"}
              aria-current={current ? "page" : undefined}
            >
              {label}
            </Link>
          );
        })}
      </nav>

      {balance ? null : (
        <form key={searchParams.toString()} onSubmit={apply} className="vp-panel grid gap-3 sm:grid-cols-2 lg:grid-cols-6" aria-label={copy.filters}>
          <label className="text-sm space-y-1">
            <span className="text-ink-muted">{copy.site}</span>
            <select name="site_id" defaultValue={searchParams.get("site_id") ?? ""} className="w-full border border-line bg-surface-raised px-2 py-1.5">
              <option value="">{copy.allSites}</option>
              {sites.map((site) => (
                <option key={site.id} value={site.id}>
                  {site.code}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm space-y-1">
            <span className="text-ink-muted">{copy.itemClass}</span>
            <select name="item_class" defaultValue={searchParams.get("item_class") ?? ""} className="w-full border border-line bg-surface-raised px-2 py-1.5">
              <option value="">{copy.allClasses}</option>
              {CLASSES.map(([value, key]) => (
                <option key={value} value={value}>
                  {cat[key]}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm space-y-1">
            <span className="text-ink-muted">{copy.groupBy}</span>
            <select name="group_by" defaultValue={searchParams.get("group_by") ?? ""} className="w-full border border-line bg-surface-raised px-2 py-1.5">
              <option value="">{copy.groupNone}</option>
              <option value="site">{copy.groupSite}</option>
              <option value="barn">{copy.groupBarn}</option>
              <option value="stage">{copy.groupStage}</option>
              <option value="item">{copy.groupItem}</option>
              <option value="supplier">{copy.groupSupplier}</option>
            </select>
          </label>
          <label className="text-sm space-y-1">
            <span className="text-ink-muted">{copy.from}</span>
            <input type="date" name="from" defaultValue={searchParams.get("from") ?? ""} className="w-full border border-line bg-surface-raised px-2 py-1.5" />
          </label>
          <label className="text-sm space-y-1">
            <span className="text-ink-muted">{copy.to}</span>
            <input type="date" name="to" defaultValue={searchParams.get("to") ?? ""} className="w-full border border-line bg-surface-raised px-2 py-1.5" />
          </label>
          <div className="flex items-end gap-3">
            <button type="submit" className="border border-ink bg-ink text-surface-raised px-3 py-1.5 text-sm">
              {copy.apply}
            </button>
            <button
              type="button"
              className="underline text-sm text-teal"
              onClick={() => router.replace(pathname)}
            >
              {copy.clear}
            </button>
          </div>
        </form>
      )}

      <form onSubmit={saveView} className="flex flex-wrap items-end gap-3 text-sm">
        <label className="space-y-1">
          <span className="text-ink-muted">{copy.savedViews}</span>
          <select
            className="block border border-line bg-surface-raised px-2 py-1.5 min-w-48"
            defaultValue=""
            onChange={(event) => {
              if (event.target.value) router.push(event.target.value);
            }}
          >
            <option value="">{views.length === 0 ? copy.noSavedViews : copy.savedViews}</option>
            {views.map((view) => (
              <option key={view.name} value={view.href}>
                {view.name}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="text-ink-muted">{copy.viewName}</span>
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="block border border-line bg-surface-raised px-2 py-1.5"
          />
        </label>
        <button type="submit" className="underline text-teal py-1.5">
          {copy.saveView}
        </button>
      </form>

      {children}
    </div>
  );
}
