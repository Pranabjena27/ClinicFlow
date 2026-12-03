import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import en from './locales/en.json';
import hi from './locales/hi.json';
import orLocale from './locales/or.json';

export type SupportedLanguage = 'en' | 'hi' | 'or';

const LANG_PREF_KEY = 'clinicflow_lang_pref';
const VALID_LANGS: SupportedLanguage[] = ['en', 'hi', 'or'];

function isSupportedLanguage(val: string | null | undefined): val is SupportedLanguage {
  return Boolean(val && VALID_LANGS.includes(val as SupportedLanguage));
}

export function getStoredLanguage(): SupportedLanguage {
  if (typeof window !== 'undefined') {
    const params = new URLSearchParams(window.location.search);
    const urlLang = params.get('lang');
    if (isSupportedLanguage(urlLang)) {
      return urlLang;
    }

    const cookieMatch = document.cookie
      .split('; ')
      .find((entry) => entry.startsWith(`${LANG_PREF_KEY}=`));
    if (cookieMatch) {
      const cookieVal = cookieMatch.split('=')[1];
      if (isSupportedLanguage(cookieVal)) {
        return cookieVal;
      }
    }

    try {
      const stored = window.localStorage.getItem(LANG_PREF_KEY);
      if (isSupportedLanguage(stored)) {
        return stored;
      }
    } catch {
      // Storage access restricted
    }
  }
  return 'en';
}

export function saveLanguagePreference(lang: SupportedLanguage): void {
  if (typeof document !== 'undefined') {
    document.documentElement.lang = lang;
    document.documentElement.dataset.lang = lang;
    document.cookie = `${LANG_PREF_KEY}=${lang}; Path=/; Max-Age=31536000; SameSite=Lax`;
  }
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(LANG_PREF_KEY, lang);
    } catch {
      // Storage access restricted
    }
  }
}

export function changeAppLanguage(lang: SupportedLanguage): Promise<void> {
  saveLanguagePreference(lang);
  return i18n.changeLanguage(lang).then(() => undefined);
}

const initialLanguage = getStoredLanguage();
if (typeof document !== 'undefined') {
  document.documentElement.lang = initialLanguage;
  document.documentElement.dataset.lang = initialLanguage;
}

if (!i18n.isInitialized) {
  i18n.use(initReactI18next).init({
    resources: {
      en: { translation: en },
      hi: { translation: hi },
      or: { translation: orLocale },
    },
    lng: initialLanguage,
    fallbackLng: 'en',
    interpolation: {
      escapeValue: false,
    },
  });
}

i18n.on('languageChanged', (lng: string) => {
  if (isSupportedLanguage(lng)) {
    saveLanguagePreference(lng);
  }
});

export default i18n;
