"use client";


import { Select } from "@/components/Select";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Fragment,
  Suspense,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type ComponentType,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";
import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { GlobalSearchBar } from "@/components/GlobalSearchBar";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { setApiGetCacheScope } from "@/lib/api";
import { BackButtonIcon } from "@/components/icons/BackButtonIcon";
import {
  AccountIcon,
  AdminIcon,
  CatalogIcon,
  ComplianceIcon,
  ConsumeIcon,
  FeedMillIcon,
  FeedStorageIcon,
  HamburgerIcon,
  HelpIcon,
  HomeIcon,
  LedgerIcon,
  LocationsIcon,
  ProcurementIcon,
  ReceiptIntakeIcon,
  ReplenishmentIcon,
  SignOutIcon,
  SuppliersIcon,
  SwitchOrganizationIcon,
  TransfersIcon,
} from "@/components/icons/NavIcons";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { hasTenantAdmin } from "@/lib/acl";
import { locationLabel } from "@/lib/locationLabel";
import {
  moduleAccessDecision,
  NAV_GROUP_LABEL,
  NAV_MODULES,
  type NavGroup,
  type NavModule,
} from "@/lib/modules";
import {
  DEFAULT_BIN_CODE,
  DEFAULT_PEN_CODE,
  isImplicitBarnStorage,
  resolveBinFromBarn,
} from "@/lib/resolveStockBin";
import type {
  AuthContext,
  BarnNode,
  BinNode,
  PenNode,
  SiteNode,
  TenantSettings,
} from "@/lib/types";
import { apiFetch } from "@/lib/api";

type NavIcon = ComponentType<{ className?: string }>;

const NAV_ICONS: Record<string, NavIcon> = {
  "/": HomeIcon,
  "/locations": LocationsIcon,
  "/suppliers": SuppliersIcon,
  "/catalog": CatalogIcon,
  "/stock/consume": ConsumeIcon,
  "/procurement": ProcurementIcon,
  "/procurement/receipt-intake": ReceiptIntakeIcon,
  "/transfers": TransfersIcon,
  "/ledger": LedgerIcon,
  "/replenishment": ReplenishmentIcon,
  "/compliance": ComplianceIcon,
  "/feed-storage": FeedStorageIcon,
  "/feed-mill": FeedMillIcon,
  "/admin": AdminIcon,
  "/help": HelpIcon,
};

function navHrefMatches(href: string, pathname: string): boolean {
  if (href === "/") {
    return pathname === "/" || pathname === "/insights" || pathname.startsWith("/insights/");
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}

function isUserManagementChildPath(pathname: string, isTenantAdmin: boolean): boolean {
  if (navHrefMatches("/admin/users", pathname) || navHrefMatches("/admin/access-requests", pathname)) {
    return true;
  }
  // Grants is also reachable by inventory managers; only tenant admins use the hub.
  return isTenantAdmin && navHrefMatches("/admin/grants", pathname);
}

/** A nav item is active only when no other item is a more specific match (e.g. `/procurement` vs `/procurement/receipt-intake`). */
function isNavActive(item: NavModule, pathname: string, items: readonly NavModule[]): boolean {
  if (!navHrefMatches(item.href, pathname)) return false;
  return !items.some(
    (other) =>
      other.href !== item.href &&
      other.href.length > item.href.length &&
      navHrefMatches(other.href, pathname),
  );
}

const NAV_COLLAPSED_KEY = "vp-nav-collapsed";
const NAV_EXPANDED_COLS = "260px";
const NAV_COLLAPSED_COLS = "72px";

type Props = {
  auth: AuthContext;
  sites: SiteNode[];
  settings: TenantSettings;
  selectedBinId: string | null;
  onSelectBin: (binId: string) => void;
  refreshSites: () => Promise<SiteNode[]>;
  children: React.ReactNode;
};

type SelectionPath = {
  site: SiteNode | null;
  barn: BarnNode | null;
  pen: PenNode | null;
  bin: BinNode | null;
};

function findPath(sites: SiteNode[], binId: string | null): SelectionPath {
  if (!binId) return { site: null, barn: null, pen: null, bin: null };
  for (const site of sites) {
    for (const barn of site.barns) {
      for (const pen of barn.pens) {
        for (const bin of pen.bins) {
          if (bin.id === binId) {
            return { site, barn, pen, bin };
          }
        }
      }
    }
  }
  return { site: null, barn: null, pen: null, bin: null };
}

function firstActiveBin(barn: BarnNode): BinNode | null {
  return resolveBinFromBarn(barn);
}

function pathParts(path: SelectionPath, includePenBin: boolean): string[] {
  if (!path.site) return [];
  const parts = [locationLabel(path.site)];
  if (path.barn) parts.push(locationLabel(path.barn));
  if (includePenBin) {
    // Barn-level default storage stays implicit in the breadcrumb (site > barn).
    if (isImplicitBarnStorage(path.pen, path.bin)) {
      return parts;
    }
    if (path.pen) parts.push(locationLabel(path.pen));
    if (path.bin) parts.push(locationLabel(path.bin));
  }
  return parts;
}

function pathLabel(path: SelectionPath, includePenBin: boolean, empty: string): string {
  const parts = pathParts(path, includePenBin);
  return parts.length > 0 ? parts.join(" > ") : empty;
}

export function WorkbenchShell({
  auth,
  sites,
  settings,
  selectedBinId,
  onSelectBin,
  refreshSites,
  children,
}: Props) {
  const pathname = usePathname();
  const router = useRouter();
  const t = useMessages();
  const { locale } = useLocale();
  const brandLockupSrc =
    locale === "es_LATAM" ? "/brand/lockup-horizontal-es.png" : "/brand/lockup-horizontal-en.png";
  const isTenantAdmin = useMemo(() => hasTenantAdmin(auth), [auth]);
  const isHome = pathname === "/";
  const advanced = settings.pen_bin_hierarchy_enabled;
  const [pickerOpen, setPickerOpen] = useState(false);
  const [navCollapsed, setNavCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const pickerPanelId = useId();
  const queryClient = useQueryClient();
  const accessRequestsQueryKey = useMemo(
    () =>
      createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id })
        .resource("admin-access-requests")
        .lists(),
    [auth.tenant_id, auth.user_id],
  );
  const accessRequestsQuery = useQuery({
    queryKey: accessRequestsQueryKey,
    enabled: isTenantAdmin,
    queryFn: async () => {
      const body = await apiFetch<{ items: unknown[] }>("admin/access-requests");
      return body.items ?? [];
    },
  });
  const pendingAccessRequests = isTenantAdmin ? (accessRequestsQuery.data?.length ?? 0) : 0;
  const ensureDefaultStorageMutation = useMutation({
    mutationFn: idempotentMutation<string, unknown>((barnId, idempotencyKey) =>
      apiFetch(`locations/barns/${barnId}/ensure-default-storage`, {
        method: "POST",
        idempotencyKey,
        body: {},
      }),
    ),
  });
  const pickerToggleRef = useRef<HTMLButtonElement>(null);
  /** Icon rail only on desktop; mobile floating sheet always shows labels. */
  const iconRail = navCollapsed;

  useEffect(() => {
    try {
      setNavCollapsed(window.localStorage.getItem(NAV_COLLAPSED_KEY) === "1");
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    if (!isTenantAdmin) return;
    void queryClient.invalidateQueries({ queryKey: accessRequestsQueryKey });
  }, [accessRequestsQueryKey, isTenantAdmin, pathname, queryClient]);

  useEffect(() => {
    setMobileNavOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!mobileNavOpen) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setMobileNavOpen(false);
    }
    document.addEventListener("keydown", onKey);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previousOverflow;
    };
  }, [mobileNavOpen]);

  function toggleNavCollapsed() {
    setNavCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(NAV_COLLAPSED_KEY, next ? "1" : "0");
      } catch {
        /* ignore */
      }
      return next;
    });
  }

  const visibleNav = NAV_MODULES.filter(
    (item) =>
      item.href !== "/account" &&
      moduleAccessDecision(item.access, auth, settings) === "allowed",
  );
  const accountActive = pathname === "/account" || pathname.startsWith("/account/");
  const onGrantsAsInventoryManager =
    !isTenantAdmin && navHrefMatches("/admin/grants", pathname);
  const adminBackHref = isUserManagementChildPath(pathname, isTenantAdmin)
    ? "/admin/user-management"
    : onGrantsAsInventoryManager
      ? "/account"
      : "/admin";
  const adminBackLabel = isUserManagementChildPath(pathname, isTenantAdmin)
    ? t.admin.backToUserManagement
    : onGrantsAsInventoryManager
      ? t.account.title
      : t.admin.backToConsole;

  const activeSites = useMemo(
    () =>
      sites
        .filter((site) => site.is_active)
        .map((site) => ({
          ...site,
          barns: site.barns.filter((barn) => barn.is_active),
        })),
    [sites],
  );

  const path = useMemo(
    () => findPath(sites, selectedBinId),
    [sites, selectedBinId],
  );

  const [draftSiteId, setDraftSiteId] = useState("");
  const [draftBarnId, setDraftBarnId] = useState("");
  const [draftPenId, setDraftPenId] = useState("");
  const [draftBinId, setDraftBinId] = useState("");
  /** Last breadcrumb we successfully showed/committed — survives Done if path lags. */
  const [confirmed, setConfirmed] = useState<SelectionPath>({
    site: null,
    barn: null,
    pen: null,
    bin: null,
  });

  useEffect(() => {
    if (path.site) setConfirmed(path);
  }, [path.site, path.barn, path.pen, path.bin]);

  useEffect(() => {
    setDraftSiteId(path.site?.id ?? "");
    setDraftBarnId(path.barn?.id ?? "");
    setDraftPenId(path.pen?.id ?? "");
    setDraftBinId(path.bin?.id ?? "");
  }, [path.site?.id, path.barn?.id, path.pen?.id, path.bin?.id, pickerOpen]);

  const draftSite = activeSites.find((s) => s.id === draftSiteId) ?? null;
  const draftBarns = draftSite?.barns ?? [];
  const draftBarn = draftBarns.find((b) => b.id === draftBarnId) ?? null;
  const draftPens = (draftBarn?.pens ?? []).filter(
    (p) => p.is_active && p.code !== DEFAULT_PEN_CODE,
  );
  const draftPen = draftPens.find((p) => p.id === draftPenId) ?? null;
  const draftBins = (draftPen?.bins ?? []).filter(
    (b) => b.is_active && b.code !== DEFAULT_BIN_CODE,
  );
  const draftBin = draftBins.find((b) => b.id === draftBinId) ?? null;

  function draftPath(): SelectionPath {
    return {
      site: draftSite,
      barn: draftSiteId ? draftBarn : null,
      pen: advanced && draftBarnId ? draftPen : null,
      bin: advanced && draftPenId ? draftBin : null,
    };
  }

  function persistBin(binId: string) {
    onSelectBin(binId);
    const resolved = findPath(sites, binId);
    setConfirmed(resolved.site ? resolved : draftPath());
  }

  /** Resolve the deepest draft node to a stockable bin id. */
  function resolveDraftBinId(): string | null {
    if (draftBinId) return draftBinId;
    if (advanced && draftPenId) {
      const pen = draftPens.find((p) => p.id === draftPenId);
      const bin = pen?.bins.find((b) => b.is_active);
      if (bin) return bin.id;
    }
    const barn =
      draftBarns.find((b) => b.id === draftBarnId) ??
      (draftSiteId ? draftBarns[0] : undefined);
    return barn ? resolveBinFromBarn(barn)?.id ?? null : null;
  }

  async function commitDraftSelection(): Promise<boolean> {
    let binId = resolveDraftBinId();
    if (!binId && draftBarnId) {
      try {
        await ensureDefaultStorageMutation.mutateAsync(draftBarnId);
        const nextSites = await refreshSites();
        const site = nextSites
          .filter((s) => s.is_active)
          .find((s) => s.id === draftSiteId);
        const barn = site?.barns.find((b) => b.id === draftBarnId);
        binId = resolveBinFromBarn(barn)?.id ?? null;
      } catch {
        /* fall through */
      }
    }
    const snap = draftPath();
    if (binId) {
      persistBin(binId);
      return true;
    }
    if (snap.site) {
      setConfirmed(snap);
    }
    return false;
  }

  function selectSite(siteId: string) {
    setDraftSiteId(siteId);
    setDraftBarnId("");
    setDraftPenId("");
    setDraftBinId("");
  }

  async function selectBarn(barnId: string) {
    setDraftBarnId(barnId);
    setDraftPenId("");
    setDraftBinId("");
    let barn = draftBarns.find((b) => b.id === barnId) ?? null;
    let bin = resolveBinFromBarn(barn);
    if (!bin) {
      try {
        await ensureDefaultStorageMutation.mutateAsync(barnId);
        const nextSites = await refreshSites();
        const site = nextSites
          .filter((s) => s.is_active)
          .find((s) => s.id === draftSiteId);
        barn = site?.barns.find((b) => b.id === barnId) ?? null;
        bin = resolveBinFromBarn(barn);
      } catch {
        return;
      }
    }
    if (bin) {
      persistBin(bin.id);
      if (!advanced) setPickerOpen(false);
    }
  }

  function selectPen(penId: string) {
    setDraftPenId(penId);
    setDraftBinId("");
    const pen = draftPens.find((p) => p.id === penId);
    const bin = pen?.bins.find((b) => b.is_active);
    if (bin) persistBin(bin.id);
  }

  function selectBin(binId: string) {
    setDraftBinId(binId);
    persistBin(binId);
    setPickerOpen(false);
  }

  async function togglePicker() {
    if (pickerOpen) {
      await commitDraftSelection();
      setPickerOpen(false);
      return;
    }
    setPickerOpen(true);
  }

  function onHeaderKeyDown(event: ReactKeyboardEvent<HTMLElement>) {
    if (!pickerOpen || event.key !== "Escape") return;
    event.preventDefault();
    // Close first so a slow ensure-default-storage cannot trap the panel open.
    setPickerOpen(false);
    pickerToggleRef.current?.focus();
    void commitDraftSelection();
  }

  // Live breadcrumb while picking; committed path when closed.
  // Simple → site > barn. Advanced → site > barn > pen > bin as selected.
  const closedPath: SelectionPath = path.site
    ? {
        site: path.site,
        barn: path.barn,
        pen: advanced ? path.pen : null,
        bin: advanced ? path.bin : null,
      }
    : {
        site: confirmed.site,
        barn: confirmed.barn,
        pen: advanced ? confirmed.pen : null,
        bin: advanced ? confirmed.bin : null,
      };

  const livePath: SelectionPath = pickerOpen
    ? {
        site: draftSite ?? closedPath.site,
        barn: draftSiteId ? draftBarn : closedPath.barn,
        pen: advanced ? (draftBarnId ? draftPen : closedPath.pen) : null,
        bin: advanced ? (draftPenId ? draftBin : closedPath.bin) : null,
      }
    : closedPath;

  const summary = pathLabel(livePath, advanced, t.locationPickerNone);
  const crumbs = pathParts(livePath, advanced);

  return (
    <div
      className="vp-shell min-h-screen lg:grid lg:grid-cols-[var(--nav-w)_1fr]"
      style={
        {
          "--nav-w": navCollapsed ? NAV_COLLAPSED_COLS : NAV_EXPANDED_COLS,
        } as CSSProperties
      }
    >
      {/* Mobile: floating open control (desktop uses the in-rail hamburger). */}
      {!mobileNavOpen ? (
        <button
          type="button"
          className="lg:hidden fixed z-40 bottom-4 left-4 inline-flex h-11 w-11 items-center justify-center rounded-sm border border-line bg-surface-raised text-ink shadow-[var(--shadow-lift)]"
          aria-expanded={false}
          aria-controls="primary-nav"
          aria-label={t.navOpenMenu}
          onClick={() => setMobileNavOpen(true)}
        >
          <HamburgerIcon className="h-5 w-5" />
        </button>
      ) : null}

      {mobileNavOpen ? (
        <button
          type="button"
          className="lg:hidden fixed inset-0 z-40 bg-ink/45 backdrop-blur-[2px]"
          aria-label={t.navCloseMenu}
          onClick={() => setMobileNavOpen(false)}
        />
      ) : null}

            <aside
                              className={`vp-nav-rail z-50 border border-line/80 bg-surface-raised/95 backdrop-blur-md py-6 flex flex-col gap-7 transition-[width,padding,transform,opacity] duration-200
                                max-lg:fixed max-lg:inset-y-3 max-lg:left-3 max-lg:w-[min(18.5rem,calc(100vw-1.5rem))] max-lg:rounded-lg max-lg:shadow-[var(--shadow-lift)]
                                ${
                                  mobileNavOpen
                                    ? "max-lg:translate-x-0 max-lg:opacity-100"
                                    : "max-lg:-translate-x-[115%] max-lg:opacity-0 max-lg:pointer-events-none"
                                }
                                lg:relative lg:z-20 lg:sticky lg:top-0 lg:h-screen lg:border-0 lg:border-r lg:rounded-none lg:shadow-none lg:bg-surface-raised/75
                                ${iconRail ? "lg:px-2" : "lg:px-4"}
                                px-4`}
                            >
                              <div
                                aria-hidden
                                className="pointer-events-none absolute inset-x-0 top-0 h-28 opacity-70 rounded-[inherit]"
                                style={{
                                  background:
                                    "radial-gradient(ellipse 80% 100% at 20% 0%, var(--teal-soft), transparent 70%)",
                                }}
                              />
                              <div
                                className={`relative flex gap-2 ${
                                  iconRail ? "lg:flex-col lg:items-center" : "flex-wrap items-start"
                                }`}
                              >
                                <button
                                  type="button"
                                  className="lg:hidden shrink-0 inline-flex h-9 w-9 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink hover:bg-teal-soft/70 transition-colors"
                                  aria-expanded={mobileNavOpen}
                                  aria-controls="primary-nav"
                                  aria-label={t.navCloseMenu}
                                  onClick={() => setMobileNavOpen(false)}
                                >
                                  <HamburgerIcon className="h-5 w-5" />
                                </button>
                                <button
                                  type="button"
                                  className="group relative hidden lg:inline-flex shrink-0 h-9 w-9 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink hover:bg-teal-soft/70 transition-colors"
                                  aria-expanded={!navCollapsed}
                                  aria-controls="primary-nav"
                                  aria-label={navCollapsed ? t.navExpand : t.navCollapse}
                                  onClick={toggleNavCollapsed}
                                >
                                  <HamburgerIcon className="h-5 w-5" />
                                  <span
                                    role="tooltip"
                                    className={`pointer-events-none absolute z-30 whitespace-nowrap rounded-sm border border-line bg-ink px-2.5 py-1.5 text-xs font-medium text-surface-raised opacity-0 shadow-[0_8px_20px_-12px_rgba(0,0,0,0.45)] transition-opacity max-lg:hidden lg:group-hover:opacity-100 lg:group-focus-visible:opacity-100 ${
                                      iconRail ? "left-full top-1/2 ml-2 -translate-y-1/2" : "left-0 top-full mt-1.5"
                                    }`}
                                  >
                                    {navCollapsed ? t.navExpand : t.navCollapse}
                                  </span>
                                </button>
                                {iconRail ? (
                                  // eslint-disable-next-line @next/next/no-img-element -- static brand mark
                                  <img
                                    src="/brand/wink-mark.png"
                                    alt=""
                                    width={36}
                                    height={36}
                                    className="vp-brand-mark hidden lg:block shrink-0"
                                    decoding="async"
                                  />
                                ) : null}
                                <div
                                  className={`min-w-0 flex-1 flex flex-col items-stretch gap-2 ${iconRail ? "lg:hidden" : ""}`}
                                >
                                  <h1 className="m-0 min-w-0">
                                    {/* eslint-disable-next-line @next/next/no-img-element -- locale brand lockup */}
                                    <img
                                      src={brandLockupSrc}
                                      alt={`${t.brandEyebrow} ${t.brand}`}
                                      width={220}
                                      height={51}
                                      className="vp-brand-lockup"
                                      decoding="async"
                                    />
                                  </h1>
                                </div>
                                <Link
                                  href="/account"
                                  aria-label={t.nav.account}
                                  onClick={() => setMobileNavOpen(false)}
                                  className={`group relative shrink-0 inline-flex h-9 w-9 items-center justify-center rounded-sm border transition-colors ${
                                    accountActive
                                      ? "border-teal bg-teal text-white ring-1 ring-inset ring-teal-deep/40"
                                      : "border-line/80 bg-surface-raised/70 text-ink hover:bg-teal-soft/70"
                                  }`}
                                >
                                  <AccountIcon className="h-5 w-5" />
                                                                    <span
                                    role="tooltip"
                                    className={`pointer-events-none absolute z-30 whitespace-nowrap rounded-sm border border-line bg-ink px-2.5 py-1.5 text-xs font-medium text-surface-raised opacity-0 shadow-[0_8px_20px_-12px_rgba(0,0,0,0.45)] transition-opacity max-lg:hidden lg:group-hover:opacity-100 lg:group-focus-visible:opacity-100 ${
                                      iconRail ? "left-full top-1/2 ml-2 -translate-y-1/2" : "right-0 top-full mt-1.5"
                                    }`}
                                  >
                                    {t.nav.account}
                                  </span>
                                </Link>
                                {iconRail ? (
                                  <p className="sr-only max-lg:hidden">
                                    {t.brand} — {auth.display_name?.trim() || auth.email}
                                  </p>
                                ) : null}
                                <p
                                  className={`order-last m-0 w-full basis-full min-w-0 break-words text-sm leading-snug text-ink-muted ${
                                    iconRail ? "lg:hidden" : ""
                                  }`}
                                  title={auth.email}
                                >
                                  {auth.display_name?.trim() || auth.email}
                                </p>
                              </div>

                              <nav
                                id="primary-nav"
                                className={`relative flex-1 flex flex-col gap-0.5 pr-0.5 overflow-auto ${
                                  iconRail ? "lg:overflow-visible" : ""
                                }`}
                                aria-label="Primary"
                              >
                                {visibleNav.map((item, index) => {
                                  const active = isNavActive(item, pathname, NAV_MODULES);
                                  const label = t.nav[item.labelKey];
                                  const Icon = NAV_ICONS[item.href] ?? HomeIcon;
                                  const showAccessBadge =
                                    item.href === "/admin" && isTenantAdmin && pendingAccessRequests > 0;
                                  const badgeCount =
                                    pendingAccessRequests > 99 ? "99+" : String(pendingAccessRequests);
                                  const badgeAria = t.admin.accessRequestsPendingNav.replace("{count}", badgeCount);
                                  const prevGroup = index > 0 ? visibleNav[index - 1]?.group : null;
                                  const showGroup =
                                    !iconRail && (index === 0 || item.group !== prevGroup);
                                  const groupLabel = t.nav[NAV_GROUP_LABEL[item.group as NavGroup]];
                                  return (
                                    <Fragment key={item.href}>
                                    {showGroup ? (
                                      <p
                                        className={`px-3 text-[0.6875rem] font-semibold uppercase tracking-[0.04em] text-ink-muted ${
                                          index === 0 ? "pt-0.5 pb-1" : "pt-3 pb-1"
                                        }`}
                                      >
                                        {groupLabel}
                                      </p>
                                    ) : null}
                                    <Link
                                      href={item.href}
                                      aria-label={showAccessBadge ? `${label}. ${badgeAria}` : label}
                                      onClick={() => setMobileNavOpen(false)}
                                      className={`group relative flex items-center gap-2.5 rounded text-sm transition-colors px-3 py-2.5 ${
                                        iconRail ? "lg:justify-center lg:px-2" : ""
                                      } ${
                                        active
                                          ? "bg-teal text-white font-medium ring-1 ring-inset ring-teal-deep/40"
                                          : "text-ink/90 hover:bg-teal-soft/80 hover:text-ink"
                                      }`}
                                    >
                                      <span className="relative shrink-0">
                                        <Icon
                                          className={`h-[1.15rem] w-[1.15rem] ${
                                            active ? "text-white" : "text-current"
                                          }`}
                                        />
                                        {showAccessBadge && iconRail ? (
                                          <span
                                            className={`absolute -right-1.5 -top-1.5 inline-flex h-4 min-w-4 items-center justify-center rounded-sm px-0.5 text-[10px] font-semibold leading-none ${
                                              active
                                                ? "bg-surface-raised text-teal"
                                                : "bg-teal text-surface-raised"
                                            }`}
                                            aria-hidden
                                          >
                                            {badgeCount}
                                          </span>
                                        ) : null}
                                      </span>
                                      <span
                                        className={`truncate ${active ? "text-white" : ""} ${
                                          iconRail ? "lg:hidden" : ""
                                        }`}
                                      >
                                        {label}
                                      </span>
                                      {showAccessBadge && !iconRail ? (
                                        <span
                                          className={`ml-auto inline-flex min-w-[1.25rem] items-center justify-center rounded-sm px-1.5 py-0.5 text-[11px] font-semibold ${
                                            active
                                              ? "bg-surface-raised/20 text-white"
                                              : "bg-teal text-surface-raised"
                                          }`}
                                          aria-hidden
                                        >
                                          {badgeCount}
                                        </span>
                                      ) : null}
                                      {iconRail ? (
                                        <span
                                          role="tooltip"
                                          className="pointer-events-none absolute left-full top-1/2 z-30 ml-2 -translate-y-1/2 whitespace-nowrap rounded-sm border border-line bg-ink px-2.5 py-1.5 text-xs font-medium text-surface-raised opacity-0 shadow-[0_8px_20px_-12px_rgba(0,0,0,0.45)] transition-opacity max-lg:hidden lg:group-hover:opacity-100 lg:group-focus-visible:opacity-100"
                                        >
                                          {showAccessBadge ? `${label} · ${badgeAria}` : label}
                                        </span>
                                      ) : null}
                                    </Link>
                                    </Fragment>
                                  );
                                })}
                              </nav>

                              <div
                                className={`relative space-y-3 pt-2 border-t border-line/70 ${
                                  iconRail ? "lg:flex lg:flex-col lg:items-center" : ""
                                }`}
                              >
                                <div
                                  className={`flex w-full items-center justify-center gap-2 ${
                                    iconRail ? "lg:flex-col lg:items-stretch" : ""
                                  }`}
                                >
                                  <LanguageSwitcher
                                    compact
                                    boxClass="h-11 w-full"
                                    className={`min-w-0 flex-1 ${iconRail ? "lg:w-full lg:flex-none" : ""}`}
                                  />
                                  <Link
                                    href="/login/select-tenant"
                                    aria-label={t.switchTenant}
                                    className={`group relative inline-flex h-11 min-w-0 flex-1 items-center justify-center rounded-sm border border-line bg-surface-raised/60 text-ink hover:bg-teal-soft/80 hover:border-teal/50 active:bg-teal-soft active:scale-[0.98] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal transition-[color,background-color,border-color,transform] ${
                                      iconRail ? "lg:w-full lg:flex-none" : ""
                                    }`}
                                  >
                                    <SwitchOrganizationIcon className="h-[1.15rem] w-[1.15rem] shrink-0" />
                                    <span
                                      role="tooltip"
                                      className="pointer-events-none absolute bottom-full left-1/2 z-30 mb-1.5 -translate-x-1/2 whitespace-nowrap rounded-sm border border-line bg-ink px-2.5 py-1.5 text-xs font-medium text-surface-raised opacity-0 shadow-[0_8px_20px_-12px_rgba(0,0,0,0.45)] transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100"
                                    >
                                      {t.switchTenant}
                                    </span>
                                  </Link>
                                  <form
                                    action="/api/auth/logout"
                                    method="post"
                                    className={`min-w-0 flex-1 ${iconRail ? "lg:w-full lg:flex-none" : ""}`}
                                  >
                                    <button
                                      type="submit"
                                      aria-label={t.signOut}
                                      onClick={() => setApiGetCacheScope("")}
                                      className="group relative inline-flex h-11 w-full items-center justify-center rounded-sm border border-line bg-surface-raised/60 text-ink hover:bg-teal-soft/80 hover:border-teal/50 active:bg-teal-soft active:scale-[0.98] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal transition-[color,background-color,border-color,transform]"
                                    >
                                      <SignOutIcon className="h-[1.15rem] w-[1.15rem] shrink-0" />
                                      <span
                                        role="tooltip"
                                        className="pointer-events-none absolute bottom-full left-1/2 z-30 mb-1.5 -translate-x-1/2 whitespace-nowrap rounded-sm border border-line bg-ink px-2.5 py-1.5 text-xs font-medium text-surface-raised opacity-0 shadow-[0_8px_20px_-12px_rgba(0,0,0,0.45)] transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100"
                                      >
                                        {t.signOut}
                                      </span>
                                    </button>
                                  </form>
                                </div>
                              </div>
                            </aside>




      <div className="flex flex-col min-w-0 min-h-screen">
        <header
          className="vp-shell-top sticky top-0 z-10 border-b border-ink/30 bg-ink text-surface-raised shadow-[0_8px_24px_-16px_rgba(0,0,0,0.45)]"
          onKeyDown={onHeaderKeyDown}
        >
                    <div className="px-4 sm:px-8 lg:px-10 py-2.5 flex flex-wrap items-center gap-x-3 gap-y-2 min-w-0 vp-topbar">
                          {!isHome ? (
                            pathname.startsWith("/admin/") ? (
                              <Link
                                href={adminBackHref}
                                aria-label={adminBackLabel}
                                title={adminBackLabel}
                                className="order-1 shrink-0 inline-flex rounded-full hover:opacity-90 transition-opacity focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-surface-raised/50"
                              >
                                <BackButtonIcon className="h-8 w-8" />
                              </Link>
                            ) : (
                              <button
                                type="button"
                                aria-label={t.goBack}
                                title={t.goBack}
                                className="order-1 shrink-0 inline-flex rounded-full hover:opacity-90 transition-opacity focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-surface-raised/50"
                                onClick={() => {
                                  if (typeof window !== "undefined" && window.history.length > 1) {
                                    router.back();
                                  } else {
                                    router.push("/");
                                  }
                                }}
                              >
                                <BackButtonIcon className="h-8 w-8" />
                              </button>
                            )
                          ) : null}
                          {/* One search instance: full-width wrap on narrow, flex-1 on md+. */}
                          <Suspense fallback={<div className="order-3 md:order-2 min-w-0 flex-1 basis-full md:basis-auto h-9" />}>
                            <GlobalSearchBar
                              sites={sites}
                              selectedBinId={selectedBinId}
                              className="order-3 md:order-2 min-w-0 flex-1 basis-full md:basis-auto"
                            />
                          </Suspense>
                          <div className="vp-topbar-trail order-2 md:order-3 flex items-center gap-2 min-w-0 shrink-0 ml-auto md:ml-0">
                            <div className="min-w-0 max-w-[min(14rem,42vw)] hidden sm:block">
                            <p className="vp-topbar-trail__label text-xs tracking-[0.12em] text-surface-raised/70 leading-none font-medium">
                              {t.locationPicker}
                            </p>
                            <p className="text-sm truncate mt-1" title={summary}>
                              {activeSites.length === 0 ? (
                                <>
                                  {t.noLocations}{" "}
                                  <Link href="/locations" className="text-teal-soft underline underline-offset-2">
                                    {t.createSite}
                                  </Link>
                                </>
                              ) : crumbs.length > 0 ? (
                                <span className="block truncate" aria-label={summary}>
                                  {crumbs.map((crumb, index) => (
                                    <span key={`${crumb}-${index}`}>
                                      {index > 0 ? (
                                        <span className="text-surface-raised/35" aria-hidden>
                                          {" > "}
                                        </span>
                                      ) : null}
                                      <span
                                        className={
                                          index === crumbs.length - 1
                                            ? "font-medium text-surface-raised"
                                            : "text-surface-raised/75"
                                        }
                                      >
                                        {crumb}
                                      </span>
                                    </span>
                                  ))}
                                </span>
                              ) : (
                                <span className="text-surface-raised/65">{t.locationPickerNone}</span>
                              )}
                            </p>
                          </div>
                          {activeSites.length > 0 ? (
                            <button
                              ref={pickerToggleRef}
                              type="button"
                              className="shrink-0 border border-surface-raised/25 px-3 py-1.5 text-xs rounded-sm hover:bg-surface-raised/10 transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-surface-raised/50"
                              aria-expanded={pickerOpen}
                              aria-controls={pickerPanelId}
                              onClick={() => void togglePicker()}
                            >
                              {pickerOpen
                                ? t.locationPickerCollapse
                                : path.site
                                  ? t.locationPickerExpand
                                  : t.locationPickerPickCta}
                            </button>
                          ) : null}
                          </div>

          </div>

          {pickerOpen && activeSites.length > 0 ? (
            <div
              id={pickerPanelId}
              className="px-4 sm:px-8 lg:px-10 pb-3.5 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4 border-t border-surface-raised/10 bg-ink/95"
            >
              <label className="flex flex-col gap-1.5 text-[10px] tracking-[0.14em] text-surface-raised/55 pt-2.5">
                {t.locationPickerSite}
                <Select
                  value={draftSiteId}
                  onChange={(event) => selectSite(event.target.value)}
                  className="border border-surface-raised/25 bg-ink px-2.5 py-1.5 text-sm text-surface-raised tracking-normal rounded-sm"
                >
                  <option value="">{t.locationPickerSite}</option>
                  {activeSites.map((site) => (
                    <option key={site.id} value={site.id}>
                      {locationLabel(site)}
                    </option>
                  ))}
                </Select>
              </label>

              <label className="flex flex-col gap-1.5 text-[10px] tracking-[0.14em] text-surface-raised/55 pt-2.5">
                {t.locationPickerBarn}
                <Select
                  value={draftBarnId}
                  disabled={!draftSite}
                  onChange={(event) => selectBarn(event.target.value)}
                  className="border border-surface-raised/25 bg-ink px-2.5 py-1.5 text-sm text-surface-raised tracking-normal rounded-sm disabled:opacity-40"
                >
                  <option value="">{t.locationPickerBarn}</option>
                  {draftBarns.map((barn) => (
                    <option key={barn.id} value={barn.id}>
                      {locationLabel(barn)}
                      {!firstActiveBin(barn) ? ` (${t.locationPickerNoStorage})` : ""}
                    </option>
                  ))}
                </Select>
              </label>

              {advanced ? (
                <>
                  <label className="flex flex-col gap-1.5 text-[10px] tracking-[0.14em] text-surface-raised/55 pt-2.5">
                    {t.locationPickerPen}
                    <Select
                      value={draftPenId}
                      disabled={!draftBarn}
                      onChange={(event) => selectPen(event.target.value)}
                      className="border border-surface-raised/25 bg-ink px-2.5 py-1.5 text-sm text-surface-raised tracking-normal rounded-sm disabled:opacity-40"
                    >
                      <option value="">{t.locationPickerPen}</option>
                      {draftPens.map((pen) => (
                        <option key={pen.id} value={pen.id}>
                          {locationLabel(pen)}
                        </option>
                      ))}
                    </Select>
                  </label>
                  <label className="flex flex-col gap-1.5 text-[10px] tracking-[0.14em] text-surface-raised/55 pt-2.5">
                    {t.locationPickerBin}
                    <Select
                      value={draftBinId}
                      disabled={!draftPen}
                      onChange={(event) => selectBin(event.target.value)}
                      className="border border-surface-raised/25 bg-ink px-2.5 py-1.5 text-sm text-surface-raised tracking-normal rounded-sm disabled:opacity-40"
                    >
                      <option value="">{t.locationPickerBin}</option>
                      {draftBins.map((bin) => (
                        <option key={bin.id} value={bin.id}>
                          {locationLabel(bin)}
                        </option>
                      ))}
                    </Select>
                  </label>
                  <p className="sm:col-span-2 lg:col-span-4 text-xs text-surface-raised/60 pt-1">
                    {t.locationPickerAdvancedHint}
                  </p>
                </>
              ) : (
                <p className="sm:col-span-2 lg:col-span-2 text-xs text-surface-raised/60 pt-6">
                  {t.locationPickerSimpleHint}
                </p>
              )}
            </div>
          ) : null}
        </header>

        <main className="vp-main">
          <div className="vp-main-channel">
            <div className="vp-page">{children}</div>
          </div>
        </main>


      </div>
    </div>
  );
}
