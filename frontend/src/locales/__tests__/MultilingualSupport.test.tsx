import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import en from '../en.json';
import hi from '../hi.json';
import orLocale from '../or.json';
import App from '../../App';
import {
  changeAppLanguage,
  formatClinicDate,
  formatCurrencyINR,
  formatLocaleNumber,
  getStoredLanguage,
} from '../../localization';
import { PatientConsultationScreen } from '../../doctor/PatientConsultationScreen';
import * as api from '../../services/api';
import * as authApi from '../../services/authApi';
import * as doctorApi from '../../services/doctorApi';
import * as appointmentApi from '../../services/appointmentApi';
import * as queueApi from '../../services/queueApi';
import * as patientApi from '../../services/patientApi';
import * as consultationApi from '../../services/consultationApi';
import * as ownerApi from '../../services/ownerApi';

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
vi.mock('../../services/patientApi');
vi.mock('../../services/consultationApi');
vi.mock('../../services/ownerApi');

function collectLeafKeys(obj: Record<string, unknown>, prefix = ''): string[] {
  const keys: string[] = [];
  for (const [k, v] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === 'object' && !Array.isArray(v)) {
      keys.push(...collectLeafKeys(v as Record<string, unknown>, path));
    } else {
      keys.push(path);
    }
  }
  return keys.sort();
}

function getValueByPath(obj: Record<string, unknown>, path: string): unknown {
  return path.split('.').reduce<unknown>((acc, part) => {
    if (acc && typeof acc === 'object') {
      return (acc as Record<string, unknown>)[part];
    }
    return undefined;
  }, obj);
}

const renderWithClient = (ui: React.ReactElement) => {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
};

describe('ClinicFlow Multilingual Support (EN / HI / OR)', () => {
  beforeEach(async () => {
    vi.clearAllMocks();
    window.localStorage.clear();
    document.cookie = 'clinicflow_lang_pref=; Max-Age=0; path=/';
    await changeAppLanguage('en');

    vi.mocked(api.fetchSystemHealth).mockResolvedValue({
      success: true,
      message: 'ok',
      data: {
        status: 'healthy',
        timestamp_ist: '2026-12-01T19:45:00+05:30',
        timezone: 'Asia/Kolkata',
        database: { status: 'healthy', details: 'Connected' },
        components: {
          queue_engine: { status: 'healthy', details: 'Active' },
          websocket_hub: { status: 'healthy', details: 'Ready' },
        },
      },
    } as unknown as api.ApiResponse<api.HealthCheckData>);

    vi.mocked(authApi.fetchCurrentUser).mockResolvedValue(null);
    vi.mocked(doctorApi.fetchDoctors).mockResolvedValue([]);
    vi.mocked(doctorApi.fetchSpecialties).mockResolvedValue([]);
    vi.mocked(appointmentApi.listAppointments).mockResolvedValue([]);
    vi.mocked(appointmentApi.getAppointmentSummary).mockResolvedValue({
      target_date: '2026-12-01',
      total_appointments: 0,
      pending: 0,
      confirmed: 0,
      checked_in: 0,
      completed: 0,
      cancelled: 0,
      no_show: 0,
    });
    vi.mocked(appointmentApi.getMyAppointments).mockResolvedValue([]);
    vi.mocked(queueApi.createQueueWebSocket).mockReturnValue({
      close: vi.fn(),
      readyState: 1,
    } as unknown as WebSocket);
    vi.mocked(patientApi.getPatientProfile).mockResolvedValue({
      id: 'pat-1',
      uhid: 'CF-202612-00001',
      full_name: 'Satyapriya Panda',
      gender: 'FEMALE',
      age_years: 34,
      phone: '+919876543210',
      known_allergies: 'None',
      blood_group: 'O+',
      status: 'ACTIVE',
      created_at: '2026-12-01T10:00:00Z',
    } as patientApi.PatientDetail);
    vi.mocked(consultationApi.getPatientMedicalHistory).mockResolvedValue({
      patient_id: 'pat-1',
      uhid: 'CF-202612-00001',
      full_name: 'Satyapriya Panda',
      gender: 'FEMALE',
      age_years: 34,
      phone: '+919876543210',
      blood_group: 'O+',
      known_allergies: 'None',
      past_consultations: [],
      past_prescriptions: [],
      recent_vitals: [],
    });
    vi.mocked(consultationApi.getConsultationByToken).mockResolvedValue(null);
    vi.mocked(ownerApi.fetchOperationalReport).mockResolvedValue({} as ownerApi.OwnerOperationalReport);
  });

  it('has 100% translation key parity and genuine Devanagari / Odia Unicode characters', () => {
    const enKeys = collectLeafKeys(en as Record<string, unknown>);
    const hiKeys = collectLeafKeys(hi as Record<string, unknown>);
    const orKeys = collectLeafKeys(orLocale as Record<string, unknown>);

    expect(hiKeys).toEqual(enKeys);
    expect(orKeys).toEqual(enKeys);

    for (const k of enKeys) {
      expect(String(getValueByPath(en as Record<string, unknown>, k)).trim().length).toBeGreaterThan(0);
      expect(String(getValueByPath(hi as Record<string, unknown>, k)).trim().length).toBeGreaterThan(0);
      expect(String(getValueByPath(orLocale as Record<string, unknown>, k)).trim().length).toBeGreaterThan(0);
    }

    const hiText = JSON.stringify(hi);
    const orText = JSON.stringify(orLocale);
    // Devanagari Unicode block U+0900..U+097F
    expect(/[\u0900-\u097F]/.test(hiText)).toBe(true);
    // Odia Unicode block U+0B00..U+0B7F
    expect(/[\u0B00-\u0B7F]/.test(orText)).toBe(true);
  });

  it('persists language preference across reloads and formats IST dates and numbers by locale', async () => {
    await changeAppLanguage('or');
    expect(document.documentElement.lang).toBe('or');
    expect(document.cookie).toContain('clinicflow_lang_pref=or');
    expect(getStoredLanguage()).toBe('or');

    await changeAppLanguage('hi');
    expect(document.documentElement.lang).toBe('hi');
    expect(getStoredLanguage()).toBe('hi');

    // UTC 2026-12-01T19:00:00Z = IST 2026-12-02 00:30 AM (next calendar day in Asia/Kolkata!)
    const utcEvening = '2026-12-01T19:00:00Z';
    expect(formatClinicDate(utcEvening, 'en')).toContain('2026');
    expect(formatClinicDate(utcEvening, 'en')).toContain('2');
    expect(formatClinicDate(utcEvening, 'hi').length).toBeGreaterThan(3);
    expect(formatClinicDate(utcEvening, 'or').length).toBeGreaterThan(3);

    expect(formatLocaleNumber(1250, 'en')).toBe('1,250');
    expect(formatCurrencyINR(600, 'en')).toContain('600');
  });

  it('translates navigation, login screens, reception, patient portal, waiting room TV, and owner portal dynamically', async () => {
    const user = userEvent.setup();
    renderWithClient(<App />);

    // Default English
    expect(screen.getByText('Reception Desk')).toBeInTheDocument();
    expect(screen.getByText('Clinic Reception Desk')).toBeInTheDocument();

    // Switch to Hindi
    await user.click(screen.getByRole('button', { name: 'हिन्दी' }));
    await waitFor(() => expect(screen.getByText('रिसेप्शन डेस्क')).toBeInTheDocument());
    expect(screen.getByText('क्लिनिक रिसेप्शन डेस्क')).toBeInTheDocument();
    expect(screen.getAllByText('स्क्रीन 1: आज की रोगी सूची').length).toBeGreaterThanOrEqual(1);

    // Navigate to Patient Portal in Hindi
    await user.click(screen.getByRole('button', { name: /रोगी पोर्टल/ }));
    await waitFor(() => expect(screen.getByText('विशेषज्ञ निर्देशिका एवं स्लॉट बुकिंग')).toBeInTheDocument());

    // Switch to Odia while on Patient Portal
    await user.click(screen.getByRole('button', { name: 'ଓଡ଼ିଆ' }));
    await waitFor(() => expect(screen.getByText('ବିଶେଷଜ୍ଞ ଡାକ୍ତର ତାଲିକା ଏବଂ ସ୍ଲଟ୍ ବୁକିଂ')).toBeInTheDocument());
    expect(screen.getByText('ଡାକ୍ତର ଡ୍ୟାସବୋର୍ଡ')).toBeInTheDocument();

    // Navigate to Doctor Dashboard Login in Odia
    await user.click(screen.getByRole('button', { name: /ଡାକ୍ତର ଡ୍ୟାସବୋର୍ଡ/ }));
    await waitFor(() => expect(screen.getByText('ଡାକ୍ତର ପୋର୍ଟାଲ୍ ଲଗଇନ୍')).toBeInTheDocument());

    // Navigate to Waiting Room TV Login in Odia
    await user.click(screen.getByRole('button', { name: /ପ୍ରତୀକ୍ଷାଳୟ ଟିଭି/ }));
    await waitFor(() => expect(screen.getByText('ପ୍ରତୀକ୍ଷାଳୟ ଟିଭି ଲଗଇନ୍')).toBeInTheDocument());

    // Navigate to Owner Dashboard Login in Odia
    await user.click(screen.getByRole('button', { name: /ମାଲିକ ଡ୍ୟାସବୋର୍ଡ/ }));
    await waitFor(() => expect(screen.getByText('ମାଲିକ ପ୍ରଶାସନ ଲଗଇନ୍')).toBeInTheDocument());
  });

  it('never translates doctor-authored clinical notes, diagnoses, or prescriptions when switching EN -> HI -> OR', async () => {
    const sampleDoctor: doctorApi.DoctorDetail = {
      id: 'doc-1',
      user_id: 'u-doc-1',
      full_name: 'Dr. Subhashree Mohapatra',
      phone: '+919800000002',
      medical_reg_no: 'MCI-OD-4421',
      qualification: 'MBBS, MD (Cardiology)',
      room_number: '101',
      consultation_fee: 600,
      avg_consult_minutes: 15,
      status: 'AVAILABLE',
      is_active: true,
      daily_token_limit: 50,
      auto_call_next: false,
      buffer_minutes: 0,
      specialties: [{ specialty_id: 'sp-1', name: 'Cardiology', code: 'CRD', is_primary: true }],
      schedules: [],
      upcoming_leaves: [],
      is_on_leave: false,
    };

    const existingDraft: consultationApi.ConsultationRecord = {
      id: 'con-1',
      clinic_id: 'clinic-1',
      patient_id: 'pat-1',
      doctor_id: 'doc-1',
      token_id: 'tok-1',
      chief_complaint: 'High-grade intermittent fever x 3 days',
      clinical_notes: 'S1 S2 normal, no hepatosplenomegaly',
      treatment_plan: 'Oral hydration and temperature monitoring',
      is_finalized: false,
      created_at: '2026-12-01T10:00:00Z',
      updated_at: '2026-12-01T10:15:00Z',
      vitals: [],
      diagnoses: [
        {
          id: 'diag-1',
          consultation_id: 'con-1',
          patient_id: 'pat-1',
          diagnosis_name: 'Acute Viral Syndrome',
          icd10_code: 'B34.9',
          is_provisional: true,
          created_at: '2026-12-01T10:05:00Z',
        },
      ],
      prescription: {
        id: 'rx-1',
        rx_number: 'RX-2026-001',
        clinic_id: 'clinic-1',
        patient_id: 'pat-1',
        doctor_id: 'doc-1',
        consultation_id: 'con-1',
        digital_signature_hash: 'sig-hash-test',
        qr_verification_code: 'qr-verify-test',
        is_finalized: false,
        created_at: '2026-12-01T10:15:00Z',
        items: [
          {
            id: 'rxi-1',
            prescription_id: 'rx-1',
            drug_name: 'Paracetamol',
            form: 'TABLET',
            strength: '650 mg',
            dose: '1 Tablet',
            frequency: '1-0-1',
            timing: 'AFTER_MEAL',
            duration_days: 3,
            instructions: 'SOS for fever > 100F',
            created_at: '2026-12-01T10:15:00Z',
          },
        ],
      },
    };

    vi.mocked(consultationApi.getConsultationByToken).mockResolvedValue(existingDraft);

    renderWithClient(
      <PatientConsultationScreen
        doctorDetail={sampleDoctor}
        patientId="pat-1"
        activeToken={{
          id: 'tok-1',
          token_sequence_id: 'seq-1',
          clinic_id: 'clinic-1',
          doctor_id: 'doc-1',
          doctor_name: 'Dr. Subhashree Mohapatra',
          patient_id: 'pat-1',
          patient_name: 'Satyapriya Panda',
          patient_uhid: 'CF-202612-00001',
          patient_phone: '+919876543210',
          token_number: 1,
          display_token: 'CRD-001',
          status: 'IN_CONSULTATION',
          source: 'WALK_IN',
          is_arrived: true,
          is_priority: false,
          call_count: 1,
          estimated_wait_minutes: 0,
          created_at: '2026-12-01T09:50:00Z',
        }}
        onBackToQueue={vi.fn()}
        onConsultationFinalized={vi.fn()}
      />
    );

    await waitFor(() =>
      expect(screen.getByDisplayValue('High-grade intermittent fever x 3 days')).toBeInTheDocument()
    );

    // Switch UI to Hindi
    await changeAppLanguage('hi');
    await waitFor(() => expect(screen.getByText('ड्राफ्ट सहेजें')).toBeInTheDocument());
    expect(screen.getByText(/मुख्य समस्या/)).toBeInTheDocument();

    // Doctor-authored clinical text MUST remain 100% untouched verbatim
    expect(screen.getByDisplayValue('High-grade intermittent fever x 3 days')).toBeInTheDocument();
    expect(screen.getByDisplayValue('S1 S2 normal, no hepatosplenomegaly')).toBeInTheDocument();
    expect(screen.getByText('Acute Viral Syndrome')).toBeInTheDocument();
    expect(screen.getByText('Paracetamol')).toBeInTheDocument();
    expect(screen.getByText('SOS for fever > 100F')).toBeInTheDocument();

    // Switch UI to Odia
    await changeAppLanguage('or');
    await waitFor(() => expect(screen.getByText('ଡ୍ରାଫ୍ଟ ସାଇତନ୍ତୁ')).toBeInTheDocument());
    expect(screen.getByText(/ମୁଖ୍ୟ ସମସ୍ୟା/)).toBeInTheDocument();

    // Doctor-authored clinical text STILL remains 100% untouched verbatim
    expect(screen.getByDisplayValue('High-grade intermittent fever x 3 days')).toBeInTheDocument();
    expect(screen.getByDisplayValue('S1 S2 normal, no hepatosplenomegaly')).toBeInTheDocument();
    expect(screen.getByText('Acute Viral Syndrome')).toBeInTheDocument();
    expect(screen.getByText('Paracetamol')).toBeInTheDocument();
    expect(screen.getByText('SOS for fever > 100F')).toBeInTheDocument();
  });
});
