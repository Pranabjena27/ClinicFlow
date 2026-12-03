import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  searchPatients,
  getPatientProfile,
  registerPatient,
  updatePatientProfile,
  checkDuplicates,
  getPatientCorrections,
  getPatientAppointments,
  getPatientConsultations,
  PatientDetail,
  PatientCreatePayload,
  PatientUpdatePayload,
  DuplicateCheckResponse,
} from '../services/patientApi';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { SupportedLanguage } from '../localization';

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

interface PatientManagementProps {
  currentLanguage: SupportedLanguage;
}

const UI_TEXT = {
  en: {
    title: 'Patient Master Index (MPI) & Registration',
    subtitle: 'Universal patient demographic registry, duplicate prevention, and auditable record corrections.',
    register_btn: '+ Register New Patient',
    search_placeholder: 'Search by UHID (e.g. CF-202611-...), Name, Phone, or Email...',
    all_status: 'All Statuses',
    total_patients: 'Total Patients',
    active_records: 'Active Profiles',
    family_sharing: 'Family Phone Groups',
    duplicate_alert: 'Potential Duplicate or Family Match Detected',
    duplicate_desc: 'Staff must verify identity before using an existing record. Do not merge records automatically.',
    view_profile: 'Profile & History',
    edit_record: 'Edit / Correct',
    name_label: 'Full Legal Name',
    gender_label: 'Gender',
    dob_label: 'Date of Birth',
    age_label: 'Age (Years)',
    phone_label: 'Phone Number',
    email_label: 'Email Address',
    address_label: 'Address',
    blood_label: 'Blood Group',
    allergies_label: 'Known Medical Allergies',
    emergency_name: 'Emergency Contact Name',
    emergency_phone: 'Emergency Contact Phone',
    consent_label: 'Patient has granted digital consent for general medical treatment',
    save_changes: 'Save Record Correction',
    reason_label: 'Correction / Update Reason (Mandatory)',
    receptionist_block: 'Access to clinical consultation notes is strictly restricted to licensed Doctors and Medical Directors (Rule 2.3).',
  },
  hi: {
    title: 'रोगी मास्टर इंडेक्स (MPI) एवं पंजीकरण',
    subtitle: 'सार्वभौमिक रोगी जनसांख्यिकी रजिस्ट्री, डुप्लिकेट रोकथाम एवं ऑडिट योग्य रिकॉर्ड सुधार।',
    register_btn: '+ नया रोगी पंजीकृत करें',
    search_placeholder: 'UHID, नाम, मोबाइल नंबर या ईमेल से खोजें...',
    all_status: 'सभी स्थितियां',
    total_patients: 'कुल पंजीकृत रोगी',
    active_records: 'सक्रिय प्रोफ़ाइल',
    family_sharing: 'पारिवारिक फोन समूह',
    duplicate_alert: 'संभावित डुप्लिकेट या परिवार का सदस्य मिला',
    duplicate_desc: 'कर्मचारी मौजूदा रिकॉर्ड का उपयोग करने से पहले पहचान सत्यापित करें। स्वचालित रूप से विलय न करें।',
    view_profile: 'प्रोफ़ाइल एवं इतिहास',
    edit_record: 'संशोधन करें',
    name_label: 'पूरा कानूनी नाम',
    gender_label: 'लिंग',
    dob_label: 'जन्म तिथि',
    age_label: 'उम्र (वर्ष)',
    phone_label: 'मोबाइल नंबर',
    email_label: 'ईमेल पता',
    address_label: 'पता',
    blood_label: 'रक्त समूह',
    allergies_label: 'ज्ञात एलर्जी',
    emergency_name: 'आपातकालीन संपर्क नाम',
    emergency_phone: 'आपातकालीन संपर्क फोन',
    consent_label: 'रोगी ने सामान्य चिकित्सा उपचार के लिए सहमति प्रदान की है',
    save_changes: 'रिकॉर्ड सुधार सहेजें',
    reason_label: 'सुधार का कारण (अनिवार्य)',
    receptionist_block: 'नैदानिक परामर्श नोट्स तक पहुंच केवल अधिकृत डॉक्टरों के लिए आरक्षित है (नियम 2.3)।',
  },
  or: {
    title: 'ରୋଗୀ ମାଷ୍ଟର ଇଣ୍ଡେକ୍ସ (MPI) ଏବଂ ପଞ୍ଜୀକରଣ',
    subtitle: 'ସାର୍ବଜନୀନ ରୋଗୀ ବିବରଣୀ ରେଜିଷ୍ଟ୍ରି, ଡୁପ୍ଲିକେଟ୍ ପ୍ରତିରୋଧ ଏବଂ ଅଡିଟ୍ ସଂଶୋଧନ।',
    register_btn: '+ ନୂଆ ରୋଗୀ ପଞ୍ଜୀକରଣ କରନ୍ତୁ',
    search_placeholder: 'UHID, ନାମ, ଫୋନ୍ ନମ୍ବର କିମ୍ବା ଇମେଲ୍ ଦ୍ୱାରା ଖୋଜନ୍ତୁ...',
    all_status: 'ସମସ୍ତ ସ୍ଥିତି',
    total_patients: 'ସମୁଦାୟ ପଞ୍ଜୀକୃତ ରୋଗୀ',
    active_records: 'ସକ୍ରିୟ ପ୍ରୋଫାଇଲ୍',
    family_sharing: 'ପାରିବାରିକ ଫୋନ୍ ସମୂହ',
    duplicate_alert: 'ସମ୍ଭାବ୍ୟ ଡୁପ୍ଲିକେଟ୍ ବା ପରିବାର ସଦସ୍ୟ ମିଳିଲା',
    duplicate_desc: 'ପୂର୍ବ ରେକର୍ଡ ବ୍ୟବହାର କରିବା ପୂର୍ବରୁ କର୍ମଚାରୀ ପରିଚୟ ଯାଞ୍ଚ କରିବା ବାଧ୍ୟତାମୂଳକ। ସ୍ୱତଃ ମିଶ୍ରଣ କରନ୍ତୁ ନାହିଁ।',
    view_profile: 'ପ୍ରୋଫାଇଲ୍ ଏବଂ ଇତିହାସ',
    edit_record: 'ସଂଶୋଧନ କରନ୍ତୁ',
    name_label: 'ପୂରା ଆଇନଗତ ନାମ',
    gender_label: 'ଲିଙ୍ଗ',
    dob_label: 'ଜନ୍ମ ତାରିଖ',
    age_label: 'ବୟସ (ବର୍ଷ)',
    phone_label: 'ଫୋନ୍ ନମ୍ବର',
    email_label: 'ଇମେଲ୍ ଠିକଣା',
    address_label: 'ଠିକଣା',
    blood_label: 'ରକ୍ତ ବର୍ଗ',
    allergies_label: 'ପୂର୍ବରୁ ଥିବା ଆଲର୍ଜି',
    emergency_name: 'ଜରୁରୀକାଳୀନ ଯୋଗାଯୋଗ ନାମ',
    emergency_phone: 'ଜରୁରୀକାଳୀନ ଯୋଗାଯୋଗ ଫୋନ୍',
    consent_label: 'ରୋଗୀ ସାଧାରଣ ଚିକିତ୍ସା ପାଇଁ ଡିଜିଟାଲ୍ ସମ୍ମତି ପ୍ରଦାନ କରିଛନ୍ତି',
    save_changes: 'ସଂଶୋଧନ ସଂରକ୍ଷଣ କରନ୍ତୁ',
    reason_label: 'ସଂଶୋଧନର କାରଣ (ବାଧ୍ୟତାମୂଳକ)',
    receptionist_block: 'ଡାକ୍ତରୀ ପରାମର୍ଶ ନୋଟ୍ ଦେଖିବା କେବଳ ଲାଇସେନ୍ସପ୍ରାପ୍ତ ଡାକ୍ତରମାନଙ୍କ ପାଇଁ ସୀମିତ (ନିୟମ ୨.୩)।',
  },
};

export const PatientManagement: React.FC<PatientManagementProps> = ({ currentLanguage }) => {
  const queryClient = useQueryClient();
  const lang = currentLanguage in UI_TEXT ? currentLanguage : 'en';
  const txt = UI_TEXT[lang];

  // Search & Filter state
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  // Modals state
  const [isRegisterOpen, setIsRegisterOpen] = useState(false);
  const [selectedPatientId, setSelectedPatientId] = useState<string | null>(null);
  const [editingPatient, setEditingPatient] = useState<PatientDetail | null>(null);
  const [activeTab, setActiveTab] = useState<'profile' | 'corrections' | 'appointments' | 'consultations'>('profile');

  // Registration Form State
  const [newPatient, setNewPatient] = useState<PatientCreatePayload>({
    full_name: '',
    gender: 'MALE',
    date_of_birth: '',
    age_years: undefined,
    phone: '',
    email: '',
    address: '',
    emergency_contact_name: '',
    emergency_contact_phone: '',
    blood_group: '',
    known_allergies: '',
    consent_granted: true,
  });

  // Duplicate check results
  const [duplicateCheck, setDuplicateCheck] = useState<DuplicateCheckResponse | null>(null);
  const [isCheckingDuplicates, setIsCheckingDuplicates] = useState(false);

  // Edit / Correction Form State
  const [correctionReason, setCorrectionReason] = useState('');
  const [editFormData, setEditFormData] = useState<{
    phone?: string;
    email?: string;
    address?: string;
    emergency_contact_name?: string;
    emergency_contact_phone?: string;
    blood_group?: string;
    known_allergies?: string;
    status?: 'ACTIVE' | 'INACTIVE' | 'SUSPENDED';
  }>({});

  // Toast feedback state
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Queries
  const { data: patients = [], isLoading: isLoadingPatients } = useQuery({
    queryKey: ['patients', searchQuery, statusFilter],
    queryFn: () =>
      searchPatients({
        query: searchQuery || undefined,
        status: statusFilter || undefined,
      }),
  });

  const { data: patientDetail } = useQuery({
    queryKey: ['patient-detail', selectedPatientId],
    queryFn: () => (selectedPatientId ? getPatientProfile(selectedPatientId) : Promise.reject()),
    enabled: !!selectedPatientId,
  });

  const { data: corrections = [] } = useQuery({
    queryKey: ['patient-corrections', selectedPatientId],
    queryFn: () => (selectedPatientId ? getPatientCorrections(selectedPatientId) : Promise.reject()),
    enabled: !!selectedPatientId && activeTab === 'corrections',
  });

  const { data: appointments = [] } = useQuery({
    queryKey: ['patient-appointments', selectedPatientId],
    queryFn: () => (selectedPatientId ? getPatientAppointments(selectedPatientId) : Promise.reject()),
    enabled: !!selectedPatientId && activeTab === 'appointments',
  });

  const { data: consultations = [], error: consultError } = useQuery({
    queryKey: ['patient-consultations', selectedPatientId],
    queryFn: () => (selectedPatientId ? getPatientConsultations(selectedPatientId) : Promise.reject()),
    enabled: !!selectedPatientId && activeTab === 'consultations',
    retry: false,
  });

  // Mutations
  const registerMutation = useMutation({
    mutationFn: registerPatient,
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['patients'] });
      setIsRegisterOpen(false);
      setDuplicateCheck(null);
      setActionSuccess(`Patient successfully registered with UHID ${data.uhid}`);
      setTimeout(() => setActionSuccess(null), 4000);
    },
    onError: (err: unknown) => {
      const apiErr = err as ApiError;
      setActionError(apiErr.response?.data?.error?.message || apiErr.response?.data?.detail || 'Registration failed');
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: PatientUpdatePayload }) => updatePatientProfile(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['patients'] });
      if (selectedPatientId) {
        queryClient.invalidateQueries({ queryKey: ['patient-detail', selectedPatientId] });
        queryClient.invalidateQueries({ queryKey: ['patient-corrections', selectedPatientId] });
      }
      setEditingPatient(null);
      setActionSuccess('Patient profile updated and correction logged to audit history.');
      setTimeout(() => setActionSuccess(null), 4000);
    },
    onError: (err: unknown) => {
      const apiErr = err as ApiError;
      setActionError(apiErr.response?.data?.error?.message || 'Update failed');
    },
  });

  // Duplicate Check Trigger
  const triggerDuplicateCheck = async () => {
    if (!newPatient.phone.trim() || !newPatient.full_name.trim()) return;
    setIsCheckingDuplicates(true);
    try {
      const res = await checkDuplicates({
        phone: newPatient.phone.trim(),
        full_name: newPatient.full_name.trim(),
        date_of_birth: newPatient.date_of_birth || null,
      });
      setDuplicateCheck(res);
    } catch {
      // Ignored non-fatal check
    } finally {
      setIsCheckingDuplicates(false);
    }
  };

  // Stats
  const totalCount = patients.length;
  const activeCount = patients.filter((p) => p.status === 'ACTIVE').length;
  const uniquePhones = new Set(patients.map((p) => p.phone)).size;
  const familySharingCount = totalCount - uniquePhones;

  return (
    <div className="space-y-6">
      {/* Toast Feedback */}
      {actionSuccess && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-3 rounded-xl flex items-center justify-between text-xs sm:text-sm shadow-sm animate-fade-in">
          <div className="flex items-center gap-2">
            <span className="text-emerald-500 font-bold">✓</span>
            <span>{actionSuccess}</span>
          </div>
          <button onClick={() => setActionSuccess(null)} className="text-emerald-600 hover:text-emerald-900 font-bold">
            ✕
          </button>
        </div>
      )}

      {actionError && (
        <div className="bg-rose-50 border border-rose-200 text-rose-800 px-4 py-3 rounded-xl flex items-center justify-between text-xs sm:text-sm shadow-sm animate-fade-in">
          <div className="flex items-center gap-2">
            <span className="text-rose-500 font-bold">⚠</span>
            <span>{actionError}</span>
          </div>
          <button onClick={() => setActionError(null)} className="text-rose-600 hover:text-rose-900 font-bold">
            ✕
          </button>
        </div>
      )}

      {/* Header and Action */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl sm:text-2xl font-black text-slate-900">{txt.title}</h2>
          <p className="text-xs sm:text-sm text-slate-500">{txt.subtitle}</p>
        </div>
        <Button
          variant="primary"
          onClick={() => {
            setNewPatient({
              full_name: '',
              gender: 'MALE',
              date_of_birth: '',
              phone: '',
              email: '',
              address: '',
              emergency_contact_name: '',
              emergency_contact_phone: '',
              blood_group: '',
              known_allergies: '',
              consent_granted: true,
            });
            setDuplicateCheck(null);
            setIsRegisterOpen(true);
          }}
          className="text-xs flex items-center gap-2"
        >
          <span>{txt.register_btn}</span>
        </Button>
      </div>

      {/* Statistics Banner */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card title={txt.total_patients} subtitle="Master Index" className="bg-white">
          <div className="text-3xl font-black text-blue-600">{totalCount}</div>
        </Card>
        <Card title={txt.active_records} subtitle="Eligible for Care" className="bg-white">
          <div className="text-3xl font-black text-emerald-600">{activeCount}</div>
        </Card>
        <Card title={txt.family_sharing} subtitle="Shared Phone Numbers" className="bg-white">
          <div className="text-3xl font-black text-indigo-600">{familySharingCount > 0 ? familySharingCount : 0}</div>
        </Card>
        <Card title="Today's Walk-in Inflow" subtitle="Registration Desk" className="bg-white">
          <div className="text-3xl font-black text-teal-600">Active</div>
        </Card>
      </div>

      {/* Search & Filter Toolbar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div className="flex-1 min-w-[260px]">
          <input
            type="text"
            placeholder={txt.search_placeholder}
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full text-xs sm:text-sm px-4 py-2.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
        <div className="flex items-center gap-3">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="text-xs sm:text-sm px-3 py-2 rounded-lg border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">{txt.all_status}</option>
            <option value="ACTIVE">ACTIVE</option>
            <option value="INACTIVE">INACTIVE</option>
            <option value="SUSPENDED">SUSPENDED</option>
          </select>
        </div>
      </div>

      {/* Patients Table */}
      <div className="bg-white rounded-xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs sm:text-sm">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold uppercase text-[11px] tracking-wider">
              <tr>
                <th className="py-3 px-4">UHID</th>
                <th className="py-3 px-4">Patient Name & Demographics</th>
                <th className="py-3 px-4">Contact Phone</th>
                <th className="py-3 px-4">Address</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {patients.map((p) => (
                <tr key={p.id} className="hover:bg-slate-50/70 transition-colors">
                  <td className="py-3 px-4 font-mono font-bold text-blue-700">
                    <span className="bg-blue-50 border border-blue-200 px-2 py-0.5 rounded-md">{p.uhid}</span>
                  </td>
                  <td className="py-3 px-4">
                    <div className="font-bold text-slate-900">{p.full_name}</div>
                    <div className="text-xs text-slate-500">
                      {p.gender} • {p.age_years ? `${p.age_years} yrs` : p.date_of_birth || 'N/A'}
                    </div>
                  </td>
                  <td className="py-3 px-4 font-mono text-slate-700 font-medium">{p.phone}</td>
                  <td className="py-3 px-4 text-xs text-slate-600 max-w-[200px] truncate">{p.address || '—'}</td>
                  <td className="py-3 px-4">
                    <span
                      className={`text-[11px] font-bold px-2 py-0.5 rounded-full border ${
                        p.status === 'ACTIVE'
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                          : 'bg-slate-100 text-slate-600 border-slate-200'
                      }`}
                    >
                      {p.status}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-right">
                    <div className="flex items-center justify-end gap-2">
                      <Button
                        variant="outline"
                        onClick={() => {
                          setSelectedPatientId(p.id);
                          setActiveTab('profile');
                        }}
                        className="text-xs px-2.5 py-1.5"
                      >
                        {txt.view_profile}
                      </Button>
                      <Button
                        variant="secondary"
                        onClick={async () => {
                          const detail = await getPatientProfile(p.id);
                          setEditingPatient(detail);
                          setEditFormData({
                            phone: detail.phone,
                            email: detail.email || '',
                            address: detail.address || '',
                            emergency_contact_name: detail.emergency_contact_name || '',
                            emergency_contact_phone: detail.emergency_contact_phone || '',
                            blood_group: detail.blood_group || '',
                            known_allergies: detail.known_allergies || '',
                            status: detail.status,
                          });
                          setCorrectionReason('');
                        }}
                        className="text-xs px-2.5 py-1.5"
                      >
                        {txt.edit_record}
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
              {patients.length === 0 && !isLoadingPatients && (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-400">
                    No patients match your search. Click "+ Register New Patient" to enroll.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* --------------------------------------------------------------------- */}
      {/* 1. Register Patient Modal with Duplicate Detection */}
      {/* --------------------------------------------------------------------- */}
      {isRegisterOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-white rounded-2xl max-w-2xl w-full shadow-2xl border border-slate-200 overflow-hidden my-8 animate-fade-in">
            <div className="bg-blue-600 text-white p-6 flex items-center justify-between">
              <div>
                <h3 className="text-xl font-bold">{txt.register_btn}</h3>
                <p className="text-xs text-blue-100">Universal Master Patient Index intake with auto-assigned UHID.</p>
              </div>
              <button
                onClick={() => setIsRegisterOpen(false)}
                className="text-blue-200 hover:text-white text-xl font-bold"
              >
                ✕
              </button>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                registerMutation.mutate(newPatient);
              }}
              className="p-6 space-y-4 max-h-[75vh] overflow-y-auto"
            >
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.name_label} *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Ramesh Chandra Das"
                    value={newPatient.full_name}
                    onChange={(e) => setNewPatient({ ...newPatient, full_name: e.target.value })}
                    onBlur={triggerDuplicateCheck}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.gender_label} *</label>
                  <select
                    value={newPatient.gender}
                    onChange={(e) => setNewPatient({ ...newPatient, gender: e.target.value })}
                    className="w-full text-xs p-2.5 rounded-lg border bg-white mt-1"
                  >
                    <option value="MALE">Male</option>
                    <option value="FEMALE">Female</option>
                    <option value="OTHER">Other</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.dob_label}</label>
                  <input
                    type="date"
                    value={newPatient.date_of_birth || ''}
                    onChange={(e) => {
                      const dobVal = e.target.value;
                      let calculatedAge = undefined;
                      if (dobVal) {
                        const birthYear = new Date(dobVal).getFullYear();
                        calculatedAge = new Date().getFullYear() - birthYear;
                      }
                      setNewPatient({
                        ...newPatient,
                        date_of_birth: dobVal || undefined,
                        age_years: calculatedAge,
                      });
                    }}
                    onBlur={triggerDuplicateCheck}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.age_label}</label>
                  <input
                    type="number"
                    min="0"
                    max="130"
                    value={newPatient.age_years ?? ''}
                    onChange={(e) =>
                      setNewPatient({
                        ...newPatient,
                        age_years: e.target.value ? parseInt(e.target.value) : undefined,
                      })
                    }
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.phone_label} *</label>
                  <div className="flex gap-2 mt-1">
                    <input
                      type="tel"
                      required
                      placeholder="+919800000000"
                      value={newPatient.phone}
                      onChange={(e) => setNewPatient({ ...newPatient, phone: e.target.value })}
                      onBlur={triggerDuplicateCheck}
                      className="w-full text-xs p-2.5 rounded-lg border"
                    />
                    <Button
                      type="button"
                      variant="outline"
                      onClick={triggerDuplicateCheck}
                      isLoading={isCheckingDuplicates}
                      className="text-[11px] whitespace-nowrap px-2.5 py-1"
                    >
                      Check Match
                    </Button>
                  </div>
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.email_label}</label>
                  <input
                    type="email"
                    placeholder="patient@example.com"
                    value={newPatient.email || ''}
                    onChange={(e) => setNewPatient({ ...newPatient, email: e.target.value || undefined })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
              </div>

              {/* Duplicate Detection Alert Banner */}
              {duplicateCheck && duplicateCheck.is_duplicate_suspected && (
                <div className="bg-amber-50 border border-amber-300 p-4 rounded-xl space-y-2 animate-fade-in">
                  <div className="flex items-center gap-2 font-bold text-amber-900 text-xs">
                    <span>⚠</span>
                    <span>{txt.duplicate_alert} ({duplicateCheck.potential_duplicates.length} match)</span>
                  </div>
                  <p className="text-[11px] text-amber-800 leading-relaxed">{txt.duplicate_desc}</p>
                  <div className="divide-y divide-amber-200 border border-amber-200 rounded-lg bg-white overflow-hidden text-xs">
                    {duplicateCheck.potential_duplicates.map((dup) => (
                      <div key={dup.patient_id} className="p-2.5 flex items-center justify-between">
                        <div>
                          <span className="font-bold text-slate-900">{dup.full_name}</span>
                          <span className="text-blue-700 font-mono ml-2">({dup.uhid})</span>
                          <div className="text-[10px] text-amber-700 font-semibold mt-0.5">{dup.match_reason}</div>
                        </div>
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => {
                            setSelectedPatientId(dup.patient_id);
                            setIsRegisterOpen(false);
                          }}
                          className="text-[11px] px-2 py-1"
                        >
                          View Existing Record
                        </Button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <label className="text-xs font-semibold text-slate-700">{txt.address_label}</label>
                <textarea
                  rows={2}
                  placeholder="Plot / Street, Locality, City, State, Pincode"
                  value={newPatient.address || ''}
                  onChange={(e) => setNewPatient({ ...newPatient, address: e.target.value || undefined })}
                  className="w-full text-xs p-2.5 rounded-lg border mt-1"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.emergency_name}</label>
                  <input
                    type="text"
                    placeholder="Relative / Guardian Name"
                    value={newPatient.emergency_contact_name || ''}
                    onChange={(e) =>
                      setNewPatient({ ...newPatient, emergency_contact_name: e.target.value || undefined })
                    }
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.emergency_phone}</label>
                  <input
                    type="tel"
                    placeholder="+919800000000"
                    value={newPatient.emergency_contact_phone || ''}
                    onChange={(e) =>
                      setNewPatient({ ...newPatient, emergency_contact_phone: e.target.value || undefined })
                    }
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.blood_label}</label>
                  <select
                    value={newPatient.blood_group || ''}
                    onChange={(e) => setNewPatient({ ...newPatient, blood_group: e.target.value || undefined })}
                    className="w-full text-xs p-2.5 rounded-lg border bg-white mt-1"
                  >
                    <option value="">Unknown / Not Tested</option>
                    <option value="A+">A+</option>
                    <option value="A-">A-</option>
                    <option value="B+">B+</option>
                    <option value="B-">B-</option>
                    <option value="O+">O+</option>
                    <option value="O-">O-</option>
                    <option value="AB+">AB+</option>
                    <option value="AB-">AB-</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.allergies_label}</label>
                  <input
                    type="text"
                    placeholder="e.g. Penicillin, Sulfa, Peanuts"
                    value={newPatient.known_allergies || ''}
                    onChange={(e) => setNewPatient({ ...newPatient, known_allergies: e.target.value || undefined })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1 font-medium text-rose-700 bg-rose-50/30"
                  />
                </div>
              </div>

              <div className="pt-2">
                <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={newPatient.consent_granted}
                    onChange={(e) => setNewPatient({ ...newPatient, consent_granted: e.target.checked })}
                    className="rounded text-blue-600 w-4 h-4"
                  />
                  <span>{txt.consent_label}</span>
                </label>
              </div>

              <div className="p-4 bg-slate-50 border-t flex justify-end gap-3 mt-6">
                <Button variant="outline" type="button" onClick={() => setIsRegisterOpen(false)}>
                  Cancel
                </Button>
                <Button variant="primary" type="submit" isLoading={registerMutation.isPending}>
                  Complete Registration & Assign UHID
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* --------------------------------------------------------------------- */}
      {/* 2. Patient Profile & History Modal */}
      {/* --------------------------------------------------------------------- */}
      {selectedPatientId && patientDetail && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-white rounded-2xl max-w-3xl w-full shadow-2xl border border-slate-200 overflow-hidden my-8 animate-fade-in">
            {/* Header */}
            <div className="bg-slate-900 text-white p-6 flex items-start justify-between">
              <div>
                <span className="bg-blue-600 text-white text-[10px] font-mono font-bold px-2.5 py-0.5 rounded-full uppercase tracking-wider">
                  {patientDetail.uhid}
                </span>
                <h3 className="text-xl font-bold mt-1">{patientDetail.full_name}</h3>
                <p className="text-xs text-slate-300">
                  {patientDetail.gender} • {patientDetail.age_years ? `${patientDetail.age_years} yrs` : patientDetail.date_of_birth} • Phone: {patientDetail.phone}
                </p>
              </div>
              <button
                onClick={() => setSelectedPatientId(null)}
                className="text-slate-400 hover:text-white text-xl font-bold p-1"
              >
                ✕
              </button>
            </div>

            {/* Tabs */}
            <div className="flex border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
              <button
                onClick={() => setActiveTab('profile')}
                className={`py-3 px-4 border-b-2 transition-colors ${
                  activeTab === 'profile' ? 'border-blue-600 text-blue-600 bg-white font-bold' : 'border-transparent hover:text-slate-900'
                }`}
              >
                Demographics
              </button>
              <button
                onClick={() => setActiveTab('corrections')}
                className={`py-3 px-4 border-b-2 transition-colors ${
                  activeTab === 'corrections' ? 'border-blue-600 text-blue-600 bg-white font-bold' : 'border-transparent hover:text-slate-900'
                }`}
              >
                Correction History ({corrections.length})
              </button>
              <button
                onClick={() => setActiveTab('appointments')}
                className={`py-3 px-4 border-b-2 transition-colors ${
                  activeTab === 'appointments' ? 'border-blue-600 text-blue-600 bg-white font-bold' : 'border-transparent hover:text-slate-900'
                }`}
              >
                Appointments ({appointments.length})
              </button>
              <button
                onClick={() => setActiveTab('consultations')}
                className={`py-3 px-4 border-b-2 transition-colors ${
                  activeTab === 'consultations' ? 'border-blue-600 text-blue-600 bg-white font-bold' : 'border-transparent hover:text-slate-900'
                }`}
              >
                Clinical Consultations ({consultations.length})
              </button>
            </div>

            {/* Tab Body */}
            <div className="p-6 max-h-[60vh] overflow-y-auto space-y-6">
              {/* Tab 1: Profile */}
              {activeTab === 'profile' && (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-xs">
                    <div className="p-3 bg-slate-50 rounded-xl border">
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">Universal Health ID</span>
                      <span className="font-mono font-bold text-blue-700 text-sm">{patientDetail.uhid}</span>
                    </div>
                    <div className="p-3 bg-slate-50 rounded-xl border">
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">Blood Group</span>
                      <span className="font-bold text-slate-800 text-sm">{patientDetail.blood_group || 'Not recorded'}</span>
                    </div>
                    <div className="p-3 bg-slate-50 rounded-xl border">
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">Account Status</span>
                      <span className="font-bold text-emerald-600 text-sm">{patientDetail.status}</span>
                    </div>
                  </div>

                  {patientDetail.known_allergies && (
                    <div className="bg-rose-50 border border-rose-200 p-3 rounded-xl text-xs text-rose-800 space-y-1">
                      <span className="font-bold text-rose-900 flex items-center gap-1.5">
                        <span>⚠</span> Known Medical Allergies (Clinical Alert)
                      </span>
                      <div className="font-semibold">{patientDetail.known_allergies}</div>
                    </div>
                  )}

                  <div className="grid grid-cols-2 gap-4 text-xs">
                    <div>
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">Residential Address</span>
                      <span className="font-medium text-slate-700">{patientDetail.address || '—'}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">Emergency Contact</span>
                      <span className="font-medium text-slate-700">
                        {patientDetail.emergency_contact_name
                          ? `${patientDetail.emergency_contact_name} (${patientDetail.emergency_contact_phone || 'N/A'})`
                          : '—'}
                      </span>
                    </div>
                  </div>
                </div>
              )}

              {/* Tab 2: Record Correction History */}
              {activeTab === 'corrections' && (
                <div className="space-y-3">
                  <div className="divide-y border rounded-xl overflow-hidden bg-white text-xs">
                    {corrections.map((corr) => (
                      <div key={corr.id} className="p-3 space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-slate-900 capitalize">
                            Field Changed: <span className="text-blue-600 font-mono">{corr.field_name}</span>
                          </span>
                          <span className="text-[10px] text-slate-400 font-mono">
                            {new Date(corr.created_at).toLocaleString()}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-600 flex items-center gap-2">
                          <span className="line-through text-rose-500">{corr.old_value || 'None'}</span>
                          <span>➔</span>
                          <span className="font-bold text-emerald-600">{corr.new_value || 'None'}</span>
                        </div>
                        <div className="text-[11px] text-slate-500 italic">
                          Reason: {corr.reason || 'Demographic update'} • By Staff: {corr.changed_by_name}
                        </div>
                      </div>
                    ))}
                    {corrections.length === 0 && (
                      <div className="p-6 text-center text-slate-400 text-xs">
                        No record corrections have been made to this patient's profile.
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Tab 3: Appointments */}
              {activeTab === 'appointments' && (
                <div className="space-y-3">
                  <div className="divide-y border rounded-xl overflow-hidden bg-white text-xs">
                    {appointments.map((apt) => (
                      <div key={apt.id} className="p-3 flex items-center justify-between">
                        <div>
                          <div className="font-bold text-slate-900">{apt.doctor_name}</div>
                          <div className="text-[11px] text-slate-500">
                            {apt.specialty_name} • {apt.appointment_date} ({apt.slot_start_time.slice(0, 5)} - {apt.slot_end_time.slice(0, 5)})
                          </div>
                        </div>
                        <span className="bg-blue-50 text-blue-700 border border-blue-200 text-[10px] font-bold px-2 py-0.5 rounded-full uppercase">
                          {apt.status}
                        </span>
                      </div>
                    ))}
                    {appointments.length === 0 && (
                      <div className="p-6 text-center text-slate-400 text-xs">
                        No appointments found for this patient.
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Tab 4: Clinical Consultations */}
              {activeTab === 'consultations' && (
                <div className="space-y-3">
                  {consultError ? (
                    <div className="bg-rose-50 border border-rose-200 p-4 rounded-xl text-rose-800 text-xs space-y-1">
                      <span className="font-bold flex items-center gap-1.5">
                        <span>🔒</span> Special Rule 2.3 Role Isolation Active
                      </span>
                      <p className="leading-relaxed">{txt.receptionist_block}</p>
                    </div>
                  ) : (
                    <div className="divide-y border rounded-xl overflow-hidden bg-white text-xs">
                      {consultations.map((c) => (
                        <div key={c.id} className="p-3 space-y-1">
                          <div className="flex items-center justify-between">
                            <span className="font-bold text-slate-900">{c.doctor_name} ({c.specialty_name})</span>
                            <span className="text-[10px] text-slate-400 font-mono">
                              {new Date(c.consultation_date).toLocaleDateString()}
                            </span>
                          </div>
                          <div className="text-slate-700 font-medium">Complaint: {c.chief_complaint}</div>
                          {c.diagnosis_summary && (
                            <div className="text-[11px] text-emerald-700 font-semibold">Diagnosis: {c.diagnosis_summary}</div>
                          )}
                        </div>
                      ))}
                      {consultations.length === 0 && (
                        <div className="p-6 text-center text-slate-400 text-xs">
                          No finalized consultations recorded yet.
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Modal Footer */}
            <div className="p-4 bg-slate-50 border-t flex justify-end">
              <Button variant="outline" onClick={() => setSelectedPatientId(null)}>
                Close
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* --------------------------------------------------------------------- */}
      {/* 3. Edit / Correct Patient Record Modal */}
      {/* --------------------------------------------------------------------- */}
      {editingPatient && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-white rounded-2xl max-w-xl w-full shadow-2xl border border-slate-200 overflow-hidden my-8 animate-fade-in">
            <div className="bg-teal-700 text-white p-5 flex items-center justify-between">
              <div>
                <h3 className="text-lg font-bold">Edit Demographic Record</h3>
                <p className="text-xs text-teal-100">
                  Patient: {editingPatient.full_name} ({editingPatient.uhid})
                </p>
              </div>
              <button onClick={() => setEditingPatient(null)} className="text-teal-200 hover:text-white text-xl font-bold">
                ✕
              </button>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!correctionReason.trim()) {
                  setActionError('Correction reason is mandatory for clinical audit history.');
                  return;
                }
                updateMutation.mutate({
                  id: editingPatient.id,
                  payload: {
                    ...editFormData,
                    correction_reason: correctionReason.trim(),
                  },
                });
              }}
              className="p-5 space-y-4 max-h-[70vh] overflow-y-auto"
            >
              <div>
                <label className="text-xs font-semibold text-slate-700">{txt.phone_label}</label>
                <input
                  type="tel"
                  value={editFormData.phone || ''}
                  onChange={(e) => setEditFormData({ ...editFormData, phone: e.target.value })}
                  className="w-full text-xs p-2.5 rounded-lg border mt-1"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-700">{txt.address_label}</label>
                <textarea
                  rows={2}
                  value={editFormData.address || ''}
                  onChange={(e) => setEditFormData({ ...editFormData, address: e.target.value })}
                  className="w-full text-xs p-2.5 rounded-lg border mt-1"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.emergency_name}</label>
                  <input
                    type="text"
                    value={editFormData.emergency_contact_name || ''}
                    onChange={(e) => setEditFormData({ ...editFormData, emergency_contact_name: e.target.value })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.emergency_phone}</label>
                  <input
                    type="tel"
                    value={editFormData.emergency_contact_phone || ''}
                    onChange={(e) => setEditFormData({ ...editFormData, emergency_contact_phone: e.target.value })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-slate-700">{txt.blood_label}</label>
                  <select
                    value={editFormData.blood_group || ''}
                    onChange={(e) => setEditFormData({ ...editFormData, blood_group: e.target.value })}
                    className="w-full text-xs p-2.5 rounded-lg border bg-white mt-1"
                  >
                    <option value="">Unknown</option>
                    <option value="A+">A+</option>
                    <option value="A-">A-</option>
                    <option value="B+">B+</option>
                    <option value="B-">B-</option>
                    <option value="O+">O+</option>
                    <option value="O-">O-</option>
                    <option value="AB+">AB+</option>
                    <option value="AB-">AB-</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">Account Status</label>
                  <select
                    value={editFormData.status || 'ACTIVE'}
                    onChange={(e) => setEditFormData({ ...editFormData, status: e.target.value as 'ACTIVE' | 'INACTIVE' | 'SUSPENDED' })}
                    className="w-full text-xs p-2.5 rounded-lg border bg-white mt-1"
                  >
                    <option value="ACTIVE">ACTIVE</option>
                    <option value="INACTIVE">INACTIVE</option>
                    <option value="SUSPENDED">SUSPENDED</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-700">{txt.allergies_label}</label>
                <input
                  type="text"
                  value={editFormData.known_allergies || ''}
                  onChange={(e) => setEditFormData({ ...editFormData, known_allergies: e.target.value })}
                  className="w-full text-xs p-2.5 rounded-lg border mt-1 text-rose-700 bg-rose-50/30"
                />
              </div>

              {/* Mandatory Reason */}
              <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl space-y-1">
                <label className="text-xs font-bold text-amber-900">{txt.reason_label} *</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Patient moved residence / Contact number updated"
                  value={correctionReason}
                  onChange={(e) => setCorrectionReason(e.target.value)}
                  className="w-full text-xs p-2.5 rounded-lg border border-amber-300 bg-white focus:ring-amber-500"
                />
              </div>

              <div className="pt-3 border-t flex justify-end gap-3">
                <Button variant="outline" type="button" onClick={() => setEditingPatient(null)}>
                  Cancel
                </Button>
                <Button variant="primary" type="submit" isLoading={updateMutation.isPending}>
                  {txt.save_changes}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

