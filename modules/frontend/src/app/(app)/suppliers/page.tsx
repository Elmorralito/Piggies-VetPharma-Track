"use client";


import { Select } from "@/components/Select";
import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Fragment, useEffect, useId, useMemo, useRef, useState } from "react";

import { AuditStamp } from "@/components/AuditStamp";
import { CustomCodeEditor } from "@/components/CustomCodeEditor";
import { CustomCodeField } from "@/components/CustomCodeField";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FeedbackFlash } from "@/components/FeedbackFlash";
import { FocusAlert } from "@/components/FocusAlert";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useSelectedBin } from "@/components/AppProviders";
import {
  PrefsTable,
  PrefsTablePanel,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { saveCustomCode, useCustomCodes } from "@/lib/customCodes";
import { ApiClientError } from "@/lib/errors";
import { identifierTypeDisplayName } from "@/lib/identifierTypeLabel";
import { identificationNumberIssue, type IdentifierDataType } from "@/lib/supplierIdentification";
import { MODULE_ACCESS, moduleAccessDecision } from "@/lib/modules";

const EMPTY_SUPPLIERS: Supplier[] = [];
const EMPTY_INDUSTRIES: string[] = [];
const EMPTY_IDENTIFIER_TYPES: IdentifierType[] = [];

type SupplierTab = "create" | "browse";

function resolveSupplierTab(raw: string | null): SupplierTab {
  return raw === "create" ? "create" : "browse";
}

function PencilIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
    </svg>
  );
}

function TrashIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      <path d="M3 6h18" />
      <path d="M8 6V4h8v2" />
      <path d="M19 6l-1 14H6L5 6" />
      <path d="M10 11v6" />
      <path d="M14 11v6" />
    </svg>
  );
}

type SupplierContact = {
  name: string | null;
  phone: string | null;
  email: string | null;
  webpage: string | null;
  is_primary: boolean;
};

type IdentifierType = {
  id: string;
  code: string;
  name: string;
  name_es: string | null;
  data_type: IdentifierDataType;
  is_active: boolean;
};

type Sign = -1 | 0 | 1;

type TotalFormula = { discount_sign: Sign; retention_sign: Sign; iva_sign: Sign };

const DEFAULT_TOTAL_FORMULA: TotalFormula = { discount_sign: -1, retention_sign: -1, iva_sign: 1 };

type Supplier = {
  id: string;
  code: string;
  name: string;
  is_active: boolean;
  identification_number: string | null;
  identifier_type_id: string | null;
  identifier_type_name: string | null;
  identifier_type_name_es: string | null;
  industry: string | null;
  contacts: SupplierContact[];
  receipt_total_formula?: TotalFormula;
  created_at?: string | null;
  author_display_name?: string | null;
  author_email?: string | null;
};

type ContactDraft = {
  key: string;
  name: string;
  phone: string;
  email: string;
  webpage: string;
  is_primary: boolean;
};

type FormFeedback = { tone: "ok" | "exists"; text: string };
type RegistrationConfirm = {
  code: string;
  name: string;
  identification_number: string | null;
  identifier_type_name: string | null;
  identifier_type_name_es: string | null;
  industry: string | null;
};

function IdentifierTypeField({
  value,
  types,
  onChange,
}: {
  value: string;
  types: IdentifierType[];
  onChange: (value: string) => void;
}) {
  const s = useMessages().suppliers;
  const { locale } = useLocale();
  const options = types.filter((type) => type.is_active || type.id === value);
  return (
    <FormField label={s.identifierType} description={s.identifierTypeHelp}>
      <Select
        value={value}
        className="w-full border border-line px-2.5 py-2"
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">{s.identifierTypeNone}</option>
        {options.map((type) => (
          <option key={type.id} value={type.id}>
            {type.code} — {identifierTypeDisplayName(type, locale)}
          </option>
        ))}
      </Select>
    </FormField>
  );
}

function supplierTypeLabel(
  supplier: Pick<Supplier, "identifier_type_name" | "identifier_type_name_es">,
  locale: "en_US" | "es_LATAM",
): string | null {
  if (!supplier.identifier_type_name && !supplier.identifier_type_name_es) return null;
  return identifierTypeDisplayName(
    {
      name: supplier.identifier_type_name ?? "",
      name_es: supplier.identifier_type_name_es,
    },
    locale,
  );
}

function numberRule(
  dataType: string | undefined,
  suppliers: {
    identificationAlphanumericRule: string;
    identificationNumericRule: string;
    identificationCheckDigitRule: string;
  },
): string | null {
  if (dataType === "numeric") return suppliers.identificationNumericRule;
  if (dataType === "numeric_check_digit") return suppliers.identificationCheckDigitRule;
  if (dataType === "alphanumeric") return suppliers.identificationAlphanumericRule;
  return null;
}

function IdentificationNumberField({
  value,
  dataType,
  error,
  onChange,
}: {
  value: string;
  dataType: string | undefined;
  error: string | null;
  onChange: (value: string) => void;
}) {
  const s = useMessages().suppliers;
  return (
    <FormField label={s.identificationNumber} description={numberRule(dataType, s) ?? s.identificationNumberHelp}>
      <input
        value={value}
        placeholder={s.identificationNumber}
        className="w-full border border-line px-2.5 py-2"
        onChange={(event) => onChange(event.target.value)}
      />
      {error ? (
        <FocusAlert focusKey={error} className="mt-1 text-sm vp-warn">
          {error}
        </FocusAlert>
      ) : null}
    </FormField>
  );
}

function IndustryField({
  value,
  onChange,
  suggestions,
}: {
  value: string;
  onChange: (value: string) => void;
  suggestions: readonly string[];
}) {
  const s = useMessages().suppliers;
  const listboxId = useId();
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);

  const filtered = useMemo(() => {
    const needle = value.trim().toLowerCase();
    const pool = needle
      ? suggestions.filter((item) => item.toLowerCase().includes(needle))
      : [...suggestions];
    return pool.slice(0, 12);
  }, [suggestions, value]);

  const showMenu = open && filtered.length > 0;

  function chooseSuggestion(item: string) {
    onChange(item);
    setOpen(false);
    setActiveIndex(-1);
  }

  return (
    <FormField label={s.industry} description={s.industryHelp}>
      <div className="relative">
        <input
          value={value}
          placeholder={s.industry}
          autoComplete="off"
          role="combobox"
          aria-expanded={showMenu}
          aria-controls={showMenu ? listboxId : undefined}
          aria-autocomplete="list"
          aria-activedescendant={
            showMenu && activeIndex >= 0 && filtered[activeIndex]
              ? `${listboxId}-${activeIndex}`
              : undefined
          }
          className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          onFocus={() => setOpen(true)}
          onBlur={() => {
            setOpen(false);
            setActiveIndex(-1);
          }}
          onChange={(event) => {
            onChange(event.target.value);
            setOpen(true);
            setActiveIndex(-1);
          }}
          onKeyDown={(event) => {
            if (!showMenu) return;
            if (event.key === "ArrowDown") {
              event.preventDefault();
              setActiveIndex((idx) => (idx + 1) % filtered.length);
            } else if (event.key === "ArrowUp") {
              event.preventDefault();
              setActiveIndex((idx) => (idx <= 0 ? filtered.length - 1 : idx - 1));
            } else if (event.key === "Escape") {
              setOpen(false);
              setActiveIndex(-1);
            } else if (event.key === "Enter" && activeIndex >= 0 && filtered[activeIndex]) {
              event.preventDefault();
              chooseSuggestion(filtered[activeIndex]);
            }
          }}
        />
        {showMenu ? (
          <ul
            id={listboxId}
            role="listbox"
            className="absolute left-0 right-0 z-20 mt-1 max-h-44 overflow-auto rounded-sm border border-line/80 bg-surface-raised shadow-[var(--shadow-soft)]"
          >
            {filtered.map((item, index) => {
              const isActive = index === activeIndex;
              return (
                <li key={item} id={`${listboxId}-${index}`} role="option" aria-selected={isActive}>
                  <button
                    type="button"
                    onMouseDown={(event) => event.preventDefault()}
                    onMouseEnter={() => setActiveIndex(index)}
                    onClick={() => chooseSuggestion(item)}
                    className={`w-full px-3 py-1.5 text-left text-xs ${
                      isActive
                        ? "bg-teal-soft/70 text-ink"
                        : "text-ink-muted hover:bg-teal-soft/50 hover:text-ink"
                    }`}
                  >
                    {item}
                  </button>
                </li>
              );
            })}
          </ul>
        ) : null}
      </div>
    </FormField>
  );
}

function signSymbol(sign: Sign): string {
  return sign === 1 ? "+" : sign === -1 ? "−" : "·";
}

function TotalFormulaField({
  value,
  onChange,
  disabled,
}: {
  value: TotalFormula;
  onChange: (value: TotalFormula) => void;
  disabled?: boolean;
}) {
  const s = useMessages().suppliers;
  const rows: { key: keyof TotalFormula; label: string }[] = [
    { key: "discount_sign", label: s.totalFormulaDiscount },
    { key: "retention_sign", label: s.totalFormulaRetention },
    { key: "iva_sign", label: s.totalFormulaIva },
  ];
  const preview = s.totalFormulaPreview
    .replace("{discount}", signSymbol(value.discount_sign))
    .replace("{retention}", signSymbol(value.retention_sign))
    .replace("{iva}", signSymbol(value.iva_sign));
  return (
    <FormField label={s.totalFormula} description={s.totalFormulaHelp}>
      <div className="grid grid-cols-3 gap-2">
        {rows.map((row) => (
          <label key={row.key} className="flex flex-col gap-1 text-xs text-ink-muted">
            <span>{row.label}</span>
            <select
              value={String(value[row.key])}
              disabled={disabled}
              className="border border-line px-2 py-1.5 text-sm text-ink"
              onChange={(event) => onChange({ ...value, [row.key]: Number(event.target.value) as Sign })}
            >
              <option value="-1">{s.totalFormulaSubtract}</option>
              <option value="0">{s.totalFormulaIgnore}</option>
              <option value="1">{s.totalFormulaAdd}</option>
            </select>
          </label>
        ))}
      </div>
      <p className="mt-1 font-mono text-xs text-ink-muted">{preview}</p>
    </FormField>
  );
}

function blankContact(isPrimary: boolean): ContactDraft {
  return {
    key: crypto.randomUUID(),
    name: "",
    phone: "",
    email: "",
    webpage: "",
    is_primary: isPrimary,
  };
}

function draftsFromSupplier(supplier: Supplier): ContactDraft[] {
  return supplier.contacts.map((contact) => ({
    key: crypto.randomUUID(),
    name: contact.name ?? "",
    phone: contact.phone ?? "",
    email: contact.email ?? "",
    webpage: contact.webpage ?? "",
    is_primary: contact.is_primary,
  }));
}

function toContactPayload(rows: ContactDraft[]): SupplierContact[] {
  const filled = rows
    .map((row) => ({
      name: row.name.trim() || null,
      phone: row.phone.trim() || null,
      email: row.email.trim() || null,
      webpage: row.webpage.trim() || null,
      is_primary: row.is_primary,
    }))
    .filter((row) => row.name || row.phone || row.email || row.webpage);
  if (filled.length > 0 && !filled.some((row) => row.is_primary)) {
    filled[0] = { ...filled[0], is_primary: true };
  }
  return filled;
}

function setMain(rows: ContactDraft[], key: string): ContactDraft[] {
  return rows.map((row) => ({ ...row, is_primary: row.key === key }));
}

function removeContact(rows: ContactDraft[], key: string): ContactDraft[] {
  const next = rows.filter((row) => row.key !== key);
  if (next.length > 0 && !next.some((row) => row.is_primary)) {
    next[0] = { ...next[0], is_primary: true };
  }
  return next;
}

function ContactEditor({
  rows,
  radioName,
  onChange,
}: {
  rows: ContactDraft[];
  radioName: string;
  onChange: (rows: ContactDraft[]) => void;
}) {
  const s = useMessages().suppliers;
  return (
    <div className="space-y-3">
      <div className="space-y-1.5">
        <p className="font-semibold tracking-tight text-balance">{s.contacts}</p>
        <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">{s.contactsHelp}</p>
      </div>
      {rows.length === 0 ? (
        <div className="space-y-2 rounded border border-dashed border-line bg-surface-raised/40 px-3 py-3">
          <button
            type="button"
            className="text-sm text-teal underline underline-offset-2"
            onClick={() => onChange([blankContact(true)])}
          >
            {s.addContact}
          </button>
        </div>
      ) : (
        <>
          {rows.map((row) => (
            <div
              key={row.key}
              className="space-y-3 rounded-sm border border-line bg-surface-raised/50 p-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="inline-flex items-center gap-2 text-sm">
                  <input
                    type="radio"
                    name={radioName}
                    checked={row.is_primary}
                    onChange={() => onChange(setMain(rows, row.key))}
                  />
                  {s.mainContact}
                </label>
                <button
                  type="button"
                  className="text-xs text-teal underline underline-offset-2"
                  onClick={() => onChange(removeContact(rows, row.key))}
                >
                  {s.removeContact}
                </button>
              </div>
              <div className="grid sm:grid-cols-2 gap-4">
                <FormField label={s.contactName} description={s.contactNameHelp}>
                  <input
                    value={row.name}
                    placeholder={s.contactName}
                    className="w-full border border-line px-2.5 py-2"
                    onChange={(event) =>
                      onChange(
                        rows.map((item) =>
                          item.key === row.key ? { ...item, name: event.target.value } : item,
                        ),
                      )
                    }
                  />
                </FormField>
                <FormField label={s.phone} description={s.phoneHelp}>
                  <input
                    value={row.phone}
                    placeholder={s.phone}
                    className="w-full border border-line px-2.5 py-2"
                    onChange={(event) =>
                      onChange(
                        rows.map((item) =>
                          item.key === row.key ? { ...item, phone: event.target.value } : item,
                        ),
                      )
                    }
                  />
                </FormField>
                <FormField label={s.email} description={s.emailHelp}>
                  <input
                    type="email"
                    value={row.email}
                    placeholder={s.email}
                    className="w-full border border-line px-2.5 py-2"
                    onChange={(event) =>
                      onChange(
                        rows.map((item) =>
                          item.key === row.key ? { ...item, email: event.target.value } : item,
                        ),
                      )
                    }
                  />
                </FormField>
                <FormField label={s.webpage} description={s.webpageHelp}>
                  <input
                    value={row.webpage}
                    placeholder={s.webpagePlaceholder}
                    className="w-full border border-line px-2.5 py-2"
                    onChange={(event) =>
                      onChange(
                        rows.map((item) =>
                          item.key === row.key ? { ...item, webpage: event.target.value } : item,
                        ),
                      )
                    }
                  />
                </FormField>
              </div>
            </div>
          ))}
          <button
            type="button"
            className="text-sm text-teal underline underline-offset-2"
            onClick={() => onChange([...rows, blankContact(false)])}
          >
            {s.addContact}
          </button>
        </>
      )}
    </div>
  );
}

function ContactChannels({ contact }: { contact: SupplierContact }) {
  const linkClass = "text-teal hover:underline underline-offset-2";
  return (
    <p className="flex flex-wrap gap-x-3 gap-y-1 text-sm">
      {contact.name ? <span className="text-ink">{contact.name}</span> : null}
      {contact.phone ? (
        <a href={`tel:${contact.phone}`} className={linkClass}>
          {contact.phone}
        </a>
      ) : null}
      {contact.email ? (
        <a href={`mailto:${contact.email}`} className={linkClass}>
          {contact.email}
        </a>
      ) : null}
      {contact.webpage ? (
        <a
          href={contact.webpage}
          target="_blank"
          rel="noreferrer"
          className={`${linkClass} break-all`}
        >
          {contact.webpage}
        </a>
      ) : null}
    </p>
  );
}

function RegisterSupplierForm({
  types,
  industries,
  onRegistered,
  onDuplicate,
  onError,
}: {
  types: IdentifierType[];
  industries: readonly string[];
  onRegistered: (created: Supplier) => void;
  onDuplicate: () => void;
  onError: (err: unknown) => void;
}) {
  const t = useMessages();
  const s = t.suppliers;
  const c = t.common;
  const [identification, setIdentification] = useState("");
  const [identifierTypeId, setIdentifierTypeId] = useState("");
  const [numberError, setNumberError] = useState<string | null>(null);
  const [industry, setIndustry] = useState("");
  const [totalFormula, setTotalFormula] = useState<TotalFormula>(DEFAULT_TOTAL_FORMULA);
  const [contacts, setContacts] = useState<ContactDraft[]>([]);
  const selectedType = types.find((type) => type.id === identifierTypeId)?.data_type;

  const createMutation = useMutation({
    mutationFn: idempotentMutation<
      { formEl: HTMLFormElement; customCode: string; body: Record<string, unknown> },
      Supplier
    >(async ({ customCode, body }, idempotencyKey) => {
      const created = await apiFetch<Supplier>("procurement/suppliers", {
        method: "POST",
        idempotencyKey,
        body,
      });
      if (customCode) await saveCustomCode("supplier", created.id, customCode);
      return created;
    }),
    onSuccess: (created, { formEl }) => {
      formEl.reset();
      setIdentification("");
      setIdentifierTypeId("");
      setIndustry("");
      setTotalFormula(DEFAULT_TOTAL_FORMULA);
      setContacts([]);
      onRegistered(created);
    },
    onError: (err) => {
      if (err instanceof ApiClientError && err.errorCode === "INVALID_SUPPLIER_IDENTIFICATION_NUMBER") {
        const kind = typeof err.details.data_type === "string" ? err.details.data_type : selectedType;
        setNumberError(numberRule(kind, s) ?? s.identificationNumberHelp);
        return;
      }
      if (err instanceof ApiClientError && err.errorCode === "DUPLICATE_SUPPLIER_CODE") {
        onDuplicate();
        return;
      }
      onError(err);
    },
  });

  function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const issue = identificationNumberIssue(identification, selectedType);
    if (issue) {
      setNumberError(numberRule(issue, s) ?? s.identificationNumberHelp);
      return;
    }
    setNumberError(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const customCode = String(form.get("custom_code") || "").trim();
    createMutation.mutate({
      formEl,
      customCode,
      body: {
        name: String(form.get("name")),
        identification_number: identification.trim() || null,
        identifier_type_id: identifierTypeId || null,
        industry: industry.trim() || null,
        contacts: toContactPayload(contacts),
        receipt_total_formula: totalFormula,
      },
    });
  }

  return (
    <form onSubmit={onCreate} className="space-y-5 vp-panel">
      <div className="space-y-1.5">
        <p className="font-semibold tracking-tight text-balance">{s.register}</p>
        <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">{s.registerHelp}</p>
      </div>
      <div className="grid sm:grid-cols-2 gap-4">
        <CustomCodeField />
        <FormField label={c.name} description={c.nameHelp}>
          <input
            name="name"
            required
            placeholder={s.namePlaceholder}
            className="w-full border border-line px-2.5 py-2"
          />
        </FormField>
        <IdentifierTypeField
          value={identifierTypeId}
          types={types}
          onChange={(next) => {
            setNumberError(null);
            setIdentifierTypeId(next);
          }}
        />
        <IdentificationNumberField
          value={identification}
          dataType={selectedType}
          error={numberError}
          onChange={(next) => {
            setNumberError(null);
            setIdentification(next);
          }}
        />
        <IndustryField value={industry} onChange={setIndustry} suggestions={industries} />
        <TotalFormulaField value={totalFormula} onChange={setTotalFormula} />
      </div>
      <ContactEditor rows={contacts} radioName="create-main-contact" onChange={setContacts} />
      <button
        type="submit"
        disabled={createMutation.isPending}
        className="vp-btn-primary px-4 py-2 text-sm disabled:opacity-50"
      >
        {s.register}
      </button>
    </form>
  );
}

function SupplierDetailsEditor({
  supplier,
  types,
  industries,
  busy,
  onSave,
}: {
  supplier: Supplier;
  types: IdentifierType[];
  industries: readonly string[];
  busy: boolean;
  onSave: (body: {
    name: string;
    identification_number: string;
    identifier_type_id: string | null;
    industry: string;
    contacts: SupplierContact[];
    receipt_total_formula: TotalFormula;
  }) => void;
}) {
  const t = useMessages();
  const s = t.suppliers;
  const c = t.common;
  const [name, setName] = useState(supplier.name);
  const [identification, setIdentification] = useState(supplier.identification_number ?? "");
  const [identifierTypeId, setIdentifierTypeId] = useState(supplier.identifier_type_id ?? "");
  const [numberError, setNumberError] = useState<string | null>(null);
  const [industry, setIndustry] = useState(supplier.industry ?? "");
  const [totalFormula, setTotalFormula] = useState<TotalFormula>(
    supplier.receipt_total_formula ?? DEFAULT_TOTAL_FORMULA,
  );
  const [contacts, setContacts] = useState<ContactDraft[]>(() => draftsFromSupplier(supplier));
  const selectedType = types.find((type) => type.id === identifierTypeId)?.data_type;
  const nameTrimmed = name.trim();

  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (!nameTrimmed) return;
        const issue = identificationNumberIssue(identification, selectedType);
        if (issue) {
          setNumberError(numberRule(issue, s) ?? s.identificationNumberHelp);
          return;
        }
        setNumberError(null);
        onSave({
          name: nameTrimmed,
          identification_number: identification.trim(),
          identifier_type_id: identifierTypeId || null,
          industry: industry.trim(),
          contacts: toContactPayload(contacts),
          receipt_total_formula: totalFormula,
        });
      }}
    >
      <FormField label={c.name} description={c.nameHelp}>
        <input
          type="text"
          name="name"
          required
          maxLength={255}
          className="vp-input w-full px-2 py-1.5 text-sm"
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder={s.namePlaceholder}
          disabled={busy}
        />
      </FormField>
      <IdentifierTypeField
        value={identifierTypeId}
        types={types}
        onChange={(next) => {
          setNumberError(null);
          setIdentifierTypeId(next);
        }}
      />
      <IdentificationNumberField
        value={identification}
        dataType={selectedType}
        error={numberError}
        onChange={(next) => {
          setNumberError(null);
          setIdentification(next);
        }}
      />
      <IndustryField value={industry} onChange={setIndustry} suggestions={industries} />
      <TotalFormulaField value={totalFormula} onChange={setTotalFormula} disabled={busy} />
      <ContactEditor rows={contacts} radioName={`edit-main-contact-${supplier.id}`} onChange={setContacts} />
      <button
        type="submit"
        disabled={busy || !nameTrimmed}
        className="vp-btn-primary px-4 py-2 text-sm disabled:opacity-50"
      >
        {c.save}
      </button>
    </form>
  );
}

export default function SuppliersPage() {
  const { auth, settings } = useSelectedBin();
  const t = useMessages();
  const { locale } = useLocale();
  const s = t.suppliers;
  const c = t.common;
  const tablePrefsLabels = t.tablePrefs;
  const tablePaginationLabels = t.tablePagination;
  const access = moduleAccessDecision(MODULE_ACCESS.suppliers, auth, settings);

  const supplierColumns = useMemo<TableColumnDef[]>(
    () => [
      { id: "name", label: c.name, defaultOrder: 0, dataType: "text" },
      { id: "code", label: c.code, defaultOrder: 1, dataType: "text" },
      { id: "identification", label: s.identificationNumber, defaultOrder: 2, dataType: "text" },
      { id: "industry", label: s.industry, defaultOrder: 3, dataType: "text" },
      { id: "contact", label: s.mainContact, defaultOrder: 4, dataType: "text" },
      { id: "status", label: c.status, defaultOrder: 5, dataType: "boolean" },
      { id: "actions", label: "", pinned: "last", sortable: false, filterable: false },
    ],
    [c.code, c.name, c.status, s.identificationNumber, s.industry, s.mainContact],
  );

  const supplierPrefs = useTablePrefs("suppliers.list", supplierColumns, {
    userId: auth.user_id,
  });

  const queryClient = useQueryClient();
  const queryKeys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const suppliersResource = useMemo(() => queryKeys.resource("suppliers"), [queryKeys]);
  const [actionError, setActionError] = useState<{ title: string; guidance: string } | null>(null);
  const [feedback, setFeedback] = useState<FormFeedback | null>(null);
  const [registration, setRegistration] = useState<RegistrationConfirm | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const supplierCustomCodes = useCustomCodes("supplier");

  const suppliersQuery = useQuery({
    queryKey: useMemo(() => suppliersResource.list(), [suppliersResource]),
    enabled: access === "allowed",
    queryFn: async () => {
      const data = await apiFetch<{
        items: Supplier[];
        industries?: string[];
        identifier_types?: IdentifierType[];
      }>("procurement/suppliers", {
        searchParams: { limit: "200", profile: "true" },
      });
      return {
        industries: data.industries ?? [],
        identifierTypes: (data.identifier_types ?? []).map((type) => ({
          ...type,
          name_es: type.name_es ?? null,
        })),
        suppliers: (data.items ?? []).map((item) => ({
          ...item,
          identification_number: item.identification_number ?? null,
          identifier_type_id: item.identifier_type_id ?? null,
          identifier_type_name: item.identifier_type_name ?? null,
          identifier_type_name_es: item.identifier_type_name_es ?? null,
          industry: item.industry ?? null,
          contacts: item.contacts ?? [],
        })),
      };
    },
  });

  const suppliers = suppliersQuery.data?.suppliers ?? EMPTY_SUPPLIERS;
  const industries = suppliersQuery.data?.industries ?? EMPTY_INDUSTRIES;
  const identifierTypes = suppliersQuery.data?.identifierTypes ?? EMPTY_IDENTIFIER_TYPES;
  const listRefreshing = suppliersQuery.isFetching;
  const error =
    actionError ?? (suppliersQuery.error ? formatApiError(suppliersQuery.error) : null);

  const sortedSuppliers = useMemo(
    () =>
      supplierPrefs.filterAndSortRows(
        suppliers,
        (supplier, columnId) => {
          switch (columnId) {
            case "name":
              return supplier.name;
            case "code":
              return supplier.code;
            case "identification": {
              const typeLabel = supplierTypeLabel(supplier, locale) ?? "";
              return `${typeLabel} ${supplier.identification_number ?? ""}`.trim();
            }
            case "industry":
              return supplier.industry ?? "";
            case "contact": {
              const primary =
                supplier.contacts.find((contact) => contact.is_primary) ?? supplier.contacts[0];
              if (!primary) return "";
              return [primary.name, primary.phone, primary.email, primary.webpage]
                .filter(Boolean)
                .join(" ");
            }
            case "status":
              return supplier.is_active ? 0 : 1;
            default:
              return "";
          }
        },
        (supplier, columnId) => {
          switch (columnId) {
            case "name":
              return supplier.name;
            case "code":
              return supplier.code;
            case "identification": {
              const typeLabel = supplierTypeLabel(supplier, locale) ?? "";
              return `${typeLabel} ${supplier.identification_number ?? ""}`.trim();
            }
            case "industry":
              return supplier.industry ?? "";
            case "contact": {
              const primary =
                supplier.contacts.find((contact) => contact.is_primary) ?? supplier.contacts[0];
              if (!primary) return "";
              return [primary.name, primary.phone, primary.email, primary.webpage]
                .filter(Boolean)
                .join(" ");
            }
            case "status":
              return supplier.is_active;
            default:
              return "";
          }
        },
      ),
    [locale, supplierPrefs, suppliers],
  );

  const supplierPaging = usePagedList(sortedSuppliers, supplierPrefs.pageSize);
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const tab = resolveSupplierTab(searchParams.get("tab"));
  const focusSupplierId = searchParams.get("supplier_id")?.trim() || null;
  const focusedSupplierRef = useRef<string | null>(null);

  const tabClass = (active: boolean) =>
    `min-h-11 px-3 py-2 text-sm border-b-2 -mb-px transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal ${
      active
        ? "border-teal text-teal-deep font-semibold"
        : "border-transparent text-ink-muted hover:text-ink hover:bg-teal-soft/50"
    }`;

  function setTab(next: SupplierTab) {
    const params = new URLSearchParams(searchParams.toString());
    if (next === "browse") params.delete("tab");
    else params.set("tab", "create");
    if (next === "create") {
      params.delete("supplier_id");
      setEditingId(null);
      setRegistration(null);
    }
    const qs = params.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }

  useEffect(() => {
    if (!focusSupplierId || suppliers.length === 0) return;
    if (focusedSupplierRef.current === focusSupplierId) return;
    const idx = sortedSuppliers.findIndex((supplier) => supplier.id === focusSupplierId);
    if (idx < 0) return;
    focusedSupplierRef.current = focusSupplierId;
    if (tab !== "browse") {
      const params = new URLSearchParams(searchParams.toString());
      params.delete("tab");
      const qs = params.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    }
    const pageSize = Math.max(1, supplierPrefs.pageSize);
    supplierPaging.setPageIndex(Math.floor(idx / pageSize));
    setEditingId(focusSupplierId);
  }, [
    focusSupplierId,
    pathname,
    router,
    searchParams,
    sortedSuppliers,
    supplierPaging,
    supplierPrefs.pageSize,
    suppliers.length,
    tab,
  ]);

  useEffect(() => {
    if (access !== "allowed") return;
    void supplierCustomCodes.reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- supplierCustomCodes.reload is recreated each render
  }, [access]);

  const saveDetailsMutation = useMutation({
    mutationFn: idempotentMutation<
      {
        supplier: Supplier;
        body: {
          name: string;
          identification_number: string;
          identifier_type_id: string | null;
          industry: string;
          contacts: SupplierContact[];
          receipt_total_formula: TotalFormula;
        };
      },
      unknown
    >(({ supplier, body }, idempotencyKey) =>
      apiFetch(`procurement/suppliers/${supplier.id}`, {
        method: "PATCH",
        idempotencyKey,
        body,
      }),
    ),
    onSuccess: () => {
      setEditingId(null);
      setFeedback({ tone: "ok", text: s.updated });
      void queryClient.invalidateQueries({ queryKey: suppliersResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  const deleteSupplierMutation = useMutation({
    mutationFn: idempotentMutation<Supplier, unknown>((supplier, idempotencyKey) =>
      apiFetch(`procurement/suppliers/${supplier.id}`, {
        method: "DELETE",
        idempotencyKey,
      }),
    ),
    onSuccess: () => {
      setEditingId(null);
      setFeedback({ tone: "ok", text: s.deleted });
      void queryClient.invalidateQueries({ queryKey: suppliersResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  const busyId = saveDetailsMutation.isPending
    ? saveDetailsMutation.variables.supplier.id
    : deleteSupplierMutation.isPending
      ? deleteSupplierMutation.variables.id
      : null;

  if (access !== "allowed") {
    return (
      <div className="max-w-xl">
        <ErrorPanel title={s.accessDeniedTitle} guidance={s.accessDeniedGuidance} />
      </div>
    );
  }

  function onRegistered(created: Supplier) {
    setActionError(null);
    setFeedback(null);
    setRegistration({
      code: created.code,
      name: created.name,
      identification_number: created.identification_number ?? null,
      identifier_type_name: created.identifier_type_name ?? null,
      identifier_type_name_es: created.identifier_type_name_es ?? null,
      industry: created.industry ?? null,
    });
    void queryClient.invalidateQueries({ queryKey: suppliersResource.all });
  }

  function saveDetails(
    supplier: Supplier,
    body: {
      name: string;
      identification_number: string;
      identifier_type_id: string | null;
      industry: string;
      contacts: SupplierContact[];
      receipt_total_formula: TotalFormula;
    },
  ) {
    setActionError(null);
    setRegistration(null);
    saveDetailsMutation.mutate({ supplier, body });
  }

  function deleteSupplier(supplier: Supplier) {
    const label = `${supplier.code} — ${supplier.name}`;
    if (!window.confirm(s.confirmDelete.replace("{label}", label))) return;
    setActionError(null);
    setRegistration(null);
    deleteSupplierMutation.mutate(supplier);
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header className="space-y-1.5">
        <ModuleTitle title={s.title} helpSlug="suppliers" />
        <p className="text-ink-muted text-pretty leading-relaxed max-w-prose">{s.subtitle}</p>
      </header>

      <div className="flex gap-1 border-b border-line" role="tablist" aria-label={s.title}>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "create"}
          className={tabClass(tab === "create")}
          onClick={() => setTab("create")}
        >
          {s.tabCreate}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "browse"}
          className={tabClass(tab === "browse")}
          onClick={() => setTab("browse")}
        >
          {s.tabBrowse}
        </button>
      </div>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {tab === "create" && registration ? (
        <div role="status" className="vp-panel space-y-2">
          <p className="font-semibold tracking-tight vp-success">{s.created}</p>
          <ul className="space-y-1 text-sm text-ink">
            <li>
              <span className="text-ink-muted">{c.code}: </span>
              <span className="code">{registration.code}</span>
            </li>
            <li>
              <span className="text-ink-muted">{c.name}: </span>
              {registration.name}
            </li>
            {registration.identifier_type_name ||
            registration.identifier_type_name_es ||
            registration.identification_number ? (
              <li>
                <span className="text-ink-muted">{s.identificationNumber}: </span>
                {(() => {
                  const label = supplierTypeLabel(registration, locale);
                  return label ? `${label} ` : null;
                })()}
                {registration.identification_number}
              </li>
            ) : null}
            {registration.industry ? (
              <li>
                <span className="text-ink-muted">{s.industry}: </span>
                {registration.industry}
              </li>
            ) : null}
          </ul>
        </div>
      ) : null}
      {feedback ? <FeedbackFlash tone={feedback.tone} text={feedback.text} /> : null}

      {tab === "create" ? (
        <RegisterSupplierForm
          types={identifierTypes}
          industries={industries}
          onRegistered={onRegistered}
          onDuplicate={() => {
            setActionError(null);
            setRegistration(null);
            setFeedback({ tone: "exists", text: s.exists });
          }}
          onError={(err) => {
            setFeedback(null);
            setRegistration(null);
            setActionError(formatApiError(err));
          }}
        />
      ) : (
      <PrefsTablePanel
        title={s.listHeading}
        prefs={supplierPrefs}
        prefsLabels={tablePrefsLabels}
        showPrefs={suppliers.length > 0}
        refresh={{
          label: c.refresh,
          busyLabel: c.refreshing,
          busy: listRefreshing,
          onClick: () => void suppliersQuery.refetch(),
        }}
      >
        <PrefsTable
          prefs={supplierPrefs}
          rows={supplierPaging.pageRows}
          getRowKey={(supplier) => supplier.id}
          empty={
            <div className="space-y-3">
              <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">{s.empty}</p>
              <button type="button" className="vp-btn-primary px-4 py-2 text-sm" onClick={() => setTab("create")}>
                {s.emptyCta}
              </button>
            </div>
          }
          renderCell={() => null}
          renderBody={({ columns, rows }) =>
            rows.map((supplier) => {
                    const rowBusy = busyId === supplier.id;
                    const editing = editingId === supplier.id;
                    const colSpan = columns.length;
                    const typeLabel = supplierTypeLabel(supplier, locale);
                    const primaryContact =
                      supplier.contacts.find((contact) => contact.is_primary) ??
                      supplier.contacts[0];
                    return (
                      <Fragment key={supplier.id}>
                        <tr className="vp-prefs-row align-top">
                          {columns.map((col) => {
                            if (col.id === "name") {
                              return (
                                <td key={col.id} className="vp-prefs-td">
                                  <p className="font-medium text-ink flex flex-wrap items-center gap-2">
                                    <span>{supplier.name}</span>
                                    {!supplier.is_active ? (
                                      <span className="text-xs font-semibold uppercase tracking-wide text-block">
                                        {s.inactiveBadge}
                                      </span>
                                    ) : null}
                                  </p>
                                  <AuditStamp
                                    author={supplier.author_display_name || supplier.author_email}
                                    createdAt={supplier.created_at}
                                  />
                                </td>
                              );
                            }
                            if (col.id === "code") {
                              return (
                                <td key={col.id} className="vp-prefs-td">
                                  <span className="code text-xs text-ink-muted">{supplier.code}</span>
                                  {supplierCustomCodes.codes[supplier.id] ? (
                                    <span className="mt-0.5 block text-xs text-ink break-words">
                                      {supplierCustomCodes.codes[supplier.id]}
                                    </span>
                                  ) : null}
                                </td>
                              );
                            }
                            if (col.id === "identification") {
                              const hasId =
                                typeLabel || supplier.identification_number;
                              return (
                                <td key={col.id} className="vp-prefs-td text-ink-muted">
                                  {hasId ? (
                                    <span className="text-ink">
                                      {typeLabel ? `${typeLabel} ` : null}
                                      {supplier.identification_number}
                                    </span>
                                  ) : (
                                    "—"
                                  )}
                                </td>
                              );
                            }
                            if (col.id === "industry") {
                              return (
                                <td key={col.id} className="vp-prefs-td text-ink-muted">
                                  {supplier.industry || "—"}
                                </td>
                              );
                            }
                            if (col.id === "contact") {
                              return (
                                <td key={col.id} className="vp-prefs-td">
                                  {primaryContact ? (
                                    <ContactChannels contact={primaryContact} />
                                  ) : (
                                    <span className="text-ink-muted">—</span>
                                  )}
                                </td>
                              );
                            }
                            if (col.id === "status") {
                              return (
                                <td key={col.id} className="vp-prefs-td text-xs text-ink-muted">
                                  {supplier.is_active ? c.active : c.inactive}
                                </td>
                              );
                            }
                            if (col.id === "actions") {
                              return (
                                <td key={col.id} className="vp-prefs-td">
                                  <div className="flex flex-nowrap items-center justify-end gap-2">
                                    <button
                                      type="button"
                                      className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border text-ink transition-colors disabled:opacity-40 ${
                                        editing
                                          ? "border-teal bg-teal/10 text-teal-deep"
                                          : "border-line/80 bg-surface-raised/70 hover:bg-teal-soft/70"
                                      }`}
                                      aria-expanded={editing}
                                      aria-label={s.actionEdit}
                                      title={s.actionEdit}
                                      disabled={rowBusy}
                                      onClick={() => {
                                        setActionError(null);
                                        setEditingId(editing ? null : supplier.id);
                                      }}
                                    >
                                      <PencilIcon className="h-4 w-4" />
                                    </button>
                                    <button
                                      type="button"
                                      className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-colors hover:bg-warn-soft/80 disabled:opacity-50"
                                      aria-label={s.actionDelete}
                                      title={s.actionDelete}
                                      disabled={rowBusy}
                                      onClick={() => void deleteSupplier(supplier)}
                                    >
                                      <TrashIcon className="h-4 w-4" />
                                    </button>
                                  </div>
                                </td>
                              );
                            }
                            return <td key={col.id} className="vp-prefs-td" />;
                          })}
                        </tr>
                        {editing ? (
                          <tr className="align-top bg-surface-sunken/55">
                            <td colSpan={colSpan} className="vp-prefs-td py-3">
                              <div className="rounded border border-line/90 bg-surface-raised/60 p-3.5">
                                <p className="font-semibold tracking-tight text-sm mb-3">
                                  {s.editDetails}
                                </p>
                                <div className="mb-3 max-w-sm space-y-1">
                                  <p className="text-xs text-ink-muted">{c.customCode}</p>
                                  <CustomCodeEditor
                                    key={`${supplier.id}:${supplierCustomCodes.codes[supplier.id] ?? ""}`}
                                    entity="supplier"
                                    entityId={supplier.id}
                                    value={supplierCustomCodes.codes[supplier.id]}
                                    onSaved={supplierCustomCodes.reload}
                                  />
                                </div>
                                <SupplierDetailsEditor
                                  key={supplier.id}
                                  supplier={supplier}
                                  types={identifierTypes}
                                  industries={industries}
                                  busy={rowBusy}
                                  onSave={(body) => void saveDetails(supplier, body)}
                                />
                              </div>
                            </td>
                          </tr>
                        ) : null}
                      </Fragment>
                    );
            })
          }
          pagination={{
            labels: tablePaginationLabels,
            pageIndex: supplierPaging.pageIndex,
            pageCount: supplierPaging.pageCount,
            total: supplierPaging.total,
            pageSize: supplierPaging.pageSize,
            onPageChange: supplierPaging.setPageIndex,
          }}
        />
      </PrefsTablePanel>
      )}
    </div>
  );
}
