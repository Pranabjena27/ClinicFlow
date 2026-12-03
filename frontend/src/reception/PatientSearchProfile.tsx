import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Search,
  User,
  ShieldAlert,
  AlertCircle,
  CheckCircle,
  UserPlus,
  ChevronRight,
  RotateCcw,
} from 'lucide-react';
import {
  searchPatients,
  getPatientProfile,
  getPatientAppointments,
  PatientSummary,
  PatientDetail,
  PatientAppointmentItem,
} from '../services/patientApi';

interface PatientSearchProfileProps {
  onRegisterWalkInForPatient?: (patient: PatientDetail | PatientSummary) => void;
}

export const PatientSearchProfile: React.FC<PatientSearchProfileProps> = ({
  onRegisterWalkInForPatient,
}) => {
  const { t } = useTranslation();
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [searchResults, setSearchResults] = useState<PatientSummary[]>([]);
  const [searchLoading, setSearchLoading] = useState<boolean>(false);
  const [selectedPatient, setSelectedPatient] = useState<PatientDetail | null>(null);
  const [appointments, setAppointments] = useState<PatientAppointmentItem[]>([]);
  const [loadingProfile, setLoadingProfile] = useState<boolean>(false);
  const [toastMessage, setToastMessage] = useState<{ text: string; isError?: boolean } | null>(null);

  const showToast = (text: string, isError = false) => {
    setToastMessage({ text, isError });
    setTimeout(() => setToastMessage(null), 4000);
  };

  const handleSearch = async () => {
    if (!searchQuery.trim()) {
      showToast('Please enter a patient UHID, Name, or Phone number to search.', true);
      return;
    }
    setSearchLoading(true);
    try {
      const results = await searchPatients({ query: searchQuery.trim() });
      setSearchResults(results);
      if (results.length === 0) {
        showToast('No patients matched your search criteria.', false);
      }
    } catch (err: any) {
      showToast(err?.response?.data?.message || 'Failed to search patients.', true);
    } finally {
      setSearchLoading(false);
    }
  };

  const handleOpenProfile = async (patientId: string) => {
    setLoadingProfile(true);
    try {
      const [profile, aptList] = await Promise.all([
        getPatientProfile(patientId),
        getPatientAppointments(patientId),
      ]);
      setSelectedPatient(profile);
      setAppointments(aptList);
    } catch (err: any) {
      showToast(err?.response?.data?.message || 'Failed to load patient record.', true);
    } finally {
      setLoadingProfile(false);
    }
  };

  return (
    <div className="space-y-6">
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
            Dismiss
          </button>
        </div>
      )}

      {/* Main Grid: Search & Results (Left) vs Patient Authorized Profile (Right) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Col: Search & Results */}
        <div className="lg:col-span-5 space-y-4">
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5 space-y-4">
            <div>
              <h2 className="text-base font-bold text-slate-900">Patient Search</h2>
              <p className="text-xs text-slate-500">
                Search Master Patient Index (MPI) by UHID, full legal name, or contact phone.
              </p>
            </div>

            <div className="space-y-2">
              <div className="relative">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3.5" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
                  placeholder={t('patient.searchPlaceholder')}
                  className="w-full pl-9 pr-3 py-2.5 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white"
                />
              </div>

              <button
                onClick={handleSearch}
                disabled={searchLoading}
                className="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs sm:text-sm transition-colors shadow-sm disabled:opacity-50"
              >
                {searchLoading ? 'Searching...' : t('forms.search')}
              </button>
            </div>
          </div>

          {/* Search Results List */}
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
            <div className="p-4 border-b border-slate-100 flex items-center justify-between">
              <div className="text-xs font-bold uppercase tracking-wider text-slate-500">
                Matched Patients ({searchResults.length})
              </div>
            </div>

            {searchResults.length > 0 ? (
              <div className="divide-y divide-slate-100 max-h-[500px] overflow-y-auto">
                {searchResults.map((p) => {
                  const isSelected = selectedPatient?.id === p.id;
                  return (
                    <div
                      key={p.id}
                      onClick={() => handleOpenProfile(p.id)}
                      className={`p-4 transition-all cursor-pointer flex items-center justify-between ${
                        isSelected
                          ? 'bg-blue-50/80 border-l-4 border-blue-600'
                          : 'hover:bg-slate-50'
                      }`}
                    >
                      <div className="space-y-1">
                        <div className="font-bold text-slate-900 text-sm flex items-center space-x-2">
                          <span>{p.full_name}</span>
                          <span className="text-[10px] font-mono font-bold text-blue-600 bg-blue-50 px-1.5 py-0.5 rounded border border-blue-200/60">
                            {p.uhid}
                          </span>
                        </div>
                        <div className="text-xs text-slate-500 flex items-center space-x-2">
                          <span>{p.phone}</span>
                          <span>•</span>
                          <span>{p.gender}</span>
                          <span>•</span>
                          <span>{p.age_years ? `${p.age_years} yrs` : p.date_of_birth || 'N/A'}</span>
                        </div>
                      </div>

                      <ChevronRight className="w-5 h-5 text-slate-400 flex-shrink-0" />
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="py-12 text-center text-slate-400 text-xs space-y-1">
                <User className="w-8 h-8 mx-auto text-slate-300" />
                <p className="font-medium text-slate-600">No patients to display</p>
                <p className="text-slate-400">Search above using phone, name, or UHID</p>
              </div>
            )}
          </div>
        </div>

        {/* Right Col: Authorized Demographic & Scheduling Profile */}
        <div className="lg:col-span-7">
          {loadingProfile ? (
            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-16 text-center space-y-3">
              <RotateCcw className="w-8 h-8 mx-auto text-blue-600 animate-spin" />
              <p className="text-sm font-semibold text-slate-700">Loading authorized patient profile...</p>
            </div>
          ) : selectedPatient ? (
            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 space-y-6">
              {/* Header Card */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-5">
                <div className="flex items-center space-x-4">
                  <div className="w-14 h-14 rounded-2xl bg-blue-50 border border-blue-200/60 flex items-center justify-center text-blue-600 font-bold text-xl">
                    {selectedPatient.full_name.charAt(0)}
                  </div>
                  <div>
                    <div className="flex items-center space-x-2">
                      <h2 className="text-xl font-bold text-slate-900">{selectedPatient.full_name}</h2>
                      <span className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold uppercase bg-emerald-100 text-emerald-800">
                        {selectedPatient.status || 'ACTIVE'}
                      </span>
                    </div>
                    <div className="text-xs font-mono font-bold text-blue-600 mt-0.5">
                      UHID: {selectedPatient.uhid}
                    </div>
                  </div>
                </div>

                {onRegisterWalkInForPatient && (
                  <button
                    onClick={() => onRegisterWalkInForPatient(selectedPatient)}
                    className="py-2.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs sm:text-sm flex items-center space-x-2 transition-all shadow-sm"
                  >
                    <UserPlus className="w-4 h-4" />
                    <span>Book Walk-In</span>
                  </button>
                )}
              </div>

              {/* STRICT CLINICAL PHI SHIELDING NOTICE (AGENTS.md Rule 2.3 & User Request) */}
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/90 flex items-start space-x-3 text-xs text-slate-600 leading-relaxed">
                <ShieldAlert className="w-5 h-5 text-amber-600 flex-shrink-0 mt-0.5" />
                <div>
                  <span className="font-bold text-slate-800 block mb-0.5">
                    Role-Based Access Control Notice (Reception Staff Isolation)
                  </span>
                  <span>
                    In strict compliance with healthcare confidentiality directives, front-desk staff are authorized
                    to view demographic and appointment scheduling records. Clinical consultation notes, diagnostic
                    findings, symptoms, and prescriptions are Protected Health Information (PHI) accessible exclusively
                    by treating clinical doctors.
                  </span>
                </div>
              </div>

              {/* Permitted Demographic Details Grid */}
              <div>
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">
                  Authorized Patient Demographics
                </h3>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 p-4 rounded-xl bg-slate-50/70 border border-slate-200/70 text-xs">
                  <div>
                    <span className="text-slate-400 block font-medium">Gender</span>
                    <span className="font-bold text-slate-800">{selectedPatient.gender}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block font-medium">Age / DOB</span>
                    <span className="font-bold text-slate-800">
                      {selectedPatient.age_years ? `${selectedPatient.age_years} Years` : selectedPatient.date_of_birth || 'N/A'}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block font-medium">Blood Group</span>
                    <span className="font-bold text-slate-800">{selectedPatient.blood_group || 'N/A'}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block font-medium">Primary Phone</span>
                    <span className="font-bold text-slate-800 font-mono">{selectedPatient.phone}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block font-medium">Email</span>
                    <span className="font-semibold text-slate-800">{selectedPatient.email || 'None on file'}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block font-medium">Known Allergies</span>
                    <span className="font-bold text-rose-600">{selectedPatient.known_allergies || 'None recorded'}</span>
                  </div>
                  <div className="sm:col-span-2">
                    <span className="text-slate-400 block font-medium">Residential Address</span>
                    <span className="font-semibold text-slate-800">{selectedPatient.address || 'None on file'}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block font-medium">Emergency Contact</span>
                    <span className="font-semibold text-slate-800">
                      {selectedPatient.emergency_contact_phone || 'None on file'}
                    </span>
                  </div>
                </div>
              </div>

              {/* Patient Appointment History */}
              <div className="space-y-3 pt-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  Appointment Scheduling History ({appointments.length})
                </h3>

                {appointments.length > 0 ? (
                  <div className="divide-y divide-slate-100 border border-slate-200/80 rounded-xl overflow-hidden">
                    {appointments.map((apt) => (
                      <div key={apt.id} className="p-3.5 bg-white hover:bg-slate-50 flex items-center justify-between text-xs">
                        <div className="space-y-1">
                          <div className="flex items-center space-x-2">
                            <span className="font-bold text-slate-900">{apt.doctor_name}</span>
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 font-medium">
                              {apt.specialty_name}
                            </span>
                          </div>
                          <div className="text-slate-500 flex items-center space-x-2">
                            <span>Date: {apt.appointment_date}</span>
                            <span>•</span>
                            <span>Slot: {apt.slot_start_time.slice(0, 5)} - {apt.slot_end_time.slice(0, 5)}</span>
                            <span>•</span>
                            <span>Source: {apt.source}</span>
                          </div>
                        </div>

                        <span
                          className={`px-2.5 py-1 rounded-full text-[10px] font-bold uppercase tracking-wider ${
                            apt.status === 'COMPLETED'
                              ? 'bg-emerald-100 text-emerald-800'
                              : apt.status === 'CHECKED_IN'
                              ? 'bg-teal-100 text-teal-800'
                              : apt.status === 'CONFIRMED'
                              ? 'bg-blue-100 text-blue-800'
                              : apt.status === 'CANCELLED'
                              ? 'bg-rose-100 text-rose-800'
                              : 'bg-amber-100 text-amber-800'
                          }`}
                        >
                          {apt.status}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="py-6 text-center text-slate-400 text-xs border border-dashed border-slate-200 rounded-xl">
                    No past appointments recorded for this patient.
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-12 text-center text-slate-400 space-y-2">
              <User className="w-12 h-12 mx-auto text-slate-300" />
              <p className="font-bold text-slate-700 text-sm">No Patient Selected</p>
              <p className="text-xs text-slate-400 max-w-sm mx-auto">
                Search for a patient on the left and select their record to inspect authorized demographic details and
                appointment history.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
