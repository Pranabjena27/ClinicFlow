import i18n, {
  changeAppLanguage,
  getStoredLanguage,
  saveLanguagePreference,
  SupportedLanguage,
} from '../i18n';
import en from '../locales/en.json';
import hi from '../locales/hi.json';
import orLocale from '../locales/or.json';

export { i18n, changeAppLanguage, getStoredLanguage, saveLanguagePreference };
export type { SupportedLanguage };

// Legacy convenience dictionary preserved for backward compatibility
export const translations = {
  en: {
    title: en.app.title,
    system_status: en.diagnostics.systemStatus,
    refresh: en.buttons.refresh,
    database: en.diagnostics.database,
    queue_engine: en.diagnostics.queueEngine,
    websocket: en.diagnostics.websocket,
  },
  hi: {
    title: hi.app.title,
    system_status: hi.diagnostics.systemStatus,
    refresh: hi.buttons.refresh,
    database: hi.diagnostics.database,
    queue_engine: hi.diagnostics.queueEngine,
    websocket: hi.diagnostics.websocket,
  },
  or: {
    title: orLocale.app.title,
    system_status: orLocale.diagnostics.systemStatus,
    refresh: orLocale.buttons.refresh,
    database: orLocale.diagnostics.database,
    queue_engine: orLocale.diagnostics.queueEngine,
    websocket: orLocale.diagnostics.websocket,
  },
} as const;

const INTL_LOCALE_MAP: Record<SupportedLanguage, string> = {
  en: 'en-IN',
  hi: 'hi-IN',
  or: 'or-IN',
};

function toDateObj(input: string | Date): Date {
  if (input instanceof Date) return input;
  if (/^\d{4}-\d{2}-\d{2}$/.test(input)) {
    return new Date(`${input}T00:00:00+05:30`);
  }
  return new Date(input);
}

/**
 * Formats clinic dates strictly in Asia/Kolkata timezone using the selected language locale.
 */
export function formatClinicDate(
  input: string | Date,
  lang: SupportedLanguage = (i18n.language as SupportedLanguage) || 'en'
): string {
  const d = toDateObj(input);
  if (Number.isNaN(d.getTime())) return String(input);
  return new Intl.DateTimeFormat(INTL_LOCALE_MAP[lang] || 'en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(d);
}

/**
 * Formats clinic time in Asia/Kolkata (IST).
 */
export function formatClinicTime(
  input: string | Date,
  lang: SupportedLanguage = (i18n.language as SupportedLanguage) || 'en'
): string {
  const d = toDateObj(input);
  if (Number.isNaN(d.getTime())) return String(input);
  return new Intl.DateTimeFormat(INTL_LOCALE_MAP[lang] || 'en-IN', {
    timeZone: 'Asia/Kolkata',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  }).format(d);
}

/**
 * Formats clinic date & time together in Asia/Kolkata (IST).
 */
export function formatClinicDateTime(
  input: string | Date,
  lang: SupportedLanguage = (i18n.language as SupportedLanguage) || 'en'
): string {
  const d = toDateObj(input);
  if (Number.isNaN(d.getTime())) return String(input);
  return new Intl.DateTimeFormat(INTL_LOCALE_MAP[lang] || 'en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  }).format(d);
}

/**
 * Formats numbers according to the active locale (en-IN / hi-IN / or-IN).
 */
export function formatLocaleNumber(
  value: number,
  lang: SupportedLanguage = (i18n.language as SupportedLanguage) || 'en',
  maximumFractionDigits = 1
): string {
  return new Intl.NumberFormat(INTL_LOCALE_MAP[lang] || 'en-IN', {
    maximumFractionDigits,
  }).format(value);
}

/**
 * Formats Indian Rupee consultation fees using locale rules.
 */
export function formatCurrencyINR(
  amount: number,
  lang: SupportedLanguage = (i18n.language as SupportedLanguage) || 'en'
): string {
  return new Intl.NumberFormat(INTL_LOCALE_MAP[lang] || 'en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(amount);
}
