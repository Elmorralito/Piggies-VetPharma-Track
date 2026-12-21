"use client";

import {
  type KeyboardEvent,
  type RefObject,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";
import { createQueryKeys } from "@papita/web-core";
import { useQuery } from "@tanstack/react-query";

import { AuditStamp } from "@/components/AuditStamp";
import { useSelectedBin } from "@/components/AppProviders";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import {
  type GlobalSearchHit,
  type GlobalSearchKind,
  type GlobalSearchResponse,
  KIND_BADGE,
  kindLabel,
} from "@/lib/globalSearch";

type Tone = "light" | "dark";

type Props = {
  /** Bias stock hits and ledger rows to this working bin. */
  binId?: string | null;
  /** Hard-filter to one site (must be within the caller's grants). */
  siteId?: string | null;
  /** Restrict to these kinds; omit for everything. */
  kinds?: GlobalSearchKind[];
  disabled?: boolean;
  placeholder?: string;
  /** Visible label for assistive tech; rendered sr-only. */
  label: string;
  /** Called when the user picks a hit. */
  onPick: (hit: GlobalSearchHit) => void;
  /** Controlled display text (e.g. echo the chosen hit). */
  value: string;
  onValueChange: (next: string) => void;
  onError?: (error: { title: string; guidance: string } | null) => void;
  /** Called after each successful round-trip with the scope the API applied. */
  onResult?: (response: GlobalSearchResponse) => void;
  inputClassName?: string;
  /** Visual tone of the input; the dropdown is always on a raised surface. */
  tone?: Tone;
  /** Resolve a site id to a short label (chip on each hit). */
  siteLabelFor?: (siteId: string) => string | null;
  /** Expose the input so a parent can focus it (keyboard shortcut). */
  inputRef?: RefObject<HTMLInputElement | null>;
  /** Replace the picked title in the box; default echoes the title. */
  echoPick?: boolean;
  /**
   * When false, typing still works but the remote `GET /search` round-trip is
   * skipped (e.g. Catalog reference-product filter via URL `?q=`).
   */
  remoteSearch?: boolean;
};

const INPUT_TONE: Record<Tone, string> = {
  light: "w-full border border-line px-2.5 py-2",
  dark: "w-full rounded-sm border border-surface-raised/25 bg-ink/70 px-2.5 py-1.5 text-sm text-surface-raised placeholder:text-surface-raised/65 focus:border-teal-soft/70 focus:outline-none",
};

/** Debounced combobox over `GET /search` with typed, badged hits. */
export function GlobalSearchBox({
  binId,
  siteId,
  kinds,
  disabled = false,
  placeholder,
  label,
  onPick,
  value,
  onValueChange,
  onError,
  onResult,
  inputClassName,
  tone = "light",
  siteLabelFor,
  inputRef,
  echoPick = true,
  remoteSearch = true,
}: Props) {
  const t = useMessages();
  const s = t.search;
  const { auth } = useSelectedBin();
  const keys = useMemo(
    () =>
      auth.tenant_id
        ? createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id })
        : null,
    [auth.tenant_id, auth.user_id],
  );
  const listboxId = useId();
  const localRef = useRef<HTMLInputElement>(null);
  const ref = inputRef ?? localRef;
  const [pickedLabel, setPickedLabel] = useState<string | null>(null);
  const [active, setActive] = useState(-1);
  const [open, setOpen] = useState(false);
  const [debouncedValue, setDebouncedValue] = useState("");
  const kindsKey = (kinds ?? []).join(",");
  const trimmed = value.trim();
  const skipRemote =
    disabled ||
    !remoteSearch ||
    trimmed.length < 2 ||
    Boolean(pickedLabel && trimmed === pickedLabel);

  useEffect(() => {
    const handle = window.setTimeout(() => setDebouncedValue(trimmed), 280);
    return () => window.clearTimeout(handle);
  }, [trimmed]);

  const searchQuery = useQuery({
    queryKey: [
      ...(keys ? keys.resource("global-search").list() : ["global-search", "unauthenticated"]),
      debouncedValue,
      binId ?? "",
      siteId ?? "",
      kindsKey,
    ],
    enabled: Boolean(keys) && !skipRemote && debouncedValue.length >= 2 && debouncedValue === trimmed,
    queryFn: async ({ signal }) => {
      const input = ref.current;
      // Hidden twin (md vs mobile) must not fire search; layout visibility is the gate.
      if (input == null || input.getClientRects().length === 0) {
        return {
          q: debouncedValue,
          kinds: [],
          bin_id: binId ?? null,
          site_id: siteId ?? null,
          site_ids: null,
          limit: 20,
          items: [],
        } satisfies GlobalSearchResponse;
      }
      const params: Record<string, string | string[]> = {
        q: debouncedValue,
        limit: "20",
      };
      if (binId) params.bin_id = binId;
      if (siteId) params.site_id = siteId;
      if (kindsKey) params.kinds = kindsKey.split(",");
      return apiFetch<GlobalSearchResponse>("search", {
        searchParams: params,
        signal,
      });
    },
  });

  const hits = skipRemote || pickedLabel ? [] : (searchQuery.data?.items ?? []);
  const searching = searchQuery.isFetching;
  const searchedOnce = !skipRemote && searchQuery.isFetched;

  useEffect(() => {
    if (skipRemote) {
      setOpen(false);
      setActive(-1);
      return;
    }
    if (searchQuery.isSuccess && searchQuery.dataUpdatedAt) {
      setActive(-1);
      setOpen(true);
      if (searchQuery.data) {
        onResult?.(searchQuery.data);
        onError?.(null);
      }
    }
    // onError/onResult are stable callbacks from the parent.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [skipRemote, searchQuery.isSuccess, searchQuery.dataUpdatedAt]);

  useEffect(() => {
    if (!searchQuery.error) return;
    onError?.(formatApiError(searchQuery.error));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchQuery.error]);

  function pick(hit: GlobalSearchHit) {
    setPickedLabel(hit.title);
    setOpen(false);
    if (echoPick) onValueChange(hit.title);
    onPick(hit);
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      setOpen(false);
      if (!value) ref.current?.blur();
      return;
    }
    if (hits.length === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setOpen(true);
      setActive((index) => (index + 1) % hits.length);
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((index) => (index <= 0 ? hits.length - 1 : index - 1));
      return;
    }
    if (event.key === "Enter" && open) {
      const target = hits[active >= 0 ? active : 0];
      if (!target) return;
      event.preventDefault();
      pick(target);
    }
  }

  const showList = open && hits.length > 0;
  const showEmpty =
    open &&
    searchedOnce &&
    !searching &&
    hits.length === 0 &&
    value.trim().length >= 2;
  const statusTone =
    tone === "dark" ? "text-surface-raised/60" : "text-ink-muted";

  return (
    <div className="relative">
      <label className="block">
        <span className="sr-only">{label}</span>
        <input
          ref={ref}
          type="search"
          value={value}
          disabled={disabled}
          onChange={(event) => {
            setPickedLabel(null);
            setOpen(true);
            onValueChange(event.target.value);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => window.setTimeout(() => setOpen(false), 120)}
          onKeyDown={onKeyDown}
          placeholder={placeholder ?? s.placeholder}
          autoComplete="off"
          role="combobox"
          aria-expanded={showList || showEmpty}
          aria-controls={listboxId}
          aria-autocomplete="list"
          aria-activedescendant={
            active >= 0 && hits[active] ? `${listboxId}-${active}` : undefined
          }
          className={inputClassName ?? INPUT_TONE[tone]}
        />
      </label>
      {searching ? (
        <p className={`text-xs mt-1.5 ${statusTone}`}>{s.searching}</p>
      ) : null}
      {showEmpty ? (
        <div className="absolute z-30 mt-1 w-full border border-line bg-surface-raised text-xs text-ink-muted shadow-[var(--shadow-soft)]">
          <p className="px-3 py-2.5">{s.noResults}</p>
          <p className="px-3 py-2 border-t border-line/70 text-[11px] leading-relaxed">
            {s.hint}
          </p>
        </div>
      ) : null}
      {showList ? (
        <div className="absolute z-30 mt-1 w-full border border-line bg-surface-raised text-ink shadow-[var(--shadow-soft)]">
          <ul id={listboxId} role="listbox" className="max-h-80 overflow-auto">
            {hits.map((hit, index) => {
              const siteLabel =
                hit.site_id && siteLabelFor ? siteLabelFor(hit.site_id) : null;
              const isActive = index === active;
              return (
                <li
                  key={`${hit.kind}-${hit.id}`}
                  id={`${listboxId}-${index}`}
                  role="option"
                  aria-selected={isActive}
                >
                  <button
                    type="button"
                    onMouseDown={(event) => event.preventDefault()}
                    onMouseEnter={() => setActive(index)}
                    onClick={() => pick(hit)}
                    className={`w-full text-left px-3 py-2 text-sm border-b border-line/70 last:border-0 ${
                      isActive ? "bg-teal-soft/70" : "hover:bg-teal-soft/60"
                    }`}
                  >
                    <span className="flex items-start gap-2">
                      <span
                        className={`shrink-0 mt-0.5 border px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide ${KIND_BADGE[hit.kind]}`}
                      >
                        {kindLabel(hit.kind, s)}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="font-medium block truncate">
                          {hit.title}
                        </span>
                        <span className="text-xs text-ink-muted block mt-0.5">
                          {hit.subtitle}
                        </span>
                        <AuditStamp
                          author={hit.actor_display_name || hit.actor_email}
                          createdAt={hit.occurred_at}
                        />
                        {hit.flags.includes("already_corrected") ? (
                          <span className="text-xs text-block block mt-0.5">
                            {s.alreadyCorrected}
                          </span>
                        ) : null}
                      </span>
                      {siteLabel ? (
                        <span
                          className="shrink-0 mt-0.5 rounded-sm bg-surface-sunken px-1.5 py-0.5 text-[10px] code text-ink-muted"
                          title={siteLabel}
                        >
                          {siteLabel}
                        </span>
                      ) : null}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
          <p className="px-3 py-2 border-t border-line/70 text-[11px] text-ink-muted leading-relaxed">
            {s.hint}
          </p>
        </div>
      ) : null}
    </div>
  );
}
