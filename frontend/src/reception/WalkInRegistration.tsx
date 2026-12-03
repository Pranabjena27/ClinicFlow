import React, { useState, useEffect } from 'react';
import {
  Search,
  UserPlus,
  CheckCircle,
  Flame,
  Printer,
  Clock,
  AlertCircle,
  ArrowRight,
} from 'lucide-react';
import {
  searchPatients,
  getPatientProfile,
  registerPatient,
  PatientSummary,
  PatientDetail,
  PatientCreatePayload,
} from '../services/patientApi';
import { fetchDoctors, fetchSpecialties, DoctorSummary, Specialty } from '../services/doctorApi';
import { issueWalkInToken, QueueTokenResponse } from '../services/queueApi';

interface WalkInRegistrationProps {
  initialPatientId?: string;
  onNavigateToTodayList?: () => void;
}

export const WalkInRegistration: React.FC<WalkInRegistrationProps> = ({
  initialPatientId,
  onNavigateToTodayList,
}) => {
  // Wizard Step: 1 = Search, 2 = Verify, 3 = New Patient, 4 = Specialty & Doctor, 5 = Review & Issue, 6 = Token Confirmation
  const [currentStep, setCurrentStep] = useState<number>(1);

  // Patient Selection / Registration State
  const [patientSearchQuery, setPatientSearchQuery] = useState<string>('');
  const [searchResults, setSearchResults] = useState<PatientSummary[]>([]);
  const [searchLoading, setSearchLoading] = useState<boolean>(false);
  const [selectedPatient, setSelectedPatient] = useState<PatientDetail | PatientSummary | null>(null);
  const [isIdentityVerified, setIsIdentityVerified] = useState<boolean>(false);

  // New Patient Form
  const [newPatientData, setNewPatientData] = useState<PatientCreatePayload>({
    full_name: '',
    gender: 'MALE',
    phone: '',
    age_years: 30,
    email: '',
    address: '',
    emergency_contact_name: '',
    emergency_contact_phone: '',
    blood_group: 'B+',
    known_allergies: 'None',
    consent_granted: true,
  });

  // Doctor & Specialty Selection
  const [specialties, setSpecialties] = useState<Specialty[]>([]);
  const [selectedSpecialtyId, setSelectedSpecialtyId] = useState<string>('');
  const [doctors, setDoctors] = useState<DoctorSummary[]>([]);
  const [selectedDoctor, setSelectedDoctor] = useState<DoctorSummary | null>(null);

  // Walk-in parameters
  const [visitReason, setVisitReason] = useState<string>('Walk-in Consultation');
  const [isPriority, setIsPriority] = useState<boolean>(false);
  const [priorityReason, setPriorityReason] = useState<string>('');

  // Execution & Confirmation
  const [loading, setLoading] = useState<boolean>(false);
  const [issuedToken, setIssuedToken] = useState<QueueTokenResponse | null>(null);
  const [toastMessage, setToastMessage] = useState<{ text: string; isError?: boolean } | null>(null);

  const showToast = (text: string, isError = false) => {
    setToastMessage({ text, isError });
    setTimeout(() => setToastMessage(null), 4000);
  };

  // 1. Load specialties and doctors
  useEffect(() => {
    async function loadDirectory() {
      try {
        const [specs, docs] = await Promise.all([
          fetchSpecialties(false),
          fetchDoctors({ is_available_only: false }),
        ]);
        setSpecialties(specs);
        setDoctors(docs);
        if (specs.length > 0) {
          setSelectedSpecialtyId(specs[0].id);
        }
      } catch (err) {
        console.warn('Failed to load clinic directory:', err);
      }
    }
    loadDirectory();
  }, []);

  // Pre-load patient if initialPatientId is passed from Patient Search
  useEffect(() => {
    if (initialPatientId) {
      getPatientProfile(initialPatientId)
        .then((profile) => {
          setSelectedPatient(profile);
          setIsIdentityVerified(true);
          setCurrentStep(4);
        })
        .catch((err) => console.warn('Could not load initial patient:', err));
    }
  }, [initialPatientId]);

  // 2. Perform Patient Search (Step 1)
  const handleSearchPatients = async () => {
    if (!patientSearchQuery.trim()) {
      showToast('Enter patient phone, UHID, or name to search.', true);
      return;
    }
    setSearchLoading(true);
    try {
      const results = await searchPatients({ query: patientSearchQuery.trim() });
      setSearchResults(results);
      if (results.length === 0) {
        showToast('No matching patient records found. You can register a new patient below.', false);
      }
    } catch (err: any) {
      showToast(err?.response?.data?.message || 'Search failed', true);
    } finally {
      setSearchLoading(false);
    }
  };

  // 3. Select Patient for Identity Verification (Step 2)
  const handleSelectPatientForVerification = (patient: PatientSummary) => {
    setSelectedPatient(patient);
    setIsIdentityVerified(false);
    setCurrentStep(2);
  };

  // 4. Register New Patient (Step 3)
  const handleCreateNewPatient = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newPatientData.full_name.trim() || !newPatientData.phone.trim()) {
      showToast('Patient full name and phone number are required.', true);
      return;
    }
    setLoading(true);
    try {
      const sanitizedPayload: PatientCreatePayload = {
        ...newPatientData,
        full_name: newPatientData.full_name.trim(),
        phone: newPatientData.phone.trim(),
        email: newPatientData.email?.trim() || undefined,
        address: newPatientData.address?.trim() || undefined,
        emergency_contact_name: newPatientData.emergency_contact_name?.trim() || undefined,
        emergency_contact_phone: newPatientData.emergency_contact_phone?.trim() || undefined,
        known_allergies: newPatientData.known_allergies?.trim() || undefined,
      };
      const created = await registerPatient(sanitizedPayload);
      setSelectedPatient(created);
      setIsIdentityVerified(true);
      showToast(`Registered new patient! Assigned UHID: ${created.uhid}`);
      setCurrentStep(4); // Advance to specialty selection
    } catch (err: unknown) {
      const apiErr = err as {
        response?: { data?: { message?: string; detail?: string | Array<{ msg?: string }> } };
      };
      const detail = apiErr?.response?.data?.detail;
      const errMsg = Array.isArray(detail)
        ? detail.map((d) => d?.msg).filter(Boolean).join('; ')
        : detail;
      showToast(apiErr?.response?.data?.message || errMsg || 'Patient registration failed.', true);
    } finally {
      setLoading(false);
    }
  };

  // 5. Confirm Walk-In & Allocate Token (Steps 6, 7, 8)
  const handleIssueWalkInToken = async () => {
    if (!selectedPatient) {
      showToast('Please select or register a patient first.', true);
      setCurrentStep(1);
      return;
    }
    if (!selectedDoctor) {
      showToast('Please select an available consulting doctor.', true);
      setCurrentStep(4);
      return;
    }
    if (isPriority && !priorityReason.trim()) {
      showToast('Emergency or senior citizen priority requires a documented clinical justification.', true);
      return;
    }

    setLoading(true);
    try {
      const token = await issueWalkInToken({
        patient_id: selectedPatient.id,
        doctor_id: selectedDoctor.id,
        visit_reason: visitReason.trim() || 'Walk-in consultation',
        is_priority: isPriority,
        priority_reason: isPriority ? priorityReason.trim() : null,
      });

      setIssuedToken(token);
      showToast(`Allocated Token ${token.display_token} for ${selectedPatient.full_name}! Checked in.`);
      setCurrentStep(6); // Step 9 in prompt: Display Token Confirmation
    } catch (err: any) {
      showToast(err?.response?.data?.detail || err?.response?.data?.message || 'Token generation failed.', true);
    } finally {
      setLoading(false);
    }
  };

  // Reset wizard
  const handleReset = () => {
    setSelectedPatient(null);
    setSelectedDoctor(null);
    setIssuedToken(null);
    setIsIdentityVerified(false);
    setPatientSearchQuery('');
    setSearchResults([]);
    setVisitReason('Walk-in Consultation');
    setIsPriority(false);
    setPriorityReason('');
    setCurrentStep(1);
  };

  const filteredDoctors = selectedSpecialtyId
    ? doctors.filter(
        (d) =>
          d.primary_specialty?.specialty_id === selectedSpecialtyId ||
          d.specialties.some((s) => s.specialty_id === selectedSpecialtyId)
      )
    : doctors;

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

      {/* Stepper Progress Bar */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200/80 shadow-sm">
        <div className="flex items-center justify-between max-w-3xl mx-auto text-xs font-bold">
          <div
            className={`flex items-center space-x-2 ${
              currentStep === 1 || currentStep === 2 || currentStep === 3
                ? 'text-blue-600'
                : 'text-emerald-600'
            }`}
          >
            <span className="w-6 h-6 rounded-full flex items-center justify-center border font-mono">
              {currentStep > 3 ? '✓' : '1'}
            </span>
            <span>Patient ID & Verification</span>
          </div>

          <div className="flex-1 h-0.5 mx-3 bg-slate-200" />

          <div
            className={`flex items-center space-x-2 ${
              currentStep === 4 ? 'text-blue-600' : currentStep > 4 ? 'text-emerald-600' : 'text-slate-400'
            }`}
          >
            <span className="w-6 h-6 rounded-full flex items-center justify-center border font-mono">
              {currentStep > 4 ? '✓' : '2'}
            </span>
            <span>Specialist & Cabin</span>
          </div>

          <div className="flex-1 h-0.5 mx-3 bg-slate-200" />

          <div
            className={`flex items-center space-x-2 ${
              currentStep === 5 ? 'text-blue-600' : currentStep === 6 ? 'text-emerald-600' : 'text-slate-400'
            }`}
          >
            <span className="w-6 h-6 rounded-full flex items-center justify-center border font-mono">
              {currentStep === 6 ? '✓' : '3'}
            </span>
            <span>Token Confirmation</span>
          </div>
        </div>
      </div>

      {/* STEP 1: Search Existing Patient */}
      {currentStep === 1 && (
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-4">
            <div>
              <h2 className="text-lg font-bold text-slate-900">Step 1: Search Existing Patient</h2>
              <p className="text-xs text-slate-500">
                Check whether the walk-in patient is already registered in the ClinicFlow Master Patient Index (MPI).
              </p>
            </div>
            <button
              onClick={() => setCurrentStep(3)}
              className="py-2 px-4 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-xs flex items-center space-x-1.5 transition-colors"
            >
              <UserPlus className="w-4 h-4 text-slate-600" />
              <span>+ Register New Patient</span>
            </button>
          </div>

          {/* Search Box */}
          <div className="flex gap-2">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3.5" />
              <input
                type="text"
                value={patientSearchQuery}
                onChange={(e) => setPatientSearchQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleSearchPatients()}
                placeholder="Enter Patient Phone (e.g. +91...), UHID (CF-202611-...), or Full Name..."
                className="w-full pl-9 pr-3 py-2.5 text-sm bg-slate-50 border border-slate-200 rounded-xl text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white"
              />
            </div>
            <button
              onClick={handleSearchPatients}
              disabled={searchLoading}
              className="px-6 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs sm:text-sm transition-colors shadow-sm disabled:opacity-50"
            >
              {searchLoading ? 'Searching...' : 'Search Patient'}
            </button>
          </div>

          {/* Search Results */}
          {searchResults.length > 0 && (
            <div className="space-y-3 pt-2">
              <div className="text-xs font-bold uppercase tracking-wider text-slate-500">
                Matched Patients ({searchResults.length}) — Click to Verify Identity:
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {searchResults.map((p) => (
                  <div
                    key={p.id}
                    onClick={() => handleSelectPatientForVerification(p)}
                    className="p-4 rounded-xl border border-slate-200 bg-slate-50 hover:bg-blue-50 hover:border-blue-300 transition-all cursor-pointer flex justify-between items-center group"
                  >
                    <div className="space-y-1">
                      <div className="font-bold text-slate-900 group-hover:text-blue-700 text-sm">
                        {p.full_name}
                      </div>
                      <div className="text-xs text-slate-500 flex items-center space-x-2">
                        <span className="font-mono text-blue-600 font-bold">{p.uhid}</span>
                        <span>•</span>
                        <span>{p.phone}</span>
                        <span>•</span>
                        <span>{p.gender}</span>
                      </div>
                      {p.address && <div className="text-[11px] text-slate-400">{p.address}</div>}
                    </div>
                    <span className="px-3 py-1 rounded-lg bg-white border border-slate-200 group-hover:bg-blue-600 group-hover:text-white text-xs font-bold transition-colors">
                      Select
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {searchResults.length === 0 && !searchLoading && (
            <div className="py-8 text-center text-slate-400 border border-dashed border-slate-200 rounded-xl space-y-2">
              <p className="text-xs">Search for returning patients above, or click below to register a first-time patient.</p>
              <button
                onClick={() => setCurrentStep(3)}
                className="text-xs font-bold text-blue-600 hover:text-blue-700"
              >
                Create New Patient Profile →
              </button>
            </div>
          )}
        </div>
      )}

      {/* STEP 2: Verify Patient Identity */}
      {currentStep === 2 && selectedPatient && (
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 space-y-6">
          <div className="border-b border-slate-100 pb-4">
            <h2 className="text-lg font-bold text-slate-900">Step 2: Verify Patient Identity</h2>
            <p className="text-xs text-slate-500">
              Cross-verify physical identity credentials before generating a clinical walk-in token.
            </p>
          </div>

          <div className="p-5 rounded-2xl bg-blue-50/60 border border-blue-200 space-y-4">
            <div className="flex items-center justify-between border-b border-blue-200/60 pb-3">
              <div>
                <span className="text-xs font-semibold text-blue-600 uppercase tracking-wider">Patient Identity Card</span>
                <h3 className="text-xl font-bold text-slate-900">{selectedPatient.full_name}</h3>
              </div>
              <span className="px-3 py-1 rounded-lg bg-blue-600 text-white font-mono font-bold text-xs">
                {selectedPatient.uhid}
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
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
                <span className="text-slate-400 block font-medium">Phone Number</span>
                <span className="font-bold text-slate-800">{selectedPatient.phone}</span>
              </div>
              <div>
                <span className="text-slate-400 block font-medium">Profile Status</span>
                <span className="font-bold text-emerald-700 uppercase">{selectedPatient.status || 'ACTIVE'}</span>
              </div>
            </div>

            {selectedPatient.address && (
              <div className="text-xs pt-2 border-t border-blue-200/60">
                <span className="text-slate-400 font-medium">Residential Address:</span>
                <span className="text-slate-800 font-semibold ml-2">{selectedPatient.address}</span>
              </div>
            )}
          </div>

          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 flex items-center space-x-3">
            <input
              type="checkbox"
              id="verifyIdentity"
              checked={isIdentityVerified}
              onChange={(e) => setIsIdentityVerified(e.target.checked)}
              className="w-4 h-4 rounded text-blue-600 focus:ring-blue-500 cursor-pointer"
            />
            <label htmlFor="verifyIdentity" className="text-xs font-bold text-slate-800 cursor-pointer select-none">
              I have verified the physical identity of this patient (Matches name, age, and phone number).
            </label>
          </div>

          <div className="flex items-center justify-between pt-2">
            <button
              onClick={() => {
                setSelectedPatient(null);
                setIsIdentityVerified(false);
                setCurrentStep(1);
              }}
              className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-xl"
            >
              ← Search Different Patient
            </button>

            <button
              onClick={() => setCurrentStep(4)}
              disabled={!isIdentityVerified}
              className="px-6 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs sm:text-sm flex items-center space-x-2 transition-all shadow-sm disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <span>Confirm Identity & Select Specialist</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* STEP 3: Register New Patient Form */}
      {currentStep === 3 && (
        <form onSubmit={handleCreateNewPatient} className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 space-y-6">
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <div>
              <h2 className="text-lg font-bold text-slate-900">Step 3: Register New Patient</h2>
              <p className="text-xs text-slate-500">
                Create a permanent Universal Health Identifier (UHID) in the Master Patient Index.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setCurrentStep(1)}
              className="text-xs font-semibold text-slate-500 hover:text-slate-800"
            >
              ← Back to Search
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs sm:text-sm">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">
                Full Legal Name <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={newPatientData.full_name}
                onChange={(e) => setNewPatientData({ ...newPatientData, full_name: e.target.value })}
                placeholder="e.g. Subhashree Mohapatra"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">
                Gender <span className="text-rose-500">*</span>
              </label>
              <select
                value={newPatientData.gender}
                onChange={(e) => setNewPatientData({ ...newPatientData, gender: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:bg-white focus:outline-none font-medium"
              >
                <option value="MALE">Male</option>
                <option value="FEMALE">Female</option>
                <option value="OTHER">Other</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">
                Age (Years) <span className="text-rose-500">*</span>
              </label>
              <input
                type="number"
                min="0"
                max="125"
                required
                value={newPatientData.age_years || ''}
                onChange={(e) => setNewPatientData({ ...newPatientData, age_years: parseInt(e.target.value) || 0 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:bg-white focus:outline-none font-medium"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">
                Primary Phone Number <span className="text-rose-500">*</span>
              </label>
              <input
                type="tel"
                required
                value={newPatientData.phone}
                onChange={(e) => setNewPatientData({ ...newPatientData, phone: e.target.value })}
                placeholder="+919876543210"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:bg-white focus:outline-none font-mono"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Email Address</label>
              <input
                type="email"
                value={newPatientData.email || ''}
                onChange={(e) => setNewPatientData({ ...newPatientData, email: e.target.value })}
                placeholder="patient@example.com"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Blood Group</label>
              <select
                value={newPatientData.blood_group || 'B+'}
                onChange={(e) => setNewPatientData({ ...newPatientData, blood_group: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:bg-white focus:outline-none font-medium"
              >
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

            <div className="sm:col-span-2">
              <label className="block text-xs font-bold text-slate-700 mb-1">Residential Address</label>
              <input
                type="text"
                value={newPatientData.address || ''}
                onChange={(e) => setNewPatientData({ ...newPatientData, address: e.target.value })}
                placeholder="e.g. Plot 104, Saheed Nagar, Bhubaneswar, Odisha"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Emergency Contact Phone</label>
              <input
                type="tel"
                value={newPatientData.emergency_contact_phone || ''}
                onChange={(e) => setNewPatientData({ ...newPatientData, emergency_contact_phone: e.target.value })}
                placeholder="+919437000000"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:bg-white focus:outline-none font-mono"
              />
            </div>
          </div>

          <div className="flex items-center justify-end space-x-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setCurrentStep(1)}
              className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-xl"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading}
              className="px-6 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs sm:text-sm flex items-center space-x-2 transition-all shadow-sm disabled:opacity-50"
            >
              <span>Create Patient Profile & Proceed</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </form>
      )}

      {/* STEP 4: Select Specialty & Available Doctor */}
      {currentStep === 4 && selectedPatient && (
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 space-y-6">
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <div>
              <h2 className="text-lg font-bold text-slate-900">Step 4 & 5: Select Specialty & Doctor</h2>
              <p className="text-xs text-slate-500">
                Patient: <span className="font-bold text-slate-800">{selectedPatient.full_name}</span> (
                <span className="font-mono text-blue-600">{selectedPatient.uhid}</span>)
              </p>
            </div>
            <button
              onClick={() => setCurrentStep(2)}
              className="text-xs font-semibold text-slate-500 hover:text-slate-800"
            >
              ← Back to Patient
            </button>
          </div>

          {/* Specialty Selector Pills */}
          <div>
            <label className="text-xs font-bold text-slate-700 uppercase tracking-wider block mb-2">
              Select Medical Specialty:
            </label>
            <div className="flex flex-wrap gap-2">
              {specialties.map((spec) => (
                <button
                  key={spec.id}
                  type="button"
                  onClick={() => {
                    setSelectedSpecialtyId(spec.id);
                    setSelectedDoctor(null);
                  }}
                  className={`px-3.5 py-2 rounded-xl text-xs font-bold transition-all ${
                    selectedSpecialtyId === spec.id
                      ? 'bg-blue-600 text-white shadow-sm'
                      : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                  }`}
                >
                  {spec.name}
                </button>
              ))}
            </div>
          </div>

          {/* Doctor Selection Grid */}
          <div className="space-y-3">
            <label className="text-xs font-bold text-slate-700 uppercase tracking-wider block">
              Available Doctors in this Specialty:
            </label>

            {filteredDoctors.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {filteredDoctors.map((doc) => {
                  const isSelected = selectedDoctor?.id === doc.id;
                  return (
                    <div
                      key={doc.id}
                      onClick={() => setSelectedDoctor(doc)}
                      className={`p-4 rounded-xl border transition-all cursor-pointer space-y-2 ${
                        isSelected
                          ? 'border-blue-500 bg-blue-50/70 shadow-sm'
                          : 'border-slate-200 bg-white hover:bg-slate-50'
                      }`}
                    >
                      <div className="flex items-start justify-between">
                        <div>
                          <h4 className="font-bold text-slate-900 text-sm">{doc.full_name}</h4>
                          <p className="text-xs text-slate-500">{doc.qualification}</p>
                        </div>
                        <span className="font-mono text-xs font-bold text-amber-700 bg-amber-50 px-2 py-0.5 rounded border border-amber-200">
                          Cabin {doc.room_number || '101'}
                        </span>
                      </div>

                      <div className="flex items-center justify-between text-xs text-slate-600 pt-2 border-t border-slate-100">
                        <span>Fee: ₹{doc.consultation_fee}</span>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                            doc.status === 'AVAILABLE'
                              ? 'bg-emerald-100 text-emerald-800'
                              : 'bg-amber-100 text-amber-800'
                          }`}
                        >
                          {doc.status}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="py-8 text-center text-slate-400 text-xs border border-dashed border-slate-200 rounded-xl">
                No doctors currently listed under this specialty.
              </div>
            )}
          </div>

          {/* Review Walk-In Parameters */}
          {selectedDoctor && (
            <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">Walk-In Intake Details</h4>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Chief Complaint / Reason for Visit:</label>
                <input
                  type="text"
                  value={visitReason}
                  onChange={(e) => setVisitReason(e.target.value)}
                  placeholder="e.g. Acute knee pain, High fever for 2 days"
                  className="w-full px-3 py-2 text-xs sm:text-sm bg-white border border-slate-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              {/* Priority Toggle */}
              <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200/80 space-y-2">
                <label className="flex items-center space-x-2.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={isPriority}
                    onChange={(e) => setIsPriority(e.target.checked)}
                    className="rounded text-amber-600 focus:ring-amber-500 w-4 h-4 cursor-pointer"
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
                    placeholder="Specify clinical justification (Mandatory)"
                    className="w-full px-3 py-1.5 text-xs border border-amber-300 rounded-lg focus:ring-2 focus:ring-amber-500 focus:outline-none bg-white"
                  />
                )}
              </div>
            </div>
          )}

          <div className="flex items-center justify-between pt-2">
            <button
              onClick={() => setCurrentStep(2)}
              className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-xl"
            >
              ← Back
            </button>

            <button
              onClick={handleIssueWalkInToken}
              disabled={loading || !selectedDoctor}
              className="px-6 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-bold text-xs sm:text-sm flex items-center space-x-2 transition-all shadow-sm disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <CheckCircle className="w-4 h-4" />
              <span>{loading ? 'Generating Token...' : 'Confirm Walk-In & Allocate Token'}</span>
            </button>
          </div>
        </div>
      )}

      {/* STEP 6 (Prompt Step 9): Display Token Confirmation Slip */}
      {currentStep === 6 && issuedToken && (
        <div className="max-w-md mx-auto space-y-6">
          {/* Printable Token Slip Card */}
          <div className="bg-white rounded-2xl border-2 border-slate-900 shadow-xl overflow-hidden print:m-0 print:border-none print:shadow-none">
            {/* Slip Header */}
            <div className="bg-slate-900 text-white p-5 text-center space-y-1">
              <h3 className="font-black text-lg tracking-tight">ClinicFlow Central Clinic</h3>
              <p className="text-xs text-slate-300">Token Allocation & Check-In Receipt</p>
              <p className="text-[10px] text-slate-400 font-mono">
                {new Date().toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} (IST)
              </p>
            </div>

            {/* Huge Token Hero */}
            <div className="p-6 text-center border-b border-dashed border-slate-300 bg-slate-50/60 space-y-1">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500">Your Queue Token</span>
              <div className="text-6xl font-black font-mono tracking-tight text-blue-600 py-1">
                {issuedToken.display_token}
              </div>
              <div className="text-xs font-bold text-slate-700">
                Queue Position #{issuedToken.token_number}
              </div>
              {issuedToken.is_priority && (
                <div className="inline-block mt-1">
                  <span className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-800 text-[11px] font-bold flex items-center space-x-1">
                    <Flame className="w-3.5 h-3.5" />
                    <span>EMERGENCY PRIORITY</span>
                  </span>
                </div>
              )}
            </div>

            {/* Slip Meta */}
            <div className="p-5 space-y-3 text-xs text-slate-700">
              <div className="flex justify-between border-b border-slate-100 pb-2">
                <span className="text-slate-500">Patient:</span>
                <span className="font-bold text-slate-900">{issuedToken.patient_name}</span>
              </div>
              <div className="flex justify-between border-b border-slate-100 pb-2">
                <span className="text-slate-500">UHID:</span>
                <span className="font-mono font-bold text-blue-600">{issuedToken.patient_uhid}</span>
              </div>
              <div className="flex justify-between border-b border-slate-100 pb-2">
                <span className="text-slate-500">Specialist:</span>
                <span className="font-semibold text-slate-900">{issuedToken.doctor_name}</span>
              </div>
              <div className="flex justify-between border-b border-slate-100 pb-2">
                <span className="text-slate-500">Cabin / Room:</span>
                <span className="font-mono font-bold text-amber-800">Cabin {issuedToken.room_number || '101'}</span>
              </div>
              <div className="flex justify-between border-b border-slate-100 pb-2">
                <span className="text-slate-500">Est. Wait Time:</span>
                <span className="font-bold text-slate-900 flex items-center space-x-1">
                  <Clock className="w-3.5 h-3.5 text-slate-400" />
                  <span>~{issuedToken.estimated_wait_minutes} mins</span>
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Status:</span>
                <span className="font-bold text-teal-700 flex items-center space-x-1">
                  <CheckCircle className="w-3.5 h-3.5 text-teal-600" />
                  <span>CHECKED-IN / WAITING</span>
                </span>
              </div>
            </div>

            {/* Slip Footer */}
            <div className="p-4 bg-slate-50 border-t border-slate-200 text-center text-[10px] text-slate-500">
              Please watch the Waiting Room TV display. Listen for auditory announcements when your token is called.
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex flex-col sm:flex-row gap-3 print:hidden">
            <button
              onClick={() => window.print()}
              className="flex-1 py-3 px-4 rounded-xl bg-slate-900 hover:bg-black text-white font-bold text-xs sm:text-sm flex items-center justify-center space-x-2 transition-all shadow-sm"
            >
              <Printer className="w-4 h-4" />
              <span>Print Token Slip</span>
            </button>

            {onNavigateToTodayList && (
              <button
                onClick={onNavigateToTodayList}
                className="flex-1 py-3 px-4 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs sm:text-sm flex items-center justify-center space-x-2 transition-all shadow-sm"
              >
                <span>View in Today's Queue</span>
              </button>
            )}

            <button
              onClick={handleReset}
              className="py-3 px-4 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-xs sm:text-sm transition-colors"
            >
              + Next Walk-In
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
