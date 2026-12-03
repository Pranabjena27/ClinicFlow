import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Users,
  Volume2,
  Play,
  CheckCircle,
  Clock,
  AlertTriangle,
  Pause,
  RotateCcw,
  FastForward,
  Flame,
  Stethoscope,
  XCircle,
  Calendar,
  Award,
  FileText,
  Lock,
  ArrowRight,
} from 'lucide-react';
import {
  getDoctorQueueSnapshot,
  callNextPatient,
  recallPatient,
  startConsultation,
  skipPatient,
  returnSkippedPatient,
  holdPatient,
  cancelToken,
  setTokenPriority,
  pauseQueue,
  resumeQueue,
  DoctorQueueSnapshot,
  QueueTokenResponse,
  createQueueWebSocket,
} from '../services/queueApi';
import {
  fetchDoctors,
  fetchDoctorDetail,
  DoctorSummary,
  DoctorDetail,
} from '../services/doctorApi';
import {
  DoctorCompletedConsultationItem,
  getDoctorCompletedConsultationsToday,
} from '../services/consultationApi';
import { extractApiErrorMessage, formatCabinLabel } from '../services/api';
import { UserProfile } from '../services/authApi';

export interface DoctorQueueConsoleProps {
  currentUser?: UserProfile | null;
  selectedDoctorId?: string;
  onSelectDoctor?: (doctorId: string, detail: DoctorDetail | null) => void;
  onOpenConsultation?: (token: QueueTokenResponse, doctorDetail: DoctorDetail) => void;
  onViewCompletedConsultation?: (item: DoctorCompletedConsultationItem, doctorDetail: DoctorDetail) => void;
  refreshTrigger?: number;
}

function getApiErrorMessage(err: unknown, fallback: string): string {
  return extractApiErrorMessage(err, fallback);
}

function getIstWeekdayIndex(): number {
  const istStr = new Date().toLocaleDateString('en-US', { timeZone: 'Asia/Kolkata', weekday: 'short' });
  const map: Record<string, number> = {
    Mon: 0,
    Tue: 1,
    Wed: 2,
    Thu: 3,
    Fri: 4,
    Sat: 5,
    Sun: 6,
  };
  return map[istStr] ?? 0;
}

export const DoctorQueueConsole: React.FC<DoctorQueueConsoleProps> = ({
  currentUser,
  selectedDoctorId: controlledDoctorId,
  onSelectDoctor,
  onOpenConsultation,
  onViewCompletedConsultation,
  refreshTrigger = 0,
}) => {
  const { t } = useTranslation();
  const [doctors, setDoctors] = useState<DoctorSummary[]>([]);
  const [internalDoctorId, setInternalDoctorId] = useState<string>('');
  const [doctorDetail, setDoctorDetail] = useState<DoctorDetail | null>(null);
  const [snapshot, setSnapshot] = useState<DoctorQueueSnapshot | null>(null);
  const [completedConsultations, setCompletedConsultations] = useState<DoctorCompletedConsultationItem[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Modals / dialogs
  const [skipModalToken, setSkipModalToken] = useState<QueueTokenResponse | null>(null);
  const [skipReason, setSkipReason] = useState<string>('');
  const [holdModalToken, setHoldModalToken] = useState<QueueTokenResponse | null>(null);
  const [holdReason, setHoldReason] = useState<string>('');
  const [pauseModalOpen, setPauseModalOpen] = useState<boolean>(false);
  const [pauseReason, setPauseReason] = useState<string>('');

  // Strict Doctor Queue Ownership: Doctors see ONLY their own queue unless explicitly authorized (OWNER / SYSTEM_ADMIN)
  const isDoctorRestricted = currentUser?.role === 'DOCTOR';
  const isAuthorizedMultiDoctor =
    currentUser?.role === 'OWNER' ||
    currentUser?.role === 'SYSTEM_ADMIN' ||
    currentUser?.role === 'CLINIC_OWNER' ||
    currentUser?.role === 'ADMIN';

  const activeDoctorId = isDoctorRestricted && currentUser?.doctor_id
    ? currentUser.doctor_id
    : controlledDoctorId || internalDoctorId;

  const setActiveDoctorId = (id: string) => {
    if (isDoctorRestricted && currentUser?.doctor_id && id !== currentUser.doctor_id) {
      return; // Prevent switching to another doctor's queue when logged in as DOCTOR
    }
    setInternalDoctorId(id);
  };

  // 1. Load clinic doctor directory (restricted to own record if role === DOCTOR)
  useEffect(() => {
    async function loadDoctors() {
      try {
        const list = await fetchDoctors({ is_available_only: false });
        if (isDoctorRestricted && currentUser?.doctor_id) {
          const ownOnly = list.filter((d) => d.id === currentUser.doctor_id);
          setDoctors(ownOnly.length > 0 ? ownOnly : list);
          setInternalDoctorId(currentUser.doctor_id);
        } else {
          setDoctors(list);
          if (list.length > 0 && !activeDoctorId) {
            setInternalDoctorId(list[0].id);
          }
        }
      } catch (err: unknown) {
        setErrorMessage(getApiErrorMessage(err, 'Failed to load doctor directory. Ensure you are signed in.'));
      }
    }
    loadDoctors();
  }, [currentUser?.doctor_id, isDoctorRestricted]);

  // 2. Load Doctor Profile Detail + Queue Snapshot + Completed Consultations
  const onSelectDoctorRef = useRef(onSelectDoctor);
  onSelectDoctorRef.current = onSelectDoctor;

  const loadQueueAndProfile = useCallback(async (docId: string) => {
    if (!docId) return;
    setLoading(true);
    setErrorMessage(null);
    try {
      const [queueData, detailData, completedData] = await Promise.all([
        getDoctorQueueSnapshot(docId),
        fetchDoctorDetail(docId),
        getDoctorCompletedConsultationsToday(docId).catch(() => [] as DoctorCompletedConsultationItem[]),
      ]);
      setSnapshot(queueData);
      setDoctorDetail(detailData);
      setCompletedConsultations(completedData);
      if (onSelectDoctorRef.current) {
        onSelectDoctorRef.current(docId, detailData);
      }
    } catch (err: unknown) {
      setErrorMessage(getApiErrorMessage(err, 'Failed to load doctor queue.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeDoctorId) {
      void loadQueueAndProfile(activeDoctorId);
    }
  }, [activeDoctorId, refreshTrigger, loadQueueAndProfile]);

  // 3. Setup WebSocket listener for real-time queue events
  const clinicIdRef = useRef<string | undefined>(currentUser?.clinic_id);
  if (snapshot?.waiting_queue?.[0]?.clinic_id) {
    clinicIdRef.current = snapshot.waiting_queue[0].clinic_id;
  } else if (currentUser?.clinic_id) {
    clinicIdRef.current = currentUser.clinic_id;
  }

  useEffect(() => {
    const clinicId = clinicIdRef.current;
    if (!activeDoctorId || !clinicId) return;

    let ws: WebSocket | null = null;
    try {
      ws = createQueueWebSocket(clinicId, 'doctor', (msg) => {
        if (msg.event && (msg.data?.doctor_id === activeDoctorId || !msg.data?.doctor_id)) {
          void loadQueueAndProfile(activeDoctorId);
        }
      });
    } catch (e) {
      console.warn('WebSocket connection not established, falling back to polling.', e);
    }

    const interval = setInterval(() => {
      void loadQueueAndProfile(activeDoctorId);
    }, 12000);

    return () => {
      clearInterval(interval);
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };
  }, [activeDoctorId, currentUser?.clinic_id, loadQueueAndProfile]);

  const showToast = (msg: string, isError = false) => {
    if (isError) {
      setErrorMessage(msg);
      setTimeout(() => setErrorMessage(null), 5000);
    } else {
      setSuccessMessage(msg);
      setTimeout(() => setSuccessMessage(null), 4000);
    }
  };

  // Today's Schedules filtered to Asia/Kolkata day of week
  const todayWeekday = useMemo(() => getIstWeekdayIndex(), []);
  const todaysShifts = useMemo(() => {
    if (!doctorDetail?.schedules) return [];
    return doctorDetail.schedules.filter((s) => s.day_of_week === todayWeekday && s.is_active);
  }, [doctorDetail, todayWeekday]);

  // Queue Operations
  const handleCallNext = async () => {
    if (!activeDoctorId) return;
    setActionLoading('call_next');
    try {
      const res = await callNextPatient(activeDoctorId);
      showToast(`Called Token ${res.display_token}: ${res.patient_name}`);
      await loadQueueAndProfile(activeDoctorId);
    } catch (err: unknown) {
      showToast(getApiErrorMessage(err, 'Error calling next patient'), true);
    } finally {
      setActionLoading(null);
    }
  };

  const handleRecall = async (tokenId: string) => {
    setActionLoading('recall');
    try {
      const res = await recallPatient(tokenId);
      showToast(`Re-announced Token ${res.display_token} (Call #${res.call_count})`);
      await loadQueueAndProfile(activeDoctorId);
    } catch (err: unknown) {
      showToast(getApiErrorMessage(err, 'Error recalling patient'), true);
    } finally {
      setActionLoading(null);
    }
  };

  const handleStartConsult = async (token: QueueTokenResponse) => {
    setActionLoading('start_consult');
    try {
      const res = await startConsultation(token.id);
      showToast(`Consultation started for Token ${res.display_token}`);
      await loadQueueAndProfile(activeDoctorId);
      if (onOpenConsultation && doctorDetail) {
        onOpenConsultation(res, doctorDetail);
      }
    } catch (err: unknown) {
      showToast(getApiErrorMessage(err, 'Error starting consultation'), true);
    } finally {
      setActionLoading(null);
    }
  };

  const handleOpenConsultAndFinalize = (token: QueueTokenResponse) => {
    if (onOpenConsultation && doctorDetail) {
      onOpenConsultation(token, doctorDetail);
    } else {
      showToast('Open Screen 2: Patient History & Consultation to explicitly save and finalize this consultation.');
    }
  };

  const handleConfirmSkip = async () => {
    if (!skipModalToken) return;
    setActionLoading('skip');
    try {
      await skipPatient(skipModalToken.id, skipReason);
      showToast(`Skipped Token ${skipModalToken.display_token}`);
      setSkipModalToken(null);
      setSkipReason('');
      await loadQueueAndProfile(activeDoctorId);
    } catch (err: unknown) {
      showToast(getApiErrorMessage(err, 'Error skipping patient'), true);
    } finally {
      setActionLoading(null);
    }
  };

  const handleConfirmHold = async () => {
    if (!holdModalToken) return;
    setActionLoading('hold');
    try {
      await holdPatient(holdModalToken.id, holdReason);
      showToast(`Token ${holdModalToken.display_token} placed on hold`);
      setHoldModalToken(null);
      setHoldReason('');
      await loadQueueAndProfile(activeDoctorId);
    } catch (err: unknown) {
      showToast(getApiErrorMessage(err, 'Error placing patient on hold'), true);
    } finally {
      setActionLoading(null);
    }
  };

  const handleReturnSkipped = async (tokenId: string) => {
    setActionLoading('return_skipped');
    try {
      const res = await returnSkippedPatient(tokenId);
      showToast(`Returned Token ${res.display_token} into active queue`);
      await loadQueueAndProfile(activeDoctorId);
    } catch (err: unknown) {
      showToast(getApiErrorMessage(err, 'Error returning skipped patient'), true);
    } finally {
      setActionLoading(null);
    }
  };

  const handleTogglePriority = async (token: QueueTokenResponse) => {
    setActionLoading(`priority_${token.id}`);
    try {
      const newPriority = !token.is_priority;
      const res = await setTokenPriority(
        token.id,
        newPriority,
        newPriority ? 'Clinical emergency priority' : 'Returned to normal queue order'
      );
      showToast(`Token ${res.display_token} priority updated`);
      await loadQueueAndProfile(activeDoctorId);
    } catch (err: unknown) {
      showToast(getApiErrorMessage(err, 'Error toggling priority'), true);
    } finally {
      setActionLoading(null);
    }
  };

  const handleCancelToken = async (tokenId: string) => {
    if (!window.confirm('Are you sure you want to cancel this token? The token number will not be reused.')) {
      return;
    }
    setActionLoading(`cancel_${tokenId}`);
    try {
      await cancelToken(tokenId, 'Cancelled by doctor desk');
      showToast('Token cancelled successfully');
      await loadQueueAndProfile(activeDoctorId);
    } catch (err: unknown) {
      showToast(getApiErrorMessage(err, 'Error cancelling token'), true);
    } finally {
      setActionLoading(null);
    }
  };

  const handleTogglePause = async () => {
    if (!activeDoctorId || !snapshot) return;
    if (snapshot.is_paused) {
      setActionLoading('resume');
      try {
        await resumeQueue(activeDoctorId);
        showToast('Queue resumed. Doctor is now available.');
        await loadQueueAndProfile(activeDoctorId);
      } catch (err: unknown) {
        showToast(getApiErrorMessage(err, 'Error resuming queue'), true);
      } finally {
        setActionLoading(null);
      }
    } else {
      setPauseModalOpen(true);
    }
  };

  const handleConfirmPause = async () => {
    if (!activeDoctorId) return;
    setActionLoading('pause');
    try {
      await pauseQueue(activeDoctorId, pauseReason || 'Doctor stepped out briefly');
      showToast('Queue paused. Waiting display notified.');
      setPauseModalOpen(false);
      setPauseReason('');
      await loadQueueAndProfile(activeDoctorId);
    } catch (err: unknown) {
      showToast(getApiErrorMessage(err, 'Error pausing queue'), true);
    } finally {
      setActionLoading(null);
    }
  };

  const servingToken = snapshot?.current_serving;
  const nextPatients = snapshot?.waiting_queue?.slice(0, 3) || [];

  return (
    <div className="space-y-6">
      {/* Toast Messages */}
      {errorMessage && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <AlertTriangle className="w-5 h-5 text-rose-600 flex-shrink-0" />
            <span className="text-sm font-medium">{errorMessage}</span>
          </div>
          <button type="button" onClick={() => setErrorMessage(null)} className="text-rose-500 hover:text-rose-700 text-sm">
            Dismiss
          </button>
        </div>
      )}

      {successMessage && (
        <div className="p-4 rounded-xl bg-teal-50 border border-teal-200 text-teal-800 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <CheckCircle className="w-5 h-5 text-teal-600 flex-shrink-0" />
            <span className="text-sm font-medium">{successMessage}</span>
          </div>
          <button type="button" onClick={() => setSuccessMessage(null)} className="text-teal-500 hover:text-teal-700 text-sm">
            Dismiss
          </button>
        </div>
      )}

      {/* Doctor Profile, Specialty & Today's Schedule Header */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-200/80 p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div className="flex items-start sm:items-center space-x-4">
            <div className="w-12 h-12 rounded-xl bg-blue-50 border border-blue-200/60 flex items-center justify-center text-blue-600 flex-shrink-0">
              <Stethoscope className="w-6 h-6" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-xl font-bold text-slate-900">
                  {doctorDetail?.full_name || snapshot?.doctor_name || 'Doctor Queue Console'}
                </h2>
                {doctorDetail?.specialties?.map((s) => (
                  <span
                    key={s.specialty_id}
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold ${
                      s.is_primary
                        ? 'bg-blue-100 text-blue-800 border border-blue-200'
                        : 'bg-slate-100 text-slate-700 border border-slate-200'
                    }`}
                  >
                    {s.name}
                  </span>
                ))}
              </div>
              <div className="text-xs text-slate-500 flex flex-wrap items-center gap-2.5 mt-1">
                {doctorDetail && (
                  <>
                    <span className="flex items-center gap-1">
                      <Award className="w-3.5 h-3.5 text-teal-600" />
                      <span>{doctorDetail.qualification}</span>
                    </span>
                    <span>•</span>
                    <span className="font-mono text-slate-600">Reg: {doctorDetail.medical_reg_no}</span>
                    <span>•</span>
                    <span className="font-semibold text-blue-700">{formatCabinLabel(doctorDetail.room_number)}</span>
                    <span>•</span>
                    <span>Fee: ₹{doctorDetail.consultation_fee}</span>
                  </>
                )}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {/* Doctor Queue Ownership Selector: locked for DOCTOR role, selectable for authorized OWNER/ADMIN */}
            {isDoctorRestricted ? (
              <div className="px-3 py-1.5 rounded-lg bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-700 flex items-center gap-1.5">
                <Lock className="w-3.5 h-3.5 text-blue-600" />
                <span>Private Own Queue Only</span>
              </div>
            ) : (
              <div className="flex items-center space-x-2">
                <label className="text-xs font-semibold text-slate-600 uppercase tracking-wider">
                  {isAuthorizedMultiDoctor ? 'Authorized View:' : 'Doctor Cabin:'}
                </label>
                <select
                  aria-label="Select Doctor Queue"
                  value={activeDoctorId}
                  onChange={(e) => setActiveDoctorId(e.target.value)}
                  className="px-3 py-2 text-sm bg-slate-50 border border-slate-300 rounded-lg text-slate-800 font-medium focus:ring-2 focus:ring-blue-500 focus:outline-none"
                >
                  {doctors.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.full_name} ({d.primary_specialty?.name || 'General'}) - {d.room_number || '101'}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {snapshot && (
              <button
                type="button"
                onClick={handleTogglePause}
                disabled={actionLoading !== null}
                className={`px-3 py-2 rounded-lg text-xs font-semibold flex items-center space-x-1.5 transition-colors ${
                  snapshot.is_paused
                    ? 'bg-emerald-600 hover:bg-emerald-700 text-white'
                    : 'bg-amber-100 hover:bg-amber-200 text-amber-800 border border-amber-300'
                }`}
              >
                {snapshot.is_paused ? (
                  <>
                    <Play className="w-4 h-4" />
                    <span>Resume Queue</span>
                  </>
                ) : (
                  <>
                    <Pause className="w-4 h-4" />
                    <span>Pause Queue</span>
                  </>
                )}
              </button>
            )}

            <button
              type="button"
              onClick={() => loadQueueAndProfile(activeDoctorId)}
              disabled={loading}
              className="p-2 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 transition-colors"
              title="Refresh Queue"
            >
              <RotateCcw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {/* Today's Schedule Ribbon */}
        <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-bold text-slate-600 flex items-center gap-1.5">
              <Calendar className="w-4 h-4 text-blue-600" />
              <span>Today&apos;s Schedule:</span>
            </span>
            {todaysShifts.length > 0 ? (
              todaysShifts.map((shift) => (
                <span
                  key={shift.id}
                  className="px-2.5 py-1 rounded-lg bg-blue-50 border border-blue-200/80 text-blue-900 font-semibold"
                >
                  {shift.shift_name}: {shift.start_time.slice(0, 5)} – {shift.end_time.slice(0, 5)} (
                  {shift.slot_duration_mins}m slots)
                </span>
              ))
            ) : (
              <span className="text-slate-400">No active scheduled shifts for today</span>
            )}
          </div>

          {doctorDetail && (
            <div className="text-slate-500">
              Daily Token Limit: <span className="font-bold text-slate-800">{doctorDetail.daily_token_limit}</span>
            </div>
          )}
        </div>
      </div>

      {/* Queue Status Notice if Paused */}
      {snapshot?.is_paused && (
        <div className="p-4 rounded-xl bg-amber-50 border border-amber-300 text-amber-900 flex items-center space-x-3">
          <Pause className="w-6 h-6 text-amber-600 flex-shrink-0" />
          <div>
            <div className="font-semibold text-sm">Queue Paused by Doctor Desk</div>
            <div className="text-xs text-amber-700">
              Reason: {snapshot.paused_reason || 'Doctor stepped out briefly'}. Next patients cannot be called until
              resumed.
            </div>
          </div>
        </div>
      )}

      {/* Primary Grid: Current Token Hero & Queue Metrics */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left 2 Cols: Current Serving Hero Card */}
        <div className="lg:col-span-2 bg-white rounded-2xl shadow-sm border border-slate-200/80 p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-4 mb-5">
              <div className="flex items-center space-x-3">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-400">Current Token</span>
                {servingToken ? (
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-xs font-bold tracking-wide uppercase ${
                      servingToken.status === 'IN_CONSULTATION'
                        ? 'bg-teal-100 text-teal-800 border border-teal-200'
                        : 'bg-blue-100 text-blue-800 border border-blue-200 animate-pulse'
                    }`}
                  >
                    {servingToken.status === 'IN_CONSULTATION' ? 'In Consultation' : 'Called (Waiting Entry)'}
                  </span>
                ) : (
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-600">
                    Cabin Ready / Idle
                  </span>
                )}
              </div>
              <div className="text-xs text-slate-500">
                Policy: <span className="font-semibold text-slate-700">{snapshot?.ordering_policy || 'FIFO'}</span>
              </div>
            </div>

            {servingToken ? (
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 my-2">
                <div className="space-y-2">
                  <div className="flex items-baseline space-x-3">
                    <span className="text-5xl font-extrabold tracking-tight text-blue-600 font-mono">
                      {servingToken.display_token}
                    </span>
                    {servingToken.is_priority && (
                      <span className="px-2 py-0.5 rounded-md bg-rose-100 text-rose-800 text-xs font-bold flex items-center space-x-1">
                        <Flame className="w-3.5 h-3.5" />
                        <span>EMERGENCY</span>
                      </span>
                    )}
                  </div>
                  <div>
                    <h3 className="text-xl font-bold text-slate-900">{servingToken.patient_name}</h3>
                    <div className="text-xs text-slate-500 font-medium flex flex-wrap items-center gap-2 mt-1">
                      <span className="font-mono font-semibold text-slate-700">UHID: {servingToken.patient_uhid}</span>
                      <span>•</span>
                      <span>Phone: {servingToken.patient_phone}</span>
                      <span>•</span>
                      <span>Source: {servingToken.source}</span>
                    </div>
                  </div>
                </div>

                <div className="bg-slate-50 p-4 rounded-xl border border-slate-100 text-right space-y-1">
                  <div className="text-xs text-slate-500">Call Count</div>
                  <div className="text-lg font-bold text-slate-800">{servingToken.call_count} Times</div>
                  <div className="text-xs text-slate-400">
                    {servingToken.called_at
                      ? `Called at ${new Date(servingToken.called_at).toLocaleTimeString('en-IN', {
                          timeZone: 'Asia/Kolkata',
                        })}`
                      : ''}
                  </div>
                </div>
              </div>
            ) : (
              <div className="py-12 text-center text-slate-400 space-y-3">
                <Users className="w-12 h-12 mx-auto text-slate-300" />
                <p className="text-sm font-medium text-slate-600">No patient currently in cabin.</p>
                <p className="text-xs text-slate-400">Click &quot;Call Next Patient&quot; to advance the queue.</p>
              </div>
            )}
          </div>

          {/* Action Button Bar */}
          <div className="pt-6 border-t border-slate-100 flex flex-wrap items-center gap-3">
            {!servingToken ? (
              <button
                type="button"
                onClick={handleCallNext}
                disabled={
                  actionLoading !== null || snapshot?.is_paused || (snapshot?.waiting_queue.length || 0) === 0
                }
                className="flex-1 py-3 px-5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-sm flex items-center justify-center space-x-2 transition-all shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <FastForward className="w-5 h-5" />
                <span>{t('doctor.callNext')}</span>
              </button>
            ) : (
              <>
                {servingToken.status === 'CALLED' && (
                  <>
                    <button
                      type="button"
                      onClick={() => handleStartConsult(servingToken)}
                      disabled={actionLoading !== null}
                      className="flex-1 py-2.5 px-4 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-bold text-sm flex items-center justify-center space-x-2 transition-all shadow-sm"
                    >
                      <Play className="w-4 h-4" />
                      <span>{t('doctor.startConsultation')}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleRecall(servingToken.id)}
                      disabled={actionLoading !== null}
                      className="py-2.5 px-4 rounded-xl bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 font-semibold text-sm flex items-center space-x-2 transition-colors"
                      title="Re-broadcast Chime and Speech"
                    >
                      <Volume2 className="w-4 h-4" />
                      <span>{t('doctor.recall')}</span>
                    </button>
                  </>
                )}

                {servingToken.status === 'IN_CONSULTATION' && (
                  <button
                    type="button"
                    onClick={() => handleOpenConsultAndFinalize(servingToken)}
                    disabled={actionLoading !== null}
                    className="flex-1 py-2.5 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-sm flex items-center justify-center space-x-2 transition-all shadow-sm"
                  >
                    <FileText className="w-4 h-4" />
                    <span>{t('doctor.completeConsultation')}</span>
                    <ArrowRight className="w-4 h-4" />
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => setHoldModalToken(servingToken)}
                  disabled={actionLoading !== null}
                  className="py-2.5 px-3 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold transition-colors"
                >
                  {t('token.statuses.ON_HOLD')}
                </button>

                <button
                  type="button"
                  onClick={() => setSkipModalToken(servingToken)}
                  disabled={actionLoading !== null}
                  className="py-2.5 px-3 rounded-xl bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-xs font-semibold transition-colors"
                >
                  {t('doctor.skip')}
                </button>
              </>
            )}
          </div>
        </div>

        {/* Right 1 Col: Next Patients Preview & Queue Summary */}
        <div className="bg-white rounded-2xl shadow-sm border border-slate-200/80 p-6 flex flex-col justify-between space-y-5">
          <div>
            <h3 className="text-base font-bold text-slate-900 border-b border-slate-100 pb-3 mb-3">
              Next Patients Up
            </h3>
            {nextPatients.length > 0 ? (
              <div className="space-y-2 mb-5">
                {nextPatients.map((t, i) => (
                  <div
                    key={t.id}
                    className={`p-2.5 rounded-xl border flex items-center justify-between text-xs ${
                      i === 0 ? 'bg-blue-50 border-blue-200' : 'bg-slate-50 border-slate-200/60'
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      <span className="font-mono font-extrabold text-blue-700">{t.display_token}</span>
                      <div>
                        <div className="font-bold text-slate-900">{t.patient_name}</div>
                        <div className="text-[10px] text-slate-500">{t.patient_uhid}</div>
                      </div>
                    </div>
                    {i === 0 && (
                      <span className="px-2 py-0.5 rounded bg-blue-600 text-white text-[10px] font-bold">NEXT</span>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <div className="py-3 text-xs text-slate-400 mb-4">No patients waiting next in line.</div>
            )}

            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 pb-2">Today&apos;s Queue Metrics</h3>
            <div className="grid grid-cols-2 gap-2.5">
              <div className="p-2.5 rounded-xl bg-blue-50/70 border border-blue-100">
                <span className="text-[11px] font-semibold text-blue-800 block">Waiting</span>
                <span className="text-lg font-extrabold text-blue-700">{snapshot?.waiting_queue.length || 0}</span>
              </div>
              <div className="p-2.5 rounded-xl bg-teal-50/70 border border-teal-100">
                <span className="text-[11px] font-semibold text-teal-800 block">Completed</span>
                <span className="text-lg font-extrabold text-teal-700">{snapshot?.completed_count || 0}</span>
              </div>
              <div className="p-2.5 rounded-xl bg-amber-50/70 border border-amber-100">
                <span className="text-[11px] font-semibold text-amber-800 block">Skipped</span>
                <span className="text-lg font-extrabold text-amber-800">{snapshot?.skipped_queue.length || 0}</span>
              </div>
              <div className="p-2.5 rounded-xl bg-purple-50/70 border border-purple-100">
                <span className="text-[11px] font-semibold text-purple-800 block">Total Issued</span>
                <span className="text-lg font-extrabold text-purple-800">
                  {snapshot?.total_assigned_tokens || 0}
                </span>
              </div>
            </div>
          </div>

          <div className="text-[11px] text-slate-400 text-center">
            Clinic Timezone: <span className="font-semibold text-slate-600">Asia/Kolkata (IST)</span>
          </div>
        </div>
      </div>

      {/* Waiting Patients Table */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-200/80 overflow-hidden">
        <div className="p-5 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <Users className="w-5 h-5 text-blue-600" />
            <h2 className="text-base font-bold text-slate-900">
              Waiting Patients ({snapshot?.waiting_queue.length || 0})
            </h2>
          </div>
          <span className="text-xs text-slate-500">Ordered by: {snapshot?.ordering_policy}</span>
        </div>

        {snapshot?.waiting_queue && snapshot.waiting_queue.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm text-slate-700">
              <thead className="bg-slate-50 text-xs uppercase font-semibold text-slate-500 border-b border-slate-200/80">
                <tr>
                  <th className="py-3 px-4">Token #</th>
                  <th className="py-3 px-4">Patient Name &amp; UHID</th>
                  <th className="py-3 px-4">Source</th>
                  <th className="py-3 px-4">Scheduled Slot</th>
                  <th className="py-3 px-4">Est. Wait</th>
                  <th className="py-3 px-4">Priority</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-medium">
                {snapshot.waiting_queue.map((t, idx) => (
                  <tr key={t.id} className={`hover:bg-slate-50/80 transition-colors ${idx === 0 ? 'bg-blue-50/30' : ''}`}>
                    <td className="py-3.5 px-4 font-mono font-bold text-blue-600">
                      <div className="flex items-center space-x-1.5">
                        <span>{t.display_token}</span>
                        {idx === 0 && (
                          <span className="px-1.5 py-0.5 rounded text-[10px] bg-blue-100 text-blue-800 font-sans font-bold">
                            NEXT
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="font-bold text-slate-900">{t.patient_name}</div>
                      <div className="text-xs text-slate-400 font-normal">{t.patient_uhid}</div>
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-700">
                        {t.source}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-xs text-slate-500">{t.scheduled_slot_time || 'Walk-In'}</td>
                    <td className="py-3.5 px-4 text-xs text-slate-600 flex items-center space-x-1 pt-4">
                      <Clock className="w-3.5 h-3.5 text-slate-400" />
                      <span>~{t.estimated_wait_minutes} mins</span>
                    </td>
                    <td className="py-3.5 px-4">
                      <button
                        type="button"
                        onClick={() => handleTogglePriority(t)}
                        disabled={actionLoading !== null}
                        className={`px-2 py-1 rounded-md text-xs font-bold flex items-center space-x-1 transition-colors ${
                          t.is_priority
                            ? 'bg-rose-100 text-rose-800 hover:bg-rose-200'
                            : 'bg-slate-100 text-slate-600 hover:bg-rose-50 hover:text-rose-600'
                        }`}
                        title="Toggle Emergency Priority"
                      >
                        <Flame className="w-3.5 h-3.5" />
                        <span>{t.is_priority ? 'Emergency' : 'Standard'}</span>
                      </button>
                    </td>
                    <td className="py-3.5 px-4 text-right space-x-2">
                      {onOpenConsultation && doctorDetail && (
                        <button
                          type="button"
                          onClick={() => onOpenConsultation(t, doctorDetail)}
                          className="text-xs font-bold text-blue-600 hover:text-blue-800 px-2 py-1 rounded hover:bg-blue-50"
                        >
                          History
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleCancelToken(t.id)}
                        disabled={actionLoading !== null}
                        className="text-xs text-slate-400 hover:text-rose-600 p-1"
                        title="Cancel Token"
                      >
                        <XCircle className="w-4 h-4 inline" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="py-12 text-center text-slate-400 text-sm">
            No waiting patients in queue. Front desk walk-ins or arrived online bookings will appear here automatically.
          </div>
        )}
      </div>

      {/* Secondary Tables: On-Hold, Skipped & Completed Consultations */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Skipped Patients */}
        <div className="bg-white rounded-2xl shadow-sm border border-slate-200/80 p-5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-4">
            <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
              <AlertTriangle className="w-4 h-4 text-rose-500" />
              <span>Skipped Patients ({snapshot?.skipped_queue.length || 0})</span>
            </h3>
          </div>

          {snapshot?.skipped_queue && snapshot.skipped_queue.length > 0 ? (
            <div className="space-y-3">
              {snapshot.skipped_queue.map((t) => (
                <div
                  key={t.id}
                  className="p-3 rounded-xl bg-slate-50 border border-slate-200/60 flex items-center justify-between"
                >
                  <div>
                    <div className="font-mono font-bold text-sm text-slate-800">{t.display_token}</div>
                    <div className="text-xs font-semibold text-slate-900">{t.patient_name}</div>
                    <div className="text-[11px] text-rose-600 mt-0.5">Skipped: {t.skip_reason || 'Absent'}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleReturnSkipped(t.id)}
                    disabled={actionLoading !== null}
                    className="px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold transition-colors"
                  >
                    Return
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <div className="py-8 text-center text-slate-400 text-xs">No skipped patients.</div>
          )}
        </div>

        {/* On-Hold Queue */}
        <div className="bg-white rounded-2xl shadow-sm border border-slate-200/80 p-5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-4">
            <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
              <Clock className="w-4 h-4 text-amber-500" />
              <span>On Hold (Investigations) ({snapshot?.on_hold_queue.length || 0})</span>
            </h3>
          </div>

          {snapshot?.on_hold_queue && snapshot.on_hold_queue.length > 0 ? (
            <div className="space-y-3">
              {snapshot.on_hold_queue.map((t) => (
                <div
                  key={t.id}
                  className="p-3 rounded-xl bg-slate-50 border border-slate-200/60 flex items-center justify-between"
                >
                  <div>
                    <div className="font-mono font-bold text-sm text-slate-800">{t.display_token}</div>
                    <div className="text-xs font-semibold text-slate-900">{t.patient_name}</div>
                    <div className="text-[11px] text-amber-700 mt-0.5">Diagnostic tests pending</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleReturnSkipped(t.id)}
                    disabled={actionLoading !== null}
                    className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold transition-colors"
                  >
                    Resume
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <div className="py-8 text-center text-slate-400 text-xs">No patients currently on hold.</div>
          )}
        </div>

        {/* Completed Consultations Today */}
        <div className="bg-white rounded-2xl shadow-sm border border-slate-200/80 p-5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-4">
            <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
              <CheckCircle className="w-4 h-4 text-emerald-600" />
              <span>Completed Consultations ({completedConsultations.length})</span>
            </h3>
          </div>

          {completedConsultations.length > 0 ? (
            <div className="space-y-3 max-h-72 overflow-y-auto">
              {completedConsultations.map((c) => (
                <div
                  key={c.consultation_id}
                  className="p-3 rounded-xl bg-emerald-50/40 border border-emerald-200/70 flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      {c.display_token && (
                        <span className="font-mono font-bold text-xs text-emerald-700">{c.display_token}</span>
                      )}
                      <span className="text-xs font-bold text-slate-900 truncate">{c.patient_name}</span>
                    </div>
                    <div className="text-[11px] text-slate-500 truncate">{c.chief_complaint}</div>
                    <div className="text-[10px] text-slate-400 mt-0.5">
                      {new Date(c.finalized_at).toLocaleTimeString('en-IN', {
                        timeZone: 'Asia/Kolkata',
                        hour: '2-digit',
                        minute: '2-digit',
                      })}{' '}
                      IST {c.rx_number ? `• ${c.rx_number}` : ''}
                    </div>
                  </div>
                  {onViewCompletedConsultation && doctorDetail && (
                    <button
                      type="button"
                      onClick={() => onViewCompletedConsultation(c, doctorDetail)}
                      className="px-2.5 py-1.5 rounded-lg bg-white border border-emerald-300 hover:bg-emerald-50 text-emerald-800 text-[11px] font-bold flex-shrink-0"
                    >
                      View Record
                    </button>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className="py-8 text-center text-slate-400 text-xs">
              No consultations finalized today yet. Save &amp; finalize from Screen 2 to mark complete.
            </div>
          )}
        </div>
      </div>

      {/* Modal: Skip Patient */}
      {skipModalToken && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-xl space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Skip Token {skipModalToken.display_token}?</h3>
            <p className="text-xs text-slate-500">
              The patient was called but did not enter. Provide a reason to mark them as SKIPPED.
            </p>
            <div>
              <label className="text-xs font-semibold text-slate-700 block mb-1">Reason for Skip:</label>
              <input
                type="text"
                value={skipReason}
                onChange={(e) => setSkipReason(e.target.value)}
                placeholder="e.g. Absent when called 3 times"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
              />
            </div>
            <div className="flex items-center justify-end space-x-3 pt-3">
              <button
                type="button"
                onClick={() => setSkipModalToken(null)}
                className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmSkip}
                disabled={actionLoading !== null}
                className="px-4 py-2 text-xs font-bold bg-amber-600 hover:bg-amber-700 text-white rounded-lg"
              >
                Confirm Skip
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Put on Hold */}
      {holdModalToken && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-xl space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Hold Token {holdModalToken.display_token}?</h3>
            <p className="text-xs text-slate-500">
              Place the patient on hold while awaiting lab tests, radiology, or vitals observation.
            </p>
            <div>
              <label className="text-xs font-semibold text-slate-700 block mb-1">Investigation Details:</label>
              <input
                type="text"
                value={holdReason}
                onChange={(e) => setHoldReason(e.target.value)}
                placeholder="e.g. Sent for Blood Glucose & ECG"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
              />
            </div>
            <div className="flex items-center justify-end space-x-3 pt-3">
              <button
                type="button"
                onClick={() => setHoldModalToken(null)}
                className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmHold}
                disabled={actionLoading !== null}
                className="px-4 py-2 text-xs font-bold bg-blue-600 hover:bg-blue-700 text-white rounded-lg"
              >
                Confirm Hold
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Pause Queue */}
      {pauseModalOpen && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-xl space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Pause Daily Queue?</h3>
            <p className="text-xs text-slate-500">
              Temporarily halts next-patient calls. The TV waiting room display will update to show &quot;Doctor Briefly
              Unavailable / On Break&quot;.
            </p>
            <div>
              <label className="text-xs font-semibold text-slate-700 block mb-1">Pause Reason:</label>
              <input
                type="text"
                value={pauseReason}
                onChange={(e) => setPauseReason(e.target.value)}
                placeholder="e.g. Stepped out for clinical emergency"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
              />
            </div>
            <div className="flex items-center justify-end space-x-3 pt-3">
              <button
                type="button"
                onClick={() => setPauseModalOpen(false)}
                className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmPause}
                disabled={actionLoading !== null}
                className="px-4 py-2 text-xs font-bold bg-amber-600 hover:bg-amber-700 text-white rounded-lg"
              >
                Confirm Pause
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
