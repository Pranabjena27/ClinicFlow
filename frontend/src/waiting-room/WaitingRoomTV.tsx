import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { changeAppLanguage, formatClinicTime } from '../localization';
import {
  Volume2,
  VolumeX,
  Maximize2,
  Minimize2,
  Clock,
  Activity,
  Radio,
  Flame,
  WifiOff,
  RefreshCw,
  Megaphone,
  Lock,
  LogIn,
  ShieldCheck,
  Monitor,
} from 'lucide-react';
import {
  TVDisplaySnapshot,
  TVDisplayDoctorQueue,
  createQueueWebSocket,
  QueueWebSocketFrame,
} from '../services/queueApi';
import {
  getLiveTVSnapshot,
  listTVDisplays,
  TVDisplayConfig,
  TVLayoutMode,
} from '../services/tvDisplayApi';
import { extractApiErrorMessage, formatCabinLabel } from '../services/api';
import { fetchCurrentUser, login, logout, UserProfile } from '../services/authApi';

const TV_LABELS = {
  EN: {
    subtitle: 'Waiting Room Live Queue Display • Asia/Kolkata (IST)',
    nowServing: 'Now Serving',
    nextThree: 'Next Three Tokens',
    waiting: 'Waiting',
    pleaseEnter: 'PLEASE ENTER',
    inConsultation: 'IN CONSULTATION',
    doctorUnavailable: 'Doctor Briefly Unavailable',
    readyNext: 'Cabin Ready — Waiting for Next Patient',
    queueClear: 'No waiting tokens',
    noticePrefix: 'Clinic Notice:',
    noticeBody: 'Please watch the screen and listen for token announcements. Cabin staff will guide you.',
    announcementLabel: 'Clinic Announcement',
    connected: 'LIVE • WebSocket',
    reconnecting: 'Reconnecting...',
    offline: 'Disconnected — Auto-Retrying',
  },
  HI: {
    subtitle: 'प्रतीक्षालय लाइव कतार डिस्प्ले • Asia/Kolkata (IST)',
    nowServing: 'वर्तमान टोकन',
    nextThree: 'अगले तीन टोकन',
    waiting: 'प्रतीक्षारत',
    pleaseEnter: 'कृपया अंदर आएं',
    inConsultation: 'परामर्श जारी है',
    doctorUnavailable: 'डॉक्टर कुछ समय के लिए उपलब्ध नहीं हैं',
    readyNext: 'केबिन तैयार — अगले रोगी की प्रतीक्षा',
    queueClear: 'कोई प्रतीक्षारत टोकन नहीं',
    noticePrefix: 'सूचना:',
    noticeBody: 'कृपया स्क्रीन देखें और अपना टोकन नंबर पुकारे जाने पर केबिन में जाएं।',
    announcementLabel: 'क्लिनिक घोषणा',
    connected: 'लाइव • वेबसॉकेट',
    reconnecting: 'पुनः कनेक्ट हो रहा है...',
    offline: 'कनेक्शन टूटा — पुनः प्रयास जारी',
  },
  OR: {
    subtitle: 'ପ୍ରତୀକ୍ଷାଳୟ ଲାଇଭ୍ କ୍ୟୁ ଡିସପ୍ଲେ • Asia/Kolkata (IST)',
    nowServing: 'ବର୍ତ୍ତମାନ ଟୋକନ୍',
    nextThree: 'ପରବର୍ତ୍ତୀ ତିନୋଟି ଟୋକନ୍',
    waiting: 'ଅପେକ୍ଷାରତ',
    pleaseEnter: 'ଦୟାକରି ଭିତରକୁ ଆସନ୍ତୁ',
    inConsultation: 'ପରାମର୍ଶ ଚାଲିଛି',
    doctorUnavailable: 'ଡାକ୍ତର ଅଳ୍ପ ସମୟ ପାଇଁ ଉପଲବ୍ଧ ନାହାନ୍ତି',
    readyNext: 'କ୍ୟାବିନ୍ ପ୍ରସ୍ତୁତ — ପରବର୍ତ୍ତୀ ରୋଗୀଙ୍କ ଅପେକ୍ଷାରେ',
    queueClear: 'କୌଣସି ଅପେକ୍ଷାରତ ଟୋକନ୍ ନାହିଁ',
    noticePrefix: 'ସୂଚନା:',
    noticeBody: 'ଦୟାକରି ସ୍କ୍ରିନ୍ ଦେଖନ୍ତୁ ଏବଂ ଆପଣଙ୍କ ଟୋକନ୍ ଡକାଗଲେ କ୍ୟାବିନକୁ ଯାଆନ୍ତୁ।',
    announcementLabel: 'କ୍ଲିନିକ୍ ଘୋଷଣା',
    connected: 'ଲାଇଭ୍ • ୱେବସକେଟ୍',
    reconnecting: 'ପୁନଃ ସଂଯୋଗ ହେଉଛି...',
    offline: 'ସଂଯୋଗ ବିଚ୍ଛିନ୍ନ — ପୁନଃ ଚେଷ୍ଟା ଚାଲିଛି',
  },
} as const;

export interface WaitingRoomTVProps {
  initialScreenCode?: string;
}

export const WaitingRoomTV: React.FC<WaitingRoomTVProps> = ({ initialScreenCode }) => {
  const { t, i18n } = useTranslation();
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [authChecked, setAuthChecked] = useState<boolean>(false);
  const [loginIdentifier, setLoginIdentifier] = useState<string>('');
  const [loginPassword, setLoginPassword] = useState<string>('');
  const [loginLoading, setLoginLoading] = useState<boolean>(false);
  const [loginError, setLoginError] = useState<string | null>(null);

  // TV Screen Configurations & Live Snapshot
  const [screens, setScreens] = useState<TVDisplayConfig[]>([]);
  const [selectedScreenCode, setSelectedScreenCode] = useState<string>(initialScreenCode || '');
  const [snapshot, setSnapshot] = useState<TVDisplaySnapshot | null>(null);
  const [currentTime, setCurrentTime] = useState<string>('');
  const [audioEnabled, setAudioEnabled] = useState<boolean>(true);
  const [isFullscreen, setIsFullscreen] = useState<boolean>(false);
  const initialTvLang = ((i18n.language || 'en').slice(0, 2).toUpperCase() as 'EN' | 'HI' | 'OR') || 'EN';
  const [selectedLanguage, setSelectedLanguage] = useState<'EN' | 'HI' | 'OR'>(
    initialTvLang === 'HI' || initialTvLang === 'OR' ? initialTvLang : 'EN'
  );
  const [activeAnnouncement, setActiveAnnouncement] = useState<string | null>(null);

  useEffect(() => {
    const code = (i18n.language || 'en').slice(0, 2).toUpperCase();
    if (code === 'EN' || code === 'HI' || code === 'OR') {
      setSelectedLanguage(code);
    }
  }, [i18n.language]);

  const handleSelectTVLanguage = (code: 'EN' | 'HI' | 'OR') => {
    setSelectedLanguage(code);
    void changeAppLanguage(code.toLowerCase() as 'en' | 'hi' | 'or');
  };

  // Connection & Auto-Reconnect State
  const [wsStatus, setWsStatus] = useState<'connected' | 'reconnecting' | 'disconnected'>('reconnecting');
  const [reconnectAttempt, setReconnectAttempt] = useState<number>(0);

  const containerRef = useRef<HTMLDivElement>(null);
  const lastAnnouncedTokenRef = useRef<string | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  const labels = TV_LABELS[selectedLanguage];

  // Sync prop changes and check URL ?screen=CODE override on mount
  useEffect(() => {
    if (initialScreenCode !== undefined) {
      setSelectedScreenCode(initialScreenCode);
    } else if (typeof window !== 'undefined') {
      const params = new URLSearchParams(window.location.search);
      const urlScreen = params.get('screen');
      if (urlScreen) {
        setSelectedScreenCode(urlScreen.toUpperCase());
      }
    }
  }, [initialScreenCode]);

  // Verify restricted TV_DISPLAY / authorized session cookie
  const loadSession = useCallback(async () => {
    const user = await fetchCurrentUser();
    setCurrentUser(user);
    setAuthChecked(true);
  }, []);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginLoading(true);
    setLoginError(null);
    try {
      const user = await login(loginIdentifier.trim(), loginPassword);
      setCurrentUser(user);
      setLoginPassword('');
    } catch (err: unknown) {
      setLoginError(extractApiErrorMessage(err, 'Sign-in failed'));
    } finally {
      setLoginLoading(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    setCurrentUser(null);
    setSnapshot(null);
  };

  // 1. Live IST Clock formatted for active language locale
  useEffect(() => {
    const updateTime = () => {
      const langKey = selectedLanguage.toLowerCase() as 'en' | 'hi' | 'or';
      setCurrentTime(formatClinicTime(new Date(), langKey));
    };
    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, [selectedLanguage]);

  // 2. Synthesize Hospital Chime (Web Audio API)
  const playChime = useCallback(() => {
    try {
      const win = window as unknown as { AudioContext?: typeof AudioContext; webkitAudioContext?: typeof AudioContext };
      const AudioCtx = win.AudioContext || win.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();

      const osc1 = ctx.createOscillator();
      const gain1 = ctx.createGain();
      osc1.type = 'sine';
      osc1.frequency.setValueAtTime(523.25, ctx.currentTime);
      gain1.gain.setValueAtTime(0.3, ctx.currentTime);
      gain1.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.4);
      osc1.connect(gain1);
      gain1.connect(ctx.destination);
      osc1.start(ctx.currentTime);
      osc1.stop(ctx.currentTime + 0.4);

      const osc2 = ctx.createOscillator();
      const gain2 = ctx.createGain();
      osc2.type = 'sine';
      osc2.frequency.setValueAtTime(659.25, ctx.currentTime + 0.15);
      gain2.gain.setValueAtTime(0.35, ctx.currentTime + 0.15);
      gain2.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.65);
      osc2.connect(gain2);
      gain2.connect(ctx.destination);
      osc2.start(ctx.currentTime + 0.15);
      osc2.stop(ctx.currentTime + 0.65);
    } catch {
      // AudioContext requires user gesture on first unlock
    }
  }, []);

  // 3. Multilingual Speech Announcement (English, Hindi, Odia)
  const announceToken = useCallback(
    (
      displayToken: string,
      roomNumber: string,
      _doctorName: string,
      speechPhrases?: Record<string, string>
    ) => {
      if (!audioEnabled || typeof window === 'undefined' || !('speechSynthesis' in window)) return;

      playChime();

      setTimeout(() => {
        let phrase = `Token number ${displayToken}, please proceed to Cabin ${roomNumber}.`;
        let langCode = 'en-IN';

        if (speechPhrases) {
          if (selectedLanguage === 'HI' && (speechPhrases.hi || speechPhrases.hindi)) {
            phrase = speechPhrases.hi || speechPhrases.hindi;
            langCode = 'hi-IN';
          } else if (selectedLanguage === 'OR' && (speechPhrases.or || speechPhrases.odia)) {
            phrase = speechPhrases.or || speechPhrases.odia;
            langCode = 'or-IN';
          } else if (speechPhrases.en || speechPhrases.english) {
            phrase = speechPhrases.en || speechPhrases.english;
          }
        }

        setActiveAnnouncement(phrase);
        setTimeout(() => setActiveAnnouncement(null), 7000);

        const utterance = new SpeechSynthesisUtterance(phrase);
        utterance.lang = langCode;
        utterance.rate = 0.9;
        utterance.pitch = 1.0;
        window.speechSynthesis.speak(utterance);
      }, 450);
    },
    [audioEnabled, selectedLanguage, playChime]
  );

  // 4. Fetch Configured TV Display Screens + Authoritative Snapshot
  const isAuthorizedDisplay =
    currentUser &&
    ['TV_DISPLAY', 'OWNER', 'SYSTEM_ADMIN', 'CLINIC_OWNER', 'ADMIN', 'RECEPTIONIST', 'DOCTOR', 'NURSE'].includes(
      currentUser.role
    );

  const loadScreens = useCallback(async () => {
    if (!isAuthorizedDisplay) return;
    try {
      const list = await listTVDisplays(true);
      setScreens(list);
      if (list.length > 0 && !selectedScreenCode) {
        setSelectedScreenCode(list[0].screen_code);
      }
    } catch {
      // Fallback to clinic-wide default display
    }
  }, [isAuthorizedDisplay, selectedScreenCode]);

  const fetchSnapshot = useCallback(async () => {
    if (!isAuthorizedDisplay) return;
    try {
      const data = await getLiveTVSnapshot(selectedScreenCode || undefined);
      setSnapshot(data);
    } catch (err) {
      console.warn('Failed to fetch live TV display snapshot:', err);
    }
  }, [isAuthorizedDisplay, selectedScreenCode]);

  useEffect(() => {
    loadScreens();
  }, [loadScreens]);

  // 5. WebSocket with Exponential Backoff Auto-Reconnect & Recovery Snapshot Fetch
  useEffect(() => {
    if (!isAuthorizedDisplay) return;

    let isUnmounted = false;
    let attemptCount = 0;

    const connectSocket = () => {
      if (isUnmounted) return;
      setWsStatus('reconnecting');

      try {
        const ws = createQueueWebSocket(
          currentUser?.clinic_id || 'default',
          'tv',
          (event: QueueWebSocketFrame) => {
            if (isUnmounted) return;
            if (event.event === 'PATIENT_CALLED' || event.event === 'PATIENT_RECALLED' || event.event === 'TOKEN_CALLED' || event.event === 'TOKEN_RECALLED') {
              const d = event.data;
              if (d && d.display_token) {
                announceToken(
                  d.display_token,
                  d.room_number || '101',
                  d.doctor_name || 'Doctor',
                  d.speech_announcement || d.announcements
                );
                lastAnnouncedTokenRef.current = d.display_token;
              }
              fetchSnapshot();
            } else if (event.event) {
              // Fetch authoritative screen-filtered state from server on any queue update event
              fetchSnapshot();
            }
          },
          () => {
            if (isUnmounted) return;
            attemptCount = 0;
            setReconnectAttempt(0);
            setWsStatus('connected');
            // Always fetch the latest authoritative queue state after connect / reconnect
            fetchSnapshot();
          },
          () => {
            if (isUnmounted) return;
            setWsStatus('disconnected');
            attemptCount += 1;
            setReconnectAttempt(attemptCount);
            const delayMs = Math.min(15000, 1000 * Math.pow(2, Math.min(attemptCount - 1, 4)));
            reconnectTimerRef.current = setTimeout(connectSocket, delayMs);
          },
          selectedScreenCode || undefined
        );
        wsRef.current = ws;
      } catch {
        setWsStatus('disconnected');
        attemptCount += 1;
        setReconnectAttempt(attemptCount);
        const delayMs = Math.min(15000, 1000 * Math.pow(2, Math.min(attemptCount - 1, 4)));
        reconnectTimerRef.current = setTimeout(connectSocket, delayMs);
      }
    };

    // Initial authoritative load + WebSocket launch
    fetchSnapshot();
    connectSocket();

    // Handle browser online/offline transitions immediately
    const handleOnline = () => {
      if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
      fetchSnapshot();
      if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
        connectSocket();
      }
    };
    const handleOffline = () => {
      setWsStatus('disconnected');
    };

    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);

    // Fallback safety poll in case of silent proxy timeout
    const fallbackPoll = setInterval(fetchSnapshot, 15000);

    return () => {
      isUnmounted = true;
      clearInterval(fallbackPoll);
      if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        wsRef.current.close();
      }
    };
  }, [isAuthorizedDisplay, currentUser?.clinic_id, selectedScreenCode, fetchSnapshot, announceToken]);

  const toggleFullscreen = () => {
    if (!document.fullscreenElement) {
      containerRef.current?.requestFullscreen().catch(() => undefined);
      setIsFullscreen(true);
    } else {
      document.exitFullscreen().catch(() => undefined);
      setIsFullscreen(false);
    }
  };

  // Restricted Display Login Gate
  if (!authChecked) {
    return (
      <div className="min-h-[420px] bg-slate-950 text-slate-300 rounded-2xl flex items-center justify-center p-8 text-sm">
        Initializing Waiting Room Display session...
      </div>
    );
  }

  if (!currentUser) {
    return (
      <div className="min-h-[540px] bg-slate-950 text-white rounded-2xl flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-8 space-y-6 shadow-2xl">
          <div className="text-center space-y-2">
            <div className="w-14 h-14 rounded-2xl bg-blue-600/20 border border-blue-500/40 text-blue-400 flex items-center justify-center mx-auto">
              <Monitor className="w-7 h-7" />
            </div>
            <h2 className="text-xl font-black tracking-tight">{t('auth.tvTitle')}</h2>
            <p className="text-xs text-slate-400">{t('auth.tvSubtitle')}</p>
          </div>

          {loginError && (
            <div className="p-3 rounded-xl bg-rose-950/60 border border-rose-500/40 text-rose-200 text-xs font-medium">
              {loginError}
            </div>
          )}

          <form onSubmit={handleLogin} className="space-y-4">
            <div>
              <label htmlFor="tv-login-id" className="text-xs font-bold text-slate-300 block mb-1">
                {t('auth.phoneOrEmail')}
              </label>
              <input
                id="tv-login-id"
                type="text"
                required
                value={loginIdentifier}
                onChange={(e) => setLoginIdentifier(e.target.value)}
                placeholder="tv1@kalingaclinic.example.com"
                className="w-full px-3.5 py-2.5 text-sm bg-slate-950 border border-slate-700 rounded-xl text-white focus:ring-2 focus:ring-blue-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="tv-login-pw" className="text-xs font-bold text-slate-300 block mb-1">
                {t('auth.password')}
              </label>
              <input
                id="tv-login-pw"
                type="password"
                required
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                placeholder="Enter password"
                className="w-full px-3.5 py-2.5 text-sm bg-slate-950 border border-slate-700 rounded-xl text-white focus:ring-2 focus:ring-blue-500 focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={loginLoading}
              className="w-full py-2.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-bold flex items-center justify-center gap-2 shadow-lg disabled:opacity-50"
            >
              <LogIn className="w-4 h-4" />
              <span>{loginLoading ? t('auth.signingIn') : t('auth.tvSignInButton')}</span>
            </button>
          </form>

          <div className="pt-3 border-t border-slate-800 text-[11px] text-slate-400 flex items-center justify-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            <span>Restricted Display Account • Zero Medical Record Access</span>
          </div>
        </div>
      </div>
    );
  }

  if (!isAuthorizedDisplay) {
    return (
      <div className="min-h-[420px] bg-slate-950 text-white rounded-2xl flex items-center justify-center p-8 text-center">
        <div className="max-w-md space-y-4">
          <Lock className="w-10 h-10 text-rose-400 mx-auto" />
          <h2 className="text-lg font-bold">Display Terminal Restricted</h2>
          <p className="text-xs text-slate-400">
            Signed in as {currentUser.full_name} ({currentUser.role}). Sign in with a TV_DISPLAY or clinic staff
            account to display lobby queue screens.
          </p>
          <button
            type="button"
            onClick={handleLogout}
            className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-bold"
          >
            Sign Out
          </button>
        </div>
      </div>
    );
  }

  const doctorsList: TVDisplayDoctorQueue[] = snapshot?.active_doctors || snapshot?.queues || [];
  const effectiveLayout: TVLayoutMode =
    snapshot?.layout_mode === 'SINGLE_DOCTOR' || doctorsList.length === 1
      ? 'SINGLE_DOCTOR'
      : snapshot?.layout_mode === 'TWO_DOCTORS' || doctorsList.length === 2
      ? 'TWO_DOCTORS'
      : 'MULTI_COLUMN';

  const gridClassName =
    effectiveLayout === 'SINGLE_DOCTOR'
      ? 'grid-cols-1 max-w-4xl mx-auto w-full'
      : effectiveLayout === 'TWO_DOCTORS'
      ? 'grid-cols-1 md:grid-cols-2 max-w-6xl mx-auto w-full'
      : 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 w-full';

  return (
    <div
      ref={containerRef}
      data-testid="waiting-room-tv-root"
      data-layout-mode={effectiveLayout}
      className="min-h-screen bg-slate-950 text-white flex flex-col justify-between select-none p-4 sm:p-6 lg:p-8 font-sans"
    >
      {/* Top Header Bar */}
      <header className="flex flex-col xl:flex-row xl:items-center justify-between pb-5 border-b border-slate-800/90 gap-4">
        <div className="flex items-center space-x-4">
          <div className="w-14 h-14 rounded-2xl bg-blue-600/20 border border-blue-500/40 flex items-center justify-center text-blue-400 flex-shrink-0">
            <Radio className="w-8 h-8 animate-pulse text-blue-400" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-white">
                {snapshot?.clinic_name || currentUser.clinic_name || 'ClinicFlow Medical Centre'}
              </h1>
              {snapshot?.display_name && (
                <span className="px-2.5 py-0.5 rounded-lg bg-slate-800 border border-slate-700 text-xs font-bold text-slate-200">
                  {snapshot.display_name}
                </span>
              )}
              {/* WebSocket Connection Badge */}
              {wsStatus === 'connected' ? (
                <span
                  data-testid="tv-ws-status"
                  className="text-xs font-bold px-2.5 py-1 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 flex items-center gap-1.5"
                >
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                  <span>{labels.connected}</span>
                </span>
              ) : wsStatus === 'reconnecting' ? (
                <span
                  data-testid="tv-ws-status"
                  className="text-xs font-bold px-2.5 py-1 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/40 flex items-center gap-1.5"
                >
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  <span>{labels.reconnecting}</span>
                </span>
              ) : (
                <span
                  data-testid="tv-ws-status"
                  className="text-xs font-bold px-2.5 py-1 rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/40 flex items-center gap-1.5"
                >
                  <WifiOff className="w-3.5 h-3.5" />
                  <span>
                    {labels.offline} (#{reconnectAttempt})
                  </span>
                </span>
              )}
            </div>
            <p className="text-xs sm:text-sm text-slate-400 font-medium mt-1">{labels.subtitle}</p>
          </div>
        </div>

        {/* Display Controls & IST Clock */}
        <div className="flex flex-wrap items-center gap-3">
          {/* Configured Screen Switcher */}
          {screens.length > 0 && (
            <select
              aria-label="Select TV Screen"
              value={selectedScreenCode}
              onChange={(e) => setSelectedScreenCode(e.target.value)}
              className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs font-bold text-slate-200 focus:ring-2 focus:ring-blue-500 focus:outline-none"
            >
              <option value="">All Active Clinic Doctors</option>
              {screens.map((sc) => (
                <option key={sc.id} value={sc.screen_code}>
                  {sc.display_name} ({sc.layout_mode.replace('_', ' ')})
                </option>
              ))}
            </select>
          )}

          {/* Language selector */}
          <div className="flex items-center bg-slate-900 border border-slate-800 rounded-xl p-1 text-xs font-bold">
            <button
              type="button"
              onClick={() => handleSelectTVLanguage('EN')}
              className={`px-3 py-1.5 rounded-lg transition-colors ${
                selectedLanguage === 'EN' ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              EN
            </button>
            <button
              type="button"
              onClick={() => handleSelectTVLanguage('HI')}
              className={`px-3 py-1.5 rounded-lg transition-colors ${
                selectedLanguage === 'HI' ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              हिन्दी
            </button>
            <button
              type="button"
              onClick={() => handleSelectTVLanguage('OR')}
              className={`px-3 py-1.5 rounded-lg transition-colors ${
                selectedLanguage === 'OR' ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              ଓଡ଼ିଆ
            </button>
          </div>

          <button
            type="button"
            onClick={() => setAudioEnabled(!audioEnabled)}
            className={`p-2.5 rounded-xl border transition-colors flex items-center space-x-2 text-xs font-semibold ${
              audioEnabled
                ? 'bg-blue-600/20 border-blue-500/40 text-blue-300'
                : 'bg-slate-900 border-slate-800 text-slate-500'
            }`}
            title="Toggle Voice Announcements"
          >
            {audioEnabled ? <Volume2 className="w-5 h-5" /> : <VolumeX className="w-5 h-5" />}
            <span className="hidden sm:inline">{audioEnabled ? 'Voice ON' : 'Muted'}</span>
          </button>

          <button
            type="button"
            onClick={toggleFullscreen}
            className="p-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-200 transition-colors"
            title="Toggle Fullscreen"
          >
            {isFullscreen ? <Minimize2 className="w-5 h-5" /> : <Maximize2 className="w-5 h-5" />}
          </button>

          {/* IST Digital Clock */}
          <div className="bg-slate-900 border border-slate-700 px-4 py-2 rounded-xl flex items-center space-x-2 text-white font-mono text-lg font-bold">
            <Clock className="w-5 h-5 text-blue-400" />
            <span>{currentTime || '--:--:--'}</span>
          </div>
        </div>
      </header>

      {/* Clinic Announcement Banner (Owner-configured) */}
      {snapshot?.announcement_enabled && snapshot.announcement_text && (
        <div
          data-testid="clinic-announcement-banner"
          className="mt-4 py-3.5 px-5 rounded-2xl bg-gradient-to-r from-amber-500/20 via-amber-400/15 to-amber-500/20 border border-amber-400/50 flex items-center gap-3 text-amber-100"
        >
          <Megaphone className="w-6 h-6 text-amber-400 flex-shrink-0" />
          <div className="text-sm sm:text-base font-bold">
            <span className="uppercase text-xs tracking-wider text-amber-300 mr-2">
              {labels.announcementLabel}:
            </span>
            <span>{snapshot.announcement_text}</span>
          </div>
        </div>
      )}

      {/* Active Call Speech Banner */}
      {activeAnnouncement && (
        <div className="mt-4 py-3 px-6 rounded-2xl bg-gradient-to-r from-blue-900/70 via-indigo-900/70 to-blue-900/70 border border-blue-400/60 flex items-center justify-center space-x-3 text-blue-100 text-base md:text-lg font-bold animate-pulse">
          <Volume2 className="w-6 h-6 text-blue-300 flex-shrink-0" />
          <span>{activeAnnouncement}</span>
        </div>
      )}

      {/* Responsive Multi-Doctor Queue Grid (1-Doctor, 2-Doctor, Multi-Column) */}
      <main className={`my-6 grid ${gridClassName} gap-6 flex-grow items-stretch`}>
        {doctorsList.length > 0 ? (
          doctorsList.map((doc: TVDisplayDoctorQueue) => {
            const serving = doc.now_serving || doc.current_serving;
            const nextThree = (doc.next_tokens || []).slice(0, 3);
            const isHero = effectiveLayout === 'SINGLE_DOCTOR';
            const isSplit = effectiveLayout === 'TWO_DOCTORS';

            return (
              <section
                key={doc.doctor_id}
                data-testid={`tv-doctor-card-${doc.doctor_id}`}
                className={`rounded-3xl border-2 transition-all flex flex-col justify-between overflow-hidden ${
                  doc.is_paused
                    ? 'bg-slate-900/60 border-amber-500/50'
                    : serving?.status === 'CALLED'
                    ? 'bg-slate-900 border-blue-400 shadow-2xl shadow-blue-500/20'
                    : 'bg-slate-900/85 border-slate-800'
                }`}
              >
                {/* Doctor Header: Doctor Name, Specialty, Cabin, Queue Status */}
                <div className="p-5 sm:p-6 border-b border-slate-800 flex items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs sm:text-sm font-extrabold uppercase tracking-wider text-teal-300">
                        {doc.specialty}
                      </span>
                      <span className="text-slate-600">•</span>
                      <span className="text-xs sm:text-sm font-mono font-bold text-amber-300">
                        {formatCabinLabel(doc.room_number, '101')}
                      </span>
                    </div>
                    <h2 className={`${isHero ? 'text-2xl sm:text-3xl' : 'text-lg sm:text-xl'} font-black text-white`}>
                      {doc.doctor_name}
                    </h2>
                  </div>

                  {doc.is_paused ? (
                    <span className="px-3 py-1 rounded-full text-xs font-extrabold uppercase bg-amber-500/20 text-amber-300 border border-amber-400/50">
                      PAUSED
                    </span>
                  ) : (
                    <span className="px-3 py-1 rounded-full text-xs font-extrabold uppercase bg-emerald-500/20 text-emerald-300 border border-emerald-400/40">
                      {doc.status.replace(/_/g, ' ')}
                    </span>
                  )}
                </div>

                {/* Currently Serving Token (High-Contrast Large Display) */}
                <div className={`${isHero ? 'p-8 sm:p-12' : 'p-6 sm:p-8'} flex-grow flex flex-col justify-center items-center text-center`}>
                  <div className="text-xs sm:text-sm font-bold uppercase tracking-widest text-slate-400 mb-2">
                    {labels.nowServing}
                  </div>

                  {doc.is_paused ? (
                    <div className="py-6 space-y-2">
                      <div className="text-amber-300 font-black text-2xl">{labels.doctorUnavailable}</div>
                      <div className="text-sm text-slate-400">{doc.paused_reason || 'Briefly paused'}</div>
                    </div>
                  ) : serving ? (
                    <div className="space-y-3">
                      <div className="flex items-center justify-center gap-3">
                        <span
                          className={`${
                            isHero
                              ? 'text-7xl sm:text-8xl lg:text-9xl'
                              : isSplit
                              ? 'text-6xl sm:text-7xl'
                              : 'text-5xl sm:text-6xl'
                          } font-black font-mono tracking-tight ${
                            serving.status === 'CALLED' ? 'text-blue-400 animate-pulse' : 'text-emerald-400'
                          }`}
                        >
                          {serving.display_token}
                        </span>
                        {serving.is_priority && (
                          <span title="Priority Token">
                            <Flame className="w-8 h-8 text-rose-400 animate-bounce" />
                          </span>
                        )}
                      </div>

                      {/* Strict Privacy: Show ONLY masked initials if enabled; NEVER full name, phone, address, or clinical data */}
                      {snapshot?.show_masked_patient_name && serving.patient_name_masked && (
                        <div className="text-base sm:text-lg font-bold text-slate-200 tracking-wide">
                          {serving.patient_name_masked}
                        </div>
                      )}

                      <div>
                        <span
                          className={`inline-block px-4 py-1.5 rounded-full text-xs sm:text-sm font-extrabold uppercase tracking-wider ${
                            serving.status === 'CALLED'
                              ? 'bg-blue-600 text-white animate-pulse'
                              : 'bg-emerald-600/30 text-emerald-200 border border-emerald-400/50'
                          }`}
                        >
                          {serving.status === 'CALLED' ? labels.pleaseEnter : labels.inConsultation}
                        </span>
                      </div>
                    </div>
                  ) : (
                    <div className="py-8 text-slate-400 text-sm sm:text-base font-semibold">{labels.readyNext}</div>
                  )}
                </div>

                {/* Next Three Tokens Footer */}
                <div className="bg-slate-950/90 p-4 sm:p-5 border-t border-slate-800 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs sm:text-sm text-slate-300">
                    <span className="font-bold uppercase tracking-wider">{labels.nextThree}</span>
                    <span className="font-semibold text-slate-400">
                      {labels.waiting}: <strong className="text-white">{doc.waiting_count}</strong>
                    </span>
                  </div>

                  {nextThree.length > 0 ? (
                    <div className="grid grid-cols-3 gap-2.5">
                      {nextThree.map((nt, idx) => (
                        <div
                          key={nt.display_token}
                          className={`px-3 py-2.5 rounded-xl border text-center ${
                            idx === 0
                              ? 'bg-blue-950/70 border-blue-500/60 text-blue-200'
                              : 'bg-slate-900 border-slate-700 text-slate-200'
                          }`}
                        >
                          <div className={`${isHero ? 'text-2xl' : 'text-lg sm:text-xl'} font-mono font-black`}>
                            {nt.display_token}
                          </div>
                          {snapshot?.show_masked_patient_name && nt.patient_name_masked && (
                            <div className="text-[11px] text-slate-400 truncate mt-0.5">{nt.patient_name_masked}</div>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-slate-500 text-xs sm:text-sm italic">{labels.queueClear}</div>
                  )}
                </div>
              </section>
            );
          })
        ) : (
          <div className="col-span-full py-16 text-center text-slate-400 space-y-2">
            <Activity className="w-12 h-12 mx-auto text-slate-600" />
            <p className="text-lg font-bold text-slate-300">No active doctor queues configured for this display.</p>
            <p className="text-xs text-slate-500">
              Ask your Clinic Owner to enable visible doctors on this TV screen.
            </p>
          </div>
        )}
      </main>

      {/* Bottom Notice & Privacy Footer */}
      <footer className="pt-4 border-t border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs text-slate-400">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-bold text-slate-200">{labels.noticePrefix}</span>
          <span>{labels.noticeBody}</span>
        </div>
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1 text-emerald-400 font-semibold">
            <ShieldCheck className="w-4 h-4" />
            <span>{currentUser.role} Session (Zero PHI)</span>
          </span>
          <button
            type="button"
            onClick={handleLogout}
            className="px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 hover:bg-slate-800 text-slate-300 font-semibold"
          >
            Sign Out
          </button>
        </div>
      </footer>
    </div>
  );
};
