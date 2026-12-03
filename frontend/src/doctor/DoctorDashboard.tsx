import React, { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { ClipboardList, Lock, LogIn, ShieldCheck, Stethoscope, Users } from 'lucide-react';
import { extractApiErrorMessage } from '../services/api';
import { fetchCurrentUser, login, logout, UserProfile } from '../services/authApi';
import { DoctorCompletedConsultationItem } from '../services/consultationApi';
import { DoctorDetail } from '../services/doctorApi';
import { QueueTokenResponse } from '../services/queueApi';
import { DoctorQueueConsole } from './DoctorQueueConsole';
import { PatientConsultationScreen } from './PatientConsultationScreen';

export const DoctorDashboard: React.FC = () => {
  const { t } = useTranslation();
  const [activeScreen, setActiveScreen] = useState<'queue' | 'consultation'>('queue');
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [authChecked, setAuthChecked] = useState<boolean>(false);

  // Login Form State (only shown when user session cookie is not active)
  const [identifier, setIdentifier] = useState<string>('');
  const [password, setPassword] = useState<string>('');
  const [authLoading, setAuthLoading] = useState<boolean>(false);
  const [authError, setAuthError] = useState<string | null>(null);

  // Active Consultation Context shared between Screen 1 and Screen 2
  const [selectedDoctorId, setSelectedDoctorId] = useState<string>('');
  const [selectedDoctorDetail, setSelectedDoctorDetail] = useState<DoctorDetail | null>(null);
  const [activeToken, setActiveToken] = useState<QueueTokenResponse | null>(null);
  const [activePatientId, setActivePatientId] = useState<string | null>(null);
  const [activeConsultationId, setActiveConsultationId] = useState<string | null>(null);
  const [queueRefreshCounter, setQueueRefreshCounter] = useState<number>(0);

  const loadSession = useCallback(async () => {
    const user = await fetchCurrentUser();
    setCurrentUser(user);
    if (user?.role === 'DOCTOR' && user.doctor_id) {
      setSelectedDoctorId(user.doctor_id);
    }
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
      if (user.role === 'DOCTOR' && user.doctor_id) {
        setSelectedDoctorId(user.doctor_id);
      }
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
    setSelectedDoctorId('');
    setSelectedDoctorDetail(null);
    setActiveToken(null);
    setActivePatientId(null);
    setActiveConsultationId(null);
    setActiveScreen('queue');
  };

  const handleSelectDoctor = useCallback((id: string, detail: DoctorDetail | null) => {
    setSelectedDoctorId(id);
    setSelectedDoctorDetail(detail);
  }, []);

  const handleBackToQueue = useCallback(() => {
    setQueueRefreshCounter((c) => c + 1);
    setActiveScreen('queue');
  }, []);

  const handleConsultationFinalized = useCallback(() => {
    setQueueRefreshCounter((c) => c + 1);
  }, []);

  const handleOpenConsultation = (token: QueueTokenResponse, detail: DoctorDetail) => {
    setSelectedDoctorDetail(detail);
    setActiveToken(token);
    setActivePatientId(token.patient_id);
    setActiveConsultationId(null);
    setActiveScreen('consultation');
  };

  const handleViewCompletedConsultation = (item: DoctorCompletedConsultationItem, detail: DoctorDetail) => {
    setSelectedDoctorDetail(detail);
    setActiveToken(null);
    setActivePatientId(item.patient_id);
    setActiveConsultationId(item.consultation_id);
    setActiveScreen('consultation');
  };

  const isClinicalAuthorized =
    currentUser &&
    ['DOCTOR', 'OWNER', 'SYSTEM_ADMIN', 'CLINIC_OWNER', 'ADMIN'].includes(currentUser.role);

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
          <div className="w-12 h-12 rounded-2xl bg-blue-50 border border-blue-200 text-blue-600 flex items-center justify-center mx-auto">
            <Lock className="w-6 h-6" />
          </div>
          <h2 className="text-xl font-bold text-slate-900">{t('auth.doctorTitle')}</h2>
          <p className="text-xs text-slate-500">{t('auth.doctorSubtitle')}</p>
        </div>

        {authError && (
          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-medium">
            {authError}
          </div>
        )}

        <form onSubmit={handleSignIn} className="space-y-4">
          <div>
            <label htmlFor="doc-login-id" className="text-xs font-bold text-slate-700 block mb-1">
              {t('auth.phoneOrEmail')}
            </label>
            <input
              id="doc-login-id"
              type="text"
              required
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              placeholder="+919800000001 or doctor@clinic.example"
              className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="doc-login-pw" className="text-xs font-bold text-slate-700 block mb-1">
              {t('auth.password')}
            </label>
            <input
              id="doc-login-pw"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={authLoading}
            className="w-full py-2.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-bold flex items-center justify-center gap-2 shadow-sm disabled:opacity-50"
          >
            <LogIn className="w-4 h-4" />
            <span>{authLoading ? t('auth.signingIn') : t('auth.doctorSignInButton')}</span>
          </button>
        </form>

        <div className="pt-3 border-t border-slate-100 text-[11px] text-slate-500 flex items-center justify-center gap-1.5">
          <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
          <span>{t('auth.cookieSecurity')}</span>
        </div>
      </div>
    );
  }

  if (!isClinicalAuthorized) {
    return (
      <div className="max-w-lg mx-auto bg-white rounded-2xl border border-rose-200 p-8 text-center space-y-4 my-6">
        <Lock className="w-10 h-10 text-rose-500 mx-auto" />
        <h2 className="text-lg font-bold text-slate-900">{t('auth.restrictedDoctor')}</h2>
        <p className="text-xs text-slate-600">
          {currentUser.full_name} ({currentUser.role}) — {t('errors.forbidden')}
        </p>
        <button
          type="button"
          onClick={handleSignOut}
          className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold"
        >
          {t('auth.switchAccount')}
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Doctor Portal Mode Header */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveScreen('queue')}
            className={`px-4 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-2 transition-all ${
              activeScreen === 'queue'
                ? 'bg-blue-600 text-white shadow-sm'
                : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
            }`}
          >
            <Users className="w-4 h-4" />
            <span>{t('doctor.tabQueue')}</span>
          </button>

          <button
            type="button"
            onClick={() => setActiveScreen('consultation')}
            className={`px-4 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-2 transition-all ${
              activeScreen === 'consultation'
                ? 'bg-teal-600 text-white shadow-sm'
                : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
            }`}
          >
            <ClipboardList className="w-4 h-4" />
            <span>{t('doctor.tabConsultation')}</span>
          </button>
        </div>

        <div className="flex items-center gap-3 text-xs">
          <div className="px-3 py-1.5 rounded-xl bg-blue-50 border border-blue-200 text-blue-900 flex items-center gap-2">
            <Stethoscope className="w-4 h-4 text-blue-600" />
            <span className="font-bold">{currentUser.full_name}</span>
            <span className="px-1.5 py-0.5 rounded bg-white text-[10px] font-mono text-blue-700">
              {currentUser.role}
            </span>
          </div>
          <button
            type="button"
            onClick={handleSignOut}
            className="px-3 py-1.5 rounded-xl border border-slate-200 hover:bg-slate-100 text-slate-600 font-semibold"
          >
            {t('auth.signOut')}
          </button>
        </div>
      </div>

      {/* Screen 1: Doctor Queue */}
      {activeScreen === 'queue' && (
        <DoctorQueueConsole
          currentUser={currentUser}
          selectedDoctorId={selectedDoctorId}
          onSelectDoctor={handleSelectDoctor}
          onOpenConsultation={handleOpenConsultation}
          onViewCompletedConsultation={handleViewCompletedConsultation}
          refreshTrigger={queueRefreshCounter}
        />
      )}

      {/* Screen 2: Patient History & Consultation */}
      {activeScreen === 'consultation' &&
        (selectedDoctorDetail ? (
          <PatientConsultationScreen
            key={`${activePatientId || 'none'}-${activeToken?.id || activeConsultationId || 'new'}`}
            doctorDetail={selectedDoctorDetail}
            activeToken={activeToken}
            patientId={activePatientId}
            initialConsultationId={activeConsultationId}
            onBackToQueue={handleBackToQueue}
            onConsultationFinalized={handleConsultationFinalized}
          />
        ) : (
          <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-sm text-slate-500">
            Select a doctor queue in Screen 1 to initialize clinical consultation authorship.
          </div>
        ))}
    </div>
  );
};
