/**
 * Patient Portal: Doctor Directory, Slot Booking, and Appointment Management
 * Trilingual support (English, Hindi, Odia).
 * Strict TypeScript adherence (Rules 3, 5, 6, 7, 17, 18, 21).
 */

import React, { useEffect, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  fetchSpecialties,
  fetchDoctors,
  fetchDoctorSlots,
  DoctorSummary,
  TimeSlotItem,
} from '../services/doctorApi';
import {
  bookAppointment,
  cancelAppointment,
  checkInAppointment,
  rescheduleAppointment,
  getMyAppointments,
  AppointmentItem,
  AppointmentCreatePayload,
} from '../services/appointmentApi';
import {
  fetchCurrentUser,
  login,
  logout,
  registerPatientAccount,
  UserProfile,
} from '../services/authApi';
import {
  createQueueWebSocket,
  getMyQueueStatus,
  PatientLiveQueueItem,
} from '../services/queueApi';
import { Button } from '../components/ui/Button';
import { Badge } from '../components/ui/Badge';
import { Card } from '../components/ui/Card';
import { SupportedLanguage } from '../localization';

interface DoctorDirectoryProps {
  currentLanguage: SupportedLanguage;
}

interface ApiError {
  response?: {
    data?: {
      error?: {
        message?: string;
      };
      detail?: string;
    };
  };
}

const UI_TEXT = {
  en: {
    title: 'Specialist Directory & Slot Booking',
    subtitle: 'Browse accredited specialists, view real-time cabin availability, and reserve consultation slots.',
    tab_directory: 'Specialist Directory',
    tab_my_appointments: 'My Appointments & Tokens',
    all_specialties: 'All Specialties',
    search_placeholder: 'Search doctor, specialty, or qualification...',
    fee_label: 'Consultation Fee',
    cabin_label: 'Cabin',
    working_days: 'Consulting Days',
    view_slots: 'View Available Slots',
    on_leave_badge: 'On Leave',
    select_date: 'Select Consultation Date',
    today: 'Today',
    tomorrow: 'Tomorrow',
    no_slots_title: 'No Slots Available',
    morning_shift: 'Morning Shift',
    evening_shift: 'Evening Shift',
    book_slot: 'Reserve Consultation Slot',
    selected_summary: 'Appointment Reservation Summary',
    patient_details: 'Patient Information',
    name_label: 'Full Name',
    phone_label: 'Phone Number (10 digits)',
    age_label: 'Age (Years)',
    gender_label: 'Gender',
    reason_label: 'Chief Medical Concern / Visit Reason',
    confirm_reservation: 'Confirm Appointment & Reserve Token',
    success_title: 'Appointment Confirmed & Token Pre-Reserved',
    token_notice: 'Important: Creating an appointment reserves your slot. Physical check-in at the clinic reception activates your token into the live queue.',
    btn_cancel: 'Cancel',
    btn_reschedule: 'Reschedule',
    cancel_modal_title: 'Cancel Appointment',
    cancel_reason: 'Cancellation Reason',
    reschedule_modal_title: 'Reschedule Consultation',
    reschedule_reason: 'Reason for Rescheduling',
    select_new_slot: 'Choose New Discrete Slot',
    no_my_appointments: 'No appointment history found for your account.',
    close: 'Close',
  },
  hi: {
    title: 'विशेषज्ञ निर्देशिका एवं स्लॉट बुकिंग',
    subtitle: 'अनुभवी चिकित्सकों को देखें, लाइव केबिन उपलब्धता जांचें और परामर्श समय आरक्षित करें।',
    tab_directory: 'विशेषज्ञ सूची',
    tab_my_appointments: 'मेरे अपॉइंटमेंट्स एवं टोकन',
    all_specialties: 'सभी विशेषज्ञताएं',
    search_placeholder: 'डॉक्टर, विशेषज्ञता या योग्यता खोजें...',
    fee_label: 'परामर्श शुल्क',
    cabin_label: 'केबिन',
    working_days: 'परामर्श दिवस',
    view_slots: 'उपलब्ध समय देखें',
    on_leave_badge: 'छुट्टी पर',
    select_date: 'परामर्श की तारीख चुनें',
    today: 'आज',
    tomorrow: 'कल',
    no_slots_title: 'कोई समय उपलब्ध नहीं है',
    morning_shift: 'सुबह की शिफ्ट',
    evening_shift: 'शाम की शिफ्ट',
    book_slot: 'परामर्श स्लॉट आरक्षित करें',
    selected_summary: 'अपॉइंटमेंट सारांश',
    patient_details: 'मरीज का विवरण',
    name_label: 'पूरा नाम',
    phone_label: 'मोबाइल नंबर',
    age_label: 'उम्र (वर्ष)',
    gender_label: 'लिंग',
    reason_label: 'समस्या / परामर्श का कारण',
    confirm_reservation: 'अपॉइंटमेंट की पुष्टि करें एवं टोकन सुरक्षित करें',
    success_title: 'अपॉइंटमेंट स्वीकृत एवं टोकन आरक्षित',
    token_notice: 'महत्वपूर्ण: क्लिनिक डेस्क पर आगमन चेक-इन करने पर आपका टोकन लाइव कतार में सक्रिय होगा।',
    btn_cancel: 'रद्द करें',
    btn_reschedule: 'पुनर्निर्धारित करें',
    cancel_modal_title: 'अपॉइंटमेंट रद्द करें',
    cancel_reason: 'रद्द करने का कारण',
    reschedule_modal_title: 'अपॉइंटमेंट पुनर्निर्धारित करें',
    reschedule_reason: 'पुनर्निर्धारण का कारण',
    select_new_slot: 'नया स्लॉट चुनें',
    no_my_appointments: 'आपके खाते में कोई अपॉइंटमेंट नहीं मिला।',
    close: 'बंद करें',
  },
  or: {
    title: 'ବିଶେଷଜ୍ଞ ଡାକ୍ତର ତାଲିକା ଏବଂ ସ୍ଲଟ୍ ବୁକିଂ',
    subtitle: 'ପ୍ରମାଣିତ ଡାକ୍ତରଙ୍କୁ ବାଛନ୍ତୁ, ଲାଇଭ୍ କ୍ୟାବିନ୍ ସ୍ଥିତି ଦେଖନ୍ତୁ ଏବଂ ପରାମର୍ଶ ସମୟ ସଂରକ୍ଷଣ କରନ୍ତୁ।',
    tab_directory: 'ଡାକ୍ତର ତାଲିକା',
    tab_my_appointments: 'ମୋର ଆପଏଣ୍ଟମେଣ୍ଟ ଓ ଟୋକନ୍',
    all_specialties: 'ସମସ୍ତ ବିଭାଗ',
    search_placeholder: 'ଡାକ୍ତର, ବିଶେଷଜ୍ଞତା କିମ୍ବା ଶିକ୍ଷାଗତ ଯୋଗ୍ୟତା ଖୋଜନ୍ତୁ...',
    fee_label: 'ପରାମର୍ଶ ଫିସ୍',
    cabin_label: 'କ୍ୟାବିନ୍',
    working_days: 'ପରାମର୍ଶ ଦିବସ',
    view_slots: 'ଉପଲବ୍ଧ ସମୟ ଦେଖନ୍ତୁ',
    on_leave_badge: 'ଛୁଟିରେ ଅଛନ୍ତି',
    select_date: 'ପରାମର୍ଶ ତାରିଖ ବାଛନ୍ତୁ',
    today: 'ଆଜି',
    tomorrow: 'ଆସନ୍ତାକାଲି',
    no_slots_title: 'କୌଣସି ସମୟ ଉପଲବ୍ଧ ନାହିଁ',
    morning_shift: 'ପ୍ରଭାତ ସିଫ୍ଟ',
    evening_shift: 'ସନ୍ଧ୍ୟା ସିଫ୍ଟ',
    book_slot: 'ପରାମର୍ଶ ସମୟ ବୁକ୍ କରନ୍ତୁ',
    selected_summary: 'ଆପଏଣ୍ଟମେଣ୍ଟ ସାରାଂଶ',
    patient_details: 'ରୋଗୀଙ୍କ ବିବରଣୀ',
    name_label: 'ପୂରା ନାମ',
    phone_label: 'ଫୋନ୍ ନମ୍ବର',
    age_label: 'ବୟସ (ବର୍ଷ)',
    gender_label: 'ଲିଙ୍ଗ',
    reason_label: 'ରୋଗ କିମ୍ବା ପରାମର୍ଶର କାରଣ',
    confirm_reservation: 'ନିଶ୍ଚିତ କରନ୍ତୁ ଏବଂ ଟୋକନ୍ ସଂରକ୍ଷଣ କରନ୍ତୁ',
    success_title: 'ଆପଏଣ୍ଟମେଣ୍ଟ ନିଶ୍ଚିତ ହେଲା ଏବଂ ଟୋକନ୍ ସଂରକ୍ଷିତ ହେଲା',
    token_notice: 'ଜରୁରୀ: କ୍ଲିନିକ୍ ଡେସ୍କରେ ପହଞ୍ଚି ଚେକ୍-ଇନ୍ କଲେ ହିଁ ଆପଣଙ୍କ ଟୋକନ୍ ଲାଇଭ୍ ଧାଡ଼ିରେ ଯୋଡ଼ି ହେବ।',
    btn_cancel: 'ବାତିଲ କରନ୍ତୁ',
    btn_reschedule: 'ସମୟ ବଦଳାନ୍ତୁ',
    cancel_modal_title: 'ଆପଏଣ୍ଟମେଣ୍ଟ ବାତିଲ କରନ୍ତୁ',
    cancel_reason: 'ବାତିଲ କରିବାର କାରଣ',
    reschedule_modal_title: 'ଆପଏଣ୍ଟମେଣ୍ଟ ପୁନଃନିର୍ଦ୍ଧାରଣ କରନ୍ତୁ',
    reschedule_reason: 'ପରିବର୍ତ୍ତନର କାରଣ',
    select_new_slot: 'ନୂତନ ସ୍ଲଟ୍ ଚୟନ କରନ୍ତୁ',
    no_my_appointments: 'କୌଣସି ଆପଏଣ୍ଟମେଣ୍ଟ ମିଳିଲା ନାହିଁ।',
    close: 'ବନ୍ଦ କରନ୍ତୁ',
  },
};

export const DoctorDirectory: React.FC<DoctorDirectoryProps> = ({ currentLanguage }) => {
  const queryClient = useQueryClient();
  const lang = currentLanguage in UI_TEXT ? currentLanguage : 'en';
  const txt = UI_TEXT[lang];

  // Active view tab
  const [activeTab, setActiveTab] = useState<'directory' | 'my-appointments'>('directory');

  // Authenticated patient session state (HttpOnly cookie)
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register'>('register');
  const [loginId, setLoginId] = useState('');
  const [loginPw, setLoginPw] = useState('');
  const [regName, setRegName] = useState('');
  const [regPhone, setRegPhone] = useState('');
  const [regGender, setRegGender] = useState<'MALE' | 'FEMALE' | 'OTHER'>('MALE');
  const [regAge, setRegAge] = useState<number | ''>(28);
  const [regPassword, setRegPassword] = useState('');
  const [authBusy, setAuthBusy] = useState(false);
  const [authModalError, setAuthModalError] = useState<string | null>(null);

  // Filters
  const [selectedSpecialtyId, setSelectedSpecialtyId] = useState<string>('');
  const [searchTerm, setSearchTerm] = useState('');

  // Slot Picker state
  const [activeDoctor, setActiveDoctor] = useState<DoctorSummary | null>(null);
  const todayStr = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
  const [selectedDate, setSelectedDate] = useState<string>(todayStr);
  const [selectedSlot, setSelectedSlot] = useState<TimeSlotItem | null>(null);

  // Patient Booking Form State
  const [patientName, setPatientName] = useState('');
  const [patientPhone, setPatientPhone] = useState('');
  const [patientAge, setPatientAge] = useState<number | ''>('');
  const [patientGender, setPatientGender] = useState<'MALE' | 'FEMALE' | 'OTHER'>('MALE');
  const [visitReason, setVisitReason] = useState('');

  useEffect(() => {
    void fetchCurrentUser().then((user) => {
      if (user) {
        setCurrentUser(user);
        if (user.role === 'PATIENT') {
          setPatientName((prev) => prev || user.full_name);
          setPatientPhone((prev) => prev || user.phone);
        }
      }
    });
  }, []);

  // Confirmed booking state
  const [confirmedBooking, setConfirmedBooking] = useState<AppointmentItem | null>(null);

  // Cancellation and Reschedule Modals for Patient
  const [cancelModalApt, setCancelModalApt] = useState<AppointmentItem | null>(null);
  const [patientCancelReason, setPatientCancelReason] = useState('');

  const [rescheduleModalApt, setRescheduleModalApt] = useState<AppointmentItem | null>(null);
  const [rescheduleDate, setRescheduleDate] = useState(todayStr);
  const [newRescheduleSlot, setNewRescheduleSlot] = useState<{ start: string; end: string } | null>(null);
  const [rescheduleReasonText, setRescheduleReasonText] = useState('');

  // Notification feedback
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [successBanner, setSuccessBanner] = useState<string | null>(null);

  // Queries
  const { data: specialties = [] } = useQuery({
    queryKey: ['patient-specialties'],
    queryFn: () => fetchSpecialties(true),
  });

  const { data: doctors = [], isLoading: isLoadingDoctors } = useQuery({
    queryKey: ['patient-doctors', selectedSpecialtyId, searchTerm],
    queryFn: () =>
      fetchDoctors({
        specialty_id: selectedSpecialtyId || undefined,
        is_available_only: true,
        search: searchTerm || undefined,
      }),
  });

  const { data: slotsData } = useQuery({
    queryKey: ['doctor-slots', activeDoctor?.id, selectedDate],
    queryFn: () => (activeDoctor ? fetchDoctorSlots(activeDoctor.id, selectedDate) : Promise.reject()),
    enabled: !!activeDoctor && !!selectedDate,
  });

  // Query my appointments
  const { data: myAppointments = [], isLoading: isLoadingMyAppointments } = useQuery({
    queryKey: ['my-appointments', currentUser?.id],
    queryFn: getMyAppointments,
    enabled: activeTab === 'my-appointments' && Boolean(currentUser),
  });

  // Query live queue status tracker for authenticated patient
  const {
    data: liveQueueItems = [],
    refetch: refetchLiveQueue,
  } = useQuery({
    queryKey: ['my-live-queue', currentUser?.id],
    queryFn: getMyQueueStatus,
    enabled: activeTab === 'my-appointments' && Boolean(currentUser),
    refetchInterval: 10000,
  });

  // Subscribe to real-time queue events while patient views live tracker
  useEffect(() => {
    if (activeTab !== 'my-appointments' || !currentUser?.clinic_id) return;
    let ws: WebSocket | null = null;
    try {
      ws = createQueueWebSocket(currentUser.clinic_id, 'patient', (msg) => {
        if (msg.event && msg.event !== 'QUEUE_SNAPSHOT') {
          void refetchLiveQueue();
          void queryClient.invalidateQueries({ queryKey: ['my-appointments'] });
        }
      });
    } catch {
      // Fallback handled by refetchInterval
    }
    return () => {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };
  }, [activeTab, currentUser?.clinic_id, queryClient, refetchLiveQueue]);

  // Reschedule slots for patient
  const { data: patientRescheduleSlots } = useQuery({
    queryKey: ['doctor-slots', rescheduleModalApt?.doctor_id, rescheduleDate],
    queryFn: () => (rescheduleModalApt ? fetchDoctorSlots(rescheduleModalApt.doctor_id, rescheduleDate) : Promise.reject()),
    enabled: !!rescheduleModalApt && !!rescheduleDate,
  });

  // Mutations (networkMode: 'always' prevents silent offline pause spinners)
  const bookMutation = useMutation({
    networkMode: 'always',
    mutationFn: (payload: AppointmentCreatePayload) => bookAppointment(payload),
    onSuccess: (data) => {
      setErrorBanner(null);
      setConfirmedBooking(data);
      queryClient.invalidateQueries({ queryKey: ['my-appointments'] });
      queryClient.invalidateQueries({ queryKey: ['my-live-queue'] });
      queryClient.invalidateQueries({ queryKey: ['doctor-slots', activeDoctor?.id, selectedDate] });
    },
    onError: (err: unknown) => {
      const apiErr = err as ApiError;
      const fallbackMsg = err instanceof Error ? err.message : 'Booking failed';
      setErrorBanner(apiErr.response?.data?.error?.message || apiErr.response?.data?.detail || fallbackMsg);
    },
  });

  const selfCheckInMutation = useMutation({
    networkMode: 'always',
    mutationFn: (appointmentId: string) => checkInAppointment(appointmentId, {}),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['my-appointments'] });
      queryClient.invalidateQueries({ queryKey: ['my-live-queue'] });
      setSuccessBanner(
        `Checked in! Token ${data.display_token || ''} is now WAITING in Dr. ${data.doctor_name}'s queue.`
      );
      setTimeout(() => setSuccessBanner(null), 5000);
    },
    onError: (err: unknown) => {
      const apiErr = err as ApiError;
      const fallbackMsg = err instanceof Error ? err.message : 'Check-in failed';
      setErrorBanner(apiErr.response?.data?.error?.message || apiErr.response?.data?.detail || fallbackMsg);
    },
  });

  const cancelMutation = useMutation({
    networkMode: 'always',
    mutationFn: ({ id, payload }: { id: string; payload: { cancellation_reason: string } }) =>
      cancelAppointment(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['my-appointments'] });
      setCancelModalApt(null);
      setPatientCancelReason('');
      setSuccessBanner('Appointment cancelled successfully.');
      setTimeout(() => setSuccessBanner(null), 4000);
    },
    onError: (err: unknown) => {
      const apiErr = err as ApiError;
      const fallbackMsg = err instanceof Error ? err.message : 'Cancellation failed';
      setErrorBanner(apiErr.response?.data?.error?.message || apiErr.response?.data?.detail || fallbackMsg);
    },
  });

  const rescheduleMutation = useMutation({
    networkMode: 'always',
    mutationFn: ({
      id,
      payload,
    }: {
      id: string;
      payload: { new_appointment_date: string; new_slot_start_time: string; new_slot_end_time: string; reschedule_reason: string };
    }) => rescheduleAppointment(id, payload),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['my-appointments'] });
      setRescheduleModalApt(null);
      setNewRescheduleSlot(null);
      setRescheduleReasonText('');
      setSuccessBanner(`Appointment rescheduled to ${data.appointment_date} at ${data.slot_start_time}.`);
      setTimeout(() => setSuccessBanner(null), 4000);
    },
    onError: (err: unknown) => {
      const apiErr = err as ApiError;
      const fallbackMsg = err instanceof Error ? err.message : 'Rescheduling failed';
      setErrorBanner(apiErr.response?.data?.error?.message || apiErr.response?.data?.detail || fallbackMsg);
    },
  });

  // Date helpers
  const handleSetQuickDate = (daysAhead: number) => {
    const d = new Date();
    d.setDate(d.getDate() + daysAhead);
    setSelectedDate(d.toISOString().split('T')[0]);
    setSelectedSlot(null);
  };

  return (
    <div className="space-y-6">
      {/* Directory Header Banner */}
      <div className="bg-gradient-to-r from-teal-700 via-teal-600 to-blue-700 rounded-2xl p-6 sm:p-8 text-white shadow-md flex flex-wrap items-center justify-between gap-4">
        <div className="max-w-2xl space-y-2">
          <span className="inline-block bg-white/20 text-white font-bold text-xs px-3 py-1 rounded-full uppercase tracking-wider backdrop-blur-sm">
            Patient Care Portal
          </span>
          <h2 className="text-2xl sm:text-3xl font-black">{txt.title}</h2>
          <p className="text-teal-100 text-xs sm:text-sm leading-relaxed">{txt.subtitle}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Patient Account Pill */}
          {currentUser ? (
            <div className="bg-white/15 backdrop-blur-md px-3 py-2 rounded-xl border border-white/25 flex items-center gap-2 text-xs">
              <span className="font-bold">
                {currentUser.full_name}
                {currentUser.patient_uhid ? ` (${currentUser.patient_uhid})` : ''}
              </span>
              <button
                type="button"
                onClick={async () => {
                  await logout();
                  setCurrentUser(null);
                  queryClient.invalidateQueries({ queryKey: ['my-appointments'] });
                  queryClient.invalidateQueries({ queryKey: ['my-live-queue'] });
                }}
                className="min-h-[36px] px-2.5 py-1 rounded-lg bg-white/20 hover:bg-white/30 font-bold"
              >
                Sign Out
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => {
                setAuthMode('register');
                setAuthModalOpen(true);
              }}
              className="min-h-[44px] px-4 py-2 rounded-xl bg-white text-teal-800 hover:bg-teal-50 text-xs font-bold shadow-sm"
            >
              Patient Register / Sign In
            </button>
          )}

          {/* Tab Switcher */}
          <div className="bg-white/10 backdrop-blur-md p-1.5 rounded-xl border border-white/20 flex gap-1 text-xs font-bold">
            <button
              type="button"
              onClick={() => setActiveTab('directory')}
              className={`min-h-[44px] px-3 py-2 rounded-lg transition-all ${
                activeTab === 'directory' ? 'bg-white text-teal-800 shadow-md' : 'text-white hover:bg-white/10'
              }`}
            >
              🩺 {txt.tab_directory}
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('my-appointments')}
              className={`min-h-[44px] px-3 py-2 rounded-lg transition-all ${
                activeTab === 'my-appointments' ? 'bg-white text-teal-800 shadow-md' : 'text-white hover:bg-white/10'
              }`}
            >
              📋 {txt.tab_my_appointments}
            </button>
          </div>
        </div>
      </div>

      {/* Notifications */}
      {errorBanner && !activeDoctor && (
        <div className="bg-rose-50 border border-rose-300 text-rose-800 text-xs rounded-xl p-3 flex items-center justify-between">
          <span>⚠ {errorBanner}</span>
          <button onClick={() => setErrorBanner(null)} className="font-bold text-rose-600">✕</button>
        </div>
      )}
      {successBanner && (
        <div className="bg-emerald-50 border border-emerald-300 text-emerald-800 text-xs rounded-xl p-3 flex items-center justify-between">
          <span>✓ {successBanner}</span>
          <button onClick={() => setSuccessBanner(null)} className="font-bold text-emerald-600">✕</button>
        </div>
      )}

      {/* VIEW 1: SPECIALIST DIRECTORY */}
      {activeTab === 'directory' && (
        <>
          {/* Filter and Search Bar */}
          <div className="bg-white p-4 rounded-2xl border border-slate-200/80 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row gap-3">
              <div className="flex-1">
                <input
                  type="text"
                  placeholder={txt.search_placeholder}
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="w-full text-xs sm:text-sm p-3 rounded-xl border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>
            </div>

            {/* Specialty Filter Pills */}
            <div className="flex items-center gap-2 overflow-x-auto pb-2 scrollbar-thin">
              <button
                onClick={() => setSelectedSpecialtyId('')}
                className={`px-3 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap transition-all ${
                  selectedSpecialtyId === ''
                    ? 'bg-teal-600 text-white shadow-sm'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {txt.all_specialties}
              </button>
              {specialties.map((spec) => (
                <button
                  key={spec.id}
                  onClick={() => setSelectedSpecialtyId(spec.id)}
                  className={`px-3 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap transition-all ${
                    selectedSpecialtyId === spec.id
                      ? 'bg-teal-600 text-white shadow-sm'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                  }`}
                >
                  {spec.name}
                </button>
              ))}
            </div>
          </div>

          {/* Doctor Cards Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {doctors.map((doc: DoctorSummary) => (
              <div
                key={doc.id}
                className="bg-white rounded-2xl border border-slate-200/80 shadow-sm hover:shadow-md transition-all p-5 flex flex-col justify-between space-y-4"
              >
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="font-bold text-slate-900 text-base">{doc.full_name}</h3>
                      <p className="text-xs text-slate-500 font-mono mt-0.5">{doc.qualification}</p>
                    </div>
                    <div className="w-10 h-10 rounded-xl bg-teal-50 text-teal-700 border border-teal-200 flex items-center justify-center font-bold text-sm shrink-0">
                      {doc.full_name
                        .replace('Dr. ', '')
                        .split(' ')
                        .map((n) => n[0])
                        .join('')
                        .slice(0, 2)}
                    </div>
                  </div>

                  {/* Specialties */}
                  <div className="flex flex-wrap gap-1.5">
                    {doc.primary_specialty && (
                      <span className="bg-blue-50 text-blue-700 border border-blue-200 text-xs px-2.5 py-0.5 rounded-full font-semibold">
                        ★ {doc.primary_specialty.name}
                      </span>
                    )}
                    {doc.specialties
                      .filter((s) => !s.is_primary)
                      .map((s) => (
                        <span
                          key={s.specialty_id}
                          className="bg-slate-100 text-slate-600 border border-slate-200 text-[11px] px-2 py-0.5 rounded-full"
                        >
                          {s.name}
                        </span>
                      ))}
                  </div>

                  {/* Cabin & Consultation Fee */}
                  <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-100 text-xs">
                    <div>
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">{txt.cabin_label}</span>
                      <span className="font-bold text-slate-800">{doc.room_number}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">{txt.fee_label}</span>
                      <span className="font-bold text-teal-600">₹{doc.consultation_fee}</span>
                    </div>
                  </div>

                  {/* Working Days */}
                  <div>
                    <span className="text-slate-400 block text-[10px] uppercase font-semibold mb-1">
                      {txt.working_days}
                    </span>
                    <div className="flex flex-wrap gap-1">
                      {doc.active_working_days.map((day) => (
                        <span
                          key={day}
                          className="bg-teal-50 text-teal-700 border border-teal-200 font-mono text-[10px] font-bold px-1.5 py-0.5 rounded"
                        >
                          {day}
                        </span>
                      ))}
                    </div>
                  </div>

                  {/* Leave Notice Banner if present */}
                  {doc.leave_notice && (
                    <div className="bg-amber-50 border border-amber-200 text-amber-800 text-[11px] p-2 rounded-lg font-medium flex items-center gap-1.5">
                      <span>📅</span>
                      <span>{doc.leave_notice}</span>
                    </div>
                  )}
                </div>

                {/* Action Button */}
                <div className="pt-2 border-t border-slate-100">
                  <Button
                    variant="primary"
                    onClick={() => {
                      setActiveDoctor(doc);
                      setSelectedDate(todayStr);
                      setSelectedSlot(null);
                      setConfirmedBooking(null);
                      setErrorBanner(null);
                    }}
                    className="w-full text-xs justify-center flex items-center gap-2"
                  >
                    <span>📅 {txt.view_slots}</span>
                  </Button>
                </div>
              </div>
            ))}
            {doctors.length === 0 && !isLoadingDoctors && (
              <div className="col-span-3 bg-white p-12 rounded-2xl border border-slate-200 text-center space-y-2">
                <span className="text-3xl">🩺</span>
                <h4 className="text-base font-bold text-slate-800">No Available Doctors Found</h4>
                <p className="text-xs text-slate-500">Try adjusting your specialty filter or search keyword.</p>
              </div>
            )}
          </div>
        </>
      )}

      {/* VIEW 2: MY APPOINTMENTS & LIVE TOKENS */}
      {activeTab === 'my-appointments' && (
        <div className="space-y-6">
          {!currentUser ? (
            <Card
              title="Patient Sign In Required"
              subtitle="Register or sign in with your mobile number to view your appointments, check in, and track your live queue token."
            >
              <div className="p-6 text-center space-y-4">
                <p className="text-xs text-slate-500">
                  ClinicFlow uses secure HttpOnly cookie sessions so only you can manage your appointments and queue status.
                </p>
                <div className="flex flex-wrap justify-center gap-3">
                  <Button
                    variant="primary"
                    onClick={() => {
                      setAuthMode('register');
                      setAuthModalOpen(true);
                    }}
                  >
                    New Patient Registration
                  </Button>
                  <Button
                    variant="outline"
                    onClick={() => {
                      setAuthMode('login');
                      setAuthModalOpen(true);
                    }}
                  >
                    Sign In with Mobile
                  </Button>
                </div>
              </div>
            </Card>
          ) : (
            <>
              {/* Real-Time Patient Live Queue Tracker */}
              <Card
                title="Live Queue Tracker"
                subtitle="Real-time WebSocket queue position & cabin call updates for today's active visits"
              >
                {liveQueueItems.length === 0 ? (
                  <p className="text-xs text-slate-500 py-3">
                    No active queue tokens for today. Book an appointment or check in to track your live cabin queue.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {liveQueueItems.map((q: PatientLiveQueueItem) => (
                      <div
                        key={q.token_id}
                        data-testid={`live-queue-card-${q.display_token}`}
                        className="rounded-2xl border-2 border-teal-200 bg-teal-50/40 p-4 space-y-3"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <h4 className="font-bold text-slate-900 text-sm">Dr. {q.doctor_name}</h4>
                            <p className="text-xs text-slate-500">
                              {q.doctor_specialty || 'Specialist'} • Cabin {q.cabin_number}
                            </p>
                          </div>
                          <span className="font-mono font-black text-base px-3 py-1 rounded-xl bg-teal-600 text-white shadow-sm">
                            {q.display_token}
                          </span>
                        </div>

                        <div className="grid grid-cols-3 gap-2 text-center bg-white p-3 rounded-xl border border-slate-200 text-xs">
                          <div>
                            <span className="text-[10px] text-slate-400 uppercase font-bold block">Status</span>
                            <span className="font-extrabold text-teal-700">{q.token_status}</span>
                          </div>
                          <div>
                            <span className="text-[10px] text-slate-400 uppercase font-bold block">Now Serving</span>
                            <span className="font-mono font-extrabold text-blue-700">
                              {q.current_serving_token || '—'}
                            </span>
                          </div>
                          <div>
                            <span className="text-[10px] text-slate-400 uppercase font-bold block">Ahead / Wait</span>
                            <span className="font-bold text-slate-800">
                              {q.patients_ahead} ({q.estimated_wait_minutes}m)
                            </span>
                          </div>
                        </div>

                        {q.is_queue_paused && (
                          <div className="bg-amber-50 border border-amber-200 text-amber-800 text-[11px] p-2 rounded-lg font-medium">
                            ⏸ Doctor queue paused: {q.paused_reason || 'Short break'}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </Card>

              <Card title="My Consultation Appointments" subtitle="Manage your booked appointments, check in, and track arrival status">
                {isLoadingMyAppointments ? (
                  <p className="text-xs text-slate-400 p-6 text-center">Loading appointments...</p>
                ) : myAppointments.length === 0 ? (
                  <div className="p-8 text-center text-xs text-slate-400 space-y-2">
                    <span className="text-3xl">📋</span>
                    <p>{txt.no_my_appointments}</p>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {myAppointments.map((apt: AppointmentItem) => (
                      <div key={apt.id} className="p-4 rounded-xl border border-slate-200 bg-white space-y-3 shadow-sm">
                        <div className="flex items-start justify-between">
                          <div>
                            <h4 className="font-bold text-sm text-slate-900">Dr. {apt.doctor_name}</h4>
                            <p className="text-xs text-slate-500">{apt.doctor_specialty} • Cabin {apt.doctor_room_number || 'OPD'}</p>
                          </div>
                          <div className="text-right">
                            <span className="font-mono font-black text-sm px-2 py-0.5 rounded bg-teal-50 border border-teal-200 text-teal-800">
                              {apt.display_token || 'TOKEN'}
                            </span>
                            <div className="mt-1">
                              <Badge variant={apt.status === 'CONFIRMED' ? 'info' : apt.status === 'CHECKED_IN' ? 'healthy' : 'neutral'}>
                                {apt.status}
                              </Badge>
                            </div>
                          </div>
                        </div>

                        <div className="bg-slate-50 p-2.5 rounded-lg text-xs grid grid-cols-2 gap-2 text-slate-700">
                          <div>
                            <span className="text-slate-400 block text-[10px]">Date</span>
                            <span className="font-semibold">{apt.appointment_date}</span>
                          </div>
                          <div>
                            <span className="text-slate-400 block text-[10px]">Slot Window</span>
                            <span className="font-semibold font-mono">{apt.slot_start_time.slice(0, 5)} - {apt.slot_end_time.slice(0, 5)}</span>
                          </div>
                        </div>

                        {apt.status === 'CHECKED_IN' && (
                          <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] p-2 rounded-lg font-medium">
                            ✓ Checked-in! Your token {apt.display_token} is active in the doctor's calling queue.
                          </div>
                        )}

                        {apt.status === 'CONFIRMED' && (
                          <div className="flex flex-wrap justify-end gap-2 pt-2 border-t">
                            {apt.appointment_date === todayStr && (
                              <Button
                                variant="secondary"
                                isLoading={selfCheckInMutation.isPending}
                                onClick={() => selfCheckInMutation.mutate(apt.id)}
                                className="text-xs px-3 py-1 font-bold"
                              >
                                Check In Now
                              </Button>
                            )}
                            <Button
                              variant="outline"
                              onClick={() => {
                                setRescheduleModalApt(apt);
                                setRescheduleDate(apt.appointment_date);
                                setNewRescheduleSlot(null);
                                setRescheduleReasonText('');
                              }}
                              className="text-xs px-2.5 py-1 text-blue-600 border-blue-200 hover:bg-blue-50"
                            >
                              {txt.btn_reschedule}
                            </Button>
                            <Button
                              variant="outline"
                              onClick={() => {
                                setCancelModalApt(apt);
                                setPatientCancelReason('');
                              }}
                              className="text-xs px-2.5 py-1 text-rose-600 border-rose-200 hover:bg-rose-50"
                            >
                              {txt.btn_cancel}
                            </Button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </>
          )}
        </div>
      )}

      {/* --------------------------------------------------------------------- */}
      {/* Interactive Slot Picker & Booking Modal */}
      {/* --------------------------------------------------------------------- */}
      {activeDoctor && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-white rounded-2xl max-w-2xl w-full shadow-2xl border border-slate-200 overflow-hidden my-8 animate-fade-in max-h-[90vh] overflow-y-auto">
            {/* Modal Header */}
            <div className="bg-gradient-to-r from-blue-700 to-teal-700 text-white p-6 flex items-start justify-between">
              <div className="space-y-1">
                <span className="text-xs bg-white/20 text-white px-2.5 py-0.5 rounded-full font-bold uppercase tracking-wider">
                  {activeDoctor.primary_specialty?.name || 'Consultation'}
                </span>
                <h3 className="text-xl font-black">{activeDoctor.full_name}</h3>
                <p className="text-teal-100 text-xs font-mono">
                  {activeDoctor.qualification} • Cabin {activeDoctor.room_number} • ₹{activeDoctor.consultation_fee}
                </p>
              </div>
              <button
                onClick={() => {
                  setActiveDoctor(null);
                  setSelectedSlot(null);
                  setConfirmedBooking(null);
                }}
                className="text-white/80 hover:text-white text-xl font-bold p-1"
              >
                ✕
              </button>
            </div>

            <div className="p-6 space-y-6">
              {errorBanner && !confirmedBooking && (
                <div
                  role="alert"
                  className="bg-rose-50 border border-rose-200 text-rose-800 px-3 py-2 rounded-xl text-xs font-semibold flex items-center justify-between gap-2"
                >
                  <span>⚠️ {errorBanner}</span>
                  <button type="button" onClick={() => setErrorBanner(null)} className="text-rose-500 hover:text-rose-700 font-bold">
                    ✕
                  </button>
                </div>
              )}
              {confirmedBooking ? (
                /* Confirmed Booking Card */
                <div className="space-y-4">
                  <div className="bg-emerald-50 border border-emerald-300 p-6 rounded-2xl text-center space-y-3">
                    <span className="text-4xl">🎉</span>
                    <h4 className="text-lg font-black text-emerald-900">{txt.success_title}</h4>
                    <p className="text-xs text-emerald-700">{txt.token_notice}</p>

                    <div className="bg-white p-4 rounded-xl border border-emerald-200 shadow-sm max-w-md mx-auto text-left space-y-2 text-xs">
                      <div className="flex justify-between items-center pb-2 border-b">
                        <span className="text-slate-500 uppercase font-semibold text-[10px]">Pre-reserved Token</span>
                        <span className="font-black font-mono text-base text-teal-700">{confirmedBooking.display_token}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Patient:</span>
                        <span className="font-bold text-slate-800">{confirmedBooking.patient_name} ({confirmedBooking.patient_uhid})</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Consultant:</span>
                        <span className="font-bold text-slate-800">Dr. {confirmedBooking.doctor_name}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Cabin & Fee:</span>
                        <span className="font-bold text-slate-800">Room {confirmedBooking.doctor_room_number} • ₹{confirmedBooking.consultation_fee}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Scheduled Slot:</span>
                        <span className="font-bold font-mono text-blue-700">
                          {confirmedBooking.appointment_date} @ {confirmedBooking.slot_start_time.slice(0, 5)}
                        </span>
                      </div>
                      <div className="flex justify-between pt-1 border-t">
                        <span className="text-slate-500">Arrival Status:</span>
                        <Badge variant="info">Pending Desk Check-In</Badge>
                      </div>
                    </div>
                  </div>

                  <div className="flex justify-end gap-2 pt-2">
                    <Button
                      variant="primary"
                      onClick={() => {
                        setActiveDoctor(null);
                        setSelectedSlot(null);
                        setConfirmedBooking(null);
                        setActiveTab('my-appointments');
                      }}
                    >
                      View in My Appointments
                    </Button>
                  </div>
                </div>
              ) : (
                /* Step 1 & 2: Date and Slot Selection */
                <>
                  {/* Date Selector */}
                  <div className="space-y-2">
                    <label className="text-xs font-bold text-slate-700 block uppercase tracking-wider">
                      {txt.select_date}
                    </label>
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        onClick={() => handleSetQuickDate(0)}
                        className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-all ${
                          selectedDate === todayStr
                            ? 'bg-blue-600 text-white border-blue-600 shadow-sm'
                            : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
                        }`}
                      >
                        {txt.today}
                      </button>
                      <button
                        onClick={() => handleSetQuickDate(1)}
                        className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-all ${
                          selectedDate !== todayStr &&
                          selectedDate === new Date(Date.now() + 86400000).toISOString().split('T')[0]
                            ? 'bg-blue-600 text-white border-blue-600 shadow-sm'
                            : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
                        }`}
                      >
                        {txt.tomorrow}
                      </button>
                      <input
                        type="date"
                        min={todayStr}
                        value={selectedDate}
                        onChange={(e) => {
                          setSelectedDate(e.target.value);
                          setSelectedSlot(null);
                        }}
                        className="text-xs p-1.5 rounded-lg border border-slate-200 bg-white"
                      />
                    </div>
                  </div>

                  {/* Doctor On Leave Alert */}
                  {slotsData?.is_on_leave && (
                    <div className="bg-rose-50 border border-rose-200 p-4 rounded-xl text-rose-800 text-xs space-y-1">
                      <div className="font-bold flex items-center gap-1.5">
                        <span>⚠</span>
                        <span>Doctor Unavailable on Selected Date</span>
                      </div>
                      <p>{slotsData.leave_reason || 'Doctor is on approved leave. Please select another date.'}</p>
                    </div>
                  )}

                  {/* Discrete Slots Grid */}
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider">Available Discrete Slots</h4>
                      <span className="text-[11px] text-slate-400">15 min intervals</span>
                    </div>

                    {slotsData && slotsData.slots.length > 0 ? (
                      <div className="grid grid-cols-3 sm:grid-cols-4 gap-2.5 max-h-48 overflow-y-auto p-1">
                        {slotsData.slots.map((slot, idx) => {
                          const isSelected = selectedSlot?.slot_start_time === slot.slot_start_time;

                          if (!slot.is_available) {
                            return (
                              <div
                                key={idx}
                                className="bg-slate-100 border border-slate-200 text-slate-400 p-2.5 rounded-xl text-xs flex flex-col justify-between opacity-60 cursor-not-allowed"
                              >
                                <span className="line-through font-mono font-medium">{slot.display_time}</span>
                                <span className="text-[10px] text-rose-600 font-semibold mt-1">
                                  {slot.unavailability_reason || 'Unavailable'}
                                </span>
                              </div>
                            );
                          }

                          return (
                            <button
                              key={idx}
                              onClick={() => setSelectedSlot(slot)}
                              className={`p-2.5 rounded-xl text-xs font-semibold border transition-all text-left flex flex-col justify-between ${
                                isSelected
                                  ? 'bg-teal-600 text-white border-teal-700 shadow-sm ring-2 ring-teal-400'
                                  : 'bg-white border-slate-200 text-slate-700 hover:border-teal-500 hover:bg-teal-50/50'
                              }`}
                            >
                              <span className="font-mono">{slot.display_time}</span>
                              <span className={`text-[10px] mt-1 font-normal ${isSelected ? 'text-teal-100' : 'text-slate-400'}`}>
                                {slot.shift_name}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    ) : (
                      <p className="text-xs text-slate-400 py-3">No shifts or slots available on this date.</p>
                    )}
                  </div>

                  {/* Step 3: Patient Booking Form */}
                  {selectedSlot && (
                    <div className="bg-blue-50/60 border border-blue-200 p-5 rounded-2xl space-y-4">
                      <h4 className="text-xs font-bold text-blue-900 uppercase tracking-wider">
                        {txt.patient_details}
                      </h4>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div>
                          <label className="text-xs font-semibold text-slate-700 block mb-1">
                            {txt.name_label} <span className="text-rose-500">*</span>
                          </label>
                          <input
                            type="text"
                            placeholder="Patient Full Name"
                            value={patientName}
                            onChange={(e) => setPatientName(e.target.value)}
                            className="w-full text-xs p-2.5 rounded-xl border border-slate-300 bg-white"
                          />
                        </div>

                        <div>
                          <label className="text-xs font-semibold text-slate-700 block mb-1">
                            {txt.phone_label} <span className="text-rose-500">*</span>
                          </label>
                          <input
                            type="tel"
                            placeholder="e.g. 9876543210"
                            value={patientPhone}
                            onChange={(e) => setPatientPhone(e.target.value)}
                            className="w-full text-xs p-2.5 rounded-xl border border-slate-300 bg-white"
                          />
                        </div>

                        <div>
                          <label className="text-xs font-semibold text-slate-700 block mb-1">{txt.age_label}</label>
                          <input
                            type="number"
                            placeholder="Age"
                            value={patientAge}
                            onChange={(e) => setPatientAge(e.target.value ? parseInt(e.target.value) : '')}
                            className="w-full text-xs p-2.5 rounded-xl border border-slate-300 bg-white"
                          />
                        </div>

                        <div>
                          <label className="text-xs font-semibold text-slate-700 block mb-1">{txt.gender_label}</label>
                          <select
                            value={patientGender}
                            onChange={(e) => setPatientGender(e.target.value as 'MALE' | 'FEMALE' | 'OTHER')}
                            className="w-full text-xs p-2.5 rounded-xl border border-slate-300 bg-white"
                          >
                            <option value="MALE">Male</option>
                            <option value="FEMALE">Female</option>
                            <option value="OTHER">Other</option>
                          </select>
                        </div>
                      </div>

                      <div>
                        <label className="text-xs font-semibold text-slate-700 block mb-1">{txt.reason_label}</label>
                        <input
                          type="text"
                          placeholder="e.g. Follow-up, hypertension check, chest discomfort"
                          value={visitReason}
                          onChange={(e) => setVisitReason(e.target.value)}
                          className="w-full text-xs p-2.5 rounded-xl border border-slate-300 bg-white"
                        />
                      </div>

                      <div className="pt-2 flex justify-end">
                        <Button
                          variant="primary"
                          isLoading={bookMutation.isPending}
                          disabled={!patientName.trim() || patientPhone.trim().length < 10}
                          onClick={() => {
                            bookMutation.mutate({
                              doctor_id: activeDoctor.id,
                              patient_id: currentUser?.patient_id || undefined,
                              appointment_date: selectedDate,
                              slot_start_time: selectedSlot.slot_start_time,
                              slot_end_time: selectedSlot.slot_end_time,
                              source: 'ONLINE',
                              patient_name: patientName.trim(),
                              patient_phone: patientPhone.trim(),
                              patient_age: typeof patientAge === 'number' ? patientAge : undefined,
                              patient_gender: patientGender,
                              reason: visitReason.trim() || undefined,
                            });
                          }}
                          className="text-xs font-bold bg-teal-600 hover:bg-teal-700 text-white"
                        >
                          {txt.confirm_reservation}
                        </Button>
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>

            {/* Modal Footer */}
            <div className="p-4 bg-slate-50 border-t flex justify-end">
              <Button
                variant="outline"
                onClick={() => {
                  setActiveDoctor(null);
                  setSelectedSlot(null);
                  setConfirmedBooking(null);
                }}
              >
                {txt.close}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Patient Cancellation Modal */}
      {cancelModalApt && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4 border border-slate-200">
            <h3 className="text-lg font-bold text-slate-900">{txt.cancel_modal_title}</h3>
            <p className="text-xs text-slate-500">
              Are you sure you want to cancel your appointment with Dr. {cancelModalApt.doctor_name}?
            </p>

            <div>
              <label className="text-xs font-bold text-slate-700 block mb-1">
                {txt.cancel_reason} <span className="text-rose-500">*</span>
              </label>
              <textarea
                rows={3}
                placeholder="Reason for cancellation..."
                value={patientCancelReason}
                onChange={(e) => setPatientCancelReason(e.target.value)}
                className="w-full text-xs p-2.5 rounded-xl border border-slate-300"
              />
            </div>

            <div className="flex justify-end gap-2 pt-4 border-t">
              <Button variant="outline" onClick={() => setCancelModalApt(null)}>
                {txt.close}
              </Button>
              <Button
                variant="primary"
                isLoading={cancelMutation.isPending}
                disabled={!patientCancelReason.trim()}
                onClick={() =>
                  cancelMutation.mutate({
                    id: cancelModalApt.id,
                    payload: { cancellation_reason: patientCancelReason.trim() },
                  })
                }
                className="bg-rose-600 hover:bg-rose-700 text-white font-bold"
              >
                Confirm Cancellation
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Patient Reschedule Modal */}
      {rescheduleModalApt && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4 border border-slate-200 max-h-[85vh] overflow-y-auto">
            <h3 className="text-lg font-bold text-slate-900">{txt.reschedule_modal_title}</h3>
            <p className="text-xs text-slate-500">Select a new date and slot for your consultation.</p>

            <div>
              <label className="text-xs font-bold text-slate-700 block mb-1">New Date</label>
              <input
                type="date"
                min={todayStr}
                value={rescheduleDate}
                onChange={(e) => {
                  setRescheduleDate(e.target.value);
                  setNewRescheduleSlot(null);
                }}
                className="w-full text-xs p-2.5 rounded-xl border border-slate-300"
              />
            </div>

            <div>
              <label className="text-xs font-bold text-slate-700 block mb-1">{txt.select_new_slot}</label>
              {patientRescheduleSlots && patientRescheduleSlots.slots.length > 0 ? (
                <div className="grid grid-cols-3 sm:grid-cols-4 gap-2 max-h-40 overflow-y-auto p-1">
                  {patientRescheduleSlots.slots.map((s) => {
                    const isSelected = newRescheduleSlot?.start === s.slot_start_time;
                    return (
                      <button
                        key={s.slot_start_time}
                        disabled={!s.is_available}
                        onClick={() => setNewRescheduleSlot({ start: s.slot_start_time, end: s.slot_end_time })}
                        className={`p-2 rounded-lg text-xs font-mono font-semibold text-center ${
                          !s.is_available
                            ? 'bg-slate-100 text-slate-400 line-through cursor-not-allowed'
                            : isSelected
                            ? 'bg-blue-600 text-white shadow-md'
                            : 'bg-white border border-blue-200 text-blue-700 hover:bg-blue-50'
                        }`}
                      >
                        {s.slot_start_time.slice(0, 5)}
                      </button>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-slate-400 py-2">No slots available on this date.</p>
              )}
            </div>

            <div>
              <label className="text-xs font-bold text-slate-700 block mb-1">
                {txt.reschedule_reason} <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                placeholder="Reason for changing slot..."
                value={rescheduleReasonText}
                onChange={(e) => setRescheduleReasonText(e.target.value)}
                className="w-full text-xs p-2.5 rounded-xl border border-slate-300"
              />
            </div>

            <div className="flex justify-end gap-2 pt-4 border-t">
              <Button variant="outline" onClick={() => setRescheduleModalApt(null)}>
                {txt.close}
              </Button>
              <Button
                variant="primary"
                isLoading={rescheduleMutation.isPending}
                disabled={!newRescheduleSlot || !rescheduleReasonText.trim()}
                onClick={() => {
                  if (newRescheduleSlot) {
                    rescheduleMutation.mutate({
                      id: rescheduleModalApt.id,
                      payload: {
                        new_appointment_date: rescheduleDate,
                        new_slot_start_time: newRescheduleSlot.start,
                        new_slot_end_time: newRescheduleSlot.end,
                        reschedule_reason: rescheduleReasonText.trim(),
                      },
                    });
                  }
                }}
                className="bg-blue-600 hover:bg-blue-700 text-white font-bold"
              >
                Confirm Reschedule
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Patient Self-Registration & Sign-In Modal */}
      {authModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4 border border-slate-200 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b pb-3">
              <h3 className="text-lg font-bold text-slate-900">
                {authMode === 'register' ? 'Patient Registration' : 'Patient Sign In'}
              </h3>
              <button
                type="button"
                onClick={() => setAuthModalOpen(false)}
                className="min-h-[44px] min-w-[44px] text-slate-400 hover:text-slate-700 font-bold"
              >
                ✕
              </button>
            </div>

            <div className="grid grid-cols-2 bg-slate-100 p-1 rounded-xl gap-1 text-xs font-bold">
              <button
                type="button"
                onClick={() => {
                  setAuthMode('register');
                  setAuthModalError(null);
                }}
                className={`min-h-[44px] rounded-lg ${
                  authMode === 'register' ? 'bg-white text-teal-800 shadow-sm' : 'text-slate-600'
                }`}
              >
                New Patient Register
              </button>
              <button
                type="button"
                onClick={() => {
                  setAuthMode('login');
                  setAuthModalError(null);
                }}
                className={`min-h-[44px] rounded-lg ${
                  authMode === 'login' ? 'bg-white text-teal-800 shadow-sm' : 'text-slate-600'
                }`}
              >
                Existing Sign In
              </button>
            </div>

            {authModalError && (
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-medium">
                ⚠ {authModalError}
              </div>
            )}

            {authMode === 'register' ? (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setAuthBusy(true);
                  setAuthModalError(null);
                  try {
                    const reg = await registerPatientAccount({
                      full_name: regName.trim(),
                      phone: regPhone.trim(),
                      gender: regGender,
                      age_years: typeof regAge === 'number' ? regAge : undefined,
                      password: regPassword,
                    });
                    const loggedInUser = await login(regPhone.trim(), regPassword);
                    setCurrentUser(loggedInUser);
                    setPatientName(loggedInUser.full_name);
                    setPatientPhone(loggedInUser.phone);
                    setAuthModalOpen(false);
                    setRegPassword('');
                    setSuccessBanner(`Registered with UHID ${reg.uhid} & signed in!`);
                    queryClient.invalidateQueries({ queryKey: ['my-appointments'] });
                    queryClient.invalidateQueries({ queryKey: ['my-live-queue'] });
                  } catch (err: unknown) {
                    const ex = err as ApiError;
                    setAuthModalError(
                      ex?.response?.data?.error?.message || ex?.response?.data?.detail || 'Registration failed'
                    );
                  } finally {
                    setAuthBusy(false);
                  }
                }}
                className="space-y-3 text-xs"
              >
                <div>
                  <label className="font-bold text-slate-700 block mb-1">Full Name *</label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    value={regName}
                    onChange={(e) => setRegName(e.target.value)}
                    placeholder="e.g. Subham Das"
                    className="w-full p-2.5 rounded-xl border border-slate-300"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="font-bold text-slate-700 block mb-1">Mobile Phone *</label>
                    <input
                      type="tel"
                      required
                      minLength={10}
                      value={regPhone}
                      onChange={(e) => setRegPhone(e.target.value)}
                      placeholder="+919876543210"
                      className="w-full p-2.5 rounded-xl border border-slate-300"
                    />
                  </div>
                  <div>
                    <label className="font-bold text-slate-700 block mb-1">Age *</label>
                    <input
                      type="number"
                      min={0}
                      max={120}
                      value={regAge}
                      onChange={(e) => setRegAge(e.target.value ? parseInt(e.target.value, 10) : '')}
                      className="w-full p-2.5 rounded-xl border border-slate-300"
                    />
                  </div>
                </div>
                <div>
                  <label className="font-bold text-slate-700 block mb-1">Gender *</label>
                  <select
                    value={regGender}
                    onChange={(e) => setRegGender(e.target.value as 'MALE' | 'FEMALE' | 'OTHER')}
                    className="w-full p-2.5 rounded-xl border border-slate-300 bg-white"
                  >
                    <option value="MALE">Male</option>
                    <option value="FEMALE">Female</option>
                    <option value="OTHER">Other</option>
                  </select>
                </div>
                <div>
                  <label className="font-bold text-slate-700 block mb-1">Password (min 6 chars) *</label>
                  <input
                    type="password"
                    required
                    minLength={6}
                    value={regPassword}
                    onChange={(e) => setRegPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full p-2.5 rounded-xl border border-slate-300"
                  />
                </div>
                <Button type="submit" variant="primary" isLoading={authBusy} className="w-full">
                  Register & Continue
                </Button>
              </form>
            ) : (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setAuthBusy(true);
                  setAuthModalError(null);
                  try {
                    const user = await login(loginId.trim(), loginPw);
                    setCurrentUser(user);
                    setPatientName(user.full_name);
                    setPatientPhone(user.phone);
                    setAuthModalOpen(false);
                    setLoginPw('');
                    queryClient.invalidateQueries({ queryKey: ['my-appointments'] });
                    queryClient.invalidateQueries({ queryKey: ['my-live-queue'] });
                  } catch (err: unknown) {
                    const ex = err as ApiError;
                    setAuthModalError(
                      ex?.response?.data?.error?.message || ex?.response?.data?.detail || 'Sign-in failed'
                    );
                  } finally {
                    setAuthBusy(false);
                  }
                }}
                className="space-y-3 text-xs"
              >
                <div>
                  <label className="font-bold text-slate-700 block mb-1">Phone Number or Email *</label>
                  <input
                    type="text"
                    required
                    value={loginId}
                    onChange={(e) => setLoginId(e.target.value)}
                    placeholder="+919876543210"
                    className="w-full p-2.5 rounded-xl border border-slate-300"
                  />
                </div>
                <div>
                  <label className="font-bold text-slate-700 block mb-1">Password *</label>
                  <input
                    type="password"
                    required
                    value={loginPw}
                    onChange={(e) => setLoginPw(e.target.value)}
                    placeholder="••••••••"
                    className="w-full p-2.5 rounded-xl border border-slate-300"
                  />
                </div>
                <Button type="submit" variant="primary" isLoading={authBusy} className="w-full">
                  Sign In to Patient Portal
                </Button>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
