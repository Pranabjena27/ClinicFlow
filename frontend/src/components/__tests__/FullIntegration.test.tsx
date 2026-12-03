import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../../App';
import { changeAppLanguage } from '../../localization';
import { DoctorDirectory } from '../../patient';
import { ReceptionDashboard } from '../../reception';
import * as api from '../../services/api';
import * as authApi from '../../services/authApi';
import * as doctorApi from '../../services/doctorApi';
import * as appointmentApi from '../../services/appointmentApi';
import * as queueApi from '../../services/queueApi';
import * as notificationApi from '../../services/notificationApi';

vi.mock('../../services/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../services/api')>();
  return {
    ...actual,
    fetchSystemHealth: vi.fn(),
  };
});
vi.mock('../../services/authApi');
vi.mock('../../services/doctorApi');
vi.mock('../../services/appointmentApi');
vi.mock('../../services/queueApi');
vi.mock('../../services/notificationApi');

const renderWithClient = (ui: React.ReactElement) => {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
};

describe('ClinicFlow Frontend End-to-End Workflows Integration', () => {
  const todayIst = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });

  beforeEach(async () => {
    vi.clearAllMocks();
    await changeAppLanguage('en');

    vi.mocked(api.fetchSystemHealth).mockResolvedValue({
      success: true,
      message: 'ok',
      meta: { timestamp: '2026-12-01T22:00:00+05:30' },
      data: {
        service: 'ClinicFlow API',
        version: '0.13.0',
        environment: 'test',
        timezone: 'Asia/Kolkata',
        clinic_name: 'Kalinga Multi-Specialty Health Centre',
        database: { status: 'healthy', details: 'Connected' },
        components: {
          queue_engine: { status: 'healthy', details: 'Active' },
          websocket_hub: { status: 'healthy', details: 'Ready' },
        },
      },
    });

    vi.mocked(notificationApi.fetchInAppNotifications).mockResolvedValue({
      unread_count: 0,
      notifications: [],
    });

    vi.mocked(queueApi.createQueueWebSocket).mockReturnValue({
      close: vi.fn(),
      readyState: 1,
    } as unknown as WebSocket);
  });

  it('executes Workflow 1 UI: Patient register -> login -> specialty -> doctor -> slot -> book -> check-in -> live tracker', async () => {
    vi.mocked(authApi.fetchCurrentUser).mockResolvedValue(null);
    vi.mocked(authApi.registerPatientAccount).mockResolvedValue({
      user_id: 'u-pat-1',
      patient_id: 'pat-1',
      uhid: 'CF-202612-00099',
      full_name: 'Subham Das',
    });
    vi.mocked(authApi.login).mockResolvedValue({
      id: 'u-pat-1',
      full_name: 'Subham Das',
      phone: '+919876543210',
      role: 'PATIENT',
      clinic_id: 'clinic-1',
      clinic_name: 'Kalinga Clinic',
      patient_id: 'pat-1',
      patient_uhid: 'CF-202612-00099',
      is_active: true,
      permissions: ['role:patient'],
    });

    vi.mocked(doctorApi.fetchSpecialties).mockResolvedValue([
      {
        id: 'spec-cardio',
        clinic_id: 'clinic-1',
        name: 'Cardiology',
        code: 'CRD',
        is_active: true,
        doctor_count: 1,
      },
    ]);
    vi.mocked(doctorApi.fetchDoctors).mockResolvedValue([
      {
        id: 'doc-1',
        full_name: 'Dr. Ashok Kumar',
        qualification: 'MBBS, DM',
        room_number: '108',
        consultation_fee: 700,
        avg_consult_minutes: 15,
        status: 'AVAILABLE',
        is_active: true,
        is_available: true,
        primary_specialty: {
          specialty_id: 'spec-cardio',
          name: 'Cardiology',
          code: 'CRD',
          is_primary: true,
        },
        specialties: [
          {
            specialty_id: 'spec-cardio',
            name: 'Cardiology',
            code: 'CRD',
            is_primary: true,
          },
        ],
        active_working_days: ['Mon', 'Tue'],
      },
    ]);
    vi.mocked(doctorApi.fetchDoctorSlots).mockResolvedValue({
      doctor_id: 'doc-1',
      doctor_name: 'Dr. Ashok Kumar',
      date: todayIst,
      day_name: 'Tuesday',
      is_on_leave: false,
      total_slots: 1,
      available_slots: 1,
      slots: [
        {
          slot_start_time: '23:00:00',
          slot_end_time: '23:15:00',
          display_time: '23:00 - 23:15',
          shift_name: 'Evening',
          is_available: true,
        },
      ],
    });

    const reservedApt: appointmentApi.AppointmentItem = {
      id: 'apt-e2e-1',
      clinic_id: 'clinic-1',
      doctor_id: 'doc-1',
      doctor_name: 'Dr. Ashok Kumar',
      doctor_specialty: 'Cardiology',
      doctor_room_number: '108',
      consultation_fee: 700,
      patient_id: 'pat-1',
      patient_uhid: 'CF-202612-00099',
      patient_name: 'Subham Das',
      patient_phone: '+919876543210',
      appointment_date: todayIst,
      slot_start_time: '23:00:00',
      slot_end_time: '23:15:00',
      source: 'ONLINE',
      status: 'CONFIRMED',
      display_token: 'CRD-001',
      token_number: 1,
      token_status: 'RESERVED',
      is_arrived: false,
      created_at: '2026-12-01T15:00:00Z',
      updated_at: '2026-12-01T15:00:00Z',
    };

    const checkedInApt: appointmentApi.AppointmentItem = {
      ...reservedApt,
      status: 'CHECKED_IN',
      token_status: 'WAITING',
      is_arrived: true,
    };

    vi.mocked(appointmentApi.bookAppointment).mockResolvedValue(reservedApt);
    vi.mocked(appointmentApi.getMyAppointments)
      .mockResolvedValueOnce([reservedApt])
      .mockResolvedValue([checkedInApt]);
    vi.mocked(appointmentApi.checkInAppointment).mockResolvedValue(checkedInApt);
    vi.mocked(queueApi.getMyQueueStatus).mockResolvedValue([
      {
        token_id: 'tok-1',
        appointment_id: 'apt-e2e-1',
        doctor_id: 'doc-1',
        doctor_name: 'Dr. Ashok Kumar',
        doctor_specialty: 'Cardiology',
        cabin_number: '108',
        display_token: 'CRD-001',
        token_number: 1,
        token_status: 'WAITING',
        appointment_status: 'CHECKED_IN',
        is_priority: false,
        is_arrived: true,
        current_serving_token: 'CRD-000',
        patients_ahead: 0,
        estimated_wait_minutes: 0,
        is_queue_paused: false,
        sequence_date: todayIst,
      },
    ]);

    renderWithClient(<DoctorDirectory currentLanguage="en" />);

    // 1. Register new patient
    await userEvent.click(screen.getByRole('button', { name: /Patient Register \/ Sign In/i }));
    fireEvent.change(screen.getByPlaceholderText('e.g. Subham Das'), { target: { value: 'Subham Das' } });
    fireEvent.change(screen.getByPlaceholderText('+919876543210'), { target: { value: '+919876543210' } });
    fireEvent.change(screen.getByPlaceholderText('••••••••'), { target: { value: 'Patient@2026' } });
    await userEvent.click(screen.getByRole('button', { name: /Register & Continue/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/CF-202612-00099/).length).toBeGreaterThanOrEqual(1);
    });

    // 2. Filter by specialty & open slots for Dr. Ashok Kumar
    await userEvent.click(screen.getByRole('button', { name: 'Cardiology' }));
    await userEvent.click(await screen.findByRole('button', { name: /View Available Slots/i }));
    await userEvent.click(await screen.findByRole('button', { name: /23:00/i }));

    // 3. Confirm booking (name & phone pre-filled from signed-in patient)
    await userEvent.click(screen.getByRole('button', { name: /Confirm Appointment/i }));
    await waitFor(() => {
      expect(screen.getByText(/Appointment Confirmed/i)).toBeInTheDocument();
    });

    // 4. Switch to My Appointments -> Check In Now -> Verify Live Queue Tracker
    await userEvent.click(screen.getByRole('button', { name: /View in My Appointments/i }));
    const checkInBtn = await screen.findByRole('button', { name: /Check In Now/i });
    await userEvent.click(checkInBtn);

    expect(appointmentApi.checkInAppointment).toHaveBeenCalledWith('apt-e2e-1', {});
    await waitFor(() => {
      expect(screen.getByTestId('live-queue-card-CRD-001')).toBeInTheDocument();
      expect(screen.getByText(/CRD-000/)).toBeInTheDocument();
    });
  });

  it('executes Workflow 2 UI Gate & Workflow 5 Trilingual switching EN -> HI -> OR', async () => {
    vi.mocked(authApi.fetchCurrentUser).mockResolvedValue(null);
    vi.mocked(authApi.login).mockResolvedValue({
      id: 'u-rec-1',
      full_name: 'Receptionist Mira',
      phone: '+919800000010',
      role: 'RECEPTIONIST',
      clinic_id: 'clinic-1',
      clinic_name: 'Kalinga Clinic',
      is_active: true,
      permissions: ['role:receptionist'],
    });
    vi.mocked(appointmentApi.listAppointments).mockResolvedValue([]);
    vi.mocked(appointmentApi.getAppointmentSummary).mockResolvedValue({
      target_date: todayIst,
      total_appointments: 0,
      confirmed: 0,
      checked_in: 0,
      pending: 0,
      completed: 0,
      cancelled: 0,
      no_show: 0,
    });
    vi.mocked(doctorApi.fetchDoctors).mockResolvedValue([]);

    renderWithClient(<ReceptionDashboard />);

    // Unauthenticated Reception Desk shows HttpOnly login gate (never leaks or calls APIs)
    expect(await screen.findByText('Reception Desk Sign-In')).toBeInTheDocument();
    expect(appointmentApi.listAppointments).not.toHaveBeenCalled();

    // Receptionist signs in
    fireEvent.change(screen.getByLabelText(/Phone or Email/i), { target: { value: '+919800000010' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'ClinicFlow@2026' } });
    await userEvent.click(screen.getByRole('button', { name: /Sign In to Reception Desk/i }));

    await waitFor(() => {
      expect(screen.getByText(/Receptionist Mira/)).toBeInTheDocument();
      expect(appointmentApi.listAppointments).toHaveBeenCalled();
    });

    // Workflow 5: Language switching EN -> HI -> OR across full App
    renderWithClient(<App />);
    await userEvent.click(screen.getAllByRole('button', { name: 'हिन्दी' })[0]);
    await waitFor(() => expect(document.documentElement.lang).toBe('hi'));

    await userEvent.click(screen.getAllByRole('button', { name: 'ଓଡ଼ିଆ' })[0]);
    await waitFor(() => expect(document.documentElement.lang).toBe('or'));
  });
});
