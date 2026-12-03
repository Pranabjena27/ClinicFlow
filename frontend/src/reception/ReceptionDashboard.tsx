import React, { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Calendar,
  UserPlus,
  Search,
  Building,
  Lock,
  LogIn,
  LogOut,
  ShieldCheck,
} from 'lucide-react';
import { TodayPatientList } from './TodayPatientList';
import { WalkInRegistration } from './WalkInRegistration';
import { PatientSearchProfile } from './PatientSearchProfile';
import { PatientDetail, PatientSummary } from '../services/patientApi';
import { extractApiErrorMessage } from '../services/api';
import { fetchCurrentUser, login, logout, UserProfile } from '../services/authApi';

export type ReceptionTab = 'today-roster' | 'walk-in' | 'patient-search';

const PERMITTED_RECEPTION_ROLES = new Set([
  'RECEPTIONIST',
  'NURSE',
  'OWNER',
  'CLINIC_OWNER',
  'SYSTEM_ADMIN',
  'ADMIN',
]);

export const ReceptionDashboard: React.FC = () => {
  const { t } = useTranslation();
  const [activeTab, setActiveTab] = useState<ReceptionTab>('today-roster');
  const [preselectedPatientId, setPreselectedPatientId] = useState<string | undefined>(undefined);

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
    void loadSession();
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

  const handleNavigateToWalkIn = (patientId?: string) => {
    setPreselectedPatientId(patientId);
    setActiveTab('walk-in');
  };

  const handleNavigateToTodayList = () => {
    setActiveTab('today-roster');
  };

  const handleRegisterWalkInForPatient = (patient: PatientDetail | PatientSummary) => {
    setPreselectedPatientId(patient.id);
    setActiveTab('walk-in');
  };

  const isAuthorized = Boolean(currentUser && PERMITTED_RECEPTION_ROLES.has(currentUser.role));

  return (
    <div className="space-y-6 min-w-0">
      {/* Reception Desk Header & Primary Sub-Navigation */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-4 sm:p-5 flex flex-col md:flex-row md:items-center justify-between gap-4 w-full max-w-full min-w-0 overflow-hidden">
        <div className="flex items-center gap-3.5 min-w-0">
          <div className="w-11 h-11 sm:w-12 sm:h-12 shrink-0 rounded-xl bg-purple-50 border border-purple-200/60 flex items-center justify-center text-purple-600 font-black text-xl">
            <Building className="w-6 h-6 text-purple-600" />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-lg sm:text-xl font-bold text-slate-900 tracking-tight break-words">
                {t('reception.title')}
              </h1>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-extrabold uppercase bg-purple-100 text-purple-800 border border-purple-200">
                {t('reception.badge')}
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-0.5 break-words">{t('reception.subtitle')}</p>
          </div>
        </div>

        {/* 3 Core Reception Screens Tabs */}
        <div className="flex flex-wrap items-center bg-slate-100/80 p-1.5 rounded-xl text-xs font-bold gap-1.5 w-full md:w-auto min-w-0">
          <button
            type="button"
            onClick={() => setActiveTab('today-roster')}
            className={`min-h-[44px] px-3 py-2 rounded-lg transition-all flex items-center space-x-1.5 ${
              activeTab === 'today-roster'
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Calendar className="w-4 h-4 text-emerald-600" />
            <span>{t('reception.tabTodayList')}</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setPreselectedPatientId(undefined);
              setActiveTab('walk-in');
            }}
            className={`min-h-[44px] px-3 py-2 rounded-lg transition-all flex items-center space-x-1.5 ${
              activeTab === 'walk-in'
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <UserPlus className="w-4 h-4 text-blue-600" />
            <span>{t('reception.tabWalkIn')}</span>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab('patient-search')}
            className={`min-h-[44px] px-3 py-2 rounded-lg transition-all flex items-center space-x-1.5 ${
              activeTab === 'patient-search'
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Search className="w-4 h-4 text-purple-600" />
            <span>{t('reception.tabPatientSearch')}</span>
          </button>
        </div>
      </div>

      {/* Authenticated Session Bar or Reception Sign-In Gate */}
      {!authChecked ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-sm text-slate-500">
          {t('auth.verifyingSession')}
        </div>
      ) : !currentUser ? (
        <div className="max-w-md mx-auto bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 space-y-5">
          <div className="text-center space-y-2">
            <div className="w-12 h-12 rounded-2xl bg-purple-50 border border-purple-200 text-purple-600 flex items-center justify-center mx-auto">
              <Lock className="w-6 h-6" />
            </div>
            <h2 className="text-xl font-bold text-slate-900">{t('auth.receptionTitle')}</h2>
            <p className="text-xs text-slate-500">{t('auth.receptionSubtitle')}</p>
          </div>

          {authError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-medium">
              {authError}
            </div>
          )}

          <form onSubmit={handleSignIn} className="space-y-4">
            <div>
              <label htmlFor="rec-login-id" className="text-xs font-bold text-slate-700 block mb-1">
                {t('auth.phoneOrEmail')}
              </label>
              <input
                id="rec-login-id"
                type="text"
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="+919800000010 or reception@clinic.example"
                className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-purple-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="rec-login-pw" className="text-xs font-bold text-slate-700 block mb-1">
                {t('auth.password')}
              </label>
              <input
                id="rec-login-pw"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-purple-500 focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={authLoading}
              className="w-full min-h-[44px] py-2.5 px-4 rounded-xl bg-purple-600 hover:bg-purple-700 text-white font-bold text-sm flex items-center justify-center gap-2 transition-colors disabled:opacity-50"
            >
              <LogIn className="w-4 h-4" />
              <span>{authLoading ? t('auth.signingIn') : t('auth.receptionSignInButton')}</span>
            </button>
          </form>

          <p className="text-[11px] text-center text-slate-400 flex items-center justify-center gap-1">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
            <span>{t('auth.cookieSecurity')}</span>
          </p>
        </div>
      ) : !isAuthorized ? (
        <div className="max-w-lg mx-auto bg-rose-50 border border-rose-200 rounded-2xl p-6 text-center space-y-3">
          <h3 className="text-base font-bold text-rose-900">{t('auth.restrictedReception')}</h3>
          <p className="text-xs text-rose-700">
            Signed in as {currentUser.full_name} ({currentUser.role}). Front-desk operations require Receptionist, Nurse, or Owner privileges.
          </p>
          <button
            type="button"
            onClick={() => void handleSignOut()}
            className="min-h-[44px] px-4 py-2 rounded-xl bg-white border border-rose-300 text-rose-700 text-xs font-bold hover:bg-rose-100"
          >
            {t('auth.switchAccount')}
          </button>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2 bg-purple-50/70 border border-purple-200/70 rounded-xl px-4 py-2.5 text-xs">
            <span className="font-semibold text-purple-900">
              {currentUser.full_name} • <span className="uppercase">{currentUser.role}</span>
            </span>
            <button
              type="button"
              onClick={() => void handleSignOut()}
              className="min-h-[44px] px-3 py-1 rounded-lg bg-white border border-purple-200 text-purple-700 font-bold hover:bg-purple-100 flex items-center gap-1.5"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>{t('auth.signOut')}</span>
            </button>
          </div>

          {activeTab === 'today-roster' && (
            <TodayPatientList
              clinicId={currentUser.clinic_id}
              onNavigateToWalkIn={handleNavigateToWalkIn}
            />
          )}

          {activeTab === 'walk-in' && (
            <WalkInRegistration
              initialPatientId={preselectedPatientId}
              onNavigateToTodayList={handleNavigateToTodayList}
            />
          )}

          {activeTab === 'patient-search' && (
            <PatientSearchProfile
              onRegisterWalkInForPatient={handleRegisterWalkInForPatient}
            />
          )}
        </>
      )}
    </div>
  );
};
