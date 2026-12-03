/**
 * Authoritative Queue Management & Token Generation API Service
 * Strictly aligned with backend `/api/v1/queues` routes and `UnifiedResponse<T>` envelope.
 */

import { apiClient, ApiResponse, buildWebSocketUrl } from './api';

export type TokenStatus =
  | 'RESERVED'
  | 'BOOKED'
  | 'CHECKED_IN'
  | 'WAITING'
  | 'CALLED'
  | 'IN_CONSULTATION'
  | 'COMPLETED'
  | 'SKIPPED'
  | 'CANCELLED'
  | 'NO_SHOW'
  | 'ON_HOLD';

export type QueueOrderingPolicy =
  | 'APPOINTMENT_TIME_FIRST'
  | 'CHECKED_IN_FIFO'
  | 'TOKEN_NUMBER_SEQUENCE';

export type SkippedReturnPolicy =
  | 'NEXT_IN_LINE'
  | 'AFTER_2_PATIENTS'
  | 'END_OF_QUEUE'
  | 'MANUAL';

export interface QueueTokenResponse {
  id: string;
  token_sequence_id: string;
  clinic_id: string;
  doctor_id: string;
  doctor_name: string;
  doctor_specialty?: string | null;
  room_number?: string | null;
  patient_id: string;
  patient_name: string;
  patient_uhid: string;
  patient_phone: string;
  appointment_id?: string | null;
  scheduled_slot_time?: string | null;
  token_number: number;
  display_token: string;
  source: string;
  is_arrived: boolean;
  status: TokenStatus;
  is_priority: boolean;
  priority_reason?: string | null;
  call_count: number;
  checked_in_at?: string | null;
  called_at?: string | null;
  consultation_start_at?: string | null;
  consultation_end_at?: string | null;
  skipped_at?: string | null;
  skip_reason?: string | null;
  returned_at?: string | null;
  estimated_wait_minutes: number;
  created_at: string;
}

export interface DoctorQueueSnapshot {
  doctor_id: string;
  doctor_name: string;
  specialty?: string | null;
  cabin_number: string;
  room_number?: string | null;
  sequence_date: string;
  queue_date?: string;
  is_paused: boolean;
  paused_reason?: string | null;
  total_assigned_tokens: number;
  ordering_policy: QueueOrderingPolicy;
  current_serving?: QueueTokenResponse | null;
  waiting_queue: QueueTokenResponse[];
  on_hold_queue: QueueTokenResponse[];
  skipped_queue: QueueTokenResponse[];
  completed_count: number;
}

export interface TVDisplayTokenItem {
  token_number: number;
  display_token: string;
  patient_name_masked?: string | null;
  status: TokenStatus;
  is_priority: boolean;
  call_count: number;
  called_at?: string | null;
  room_number?: string;
  doctor_name?: string;
  specialty?: string;
}

export interface TVDisplayDoctorQueue {
  doctor_id: string;
  doctor_name: string;
  specialty: string;
  room_number: string;
  status: string;
  is_paused: boolean;
  paused_reason?: string | null;
  current_serving?: TVDisplayTokenItem | null;
  now_serving?: TVDisplayTokenItem | null;
  next_tokens: TVDisplayTokenItem[];
  skipped_tokens: TVDisplayTokenItem[];
  waiting_count: number;
  estimated_wait_minutes?: number;
}

export interface TVDisplaySnapshot {
  clinic_id: string;
  clinic_name: string;
  sequence_date: string;
  timestamp: string;
  screen_code?: string | null;
  display_name?: string | null;
  layout_mode?: 'SINGLE_DOCTOR' | 'TWO_DOCTORS' | 'MULTI_COLUMN' | string;
  announcement_text?: string | null;
  announcement_enabled?: boolean;
  show_masked_patient_name?: boolean;
  server_time?: string;
  timezone?: string;
  queues: TVDisplayDoctorQueue[];
  active_doctors?: TVDisplayDoctorQueue[];
  recent_calls?: TVDisplayTokenItem[];
}

export interface WalkInTokenCreate {
  patient_id: string;
  doctor_id: string;
  visit_reason?: string | null;
  is_priority?: boolean;
  priority_reason?: string | null;
}

export interface QueuePolicyResponse {
  clinic_id: string;
  default_queue_ordering_policy: QueueOrderingPolicy;
  skipped_patient_return_policy: SkippedReturnPolicy;
}

export interface QueueWebSocketFrame {
  event?: string;
  type?: string;
  clinic_id?: string;
  timestamp?: string;
  data?: {
    doctor_id?: string;
    display_token?: string;
    room_number?: string;
    doctor_name?: string;
    announcements?: Record<string, string>;
    speech_announcement?: Record<string, string>;
    [key: string]: unknown;
  };
}

function unwrap<T>(res: ApiResponse<T>, fallbackMsg: string): T {
  if (!res.data) {
    throw new Error(res.message || fallbackMsg);
  }
  return res.data;
}

/**
 * Generates walk-in token and checks patient into daily queue
 */
export async function issueWalkInToken(payload: WalkInTokenCreate): Promise<QueueTokenResponse> {
  const response = await apiClient.post<ApiResponse<QueueTokenResponse>>('/api/v1/queues/token/walk-in', payload);
  return unwrap(response.data, 'Failed to issue walk-in token');
}

/**
 * Doctor advances queue: calls next patient with trilingual audio
 */
export async function callNextPatient(doctorId: string): Promise<QueueTokenResponse> {
  const response = await apiClient.post<ApiResponse<QueueTokenResponse>>(
    `/api/v1/queues/doctor/${doctorId}/call-next`,
    {}
  );
  return unwrap(response.data, 'Failed to call next patient');
}

/**
 * Re-announces/recalls currently called patient
 */
export async function recallPatient(tokenId: string): Promise<QueueTokenResponse> {
  const response = await apiClient.post<ApiResponse<QueueTokenResponse>>(`/api/v1/queues/token/${tokenId}/recall`, {});
  return unwrap(response.data, 'Failed to recall patient');
}

/**
 * Transitions patient from CALLED to IN_CONSULTATION
 */
export async function startConsultation(tokenId: string): Promise<QueueTokenResponse> {
  const response = await apiClient.post<ApiResponse<QueueTokenResponse>>(`/api/v1/queues/token/${tokenId}/start`, {});
  return unwrap(response.data, 'Failed to start consultation');
}

/**
 * Completes consultation
 */
export async function completeConsultation(tokenId: string): Promise<QueueTokenResponse> {
  const response = await apiClient.post<ApiResponse<QueueTokenResponse>>(
    `/api/v1/queues/token/${tokenId}/complete`,
    {}
  );
  return unwrap(response.data, 'Failed to complete consultation');
}

/**
 * Doctor skips absent patient
 */
export async function skipPatient(tokenId: string, reason?: string): Promise<QueueTokenResponse> {
  const response = await apiClient.post<ApiResponse<QueueTokenResponse>>(`/api/v1/queues/token/${tokenId}/skip`, {
    reason: reason || 'Patient not present when called',
  });
  return unwrap(response.data, 'Failed to skip patient');
}

/**
 * Returns a skipped patient into active queue following clinic return policy
 */
export async function returnSkippedPatient(tokenId: string, notes?: string): Promise<QueueTokenResponse> {
  const response = await apiClient.post<ApiResponse<QueueTokenResponse>>(`/api/v1/queues/token/${tokenId}/return`, {
    notes: notes || 'Patient reported back to front desk',
  });
  return unwrap(response.data, 'Failed to return patient to queue');
}

/**
 * Places token on hold (awaiting lab/investigation reports)
 */
export async function holdPatient(tokenId: string, holdReason?: string): Promise<QueueTokenResponse> {
  const response = await apiClient.post<ApiResponse<QueueTokenResponse>>(`/api/v1/queues/token/${tokenId}/hold`, {
    hold_reason: holdReason || 'Awaiting diagnostic investigation',
  });
  return unwrap(response.data, 'Failed to place patient on hold');
}

/**
 * Cancels a token (token number is never reused)
 */
export async function cancelToken(tokenId: string, reason: string): Promise<QueueTokenResponse> {
  const response = await apiClient.post<ApiResponse<QueueTokenResponse>>(`/api/v1/queues/token/${tokenId}/cancel`, {
    cancellation_reason: reason,
  });
  return unwrap(response.data, 'Failed to cancel token');
}

/**
 * Marks token as NO_SHOW
 */
export async function markNoShow(tokenId: string): Promise<QueueTokenResponse> {
  const response = await apiClient.post<ApiResponse<QueueTokenResponse>>(`/api/v1/queues/token/${tokenId}/no-show`, {});
  return unwrap(response.data, 'Failed to mark no-show');
}

/**
 * Sets emergency priority override with audit rationale
 */
export async function setTokenPriority(
  tokenId: string,
  isPriority: boolean,
  reason?: string
): Promise<QueueTokenResponse> {
  const response = await apiClient.post<ApiResponse<QueueTokenResponse>>(
    `/api/v1/queues/token/${tokenId}/priority`,
    {
      is_priority: isPriority,
      priority_reason: reason || (isPriority ? 'Clinical emergency priority' : 'Returned to standard priority'),
    }
  );
  return unwrap(response.data, 'Failed to update priority');
}

/**
 * Doctor desk pauses queue
 */
export async function pauseQueue(
  doctorId: string,
  reason?: string
): Promise<{ is_paused: boolean; paused_reason?: string }> {
  const response = await apiClient.post<ApiResponse<{ is_paused: boolean; paused_reason?: string }>>(
    `/api/v1/queues/doctor/${doctorId}/pause`,
    { paused_reason: reason || 'Doctor stepped out briefly' }
  );
  return unwrap(response.data, 'Failed to pause queue');
}

/**
 * Doctor desk resumes queue
 */
export async function resumeQueue(doctorId: string): Promise<{ is_paused: boolean }> {
  const response = await apiClient.post<ApiResponse<{ is_paused: boolean }>>(
    `/api/v1/queues/doctor/${doctorId}/resume`,
    {}
  );
  return unwrap(response.data, 'Failed to resume queue');
}

/**
 * Retrieves comprehensive queue snapshot for a doctor's desk
 */
export async function getDoctorQueueSnapshot(doctorId: string, targetDate?: string): Promise<DoctorQueueSnapshot> {
  const url = targetDate ? `/api/v1/queues/doctor/${doctorId}?date=${targetDate}` : `/api/v1/queues/doctor/${doctorId}`;
  const response = await apiClient.get<ApiResponse<DoctorQueueSnapshot>>(url);
  const snap = unwrap(response.data, 'Failed to load doctor queue');
  return {
    ...snap,
    room_number: snap.room_number || snap.cabin_number,
    queue_date: snap.queue_date || snap.sequence_date,
  };
}

/**
 * Retrieves full-screen TV waiting room display snapshot with PHI masking
 */
export async function getTVDisplaySnapshot(clinicId?: string, screenCode?: string): Promise<TVDisplaySnapshot> {
  const params = new URLSearchParams();
  if (clinicId) params.set('clinic_id', clinicId);
  if (screenCode) params.set('screen_code', screenCode);
  const qs = params.toString();
  const url = qs ? `/api/v1/queues/tv-display?${qs}` : '/api/v1/queues/tv-display';
  const response = await apiClient.get<ApiResponse<TVDisplaySnapshot>>(url);
  const raw = unwrap(response.data, 'Failed to load TV display snapshot');
  const normalizedDoctors = (raw.active_doctors || raw.queues || []).map((d) => ({
    ...d,
    now_serving: d.now_serving || d.current_serving || null,
    next_tokens: (d.next_tokens || []).slice(0, 3),
  }));
  return {
    ...raw,
    active_doctors: normalizedDoctors,
    queues: normalizedDoctors,
  };
}

/**
 * Retrieves clinic queue ordering policy
 */
export async function getQueuePolicy(): Promise<QueuePolicyResponse> {
  const response = await apiClient.get<ApiResponse<QueuePolicyResponse>>('/api/v1/queues/policy');
  return unwrap(response.data, 'Failed to fetch queue policy');
}

/**
 * Updates clinic queue ordering policy
 */
export async function updateQueuePolicy(
  policy: QueueOrderingPolicy,
  returnPolicy?: SkippedReturnPolicy
): Promise<QueuePolicyResponse> {
  const response = await apiClient.patch<ApiResponse<QueuePolicyResponse>>('/api/v1/queues/policy', {
    default_queue_ordering_policy: policy,
    skipped_patient_return_policy: returnPolicy || 'NEXT_IN_LINE',
  });
  return unwrap(response.data, 'Failed to update queue policy');
}

export interface PatientLiveQueueItem {
  token_id: string;
  appointment_id?: string | null;
  doctor_id: string;
  doctor_name: string;
  doctor_specialty?: string | null;
  cabin_number: string;
  display_token: string;
  token_number: number;
  token_status: TokenStatus | string;
  appointment_status?: string | null;
  scheduled_slot_time?: string | null;
  is_priority: boolean;
  is_arrived: boolean;
  current_serving_token?: string | null;
  patients_ahead: number;
  estimated_wait_minutes: number;
  is_queue_paused: boolean;
  paused_reason?: string | null;
  sequence_date: string;
}

/**
 * Privacy-safe live queue tracker strictly for the authenticated patient's own tokens.
 */
export async function getMyQueueStatus(): Promise<PatientLiveQueueItem[]> {
  const response = await apiClient.get<ApiResponse<PatientLiveQueueItem[]>>('/api/v1/queues/my-status');
  return unwrap(response.data, 'Failed to fetch live queue status');
}

export interface QueueWebSocketHandle {
  readonly readyState: number;
  close(): void;
}

export interface WebSocketTicketData {
  ticket: string;
  expires_in_seconds: number;
}

/**
 * Obtains a short-lived single-use opaque WebSocket handshake ticket over authenticated HTTP.
 * Never embeds JWT access tokens in WebSocket URLs.
 */
export async function issueWebSocketTicket(
  clinicId: string,
  channel: 'tv' | 'doctor' | 'reception' | 'patient' | 'all'
): Promise<string> {
  const response = await apiClient.post<ApiResponse<WebSocketTicketData>>('/api/v1/queues/ws-ticket', {
    clinic_id: clinicId && clinicId !== 'default' ? clinicId : undefined,
    channel,
  });
  return unwrap(response.data, 'Failed to issue WebSocket ticket').ticket;
}

/**
 * WebSocket connection helper using short-lived single-use tickets, automatic snapshot
 * recovery on connect/reconnect, and backoff reconnect for non-intentional drops.
 */
export function createQueueWebSocket(
  clinicId: string,
  channel: 'tv' | 'doctor' | 'reception' | 'patient' | 'all' = 'all',
  onMessage: (data: QueueWebSocketFrame) => void,
  onOpen?: () => void,
  onClose?: () => void,
  screenCode?: string
): QueueWebSocketHandle {
  let activeSocket: WebSocket | null = null;
  let heartbeatInterval: ReturnType<typeof setInterval> | null = null;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  let closedByCaller = false;
  let reconnectAttempts = 0;

  const clearTimers = () => {
    if (heartbeatInterval) {
      clearInterval(heartbeatInterval);
      heartbeatInterval = null;
    }
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
  };

  const scheduleInternalReconnect = () => {
    if (closedByCaller || onClose) return;
    reconnectAttempts += 1;
    const delayMs = Math.min(15000, 1000 * Math.pow(2, Math.min(reconnectAttempts - 1, 4)));
    reconnectTimer = setTimeout(() => {
      void connectWithFreshTicket();
    }, delayMs);
  };

  const connectWithFreshTicket = async () => {
    if (closedByCaller) return;
    let ticket: string | null = null;
    try {
      ticket = await issueWebSocketTicket(clinicId, channel);
    } catch {
      if (closedByCaller) return;
      if (onClose) {
        onClose();
      } else {
        scheduleInternalReconnect();
      }
      return;
    }

    if (closedByCaller) return;

    const params = new URLSearchParams();
    if (clinicId && clinicId !== 'default') params.set('clinic_id', clinicId);
    params.set('channel', channel);
    if (screenCode) params.set('screen_code', screenCode);
    if (ticket) params.set('ticket', ticket);
    const wsUrl = buildWebSocketUrl(`/api/v1/ws/queue?${params.toString()}`);

    const ws = new WebSocket(wsUrl);
    activeSocket = ws;

    ws.onopen = () => {
      if (closedByCaller) {
        ws.close();
        return;
      }
      reconnectAttempts = 0;
      if (onOpen) onOpen();
      heartbeatInterval = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: 'PING' }));
        } else if (heartbeatInterval) {
          clearInterval(heartbeatInterval);
          heartbeatInterval = null;
        }
      }, 30000);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data) as QueueWebSocketFrame;
        if (data.type === 'PING' && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: 'PONG' }));
          return;
        }
        onMessage(data);
      } catch (err) {
        console.warn('Failed to parse WebSocket message frame:', err);
      }
    };

    ws.onclose = () => {
      if (heartbeatInterval) {
        clearInterval(heartbeatInterval);
        heartbeatInterval = null;
      }
      if (closedByCaller) return;
      if (onClose) {
        onClose();
      } else {
        scheduleInternalReconnect();
      }
    };
  };

  void connectWithFreshTicket();

  return {
    get readyState(): number {
      return activeSocket ? activeSocket.readyState : 0;
    },
    close(): void {
      closedByCaller = true;
      clearTimers();
      if (activeSocket && (activeSocket.readyState === 0 || activeSocket.readyState === 1)) {
        activeSocket.close();
      }
    },
  };
}
