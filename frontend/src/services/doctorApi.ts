/**
 * Doctor and Specialty Management API Client
 * Strictly typed interfaces matching backend Pydantic v2 schemas.
 */

import { apiClient } from './api';

export interface Specialty {
  id: string;
  clinic_id: string;
  name: string;
  code: string;
  description?: string;
  is_active: boolean;
  doctor_count: number;
}

export interface DoctorSpecialty {
  specialty_id: string;
  name: string;
  code: string;
  is_primary: boolean;
}

export interface DoctorSchedule {
  id: string;
  doctor_id: string;
  day_of_week: number;
  day_name: string;
  shift_name: string;
  start_time: string;
  end_time: string;
  slot_duration_mins: number;
  max_online_slots: number;
  max_walkin_slots: number;
  is_active: boolean;
}

export interface DoctorLeave {
  id: string;
  doctor_id: string;
  clinic_id: string;
  start_date: string;
  end_date: string;
  reason: string;
  leave_type: string;
  is_approved: boolean;
  created_at: string;
}

export interface DoctorSummary {
  id: string;
  full_name: string;
  qualification: string;
  room_number: string;
  consultation_fee: number;
  avg_consult_minutes: number;
  status: 'AVAILABLE' | 'ON_BREAK' | 'OFF_DUTY' | 'IN_CONSULTATION';
  is_active: boolean;
  is_available: boolean;
  primary_specialty?: DoctorSpecialty;
  specialties: DoctorSpecialty[];
  active_working_days: string[];
  leave_notice?: string | null;
}

export interface DoctorDetail {
  id: string;
  user_id: string;
  full_name: string;
  email?: string;
  phone: string;
  medical_reg_no: string;
  qualification: string;
  room_number: string;
  consultation_fee: number;
  avg_consult_minutes: number;
  status: 'AVAILABLE' | 'ON_BREAK' | 'OFF_DUTY' | 'IN_CONSULTATION';
  is_active: boolean;
  daily_token_limit: number;
  auto_call_next: boolean;
  buffer_minutes: number;
  specialties: DoctorSpecialty[];
  schedules: DoctorSchedule[];
  upcoming_leaves: DoctorLeave[];
  is_on_leave: boolean;
}

export interface TimeSlotItem {
  slot_start_time: string;
  slot_end_time: string;
  display_time: string;
  shift_name: string;
  is_available: boolean;
  unavailability_reason?: string | null;
}

export interface DoctorAvailableSlotsResponse {
  doctor_id: string;
  doctor_name: string;
  date: string;
  day_name: string;
  is_on_leave: boolean;
  leave_reason?: string | null;
  total_slots: number;
  available_slots: number;
  slots: TimeSlotItem[];
}

export interface CreateDoctorPayload {
  full_name: string;
  email?: string;
  phone: string;
  password: string;
  medical_reg_no: string;
  qualification: string;
  room_number: string;
  consultation_fee: number;
  avg_consult_minutes: number;
  primary_specialty_id: string;
  secondary_specialty_ids: string[];
  daily_token_limit: number;
  auto_call_next: boolean;
  buffer_minutes: number;
}

export interface UpdateDoctorPayload {
  full_name?: string;
  email?: string;
  phone?: string;
  qualification?: string;
  room_number?: string;
  consultation_fee?: number;
  avg_consult_minutes?: number;
  status?: string;
  is_active?: boolean;
  daily_token_limit?: number;
  auto_call_next?: boolean;
  buffer_minutes?: number;
}

export interface CreateSchedulePayload {
  day_of_week: number;
  shift_name: string;
  start_time: string;
  end_time: string;
  slot_duration_mins: number;
  max_online_slots: number;
  max_walkin_slots: number;
  is_active?: boolean;
}

export interface CreateLeavePayload {
  start_date: string;
  end_date: string;
  reason: string;
  leave_type: 'ANNUAL' | 'CASUAL' | 'SICK' | 'CONFERENCE';
}

export interface UpdateQueueSettingsPayload {
  daily_token_limit?: number;
  auto_call_next?: boolean;
  buffer_minutes?: number;
}

// ----------------------------------------------------------------------------
// API Service Methods
// ----------------------------------------------------------------------------

export const fetchSpecialties = async (isActiveOnly = false): Promise<Specialty[]> => {
  const res = await apiClient.get<Specialty[]>(`/api/v1/specialties?is_active_only=${isActiveOnly}`);
  return res.data;
};

export const createSpecialty = async (data: { name: string; code: string; description?: string }): Promise<Specialty> => {
  const res = await apiClient.post<Specialty>('/api/v1/specialties', data);
  return res.data;
};

export const fetchDoctors = async (params?: {
  specialty_id?: string;
  is_available_only?: boolean;
  search?: string;
}): Promise<DoctorSummary[]> => {
  const query = new URLSearchParams();
  if (params?.specialty_id) query.append('specialty_id', params.specialty_id);
  if (params?.is_available_only !== undefined) query.append('is_available_only', String(params.is_available_only));
  if (params?.search) query.append('search', params.search);

  const res = await apiClient.get<DoctorSummary[]>(`/api/v1/doctors?${query.toString()}`);
  return res.data;
};

export const fetchDoctorDetail = async (doctorId: string): Promise<DoctorDetail> => {
  const res = await apiClient.get<DoctorDetail>(`/api/v1/doctors/${doctorId}`);
  return res.data;
};

export const createDoctor = async (payload: CreateDoctorPayload): Promise<DoctorDetail> => {
  const res = await apiClient.post<DoctorDetail>('/api/v1/doctors', payload);
  return res.data;
};

export const updateDoctor = async (doctorId: string, payload: UpdateDoctorPayload): Promise<DoctorDetail> => {
  const res = await apiClient.patch<DoctorDetail>(`/api/v1/doctors/${doctorId}`, payload);
  return res.data;
};

export const updateDoctorStatus = async (doctorId: string, status: string): Promise<DoctorDetail> => {
  const res = await apiClient.patch<DoctorDetail>(`/api/v1/doctors/${doctorId}/status?status=${status}`);
  return res.data;
};

export const deactivateDoctor = async (doctorId: string): Promise<DoctorDetail> => {
  const res = await apiClient.patch<DoctorDetail>(`/api/v1/doctors/${doctorId}/deactivate`);
  return res.data;
};

export const activateDoctor = async (doctorId: string): Promise<DoctorDetail> => {
  const res = await apiClient.patch<DoctorDetail>(`/api/v1/doctors/${doctorId}/activate`);
  return res.data;
};

export const assignDoctorSpecialty = async (
  doctorId: string,
  specialtyId: string,
  isPrimary: boolean
): Promise<DoctorSpecialty> => {
  const res = await apiClient.post<DoctorSpecialty>(`/api/v1/doctors/${doctorId}/specialties`, {
    specialty_id: specialtyId,
    is_primary: isPrimary,
  });
  return res.data;
};

export const removeDoctorSpecialty = async (doctorId: string, specialtyId: string): Promise<void> => {
  await apiClient.delete(`/api/v1/doctors/${doctorId}/specialties/${specialtyId}`);
};

export const addDoctorSchedule = async (
  doctorId: string,
  payload: CreateSchedulePayload
): Promise<DoctorSchedule> => {
  const res = await apiClient.post<DoctorSchedule>(`/api/v1/doctors/${doctorId}/schedules`, payload);
  return res.data;
};

export const deleteDoctorSchedule = async (doctorId: string, scheduleId: string): Promise<void> => {
  await apiClient.delete(`/api/v1/doctors/${doctorId}/schedules/${scheduleId}`);
};

export const addDoctorLeave = async (
  doctorId: string,
  payload: CreateLeavePayload
): Promise<DoctorLeave> => {
  const res = await apiClient.post<DoctorLeave>(`/api/v1/doctors/${doctorId}/leaves`, payload);
  return res.data;
};

export const deleteDoctorLeave = async (doctorId: string, leaveId: string): Promise<void> => {
  await apiClient.delete(`/api/v1/doctors/${doctorId}/leaves/${leaveId}`);
};

export const updateQueueSettings = async (
  doctorId: string,
  payload: UpdateQueueSettingsPayload
): Promise<DoctorDetail> => {
  const res = await apiClient.patch<DoctorDetail>(`/api/v1/doctors/${doctorId}/queue-settings`, payload);
  return res.data;
};

export const fetchDoctorSlots = async (
  doctorId: string,
  dateStr: string
): Promise<DoctorAvailableSlotsResponse> => {
  const res = await apiClient.get<DoctorAvailableSlotsResponse>(
    `/api/v1/doctors/${doctorId}/slots?date=${dateStr}`
  );
  return res.data;
};
