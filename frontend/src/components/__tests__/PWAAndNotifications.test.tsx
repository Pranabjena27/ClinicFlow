import fs from 'fs';
import path from 'path';
import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../../App';
import { changeAppLanguage } from '../../localization';
import { DoctorDirectory } from '../../patient';
import * as api from '../../services/api';
import * as doctorApi from '../../services/doctorApi';
import * as appointmentApi from '../../services/appointmentApi';
import * as notificationApi from '../../services/notificationApi';

vi.mock('../../services/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../services/api')>();
  return {
    ...actual,
    fetchSystemHealth: vi.fn(),
  };
});
vi.mock('../../services/doctorApi');
vi.mock('../../services/appointmentApi');
vi.mock('../../services/queueApi');
vi.mock('../../services/patientApi');
vi.mock('../../services/notificationApi');

const renderWithClient = (ui: React.ReactElement) => {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
};

describe('ClinicFlow PWA, Privacy & Notification Infrastructure', () => {
  beforeEach(async () => {
    vi.clearAllMocks();
    await changeAppLanguage('en');

    vi.mocked(api.fetchSystemHealth).mockResolvedValue({
      success: true,
      message: 'ok',
      meta: { timestamp: '2026-12-01T20:00:00+05:30' },
      data: {
        service: 'ClinicFlow API',
        version: '0.13.0',
        environment: 'test',
        timezone: 'Asia/Kolkata',
        clinic_name: 'Kalinga Care Multispecialty',
        database: { status: 'healthy', details: 'Connected' },
        components: {
          queue_engine: { status: 'healthy', details: 'Active' },
          websocket_hub: { status: 'healthy', details: 'Ready' },
        },
      },
    });

    vi.mocked(appointmentApi.listAppointments).mockResolvedValue([]);
    vi.mocked(appointmentApi.getAppointmentSummary).mockResolvedValue({
      target_date: new Date().toISOString().split('T')[0],
      total_appointments: 0,
      confirmed: 0,
      checked_in: 0,
      pending: 0,
      completed: 0,
      cancelled: 0,
      no_show: 0,
    });

    vi.mocked(notificationApi.fetchInAppNotifications).mockResolvedValue({
      unread_count: 1,
      notifications: [
        {
          id: 'notif-1',
          clinic_id: 'clinic-1',
          channel: 'IN_APP',
          notification_type: 'TOKEN_CALLED',
          title: 'Token C-004 Called',
          recipient: 'pat-1',
          message_body: 'Token C-004 is now called. Please proceed to Cabin 101.',
          status: 'DELIVERED',
          provider_name: 'clinicflow_in_app',
          is_read: false,
          created_at: '2026-12-01T15:00:00Z',
        },
      ],
    });

    vi.mocked(notificationApi.fetchDeliveryOverview).mockResolvedValue({
      providers: {
        SMS: {
          channel: 'SMS',
          configured: false,
          provider_name: 'unconfigured',
          status: 'UNAVAILABLE',
          message: 'External SMS delivery is unavailable: credentials not configured.',
        },
        EMAIL: {
          channel: 'EMAIL',
          configured: false,
          provider_name: 'unconfigured',
          status: 'UNAVAILABLE',
          message: 'External Email delivery is unavailable: credentials not configured.',
        },
        WHATSAPP: {
          channel: 'WHATSAPP',
          configured: false,
          provider_name: 'unconfigured',
          status: 'UNAVAILABLE',
          message: 'External WhatsApp delivery is unavailable: credentials not configured.',
        },
      },
      total_logs: 1,
      delivery_logs: [
        {
          id: 'log-sms-1',
          clinic_id: 'clinic-1',
          channel: 'SMS',
          notification_type: 'BOOKING_CONFIRMATION',
          title: 'Booking Confirmation',
          recipient: '+919999999999',
          message_body: 'Appointment confirmed',
          status: 'UNAVAILABLE',
          provider_name: 'unconfigured',
          is_read: false,
          delivery_response: 'External SMS delivery is unavailable: SMS provider credentials are not configured.',
          created_at: '2026-12-01T15:00:00Z',
        },
      ],
    });

    vi.mocked(notificationApi.markNotificationRead).mockResolvedValue({
      id: 'notif-1',
      clinic_id: 'clinic-1',
      channel: 'IN_APP',
      notification_type: 'TOKEN_CALLED',
      title: 'Token C-004 Called',
      recipient: 'pat-1',
      message_body: 'Token C-004 is now called.',
      status: 'DELIVERED',
      is_read: true,
      created_at: '2026-12-01T15:00:00Z',
    });

    vi.mocked(doctorApi.fetchSpecialties).mockResolvedValue([]);
    vi.mocked(doctorApi.fetchDoctors).mockResolvedValue([
      {
        id: 'doc-1',
        full_name: 'Dr. Rajesh Mohanty',
        qualification: 'MBBS, MD',
        room_number: '101',
        consultation_fee: 600,
        avg_consult_minutes: 15,
        status: 'AVAILABLE',
        is_active: true,
        is_available: true,
        primary_specialty: {
          specialty_id: 'spec-1',
          name: 'Cardiology',
          code: 'CRD',
          is_primary: true,
        },
        specialties: [
          {
            specialty_id: 'spec-1',
            name: 'Cardiology',
            code: 'CRD',
            is_primary: true,
          },
        ],
        active_working_days: ['Monday'],
      },
    ]);
    vi.mocked(doctorApi.fetchDoctorSlots).mockResolvedValue({
      doctor_id: 'doc-1',
      doctor_name: 'Dr. Rajesh Mohanty',
      date: new Date().toISOString().split('T')[0],
      day_name: 'Monday',
      is_on_leave: false,
      total_slots: 1,
      available_slots: 1,
      slots: [
        {
          slot_start_time: '10:00:00',
          slot_end_time: '10:15:00',
          display_time: '10:00 AM',
          shift_name: 'Morning',
          is_available: true,
        },
      ],
    });
  });

  it('provides a valid PWA manifest, PNG icons, and zero-PHI offline service worker rules', () => {
    const publicDir = path.resolve(__dirname, '../../../public');
    const manifestRaw = fs.readFileSync(path.join(publicDir, 'manifest.webmanifest'), 'utf-8');
    const manifest = JSON.parse(manifestRaw) as {
      display: string;
      short_name: string;
      start_url: string;
      icons: Array<{ src: string; sizes: string; type: string }>;
    };

    expect(manifest.display).toBe('standalone');
    expect(manifest.short_name).toBe('ClinicFlow');
    expect(manifest.start_url).toBe('/');
    expect(manifest.icons.some((i) => i.sizes === '192x192' && i.type === 'image/png')).toBe(true);
    expect(manifest.icons.some((i) => i.sizes === '512x512' && i.type === 'image/png')).toBe(true);
    expect(fs.existsSync(path.join(publicDir, 'icons/icon-192.png'))).toBe(true);
    expect(fs.existsSync(path.join(publicDir, 'icons/icon-512.png'))).toBe(true);

    const swSource = fs.readFileSync(path.join(publicDir, 'sw.js'), 'utf-8');
    expect(swSource).toContain("url.pathname.startsWith('/api/')");
    expect(swSource).toContain("method !== 'GET'");
    expect(swSource).toContain('status: 503');
    expect(swSource).toContain('no-store, no-cache, must-revalidate, private');
  });

  it('exposes PWA install prompt button on beforeinstallprompt and handles offline/reconnect', async () => {
    const promptSpy = vi.fn().mockResolvedValue(undefined);

    renderWithClient(<App />);

    // 1. Trigger beforeinstallprompt event
    act(() => {
      const promptEvent = new Event('beforeinstallprompt') as Event & {
        platforms: string[];
        userChoice: Promise<{ outcome: 'accepted' | 'dismissed'; platform: string }>;
        prompt: () => Promise<void>;
      };
      promptEvent.platforms = ['android'];
      promptEvent.prompt = promptSpy;
      promptEvent.userChoice = Promise.resolve({ outcome: 'accepted', platform: 'android' });
      window.dispatchEvent(promptEvent);
    });

    const installBtn = await screen.findByRole('button', { name: /Install App/i });
    expect(installBtn.className).toContain('min-h-[44px]');
    await userEvent.click(installBtn);
    expect(promptSpy).toHaveBeenCalledTimes(1);

    // 2. Simulate offline & reconnect transition
    act(() => {
      vi.spyOn(window.navigator, 'onLine', 'get').mockReturnValue(false);
      window.dispatchEvent(new Event('offline'));
    });

    const offlineBanner = await screen.findByTestId('pwa-network-banner');
    expect(offlineBanner.textContent).toContain('not cached offline');

    act(() => {
      vi.spyOn(window.navigator, 'onLine', 'get').mockReturnValue(true);
      window.dispatchEvent(new Event('online'));
    });

    await waitFor(() => {
      expect(screen.queryByTestId('pwa-network-banner')).not.toBeInTheDocument();
    });
  });

  it('displays unread notifications and explicitly shows UNAVAILABLE for unconfigured SMS/Email/WhatsApp', async () => {
    renderWithClient(<App />);

    const unreadBadge = await screen.findByTestId('unread-notification-badge');
    expect(unreadBadge.textContent).toBe('1');

    const bellButton = screen.getByRole('button', { name: /Open notification alerts/i });
    expect(bellButton.className).toContain('min-h-[44px]');
    await userEvent.click(bellButton);

    expect(await screen.findByText(/Token C-004 is now called/i)).toBeInTheDocument();

    // Switch to Delivery Status tab
    await userEvent.click(screen.getByRole('button', { name: /Delivery Status/i }));

    const unavailableBadges = await screen.findAllByText(/DELIVERY UNAVAILABLE/i);
    expect(unavailableBadges.length).toBeGreaterThanOrEqual(3);
    expect(screen.getAllByText(/credentials not configured/i).length).toBeGreaterThanOrEqual(3);
  });

  it('never claims an appointment booking succeeded when the server fails or is offline', async () => {
    vi.mocked(appointmentApi.bookAppointment).mockRejectedValue({
      response: { data: { detail: 'Network offline. Action not confirmed by server.' } },
    });

    renderWithClient(<DoctorDirectory currentLanguage="en" />);

    const viewSlotsBtn = await screen.findByRole('button', { name: /View Available Slots/i });
    await userEvent.click(viewSlotsBtn);

    const slotBtn = await screen.findByRole('button', { name: /10:00/i });
    await userEvent.click(slotBtn);

    fireEvent.change(await screen.findByPlaceholderText('Patient Full Name'), {
      target: { value: 'Subham Das' },
    });
    fireEvent.change(screen.getByPlaceholderText('e.g. 9876543210'), {
      target: { value: '9876543210' },
    });

    const confirmBtn = screen.getByRole('button', { name: /Confirm Appointment/i });
    await userEvent.click(confirmBtn);

    await waitFor(() => {
      expect(screen.queryByText(/Appointment Confirmed/i)).not.toBeInTheDocument();
      expect(screen.getByText(/Action not confirmed by server|Booking failed/i)).toBeInTheDocument();
    });
  });
});
