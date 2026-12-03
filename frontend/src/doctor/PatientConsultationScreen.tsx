import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  Calendar,
  CheckCircle2,
  ClipboardList,
  Clock,
  FileCheck2,
  FilePlus2,
  History,
  Lock,
  Pill,
  Plus,
  Printer,
  Save,
  ShieldAlert,
  Stethoscope,
  Trash2,
  UserCheck,
} from 'lucide-react';
import { extractApiErrorMessage } from '../services/api';
import {
  appendConsultationAddendum,
  ConsultationCreatePayload,
  ConsultationRecord,
  DiagnosisCreatePayload,
  finalizeConsultation,
  FoodTiming,
  getConsultationByToken,
  getConsultationDetail,
  getPatientMedicalHistory,
  MedicineForm,
  PatientMedicalHistory,
  PrescriptionItemCreatePayload,
  PrescriptionRecord,
  saveDraftConsultation,
  VitalCreatePayload,
} from '../services/consultationApi';
import { DoctorDetail } from '../services/doctorApi';
import { QueueTokenResponse } from '../services/queueApi';
import { PrintablePrescriptionModal } from './PrintablePrescriptionModal';

export interface PatientConsultationScreenProps {
  doctorDetail: DoctorDetail;
  activeToken?: QueueTokenResponse | null;
  patientId?: string | null;
  initialConsultationId?: string | null;
  onBackToQueue: () => void;
  onConsultationFinalized: (completedRecord: ConsultationRecord) => void;
}

const MEDICINE_FORMS: MedicineForm[] = [
  'TABLET',
  'CAPSULE',
  'SYRUP',
  'INJECTION',
  'DROPS',
  'OINTMENT',
  'INHALER',
];

const FOOD_TIMINGS: Array<{ value: FoodTiming; label: string }> = [
  { value: 'AFTER_MEAL', label: 'After Meal' },
  { value: 'BEFORE_MEAL', label: 'Before Meal' },
  { value: 'WITH_MEAL', label: 'With Meal' },
  { value: 'ANYTIME', label: 'Anytime / Independent' },
];

export const PatientConsultationScreen: React.FC<PatientConsultationScreenProps> = ({
  doctorDetail,
  activeToken,
  patientId,
  initialConsultationId,
  onBackToQueue,
  onConsultationFinalized,
}) => {
  const { t } = useTranslation();
  const resolvedPatientId = activeToken?.patient_id || patientId || '';
  const todayDateIST = useMemo(
    () =>
      new Date().toLocaleDateString('en-IN', {
        timeZone: 'Asia/Kolkata',
        day: '2-digit',
        month: 'short',
        year: 'numeric',
      }),
    []
  );

  // Patient History & Loaded Consultation State
  const [history, setHistory] = useState<PatientMedicalHistory | null>(null);
  const [historyTab, setHistoryTab] = useState<'visits' | 'prescriptions' | 'vitals'>('visits');
  const [loadedConsultation, setLoadedConsultation] = useState<ConsultationRecord | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [saving, setSaving] = useState<'draft' | 'finalize' | 'addendum' | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Form Sections (1-8)
  const [chiefComplaint, setChiefComplaint] = useState<string>('');
  const [clinicalNotes, setClinicalNotes] = useState<string>('');
  const [pastMedicalHistory, setPastMedicalHistory] = useState<string>('');
  const [investigationsOrdered, setInvestigationsOrdered] = useState<string>('');
  const [treatmentPlan, setTreatmentPlan] = useState<string>('');
  const [adviceInstructions, setAdviceInstructions] = useState<string>('');
  const [followUpDate, setFollowUpDate] = useState<string>('');

  // Section 3: Vitals State
  const [systolicBp, setSystolicBp] = useState<string>('');
  const [diastolicBp, setDiastolicBp] = useState<string>('');
  const [pulseRate, setPulseRate] = useState<string>('');
  const [respiratoryRate, setRespiratoryRate] = useState<string>('');
  const [temperatureF, setTemperatureF] = useState<string>('');
  const [spo2Percent, setSpo2Percent] = useState<string>('');
  const [heightCm, setHeightCm] = useState<string>('');
  const [weightKg, setWeightKg] = useState<string>('');

  // Section 4: Diagnoses Entered by Doctor
  const [diagnoses, setDiagnoses] = useState<DiagnosisCreatePayload[]>([]);
  const [newDiagName, setNewDiagName] = useState<string>('');
  const [newDiagIcd, setNewDiagIcd] = useState<string>('');
  const [newDiagProvisional, setNewDiagProvisional] = useState<boolean>(false);
  const [newDiagNotes, setNewDiagNotes] = useState<string>('');

  // Section 6: Prescription Items (Medicine, Form, Strength, Dose, Frequency, Timing, Duration, Instructions)
  const [rxItems, setRxItems] = useState<PrescriptionItemCreatePayload[]>([]);
  const [newDrugName, setNewDrugName] = useState<string>('');
  const [newDrugForm, setNewDrugForm] = useState<MedicineForm>('TABLET');
  const [newDrugStrength, setNewDrugStrength] = useState<string>('');
  const [newDrugDose, setNewDrugDose] = useState<string>('1 Tablet');
  const [newDrugFrequency, setNewDrugFrequency] = useState<string>('1-0-1');
  const [newDrugTiming, setNewDrugTiming] = useState<FoodTiming>('AFTER_MEAL');
  const [newDrugDuration, setNewDrugDuration] = useState<string>('5');
  const [newDrugInstructions, setNewDrugInstructions] = useState<string>('');

  // Confirmation & Addendum & Print Modals
  const [confirmFinalizeOpen, setConfirmFinalizeOpen] = useState<boolean>(false);
  const [addendumTargetId, setAddendumTargetId] = useState<string | null>(null);
  const [addendumText, setAddendumText] = useState<string>('');
  const [printPreviewData, setPrintPreviewData] = useState<{
    prescription: PrescriptionRecord;
    consultation?: ConsultationRecord | null;
  } | null>(null);

  const isReadOnlyFinalized = Boolean(loadedConsultation?.is_finalized);

  // Live BMI Calculation
  const computedBmi = useMemo(() => {
    const h = parseFloat(heightCm);
    const w = parseFloat(weightKg);
    if (!Number.isFinite(h) || !Number.isFinite(w) || h <= 0 || w <= 0) return null;
    const hM = h / 100.0;
    return Number((w / (hM * hM)).toFixed(1));
  }, [heightCm, weightKg]);

  const populateFormFromConsultation = useCallback((record: ConsultationRecord) => {
    setLoadedConsultation(record);
    setChiefComplaint(record.chief_complaint || '');
    setClinicalNotes(record.clinical_notes || '');
    setPastMedicalHistory(record.past_medical_history || '');
    setInvestigationsOrdered(record.investigations_ordered || '');
    setTreatmentPlan(record.treatment_plan || '');
    setAdviceInstructions(record.advice_instructions || '');
    setFollowUpDate(record.follow_up_date || '');

    if (record.vitals && record.vitals.length > 0) {
      const latestV = record.vitals[record.vitals.length - 1];
      setSystolicBp(latestV.systolic_bp ? String(latestV.systolic_bp) : '');
      setDiastolicBp(latestV.diastolic_bp ? String(latestV.diastolic_bp) : '');
      setPulseRate(latestV.pulse_rate ? String(latestV.pulse_rate) : '');
      setRespiratoryRate(latestV.respiratory_rate ? String(latestV.respiratory_rate) : '');
      setTemperatureF(latestV.temperature_f ? String(latestV.temperature_f) : '');
      setSpo2Percent(latestV.spo2_percent ? String(latestV.spo2_percent) : '');
      setHeightCm(latestV.height_cm ? String(latestV.height_cm) : '');
      setWeightKg(latestV.weight_kg ? String(latestV.weight_kg) : '');
    }

    setDiagnoses(
      (record.diagnoses || []).map((d) => ({
        diagnosis_name: d.diagnosis_name,
        icd10_code: d.icd10_code || '',
        is_provisional: d.is_provisional,
        notes: d.notes || '',
      }))
    );

    if (record.prescription && record.prescription.items) {
      setRxItems(
        record.prescription.items.map((item) => ({
          drug_name: item.drug_name,
          form: (item.form as MedicineForm) || 'TABLET',
          strength: item.strength,
          dose: item.dose || '1 unit',
          frequency: item.frequency,
          timing: (item.timing as FoodTiming) || 'AFTER_MEAL',
          duration_days: item.duration_days,
          instructions: item.instructions || '',
        }))
      );
    }
  }, []);

  const loadPatientAndConsultationData = useCallback(async () => {
    if (!resolvedPatientId) return;
    setLoading(true);
    setErrorMessage(null);
    try {
      const hist = await getPatientMedicalHistory(resolvedPatientId);
      setHistory(hist);

      if (initialConsultationId) {
        const detail = await getConsultationDetail(initialConsultationId);
        populateFormFromConsultation(detail);
      } else if (activeToken?.id) {
        const existingByToken = await getConsultationByToken(activeToken.id);
        if (existingByToken) {
          populateFormFromConsultation(existingByToken);
        }
      }
    } catch (err: unknown) {
      setErrorMessage(
        extractApiErrorMessage(err, 'Unable to load patient medical history. Verify clinical authorization.')
      );
    } finally {
      setLoading(false);
    }
  }, [resolvedPatientId, initialConsultationId, activeToken?.id, populateFormFromConsultation]);

  useEffect(() => {
    loadPatientAndConsultationData();
  }, [loadPatientAndConsultationData]);

  const buildVitalsPayload = (): VitalCreatePayload | null => {
    const parseIntOrNull = (val: string): number | null => {
      const trimmed = val.trim();
      if (!trimmed) return null;
      const n = parseInt(trimmed, 10);
      return Number.isFinite(n) ? n : null;
    };
    const parseFloatOrNull = (val: string): number | null => {
      const trimmed = val.trim();
      if (!trimmed) return null;
      const n = parseFloat(trimmed);
      return Number.isFinite(n) ? n : null;
    };

    const payload: VitalCreatePayload = {
      systolic_bp: parseIntOrNull(systolicBp),
      diastolic_bp: parseIntOrNull(diastolicBp),
      pulse_rate: parseIntOrNull(pulseRate),
      respiratory_rate: parseIntOrNull(respiratoryRate),
      temperature_f: parseFloatOrNull(temperatureF),
      spo2_percent: parseIntOrNull(spo2Percent),
      height_cm: parseFloatOrNull(heightCm),
      weight_kg: parseFloatOrNull(weightKg),
    };

    const hasAnyValue = Object.values(payload).some((v) => v !== null && v !== undefined);
    return hasAnyValue ? payload : null;
  };

  const buildConsultationPayload = (): ConsultationCreatePayload => ({
    patient_id: resolvedPatientId,
    token_id: activeToken?.id || loadedConsultation?.token_id || null,
    appointment_id: activeToken?.appointment_id || loadedConsultation?.appointment_id || null,
    doctor_id: doctorDetail.id,
    chief_complaint: chiefComplaint.trim(),
    clinical_notes: clinicalNotes.trim() || null,
    past_medical_history: pastMedicalHistory.trim() || null,
    investigations_ordered: investigationsOrdered.trim() || null,
    treatment_plan: treatmentPlan.trim() || null,
    advice_instructions: adviceInstructions.trim() || null,
    follow_up_date: followUpDate || null,
    vitals: buildVitalsPayload(),
    diagnoses,
    prescription_items: rxItems,
  });

  const handleAddDiagnosis = () => {
    if (!newDiagName.trim()) {
      setErrorMessage('Please enter a diagnosis name before adding.');
      return;
    }
    setDiagnoses((prev) => [
      ...prev,
      {
        diagnosis_name: newDiagName.trim(),
        icd10_code: newDiagIcd.trim() || null,
        is_provisional: newDiagProvisional,
        notes: newDiagNotes.trim() || null,
      },
    ]);
    setNewDiagName('');
    setNewDiagIcd('');
    setNewDiagProvisional(false);
    setNewDiagNotes('');
    setErrorMessage(null);
  };

  const handleRemoveDiagnosis = (idx: number) => {
    setDiagnoses((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleAddRxItem = () => {
    if (!newDrugName.trim() || !newDrugStrength.trim()) {
      setErrorMessage('Medicine name and strength are required for every prescription entry.');
      return;
    }
    const parsedDays = Math.max(1, parseInt(newDrugDuration, 10) || 1);
    setRxItems((prev) => [
      ...prev,
      {
        drug_name: newDrugName.trim(),
        form: newDrugForm,
        strength: newDrugStrength.trim(),
        dose: newDrugDose.trim() || '1 unit',
        frequency: newDrugFrequency.trim() || '1-0-1',
        timing: newDrugTiming,
        duration_days: parsedDays,
        instructions: newDrugInstructions.trim() || null,
      },
    ]);
    setNewDrugName('');
    setNewDrugStrength('');
    setNewDrugDose('1 Tablet');
    setNewDrugFrequency('1-0-1');
    setNewDrugDuration('5');
    setNewDrugInstructions('');
    setErrorMessage(null);
  };

  const handleRemoveRxItem = (idx: number) => {
    setRxItems((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleSaveDraft = async () => {
    if (chiefComplaint.trim().length < 2) {
      setErrorMessage('Chief complaint (at least 2 characters) is required to save draft.');
      return;
    }
    setSaving('draft');
    setErrorMessage(null);
    setSuccessMessage(null);
    try {
      const saved = await saveDraftConsultation(buildConsultationPayload());
      setLoadedConsultation(saved);
      setSuccessMessage('Draft consultation saved safely. Queue token remains IN_CONSULTATION until finalized.');
    } catch (err: unknown) {
      setErrorMessage(extractApiErrorMessage(err, 'Failed to save draft.'));
    } finally {
      setSaving(null);
    }
  };

  const handleRequestFinalize = () => {
    if (chiefComplaint.trim().length < 2) {
      setErrorMessage('Chief complaint is required before finalizing consultation.');
      return;
    }
    setErrorMessage(null);
    setConfirmFinalizeOpen(true);
  };

  const handleConfirmFinalize = async () => {
    setConfirmFinalizeOpen(false);
    setSaving('finalize');
    setErrorMessage(null);
    setSuccessMessage(null);
    try {
      const finalized = await finalizeConsultation(buildConsultationPayload());
      setLoadedConsultation(finalized);
      setSuccessMessage(
        finalized.prescription
          ? `Consultation saved & finalized! Issued Rx ${finalized.prescription.rx_number} and marked consultation COMPLETED.`
          : 'Consultation saved, signed, and marked COMPLETED.'
      );
      await loadPatientAndConsultationData();
      onConsultationFinalized(finalized);
    } catch (err: unknown) {
      setErrorMessage(
        extractApiErrorMessage(err, 'Failed to finalize consultation. Record has NOT been marked completed.')
      );
    } finally {
      setSaving(null);
    }
  };

  const handleSubmitAddendum = async () => {
    if (!addendumTargetId || addendumText.trim().length < 3) {
      setErrorMessage('Addendum note must be at least 3 characters.');
      return;
    }
    setSaving('addendum');
    setErrorMessage(null);
    try {
      const updated = await appendConsultationAddendum(addendumTargetId, addendumText.trim());
      if (loadedConsultation?.id === updated.id) {
        setLoadedConsultation(updated);
      }
      setAddendumTargetId(null);
      setAddendumText('');
      setSuccessMessage('Timestamped addendum appended permanently while preserving original record authorship.');
      await loadPatientAndConsultationData();
    } catch (err: unknown) {
      setErrorMessage(extractApiErrorMessage(err, 'Failed to append addendum.'));
    } finally {
      setSaving(null);
    }
  };

  if (!resolvedPatientId) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center space-y-4">
        <Stethoscope className="w-12 h-12 text-blue-500 mx-auto" />
        <h2 className="text-lg font-bold text-slate-900">No Active Patient Selected for Consultation</h2>
        <p className="text-sm text-slate-500 max-w-md mx-auto">
          Call the next patient from your Doctor Queue and start their consultation to open their clinical chart, medical
          history, and prescription builder.
        </p>
        <button
          type="button"
          onClick={onBackToQueue}
          className="px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-bold inline-flex items-center gap-2 shadow-sm transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Return to Doctor Queue</span>
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Patient & Authorship Bar */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="flex items-start sm:items-center gap-4">
          <button
            type="button"
            onClick={onBackToQueue}
            className="p-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 transition-colors"
            title="Back to Doctor Queue"
          >
            <ArrowLeft className="w-5 h-5" />
          </button>

          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              {activeToken && (
                <span className="px-2.5 py-0.5 rounded-lg bg-blue-600 text-white font-mono text-xs font-extrabold">
                  TOKEN {activeToken.display_token}
                </span>
              )}
              <h2 className="text-xl font-black text-slate-900 tracking-tight">
                {history?.full_name || activeToken?.patient_name || 'Loading Patient...'}
              </h2>
              <span className="px-2.5 py-0.5 rounded-md bg-slate-100 text-slate-700 font-mono text-xs font-bold">
                {history?.uhid || activeToken?.patient_uhid}
              </span>
              {history?.blood_group && (
                <span className="px-2 py-0.5 rounded-md bg-rose-50 border border-rose-200 text-rose-800 text-xs font-bold">
                  Blood: {history.blood_group}
                </span>
              )}
            </div>
            <div className="text-xs text-slate-500 flex flex-wrap items-center gap-3">
              {history && (
                <>
                  <span>
                    {history.gender} • {history.age_years ? `${history.age_years} yrs` : 'Age N/A'}
                  </span>
                  <span>•</span>
                  <span>Phone: {history.phone}</span>
                </>
              )}
              <span>•</span>
              <span className="text-blue-700 font-semibold">
                Attending: {doctorDetail.full_name} ({doctorDetail.medical_reg_no})
              </span>
            </div>
          </div>
        </div>

        {/* Known Allergy Clinical Safety Alert */}
        <div className="flex flex-wrap items-center gap-3">
          {history?.known_allergies && history.known_allergies.toLowerCase() !== 'none' ? (
            <div className="px-4 py-2 rounded-xl bg-rose-50 border-2 border-rose-300 text-rose-900 flex items-center gap-2 text-xs font-bold">
              <ShieldAlert className="w-5 h-5 text-rose-600 flex-shrink-0" />
              <div>
                <span className="uppercase text-[10px] tracking-wider block text-rose-600">Allergy Alert</span>
                <span>{history.known_allergies}</span>
              </div>
            </div>
          ) : (
            <div className="px-3 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              <span>No Known Allergies Reported</span>
            </div>
          )}
        </div>
      </div>

      {/* Feedback Alerts */}
      {errorMessage && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm font-medium">
            <AlertTriangle className="w-5 h-5 text-rose-600 flex-shrink-0" />
            <span>{errorMessage}</span>
          </div>
          <button type="button" onClick={() => setErrorMessage(null)} className="text-xs font-bold hover:underline">
            Dismiss
          </button>
        </div>
      )}

      {successMessage && (
        <div className="p-4 rounded-xl bg-teal-50 border border-teal-200 text-teal-900 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm font-medium">
            <CheckCircle2 className="w-5 h-5 text-teal-600 flex-shrink-0" />
            <span>{successMessage}</span>
          </div>
          {loadedConsultation?.prescription && (
            <button
              type="button"
              onClick={() =>
                setPrintPreviewData({
                  prescription: loadedConsultation.prescription!,
                  consultation: loadedConsultation,
                })
              }
              className="px-3.5 py-1.5 rounded-lg bg-teal-700 hover:bg-teal-800 text-white text-xs font-bold flex items-center gap-1.5"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>View / Print Prescription</span>
            </button>
          )}
        </div>
      )}

      {/* Main Split Grid: Left = Patient History & Vitals; Right = Consultation & Rx Form */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* LEFT COLUMN (5 cols): Previous Visits, Prescriptions, Medical History & Vitals */}
        <div className="xl:col-span-5 bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-100 bg-slate-50/70 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <History className="w-4 h-4 text-blue-600" />
              <h3 className="text-sm font-bold text-slate-900">Patient Longitudinal Record</h3>
            </div>
            <span className="text-[11px] font-semibold text-slate-500">Strict PHI Access Logged</span>
          </div>

          {/* Available Medical History Summary Card */}
          <div className="p-4 border-b border-slate-100 bg-blue-50/30 space-y-2 text-xs">
            <div className="font-bold uppercase text-[10px] tracking-wider text-blue-800">
              Available Medical History Summary
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div className="bg-white p-2.5 rounded-lg border border-slate-200/70">
                <div className="text-[10px] text-slate-400 font-semibold">Previous Visits</div>
                <div className="text-base font-extrabold text-slate-900">
                  {history?.past_consultations.length ?? 0}
                </div>
              </div>
              <div className="bg-white p-2.5 rounded-lg border border-slate-200/70">
                <div className="text-[10px] text-slate-400 font-semibold">Past Prescriptions</div>
                <div className="text-base font-extrabold text-slate-900">
                  {history?.past_prescriptions.length ?? 0}
                </div>
              </div>
            </div>
            {history?.past_consultations.some((c) => c.past_medical_history) && (
              <div className="bg-white p-2.5 rounded-lg border border-slate-200/70 text-slate-700">
                <span className="font-bold text-slate-900">Documented Background: </span>
                {history.past_consultations.find((c) => c.past_medical_history)?.past_medical_history}
              </div>
            )}
          </div>

          {/* Sub-Tabs */}
          <div className="px-4 pt-3 border-b border-slate-100 flex items-center gap-2">
            <button
              type="button"
              onClick={() => setHistoryTab('visits')}
              className={`px-3 py-2 text-xs font-bold border-b-2 transition-colors ${
                historyTab === 'visits'
                  ? 'border-blue-600 text-blue-700'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              Previous Visits ({history?.past_consultations.length ?? 0})
            </button>
            <button
              type="button"
              onClick={() => setHistoryTab('prescriptions')}
              className={`px-3 py-2 text-xs font-bold border-b-2 transition-colors ${
                historyTab === 'prescriptions'
                  ? 'border-blue-600 text-blue-700'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              Prescriptions ({history?.past_prescriptions.length ?? 0})
            </button>
            <button
              type="button"
              onClick={() => setHistoryTab('vitals')}
              className={`px-3 py-2 text-xs font-bold border-b-2 transition-colors ${
                historyTab === 'vitals'
                  ? 'border-blue-600 text-blue-700'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              Vitals ({history?.recent_vitals.length ?? 0})
            </button>
          </div>

          {/* Tab Panels */}
          <div className="p-4 max-h-[680px] overflow-y-auto space-y-4">
            {loading && !history && (
              <div className="py-10 text-center text-xs text-slate-400">Loading clinical history...</div>
            )}

            {historyTab === 'visits' && (
              <>
                {history && history.past_consultations.length > 0 ? (
                  history.past_consultations.map((visit) => (
                    <div
                      key={visit.id}
                      className="p-4 rounded-xl border border-slate-200/80 bg-slate-50/60 space-y-2.5 text-xs"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="font-bold text-slate-900">
                            {new Date(visit.finalized_at || visit.created_at).toLocaleDateString('en-IN', {
                              timeZone: 'Asia/Kolkata',
                              day: '2-digit',
                              month: 'short',
                              year: 'numeric',
                            })}
                          </div>
                          <div className="text-[11px] text-blue-700 font-semibold">
                            {visit.doctor_name} ({visit.doctor_specialty || 'OPD'})
                          </div>
                        </div>
                        <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-bold flex items-center gap-1">
                          <Lock className="w-3 h-3" />
                          <span>Finalized</span>
                        </span>
                      </div>

                      <div>
                        <span className="font-bold text-slate-700">Chief Complaint: </span>
                        <span className="text-slate-800">{visit.chief_complaint}</span>
                      </div>

                      {visit.clinical_notes && (
                        <div>
                          <span className="font-bold text-slate-700">Observations: </span>
                          <span className="text-slate-600">{visit.clinical_notes}</span>
                        </div>
                      )}

                      {visit.diagnoses.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 pt-0.5">
                          {visit.diagnoses.map((d) => (
                            <span
                              key={d.id}
                              className="px-2 py-0.5 rounded bg-blue-100 text-blue-900 text-[11px] font-semibold"
                            >
                              {d.diagnosis_name}
                              {d.icd10_code ? ` (${d.icd10_code})` : ''}
                            </span>
                          ))}
                        </div>
                      )}

                      {visit.treatment_plan && (
                        <div>
                          <span className="font-bold text-slate-700">Treatment Plan: </span>
                          <span className="text-slate-600">{visit.treatment_plan}</span>
                        </div>
                      )}

                      {visit.addendum_notes && (
                        <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-950 whitespace-pre-line text-[11px]">
                          <div className="font-bold uppercase text-[10px] text-amber-800 mb-0.5">
                            Amendment / Addendum History
                          </div>
                          {visit.addendum_notes}
                        </div>
                      )}

                      <div className="pt-2 border-t border-slate-200/70 flex flex-wrap items-center justify-between gap-2">
                        {visit.prescription ? (
                          <button
                            type="button"
                            onClick={() =>
                              setPrintPreviewData({
                                prescription: visit.prescription!,
                                consultation: visit,
                              })
                            }
                            className="text-blue-600 hover:text-blue-800 font-bold text-[11px] flex items-center gap-1"
                          >
                            <Printer className="w-3.5 h-3.5" />
                            <span>Rx {visit.prescription.rx_number}</span>
                          </button>
                        ) : (
                          <span className="text-slate-400 text-[11px]">No Rx issued</span>
                        )}

                        <button
                          type="button"
                          onClick={() => setAddendumTargetId(visit.id)}
                          className="text-amber-700 hover:text-amber-900 font-bold text-[11px] flex items-center gap-1"
                        >
                          <FilePlus2 className="w-3.5 h-3.5" />
                          <span>Append Addendum</span>
                        </button>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="py-10 text-center text-xs text-slate-400">
                    No prior finalized visits recorded for this patient.
                  </div>
                )}
              </>
            )}

            {historyTab === 'prescriptions' && (
              <>
                {history && history.past_prescriptions.length > 0 ? (
                  history.past_prescriptions.map((rx) => (
                    <div
                      key={rx.id}
                      className="p-4 rounded-xl border border-slate-200/80 bg-slate-50/60 space-y-2.5 text-xs"
                    >
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="font-mono font-bold text-blue-700">{rx.rx_number}</div>
                          <div className="text-[11px] text-slate-500">
                            {new Date(rx.created_at).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' })} •{' '}
                            {rx.doctor_name}
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => setPrintPreviewData({ prescription: rx })}
                          className="px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:bg-blue-50 text-blue-700 text-[11px] font-bold flex items-center gap-1"
                        >
                          <Printer className="w-3 h-3" />
                          <span>Print</span>
                        </button>
                      </div>

                      <div className="space-y-1">
                        {rx.items.map((item) => (
                          <div
                            key={item.id}
                            className="p-2 rounded-lg bg-white border border-slate-200/60 flex items-center justify-between gap-2"
                          >
                            <div>
                              <span className="font-bold text-slate-900">{item.drug_name}</span>{' '}
                              <span className="text-slate-500">{item.strength}</span>
                              <div className="text-[10px] text-slate-500">
                                {item.dose || '1 unit'} • {item.frequency} • {item.timing.replace(/_/g, ' ')}
                              </div>
                            </div>
                            <span className="font-mono font-bold text-slate-700 text-[11px]">
                              {item.duration_days}d
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="py-10 text-center text-xs text-slate-400">
                    No previous prescriptions on record.
                  </div>
                )}
              </>
            )}

            {historyTab === 'vitals' && (
              <>
                {history && history.recent_vitals.length > 0 ? (
                  history.recent_vitals.map((v) => (
                    <div
                      key={v.id}
                      className="p-3.5 rounded-xl border border-slate-200/80 bg-slate-50/60 space-y-2 text-xs"
                    >
                      <div className="flex items-center justify-between text-[11px] text-slate-500">
                        <span className="font-semibold text-slate-700">
                          {new Date(v.recorded_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}
                        </span>
                        {v.bmi && (
                          <span className="px-2 py-0.5 rounded bg-teal-50 text-teal-800 font-bold">
                            BMI {v.bmi}
                          </span>
                        )}
                      </div>
                      <div className="grid grid-cols-3 gap-2 text-[11px]">
                        <div className="bg-white p-2 rounded border border-slate-200/60">
                          <span className="text-slate-400 block">BP</span>
                          <span className="font-bold text-slate-900">
                            {v.systolic_bp && v.diastolic_bp ? `${v.systolic_bp}/${v.diastolic_bp}` : '—'}
                          </span>
                        </div>
                        <div className="bg-white p-2 rounded border border-slate-200/60">
                          <span className="text-slate-400 block">Pulse</span>
                          <span className="font-bold text-slate-900">
                            {v.pulse_rate ? `${v.pulse_rate} bpm` : '—'}
                          </span>
                        </div>
                        <div className="bg-white p-2 rounded border border-slate-200/60">
                          <span className="text-slate-400 block">SpO2 / Temp</span>
                          <span className="font-bold text-slate-900">
                            {v.spo2_percent ? `${v.spo2_percent}%` : '—'} /{' '}
                            {v.temperature_f ? `${v.temperature_f}°F` : '—'}
                          </span>
                        </div>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="py-10 text-center text-xs text-slate-400">
                    No prior vitals recorded.
                  </div>
                )}
              </>
            )}
          </div>
        </div>

        {/* RIGHT COLUMN (7 cols): Clinical Consultation Form & Prescription Builder */}
        <div className="xl:col-span-7 bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-700">
                <ClipboardList className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900">Doctor Consultation & Prescription</h3>
                <p className="text-xs text-slate-500">{t('doctor.medicalContentNotice')}</p>
              </div>
            </div>

            {isReadOnlyFinalized ? (
              <div className="flex items-center gap-2">
                <span className="px-3 py-1 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200 text-xs font-bold flex items-center gap-1.5">
                  <Lock className="w-3.5 h-3.5" />
                  <span>Finalized & Immutable</span>
                </span>
                <button
                  type="button"
                  onClick={() => setAddendumTargetId(loadedConsultation!.id)}
                  className="px-3 py-1.5 rounded-lg bg-amber-100 hover:bg-amber-200 text-amber-900 text-xs font-bold flex items-center gap-1"
                >
                  <FilePlus2 className="w-3.5 h-3.5" />
                  <span>Append Addendum</span>
                </button>
              </div>
            ) : (
              <span className="px-3 py-1 rounded-full bg-blue-50 text-blue-700 border border-blue-200 text-xs font-bold">
                {loadedConsultation ? 'Draft Saved — Editable' : 'Active Examination'}
              </span>
            )}
          </div>

          {isReadOnlyFinalized && loadedConsultation?.addendum_notes && (
            <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-950 whitespace-pre-line">
              <div className="font-bold uppercase text-[10px] tracking-wider text-amber-800 mb-1">
                Amendment & Addendum Log
              </div>
              {loadedConsultation.addendum_notes}
            </div>
          )}

          {/* 1. Chief Complaint (Doctor-authored verbatim clinical data) */}
          <div className="space-y-1.5">
            <label htmlFor="chief-complaint-input" className="text-xs font-bold text-slate-700 block">
              1. {t('doctor.chiefComplaint')} *
            </label>
            <textarea
              id="chief-complaint-input"
              translate="no"
              data-clinical-verbatim="true"
              rows={2}
              value={chiefComplaint}
              disabled={isReadOnlyFinalized}
              onChange={(e) => setChiefComplaint(e.target.value)}
              placeholder="Enter presenting complaints and duration as reported by patient..."
              className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:outline-none disabled:bg-slate-50 disabled:text-slate-600"
            />
          </div>

          {/* 2. Clinical Observations & Background */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-1.5 md:col-span-2">
              <label htmlFor="clinical-notes-input" className="text-xs font-bold text-slate-700 block">
                2. {t('doctor.clinicalObservations')}
              </label>
              <textarea
                id="clinical-notes-input"
                translate="no"
                data-clinical-verbatim="true"
                rows={3}
                value={clinicalNotes}
                disabled={isReadOnlyFinalized}
                onChange={(e) => setClinicalNotes(e.target.value)}
                placeholder="Physical examination findings, systemic assessment, and clinical observations..."
                className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:outline-none disabled:bg-slate-50"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="past-history-input" className="text-xs font-semibold text-slate-600 block">
                Past Medical / Surgical History
              </label>
              <input
                id="past-history-input"
                type="text"
                value={pastMedicalHistory}
                disabled={isReadOnlyFinalized}
                onChange={(e) => setPastMedicalHistory(e.target.value)}
                placeholder="e.g. Diabetes x 4 yrs, Appendectomy 2018"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:outline-none disabled:bg-slate-50"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="investigations-input" className="text-xs font-semibold text-slate-600 block">
                Investigations Ordered
              </label>
              <input
                id="investigations-input"
                type="text"
                value={investigationsOrdered}
                disabled={isReadOnlyFinalized}
                onChange={(e) => setInvestigationsOrdered(e.target.value)}
                placeholder="e.g. CBC, HbA1c, 12-Lead ECG"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:outline-none disabled:bg-slate-50"
              />
            </div>
          </div>

          {/* 3. Vitals */}
          <div className="p-4 rounded-xl bg-slate-50/80 border border-slate-200/80 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
                <Activity className="w-4 h-4 text-teal-600" />
                <span>3. Patient Vitals</span>
              </div>
              {computedBmi !== null && (
                <span className="px-2.5 py-0.5 rounded-full bg-teal-100 text-teal-900 text-xs font-bold">
                  Auto BMI: {computedBmi} kg/m²
                </span>
              )}
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div>
                <label className="text-[11px] text-slate-500 font-semibold block mb-1">Systolic BP (mmHg)</label>
                <input
                  type="number"
                  value={systolicBp}
                  disabled={isReadOnlyFinalized}
                  onChange={(e) => setSystolicBp(e.target.value)}
                  placeholder="120"
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-500 font-semibold block mb-1">Diastolic BP (mmHg)</label>
                <input
                  type="number"
                  value={diastolicBp}
                  disabled={isReadOnlyFinalized}
                  onChange={(e) => setDiastolicBp(e.target.value)}
                  placeholder="80"
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-500 font-semibold block mb-1">Pulse (bpm)</label>
                <input
                  type="number"
                  value={pulseRate}
                  disabled={isReadOnlyFinalized}
                  onChange={(e) => setPulseRate(e.target.value)}
                  placeholder="74"
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-500 font-semibold block mb-1">Temp (°F)</label>
                <input
                  type="number"
                  step="0.1"
                  value={temperatureF}
                  disabled={isReadOnlyFinalized}
                  onChange={(e) => setTemperatureF(e.target.value)}
                  placeholder="98.6"
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-500 font-semibold block mb-1">SpO2 (%)</label>
                <input
                  type="number"
                  value={spo2Percent}
                  disabled={isReadOnlyFinalized}
                  onChange={(e) => setSpo2Percent(e.target.value)}
                  placeholder="99"
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-500 font-semibold block mb-1">Resp Rate (/min)</label>
                <input
                  type="number"
                  value={respiratoryRate}
                  disabled={isReadOnlyFinalized}
                  onChange={(e) => setRespiratoryRate(e.target.value)}
                  placeholder="16"
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-500 font-semibold block mb-1">Height (cm)</label>
                <input
                  type="number"
                  step="0.1"
                  value={heightCm}
                  disabled={isReadOnlyFinalized}
                  onChange={(e) => setHeightCm(e.target.value)}
                  placeholder="170"
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-500 font-semibold block mb-1">Weight (kg)</label>
                <input
                  type="number"
                  step="0.1"
                  value={weightKg}
                  disabled={isReadOnlyFinalized}
                  onChange={(e) => setWeightKg(e.target.value)}
                  placeholder="70"
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                />
              </div>
            </div>
          </div>

          {/* 4. Diagnosis Entered by Doctor */}
          <div className="p-4 rounded-xl bg-blue-50/40 border border-blue-200/70 space-y-3">
            <div className="flex items-center justify-between">
              <div className="text-xs font-bold text-slate-800">4. {t('doctor.diagnosis')}</div>
              <span className="text-[10px] font-semibold text-blue-700 uppercase">No AI Diagnosis</span>
            </div>

            {diagnoses.length > 0 && (
              <div className="space-y-2" translate="no" data-clinical-verbatim="true">
                {diagnoses.map((d, idx) => (
                  <div
                    key={`${d.diagnosis_name}-${idx}`}
                    className="p-2.5 rounded-lg bg-white border border-blue-200 flex items-center justify-between gap-2 text-xs"
                  >
                    <div>
                      <span className="font-bold text-slate-900">{d.diagnosis_name}</span>
                      {d.icd10_code && (
                        <span className="ml-2 px-1.5 py-0.5 rounded bg-slate-100 font-mono text-[10px] text-slate-700">
                          {d.icd10_code}
                        </span>
                      )}
                      <span
                        className={`ml-2 px-1.5 py-0.5 rounded text-[10px] font-bold ${
                          d.is_provisional ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'
                        }`}
                      >
                        {d.is_provisional ? 'Provisional' : 'Confirmed'}
                      </span>
                      {d.notes && <div className="text-[11px] text-slate-500 mt-0.5">{d.notes}</div>}
                    </div>
                    {!isReadOnlyFinalized && (
                      <button
                        type="button"
                        onClick={() => handleRemoveDiagnosis(idx)}
                        className="text-rose-500 hover:text-rose-700 p-1"
                        title="Remove Diagnosis"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}

            {!isReadOnlyFinalized && (
              <div className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-end text-xs">
                <div className="sm:col-span-5">
                  <label className="text-[11px] text-slate-600 font-semibold block mb-1">Diagnosis Name</label>
                  <input
                    type="text"
                    value={newDiagName}
                    onChange={(e) => setNewDiagName(e.target.value)}
                    placeholder="e.g. Essential Hypertension"
                    className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="text-[11px] text-slate-600 font-semibold block mb-1">ICD-10</label>
                  <input
                    type="text"
                    value={newDiagIcd}
                    onChange={(e) => setNewDiagIcd(e.target.value)}
                    placeholder="I10"
                    className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                  />
                </div>
                <div className="sm:col-span-3 flex items-center gap-2 pb-1.5">
                  <input
                    id="diag-prov-checkbox"
                    type="checkbox"
                    checked={newDiagProvisional}
                    onChange={(e) => setNewDiagProvisional(e.target.checked)}
                    className="rounded border-slate-300"
                  />
                  <label htmlFor="diag-prov-checkbox" className="text-slate-700 font-medium">
                    Provisional
                  </label>
                </div>
                <div className="sm:col-span-2">
                  <button
                    type="button"
                    onClick={handleAddDiagnosis}
                    className="w-full py-1.5 px-3 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-bold flex items-center justify-center gap-1"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Add</span>
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* 5. Treatment Plan */}
          <div className="space-y-1.5">
            <label htmlFor="treatment-plan-input" className="text-xs font-bold text-slate-700 block">
              5. Treatment Plan (Doctor Authored)
            </label>
            <textarea
              id="treatment-plan-input"
              rows={2}
              value={treatmentPlan}
              disabled={isReadOnlyFinalized}
              onChange={(e) => setTreatmentPlan(e.target.value)}
              placeholder="Document clinical care strategy, monitoring instructions, and dietary/lifestyle care..."
              className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:outline-none disabled:bg-slate-50"
            />
          </div>

          {/* 6. Prescription Module */}
          <div className="p-4 rounded-xl bg-teal-50/40 border border-teal-200/80 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-teal-200/60 pb-2.5">
              <div className="flex items-center gap-2">
                <Pill className="w-4 h-4 text-teal-700" />
                <span className="text-xs font-bold text-slate-900">6. Digital Prescription Module</span>
              </div>
              <div className="text-[11px] text-slate-600 flex flex-wrap items-center gap-3">
                <span className="flex items-center gap-1 font-semibold text-teal-800">
                  <UserCheck className="w-3.5 h-3.5" />
                  <span>{doctorDetail.full_name}</span>
                </span>
                <span className="flex items-center gap-1">
                  <Calendar className="w-3.5 h-3.5 text-slate-400" />
                  <span>{todayDateIST} (IST)</span>
                </span>
              </div>
            </div>

            {rxItems.length > 0 && (
              <div className="overflow-x-auto border border-teal-200/80 rounded-xl bg-white" translate="no" data-clinical-verbatim="true">
                <table className="w-full text-left text-xs">
                  <thead className="bg-teal-50/70 text-[10px] uppercase font-bold text-teal-900 border-b border-teal-200/60">
                    <tr>
                      <th className="py-2 px-3">{t('doctor.medicineName')}</th>
                      <th className="py-2 px-3">{t('doctor.strength')}</th>
                      <th className="py-2 px-3">{t('doctor.dose')}</th>
                      <th className="py-2 px-3">{t('doctor.frequency')}</th>
                      <th className="py-2 px-3">{t('doctor.durationDays')}</th>
                      <th className="py-2 px-3">{t('doctor.instructions')}</th>
                      {!isReadOnlyFinalized && <th className="py-2 px-3 text-right">Remove</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {rxItems.map((item, idx) => (
                      <tr key={`${item.drug_name}-${idx}`}>
                        <td className="py-2.5 px-3">
                          <div className="font-bold text-slate-900">{item.drug_name}</div>
                          <div className="text-[10px] text-slate-500">{item.form}</div>
                        </td>
                        <td className="py-2.5 px-3 font-semibold">{item.strength}</td>
                        <td className="py-2.5 px-3">{item.dose || '1 unit'}</td>
                        <td className="py-2.5 px-3">
                          <span className="font-mono font-bold text-blue-700">{item.frequency}</span>
                          <div className="text-[10px] text-slate-500">{item.timing.replace(/_/g, ' ')}</div>
                        </td>
                        <td className="py-2.5 px-3 font-semibold">{item.duration_days} days</td>
                        <td className="py-2.5 px-3 text-slate-600">{item.instructions || '—'}</td>
                        {!isReadOnlyFinalized && (
                          <td className="py-2.5 px-3 text-right">
                            <button
                              type="button"
                              onClick={() => handleRemoveRxItem(idx)}
                              className="text-rose-500 hover:text-rose-700 p-1"
                              title="Remove Medicine"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {!isReadOnlyFinalized && (
              <div className="grid grid-cols-1 sm:grid-cols-12 gap-2.5 text-xs bg-white p-3.5 rounded-xl border border-teal-200/70">
                <div className="sm:col-span-4">
                  <label className="text-[11px] font-semibold text-slate-600 block mb-1">Medicine Name *</label>
                  <input
                    type="text"
                    value={newDrugName}
                    onChange={(e) => setNewDrugName(e.target.value)}
                    placeholder="Enter medicine name"
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="text-[11px] font-semibold text-slate-600 block mb-1">Form</label>
                  <select
                    value={newDrugForm}
                    onChange={(e) => setNewDrugForm(e.target.value as MedicineForm)}
                    className="w-full px-2 py-1.5 border border-slate-300 rounded-lg bg-white"
                  >
                    {MEDICINE_FORMS.map((f) => (
                      <option key={f} value={f}>
                        {f}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="sm:col-span-3">
                  <label className="text-[11px] font-semibold text-slate-600 block mb-1">Strength *</label>
                  <input
                    type="text"
                    value={newDrugStrength}
                    onChange={(e) => setNewDrugStrength(e.target.value)}
                    placeholder="e.g. 500 mg"
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
                  />
                </div>
                <div className="sm:col-span-3">
                  <label className="text-[11px] font-semibold text-slate-600 block mb-1">Dose</label>
                  <input
                    type="text"
                    value={newDrugDose}
                    onChange={(e) => setNewDrugDose(e.target.value)}
                    placeholder="e.g. 1 Tablet"
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
                  />
                </div>

                <div className="sm:col-span-3">
                  <label className="text-[11px] font-semibold text-slate-600 block mb-1">Frequency</label>
                  <input
                    type="text"
                    value={newDrugFrequency}
                    onChange={(e) => setNewDrugFrequency(e.target.value)}
                    placeholder="e.g. 1-0-1"
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
                  />
                </div>
                <div className="sm:col-span-3">
                  <label className="text-[11px] font-semibold text-slate-600 block mb-1">Food Timing</label>
                  <select
                    value={newDrugTiming}
                    onChange={(e) => setNewDrugTiming(e.target.value as FoodTiming)}
                    className="w-full px-2 py-1.5 border border-slate-300 rounded-lg bg-white"
                  >
                    {FOOD_TIMINGS.map((t) => (
                      <option key={t.value} value={t.value}>
                        {t.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label className="text-[11px] font-semibold text-slate-600 block mb-1">Duration (Days)</label>
                  <input
                    type="number"
                    min={1}
                    max={365}
                    value={newDrugDuration}
                    onChange={(e) => setNewDrugDuration(e.target.value)}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
                  />
                </div>
                <div className="sm:col-span-4">
                  <label className="text-[11px] font-semibold text-slate-600 block mb-1">Instructions</label>
                  <input
                    type="text"
                    value={newDrugInstructions}
                    onChange={(e) => setNewDrugInstructions(e.target.value)}
                    placeholder="Special instructions (EN / HI / OR)"
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
                  />
                </div>

                <div className="sm:col-span-12 flex justify-end pt-1">
                  <button
                    type="button"
                    onClick={handleAddRxItem}
                    className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-bold flex items-center gap-1.5"
                  >
                    <Plus className="w-4 h-4" />
                    <span>Add Medicine to Prescription</span>
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* 7 & 8: Follow-Up Instructions & Next Visit Date */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="md:col-span-2 space-y-1.5">
              <label htmlFor="followup-instructions-input" className="text-xs font-bold text-slate-700 block">
                7. Follow-up Instructions
              </label>
              <textarea
                id="followup-instructions-input"
                rows={2}
                value={adviceInstructions}
                disabled={isReadOnlyFinalized}
                onChange={(e) => setAdviceInstructions(e.target.value)}
                placeholder="Warning signs to watch out for, when to review with lab reports..."
                className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:outline-none disabled:bg-slate-50"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="next-visit-date-input" className="text-xs font-bold text-slate-700 block">
                8. Next Visit Date
              </label>
              <input
                id="next-visit-date-input"
                type="date"
                value={followUpDate}
                disabled={isReadOnlyFinalized}
                onChange={(e) => setFollowUpDate(e.target.value)}
                className="w-full px-3 py-2.5 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:outline-none disabled:bg-slate-50"
              />
            </div>
          </div>

          {/* Action Bar: Explicit Save Draft vs Save & Finalize */}
          <div className="pt-4 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={onBackToQueue}
              className="px-4 py-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold flex items-center gap-1.5"
            >
              <ArrowLeft className="w-4 h-4" />
              <span>Back to Queue</span>
            </button>

            {!isReadOnlyFinalized ? (
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={handleSaveDraft}
                  disabled={saving !== null}
                  className="px-4 py-2.5 rounded-xl bg-white hover:bg-slate-50 text-slate-800 border border-slate-300 text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
                >
                  <Save className="w-4 h-4 text-blue-600" />
                  <span>{saving === 'draft' ? 'Saving Draft...' : t('doctor.saveDraft')}</span>
                </button>

                <button
                  type="button"
                  onClick={handleRequestFinalize}
                  disabled={saving !== null}
                  className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs sm:text-sm font-bold flex items-center gap-2 shadow-sm disabled:opacity-50"
                >
                  <FileCheck2 className="w-4 h-4" />
                  <span>{saving === 'finalize' ? 'Finalizing...' : 'Save & Finalize Consultation'}</span>
                </button>
              </div>
            ) : (
              loadedConsultation?.prescription && (
                <button
                  type="button"
                  onClick={() =>
                    setPrintPreviewData({
                      prescription: loadedConsultation.prescription!,
                      consultation: loadedConsultation,
                    })
                  }
                  className="px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs sm:text-sm font-bold flex items-center gap-2 shadow-sm"
                >
                  <Printer className="w-4 h-4" />
                  <span>Print Signed Prescription</span>
                </button>
              )
            )}
          </div>
        </div>
      </div>

      {/* Confirmation Modal: Save & Finalize Consultation */}
      {confirmFinalizeOpen && (
        <div
          className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-700">
                <Lock className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900">Sign & Finalize Consultation?</h3>
                <p className="text-xs text-slate-500">Medical Record Authorship & Immutability Notice</p>
              </div>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 space-y-1.5">
              <p>
                Once finalized under <strong>{doctorDetail.full_name}</strong>, clinical observations and diagnoses become{' '}
                <strong>permanently immutable</strong>. Any future updates must be appended as a timestamped addendum.
              </p>
              <p>
                {rxItems.length > 0
                  ? `A tamper-evident prescription (${rxItems.length} item(s)) will be issued and the token will be marked COMPLETED.`
                  : 'The consultation will be sealed and the token will be marked COMPLETED.'}
              </p>
            </div>

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setConfirmFinalizeOpen(false)}
                className="px-4 py-2 rounded-lg text-xs font-semibold text-slate-600 hover:bg-slate-100"
              >
                Review Form
              </button>
              <button
                type="button"
                onClick={handleConfirmFinalize}
                className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold"
              >
                Confirm, Finalize & Complete
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Append Immutable Addendum */}
      {addendumTargetId && (
        <div
          className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-amber-50 border border-amber-200 flex items-center justify-center text-amber-700">
                <Clock className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900">Append Timestamped Addendum</h3>
                <p className="text-xs text-slate-500">Original finalized consultation text remains untouched.</p>
              </div>
            </div>

            <textarea
              rows={4}
              value={addendumText}
              onChange={(e) => setAddendumText(e.target.value)}
              placeholder="Enter post-finalization clinical clarification, lab correlation, or amendment..."
              className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-amber-500 focus:outline-none"
            />

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => {
                  setAddendumTargetId(null);
                  setAddendumText('');
                }}
                className="px-4 py-2 rounded-lg text-xs font-semibold text-slate-600 hover:bg-slate-100"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSubmitAddendum}
                disabled={saving === 'addendum'}
                className="px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold"
              >
                {saving === 'addendum' ? 'Appending...' : 'Append Permanent Addendum'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Printable Digital Prescription Preview Modal */}
      {printPreviewData && (
        <PrintablePrescriptionModal
          prescription={printPreviewData.prescription}
          consultation={printPreviewData.consultation}
          patientName={history?.full_name}
          patientUhid={history?.uhid}
          patientAge={history?.age_years}
          patientGender={history?.gender}
          onClose={() => setPrintPreviewData(null)}
        />
      )}
    </div>
  );
};
