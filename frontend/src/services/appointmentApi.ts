/**
 * Appointment Management API Service
 * Strictly typed interfaces and API functions for booking, listing,
 * arrival check-in, cancellation, rescheduling, and KPI summaries.
 */

import { apiClient } from './api';

export type AppointmentStatus =
  | 'PENDING'
  | 'CONFIRMED'
  | 'CHECKED_IN'
  | 'CANCELLED'
  | 'COMPLETED'
  | 'NO_SHOW';

export type AppointmentSource = 'ONLINE' | 'WALK_IN' | 'PHONE';

export interface AppointmentItem {
  id: string;
  clinic_id: string;
  doctor_id: string;
  doctor_name: string;
  doctor_specialty: string;
  doctor_room_number?: string | null;
  consultation_fee: number;
  patient_id: string;
  patient_uhid: string;
  patient_name: string;
  patient_phone: string;
  appointment_date: string;
  slot_start_time: string;
  slot_end_time: string;
  source: AppointmentSource;
  status: AppointmentStatus;
  reason?: string | null;
  cancellation_reason?: string | null;
  rescheduled_from_id?: string | null;
  checked_in_at?: string | null;
  token_id?: string | null;
  token_number?: number | null;
  display_token?: string | null;
  token_status?: string | null;
  is_arrived: boolean;
  created_at: string;
  updated_at: string;
}

export interface AppointmentCreatePayload {
  doctor_id: string;
  patient_id?: string | null;
  appointment_date: string;
  slot_start_time: string;
  slot_end_time: string;
  source?: AppointmentSource;
  reason?: string | null;

  // Optional guest/walk-in patient demographics
  patient_name?: string | null;
  patient_phone?: string | null;
  patient_gender?: string | null;
  patient_age?: number | null;
  patient_email?: string | null;
  patient_address?: string | null;
}

export interface AppointmentReschedulePayload {
  new_appointment_date: string;
  new_slot_start_time: string;
  new_slot_end_time: string;
  reschedule_reason: string;
}

export interface AppointmentCancelPayload {
  cancellation_reason: string;
}

export interface AppointmentCheckInPayload {
  is_priority?: boolean;
  priority_reason?: string | null;
}

export interface AppointmentSummaryData {
  target_date: string;
  total_appointments: number;
  confirmed: number;
  checked_in: number;
  pending: number;
  completed: number;
  cancelled: number;
  no_show: number;
}

export interface AppointmentFilterParams {
  target_date?: string;
  doctor_id?: string;
  patient_id?: string;
  status?: string;
  q?: string;
}

function ensureOnlineForMutation(action: string): void {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    throw new Error(`Network offline. Cannot ${action} without server verification.`);
  }
}

/**
 * Book a new consultation appointment
 */
export async function bookAppointment(payload: AppointmentCreatePayload): Promise<AppointmentItem> {
  ensureOnlineForMutation('confirm appointment');
  const response = await apiClient.post<{ data: AppointmentItem }>('/api/v1/appointments', payload);
  return response.data.data;
}

/**
 * List appointments with filtering (receptionist desk)
 */
export async function listAppointments(filters: AppointmentFilterParams = {}): Promise<AppointmentItem[]> {
  const params = new URLSearchParams();
  if (filters.target_date) params.append('target_date', filters.target_date);
  if (filters.doctor_id) params.append('doctor_id', filters.doctor_id);
  if (filters.patient_id) params.append('patient_id', filters.patient_id);
  if (filters.status && filters.status !== 'ALL') params.append('status', filters.status);
  if (filters.q) params.append('q', filters.q);

  const response = await apiClient.get<{ data: AppointmentItem[] }>(`/api/v1/appointments?${params.toString()}`);
  return response.data.data;
}

/**
 * Retrieve KPI summary for appointments on a date
 */
export async function getAppointmentSummary(targetDate?: string): Promise<AppointmentSummaryData> {
  const url = targetDate ? `/api/v1/appointments/summary?target_date=${targetDate}` : '/api/v1/appointments/summary';
  const response = await apiClient.get<{ data: AppointmentSummaryData }>(url);
  return response.data.data;
}

/**
 * Retrieve current logged-in patient's appointments
 */
export async function getMyAppointments(): Promise<AppointmentItem[]> {
  const response = await apiClient.get<{ data: AppointmentItem[] }>('/api/v1/appointments/my');
  return response.data.data;
}

/**
 * Retrieve single appointment details
 */
export async function getAppointment(id: string): Promise<AppointmentItem> {
  const response = await apiClient.get<{ data: AppointmentItem }>(`/api/v1/appointments/${id}`);
  return response.data.data;
}

/**
 * Reception arrival check-in
 */
export async function checkInAppointment(
  id: string,
  payload: AppointmentCheckInPayload = {}
): Promise<AppointmentItem> {
  ensureOnlineForMutation('check in appointment');
  const response = await apiClient.post<{ data: AppointmentItem }>(`/api/v1/appointments/${id}/check-in`, payload);
  return response.data.data;
}

/**
 * Cancel an appointment
 */
export async function cancelAppointment(
  id: string,
  payload: AppointmentCancelPayload
): Promise<AppointmentItem> {
  ensureOnlineForMutation('cancel appointment');
  const response = await apiClient.patch<{ data: AppointmentItem }>(`/api/v1/appointments/${id}/cancel`, payload);
  return response.data.data;
}

/**
 * Reschedule an appointment
 */
export async function rescheduleAppointment(
  id: string,
  payload: AppointmentReschedulePayload
): Promise<AppointmentItem> {
  ensureOnlineForMutation('reschedule appointment');
  const response = await apiClient.post<{ data: AppointmentItem }>(`/api/v1/appointments/${id}/reschedule`, payload);
  return response.data.data;
}

/**
 * Mark an appointment as NO_SHOW
 */
export async function markNoShow(id: string): Promise<AppointmentItem> {
  const response = await apiClient.post<{ data: AppointmentItem }>(`/api/v1/appointments/${id}/no-show`, {});
  return response.data.data;
}

