"use client";

import { useId, useState } from "react";

import { FormField } from "@/components/FormField";

import {
  TAGS_INPUT_MAX_LENGTH,
  applyTagSuggestion,
  parseTagsInput,
  tagSuggestions,
  toggleTagInInput,
} from "./tags";

type Props = {
  label: string;
  description: string;
  placeholder: string;
  existingTagsLabel: string;
  defaultValue?: string;
  tenantTags: readonly string[];
};

/** Free-text `input[name="tags"]` with tenant tag chips and inline autocomplete. */
export function ProductTagsField({
  label,
  description,
  placeholder,
  existingTagsLabel,
  defaultValue = "",
  tenantTags,
}: Props) {
  const [value, setValue] = useState(defaultValue);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const listboxId = useId();

  const selected = new Set(parseTagsInput(value));
  const suggestions = tagSuggestions(value, tenantTags);
  const showMenu = open && suggestions.length > 0;

  function chooseSuggestion(tag: string) {
    setValue((prev) => applyTagSuggestion(prev, tag));
    setActiveIndex(-1);
  }

  return (
    <FormField label={label} description={description}>
      <div className="space-y-2">
        <div className="relative">
          <input
            name="tags"
            value={value}
            maxLength={TAGS_INPUT_MAX_LENGTH}
            placeholder={placeholder}
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            autoComplete="off"
            role="combobox"
            aria-expanded={showMenu}
            aria-controls={showMenu ? listboxId : undefined}
            aria-autocomplete="list"
            aria-activedescendant={
              showMenu && activeIndex >= 0 && suggestions[activeIndex]
                ? `${listboxId}-${activeIndex}`
                : undefined
            }
            onFocus={() => setOpen(true)}
            onBlur={() => {
              setOpen(false);
              setActiveIndex(-1);
            }}
            onChange={(event) => {
              setValue(event.target.value);
              setOpen(true);
              setActiveIndex(-1);
            }}
            onKeyDown={(event) => {
              if (!showMenu) return;
              if (event.key === "ArrowDown") {
                event.preventDefault();
                setActiveIndex((idx) => (idx + 1) % suggestions.length);
              } else if (event.key === "ArrowUp") {
                event.preventDefault();
                setActiveIndex((idx) => (idx <= 0 ? suggestions.length - 1 : idx - 1));
              } else if (event.key === "Escape") {
                setOpen(false);
                setActiveIndex(-1);
              } else if (event.key === "Enter" && activeIndex >= 0 && suggestions[activeIndex]) {
                event.preventDefault();
                chooseSuggestion(suggestions[activeIndex]);
              }
            }}
          />
          {showMenu ? (
            <ul
              id={listboxId}
              role="listbox"
              className="absolute left-0 right-0 z-20 mt-1 max-h-44 overflow-auto rounded-sm border border-line/80 bg-surface-raised shadow-[var(--shadow-soft)]"
            >
              {suggestions.map((tag, index) => {
                const isActive = index === activeIndex;
                return (
                  <li
                    key={tag}
                    id={`${listboxId}-${index}`}
                    role="option"
                    aria-selected={isActive}
                  >
                    <button
                      type="button"
                      onMouseDown={(event) => event.preventDefault()}
                      onMouseEnter={() => setActiveIndex(index)}
                      onClick={() => chooseSuggestion(tag)}
                      className={`w-full px-3 py-1.5 text-left text-xs ${
                        isActive ? "bg-teal-soft/70 text-ink" : "text-ink-muted hover:bg-teal-soft/50 hover:text-ink"
                      }`}
                    >
                      {tag}
                    </button>
                  </li>
                );
              })}
            </ul>
          ) : null}
        </div>
        {tenantTags.length > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs text-ink-muted">{existingTagsLabel}</span>
            {tenantTags.map((tag) => {
              const active = selected.has(tag);
              return (
                <button
                  key={tag}
                  type="button"
                  aria-pressed={active}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => setValue((prev) => toggleTagInInput(prev, tag))}
                  className={`rounded-sm border px-2 py-0.5 text-xs transition-colors ${
                    active
                      ? "border-teal/60 bg-teal-soft/60 text-teal-deep font-medium"
                      : "border-line bg-surface-raised/70 text-ink-muted hover:border-teal/50 hover:text-teal"
                  }`}
                >
                  {tag}
                </button>
              );
            })}
          </div>
        ) : null}
      </div>
    </FormField>
  );
}
