import React, { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { BarChart3, Lock, LogIn, LogOut, Settings, ShieldCheck } from 'lucide-react';
import { SupportedLanguage } from '../localization';
import { extractApiErrorMessage } from '../services/api';
import { fetchCurrentUser, login, logout, UserProfile } from '../services/authApi';
import { OwnerReportsScreen } from './OwnerReportsScreen';
import { OwnerSettingsScreen } from './OwnerSettingsScreen';

export interface OwnerDashboardProps {
  currentLanguage: SupportedLanguage;
}

const PERMITTED_OWNER_ROLES = new Set(['OWNER', 'CLINIC_OWNER', 'SYSTEM_ADMIN', 'ADMIN']);

export const OwnerDashboard: React.FC<OwnerDashboardProps> = ({ currentLanguage }) => {
  const { t } = useTranslation();
  const [activeScreen, setActiveScreen] = useState<'reports' | 'settings'>('reports');
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [authChecked, setAuthChecked] = useState<boolean>(false);

  const [identifier, setIdentifier] = useState<string>('');
  const [password, setPassword] = useState<string>('');
  const [authLoading, setAuthLoading] = useState<boolean>(false);
  const [authError, setAuthError] = useState<string | null>(null);

  const loadSession = useCallback(async () => {
    const user = await fetchCurrentUser();
    setCurrentUser(user);
    setAuthChecked(true);
  }, []);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthLoading(true);
    setAuthError(null);
    try {
      const user = await login(identifier.trim(), password);
      setCurrentUser(user);
      setPassword('');
    } catch (err: unknown) {
      setAuthError(extractApiErrorMessage(err, 'Sign-in failed'));
    } finally {
      setAuthLoading(false);
    }
  };

  const handleSignOut = async () => {
    await logout();
    setCurrentUser(null);
  };

  if (!authChecked) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center text-sm text-slate-500">
        {t('auth.verifyingSession')}
      </div>
    );
  }

  if (!currentUser) {
    return (
      <div className="max-w-md mx-auto bg-white rounded-2xl border border-slate-200 shadow-sm p-8 space-y-6 my-6">
        <div className="text-center space-y-2">
          <div className="w-12 h-12 rounded-2xl bg-sky-50 border border-sky-200 text-sky-600 flex items-center justify-center mx-auto">
            <Lock className="w-6 h-6" />
          </div>
          <h2 className="text-xl font-bold text-slate-900">{t('auth.ownerTitle')}</h2>
          <p className="text-xs text-slate-500">{t('auth.ownerSubtitle')}</p>
        </div>

        {authError && (
          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-medium">
            {authError}
          </div>
        )}

        <form onSubmit={handleSignIn} className="space-y-4">
          <div>
            <label htmlFor="owner-login-id" className="text-xs font-bold text-slate-700 block mb-1">
              {t('auth.phoneOrEmail')}
            </label>
            <input
              id="owner-login-id"
              type="text"
              required
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              placeholder="+919800000000 or owner@clinic.example"
              className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-sky-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="owner-login-pw" className="text-xs font-bold text-slate-700 block mb-1">
              {t('auth.password')}
            </label>
            <input
              id="owner-login-pw"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-sky-500 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={authLoading}
            className="w-full py-2.5 px-4 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-sm font-bold flex items-center justify-center gap-2 shadow-sm disabled:opacity-50"
          >
            <LogIn className="w-4 h-4" />
            <span>{authLoading ? t('auth.signingIn') : t('auth.ownerSignInButton')}</span>
          </button>
        </form>

        <div className="pt-3 border-t border-slate-100 text-[11px] text-slate-500 flex items-center justify-center gap-1.5">
          <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
          <span>{t('auth.cookieSecurity')}</span>
        </div>
      </div>
    );
  }

  if (!PERMITTED_OWNER_ROLES.has(currentUser.role)) {
    return (
      <div className="max-w-lg mx-auto bg-white rounded-2xl border border-rose-200 p-8 text-center space-y-4 my-6">
        <Lock className="w-10 h-10 text-rose-500 mx-auto" />
        <h2 className="text-lg font-bold text-slate-900">{t('auth.restrictedOwner')}</h2>
        <p className="text-xs text-slate-600">
          {currentUser.full_name} ({currentUser.role}) — {t('errors.forbidden')}
        </p>
        <button
          type="button"
          onClick={handleSignOut}
          className="px-4 py-2 rounded-xl bg-slate-900 text-white text-xs font-bold inline-flex items-center gap-1.5"
        >
          <LogOut className="w-3.5 h-3.5" />
          <span>{t('auth.switchAccount')}</span>
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Owner Screen Bar */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveScreen('reports')}
            className={`px-4 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-2 transition-all ${
              activeScreen === 'reports'
                ? 'bg-sky-600 text-white shadow-sm'
                : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
            }`}
          >
            <BarChart3 className="w-4 h-4" />
            <span>{t('owner.tabReports')}</span>
          </button>

          <button
            type="button"
            onClick={() => setActiveScreen('settings')}
            className={`px-4 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-2 transition-all ${
              activeScreen === 'settings'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
            }`}
          >
            <Settings className="w-4 h-4" />
            <span>{t('owner.tabSettings')}</span>
          </button>
        </div>

        <div className="flex items-center gap-3 text-xs">
          <span className="text-slate-500 font-semibold">
            {currentUser.full_name} ({currentUser.role})
          </span>
          <button
            type="button"
            onClick={handleSignOut}
            className="px-3 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 font-bold text-slate-700 inline-flex items-center gap-1.5"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>{t('auth.signOut')}</span>
          </button>
        </div>
      </div>

      {activeScreen === 'reports' && <OwnerReportsScreen />}
      {activeScreen === 'settings' && <OwnerSettingsScreen currentLanguage={currentLanguage} />}
    </div>
  );
};
