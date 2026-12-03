import React, { useCallback, useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { WifiOff, RefreshCw } from 'lucide-react';
import { fetchSystemHealth, HealthCheckData } from './services/api';
import { AppHeader } from './layouts/AppHeader';
import { usePWAInstallAndNetwork } from './hooks/usePWAInstallAndNetwork';
import { Card } from './components/ui/Card';
import { Badge } from './components/ui/Badge';
import { Button } from './components/ui/Button';
import {
  changeAppLanguage,
  formatClinicDate,
  getStoredLanguage,
  SupportedLanguage,
} from './localization';
import { OwnerDashboard } from './owner';
import { DoctorDirectory } from './patient';
import { ReceptionDashboard } from './reception';
import { DoctorDashboard } from './doctor';
import { WaitingRoomTV } from './waiting-room';

type AppView = 'reception' | 'doctor-queue' | 'waiting-room' | 'patient' | 'owner' | 'diagnostics';

const VALID_VIEWS: AppView[] = [
  'reception',
  'doctor-queue',
  'waiting-room',
  'patient',
  'owner',
  'diagnostics',
];

function getInitialView(): AppView {
  if (typeof window !== 'undefined') {
    const viewParam = new URLSearchParams(window.location.search).get('view') as AppView | null;
    if (viewParam && VALID_VIEWS.includes(viewParam)) {
      return viewParam;
    }
  }
  return 'reception';
}

export const App: React.FC = () => {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [currentLang, setCurrentLang] = useState<SupportedLanguage>(getStoredLanguage);
  const [currentView, setCurrentView] = useState<AppView>(getInitialView);

  const handleReconnect = useCallback(async () => {
    await queryClient.invalidateQueries();
  }, [queryClient]);

  const {
    canInstall,
    isInstalled,
    promptInstall,
    networkState,
    isOffline,
    isReconnecting,
    triggerManualReconnect,
  } = usePWAInstallAndNetwork({ onReconnect: handleReconnect });

  useEffect(() => {
    if (i18n.language !== currentLang) {
      void changeAppLanguage(currentLang);
    }
  }, [currentLang, i18n.language]);

  const handleLanguageChange = (lang: SupportedLanguage) => {
    setCurrentLang(lang);
    void changeAppLanguage(lang);
  };

  const {
    data: healthResponse,
    refetch,
    isFetching,
  } = useQuery({
    queryKey: ['system-health'],
    queryFn: fetchSystemHealth,
    refetchInterval: 15000,
  });

  const healthData: HealthCheckData | undefined = healthResponse?.data;
  const formattedDate = formatClinicDate(new Date(), currentLang);

  return (
    <div className="min-h-screen w-full max-w-[100vw] bg-slate-50 text-slate-800 overflow-x-hidden">
      <AppHeader
        currentLanguage={currentLang}
        onLanguageChange={handleLanguageChange}
        canInstall={canInstall}
        isInstalled={isInstalled}
        onInstallClick={() => void promptInstall()}
        networkState={networkState}
      />

      {/* Offline / Reconnecting Banner */}
      {(isOffline || isReconnecting) && (
        <div
          role="status"
          aria-live="polite"
          data-testid="pwa-network-banner"
          className={`w-full px-3 sm:px-6 py-2.5 text-xs font-semibold flex flex-wrap items-center justify-between gap-2 border-b ${
            isOffline
              ? 'bg-amber-50 border-amber-200 text-amber-900'
              : 'bg-blue-50 border-blue-200 text-blue-900'
          }`}
        >
          <div className="flex items-center gap-2 min-w-0">
            {isOffline ? (
              <WifiOff className="w-4 h-4 shrink-0 text-amber-700" />
            ) : (
              <RefreshCw className="w-4 h-4 shrink-0 animate-spin text-blue-700" />
            )}
            <span className="break-words">
              {isOffline ? t('pwa.offlineBanner') : t('pwa.reconnectingBanner')}
            </span>
          </div>
          <button
            type="button"
            onClick={() => void triggerManualReconnect()}
            className="min-h-[44px] px-3 py-1.5 rounded-lg bg-white border border-slate-300 hover:bg-slate-50 text-slate-800 font-bold"
          >
            {t('pwa.retryConnection')}
          </button>
        </div>
      )}

      <main className="max-w-7xl w-full min-w-0 mx-auto p-3 sm:p-6 space-y-5 sm:space-y-6 overflow-x-hidden">
        {/* Navigation Mode Switcher */}
        <nav
          aria-label="Primary Workspace Navigation"
          className="bg-white p-2 rounded-2xl border border-slate-200/80 shadow-sm flex flex-wrap items-center justify-between gap-2 sm:gap-3"
        >
          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
            <button
              type="button"
              onClick={() => setCurrentView('reception')}
              className={`min-h-[44px] px-3 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-1.5 transition-all ${
                currentView === 'reception'
                  ? 'bg-purple-600 text-white shadow-md'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              <span aria-hidden="true">📋</span>
              <span>{t('nav.reception')}</span>
            </button>
            <button
              type="button"
              onClick={() => setCurrentView('doctor-queue')}
              className={`min-h-[44px] px-3 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-1.5 transition-all ${
                currentView === 'doctor-queue'
                  ? 'bg-blue-600 text-white shadow-md'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              <span aria-hidden="true">🩺</span>
              <span>{t('nav.doctor')}</span>
            </button>
            <button
              type="button"
              onClick={() => setCurrentView('waiting-room')}
              className={`min-h-[44px] px-3 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-1.5 transition-all ${
                currentView === 'waiting-room'
                  ? 'bg-indigo-600 text-white shadow-md'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              <span aria-hidden="true">📺</span>
              <span>{t('nav.waitingRoom')}</span>
            </button>
            <button
              type="button"
              onClick={() => setCurrentView('patient')}
              className={`min-h-[44px] px-3 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-1.5 transition-all ${
                currentView === 'patient'
                  ? 'bg-teal-600 text-white shadow-md'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              <span aria-hidden="true">🏥</span>
              <span>{t('nav.patient')}</span>
            </button>
            <button
              type="button"
              onClick={() => setCurrentView('owner')}
              className={`min-h-[44px] px-3 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-1.5 transition-all ${
                currentView === 'owner'
                  ? 'bg-sky-600 text-white shadow-md'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              <span aria-hidden="true">🏢</span>
              <span>{t('nav.owner')}</span>
            </button>
            <button
              type="button"
              onClick={() => setCurrentView('diagnostics')}
              className={`min-h-[44px] px-3 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-1.5 transition-all ${
                currentView === 'diagnostics'
                  ? 'bg-slate-800 text-white shadow-md'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              <span aria-hidden="true">⚙️</span>
              <span>{t('nav.diagnostics')}</span>
            </button>
          </div>

          <div className="flex items-center gap-2 px-3 py-1 bg-slate-100 rounded-lg text-[11px] font-mono text-slate-600">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span>{t('app.timezone')} • {formattedDate}</span>
          </div>
        </nav>

        {/* View 1: Complete Reception Desk */}
        {currentView === 'reception' && <ReceptionDashboard />}

        {/* View 2: Complete Doctor Dashboard */}
        {currentView === 'doctor-queue' && <DoctorDashboard />}

        {/* View 3: Waiting Room TV Display */}
        {currentView === 'waiting-room' && (
          <div className="rounded-2xl overflow-hidden shadow-2xl border border-slate-800">
            <WaitingRoomTV />
          </div>
        )}

        {/* View 4: Owner Dashboard */}
        {currentView === 'owner' && <OwnerDashboard currentLanguage={currentLang} />}

        {/* View 5: Patient Portal */}
        {currentView === 'patient' && <DoctorDirectory currentLanguage={currentLang} />}

        {/* View 6: System Diagnostics */}
        {currentView === 'diagnostics' && (
          <div className="space-y-6">
            <div className="bg-gradient-to-r from-blue-700 via-blue-600 to-teal-600 rounded-2xl p-6 sm:p-8 text-white shadow-lg flex flex-wrap items-center justify-between gap-6">
              <div className="space-y-2 max-w-2xl">
                <span className="inline-block bg-white/20 text-white font-bold text-xs px-3 py-1 rounded-full uppercase tracking-wider backdrop-blur-sm">
                  {t('app.heroBadge')}
                </span>
                <h2 className="text-2xl sm:text-3xl font-black tracking-tight">{t('app.title')}</h2>
                <p className="text-blue-100 text-sm leading-relaxed">{t('app.heroDescription')}</p>
              </div>
              <div className="bg-white/10 backdrop-blur-md rounded-xl p-4 border border-white/20 text-xs space-y-1.5 min-w-[220px]">
                <p className="text-blue-200 uppercase font-semibold text-[10px]">{t('app.timezone')}</p>
                <p className="font-bold text-white text-sm">{formattedDate}</p>
                <p className="text-blue-100 font-mono">Engine: FastAPI + React + i18next</p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h3 className="text-lg font-bold text-slate-900">{t('diagnostics.systemStatus')}</h3>
              </div>
              <Button
                variant="outline"
                onClick={() => refetch()}
                isLoading={isFetching}
                className="flex items-center gap-2 text-xs"
              >
                <span>⟳ {t('buttons.refresh')}</span>
              </Button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
              <Card
                title={t('diagnostics.database')}
                subtitle="ACID Persistence Tier"
                headerAction={
                  <Badge variant={healthData?.database.status === 'healthy' ? 'healthy' : 'down'}>
                    {healthData?.database.status === 'healthy' ? 'Connected' : 'Offline'}
                  </Badge>
                }
              >
                <div className="space-y-3">
                  <p className="text-xs text-slate-600 leading-relaxed">
                    {healthData?.database.details || 'Verifying database connection pool...'}
                  </p>
                </div>
              </Card>

              <Card
                title={t('diagnostics.queueEngine')}
                subtitle="Atomic Sequential Counters"
                headerAction={
                  <Badge
                    variant={
                      healthData?.components.queue_engine?.status === 'healthy'
                        ? 'healthy'
                        : healthData?.components.queue_engine?.status === 'degraded'
                        ? 'degraded'
                        : 'down'
                    }
                  >
                    {healthData?.components.queue_engine?.status || 'Active'}
                  </Badge>
                }
              >
                <div className="space-y-3">
                  <p className="text-xs text-slate-600 leading-relaxed">
                    {healthData?.components.queue_engine?.details || 'Doctor Queue Partitioning Active'}
                  </p>
                </div>
              </Card>

              <Card
                title={t('diagnostics.websocket')}
                subtitle="Live Snapshot Broadcasting"
                headerAction={
                  <Badge
                    variant={
                      healthData?.components.websocket_hub?.status === 'healthy'
                        ? 'healthy'
                        : healthData?.components.websocket_hub?.status === 'degraded'
                        ? 'degraded'
                        : 'down'
                    }
                  >
                    {healthData?.components.websocket_hub?.status || 'Active'}
                  </Badge>
                }
              >
                <div className="space-y-3">
                  <p className="text-xs text-slate-600 leading-relaxed">
                    {healthData?.components.websocket_hub?.details || 'WebSocket Hub ready'}
                  </p>
                </div>
              </Card>

              <Card
                title="Security & RBAC"
                subtitle="Server-Side Guard"
                headerAction={<Badge variant="healthy">Enforced</Badge>}
              >
                <div className="space-y-3">
                  <p className="text-xs text-slate-600 leading-relaxed">{t('auth.cookieSecurity')}</p>
                </div>
              </Card>
            </div>
          </div>
        )}
      </main>
    </div>
  );
};

export default App;
