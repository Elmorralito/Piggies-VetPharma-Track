"use client";

import {
  Children,
  isValidElement,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  useLayoutEffect,
  type ReactElement,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

import { filterOptions, orderOptions } from "@/lib/selectOptions";

export type SelectChangeEvent = {
  target: { value: string; name: string };
  currentTarget: { value: string; name: string };
};

type Opt = { value: string; label: string; disabled: boolean };

type Props = {
  name?: string;
  id?: string;
  value?: string | number;
  defaultValue?: string | number;
  onChange?: (event: SelectChangeEvent) => void;
  required?: boolean;
  disabled?: boolean;
  className?: string;
  title?: string;
  /** Keep the declared option order (e.g. months, priority scales). */
  keepOrder?: boolean;
  "aria-label"?: string;
  "aria-labelledby"?: string;
  children?: ReactNode;
};

function textOf(node: ReactNode): string {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (isValidElement(node)) return textOf((node.props as { children?: ReactNode }).children);
  return "";
}

function collect(children: ReactNode, out: Opt[]): void {
  Children.forEach(children, (child) => {
    if (!isValidElement(child)) return;
    const el = child as ReactElement<{
      value?: string | number;
      disabled?: boolean;
      children?: ReactNode;
    }>;
    if (el.type === "option") {
      const label = textOf(el.props.children);
      out.push({
        value: el.props.value !== undefined ? String(el.props.value) : label,
        label,
        disabled: Boolean(el.props.disabled),
      });
    } else if (el.props.children) {
      collect(el.props.children, out); // optgroup / fragments
    }
  });
}

/** Drop-in searchable replacement for native <select>; options sort A–Z by label. */
export function Select({
  name = "",
  id,
  value,
  defaultValue,
  onChange,
  required,
  disabled,
  className,
  title,
  keepOrder,
  children,
  ...aria
}: Props) {
  const listId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const [inner, setInner] = useState<string | null>(defaultValue !== undefined ? String(defaultValue) : null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const listRef = useRef<HTMLUListElement>(null);
  const [rect, setRect] = useState<{
    top?: number;
    bottom?: number;
    left: number;
    width: number;
    maxHeight: number;
  } | null>(null);

  const declared = useMemo(() => {
    const all: Opt[] = [];
    collect(children, all);
    return all;
  }, [children]);

  // Like a native <select>: with no value/defaultValue, the first declared option is selected.
  const current = value !== undefined ? String(value) : (inner ?? declared[0]?.value ?? "");

  const options = useMemo(() => {
    return orderOptions(declared, keepOrder);
  }, [declared, keepOrder]);

  const selected = options.find((o) => o.value === current);
  const shown = useMemo(() => filterOptions(options, query), [options, query]);

  // Popup is portaled with fixed positioning so scroll containers/dialogs never clip it.
  useLayoutEffect(() => {
    if (!open) return;
    const place = () => {
      const r = rootRef.current?.getBoundingClientRect();
      if (!r) return;
      const spaceBelow = window.innerHeight - r.bottom - 8;
      const spaceAbove = r.top - 8;
      const openAbove = spaceBelow < 180 && spaceAbove > spaceBelow;
      setRect({
        top: openAbove ? undefined : r.bottom + 4,
        bottom: openAbove ? window.innerHeight - r.top + 4 : undefined,
        left: Math.max(8, Math.min(r.left, window.innerWidth - r.width - 8)),
        width: r.width,
        maxHeight: Math.min(240, Math.max(80, openAbove ? spaceAbove : spaceBelow)),
      });
    };
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!rootRef.current?.contains(t) && !listRef.current?.contains(t)) {
        setOpen(false);
        setQuery("");
      }
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  function pick(o: Opt) {
    if (o.disabled) return;
    setInner(o.value);
    setOpen(false);
    setQuery("");
    onChange?.({ target: { value: o.value, name }, currentTarget: { value: o.value, name } });
  }

  function onKey(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActive((a) => Math.min(a + 1, shown.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (e.key === "Enter" && open) {
      e.preventDefault();
      if (shown[active]) pick(shown[active]);
    } else if (e.key === "Escape") {
      setOpen(false);
      setQuery("");
    }
  }

  return (
    <div ref={rootRef} className="relative">
      <input
        id={id}
        type="text"
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-label={aria["aria-label"]}
        aria-labelledby={aria["aria-labelledby"]}
        title={title}
        disabled={disabled}
        autoComplete="off"
        className={className}
        style={{ paddingRight: "1.75rem" }}
        value={open ? query : (selected?.label ?? "")}
        placeholder={open ? (selected?.label ?? "") : undefined}
        onFocus={() => setOpen(true)}
        onClick={() => setOpen(true)}
        onChange={(e) => {
          setQuery(e.target.value);
          setActive(0);
          setOpen(true);
        }}
        onKeyDown={onKey}
      />
      {/* Carries value for native form posts and `required` validation. */}
      <input type="hidden" name={name || undefined} value={current} />
      {required ? (
        <input
          tabIndex={-1}
          aria-hidden
          required
          value={current}
          onChange={() => {}}
          className="pointer-events-none absolute inset-0 h-full w-full opacity-0"
        />
      ) : null}
      <svg
        aria-hidden
        viewBox="0 0 12 12"
        className="pointer-events-none absolute right-2 top-1/2 h-3 w-3 -translate-y-1/2 opacity-60"
      >
        <path d="M2 4l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.5" />
      </svg>
      {open && rect
        ? createPortal(
        <ul
          ref={listRef}
          style={{
            position: "fixed",
            top: rect.top,
            bottom: rect.bottom,
            left: rect.left,
            minWidth: rect.width,
            maxHeight: rect.maxHeight,
          }}
          id={listId}
          role="listbox"
          className="z-[1000] max-h-60 overflow-auto border border-line bg-surface-raised text-sm text-ink shadow-lg"
        >
          {shown.length === 0 ? (
            <li className="px-2.5 py-2 opacity-60">—</li>
          ) : (
            shown.map((o, i) => (
              <li
                key={`${o.value}-${i}`}
                role="option"
                data-value={o.value}
                aria-selected={o.value === current}
                aria-disabled={o.disabled}
                onMouseDown={(e) => {
                  e.preventDefault();
                  pick(o);
                }}
                onMouseEnter={() => setActive(i)}
                className={`cursor-pointer px-2.5 py-1.5 ${i === active ? "bg-black/10" : ""} ${
                  o.disabled ? "opacity-40" : ""
                }`}
              >
                {o.label || "\u00a0"}
              </li>
            ))
          )}
        </ul>,
            document.body,
          )
        : null}
    </div>
  );
}
