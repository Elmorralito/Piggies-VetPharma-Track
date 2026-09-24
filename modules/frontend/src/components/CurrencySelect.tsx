"use client";

import { currencies, currencyLabel } from "@/data/reference";

type Props = {
  name?: string;
  defaultValue?: string;
  required?: boolean;
  className?: string;
  emptyLabel?: string;
};

/** Select from the combined geo.json currency catalog. */
export function CurrencySelect({
  name = "currency",
  defaultValue = "USD",
  required,
  className = "w-full border border-line px-2.5 py-2",
  emptyLabel,
}: Props) {
  return (
    <select
      name={name}
      defaultValue={defaultValue}
      required={required}
      className={className}
    >
      {emptyLabel ? <option value="">{emptyLabel}</option> : null}
      {currencies.map((currency) => (
        <option key={currency.code} value={currency.code}>
          {currencyLabel(currency)}
        </option>
      ))}
    </select>
  );
}
