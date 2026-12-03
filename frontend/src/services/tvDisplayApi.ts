/**
 * Waiting Room TV Display Configuration & Live Snapshot API Client
 * Supports Owner multi-TV setup, layout modes, visible doctor filters,
 * clinic announcements, and restricted TV_DISPLAY authentication.
 */

import { apiClient, ApiResponse } from './api';
import type { TVDisplaySnapshot } from './queueApi';

export type TVLayoutMode = 'SINGLE_DOCTOR' | 'TWO_DOCTORS' | 'MULTI_COLUMN';

export interface TVDisplayConfig {
  id: string;
  clinic_id: string;
  screen_code: string;
  display_name: string;
  layout_mode: TVLayoutMode;
  visible_doctor_ids: string[];
  announcement_text?: string | null;
  announcement_enabled: boolean;
  show_masked_patient_name: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface TVDisplayConfigCreatePayload {
  screen_code: string;
  display_name: string;
  layout_mode: TVLayoutMode;
  visible_doctor_ids: string[];
  announcement_text?: string | null;
  announcement_enabled: boolean;
  show_masked_patient_name: boolean;
  is_active?: boolean;
}

export interface TVDisplayConfigUpdatePayload {
  display_name?: string;
  layout_mode?: TVLayoutMode;
  visible_doctor_ids?: string[];
  announcement_text?: string | null;
  announcement_enabled?: boolean;
  show_masked_patient_name?: boolean;
  is_active?: boolean;
}

function unwrap<T>(res: ApiResponse<T>, fallbackMsg: string): T {
  if (res.data === undefined || res.data === null) {
    throw new Error(res.message || fallbackMsg);
  }
  return res.data;
}

export async function listTVDisplays(activeOnly = false): Promise<TVDisplayConfig[]> {
  const response = await apiClient.get<ApiResponse<TVDisplayConfig[]>>(
    `/api/v1/tv-displays?active_only=${activeOnly}`
  );
  return unwrap(response.data, 'Failed to fetch TV display screens');
}

export async function createTVDisplay(payload: TVDisplayConfigCreatePayload): Promise<TVDisplayConfig> {
  const response = await apiClient.post<ApiResponse<TVDisplayConfig>>('/api/v1/tv-displays', payload);
  return unwrap(response.data, 'Failed to create TV display screen');
}

export async function updateTVDisplay(
  displayId: string,
  payload: TVDisplayConfigUpdatePayload
): Promise<TVDisplayConfig> {
  const response = await apiClient.patch<ApiResponse<TVDisplayConfig>>(
    `/api/v1/tv-displays/${displayId}`,
    payload
  );
  return unwrap(response.data, 'Failed to update TV display screen');
}

export async function deleteTVDisplay(displayId: string): Promise<void> {
  await apiClient.delete(`/api/v1/tv-displays/${displayId}`);
}

export async function getLiveTVSnapshot(screenCode?: string): Promise<TVDisplaySnapshot> {
  const query = screenCode ? `?screen_code=${encodeURIComponent(screenCode)}` : '';
  const response = await apiClient.get<ApiResponse<TVDisplaySnapshot>>(`/api/v1/tv-displays/live${query}`);
  const raw = unwrap(response.data, 'Failed to load waiting room TV display');
  const normalizedDoctors = (raw.active_doctors || raw.queues || []).map((d) => ({
    ...d,
    now_serving: d.now_serving || d.current_serving || null,
    current_serving: d.current_serving || d.now_serving || null,
    next_tokens: (d.next_tokens || []).slice(0, 3),
  }));
  return {
    ...raw,
    active_doctors: normalizedDoctors,
    queues: normalizedDoctors,
  };
}
