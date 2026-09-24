import geoJson from "@/data/reference/geo.json";
import languagesJson from "@/data/reference/languages.json";

export type Timezone = {
  id: string;
  name: string;
  abbreviation: string;
  utc_offset: string;
  dst_offset: string | null;
  region: string;
};

export type Currency = {
  code: string;
  name: string;
  symbol: string;
  decimal_digits: number;
  countries: string[];
};

export type CountryEntry = {
  name: string;
  code: string;
  capital: string;
  region: string;
  population: number;
  currency_code: string;
  currency: Currency | null;
  timezone_ids: string[];
  timezones: Timezone[];
};

export type Language = {
  code: string;
  name: string;
  native_name: string;
  family: string;
  speakers: number;
  direction: string;
};

/** Combined country → currency/timezone dictionary (+ indexed catalogs). */
export const geo = geoJson as {
  countries: Record<string, CountryEntry>;
  currencies: Record<string, Currency>;
  timezones: Record<string, Timezone>;
};

export const countriesByCode = geo.countries;
export const currenciesByCode = geo.currencies;
export const timezonesById = geo.timezones;

/** Sorted lists for selects. */
export const countries: CountryEntry[] = Object.values(countriesByCode).sort((a, b) =>
  a.name.localeCompare(b.name),
);
export const currencies: Currency[] = Object.values(currenciesByCode).sort((a, b) =>
  a.code.localeCompare(b.code),
);
export const timezones: Timezone[] = Object.values(timezonesById).sort((a, b) =>
  a.id.localeCompare(b.id),
);

export const languages = languagesJson.languages as Language[];

/** Product UI enables English + Spanish only. */
export const ENABLED_LANGUAGE_CODES = ["en", "es"] as const;

export const enabledLanguages = languages.filter((lang) =>
  (ENABLED_LANGUAGE_CODES as readonly string[]).includes(lang.code),
);

export function countryEntry(code: string): CountryEntry | undefined {
  return countriesByCode[code.trim().toUpperCase()];
}

export function timezonesForCountry(code: string): Timezone[] {
  return countryEntry(code)?.timezones ?? [];
}

export function currencyForCountry(code: string): Currency | null {
  return countryEntry(code)?.currency ?? null;
}

export function currencyLabel(currency: Currency): string {
  return `${currency.code} — ${currency.name} (${currency.symbol})`;
}

export function countryLabel(country: Pick<CountryEntry, "name" | "code">): string {
  return `${country.name} (${country.code})`;
}

export function timezoneLabel(tz: Timezone): string {
  return `${tz.id} — ${tz.name} (UTC${tz.utc_offset})`;
}
