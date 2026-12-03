import React from 'react';
import { useTranslation } from 'react-i18next';
import { Download, Wifi, WifiOff, RefreshCw } from 'lucide-react';
import { formatClinicDate, SupportedLanguage } from '../localization';
import { NotificationCenter } from '../components/common/NotificationCenter';
import { NetworkConnectionState } from '../hooks/usePWAInstallAndNetwork';

export interface AppHeaderProps {
  currentLanguage: SupportedLanguage;
  onLanguageChange: (lang: SupportedLanguage) => void;
  canInstall?: boolean;
  isInstalled?: boolean;
  onInstallClick?: () => void;
  networkState?: NetworkConnectionState;
}

export const AppHeader: React.FC<AppHeaderProps> = ({
  currentLanguage,
  onLanguageChange,
  canInstall = false,
  isInstalled = false,
  onInstallClick,
  networkState = 'online',
}) => {
  const { t } = useTranslation();
  const formattedToday = formatClinicDate(new Date(), currentLanguage);

  return (
    <header className="bg-white border-b border-slate-200 px-3 sm:px-6 py-3 flex flex-col lg:flex-row lg:items-center justify-between gap-3 sticky top-0 z-40 shadow-sm w-full max-w-full">
      <div className="flex items-center gap-3 min-w-0">
        <div className="w-10 h-10 shrink-0 rounded-xl bg-gradient-to-tr from-blue-600 to-teal-500 flex items-center justify-center font-bold text-white shadow-sm">
          <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.5" d="M12 4v16m8-8H4" />
          </svg>
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
            <h1 className="font-extrabold text-base sm:text-lg text-slate-900 tracking-tight">
              {t('app.brand')}
            </h1>
            <span className="text-[10px] sm:text-[11px] font-bold uppercase tracking-wider bg-blue-50 text-blue-700 border border-blue-200 px-2 py-0.5 rounded-full whitespace-nowrap">
              {t('app.badge')}
            </span>
          </div>
          <p className="text-[11px] sm:text-xs text-slate-500 break-words">
            {t('app.clinicSubtitle')} • {formattedToday}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 sm:gap-3">
        {/* Persisted Trilingual Language Selector */}
        <div
          role="group"
          aria-label={t('nav.language')}
          className="flex items-center bg-slate-100 rounded-xl p-1 border border-slate-200 text-xs font-semibold"
        >
          <button
            type="button"
            onClick={() => onLanguageChange('en')}
            aria-pressed={currentLanguage === 'en'}
            className={`min-h-[38px] px-2.5 sm:px-3 py-1.5 rounded-lg transition-all whitespace-nowrap ${
              currentLanguage === 'en'
                ? 'bg-white text-blue-700 shadow-sm font-bold'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            EN
          </button>
          <button
            type="button"
            onClick={() => onLanguageChange('hi')}
            aria-pressed={currentLanguage === 'hi'}
            className={`min-h-[38px] px-2.5 sm:px-3 py-1.5 rounded-lg transition-all whitespace-nowrap ${
              currentLanguage === 'hi'
                ? 'bg-white text-blue-700 shadow-sm font-bold'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            हिन्दी
          </button>
          <button
            type="button"
            onClick={() => onLanguageChange('or')}
            aria-pressed={currentLanguage === 'or'}
            className={`min-h-[38px] px-2.5 sm:px-3 py-1.5 rounded-lg transition-all whitespace-nowrap ${
              currentLanguage === 'or'
                ? 'bg-white text-blue-700 shadow-sm font-bold'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            ଓଡ଼ିଆ
          </button>
        </div>

        {/* PWA Install Trigger */}
        {canInstall && onInstallClick && (
          <button
            type="button"
            onClick={onInstallClick}
            className="min-h-[44px] px-3 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold flex items-center gap-1.5 shadow-sm transition-colors"
          >
            <Download className="w-4 h-4" />
            <span>{t('pwa.installApp')}</span>
          </button>
        )}
        {isInstalled && (
          <span className="min-h-[36px] px-2.5 py-1 rounded-lg bg-teal-50 text-teal-800 border border-teal-200 text-[11px] font-bold flex items-center">
            {t('pwa.installedBadge')}
          </span>
        )}

        {/* In-App Notification Center & Delivery Logs */}
        <NotificationCenter
          currentLanguage={currentLanguage}
          isOffline={networkState === 'offline'}
        />

        <div className="hidden sm:block h-6 w-px bg-slate-200" />

        <div
          data-testid="header-network-status"
          className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-xs font-medium ${
            networkState === 'offline'
              ? 'bg-amber-50 border-amber-200 text-amber-800'
              : networkState === 'reconnecting'
                ? 'bg-blue-50 border-blue-200 text-blue-700'
                : 'bg-emerald-50/70 border-emerald-200 text-emerald-800'
          }`}
        >
          {networkState === 'offline' ? (
            <WifiOff className="w-3.5 h-3.5 shrink-0" />
          ) : networkState === 'reconnecting' ? (
            <RefreshCw className="w-3.5 h-3.5 animate-spin shrink-0" />
          ) : (
            <Wifi className="w-3.5 h-3.5 shrink-0" />
          )}
          <span className="whitespace-nowrap">
            {networkState === 'offline'
              ? t('pwa.offline')
              : networkState === 'reconnecting'
                ? t('pwa.reconnecting')
                : t('app.allSystemsNormal')}
          </span>
        </div>
      </div>
    </header>
  );
};
