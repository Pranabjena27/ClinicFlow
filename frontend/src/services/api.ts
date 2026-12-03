import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';

export const API_TIMEOUT_MS = 90000; // 90s allows Render Free (~50-60s cold start) within Vercel 120s rewrite ceiling

export function getApiBaseUrl(): string {
  const raw = (import.meta.env.VITE_API_URL || '').trim();
  return raw.replace(/\/+$/, '');
}

export function getWsBaseUrl(): string {
  const rawWs = (import.meta.env.VITE_WS_URL || '').trim().replace(/\/+$/, '');
  if (rawWs) {
    return rawWs;
  }
  return getApiBaseUrl();
}

export function buildWebSocketUrl(pathAndQuery: string): string {
  const cleanPath = pathAndQuery.startsWith('/') ? pathAndQuery : `/${pathAndQuery}`;
  const wsBase = getWsBaseUrl();
  if (wsBase && /^(https?|wss?):\/\//i.test(wsBase)) {
    const parsed = new URL(wsBase);
    let wsProtocol = 'ws:';
    if (parsed.protocol === 'https:' || parsed.protocol === 'wss:') {
      wsProtocol = 'wss:';
    }
    return `${wsProtocol}//${parsed.host}${cleanPath}`;
  }
  const fallbackProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${fallbackProtocol}//${window.location.host}${cleanPath}`;
}

export const apiClient = axios.create({
  baseURL: getApiBaseUrl(),
  timeout: API_TIMEOUT_MS,
  withCredentials: true, // Required for host-only HttpOnly Secure Cookie auth
  headers: {
    'Content-Type': 'application/json',
    'X-Requested-With': 'XMLHttpRequest',
  },
});

export function getCookieValue(name: string): string | null {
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

interface RetriableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

const AUTH_NO_REFRESH_PATHS = [
  '/api/v1/auth/login',
  '/api/v1/auth/refresh',
  '/api/v1/auth/logout',
  '/api/v1/auth/register-patient',
];

let activeRefreshPromise: Promise<boolean> | null = null;

export function resetAuthRefreshStateForTests(): void {
  activeRefreshPromise = null;
}

export async function refreshSessionOnce(): Promise<boolean> {
  if (!activeRefreshPromise) {
    activeRefreshPromise = apiClient
      .post('/api/v1/auth/refresh', {})
      .then(() => true)
      .catch(() => false)
      .finally(() => {
        activeRefreshPromise = null;
      });
  }
  return activeRefreshPromise;
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalConfig = error.config as RetriableRequestConfig | undefined;
    const status = error.response?.status;
    const requestUrl = originalConfig?.url || '';
    const skipRefresh = AUTH_NO_REFRESH_PATHS.some((path) => requestUrl.includes(path));

    if (status === 401 && originalConfig && !originalConfig._retry && !skipRefresh) {
      originalConfig._retry = true;
      const refreshed = await refreshSessionOnce();
      if (refreshed) {
        return apiClient.request(originalConfig);
      }
    }
    return Promise.reject(error);
  }
);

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

