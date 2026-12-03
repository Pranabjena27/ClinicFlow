import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, act } from '@testing-library/react';
import { WaitingRoomTV } from '../WaitingRoomTV';
import * as authApi from '../../services/authApi';
import * as tvDisplayApi from '../../services/tvDisplayApi';
import * as queueApi from '../../services/queueApi';
import type { TVDisplaySnapshot, QueueWebSocketFrame } from '../../services/queueApi';

vi.mock('../../services/authApi');
vi.mock('../../services/tvDisplayApi');
vi.mock('../../services/queueApi');

const tvUserProfile = {
  id: 'user-tv-1',
  full_name: 'Waiting Room TV Lobby 1',
  phone: '+919800000017',
  role: 'TV_DISPLAY',
  clinic_id: 'clinic-1',
  clinic_name: 'Kalinga Multi-Specialty Health Centre',
  doctor_id: null,
  is_active: true,
  permissions: ['role:tv_display'],
};

const baseSnapshot: TVDisplaySnapshot = {
  clinic_id: 'clinic-1',
  clinic_name: 'Kalinga Multi-Specialty Health Centre',
  sequence_date: '2026-12-01',
  timestamp: new Date().toISOString(),
  screen_code: 'LOBBY-MAIN',
  display_name: 'Main Lobby TV',
  layout_mode: 'MULTI_COLUMN',
  announcement_text: 'Dr. Mohapatra afternoon OPD begins at 4:00 PM IST.',
  announcement_enabled: true,
  show_masked_patient_name: false,
  queues: [
    {
      doctor_id: 'doc-1',
      doctor_name: 'Dr. Rajesh Mohapatra',
      specialty: 'Cardiology',
      room_number: '101',
      status: 'IN_CONSULTATION',
      is_paused: false,
      paused_reason: null,
      current_serving: {
        token_number: 1,
        display_token: 'CRD-001',
        patient_name_masked: null,
        status: 'CALLED',
        is_priority: false,
        call_count: 1,
      },
      now_serving: {
        token_number: 1,
        display_token: 'CRD-001',
        patient_name_masked: null,
        status: 'CALLED',
        is_priority: false,
        call_count: 1,
      },
      next_tokens: [
        { token_number: 2, display_token: 'CRD-002', patient_name_masked: null, status: 'WAITING', is_priority: false, call_count: 0 },
        { token_number: 3, display_token: 'CRD-003', patient_name_masked: null, status: 'WAITING', is_priority: false, call_count: 0 },
        { token_number: 4, display_token: 'CRD-004', patient_name_masked: null, status: 'WAITING', is_priority: false, call_count: 0 },
      ],
      skipped_tokens: [],
      waiting_count: 5,
    },
    {
      doctor_id: 'doc-2',
      doctor_name: 'Dr. Alok Nayak',
      specialty: 'Orthopedics',
      room_number: '103',
      status: 'AVAILABLE',
      is_paused: false,
      paused_reason: null,
      current_serving: {
        token_number: 7,
        display_token: 'ORT-007',
        patient_name_masked: null,
        status: 'IN_CONSULTATION',
        is_priority: false,
        call_count: 1,
      },
      now_serving: {
        token_number: 7,
        display_token: 'ORT-007',
        patient_name_masked: null,
        status: 'IN_CONSULTATION',
        is_priority: false,
        call_count: 1,
      },
      next_tokens: [
        { token_number: 8, display_token: 'ORT-008', patient_name_masked: null, status: 'WAITING', is_priority: false, call_count: 0 },
      ],
      skipped_tokens: [],
      waiting_count: 1,
    },
  ],
};

describe('ClinicFlow Waiting Room TV Display', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(authApi.fetchCurrentUser).mockResolvedValue(tvUserProfile);
    vi.mocked(tvDisplayApi.listTVDisplays).mockResolvedValue([
      {
        id: 'tv-1',
        clinic_id: 'clinic-1',
        screen_code: 'LOBBY-MAIN',
        display_name: 'Main Lobby TV',
        layout_mode: 'MULTI_COLUMN',
        visible_doctor_ids: [],
        announcement_text: 'Dr. Mohapatra afternoon OPD begins at 4:00 PM IST.',
        announcement_enabled: true,
        show_masked_patient_name: false,
        is_active: true,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    ]);
    vi.mocked(tvDisplayApi.getLiveTVSnapshot).mockResolvedValue(baseSnapshot);
    vi.mocked(queueApi.createQueueWebSocket).mockImplementation((_cid, _ch, _onMsg, onOpen) => {
      if (onOpen) {
        setTimeout(onOpen, 0);
      }
      return { readyState: 1, close: vi.fn() } as unknown as WebSocket;
    });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('requires restricted display authentication when no session cookie exists', async () => {
    vi.mocked(authApi.fetchCurrentUser).mockResolvedValue(null);

    render(<WaitingRoomTV />);

    await waitFor(() => {
      expect(screen.getByText('Waiting Room TV Sign-In')).toBeInTheDocument();
      expect(screen.getByText(/Zero Medical Record Access/i)).toBeInTheDocument();
    });
  });

  it('renders clinic name, doctor names, specialties, current token, next three tokens, queue status, and clinic announcement with zero PHI', async () => {
    render(<WaitingRoomTV initialScreenCode="LOBBY-MAIN" />);

    await waitFor(() => {
      expect(screen.getByText('Kalinga Multi-Specialty Health Centre')).toBeInTheDocument();
      expect(screen.getByText('Dr. Rajesh Mohapatra')).toBeInTheDocument();
      expect(screen.getByText('Cardiology')).toBeInTheDocument();
      expect(screen.getByText('CRD-001')).toBeInTheDocument();
      expect(screen.getByText('CRD-002')).toBeInTheDocument();
      expect(screen.getByText('CRD-003')).toBeInTheDocument();
      expect(screen.getByText('CRD-004')).toBeInTheDocument();
      expect(screen.getByText('PLEASE ENTER')).toBeInTheDocument();
      expect(screen.getByText('ORT-007')).toBeInTheDocument();
      expect(screen.getAllByText('IN CONSULTATION').length).toBeGreaterThanOrEqual(1);
      expect(screen.getByTestId('clinic-announcement-banner')).toHaveTextContent(
        'Dr. Mohapatra afternoon OPD begins at 4:00 PM IST.'
      );
    });

    // Zero private patient information displayed
    expect(screen.queryByText(/\+91/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Diagnosis/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Prescription/i)).not.toBeInTheDocument();
  });

  it('supports Single Doctor and Two Doctors layouts and adapts responsively on browser resize', async () => {
    // 1. Test Single Doctor Layout
    vi.mocked(tvDisplayApi.getLiveTVSnapshot).mockResolvedValue({
      ...baseSnapshot,
      layout_mode: 'SINGLE_DOCTOR',
      queues: [baseSnapshot.queues[0]],
    });

    const { rerender } = render(<WaitingRoomTV initialScreenCode="SINGLE" />);

    await waitFor(() => {
      const root = screen.getByTestId('waiting-room-tv-root');
      expect(root).toHaveAttribute('data-layout-mode', 'SINGLE_DOCTOR');
    });

    // 2. Test Two Doctors Layout across viewport sizes (mobile 375px -> desktop 1280px -> 4K 1920px)
    vi.mocked(tvDisplayApi.getLiveTVSnapshot).mockResolvedValue({
      ...baseSnapshot,
      layout_mode: 'TWO_DOCTORS',
    });

    rerender(<WaitingRoomTV initialScreenCode="TWO" />);

    await waitFor(() => {
      expect(screen.getByTestId('waiting-room-tv-root')).toHaveAttribute('data-layout-mode', 'TWO_DOCTORS');
    });

    for (const width of [375, 768, 1280, 1920]) {
      act(() => {
        Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: width });
        window.dispatchEvent(new Event('resize'));
      });
      expect(screen.getByText('Dr. Rajesh Mohapatra')).toBeVisible();
      expect(screen.getByText('Dr. Alok Nayak')).toBeVisible();
    }
  });

  it('handles WebSocket disconnection, reconnects automatically, and fetches latest queue state', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });

    let capturedOnOpen: (() => void) | undefined;
    let capturedOnClose: (() => void) | undefined;
    let capturedOnMessage: ((msg: QueueWebSocketFrame) => void) | undefined;
    let connectCount = 0;

    vi.mocked(queueApi.createQueueWebSocket).mockImplementation((_cid, _ch, onMsg, onOpen, onClose) => {
      connectCount += 1;
      capturedOnMessage = onMsg;
      capturedOnOpen = onOpen;
      capturedOnClose = onClose;
      return { readyState: 1, close: vi.fn() } as unknown as WebSocket;
    });

    render(<WaitingRoomTV initialScreenCode="LOBBY-MAIN" />);

    await waitFor(() => {
      expect(connectCount).toBe(1);
    });

    act(() => {
      capturedOnOpen?.();
    });

    await waitFor(() => {
      expect(screen.getByTestId('tv-ws-status')).toHaveTextContent(/LIVE/i);
    });

    // Simulate synthetic WebSocket drop
    act(() => {
      capturedOnClose?.();
    });

    expect(screen.getByTestId('tv-ws-status')).toHaveTextContent(/Disconnected/i);

    // Prepare updated queue snapshot after reconnect
    const updatedSnapshot: TVDisplaySnapshot = {
      ...baseSnapshot,
      queues: [
        {
          ...baseSnapshot.queues[0],
          current_serving: {
            token_number: 2,
            display_token: 'CRD-002',
            patient_name_masked: null,
            status: 'CALLED',
            is_priority: false,
            call_count: 1,
          },
          now_serving: {
            token_number: 2,
            display_token: 'CRD-002',
            patient_name_masked: null,
            status: 'CALLED',
            is_priority: false,
            call_count: 1,
          },
        },
      ],
    };
    vi.mocked(tvDisplayApi.getLiveTVSnapshot).mockResolvedValue(updatedSnapshot);

    // Advance backoff timer to trigger automatic reconnect
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1100);
    });

    expect(connectCount).toBeGreaterThanOrEqual(2);

    // Trigger new socket open -> immediately fetches latest authoritative queue state
    act(() => {
      capturedOnOpen?.();
      capturedOnMessage?.({ event: 'QUEUE_SNAPSHOT' });
    });

    await waitFor(() => {
      expect(screen.getByTestId('tv-ws-status')).toHaveTextContent(/LIVE/i);
      expect(screen.getAllByText('CRD-002').length).toBeGreaterThan(0);
    });
  });
});
