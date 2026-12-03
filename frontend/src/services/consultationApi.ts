/**
 * Doctor Consultation, Clinical EMR & Digital Prescription API Service
 * Strictly enforces:
 * - Zero `any` types (Rule 5).
 * - Medical Safety: Doctor-authored notes, diagnoses, treatment plans, and prescriptions only.
 * - Immutability: Finalized consultations cannot be modified silently; amendments use timestamped addenda.
 * - Atomic save & finalize: Consultation and token completion happen together atomically.
 */

import { apiClient } from './api';

export interface VitalCreatePayload {
  systolic_bp?: number | null;
  diastolic_bp?: number | null;
  pulse_rate?: number | null;
  respiratory_rate?: number | null;
  temperature_f?: number | null;
  spo2_percent?: number | null;
  height_cm?: number | null;
  weight_kg?: number | null;
}

export interface VitalRecord extends VitalCreatePayload {
  id: string;
  clinic_id: string;
  patient_id: string;
  consultation_id?: string | null;
  recorded_by_user_id: string;
  bmi?: number | null;
  recorded_at: string;
}

export interface DiagnosisCreatePayload {
  diagnosis_name: string;
  icd10_code?: string | null;
  is_provisional: boolean;
  notes?: string | null;
}

export interface DiagnosisRecord extends DiagnosisCreatePayload {
  id: string;
  consultation_id: string;
  patient_id: string;
  created_at: string;
}

export type MedicineForm =
  | 'TABLET'
  | 'CAPSULE'
  | 'SYRUP'
  | 'INJECTION'
  | 'DROPS'
  | 'OINTMENT'
  | 'INHALER';

export type FoodTiming = 'AFTER_MEAL' | 'BEFORE_MEAL' | 'WITH_MEAL' | 'ANYTIME';

export interface PrescriptionItemCreatePayload {
  drug_name: string;
  form: MedicineForm;
  strength: string;
  dose?: string | null;
  frequency: string;
  timing: FoodTiming;
  duration_days: number;
  instructions?: string | null;
  total_quantity?: number | null;
}

export interface PrescriptionItemRecord {
  id: string;
  prescription_id: string;
  drug_name: string;
  form: MedicineForm | string;
  strength: string;
  dose?: string | null;
  frequency: string;
  timing: FoodTiming | string;
  duration_days: number;
  instructions?: string | null;
  total_quantity?: number | null;
  created_at: string;
}

export interface PrescriptionRecord {
  id: string;
  clinic_id: string;
  consultation_id: string;
  doctor_id: string;
  doctor_name?: string | null;
  doctor_reg_no?: string | null;
  patient_id: string;
  patient_name?: string | null;
  patient_uhid?: string | null;
  rx_number: string;
  digital_signature_hash: string;
  qr_verification_code: string;
  is_finalized: boolean;
  created_at: string;
  items: PrescriptionItemRecord[];
}

export interface ConsultationCreatePayload {
  patient_id: string;
  token_id?: string | null;
  appointment_id?: string | null;
  doctor_id?: string | null;
  chief_complaint: string;
  clinical_notes?: string | null;
  past_medical_history?: string | null;
  investigations_ordered?: string | null;
  treatment_plan?: string | null;
  advice_instructions?: string | null;
  follow_up_date?: string | null;
  vitals?: VitalCreatePayload | null;
  diagnoses: DiagnosisCreatePayload[];
  prescription_items: PrescriptionItemCreatePayload[];
}

export interface ConsultationRecord {
  id: string;
  clinic_id: string;
  doctor_id: string;
  doctor_name?: string | null;
  doctor_qualification?: string | null;
  doctor_reg_no?: string | null;
  doctor_specialty?: string | null;
  patient_id: string;
  patient_name?: string | null;
  patient_uhid?: string | null;
  patient_age?: number | null;
  patient_gender?: string | null;
  token_id?: string | null;
  display_token?: string | null;
  appointment_id?: string | null;
  chief_complaint: string;
  clinical_notes?: string | null;
  past_medical_history?: string | null;
  investigations_ordered?: string | null;
  treatment_plan?: string | null;
  advice_instructions?: string | null;
  follow_up_date?: string | null;
  is_finalized: boolean;
  finalized_at?: string | null;
  addendum_notes?: string | null;
  created_at: string;
  updated_at: string;
  vitals: VitalRecord[];
  diagnoses: DiagnosisRecord[];
  prescription?: PrescriptionRecord | null;
}

export interface PatientMedicalHistory {
  patient_id: string;
  uhid: string;
  full_name: string;
  age_years?: number | null;
  gender: string;
  phone: string;
  blood_group?: string | null;
  known_allergies?: string | null;
  past_consultations: ConsultationRecord[];
  past_prescriptions: PrescriptionRecord[];
  recent_vitals: VitalRecord[];
}

export interface DoctorCompletedConsultationItem {
  consultation_id: string;
  token_id?: string | null;
  display_token?: string | null;
  patient_id: string;
  patient_uhid: string;
  patient_name: string;
  chief_complaint: string;
  finalized_at: string;
  has_prescription: boolean;
  rx_number?: string | null;
}

export async function saveDraftConsultation(payload: ConsultationCreatePayload): Promise<ConsultationRecord> {
  const response = await apiClient.post<ConsultationRecord>('/api/v1/consultations/draft', payload);
  return response.data;
}

export async function finalizeConsultation(payload: ConsultationCreatePayload): Promise<ConsultationRecord> {
  const response = await apiClient.post<ConsultationRecord>('/api/v1/consultations/finalize', payload);
  return response.data;
}

export async function appendConsultationAddendum(
  consultationId: string,
  addendumNotes: string
): Promise<ConsultationRecord> {
  const response = await apiClient.post<ConsultationRecord>(
    `/api/v1/consultations/${consultationId}/addendum`,
    { addendum_notes: addendumNotes }
  );
  return response.data;
}

export async function getPatientMedicalHistory(patientId: string): Promise<PatientMedicalHistory> {
  const response = await apiClient.get<PatientMedicalHistory>(`/api/v1/consultations/patient/${patientId}/history`);
  return response.data;
}

export async function getDoctorCompletedConsultationsToday(
  doctorId: string
): Promise<DoctorCompletedConsultationItem[]> {
  const response = await apiClient.get<DoctorCompletedConsultationItem[]>(
    `/api/v1/consultations/doctor/${doctorId}/completed-today`
  );
  return response.data;
}

export async function getConsultationByToken(tokenId: string): Promise<ConsultationRecord | null> {
  const response = await apiClient.get<ConsultationRecord | null>(`/api/v1/consultations/token/${tokenId}`);
  return response.data;
}

export async function getConsultationDetail(consultationId: string): Promise<ConsultationRecord> {
  const response = await apiClient.get<ConsultationRecord>(`/api/v1/consultations/${consultationId}`);
  return response.data;
}

export async function getPrescriptionByRxNumber(rxNumber: string): Promise<PrescriptionRecord> {
  const response = await apiClient.get<PrescriptionRecord>(`/api/v1/prescriptions/${rxNumber}`);
  return response.data;
}
