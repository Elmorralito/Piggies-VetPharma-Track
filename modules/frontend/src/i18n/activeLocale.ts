import { DEFAULT_LOCALE, type Locale } from "./locales.ts";
import { en_US, type MessageCatalog } from "./messages/en_US.ts";
import { es_LATAM } from "./messages/es_LATAM.ts";

const catalogs: Record<Locale, MessageCatalog> = {
  en_US,
  es_LATAM,
};

let activeMessages: MessageCatalog = en_US;
let activeLocale: Locale = DEFAULT_LOCALE;

export function getActiveMessages(): MessageCatalog {
  return activeMessages;
}

export function getActiveLocale(): Locale {
  return activeLocale;
}

/** Keep formatters aligned with the catalog under test or a locale switch. */
export function bindActiveLocale(locale: Locale): void {
  activeLocale = locale;
  activeMessages = catalogs[locale];
}

export { catalogs };
