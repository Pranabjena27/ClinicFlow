/**
 * ClinicFlow Owner Administration & Operational Reporting API Client
 * Strictly typed interfaces matching FastAPI Pydantic v2 schemas.
 */

import { apiClient, ApiResponse } from './api';

export type ReportPeriod = 'DAILY' | 'WEEKLY' | 'MONTHLY';

export interface ReportStatusCounts {
  total_appointments: number;
  online_appointments: number;
  walkin_patients: number;
  booked_count: number;
  total_checked_in: number;
  active_checked_in: number;
  completed_consultations: number;
  pending_patients: number;
  cancelled_appointments: number;
  no_show_patients: number;
}

export interface DoctorReportRow {
  doctor_id: string;
  doctor_name: string;
  specialty: string;
  room_number: string;
  total_appointments: number;
  online_appointments: number;
  walkin_patients: number;
  booked_count: number;
  total_checked_in: number;
  completed_consultations: number;
  pending_patients: number;
  cancelled_appointments: number;
  no_show_patients: number;
  avg_waiting_minutes: number;
  wait_sample_count: number;
  avg_consultation_minutes: number;
  consultation_sample_count: number;
}

export interface DailyReportTrendRow {
  report_date: string;
  total_appointments: number;
  online_appointments: number;
  walkin_patients: number;
  total_checked_in: number;
  completed_consultations: number;
  pending_patients: number;
  cancelled_appointments: number;
  no_show_patients: number;
}

export interface OwnerOperationalReport {
  clinic_id: string;
  clinic_name: string;
  period: ReportPeriod;
  target_date: string;
  start_date: string;
  end_date: string;
  doctor_id?: string | null;
  generated_at_ist: string;
  summary: ReportStatusCounts;
  avg_waiting_minutes: number;
  wait_sample_count: number;
  avg_consultation_minutes: number;
  consultation_sample_count: number;
  doctor_breakdown: DoctorReportRow[];
  daily_breakdown: DailyReportTrendRow[];
}

export interface ClinicProfile {
  clinic_id: string;
  name: string;
  registration_number: string;
  phone: string;
  email: string;
  address: string;
  city: string;
  state: string;
  pincode: string;
  timezone: string;
  opening_time: string;
  closing_time: string;
  working_days: string[];
}

export type ClinicProfileUpdatePayload = Partial<Omit<ClinicProfile, 'clinic_id' | 'registration_number' | 'timezone'>>;

export interface ClinicOperationalSettings {
  clinic_id: string;
  daily_walkin_cutoff_time: string | null;
  online_appointment_grace_minutes: number;
  default_queue_ordering_policy: string;
  skipped_patient_return_policy: string;
  max_advance_booking_days: number;
  default_online_slots_per_shift: number;
  default_walkin_slots_per_shift: number;
  allow_same_day_online_booking: boolean;
  max_appointments_per_patient_per_day: number;
  default_language: 'en' | 'hi' | 'or' | string;
  supported_languages: string[];
  enable_audio_chime: boolean;
  audio_languages: string[];
  waiting_room_refresh_seconds: number;
  waiting_room_show_next_count: number;
  waiting_room_mask_patient_names: boolean;
  notify_sms_enabled: boolean;
  notify_whatsapp_enabled: boolean;
  notify_email_enabled: boolean;
  notify_on_appointment_confirm: boolean;
  notify_on_token_issued: boolean;
  notify_near_turn_threshold: number;
}

export type ClinicSettingsUpdatePayload = Partial<Omit<ClinicOperationalSettings, 'clinic_id'>>;

export interface OwnerFullSettings {
  clinic_profile: ClinicProfile;
  settings: ClinicOperationalSettings;
}

export interface StaffAccount {
  id: string;
  clinic_id: string;
  full_name: string;
  email?: string | null;
  phone: string;
  role: 'RECEPTIONIST' | 'NURSE' | 'TV_DISPLAY' | 'ADMIN' | 'OWNER' | string;
  is_active: boolean;
  last_login_at?: string | null;
  created_at: string;
}

export interface StaffCreatePayload {
  full_name: string;
  email?: string;
  phone: string;
  password: string;
  role: 'RECEPTIONIST' | 'NURSE' | 'TV_DISPLAY' | 'ADMIN';
}

export interface StaffUpdatePayload {
  full_name?: string;
  email?: string | null;
  phone?: string;
  is_active?: boolean;
}

export async function fetchOperationalReport(params: {
  period: ReportPeriod;
  target_date: string;
  doctor_id?: string;
}): Promise<OwnerOperationalReport> {
  const res = await apiClient.get<ApiResponse<OwnerOperationalReport>>('/api/v1/owner/reports', {
    params: {
      period: params.period,
      target_date: params.target_date,
      doctor_id: params.doctor_id || undefined,
    },
  });
  if (!res.data.data) {
    throw new Error(res.data.message || 'Failed to generate operational report');
  }
  return res.data.data;
}

export async function downloadOperationalReport(params: {
  period: ReportPeriod;
  target_date: string;
  doctor_id?: string;
  export_format: 'csv' | 'json';
}): Promise<{ blob: Blob; filename: string }> {
  const res = await apiClient.get<Blob>('/api/v1/owner/reports/export', {
    params: {
      period: params.period,
      target_date: params.target_date,
      doctor_id: params.doctor_id || undefined,
      export_format: params.export_format,
    },
    responseType: 'blob',
  });
  const filename = `clinicflow-${params.period.toLowerCase()}-report-${params.target_date}.${params.export_format}`;
  return { blob: res.data, filename };
}

export async function fetchOwnerSettings(): Promise<OwnerFullSettings> {
  const res = await apiClient.get<ApiResponse<OwnerFullSettings>>('/api/v1/owner/settings');
  if (!res.data.data) {
    throw new Error(res.data.message || 'Failed to retrieve clinic settings');
  }
  return res.data.data;
}

export async function updateClinicProfile(payload: ClinicProfileUpdatePayload): Promise<ClinicProfile> {
  const res = await apiClient.patch<ApiResponse<ClinicProfile>>('/api/v1/owner/clinic-profile', payload);
  if (!res.data.data) {
    throw new Error(res.data.message || 'Failed to update clinic profile');
  }
  return res.data.data;
}

export async function updateClinicSettings(payload: ClinicSettingsUpdatePayload): Promise<ClinicOperationalSettings> {
  const res = await apiClient.patch<ApiResponse<ClinicOperationalSettings>>('/api/v1/owner/settings', payload);
  if (!res.data.data) {
    throw new Error(res.data.message || 'Failed to save settings');
  }
  return res.data.data;
}

export async function fetchStaffAccounts(role?: string): Promise<StaffAccount[]> {
  const res = await apiClient.get<ApiResponse<StaffAccount[]>>('/api/v1/owner/staff', {
    params: role ? { role } : undefined,
  });
  return res.data.data || [];
}

export async function createStaffAccount(payload: StaffCreatePayload): Promise<StaffAccount> {
  const res = await apiClient.post<ApiResponse<StaffAccount>>('/api/v1/owner/staff', payload);
  if (!res.data.data) {
    throw new Error(res.data.message || 'Failed to create staff account');
  }
  return res.data.data;
}

export async function updateStaffAccount(userId: string, payload: StaffUpdatePayload): Promise<StaffAccount> {
  const res = await apiClient.patch<ApiResponse<StaffAccount>>(`/api/v1/owner/staff/${userId}`, payload);
  if (!res.data.data) {
    throw new Error(res.data.message || 'Failed to update staff account');
  }
  return res.data.data;
}
