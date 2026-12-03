/**
 * Reception Appointment Desk
 * Complete operational dashboard for today's appointments, physical arrival check-in,
 * desk walk-in scheduling, rescheduling, cancellation, and KPI footfall tracking.
 * Strictly adheres to Rules 3, 5, 6, 7, 17, 18, and 21.
 */

import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  listAppointments,
  getAppointmentSummary,
  checkInAppointment,
  cancelAppointment,
  rescheduleAppointment,
  markNoShow,
  bookAppointment,
  AppointmentItem,
  AppointmentCreatePayload,
} from '../services/appointmentApi';
import { fetchDoctors, fetchDoctorSlots, DoctorSummary, DoctorAvailableSlotsResponse } from '../services/doctorApi';
import { searchPatients, PatientSummary } from '../services/patientApi';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Badge } from '../components/ui/Badge';
import { SupportedLanguage } from '../localization';

interface AppointmentDeskProps {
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
    title: "Reception Appointment Desk",
    subtitle: "Daily patient intake, physical arrival check-in, and slot management",
    kpi_total: "Total Today",
    kpi_confirmed: "Confirmed (Pending Arrival)",
    kpi_checked_in: "Checked-in (In Queue)",
    kpi_completed: "Completed",
    kpi_cancelled: "Cancelled",
    kpi_no_show: "No-Show",
    btn_book_appointment: "+ Book Appointment",
    search_placeholder: "Search by patient name, phone, or UHID...",
    all_doctors: "All Doctors",
    filter_status: "Status",
    status_all: "All",
    status_confirmed: "Confirmed",
    status_checked_in: "Checked-in",
    status_completed: "Completed",
    status_cancelled: "Cancelled",
    status_no_show: "No-Show",
    col_slot: "Slot Time",
    col_token: "Token / Status",
    col_patient: "Patient",
    col_doctor: "Doctor & Room",
    col_source: "Source",
    col_actions: "Desk Actions",
    btn_check_in: "Check In",
    btn_reschedule: "Reschedule",
    btn_cancel: "Cancel",
    btn_no_show: "No-Show",
    no_appointments: "No appointments found matching the selected filters.",
    checkin_modal_title: "Patient Arrival Check-In",
    checkin_modal_desc: "Confirm physical arrival at clinic desk. This will activate the reserved token and place the patient in the live queue.",
    priority_toggle: "Emergency / Senior Citizen Priority",
    priority_reason_label: "Priority Reason (Mandatory if toggled)",
    cancel_modal_title: "Cancel Appointment",
    cancel_reason_label: "Cancellation Reason",
    reschedule_modal_title: "Reschedule Appointment",
    new_date_label: "New Appointment Date",
    select_slot_label: "Select Available Slot",
    reschedule_reason_label: "Reschedule Reason",
    booking_modal_title: "Book Clinic Appointment",
    select_patient: "1. Select or Search Patient",
    select_doctor: "2. Select Specialist",
    select_date_slot: "3. Choose Date & Discrete Slot",
    booking_source: "Intake Source",
    visit_reason: "Chief Complaint / Reason",
    save_booking: "Confirm & Book Slot",
    confirm_checkin: "Confirm Check-In",
    confirm_cancel: "Confirm Cancellation",
    confirm_reschedule: "Confirm Reschedule",
    close: "Close",
  },
  hi: {
    title: "रिसेप्शन अपॉइंटमेंट डेस्क",
    subtitle: "दैनिक रोगी आगमन, चेक-इन और स्लॉट प्रबंधन",
    kpi_total: "कुल आज",
    kpi_confirmed: "पुष्ट (आगमन प्रतीक्षित)",
    kpi_checked_in: "चेक-इन (कतार में)",
    kpi_completed: "संपन्न",
    kpi_cancelled: "रद्द",
    kpi_no_show: "अनुपस्थित (No-Show)",
    btn_book_appointment: "+ नया अपॉइंटमेंट बुक करें",
    search_placeholder: "मरीज का नाम, फोन या UHID खोजें...",
    all_doctors: "सभी डॉक्टर",
    filter_status: "स्थिति",
    status_all: "सभी",
    status_confirmed: "पुष्ट",
    status_checked_in: "चेक-इन",
    status_completed: "संपन्न",
    status_cancelled: "रद्द",
    status_no_show: "अनुपस्थित",
    col_slot: "स्लॉट समय",
    col_token: "टोकन / स्थिति",
    col_patient: "रोगी",
    col_doctor: "डॉक्टर व केबिन",
    col_source: "माध्यम",
    col_actions: "कार्यवाही",
    btn_check_in: "चेक इन",
    btn_reschedule: "पुनर्निर्धारित",
    btn_cancel: "रद्द करें",
    btn_no_show: "अनुपस्थित",
    no_appointments: "चयनित फिल्टर में कोई अपॉइंटमेंट नहीं मिला।",
    checkin_modal_title: "रोगी आगमन चेक-इन",
    checkin_modal_desc: "क्लिनिक डेस्क पर मरीज के भौतिक आगमन की पुष्टि करें। टोकन सक्रिय होकर लाइव कतार में आ जाएगा।",
    priority_toggle: "आपातकालीन / वरिष्ठ नागरिक प्राथमिकता",
    priority_reason_label: "प्राथमिकता का कारण",
    cancel_modal_title: "अपॉइंटमेंट रद्द करें",
    cancel_reason_label: "रद्द करने का कारण",
    reschedule_modal_title: "अपॉइंटमेंट पुनर्निर्धारित करें",
    new_date_label: "नया अपॉइंटमेंट दिनांक",
    select_slot_label: "उपलब्ध स्लॉट चुनें",
    reschedule_reason_label: "पुनर्निर्धारण का कारण",
    booking_modal_title: "क्लिनिक अपॉइंटमेंट बुक करें",
    select_patient: "1. रोगी चुनें या खोजें",
    select_doctor: "2. विशेषज्ञ चुनें",
    select_date_slot: "3. दिनांक व स्लॉट चुनें",
    booking_source: "बुकिंग का स्रोत",
    visit_reason: "परामर्श का कारण",
    save_booking: "पुष्टि करें और बुक करें",
    confirm_checkin: "चेक-इन की पुष्टि करें",
    confirm_cancel: "रद्द करने की पुष्टि करें",
    confirm_reschedule: "पुनर्निर्धारण की पुष्टि करें",
    close: "बंद करें",
  },
  or: {
    title: "ରିସେପସନ ଆପଏଣ୍ଟମେଣ୍ଟ ଡେସ୍କ",
    subtitle: "ଦୈନିକ ରୋଗୀ ଆଗମନ, ଚେକ୍-ଇନ୍ ଏବଂ ସ୍ଲଟ୍ ପରିଚାଳନା",
    kpi_total: "ଆଜିର ମୋଟ",
    kpi_confirmed: "ନିଶ୍ଚିତ (ଆଗମନ ଅପେକ୍ଷାରେ)",
    kpi_checked_in: "ଚେକ୍-ଇନ୍ (ଧାଡିରେ)",
    kpi_completed: "ସମାପ୍ତ",
    kpi_cancelled: "ବାତିଲ",
    kpi_no_show: "ଅନୁପସ୍ଥିତ (No-Show)",
    btn_book_appointment: "+ ଆପଏଣ୍ଟମେଣ୍ଟ ବୁକ୍ କରନ୍ତୁ",
    search_placeholder: "ରୋଗୀଙ୍କ ନାମ, ଫୋନ୍ କିମ୍ବା UHID ଖୋଜନ୍ତୁ...",
    all_doctors: "ସମସ୍ତ ଡାକ୍ତର",
    filter_status: "ସ୍ଥିତି",
    status_all: "ସମସ୍ତ",
    status_confirmed: "ନିଶ୍ଚିତ",
    status_checked_in: "ଚେକ୍-ଇନ୍",
    status_completed: "ସମାପ୍ତ",
    status_cancelled: "ବାତିଲ",
    status_no_show: "ଅନୁପସ୍ଥିତ",
    col_slot: "ସ୍ଲଟ୍ ସମୟ",
    col_token: "ଟୋକନ୍ / ସ୍ଥିତି",
    col_patient: "ରୋଗୀ ବିବରଣୀ",
    col_doctor: "ଡାକ୍ତର ଓ କ୍ୟାବିନ୍",
    col_source: "ମାଧ୍ୟମ",
    col_actions: "ଡେସ୍କ କାର୍ଯ୍ୟ",
    btn_check_in: "ଚେକ୍-ଇନ୍",
    btn_reschedule: "ସମୟ ବଦଳାନ୍ତୁ",
    btn_cancel: "ବାତିଲ କରନ୍ତୁ",
    btn_no_show: "ଅନୁପସ୍ଥିତ",
    no_appointments: "କୌଣସି ଆପଏଣ୍ଟମେଣ୍ଟ ମିଳିଲା ନାହିଁ।",
    checkin_modal_title: "ରୋଗୀ ଆଗମନ ଚେକ୍-ଇନ୍",
    checkin_modal_desc: "କ୍ଲିନିକ୍ ଡେସ୍କରେ ରୋଗୀଙ୍କ ଉପସ୍ଥିତି ନିଶ୍ଚିତ କରନ୍ତୁ। ଟୋକନ୍ ସକ୍ରିୟ ହୋଇ ଲାଇଭ୍ ଧାଡିରେ ଯୋଡିହେବ।",
    priority_toggle: "ଜରୁରୀକାଳୀନ / ବରିଷ୍ଠ ନାଗରିକ ଅଗ୍ରାଧିକାର",
    priority_reason_label: "ଅଗ୍ରାଧିକାର କାରଣ",
    cancel_modal_title: "ଆପଏଣ୍ଟମେଣ୍ଟ ବାତିଲ କରନ୍ତୁ",
    cancel_reason_label: "ବାତିଲ କରିବାର କାରଣ",
    reschedule_modal_title: "ଆପଏଣ୍ଟମେଣ୍ଟ ପୁନଃନିର୍ଦ୍ଧାରଣ କରନ୍ତୁ",
    new_date_label: "ନୂତନ ତାରିଖ",
    select_slot_label: "ଉପଲବ୍ଧ ସ୍ଲଟ୍ ଚୟନ କରନ୍ତୁ",
    reschedule_reason_label: "ପରିବର୍ତ୍ତନର କାରଣ",
    booking_modal_title: "ଆପଏଣ୍ଟମେଣ୍ଟ ବୁକ୍ କରନ୍ତୁ",
    select_patient: "୧. ରୋଗୀ ଚୟନ କରନ୍ତୁ",
    select_doctor: "୨. ବିଶେଷଜ୍ଞ ଡାକ୍ତର ଚୟନ କରନ୍ତୁ",
    select_date_slot: "୩. ତାରିଖ ଏବଂ ଖାଲି ସ୍ଲଟ୍ ଚୟନ କରନ୍ତୁ",
    booking_source: "ବୁକିଂ ମାଧ୍ୟମ",
    visit_reason: "ପରାମର୍ଶର କାରଣ",
    save_booking: "ବୁକିଂ ନିଶ୍ଚିତ କରନ୍ତୁ",
    confirm_checkin: "ଚେକ୍-ଇନ୍ ନିଶ୍ଚିତ କରନ୍ତୁ",
    confirm_cancel: "ବାତିଲ ନିଶ୍ଚିତ କରନ୍ତୁ",
    confirm_reschedule: "ପୁନଃନିର୍ଦ୍ଧାରଣ ନିଶ୍ଚିତ କରନ୍ତୁ",
    close: "ବନ୍ଦ କରନ୍ତୁ",
  },
};

export const AppointmentDesk: React.FC<AppointmentDeskProps> = ({ currentLanguage }) => {
  const queryClient = useQueryClient();
  const txt = UI_TEXT[currentLanguage] || UI_TEXT.en;

  // Local state for filters
  const todayStr = new Date().toISOString().split('T')[0];
  const [selectedDate, setSelectedDate] = useState<string>(todayStr);
  const [selectedDoctorId, setSelectedDoctorId] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [searchQuery, setSearchQuery] = useState<string>('');

  // Modals state
  const [checkInApt, setCheckInApt] = useState<AppointmentItem | null>(null);
  const [isPriority, setIsPriority] = useState<boolean>(false);
  const [priorityReason, setPriorityReason] = useState<string>('');

  const [cancelApt, setCancelApt] = useState<AppointmentItem | null>(null);
  const [cancellationReason, setCancellationReason] = useState<string>('');

  const [rescheduleApt, setRescheduleApt] = useState<AppointmentItem | null>(null);
  const [newRescheduleDate, setNewRescheduleDate] = useState<string>(todayStr);
  const [selectedRescheduleSlot, setSelectedRescheduleSlot] = useState<{ start: string; end: string } | null>(null);
  const [rescheduleReason, setRescheduleReason] = useState<string>('');

  const [isBookModalOpen, setIsBookModalOpen] = useState<boolean>(false);
  const [bookPatientSearch, setBookPatientSearch] = useState<string>('');
  const [selectedPatient, setSelectedPatient] = useState<PatientSummary | null>(null);
  const [bookDoctorId, setBookDoctorId] = useState<string>('');
  const [bookDate, setBookDate] = useState<string>(todayStr);
  const [bookSlot, setBookSlot] = useState<{ start: string; end: string } | null>(null);
  const [bookSource, setBookSource] = useState<'WALK_IN' | 'PHONE' | 'ONLINE'>('WALK_IN');
  const [bookReason, setBookReason] = useState<string>('');

  // Feedback notifications
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Queries
  const { data: appointments = [], isLoading: isLoadingApts } = useQuery({
    queryKey: ['appointments', selectedDate, selectedDoctorId, statusFilter, searchQuery],
    queryFn: () =>
      listAppointments({
        target_date: selectedDate || undefined,
        doctor_id: selectedDoctorId || undefined,
        status: statusFilter,
        q: searchQuery || undefined,
      }),
  });

  const { data: summary } = useQuery({
    queryKey: ['appointment-summary', selectedDate],
    queryFn: () => getAppointmentSummary(selectedDate || undefined),
  });

  const { data: doctors = [] } = useQuery({
    queryKey: ['doctors-list'],
    queryFn: () => fetchDoctors(),
  });

  // Query slots for booking modal
  const { data: bookSlotsData, isLoading: isLoadingBookSlots } = useQuery<DoctorAvailableSlotsResponse>({
    queryKey: ['doctor-slots', bookDoctorId, bookDate],
    queryFn: () => fetchDoctorSlots(bookDoctorId, bookDate),
    enabled: !!bookDoctorId && !!bookDate && isBookModalOpen,
  });

  // Query slots for reschedule modal
  const { data: rescheduleSlotsData, isLoading: isLoadingRescheduleSlots } = useQuery<DoctorAvailableSlotsResponse>({
    queryKey: ['doctor-slots', rescheduleApt?.doctor_id, newRescheduleDate],
    queryFn: () => (rescheduleApt ? fetchDoctorSlots(rescheduleApt.doctor_id, newRescheduleDate) : Promise.reject()),
    enabled: !!rescheduleApt && !!newRescheduleDate,
  });

  // Query patients for booking search
  const { data: searchedPatients = [] } = useQuery({
    queryKey: ['patients-search', bookPatientSearch],
    queryFn: () => searchPatients({ query: bookPatientSearch }),
    enabled: isBookModalOpen && bookPatientSearch.trim().length >= 2,
  });

  // Mutations
  const checkInMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: { is_priority?: boolean; priority_reason?: string } }) =>
      checkInAppointment(id, payload),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['appointments'] });
      queryClient.invalidateQueries({ queryKey: ['appointment-summary'] });
      setCheckInApt(null);
      setIsPriority(false);
      setPriorityReason('');
      setSuccessMsg(`Patient checked in successfully! Token ${data.display_token} is now WAITING in the doctor's queue.`);
      setTimeout(() => setSuccessMsg(null), 5000);
    },
    onError: (err: unknown) => {
      const apiErr = err as ApiError;
      setErrorMsg(apiErr.response?.data?.error?.message || apiErr.response?.data?.detail || 'Check-in failed');
    },
  });

  const cancelMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: { cancellation_reason: string } }) =>
      cancelAppointment(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['appointments'] });
      queryClient.invalidateQueries({ queryKey: ['appointment-summary'] });
      setCancelApt(null);
      setCancellationReason('');
      setSuccessMsg('Appointment cancelled and slot released successfully.');
      setTimeout(() => setSuccessMsg(null), 4000);
    },
    onError: (err: unknown) => {
      const apiErr = err as ApiError;
      setErrorMsg(apiErr.response?.data?.error?.message || apiErr.response?.data?.detail || 'Cancellation failed');
    },
  });

  const rescheduleMutation = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: string;
      payload: { new_appointment_date: string; new_slot_start_time: string; new_slot_end_time: string; reschedule_reason: string };
    }) => rescheduleAppointment(id, payload),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['appointments'] });
      queryClient.invalidateQueries({ queryKey: ['appointment-summary'] });
      setRescheduleApt(null);
      setSelectedRescheduleSlot(null);
      setRescheduleReason('');
      setSuccessMsg(`Appointment rescheduled to ${data.appointment_date} at ${data.slot_start_time}.`);
      setTimeout(() => setSuccessMsg(null), 4000);
    },
    onError: (err: unknown) => {
      const apiErr = err as ApiError;
      setErrorMsg(apiErr.response?.data?.error?.message || apiErr.response?.data?.detail || 'Rescheduling failed');
    },
  });

  const noShowMutation = useMutation({
    mutationFn: (id: string) => markNoShow(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['appointments'] });
      queryClient.invalidateQueries({ queryKey: ['appointment-summary'] });
      setSuccessMsg('Appointment marked as NO_SHOW.');
      setTimeout(() => setSuccessMsg(null), 4000);
    },
    onError: (err: unknown) => {
      const apiErr = err as ApiError;
      setErrorMsg(apiErr.response?.data?.error?.message || 'Action failed');
    },
  });

  const bookMutation = useMutation({
    mutationFn: (payload: AppointmentCreatePayload) => bookAppointment(payload),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['appointments'] });
      queryClient.invalidateQueries({ queryKey: ['appointment-summary'] });
      setIsBookModalOpen(false);
      setSelectedPatient(null);
      setBookSlot(null);
      setBookReason('');
      setSuccessMsg(`Appointment booked successfully! Reference Token ${data.display_token} pre-reserved.`);
      setTimeout(() => setSuccessMsg(null), 5000);
    },
    onError: (err: unknown) => {
      const apiErr = err as ApiError;
      setErrorMsg(apiErr.response?.data?.error?.message || apiErr.response?.data?.detail || 'Booking failed');
    },
  });

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'CONFIRMED':
        return <Badge variant="info">Confirmed</Badge>;
      case 'CHECKED_IN':
        return <Badge variant="healthy">Checked-in</Badge>;
      case 'COMPLETED':
        return <Badge variant="healthy">Completed</Badge>;
      case 'CANCELLED':
        return <Badge variant="down">Cancelled</Badge>;
      case 'NO_SHOW':
        return <Badge variant="degraded">No-Show</Badge>;
      default:
        return <Badge variant="neutral">{status}</Badge>;
    }
  };

  return (
    <div className="space-y-6">
      {/* Title & Header Banner */}
      <div className="bg-gradient-to-r from-teal-700 via-teal-600 to-blue-700 rounded-2xl p-6 text-white shadow-md flex flex-wrap items-center justify-between gap-4">
        <div>
          <span className="inline-block bg-white/20 text-white font-bold text-xs px-3 py-1 rounded-full uppercase tracking-wider backdrop-blur-sm mb-2">
            Front Desk Operations Tier
          </span>
          <h2 className="text-2xl font-black">{txt.title}</h2>
          <p className="text-teal-100 text-xs sm:text-sm mt-1">{txt.subtitle}</p>
        </div>
        <Button
          variant="secondary"
          onClick={() => {
            setIsBookModalOpen(true);
            if (doctors.length > 0 && !bookDoctorId) {
              setBookDoctorId(doctors[0].id);
            }
          }}
          className="bg-white text-teal-800 hover:bg-teal-50 font-bold text-xs sm:text-sm shadow-md"
        >
          {txt.btn_book_appointment}
        </Button>
      </div>

      {/* Notifications */}
      {successMsg && (
        <div className="bg-emerald-50 border border-emerald-300 text-emerald-800 text-xs rounded-xl p-3 flex items-center justify-between">
          <span>✓ {successMsg}</span>
          <button onClick={() => setSuccessMsg(null)} className="font-bold text-emerald-600">✕</button>
        </div>
      )}
      {errorMsg && (
        <div className="bg-rose-50 border border-rose-300 text-rose-800 text-xs rounded-xl p-3 flex items-center justify-between">
          <span>⚠ {errorMsg}</span>
          <button onClick={() => setErrorMsg(null)} className="font-bold text-rose-600">✕</button>
        </div>
      )}

      {/* KPI Stats Bar */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
          <p className="text-[11px] font-semibold text-slate-500 uppercase">{txt.kpi_total}</p>
          <p className="text-2xl font-black text-slate-800 mt-1">{summary?.total_appointments ?? 0}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-blue-200 shadow-sm bg-blue-50/20">
          <p className="text-[11px] font-semibold text-blue-600 uppercase">{txt.kpi_confirmed}</p>
          <p className="text-2xl font-black text-blue-700 mt-1">{summary?.confirmed ?? 0}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-emerald-200 shadow-sm bg-emerald-50/20">
          <p className="text-[11px] font-semibold text-emerald-600 uppercase">{txt.kpi_checked_in}</p>
          <p className="text-2xl font-black text-emerald-700 mt-1">{summary?.checked_in ?? 0}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-purple-200 shadow-sm bg-purple-50/20">
          <p className="text-[11px] font-semibold text-purple-600 uppercase">{txt.kpi_completed}</p>
          <p className="text-2xl font-black text-purple-700 mt-1">{summary?.completed ?? 0}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-rose-200 shadow-sm bg-rose-50/20">
          <p className="text-[11px] font-semibold text-rose-600 uppercase">{txt.kpi_cancelled}</p>
          <p className="text-2xl font-black text-rose-700 mt-1">{summary?.cancelled ?? 0}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-amber-200 shadow-sm bg-amber-50/20">
          <p className="text-[11px] font-semibold text-amber-600 uppercase">{txt.kpi_no_show}</p>
          <p className="text-2xl font-black text-amber-700 mt-1">{summary?.no_show ?? 0}</p>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-sm space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          {/* Target Date */}
          <div>
            <label className="text-xs font-bold text-slate-700 block mb-1">Appointment Date</label>
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              className="w-full text-xs p-2.5 rounded-xl border border-slate-200 bg-white"
            />
          </div>

          {/* Doctor Dropdown */}
          <div>
            <label className="text-xs font-bold text-slate-700 block mb-1">Doctor Specialist</label>
            <select
              value={selectedDoctorId}
              onChange={(e) => setSelectedDoctorId(e.target.value)}
              className="w-full text-xs p-2.5 rounded-xl border border-slate-200 bg-white"
            >
              <option value="">{txt.all_doctors}</option>
              {doctors.map((d: DoctorSummary) => (
                <option key={d.id} value={d.id}>
                  Dr. {d.full_name} ({d.specialties.map((s) => s.name).join(', ')})
                </option>
              ))}
            </select>
          </div>

          {/* Search Input */}
          <div className="md:col-span-2">
            <label className="text-xs font-bold text-slate-700 block mb-1">Search Patient</label>
            <input
              type="text"
              placeholder={txt.search_placeholder}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full text-xs p-2.5 rounded-xl border border-slate-200 bg-white"
            />
          </div>
        </div>

        {/* Status Filter Buttons */}
        <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-slate-100">
          <span className="text-xs font-semibold text-slate-500 mr-2">{txt.filter_status}:</span>
          {[
            { id: 'ALL', label: txt.status_all },
            { id: 'CONFIRMED', label: txt.status_confirmed },
            { id: 'CHECKED_IN', label: txt.status_checked_in },
            { id: 'COMPLETED', label: txt.status_completed },
            { id: 'CANCELLED', label: txt.status_cancelled },
            { id: 'NO_SHOW', label: txt.status_no_show },
          ].map((st) => (
            <button
              key={st.id}
              onClick={() => setStatusFilter(st.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                statusFilter === st.id
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {st.label}
            </button>
          ))}
        </div>
      </div>

      {/* Main Appointments Table */}
      <Card title="Today's Appointment Roster" subtitle={`${appointments.length} consultations scheduled`}>
        {isLoadingApts ? (
          <div className="p-8 text-center text-xs text-slate-400">Loading appointments...</div>
        ) : appointments.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-400">{txt.no_appointments}</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase border-b border-slate-100">
                <tr>
                  <th className="p-3 font-semibold">{txt.col_slot}</th>
                  <th className="p-3 font-semibold">{txt.col_token}</th>
                  <th className="p-3 font-semibold">{txt.col_patient}</th>
                  <th className="p-3 font-semibold">{txt.col_doctor}</th>
                  <th className="p-3 font-semibold">{txt.col_source}</th>
                  <th className="p-3 font-semibold text-right">{txt.col_actions}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {appointments.map((apt) => (
                  <tr key={apt.id} className="hover:bg-slate-50/60 transition-colors">
                    {/* Slot Time */}
                    <td className="p-3 whitespace-nowrap">
                      <div className="font-bold text-slate-800 text-sm font-mono">
                        {apt.slot_start_time.slice(0, 5)} - {apt.slot_end_time.slice(0, 5)}
                      </div>
                      <div className="text-[10px] text-slate-400">{apt.appointment_date}</div>
                    </td>

                    {/* Token & Status */}
                    <td className="p-3 whitespace-nowrap">
                      <div className="flex items-center gap-2">
                        {apt.display_token ? (
                          <span className="font-mono font-black text-sm bg-slate-100 px-2 py-0.5 rounded border border-slate-200 text-slate-700">
                            {apt.display_token}
                          </span>
                        ) : (
                          <span className="text-slate-400 italic">No Token</span>
                        )}
                        {getStatusBadge(apt.status)}
                      </div>
                      {apt.checked_in_at && (
                        <div className="text-[10px] text-emerald-600 mt-1 font-mono">
                          Checked-in: {new Date(apt.checked_in_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        </div>
                      )}
                    </td>

                    {/* Patient */}
                    <td className="p-3">
                      <div className="font-bold text-slate-900">{apt.patient_name}</div>
                      <div className="text-[11px] font-mono text-slate-500">
                        {apt.patient_uhid} • {apt.patient_phone}
                      </div>
                      {apt.reason && <div className="text-[11px] text-slate-400 italic mt-0.5 line-clamp-1">{apt.reason}</div>}
                    </td>

                    {/* Doctor & Room */}
                    <td className="p-3">
                      <div className="font-semibold text-slate-800">Dr. {apt.doctor_name}</div>
                      <div className="text-[11px] text-slate-500">
                        {apt.doctor_specialty} • {apt.doctor_room_number ? `Room ${apt.doctor_room_number}` : 'Cabin'}
                      </div>
                    </td>

                    {/* Source */}
                    <td className="p-3 whitespace-nowrap">
                      <span className="text-[11px] font-medium bg-slate-100 text-slate-600 px-2 py-0.5 rounded-full border">
                        {apt.source}
                      </span>
                    </td>

                    {/* Actions */}
                    <td className="p-3 text-right whitespace-nowrap space-x-1.5">
                      {apt.status === 'CONFIRMED' && (
                        <>
                          <Button
                            variant="primary"
                            onClick={() => {
                              setCheckInApt(apt);
                              setIsPriority(false);
                              setPriorityReason('');
                            }}
                            className="bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] px-2.5 py-1"
                          >
                            ✓ {txt.btn_check_in}
                          </Button>

                          <Button
                            variant="outline"
                            onClick={() => {
                              setRescheduleApt(apt);
                              setNewRescheduleDate(apt.appointment_date);
                              setSelectedRescheduleSlot(null);
                              setRescheduleReason('');
                            }}
                            className="text-[11px] px-2.5 py-1 text-blue-600 border-blue-200 hover:bg-blue-50"
                          >
                            {txt.btn_reschedule}
                          </Button>

                          <Button
                            variant="outline"
                            onClick={() => {
                              setCancelApt(apt);
                              setCancellationReason('');
                            }}
                            className="text-[11px] px-2.5 py-1 text-rose-600 border-rose-200 hover:bg-rose-50"
                          >
                            {txt.btn_cancel}
                          </Button>

                          <button
                            onClick={() => noShowMutation.mutate(apt.id)}
                            className="text-[10px] text-amber-700 hover:underline px-1 py-1"
                          >
                            {txt.btn_no_show}
                          </button>
                        </>
                      )}

                      {apt.status === 'CHECKED_IN' && (
                        <span className="text-[11px] font-bold text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-lg border border-emerald-200 inline-flex items-center gap-1">
                          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-ping"></span>
                          In Live Queue
                        </span>
                      )}

                      {apt.status === 'CANCELLED' && (
                        <span className="text-[11px] text-slate-400 italic">
                          {apt.cancellation_reason || 'Cancelled'}
                        </span>
                      )}

                      {apt.status === 'COMPLETED' && (
                        <span className="text-[11px] text-purple-600 font-semibold">Consultation Finished</span>
                      )}

                      {apt.status === 'NO_SHOW' && (
                        <span className="text-[11px] text-amber-600 font-semibold">Patient Absent</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Modal 1: Check-in Arrival */}
      {checkInApt && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4 border border-slate-200">
            <h3 className="text-lg font-bold text-slate-900">{txt.checkin_modal_title}</h3>
            <p className="text-xs text-slate-500">{txt.checkin_modal_desc}</p>

            <div className="bg-teal-50/60 p-3 rounded-xl border border-teal-200 text-xs space-y-1">
              <p className="font-bold text-teal-900">{checkInApt.patient_name} ({checkInApt.patient_uhid})</p>
              <p className="text-teal-700">Dr. {checkInApt.doctor_name} • {checkInApt.doctor_specialty}</p>
              <p className="text-teal-700 font-mono">Slot: {checkInApt.slot_start_time.slice(0, 5)} - {checkInApt.slot_end_time.slice(0, 5)}</p>
              <p className="text-teal-800 font-bold mt-1">Pre-reserved Token: {checkInApt.display_token}</p>
            </div>

            <div className="space-y-3 pt-2">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={isPriority}
                  onChange={(e) => setIsPriority(e.target.checked)}
                  className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
                />
                <span className="text-xs font-semibold text-slate-800">{txt.priority_toggle}</span>
              </label>

              {isPriority && (
                <div>
                  <label className="text-xs font-semibold text-slate-700 block mb-1">
                    {txt.priority_reason_label} <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. Severe chest pain, acute respiratory distress, senior citizen"
                    value={priorityReason}
                    onChange={(e) => setPriorityReason(e.target.value)}
                    className="w-full text-xs p-2.5 rounded-lg border border-slate-300"
                  />
                </div>
              )}
            </div>

            <div className="flex justify-end gap-2 pt-4 border-t">
              <Button variant="outline" onClick={() => setCheckInApt(null)}>
                {txt.close}
              </Button>
              <Button
                variant="primary"
                isLoading={checkInMutation.isPending}
                disabled={isPriority && !priorityReason.trim()}
                onClick={() =>
                  checkInMutation.mutate({
                    id: checkInApt.id,
                    payload: {
                      is_priority: isPriority,
                      priority_reason: isPriority ? priorityReason.trim() : undefined,
                    },
                  })
                }
                className="bg-emerald-600 hover:bg-emerald-700 text-white font-bold"
              >
                {txt.confirm_checkin}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Modal 2: Cancel Appointment */}
      {cancelApt && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4 border border-slate-200">
            <h3 className="text-lg font-bold text-slate-900">{txt.cancel_modal_title}</h3>
            <p className="text-xs text-slate-500">
              Cancelling will release the slot and token. Other patients can immediately book this time.
            </p>

            <div className="bg-rose-50/60 p-3 rounded-xl border border-rose-200 text-xs">
              <p className="font-bold text-rose-900">{cancelApt.patient_name}</p>
              <p className="text-rose-700 font-mono">Date: {cancelApt.appointment_date} @ {cancelApt.slot_start_time.slice(0, 5)}</p>
            </div>

            <div>
              <label className="text-xs font-semibold text-slate-700 block mb-1">
                {txt.cancel_reason_label} <span className="text-rose-500">*</span>
              </label>
              <textarea
                rows={3}
                placeholder="Reason for cancellation..."
                value={cancellationReason}
                onChange={(e) => setCancellationReason(e.target.value)}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300"
              />
            </div>

            <div className="flex justify-end gap-2 pt-4 border-t">
              <Button variant="outline" onClick={() => setCancelApt(null)}>
                {txt.close}
              </Button>
              <Button
                variant="primary"
                isLoading={cancelMutation.isPending}
                disabled={!cancellationReason.trim()}
                onClick={() =>
                  cancelMutation.mutate({
                    id: cancelApt.id,
                    payload: { cancellation_reason: cancellationReason.trim() },
                  })
                }
                className="bg-rose-600 hover:bg-rose-700 text-white font-bold"
              >
                {txt.confirm_cancel}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Modal 3: Reschedule Appointment */}
      {rescheduleApt && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4 border border-slate-200 max-h-[85vh] overflow-y-auto">
            <h3 className="text-lg font-bold text-slate-900">{txt.reschedule_modal_title}</h3>
            <p className="text-xs text-slate-500">
              Rescheduling patient {rescheduleApt.patient_name} with Dr. {rescheduleApt.doctor_name}.
            </p>

            <div>
              <label className="text-xs font-bold text-slate-700 block mb-1">{txt.new_date_label}</label>
              <input
                type="date"
                min={todayStr}
                value={newRescheduleDate}
                onChange={(e) => {
                  setNewRescheduleDate(e.target.value);
                  setSelectedRescheduleSlot(null);
                }}
                className="w-full text-xs p-2.5 rounded-xl border border-slate-300 bg-white"
              />
            </div>

            {/* Available Slots */}
            <div>
              <label className="text-xs font-bold text-slate-700 block mb-1">{txt.select_slot_label}</label>
              {isLoadingRescheduleSlots ? (
                <p className="text-xs text-slate-400 py-3">Calculating available doctor slots...</p>
              ) : rescheduleSlotsData?.is_on_leave ? (
                <div className="p-3 bg-rose-50 border border-rose-200 text-rose-700 rounded-xl text-xs">
                  ⚠ Doctor is on leave on this date: {rescheduleSlotsData.leave_reason || 'Leave'}
                </div>
              ) : rescheduleSlotsData && rescheduleSlotsData.slots.length > 0 ? (
                <div className="grid grid-cols-3 sm:grid-cols-4 gap-2 max-h-48 overflow-y-auto p-1">
                  {rescheduleSlotsData.slots.map((s) => {
                    const isSelected = selectedRescheduleSlot?.start === s.slot_start_time;
                    return (
                      <button
                        key={s.slot_start_time}
                        disabled={!s.is_available}
                        onClick={() => setSelectedRescheduleSlot({ start: s.slot_start_time, end: s.slot_end_time })}
                        className={`p-2 rounded-lg text-xs font-mono font-semibold transition-all text-center ${
                          !s.is_available
                            ? 'bg-slate-100 text-slate-400 border border-slate-200 cursor-not-allowed line-through'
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
                <p className="text-xs text-slate-400 py-2">No available slots on this date.</p>
              )}
            </div>

            <div>
              <label className="text-xs font-bold text-slate-700 block mb-1">
                {txt.reschedule_reason_label} <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                placeholder="Reason for changing consultation date..."
                value={rescheduleReason}
                onChange={(e) => setRescheduleReason(e.target.value)}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300"
              />
            </div>

            <div className="flex justify-end gap-2 pt-4 border-t">
              <Button variant="outline" onClick={() => setRescheduleApt(null)}>
                {txt.close}
              </Button>
              <Button
                variant="primary"
                isLoading={rescheduleMutation.isPending}
                disabled={!selectedRescheduleSlot || !rescheduleReason.trim()}
                onClick={() => {
                  if (selectedRescheduleSlot) {
                    rescheduleMutation.mutate({
                      id: rescheduleApt.id,
                      payload: {
                        new_appointment_date: newRescheduleDate,
                        new_slot_start_time: selectedRescheduleSlot.start,
                        new_slot_end_time: selectedRescheduleSlot.end,
                        reschedule_reason: rescheduleReason.trim(),
                      },
                    });
                  }
                }}
                className="bg-blue-600 hover:bg-blue-700 text-white font-bold"
              >
                {txt.confirm_reschedule}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Modal 4: Book Appointment from Desk */}
      {isBookModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-xl w-full p-6 shadow-2xl space-y-4 border border-slate-200 max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-bold text-slate-900">{txt.booking_modal_title}</h3>

            {/* Step 1: Select Patient */}
            <div className="space-y-2 pb-3 border-b">
              <label className="text-xs font-bold text-slate-700 block">{txt.select_patient}</label>
              {selectedPatient ? (
                <div className="p-3 bg-teal-50 border border-teal-200 rounded-xl flex items-center justify-between text-xs">
                  <div>
                    <p className="font-bold text-teal-900">{selectedPatient.full_name}</p>
                    <p className="text-teal-700 font-mono">UHID: {selectedPatient.uhid} • Phone: {selectedPatient.phone}</p>
                  </div>
                  <button
                    onClick={() => setSelectedPatient(null)}
                    className="text-xs text-rose-600 font-semibold hover:underline"
                  >
                    Change
                  </button>
                </div>
              ) : (
                <div className="space-y-2">
                  <input
                    type="text"
                    placeholder="Type patient name, phone, or UHID to search..."
                    value={bookPatientSearch}
                    onChange={(e) => setBookPatientSearch(e.target.value)}
                    className="w-full text-xs p-2.5 rounded-xl border border-slate-300"
                  />
                  {searchedPatients.length > 0 && (
                    <div className="max-h-36 overflow-y-auto divide-y divide-slate-100 border border-slate-200 rounded-xl bg-white shadow-sm">
                      {searchedPatients.map((p) => (
                        <div
                          key={p.id}
                          onClick={() => setSelectedPatient(p)}
                          className="p-2.5 text-xs hover:bg-slate-50 cursor-pointer flex justify-between items-center"
                        >
                          <div>
                            <span className="font-bold text-slate-800">{p.full_name}</span>
                            <span className="text-slate-500 font-mono ml-2">({p.uhid})</span>
                          </div>
                          <span className="text-[11px] font-mono text-slate-600">{p.phone}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Step 2: Select Doctor & Date */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pb-3 border-b">
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">{txt.select_doctor}</label>
                <select
                  value={bookDoctorId}
                  onChange={(e) => {
                    setBookDoctorId(e.target.value);
                    setBookSlot(null);
                  }}
                  className="w-full text-xs p-2.5 rounded-xl border border-slate-300 bg-white"
                >
                  {doctors.map((d: DoctorSummary) => (
                    <option key={d.id} value={d.id}>
                      Dr. {d.full_name} ({d.specialties.map((s) => s.name).join(', ')})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">Consultation Date</label>
                <input
                  type="date"
                  min={todayStr}
                  value={bookDate}
                  onChange={(e) => {
                    setBookDate(e.target.value);
                    setBookSlot(null);
                  }}
                  className="w-full text-xs p-2.5 rounded-xl border border-slate-300 bg-white"
                />
              </div>
            </div>

            {/* Step 3: Slots */}
            <div className="space-y-1.5 pb-3 border-b">
              <label className="text-xs font-bold text-slate-700 block">{txt.select_date_slot}</label>
              {isLoadingBookSlots ? (
                <p className="text-xs text-slate-400 py-2">Loading available slots...</p>
              ) : bookSlotsData?.is_on_leave ? (
                <div className="p-3 bg-rose-50 border border-rose-200 text-rose-700 rounded-xl text-xs">
                  ⚠ Doctor is on leave on {bookDate}: {bookSlotsData.leave_reason || 'Leave'}
                </div>
              ) : bookSlotsData && bookSlotsData.slots.length > 0 ? (
                <div className="grid grid-cols-3 sm:grid-cols-4 gap-2 max-h-36 overflow-y-auto p-1">
                  {bookSlotsData.slots.map((s) => {
                    const isSelected = bookSlot?.start === s.slot_start_time;
                    return (
                      <button
                        key={s.slot_start_time}
                        disabled={!s.is_available}
                        onClick={() => setBookSlot({ start: s.slot_start_time, end: s.slot_end_time })}
                        className={`p-2 rounded-lg text-xs font-mono font-semibold transition-all text-center ${
                          !s.is_available
                            ? 'bg-slate-100 text-slate-400 border border-slate-200 cursor-not-allowed line-through'
                            : isSelected
                            ? 'bg-teal-600 text-white shadow-md'
                            : 'bg-white border border-teal-200 text-teal-700 hover:bg-teal-50'
                        }`}
                      >
                        {s.slot_start_time.slice(0, 5)}
                      </button>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-slate-400 py-2">No shifts or slots available on this date.</p>
              )}
            </div>

            {/* Step 4: Source & Reason */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">{txt.booking_source}</label>
                <select
                  value={bookSource}
                  onChange={(e) => setBookSource(e.target.value as 'WALK_IN' | 'PHONE' | 'ONLINE')}
                  className="w-full text-xs p-2.5 rounded-xl border border-slate-300 bg-white"
                >
                  <option value="WALK_IN">Walk-in at Desk</option>
                  <option value="PHONE">Phone Booking</option>
                  <option value="ONLINE">Online Portal</option>
                </select>
              </div>

              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">{txt.visit_reason}</label>
                <input
                  type="text"
                  placeholder="e.g. Fever, follow-up, general review"
                  value={bookReason}
                  onChange={(e) => setBookReason(e.target.value)}
                  className="w-full text-xs p-2.5 rounded-xl border border-slate-300"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-4 border-t">
              <Button variant="outline" onClick={() => setIsBookModalOpen(false)}>
                {txt.close}
              </Button>
              <Button
                variant="primary"
                isLoading={bookMutation.isPending}
                disabled={!selectedPatient || !bookDoctorId || !bookSlot}
                onClick={() => {
                  if (selectedPatient && bookSlot) {
                    bookMutation.mutate({
                      doctor_id: bookDoctorId,
                      patient_id: selectedPatient.id,
                      appointment_date: bookDate,
                      slot_start_time: bookSlot.start,
                      slot_end_time: bookSlot.end,
                      source: bookSource,
                      reason: bookReason.trim() || undefined,
                    });
                  }
                }}
                className="bg-teal-600 hover:bg-teal-700 text-white font-bold"
              >
                {txt.save_booking}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
