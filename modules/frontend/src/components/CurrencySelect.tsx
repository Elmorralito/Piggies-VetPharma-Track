"use client";


import { Select } from "@/components/Select";
import { currencies, currencyLabel } from "@/data/reference";

type Props = {
  name?: string;
  defaultValue?: string;
  value?: string;
  onChange?: (value: string) => void;
  ariaLabel?: string;
  required?: boolean;
  className?: string;
  emptyLabel?: string;
};

/** Select from the combined geo.json currency catalog. */
export function CurrencySelect({
  name = "currency",
  defaultValue = "USD",
  value,
  onChange,
  ariaLabel,
  required,
  className = "w-full border border-line px-2.5 py-2",
  emptyLabel,
}: Props) {
  return (
    <Select
      name={name}
      {...(value !== undefined ? { value } : { defaultValue })}
      onChange={onChange ? (event) => onChange(event.target.value) : undefined}
      aria-label={ariaLabel}
      required={required}
      className={className}
    >
      {emptyLabel ? <option value="">{emptyLabel}</option> : null}
      {currencies.map((currency) => (
        <option key={currency.code} value={currency.code}>
          {currencyLabel(currency)}
        </option>
      ))}
    </Select>
  );
}
