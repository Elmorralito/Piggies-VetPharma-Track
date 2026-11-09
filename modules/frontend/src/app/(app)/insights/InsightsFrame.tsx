"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useEffect, useRef, useState, type ReactNode } from "react";

import { ModuleTitle } from "@/components/ModuleTitle";
import { useSelectedBin } from "@/components/AppProviders";
import { useMessages } from "@/i18n/LocaleProvider";
import { MODULE_ACCESS, moduleAccessDecision } from "@/lib/modules";

const VIEWS_KEY = "vp.insights.savedViews";

const ANALYSIS_PATHS = ["/insights/purchasing", "/insights/stock", "/insights/waste", "/insights/expiry"];

type SavedView = { name: string; href: string };

const CLASSES = [
  ["supply", "itemClassSupply"],
  ["feed_ingredient", "itemClassFeedIngredient"],
  ["supervised_supply", "itemClassSupervisedSupply"],
  ["medical_product", "itemClassMedicalProduct"],
] as const;

const FILTER_KEYS = ["site_id", "item_class", "group_by", "from", "to"] as const;

const fieldClass = "vp-input w-full min-h-10 px-2.5 py-2 text-base sm:text-sm";
const ghostButton =
  "border border-line min-h-10 px-3.5 py-2 text-sm font-medium text-ink disabled:opacity-50 disabled:cursor-not-allowed";

function tabClass(active: boolean): string {
  return `inline-flex shrink-0 items-center min-h-11 px-3 py-2 text-sm whitespace-nowrap border-b-2 transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal ${
    active
      ? "border-teal text-teal-deep font-semibold"
      : "border-transparent text-ink-muted hover:text-ink hover:bg-teal-soft/50"
  }`;
}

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
  const { sites, auth, settings } = useSelectedBin();
  const canAnalyse = moduleAccessDecision(MODULE_ACCESS.insights, auth, settings) === "allowed";
  const analysis = ANALYSIS_PATHS.includes(pathname);
  const query = searchParams.toString();
  const currentHref = query ? `${pathname}?${query}` : pathname;
  const [views, setViews] = useState<SavedView[]>([]);
  const [name, setName] = useState("");
  const [saved, setSaved] = useState(false);
  const navRef = useRef<HTMLElement>(null);

  useEffect(() => {
    setViews(readViews());
    setSaved(false);
  }, [currentHref]);

  useEffect(() => {
    const nav = navRef.current;
    const active = nav?.querySelector<HTMLElement>("[aria-current=page]");
    if (nav && active) nav.scrollLeft = active.offsetLeft - (nav.clientWidth - active.offsetWidth) / 2;
  }, [pathname]);

  const links = [
    ["/", copy.overview],
    ["/insights/purchasing", copy.purchasing],
    ["/insights/stock", copy.stock],
    ["/insights/waste", copy.waste],
    ["/insights/expiry", copy.expiry],
    ["/insights/balance", copy.balance],
  ] as const;

  const filtered = FILTER_KEYS.some((key) => searchParams.get(key));

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const next = new URLSearchParams();
    for (const key of FILTER_KEYS) {
      const value = String(data.get(key) ?? "");
      if (value) next.set(key, value);
    }
    const qs = next.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname);
  }

  function saveView() {
    const trimmed = name.trim();
    if (!trimmed) return;
    const next = [...readViews().filter((row) => row.name !== trimmed), { name: trimmed, href: currentHref }];
    localStorage.setItem(VIEWS_KEY, JSON.stringify(next));
    setViews(next);
    setName("");
    setSaved(true);
  }

  const activeView = views.find((view) => view.href === currentHref)?.href ?? "";

  return (
    <div className="space-y-5">
      <header className="vp-page-header max-w-3xl space-y-1.5">
        <ModuleTitle
          title={t.home.title}
          helpSlug={pathname === "/" ? "dashboard" : "insights"}
          headingClassName="text-3xl font-semibold text-ink tracking-tight"
        />
        <p className="text-ink-muted leading-relaxed text-pretty text-sm sm:text-base">{t.home.subtitle}</p>
      </header>

      {canAnalyse ? (
        <nav
          ref={navRef}
          aria-label={t.home.title}
          className="relative flex overflow-x-auto pr-8 sm:pr-0 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden shadow-[inset_0_-1px_0_var(--color-line)] [mask-image:linear-gradient(to_right,black_calc(100%-2rem),transparent)] sm:[mask-image:none]"
        >
          {links.map(([href, label]) => {
            const current = href === "/" ? pathname === "/" : pathname.startsWith(href);
            const carry = query && href !== "/" ? `?${query}` : "";
            return (
              <Link
                key={href}
                href={`${href}${carry}`}
                className={tabClass(current)}
                aria-current={current ? "page" : undefined}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      ) : null}

      {!analysis ? null : (
        <form
          key={`${query}-${sites.length}`}
          onSubmit={apply}
          aria-label={copy.filters}
          className="text-sm grid grid-cols-2 items-end gap-3 sm:flex sm:flex-wrap sm:gap-x-4 border-b border-line/70 pb-4"
        >
          <label className="col-span-2 space-y-1 sm:w-52">
            <span className="block font-medium">{copy.site}</span>
            <select name="site_id" defaultValue={searchParams.get("site_id") ?? ""} className={fieldClass}>
              <option value="">{copy.allSites}</option>
              {sites.map((site) => (
                <option key={site.id} value={site.id}>
                  {site.code} · {site.name}
                </option>
              ))}
            </select>
          </label>
          <label className="col-span-2 space-y-1 sm:w-44">
            <span className="block font-medium">{copy.itemClass}</span>
            <select name="item_class" defaultValue={searchParams.get("item_class") ?? ""} className={fieldClass}>
              <option value="">{copy.allClasses}</option>
              {CLASSES.map(([value, key]) => (
                <option key={value} value={value}>
                  {cat[key]}
                </option>
              ))}
            </select>
          </label>
          <label className="col-span-2 space-y-1 sm:w-40">
            <span className="block font-medium">{copy.groupBy}</span>
            <select name="group_by" defaultValue={searchParams.get("group_by") ?? ""} className={fieldClass}>
              <option value="">{copy.groupNone}</option>
              <option value="site">{copy.groupSite}</option>
              <option value="barn">{copy.groupBarn}</option>
              <option value="stage">{copy.groupStage}</option>
              <option value="item">{copy.groupItem}</option>
              <option value="supplier">{copy.groupSupplier}</option>
            </select>
          </label>
          <label className="min-w-0 space-y-1 sm:w-36">
            <span className="block font-medium">{copy.from}</span>
            <input type="date" name="from" defaultValue={searchParams.get("from") ?? ""} className={fieldClass} />
          </label>
          <label className="min-w-0 space-y-1 sm:w-36">
            <span className="block font-medium">{copy.to}</span>
            <input type="date" name="to" defaultValue={searchParams.get("to") ?? ""} className={fieldClass} />
          </label>
          <div className="col-span-2 flex items-center gap-2">
            <button type="submit" className="min-h-10 px-4 py-2 text-sm">
              {copy.apply}
            </button>
            <button type="button" className={ghostButton} disabled={!filtered} onClick={() => router.replace(pathname)}>
              {copy.clear}
            </button>
          </div>
        </form>
      )}

      {!analysis ? null : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            saveView();
          }}
          className="text-sm grid grid-cols-[1fr_auto] items-end gap-3 sm:flex sm:flex-wrap sm:gap-x-4"
        >
          <label className="col-span-2 space-y-1 sm:min-w-64">
            <span className="block font-medium">{copy.savedViews}</span>
            <select
              className={fieldClass}
              value={activeView}
              disabled={views.length === 0}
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
          <label className="min-w-0 space-y-1 sm:w-52">
            <span className="block font-medium">{copy.viewName}</span>
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              maxLength={60}
              className={fieldClass}
            />
          </label>
          <button type="button" className={ghostButton} disabled={!name.trim()} onClick={saveView}>
            {copy.saveView}
          </button>
          {saved ? (
            <p className="col-span-2 vp-success text-sm font-medium min-h-10 flex items-center" role="status">
              {copy.viewSaved}
            </p>
          ) : null}
        </form>
      )}

      {children}
    </div>
  );
}
