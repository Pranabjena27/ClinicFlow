/**
 * Authentication & Session API Client
 * Uses HttpOnly Secure Cookies exclusively (Zero LocalStorage Rule 2.1).
 */

import { apiClient, ApiResponse } from './api';

export interface UserProfile {
  id: string;
  full_name: string;
  email?: string | null;
  phone: string;
  role: 'OWNER' | 'DOCTOR' | 'RECEPTIONIST' | 'NURSE' | 'PATIENT' | 'TV_DISPLAY' | 'SYSTEM_ADMIN' | string;
  clinic_id: string;
  clinic_name: string;
  doctor_id?: string | null;
  patient_id?: string | null;
  patient_uhid?: string | null;
  is_active: boolean;
  permissions: string[];
}

export interface PatientSelfRegisterPayload {
  full_name: string;
  gender: 'MALE' | 'FEMALE' | 'OTHER';
  phone: string;
  password: string;
  age_years?: number;
  email?: string;
  address?: string;
  blood_group?: string;
  known_allergies?: string;
}

export interface PatientRegistrationResult {
  user_id: string;
  patient_id: string;
  uhid: string;
  full_name: string;
}

export interface TokenSessionData {
  token_type: string;
  expires_in_minutes: number;
  user: UserProfile;
  clinic_id: string;
  message: string;
}

export async function registerPatientAccount(
  payload: PatientSelfRegisterPayload
): Promise<PatientRegistrationResult> {
  const response = await apiClient.post<ApiResponse<PatientRegistrationResult>>(
    '/api/v1/auth/register-patient',
    payload
  );
  if (!response.data.data?.patient_id) {
    throw new Error(response.data.message || 'Patient registration failed');
  }
  return response.data.data;
}

export async function login(identifier: string, password: string): Promise<UserProfile> {
  const response = await apiClient.post<ApiResponse<TokenSessionData>>('/api/v1/auth/login', {
    identifier,
    password,
  });
  if (!response.data.data?.user) {
    throw new Error(response.data.message || 'Login failed');
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event('clinicflow-auth-changed'));
  }
  return response.data.data.user;
}

export async function logout(): Promise<void> {
  await apiClient.post('/api/v1/auth/logout', {});
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event('clinicflow-auth-changed'));
  }
}

export async function fetchCurrentUser(): Promise<UserProfile | null> {
  try {
    const response = await apiClient.get<
      ApiResponse<{ authenticated: boolean; user: UserProfile | null }>
    >('/api/v1/auth/session');
    return response.data.data?.authenticated ? response.data.data.user : null;
  } catch {
    return null;
  }
}
