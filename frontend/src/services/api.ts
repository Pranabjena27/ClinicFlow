import axios from 'axios';

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL || '',
  withCredentials: true, // Required for HttpOnly Secure Cookie auth
  headers: {
    'Content-Type': 'application/json',
    'X-Requested-With': 'XMLHttpRequest',
  },
});

function getCookieValue(name: string): string | null {
  const cookies = document.cookie ? document.cookie.split('; ') : [];
  for (const cookie of cookies) {
    const idx = cookie.indexOf('=');
    if (idx > -1) {
      const k = cookie.slice(0, idx);
      if (k === name) {
        return decodeURIComponent(cookie.slice(idx + 1));
      }
    }
  }
  return null;
}

apiClient.interceptors.request.use((config) => {
  const method = (config.method || 'GET').toUpperCase();
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrfToken = getCookieValue('csrf_token');
    if (csrfToken) {
      config.headers.set('X-CSRF-Token', csrfToken);
    }
  }
  return config;
});

export interface ApiResponse<T> {
  success: boolean;
  data?: T;
  message: string;
  error?: {
    code: string;
    message: string;
    details: Array<{ field?: string; issue: string }>;
  };
  meta: {
    timestamp: string;
    request_id?: string;
  };
}

export interface ComponentStatus {
  status: 'healthy' | 'degraded' | 'down';
  details: string;
}

export interface HealthCheckData {
  service: string;
  version: string;
  environment: string;
  timezone: string;
  clinic_name: string;
  database: ComponentStatus;
  components: Record<string, ComponentStatus>;
}

export const fetchSystemHealth = async (): Promise<ApiResponse<HealthCheckData>> => {
  const response = await apiClient.get<ApiResponse<HealthCheckData>>('/health');
  return response.data;
};

/**
 * Safely extracts a human-readable string message from FastAPI Domain,
 * Pydantic 422 validation array, or Axios errors (never returns objects).
 */
export function extractApiErrorMessage(err: unknown, fallback = 'Operation failed'): string {
  const e = err as {
    response?: {
      data?: {
        error?: { message?: string };
        detail?: string | Array<{ loc?: Array<string | number>; msg?: string }>;
        message?: string;
        success?: boolean;
      };
    };
    message?: string;
  };
  const data = e?.response?.data;
  if (data?.error?.message) {
    return data.error.message;
  }
  if (Array.isArray(data?.detail)) {
    const joined = data.detail
      .map((item) => {
        const field = item.loc?.length ? String(item.loc[item.loc.length - 1]) : '';
        return field && field !== 'body' ? `${field}: ${item.msg || 'Invalid value'}` : item.msg || 'Invalid value';
      })
      .filter(Boolean)
      .join('; ');
    if (joined) return joined;
  }
  if (typeof data?.detail === 'string' && data.detail.trim()) {
    return data.detail;
  }
  if (
    typeof data?.message === 'string' &&
    data.message.trim() &&
    !(data.success === false && data.message === 'Operation completed successfully')
  ) {
    return data.message;
  }
  if (typeof e?.message === 'string' && e.message.trim()) {
    return e.message;
  }
  return fallback;
}

/**
 * Formats cabin/room label without duplicating "Cabin" prefix (e.g. "Cabin 101" stays "Cabin 101").
 */
export function formatCabinLabel(roomNumber?: string | null, fallback = '101'): string {
  const raw = (roomNumber || fallback).trim();
  if (/^(cabin|room|opd)\b/i.test(raw)) {
    return raw;
  }
  return `Cabin ${raw}`;
}

