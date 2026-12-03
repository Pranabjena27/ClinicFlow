import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { OwnerDashboard } from '../OwnerDashboard';
import * as authApi from '../../services/authApi';
import * as doctorApi from '../../services/doctorApi';
import * as ownerApi from '../../services/ownerApi';
import * as tvDisplayApi from '../../services/tvDisplayApi';

vi.mock('../../services/authApi');
vi.mock('../../services/doctorApi');
vi.mock('../../services/ownerApi');
vi.mock('../../services/tvDisplayApi');

const renderWithClient = (ui: React.ReactElement) => {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
};

const ownerUser: authApi.UserProfile = {
  id: 'u-owner-1',
  full_name: 'Owner S. Patra',
  email: 'owner@clinicflow.org',
  phone: '+919700000001',
  role: 'OWNER',
  clinic_id: 'clinic-1',
  clinic_name: 'Kalinga Care Multispecialty',
  is_active: true,
  permissions: ['role:owner'],
};

const sampleDailyReport: ownerApi.OwnerOperationalReport = {
  clinic_id: 'clinic-1',
  clinic_name: 'Kalinga Care Multispecialty',
  period: 'DAILY',
  target_date: '2026-12-01',
  start_date: '2026-12-01',
  end_date: '2026-12-01',
  doctor_id: null,
  generated_at_ist: '2026-12-01T19:30:00+05:30',
  summary: {
    total_appointments: 14,
    online_appointments: 9,
    walkin_patients: 5,
    booked_count: 2,
    total_checked_in: 10,
    active_checked_in: 3,
    completed_consultations: 7,
    pending_patients: 5,
    cancelled_appointments: 1,
    no_show_patients: 1,
  },
  avg_waiting_minutes: 12.5,
  wait_sample_count: 10,
  avg_consultation_minutes: 16.0,
  consultation_sample_count: 7,
  doctor_breakdown: [
    {
      doctor_id: 'doc-1',
      doctor_name: 'Dr. Rajesh Mohanty',
      specialty: 'Cardiology',
      room_number: '101',
      total_appointments: 14,
      online_appointments: 9,
      walkin_patients: 5,
      booked_count: 2,
      total_checked_in: 10,
      completed_consultations: 7,
      pending_patients: 5,
      cancelled_appointments: 1,
      no_show_patients: 1,
      avg_waiting_minutes: 12.5,
      wait_sample_count: 10,
      avg_consultation_minutes: 16.0,
      consultation_sample_count: 7,
    },
  ],
  daily_breakdown: [
    {
      report_date: '2026-12-01',
      total_appointments: 14,
      online_appointments: 9,
      walkin_patients: 5,
      total_checked_in: 10,
      completed_consultations: 7,
      pending_patients: 5,
      cancelled_appointments: 1,
      no_show_patients: 1,
    },
  ],
};

const sampleFullSettings: ownerApi.OwnerFullSettings = {
  clinic_profile: {
    clinic_id: 'clinic-1',
    name: 'Kalinga Care Multispecialty',
    registration_number: 'REG-OD-001',
    phone: '+916742001122',
    email: 'care@clinicflow.org',
    address: 'Plot 12, Saheed Nagar',
    city: 'Bhubaneswar',
    state: 'Odisha',
    pincode: '751007',
    timezone: 'Asia/Kolkata',
    opening_time: '08:30',
    closing_time: '20:30',
    working_days: ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'],
  },
  settings: {
    clinic_id: 'clinic-1',
    daily_walkin_cutoff_time: '20:00',
    online_appointment_grace_minutes: 20,
    default_queue_ordering_policy: 'SLOT_AND_EMERGENCY',
    skipped_patient_return_policy: 'NEXT_IN_LINE',
    max_advance_booking_days: 14,
    default_online_slots_per_shift: 12,
    default_walkin_slots_per_shift: 20,
    allow_same_day_online_booking: true,
    max_appointments_per_patient_per_day: 2,
    default_language: 'en',
    supported_languages: ['en', 'hi', 'or'],
    enable_audio_chime: true,
    audio_languages: ['en', 'hi', 'or'],
    waiting_room_refresh_seconds: 15,
    waiting_room_show_next_count: 3,
    waiting_room_mask_patient_names: true,
    notify_sms_enabled: true,
    notify_whatsapp_enabled: false,
    notify_email_enabled: true,
    notify_on_appointment_confirm: true,
    notify_on_token_issued: true,
    notify_near_turn_threshold: 3,
  },
};

describe('ClinicFlow Owner Dashboard (Reports & Settings)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(authApi.fetchCurrentUser).mockResolvedValue(ownerUser);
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
        primary_specialty: { specialty_id: 'sp-1', name: 'Cardiology', code: 'CRD', is_primary: true },
        specialties: [],
        active_working_days: ['Mon', 'Tue'],
      },
    ]);
    vi.mocked(doctorApi.fetchSpecialties).mockResolvedValue([]);
    vi.mocked(tvDisplayApi.listTVDisplays).mockResolvedValue([]);
    vi.mocked(ownerApi.fetchOperationalReport).mockResolvedValue(sampleDailyReport);
    vi.mocked(ownerApi.downloadOperationalReport).mockResolvedValue({
      blob: new Blob(['csv-header'], { type: 'text/csv' }),
      filename: 'clinicflow-daily-report-2026-12-01.csv',
    });
    vi.mocked(ownerApi.fetchOwnerSettings).mockResolvedValue(sampleFullSettings);
    vi.mocked(ownerApi.fetchStaffAccounts).mockResolvedValue([
      {
        id: 'rec-1',
        clinic_id: 'clinic-1',
        full_name: 'Receptionist Rita',
        email: 'rita@clinicflow.org',
        phone: '+919800001122',
        role: 'RECEPTIONIST',
        is_active: true,
        created_at: '2026-11-20T10:00:00Z',
      },
    ]);
    vi.mocked(ownerApi.updateClinicProfile).mockImplementation(async (p) => ({
      ...sampleFullSettings.clinic_profile,
      ...p,
    }));
    vi.mocked(ownerApi.updateClinicSettings).mockImplementation(async (s) => ({
      ...sampleFullSettings.settings,
      ...s,
    }));
  });

  it('blocks non-owner roles with access restricted screen', async () => {
    vi.mocked(authApi.fetchCurrentUser).mockResolvedValue({
      ...ownerUser,
      role: 'RECEPTIONIST',
      full_name: 'Front Desk User',
    });

    renderWithClient(<OwnerDashboard currentLanguage="en" />);

    await waitFor(() => expect(screen.getByText(/Owner Access Restricted/i)).toBeInTheDocument());
    expect(ownerApi.fetchOperationalReport).not.toHaveBeenCalled();
  });

  it('renders Screen 1 Daily/Weekly/Monthly operational reports, doctor filtering, and CSV export with zero PHI', async () => {
    const user = userEvent.setup();
    // JSDOM helper stub for createObjectURL
    if (!URL.createObjectURL) {
      URL.createObjectURL = vi.fn(() => 'blob:mock-url');
      URL.revokeObjectURL = vi.fn();
    }

    renderWithClient(<OwnerDashboard currentLanguage="en" />);

    await waitFor(() => expect(screen.getByText('12.5 min')).toBeInTheDocument());
    expect(screen.getByText('Operational Clinic Reports')).toBeInTheDocument();
    expect(screen.getByText('16 min')).toBeInTheDocument();
    expect(screen.getByText('Dr. Rajesh Mohanty')).toBeInTheDocument();
    expect(screen.getByText(/Clinical notes, diagnoses & PII excluded/i)).toBeInTheDocument();

    // Switch period to Weekly
    await user.click(screen.getByRole('button', { name: 'Weekly' }));
    await waitFor(() =>
      expect(ownerApi.fetchOperationalReport).toHaveBeenCalledWith(
        expect.objectContaining({ period: 'WEEKLY' })
      )
    );

    // Filter by doctor
    await user.selectOptions(screen.getByLabelText(/Doctor Filter/i), 'doc-1');
    await waitFor(() =>
      expect(ownerApi.fetchOperationalReport).toHaveBeenCalledWith(
        expect.objectContaining({ period: 'WEEKLY', doctor_id: 'doc-1' })
      )
    );

    // Trigger permitted CSV export
    await user.click(screen.getByRole('button', { name: /Export CSV/i }));
    await waitFor(() =>
      expect(ownerApi.downloadOperationalReport).toHaveBeenCalledWith(
        expect.objectContaining({ export_format: 'csv', period: 'WEEKLY', doctor_id: 'doc-1' })
      )
    );
  });

  it('renders Screen 2 Settings tabs and persists clinic profile, queue policies, notification preferences, and receptionist accounts', async () => {
    const user = userEvent.setup();
    renderWithClient(<OwnerDashboard currentLanguage="en" />);

    await waitFor(() => expect(screen.getByText(/Screen 2: Clinic Settings/i)).toBeInTheDocument());
    await user.click(screen.getByRole('button', { name: /Screen 2: Clinic Settings/i }));

    await waitFor(() => expect(screen.getByText(/Clinic Profile & Operating Timings/i)).toBeInTheDocument());

    // Update Clinic Name & Save
    const nameInput = screen.getByLabelText(/Clinic Name/i);
    await user.clear(nameInput);
    await user.type(nameInput, 'Kalinga Premier Hospital');
    await user.click(screen.getByRole('button', { name: /Save Clinic Profile & Timings/i }));

    await waitFor(() =>
      expect(ownerApi.updateClinicProfile).toHaveBeenCalledWith(
        expect.objectContaining({ name: 'Kalinga Premier Hospital' })
      )
    );

    // Switch to Reception & Staff Accounts tab and verify Receptionist Rita appears
    await user.click(screen.getByRole('button', { name: /Reception & Staff Accounts/i }));
    await waitFor(() => expect(screen.getByText('Receptionist Rita')).toBeInTheDocument());

    // Switch to Queue Policies & Limits tab and update
    await user.click(screen.getByRole('button', { name: /Queue Policies & Limits/i }));
    await user.click(screen.getByRole('button', { name: /Save Queue & Limit Policies/i }));
    await waitFor(() => expect(ownerApi.updateClinicSettings).toHaveBeenCalled());

    // Switch to Notification Preferences tab and update
    await user.click(screen.getByRole('button', { name: /Notification Preferences/i }));
    await user.click(screen.getByRole('button', { name: /Save Notification Preferences/i }));
    await waitFor(() => expect(ownerApi.updateClinicSettings).toHaveBeenCalledTimes(2));
  });
});
