import React, { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { formatLocaleNumber, SupportedLanguage } from '../localization';
import {
  Calendar,
  Search,
  CheckCircle,
  XCircle,
  RotateCcw,
  Flame,
  UserCheck,
  AlertCircle,
  UserPlus,
} from 'lucide-react';
import { formatCabinLabel } from '../services/api';
import {
  listAppointments,
  getAppointmentSummary,
  checkInAppointment,
  cancelAppointment,
  markNoShow,
  AppointmentItem,
  AppointmentSummaryData,
} from '../services/appointmentApi';
import { fetchDoctors, DoctorSummary } from '../services/doctorApi';
import { createQueueWebSocket } from '../services/queueApi';

interface TodayPatientListProps {
  clinicId?: string;
  onNavigateToWalkIn?: (patientId?: string) => void;
}

export const TodayPatientList: React.FC<TodayPatientListProps> = ({ clinicId, onNavigateToWalkIn }) => {
  const { t, i18n } = useTranslation();
  const activeLang = ((i18n.language || 'en').slice(0, 2) as SupportedLanguage) || 'en';
  // Filters
  const todayStr = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
  const [selectedDate, setSelectedDate] = useState<string>(todayStr);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [selectedDoctorId, setSelectedDoctorId] = useState<string>('');
  const [selectedStatus, setSelectedStatus] = useState<string>('ALL');

  // Data
  const [appointments, setAppointments] = useState<AppointmentItem[]>([]);
  const [summary, setSummary] = useState<AppointmentSummaryData | null>(null);
  const [doctors, setDoctors] = useState<DoctorSummary[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [toastMessage, setToastMessage] = useState<{ text: string; isError?: boolean } | null>(null);

  // Modals
  const [checkInModalItem, setCheckInModalItem] = useState<AppointmentItem | null>(null);
  const [isPriority, setIsPriority] = useState<boolean>(false);
  const [priorityReason, setPriorityReason] = useState<string>('');

  const [cancelModalItem, setCancelModalItem] = useState<AppointmentItem | null>(null);
  const [cancelReason, setCancelReason] = useState<string>('');

  const showToast = (text: string, isError = false) => {
    setToastMessage({ text, isError });
    setTimeout(() => setToastMessage(null), 4000);
  };

  // 1. Load Doctors
  useEffect(() => {
    async function loadDoctors() {
      try {
        const docList = await fetchDoctors({ is_available_only: false });
        setDoctors(docList);
      } catch (err) {
        console.warn('Failed to load doctors list:', err);
      }
    }
    loadDoctors();
  }, []);

  // 2. Fetch Appointments & KPI Summary
  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [aptList, sumData] = await Promise.all([
        listAppointments({
          target_date: selectedDate,
          doctor_id: selectedDoctorId || undefined,
          status: selectedStatus !== 'ALL' ? selectedStatus : undefined,
          q: searchQuery.trim() || undefined,
        }),
        getAppointmentSummary(selectedDate),
      ]);
      setAppointments(aptList);
      setSummary(sumData);
    } catch (err: any) {
      showToast(err?.response?.data?.message || err?.response?.data?.detail || 'Failed to load appointments.', true);
    } finally {
      setLoading(false);
    }
  }, [selectedDate, selectedDoctorId, selectedStatus, searchQuery]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // 3. Real-Time WebSocket Updates & 15s Polling
  useEffect(() => {
    let ws: WebSocket | null = null;
    try {
      ws = createQueueWebSocket(clinicId || 'default', 'reception', (event) => {
        if (event.event && event.event !== 'QUEUE_SNAPSHOT') {
          fetchData();
        }
      });
    } catch (e) {
      console.warn('WebSocket connection not available:', e);
    }

    const interval = setInterval(fetchData, 15000);

    return () => {
      clearInterval(interval);
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };
  }, [clinicId, fetchData]);

  // Desk Actions
  const handleConfirmCheckIn = async () => {
    if (!checkInModalItem) return;
    if (isPriority && !priorityReason.trim()) {
      showToast('Please specify reason for emergency / senior priority', true);
      return;
    }
    setActionLoading(`checkin_${checkInModalItem.id}`);
    try {
      await checkInAppointment(checkInModalItem.id, {
        is_priority: isPriority,
        priority_reason: isPriority ? priorityReason.trim() : undefined,
      });
      showToast(`Checked in ${checkInModalItem.patient_name}. Token activated in live queue!`);
      setCheckInModalItem(null);
      setIsPriority(false);
      setPriorityReason('');
      fetchData();
    } catch (err: any) {
      showToast(err?.response?.data?.message || err?.response?.data?.detail || 'Check-in failed.', true);
    } finally {
      setActionLoading(null);
    }
  };

  const handleConfirmCancel = async () => {
    if (!cancelModalItem) return;
    if (!cancelReason.trim()) {
      showToast('Cancellation reason is mandatory.', true);
      return;
    }
    setActionLoading(`cancel_${cancelModalItem.id}`);
    try {
      await cancelAppointment(cancelModalItem.id, {
        cancellation_reason: cancelReason.trim(),
      });
      showToast(`Cancelled appointment for ${cancelModalItem.patient_name}. Slot freed.`);
      setCancelModalItem(null);
      setCancelReason('');
      fetchData();
    } catch (err: any) {
      showToast(err?.response?.data?.message || err?.response?.data?.detail || 'Cancellation failed.', true);
    } finally {
      setActionLoading(null);
    }
  };

  const handleMarkNoShow = async (item: AppointmentItem) => {
    if (!window.confirm(`Mark ${item.patient_name} as NO-SHOW? Reserved token will be cancelled.`)) {
      return;
    }
    setActionLoading(`noshow_${item.id}`);
    try {
      await markNoShow(item.id);
      showToast(`Marked ${item.patient_name} as No-Show.`);
      fetchData();
    } catch (err: any) {
      showToast(err?.response?.data?.message || err?.response?.data?.detail || 'No-show action failed.', true);
    } finally {
      setActionLoading(null);
    }
  };

  return (
    <div className="space-y-6 min-w-0">
      {/* Toast Notification */}
      {toastMessage && (
        <div
          className={`p-4 rounded-xl border flex items-center justify-between text-sm font-semibold transition-all shadow-sm ${
            toastMessage.isError
              ? 'bg-rose-50 border-rose-200 text-rose-800'
              : 'bg-teal-50 border-teal-200 text-teal-800'
          }`}
        >
          <div className="flex items-center space-x-2">
            {toastMessage.isError ? (
              <AlertCircle className="w-5 h-5 text-rose-600 flex-shrink-0" />
            ) : (
              <CheckCircle className="w-5 h-5 text-teal-600 flex-shrink-0" />
            )}
            <span>{toastMessage.text}</span>
          </div>
          <button onClick={() => setToastMessage(null)} className="text-xs opacity-70 hover:opacity-100">
            {t('buttons.close')}
          </button>
        </div>
      )}

      {/* KPI Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 sm:gap-4 w-full min-w-0">
        <div className="p-3 sm:p-4 rounded-2xl bg-white border border-slate-200/80 shadow-sm min-w-0">
          <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
            {t('owner.totalAppointments')}
          </div>
          <div className="text-2xl font-black text-slate-900 mt-1">
            {formatLocaleNumber(summary?.total_appointments ?? 0, activeLang, 0)}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">{t('appointment.today')}</div>
        </div>

        <div className="p-4 rounded-2xl bg-white border border-blue-100 shadow-sm">
          <div className="text-xs font-semibold text-blue-600 uppercase tracking-wider">
            {t('token.statuses.CONFIRMED')}
          </div>
          <div className="text-2xl font-black text-blue-600 mt-1">
            {formatLocaleNumber(summary?.confirmed ?? 0, activeLang, 0)}
          </div>
          <div className="text-[11px] text-blue-400 mt-0.5">{t('token.statuses.RESERVED')}</div>
        </div>

        <div className="p-4 rounded-2xl bg-white border border-teal-100 shadow-sm">
          <div className="text-xs font-semibold text-teal-600 uppercase tracking-wider">
            {t('token.statuses.CHECKED_IN')}
          </div>
          <div className="text-2xl font-black text-teal-600 mt-1">
            {formatLocaleNumber(summary?.checked_in ?? 0, activeLang, 0)}
          </div>
          <div className="text-[11px] text-teal-500 mt-0.5">{t('token.statuses.WAITING')}</div>
        </div>

        <div className="p-4 rounded-2xl bg-white border border-emerald-100 shadow-sm">
          <div className="text-xs font-semibold text-emerald-600 uppercase tracking-wider">
            {t('token.statuses.COMPLETED')}
          </div>
          <div className="text-2xl font-black text-emerald-600 mt-1">
            {formatLocaleNumber(summary?.completed ?? 0, activeLang, 0)}
          </div>
          <div className="text-[11px] text-emerald-500 mt-0.5">{t('owner.completedConsults')}</div>
        </div>

        <div className="p-4 rounded-2xl bg-white border border-rose-100 shadow-sm">
          <div className="text-xs font-semibold text-rose-600 uppercase tracking-wider">
            {t('token.statuses.CANCELLED')}
          </div>
          <div className="text-2xl font-black text-rose-600 mt-1">
            {formatLocaleNumber(summary?.cancelled ?? 0, activeLang, 0)}
          </div>
          <div className="text-[11px] text-rose-400 mt-0.5">{t('owner.cancelledAppointments')}</div>
        </div>

        <div className="p-4 rounded-2xl bg-white border border-amber-100 shadow-sm">
          <div className="text-xs font-semibold text-amber-700 uppercase tracking-wider">
            {t('token.statuses.NO_SHOW')}
          </div>
          <div className="text-2xl font-black text-amber-700 mt-1">
            {formatLocaleNumber(summary?.no_show ?? 0, activeLang, 0)}
          </div>
          <div className="text-[11px] text-amber-500 mt-0.5">{t('owner.noShowPatients')}</div>
        </div>
      </div>

      {/* Filter & Action Toolbar */}
      <div className="bg-white p-4 sm:p-5 rounded-2xl border border-slate-200/80 shadow-sm space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 shrink-0 rounded-xl bg-blue-50 border border-blue-200/60 flex items-center justify-center text-blue-600 font-bold">
              <Calendar className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base sm:text-lg font-bold text-slate-900">{t('reception.tabTodayList')}</h2>
              <p className="text-xs text-slate-500">{t('reception.subtitle')}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {onNavigateToWalkIn && (
              <button
                onClick={() => onNavigateToWalkIn()}
                className="py-2.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs sm:text-sm flex items-center space-x-2 transition-all shadow-sm"
              >
                <UserPlus className="w-4 h-4" />
                <span>{t('reception.tabWalkIn')}</span>
              </button>
            )}

            <button
              onClick={fetchData}
              disabled={loading}
              className="p-2.5 rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 text-xs font-semibold flex items-center space-x-1.5 transition-colors"
              title={t('buttons.refresh')}
            >
              <RotateCcw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
              <span className="hidden sm:inline">{t('buttons.refresh')}</span>
            </button>
          </div>
        </div>

        {/* Filter Controls Row */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-3 border-t border-slate-100">
          {/* Search Input */}
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={t('patient.searchPlaceholder')}
              className="w-full pl-9 pr-3 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white"
            />
          </div>

          {/* Date Picker */}
          <div className="relative">
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              className="w-full px-3 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white font-medium"
            />
          </div>

          {/* Doctor Filter */}
          <div className="relative">
            <select
              value={selectedDoctorId}
              onChange={(e) => setSelectedDoctorId(e.target.value)}
              className="w-full px-3 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white font-medium"
            >
              <option value="">{t('reception.allDoctors')}</option>
              {doctors.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.full_name} ({d.primary_specialty?.name || 'General'}) - {t('appointment.cabin')}{' '}
                  {d.room_number || '101'}
                </option>
              ))}
            </select>
          </div>

          {/* Status Filter */}
          <div className="relative">
            <select
              value={selectedStatus}
              onChange={(e) => setSelectedStatus(e.target.value)}
              className="w-full px-3 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white font-medium"
            >
              <option value="ALL">{t('reception.allStatuses')}</option>
              <option value="CONFIRMED">{t('token.statuses.CONFIRMED')}</option>
              <option value="CHECKED_IN">{t('token.statuses.CHECKED_IN')}</option>
              <option value="COMPLETED">{t('token.statuses.COMPLETED')}</option>
              <option value="CANCELLED">{t('token.statuses.CANCELLED')}</option>
              <option value="NO_SHOW">{t('token.statuses.NO_SHOW')}</option>
            </select>
          </div>
        </div>
      </div>

      {/* Today's Patient Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden w-full max-w-full min-w-0">
        <div className="p-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Appointments List ({appointments.length})
          </div>
          <div className="text-xs text-slate-400">
            Timezone: <span className="font-semibold text-slate-600">Asia/Kolkata</span>
          </div>
        </div>

        {appointments.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs sm:text-sm text-slate-700">
              <thead className="bg-slate-50 text-[11px] uppercase font-bold text-slate-500 border-b border-slate-200/80">
                <tr>
                  <th className="py-3 px-4">Appointment ID</th>
                  <th className="py-3 px-4">Patient UHID</th>
                  <th className="py-3 px-4">Patient Name</th>
                  <th className="py-3 px-4">Doctor & Room</th>
                  <th className="py-3 px-4">Specialty</th>
                  <th className="py-3 px-4">Token #</th>
                  <th className="py-3 px-4">Appt Time</th>
                  <th className="py-3 px-4">Check-in Status</th>
                  <th className="py-3 px-4">Queue Status</th>
                  <th className="py-3 px-4 text-right">Desk Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-medium">
                {appointments.map((apt) => {
                  const isCheckedIn = apt.is_arrived || apt.status === 'CHECKED_IN';
                  const isPending = apt.status === 'CONFIRMED' && !isCheckedIn;

                  return (
                    <tr
                      key={apt.id}
                      className={`hover:bg-slate-50/80 transition-colors ${
                        isCheckedIn ? 'bg-teal-50/20' : ''
                      }`}
                    >
                      {/* 1. Appointment ID */}
                      <td className="py-3.5 px-4 font-mono text-[11px] text-slate-500">
                        <span title={apt.id}>{apt.id.slice(0, 8)}...</span>
                      </td>

                      {/* 2. Patient ID (UHID) */}
                      <td className="py-3.5 px-4 font-mono font-bold text-blue-600">
                        {apt.patient_uhid}
                      </td>

                      {/* 3. Patient Name */}
                      <td className="py-3.5 px-4">
                        <div className="font-bold text-slate-900">{apt.patient_name}</div>
                        <div className="text-[11px] text-slate-400 font-normal">{apt.patient_phone}</div>
                      </td>

                      {/* 4. Doctor */}
                      <td className="py-3.5 px-4">
                        <div className="font-semibold text-slate-800">{apt.doctor_name}</div>
                        <div className="text-[11px] text-slate-500 font-mono">{formatCabinLabel(apt.doctor_room_number, '101')}</div>
                      </td>

                      {/* 5. Specialty */}
                      <td className="py-3.5 px-4">
                        <span className="px-2 py-0.5 rounded-md text-[11px] font-semibold bg-blue-50 text-blue-700 border border-blue-200/60">
                          {apt.doctor_specialty}
                        </span>
                      </td>

                      {/* 6. Token Number */}
                      <td className="py-3.5 px-4 font-mono">
                        {apt.display_token ? (
                          <span
                            className={`px-2 py-1 rounded-lg text-xs font-black font-mono tracking-tight ${
                              isCheckedIn
                                ? 'bg-teal-100 text-teal-800 border border-teal-300'
                                : 'bg-slate-100 text-slate-700 border border-slate-200'
                            }`}
                          >
                            {apt.display_token}
                          </span>
                        ) : (
                          <span className="text-slate-400 text-xs italic">Pending</span>
                        )}
                      </td>

                      {/* 7. Appointment Time */}
                      <td className="py-3.5 px-4 text-xs font-semibold text-slate-600">
                        {apt.slot_start_time.slice(0, 5)} - {apt.slot_end_time.slice(0, 5)}
                      </td>

                      {/* 8. Check-in Status */}
                      <td className="py-3.5 px-4">
                        {isCheckedIn ? (
                          <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-teal-100 text-teal-800 flex items-center space-x-1 w-max">
                            <CheckCircle className="w-3.5 h-3.5" />
                            <span>Checked-in</span>
                          </span>
                        ) : apt.status === 'CANCELLED' ? (
                          <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-rose-100 text-rose-800 w-max block">
                            Cancelled
                          </span>
                        ) : apt.status === 'NO_SHOW' ? (
                          <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-amber-100 text-amber-800 w-max block">
                            No-Show
                          </span>
                        ) : (
                          <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-amber-50 text-amber-700 border border-amber-200 w-max block">
                            Pending Arrival
                          </span>
                        )}
                      </td>

                      {/* 9. Queue Status */}
                      <td className="py-3.5 px-4">
                        <span
                          className={`px-2.5 py-1 rounded-full text-[11px] font-extrabold tracking-wide uppercase ${
                            apt.token_status === 'IN_CONSULTATION'
                              ? 'bg-emerald-100 text-emerald-800'
                              : apt.token_status === 'CALLED'
                              ? 'bg-blue-100 text-blue-800 animate-pulse'
                              : apt.token_status === 'WAITING'
                              ? 'bg-slate-100 text-slate-700'
                              : apt.token_status === 'COMPLETED'
                              ? 'bg-slate-200 text-slate-600'
                              : 'bg-slate-100 text-slate-400'
                          }`}
                        >
                          {apt.token_status || apt.status}
                        </span>
                      </td>

                      {/* 10. Desk Actions */}
                      <td className="py-3.5 px-4 text-right">
                        <div className="flex items-center justify-end space-x-1.5">
                          {isPending && (
                            <>
                              <button
                                onClick={() => setCheckInModalItem(apt)}
                                disabled={actionLoading !== null}
                                className="px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold flex items-center space-x-1 shadow-sm transition-colors"
                              >
                                <UserCheck className="w-3.5 h-3.5" />
                                <span>Check In</span>
                              </button>

                              <button
                                onClick={() => setCancelModalItem(apt)}
                                disabled={actionLoading !== null}
                                className="p-1.5 rounded-lg hover:bg-rose-50 text-slate-400 hover:text-rose-600 transition-colors"
                                title="Cancel Appointment"
                              >
                                <XCircle className="w-4 h-4" />
                              </button>

                              <button
                                onClick={() => handleMarkNoShow(apt)}
                                disabled={actionLoading !== null}
                                className="px-2 py-1.5 rounded-lg hover:bg-amber-50 text-amber-700 text-[11px] font-semibold border border-amber-200 transition-colors"
                                title="Mark as No-Show"
                              >
                                No-Show
                              </button>
                            </>
                          )}

                          {isCheckedIn && apt.status === 'CHECKED_IN' && (
                            <span className="text-[11px] text-teal-700 font-bold flex items-center space-x-1">
                              <CheckCircle className="w-3.5 h-3.5 text-teal-600" />
                              <span>Live in Queue</span>
                            </span>
                          )}

                          {(apt.status === 'COMPLETED' || apt.status === 'CANCELLED' || apt.status === 'NO_SHOW') && (
                            <span className="text-xs text-slate-400 font-medium">Archived</span>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="py-16 text-center text-slate-400 space-y-2">
            <Calendar className="w-10 h-10 mx-auto text-slate-300" />
            <p className="text-sm font-semibold text-slate-600">No appointments found matching filters.</p>
            <p className="text-xs text-slate-400">
              Try changing the target date, doctor filter, or register a new walk-in patient.
            </p>
          </div>
        )}
      </div>

      {/* Modal: Patient Arrival Check-In */}
      {checkInModalItem && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-xl space-y-4">
            <div className="flex items-center space-x-3 text-teal-600">
              <UserCheck className="w-6 h-6" />
              <h3 className="text-lg font-bold text-slate-900">Confirm Patient Arrival</h3>
            </div>

            <p className="text-xs text-slate-500 leading-relaxed">
              Verify that the patient is physically present at the front desk. Confirming check-in will activate their
              pre-reserved token in Dr. {checkInModalItem.doctor_name}'s live daily queue.
            </p>

            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 space-y-1.5 text-xs text-slate-700">
              <div className="flex justify-between">
                <span className="text-slate-400 font-medium">Patient:</span>
                <span className="font-bold text-slate-900">{checkInModalItem.patient_name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400 font-medium">UHID:</span>
                <span className="font-mono font-bold text-blue-600">{checkInModalItem.patient_uhid}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400 font-medium">Doctor:</span>
                <span className="font-semibold text-slate-800">{checkInModalItem.doctor_name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400 font-medium">Slot Time:</span>
                <span className="font-semibold text-slate-800">
                  {checkInModalItem.slot_start_time.slice(0, 5)} - {checkInModalItem.slot_end_time.slice(0, 5)}
                </span>
              </div>
              {checkInModalItem.display_token && (
                <div className="flex justify-between pt-1 border-t border-slate-200">
                  <span className="text-slate-400 font-medium">Reserved Token:</span>
                  <span className="font-mono font-black text-teal-700">{checkInModalItem.display_token}</span>
                </div>
              )}
            </div>

            {/* Emergency / Senior Priority Toggle */}
            <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200/80 space-y-2">
              <label className="flex items-center space-x-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={isPriority}
                  onChange={(e) => setIsPriority(e.target.checked)}
                  className="rounded text-amber-600 focus:ring-amber-500 w-4 h-4"
                />
                <span className="text-xs font-bold text-amber-900 flex items-center space-x-1">
                  <Flame className="w-3.5 h-3.5 text-amber-600" />
                  <span>Emergency / Senior Citizen Priority Override</span>
                </span>
              </label>

              {isPriority && (
                <input
                  type="text"
                  value={priorityReason}
                  onChange={(e) => setPriorityReason(e.target.value)}
                  placeholder="Specify clinical or triage justification (Mandatory)"
                  className="w-full px-3 py-1.5 text-xs border border-amber-300 rounded-lg focus:ring-2 focus:ring-amber-500 focus:outline-none bg-white"
                />
              )}
            </div>

            <div className="flex items-center justify-end space-x-3 pt-2">
              <button
                onClick={() => {
                  setCheckInModalItem(null);
                  setIsPriority(false);
                  setPriorityReason('');
                }}
                className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-xl"
              >
                Cancel
              </button>
              <button
                onClick={handleConfirmCheckIn}
                disabled={actionLoading !== null}
                className="px-5 py-2 text-xs font-bold bg-teal-600 hover:bg-teal-700 text-white rounded-xl shadow-sm transition-colors"
              >
                Confirm & Activate Token
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Cancel Appointment */}
      {cancelModalItem && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-xl space-y-4">
            <div className="flex items-center space-x-3 text-rose-600">
              <XCircle className="w-6 h-6" />
              <h3 className="text-lg font-bold text-slate-900">Cancel Appointment</h3>
            </div>

            <p className="text-xs text-slate-500 leading-relaxed">
              Cancelling will release the consultation slot for rebooking and cancel any pre-reserved token number.
              Cancelled token numbers are permanently retired and never reused.
            </p>

            <div>
              <label className="text-xs font-semibold text-slate-700 block mb-1">
                Mandatory Cancellation Reason:
              </label>
              <input
                type="text"
                value={cancelReason}
                onChange={(e) => setCancelReason(e.target.value)}
                placeholder="e.g. Patient requested cancellation over phone"
                className="w-full px-3 py-2 text-xs sm:text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-rose-500 focus:outline-none"
              />
            </div>

            <div className="flex items-center justify-end space-x-3 pt-2">
              <button
                onClick={() => {
                  setCancelModalItem(null);
                  setCancelReason('');
                }}
                className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-xl"
              >
                Back
              </button>
              <button
                onClick={handleConfirmCancel}
                disabled={actionLoading !== null}
                className="px-5 py-2 text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white rounded-xl shadow-sm transition-colors"
              >
                Confirm Cancellation
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
