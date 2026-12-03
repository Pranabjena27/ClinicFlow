/**
 * Patient Management API Service
 * Strictly typed interfaces matching backend schemas for MPI, demographics,
 * duplicate detection, record correction audit history, and patient histories.
 */

import { apiClient } from './api';

export interface PatientSummary {
  id: string;
  uhid: string;
  full_name: string;
  gender: string;
  date_of_birth?: string | null;
  age_years?: number | null;
  phone: string;
  email?: string | null;
  address?: string | null;
  status: 'ACTIVE' | 'INACTIVE' | 'SUSPENDED';
  created_at: string;
}

export interface PatientDetail {
  id: string;
  clinic_id: string;
  uhid: string;
  user_id?: string | null;
  full_name: string;
  gender: string;
  date_of_birth?: string | null;
  age_years?: number | null;
  phone: string;
  email?: string | null;
  address?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  blood_group?: string | null;
  known_allergies?: string | null;
  status: 'ACTIVE' | 'INACTIVE' | 'SUSPENDED';
  created_at: string;
  updated_at: string;
}

export interface PatientCreatePayload {
  full_name: string;
  gender: string;
  date_of_birth?: string | null;
  age_years?: number | null;
  phone: string;
  email?: string | null;
  address?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  blood_group?: string | null;
  known_allergies?: string | null;
  consent_granted?: boolean;
}

export interface PatientUpdatePayload {
  full_name?: string;
  gender?: string;
  date_of_birth?: string | null;
  age_years?: number | null;
  phone?: string;
  email?: string | null;
  address?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  blood_group?: string | null;
  known_allergies?: string | null;
  status?: string;
  correction_reason?: string;
}

export interface PatientCorrectionItem {
  id: string;
  patient_id: string;
  changed_by_user_id: string;
  changed_by_name: string;
  field_name: string;
  old_value?: string | null;
  new_value?: string | null;
  reason?: string | null;
  created_at: string;
}

export interface DuplicateCheckPayload {
  phone: string;
  full_name: string;
  date_of_birth?: string | null;
}

export interface PotentialDuplicateItem {
  patient_id: string;
  uhid: string;
  full_name: string;
  phone: string;
  gender: string;
  date_of_birth?: string | null;
  age_years?: number | null;
  match_level: 'EXACT_MATCH' | 'SAME_PHONE_DIFFERENT_NAME' | 'SAME_NAME_AND_DOB';
  match_reason: string;
}

export interface DuplicateCheckResponse {
  is_duplicate_suspected: boolean;
  potential_duplicates: PotentialDuplicateItem[];
}

export interface PatientAppointmentItem {
  id: string;
  appointment_date: string;
  slot_start_time: string;
  slot_end_time: string;
  doctor_id: string;
  doctor_name: string;
  specialty_name: string;
  source: string;
  status: string;
  reason?: string | null;
}

export interface PatientConsultationItem {
  id: string;
  consultation_date: string;
  doctor_id: string;
  doctor_name: string;
  specialty_name: string;
  chief_complaint: string;
  diagnosis_summary?: string | null;
  prescription_id?: string | null;
  is_finalized: boolean;
}

// ----------------------------------------------------------------------------
// API Client Functions
// ----------------------------------------------------------------------------

export const searchPatients = async (params?: {
  query?: string;
  phone?: string;
  uhid?: string;
  name?: string;
  status?: string;
  limit?: number;
}): Promise<PatientSummary[]> => {
  const query = new URLSearchParams();
  if (params?.query) query.append('query', params.query);
  if (params?.phone) query.append('phone', params.phone);
  if (params?.uhid) query.append('uhid', params.uhid);
  if (params?.name) query.append('name', params.name);
  if (params?.status) query.append('status', params.status);
  if (params?.limit) query.append('limit', String(params.limit));

  const res = await apiClient.get<PatientSummary[]>(`/api/v1/patients?${query.toString()}`);
  return res.data;
};

export const getPatientProfile = async (patientId: string): Promise<PatientDetail> => {
  const res = await apiClient.get<PatientDetail>(`/api/v1/patients/${patientId}`);
  return res.data;
};

export const registerPatient = async (payload: PatientCreatePayload): Promise<PatientDetail> => {
  const res = await apiClient.post<PatientDetail>('/api/v1/patients', payload);
  return res.data;
};

export const updatePatientProfile = async (
  patientId: string,
  payload: PatientUpdatePayload
): Promise<PatientDetail> => {
  const res = await apiClient.patch<PatientDetail>(`/api/v1/patients/${patientId}`, payload);
  return res.data;
};

export const checkDuplicates = async (
  payload: DuplicateCheckPayload
): Promise<DuplicateCheckResponse> => {
  const res = await apiClient.post<DuplicateCheckResponse>('/api/v1/patients/check-duplicates', payload);
  return res.data;
};

export const getPatientCorrections = async (
  patientId: string
): Promise<PatientCorrectionItem[]> => {
  const res = await apiClient.get<PatientCorrectionItem[]>(`/api/v1/patients/${patientId}/corrections`);
  return res.data;
};

export const getPatientAppointments = async (
  patientId: string
): Promise<PatientAppointmentItem[]> => {
  const res = await apiClient.get<PatientAppointmentItem[]>(`/api/v1/patients/${patientId}/appointments`);
  return res.data;
};

export const getPatientConsultations = async (
  patientId: string
): Promise<PatientConsultationItem[]> => {
  const res = await apiClient.get<PatientConsultationItem[]>(`/api/v1/patients/${patientId}/consultations`);
  return res.data;
};

