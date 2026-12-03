import type { AxiosResponse, InternalAxiosRequestConfig } from 'axios';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  API_TIMEOUT_MS,
  apiClient,
  buildWebSocketUrl,
  getApiBaseUrl,
  getWsBaseUrl,
  resetAuthRefreshStateForTests,
} from '../api';
import { createQueueWebSocket } from '../queueApi';

describe('Free-Tier Deployment URL, Timeout, 401 Refresh & WebSocket Ticket Config', () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.useRealTimers();
    vi.restoreAllMocks();
    resetAuthRefreshStateForTests();
  });

  it('keeps VITE_API_URL empty for Vercel same-origin proxy and resolves wss:// from VITE_WS_URL', () => {
    vi.stubEnv('VITE_API_URL', '');
    vi.stubEnv('VITE_WS_URL', 'https://clinicflow-api.onrender.com///');

    expect(getApiBaseUrl()).toBe('');
    expect(getWsBaseUrl()).toBe('https://clinicflow-api.onrender.com');
    expect(buildWebSocketUrl('/api/v1/ws/queue?channel=tv&ticket=opaque-123')).toBe(
      'wss://clinicflow-api.onrender.com/api/v1/ws/queue?channel=tv&ticket=opaque-123'
    );
  });

  it('configures 90s timeout for Render Free cold starts inside Vercel 120s rewrite ceiling', () => {
    expect(API_TIMEOUT_MS).toBe(90000);
    expect(apiClient.defaults.timeout).toBe(90000);
    expect(apiClient.defaults.withCredentials).toBe(true);
  });

  it('automatically runs single-flight 401 token refresh and retries original API request once', async () => {
    const originalAdapter = apiClient.defaults.adapter;
    let protectedAttempt = 0;
    let refreshCalls = 0;

    apiClient.defaults.adapter = async (config: InternalAxiosRequestConfig): Promise<AxiosResponse> => {
      const url = config.url || '';
      if (url.includes('/api/v1/auth/refresh')) {
        refreshCalls += 1;
        return {
          data: { success: true, data: { token_type: 'cookie' }, message: 'refreshed', meta: { timestamp: '' } },
          status: 200,
          statusText: 'OK',
          headers: {},
          config,
        };
      }
      protectedAttempt += 1;
      if (protectedAttempt === 1) {
        const err = new Error('Token expired') as Error & {
          isAxiosError?: boolean;
          config: InternalAxiosRequestConfig;
          response: AxiosResponse;
        };
        err.isAxiosError = true;
        err.config = config;
        err.response = {
          status: 401,
          statusText: 'Unauthorized',
          headers: {},
          data: { detail: 'Expired' },
          config,
        };
        throw err;
      }
      return {
        data: { success: true, data: { items: ['ok'] }, message: 'ok', meta: { timestamp: '' } },
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      };
    };

    try {
      const [res1, res2] = await Promise.all([
        apiClient.get('/api/v1/queues/my-status'),
        apiClient.get('/api/v1/queues/doctor/doc-1'),
      ]);
      expect(res1.status).toBe(200);
      expect(res2.status).toBe(200);
      expect(refreshCalls).toBe(1);
      expect(protectedAttempt).toBe(3);
    } finally {
      apiClient.defaults.adapter = originalAdapter;
    }
  });

  it('acquires a fresh opaque ticket on connect and reconnect without putting access_token in URL', async () => {
    vi.useFakeTimers();
    vi.stubEnv('VITE_API_URL', '');
    vi.stubEnv('VITE_WS_URL', 'https://clinicflow-api.onrender.com');

    let ticketSeq = 0;
    const postSpy = vi.spyOn(apiClient, 'post').mockImplementation(async () => {
      ticketSeq += 1;
      return {
        data: {
          success: true,
          message: 'ok',
          data: { ticket: `opaque_ticket_${ticketSeq}`, expires_in_seconds: 30 },
          meta: { timestamp: '' },
        },
      } as AxiosResponse;
    });

    const sockets: FakeWebSocket[] = [];
    const openedUrls: string[] = [];
    class FakeWebSocket {
      static CONNECTING = 0;
      static OPEN = 1;
      readyState = 1;
      onopen: (() => void) | null = null;
      onmessage: ((ev: MessageEvent) => void) | null = null;
      onclose: (() => void) | null = null;
      constructor(url: string) {
        openedUrls.push(url);
        sockets.push(this);
      }
      send = vi.fn();
      close = vi.fn();
    }
    vi.stubGlobal('WebSocket', FakeWebSocket as unknown as typeof WebSocket);

    const handle = createQueueWebSocket('clinic-1', 'doctor', vi.fn());
    await vi.waitFor(() => {
      expect(openedUrls.length).toBe(1);
    });

    expect(postSpy).toHaveBeenCalledWith('/api/v1/queues/ws-ticket', {
      clinic_id: 'clinic-1',
      channel: 'doctor',
    });
    expect(openedUrls[0]).toBe(
      'wss://clinicflow-api.onrender.com/api/v1/ws/queue?clinic_id=clinic-1&channel=doctor&ticket=opaque_ticket_1'
    );
    expect(openedUrls[0]).not.toContain('access_token');

    // Simulate Render restart closing socket unexpectedly -> reconnect acquires fresh ticket #2
    sockets[0].onclose?.();
    await vi.advanceTimersByTimeAsync(1100);
    await vi.waitFor(() => {
      expect(openedUrls.length).toBe(2);
    });
    expect(openedUrls[1]).toBe(
      'wss://clinicflow-api.onrender.com/api/v1/ws/queue?clinic_id=clinic-1&channel=doctor&ticket=opaque_ticket_2'
    );

    handle.close();
  });
});
