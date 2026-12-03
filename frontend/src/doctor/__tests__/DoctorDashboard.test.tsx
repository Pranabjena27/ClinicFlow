import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { DoctorDashboard } from '../DoctorDashboard';
import { DoctorQueueConsole } from '../DoctorQueueConsole';
import { PatientConsultationScreen } from '../PatientConsultationScreen';
import * as authApi from '../../services/authApi';
import * as doctorApi from '../../services/doctorApi';
import * as queueApi from '../../services/queueApi';
import * as consultationApi from '../../services/consultationApi';
import type { DoctorDetail, DoctorSummary } from '../../services/doctorApi';
import type { DoctorQueueSnapshot, QueueTokenResponse } from '../../services/queueApi';
import type { ConsultationRecord, PatientMedicalHistory } from '../../services/consultationApi';

vi.mock('../../services/authApi');
vi.mock('../../services/doctorApi');
vi.mock('../../services/queueApi');
vi.mock('../../services/consultationApi');

const mockDoctorSummary: DoctorSummary = {
  id: 'doc-1',
  full_name: 'Dr. Alok Mohapatra',
  qualification: 'MBBS, MD (Cardiology)',
  room_number: 'Cabin 201',
  consultation_fee: 700,
  avg_consult_minutes: 15,
  status: 'AVAILABLE',
  is_active: true,
  is_available: true,
  primary_specialty: { specialty_id: 'spec-1', name: 'Cardiology', code: 'CRD', is_primary: true },
  specialties: [{ specialty_id: 'spec-1', name: 'Cardiology', code: 'CRD', is_primary: true }],
  active_working_days: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
  leave_notice: null,
};

const istWeekday = (() => {
  const istStr = new Date().toLocaleDateString('en-US', { timeZone: 'Asia/Kolkata', weekday: 'short' });
  const map: Record<string, number> = { Mon: 0, Tue: 1, Wed: 2, Thu: 3, Fri: 4, Sat: 5, Sun: 6 };
  return map[istStr] ?? 0;
})();

const mockDoctorDetail: DoctorDetail = {
  id: 'doc-1',
  user_id: 'user-doc-1',
  full_name: 'Dr. Alok Mohapatra',
  email: 'alok@clinicflow.org',
  phone: '+919800000001',
  medical_reg_no: 'MCI-14201',
  qualification: 'MBBS, MD (Cardiology)',
  room_number: 'Cabin 201',
  consultation_fee: 700,
  avg_consult_minutes: 15,
  status: 'AVAILABLE',
  is_active: true,
  daily_token_limit: 40,
  auto_call_next: false,
  buffer_minutes: 0,
  specialties: [{ specialty_id: 'spec-1', name: 'Cardiology', code: 'CRD', is_primary: true }],
  schedules: [
    {
      id: 'sched-1',
      doctor_id: 'doc-1',
      day_of_week: istWeekday,
      day_name: 'Today',
      shift_name: 'Morning OPD',
      start_time: '09:00:00',
      end_time: '13:00:00',
      slot_duration_mins: 15,
      max_online_slots: 16,
      max_walkin_slots: 20,
      is_active: true,
    },
  ],
  upcoming_leaves: [],
  is_on_leave: false,
};

const mockWaitingToken: QueueTokenResponse = {
  id: 'tok-2',
  token_sequence_id: 'seq-1',
  clinic_id: 'clinic-1',
  doctor_id: 'doc-1',
  doctor_name: 'Dr. Alok Mohapatra',
  doctor_specialty: 'Cardiology',
  room_number: 'Cabin 201',
  patient_id: 'pat-2',
  patient_name: 'Suresh Pradhan',
  patient_uhid: 'CF-202612-00002',
  patient_phone: '+919876543210',
  appointment_id: 'apt-2',
  scheduled_slot_time: '10:15:00',
  token_number: 2,
  display_token: 'CRD-002',
  source: 'ONLINE',
  is_arrived: true,
  status: 'WAITING',
  is_priority: false,
  call_count: 0,
  estimated_wait_minutes: 15,
  created_at: new Date().toISOString(),
};

const mockActiveToken: QueueTokenResponse = {
  id: 'tok-1',
  token_sequence_id: 'seq-1',
  clinic_id: 'clinic-1',
  doctor_id: 'doc-1',
  doctor_name: 'Dr. Alok Mohapatra',
  doctor_specialty: 'Cardiology',
  room_number: 'Cabin 201',
  patient_id: 'pat-1',
  patient_name: 'Debendra Jena',
  patient_uhid: 'CF-202612-00001',
  patient_phone: '+919844000001',
  appointment_id: 'apt-1',
  scheduled_slot_time: '10:00:00',
  token_number: 1,
  display_token: 'CRD-001',
  source: 'WALK_IN',
  is_arrived: true,
  status: 'IN_CONSULTATION',
  is_priority: false,
  call_count: 1,
  estimated_wait_minutes: 0,
  created_at: new Date().toISOString(),
};

const mockQueueSnapshot: DoctorQueueSnapshot = {
  doctor_id: 'doc-1',
  doctor_name: 'Dr. Alok Mohapatra',
  specialty: 'Cardiology',
  cabin_number: 'Cabin 201',
  room_number: 'Cabin 201',
  sequence_date: '2026-12-01',
  is_paused: false,
  paused_reason: null,
  total_assigned_tokens: 3,
  ordering_policy: 'APPOINTMENT_TIME_FIRST',
  current_serving: mockActiveToken,
  waiting_queue: [mockWaitingToken],
  on_hold_queue: [],
  skipped_queue: [
    {
      ...mockWaitingToken,
      id: 'tok-3',
      token_number: 3,
      display_token: 'CRD-003',
      patient_name: 'Ananya Das',
      status: 'SKIPPED',
      skip_reason: 'Patient stepped out',
    },
  ],
  completed_count: 1,
};

const mockPatientHistory: PatientMedicalHistory = {
  patient_id: 'pat-1',
  uhid: 'CF-202612-00001',
  full_name: 'Debendra Jena',
  age_years: 54,
  gender: 'MALE',
  phone: '+919844000001',
  blood_group: 'O+',
  known_allergies: 'Aspirin, Ciprofloxacin',
  past_consultations: [
    {
      id: 'cons-old-1',
      clinic_id: 'clinic-1',
      doctor_id: 'doc-1',
      doctor_name: 'Dr. Alok Mohapatra',
      doctor_qualification: 'MBBS, MD (Cardiology)',
      doctor_reg_no: 'MCI-14201',
      doctor_specialty: 'Cardiology',
      patient_id: 'pat-1',
      patient_name: 'Debendra Jena',
      patient_uhid: 'CF-202612-00001',
      patient_age: 54,
      patient_gender: 'MALE',
      chief_complaint: 'Mild headache and dizziness',
      clinical_notes: 'BP mildly elevated.',
      past_medical_history: 'Hypertension x 4 years',
      investigations_ordered: 'Lipid profile',
      treatment_plan: 'Low salt diet',
      advice_instructions: 'Review in 2 weeks',
      follow_up_date: '2026-11-15',
      is_finalized: true,
      finalized_at: '2026-11-01T08:00:00Z',
      addendum_notes: null,
      created_at: '2026-11-01T08:00:00Z',
      updated_at: '2026-11-01T08:00:00Z',
      vitals: [],
      diagnoses: [
        {
          id: 'diag-old-1',
          consultation_id: 'cons-old-1',
          patient_id: 'pat-1',
          diagnosis_name: 'Essential Hypertension',
          icd10_code: 'I10',
          is_provisional: false,
          created_at: '2026-11-01T08:00:00Z',
        },
      ],
      prescription: null,
    },
  ],
  past_prescriptions: [],
  recent_vitals: [],
};

describe('ClinicFlow Doctor Dashboard (Screen 1 & Screen 2)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(doctorApi.fetchDoctors).mockResolvedValue([mockDoctorSummary]);
    vi.mocked(doctorApi.fetchDoctorDetail).mockResolvedValue(mockDoctorDetail);
    vi.mocked(queueApi.getDoctorQueueSnapshot).mockResolvedValue(mockQueueSnapshot);
    vi.mocked(queueApi.createQueueWebSocket).mockImplementation(() => ({ readyState: 3, close: vi.fn() }) as unknown as WebSocket);
    vi.mocked(consultationApi.getDoctorCompletedConsultationsToday).mockResolvedValue([
      {
        consultation_id: 'cons-done-1',
        token_id: 'tok-0',
        display_token: 'CRD-000',
        patient_id: 'pat-0',
        patient_uhid: 'CF-202612-00000',
        patient_name: 'Bikram Swain',
        chief_complaint: 'Routine Echo review',
        finalized_at: new Date().toISOString(),
        has_prescription: true,
        rx_number: 'RX-202612-00001',
      },
    ]);
    vi.mocked(consultationApi.getPatientMedicalHistory).mockResolvedValue(mockPatientHistory);
    vi.mocked(consultationApi.getConsultationByToken).mockResolvedValue(null);
  });

  it('locks Doctor Queue strictly to authenticated doctor own queue unless authorized', async () => {
    vi.mocked(authApi.fetchCurrentUser).mockResolvedValue({
      id: 'user-doc-1',
      full_name: 'Dr. Alok Mohapatra',
      phone: '+919800000001',
      role: 'DOCTOR',
      clinic_id: 'clinic-1',
      clinic_name: 'Kalinga Multi-Specialty Health Centre',
      doctor_id: 'doc-1',
      is_active: true,
      permissions: ['role:doctor'],
    });

    render(<DoctorDashboard />);

    await waitFor(() => {
      expect(screen.getByText('Private Own Queue Only')).toBeInTheDocument();
    });
    expect(screen.queryByLabelText('Select Doctor Queue')).not.toBeInTheDocument();
  });

  it('displays Screen 1 doctor profile, specialty, today schedule, current/waiting/skipped/completed items', async () => {
    render(
      <DoctorQueueConsole
        currentUser={{
          id: 'user-doc-1',
          full_name: 'Dr. Alok Mohapatra',
          phone: '+919800000001',
          role: 'DOCTOR',
          clinic_id: 'clinic-1',
          clinic_name: 'ClinicFlow',
          doctor_id: 'doc-1',
          is_active: true,
          permissions: [],
        }}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('Dr. Alok Mohapatra')).toBeInTheDocument();
      expect(screen.getByText('Cardiology')).toBeInTheDocument();
      expect(screen.getByText(/Morning OPD: 09:00 – 13:00/)).toBeInTheDocument();
      expect(screen.getByText('CRD-001')).toBeInTheDocument();
      expect(screen.getByText('Debendra Jena')).toBeInTheDocument();
      expect(screen.getAllByText('Suresh Pradhan').length).toBeGreaterThan(0);
      expect(screen.getByText('Ananya Das')).toBeInTheDocument();
      expect(screen.getByText('Bikram Swain')).toBeInTheDocument();
    });
  });

  it('blocks Receptionist role from accessing Doctor Dashboard clinical screens', async () => {
    vi.mocked(authApi.fetchCurrentUser).mockResolvedValue({
      id: 'user-rec-1',
      full_name: 'Receptionist Sunita',
      phone: '+919800000013',
      role: 'RECEPTIONIST',
      clinic_id: 'clinic-1',
      clinic_name: 'ClinicFlow',
      doctor_id: null,
      is_active: true,
      permissions: ['role:receptionist'],
    });

    render(<DoctorDashboard />);

    await waitFor(() => {
      expect(screen.getByText('Clinical Access Restricted')).toBeInTheDocument();
    });
  });

  it('completes Screen 2 consultation workflow with vitals BMI, doctor diagnosis, prescription item, and atomic finalization', async () => {
    const finalizedMock: ConsultationRecord = {
      id: 'cons-new-1',
      clinic_id: 'clinic-1',
      doctor_id: 'doc-1',
      doctor_name: 'Dr. Alok Mohapatra',
      doctor_qualification: 'MBBS, MD (Cardiology)',
      doctor_reg_no: 'MCI-14201',
      doctor_specialty: 'Cardiology',
      patient_id: 'pat-1',
      patient_name: 'Debendra Jena',
      patient_uhid: 'CF-202612-00001',
      patient_age: 54,
      patient_gender: 'MALE',
      token_id: 'tok-1',
      chief_complaint: 'Exertional chest tightness for 3 days',
      clinical_notes: 'S1 S2 normal, no murmur.',
      treatment_plan: 'Beta blocker therapy + daily BP monitoring',
      advice_instructions: 'Review with ECG after 7 days',
      follow_up_date: '2026-12-08',
      is_finalized: true,
      finalized_at: new Date().toISOString(),
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      vitals: [],
      diagnoses: [
        {
          id: 'diag-1',
          consultation_id: 'cons-new-1',
          patient_id: 'pat-1',
          diagnosis_name: 'Stable Angina',
          icd10_code: 'I20.9',
          is_provisional: false,
          created_at: new Date().toISOString(),
        },
      ],
      prescription: {
        id: 'rx-1',
        clinic_id: 'clinic-1',
        consultation_id: 'cons-new-1',
        doctor_id: 'doc-1',
        doctor_name: 'Dr. Alok Mohapatra',
        doctor_reg_no: 'MCI-14201',
        patient_id: 'pat-1',
        patient_name: 'Debendra Jena',
        patient_uhid: 'CF-202612-00001',
        rx_number: 'RX-202612-00099',
        digital_signature_hash: 'a'.repeat(64),
        qr_verification_code: '/api/v1/prescriptions/RX-202612-00099/verify?sig=aaaaaaaaaaaaaaaa',
        is_finalized: true,
        created_at: new Date().toISOString(),
        items: [
          {
            id: 'rxi-1',
            prescription_id: 'rx-1',
            drug_name: 'Metoprolol Succinate',
            form: 'TABLET',
            strength: '25 mg',
            dose: '1 Tablet',
            frequency: '1-0-0',
            timing: 'AFTER_MEAL',
            duration_days: 14,
            instructions: 'Take after breakfast',
            created_at: new Date().toISOString(),
          },
        ],
      },
    };

    vi.mocked(consultationApi.finalizeConsultation).mockResolvedValue(finalizedMock);
    const onFinalizedSpy = vi.fn();

    render(
      <PatientConsultationScreen
        doctorDetail={mockDoctorDetail}
        activeToken={mockActiveToken}
        onBackToQueue={vi.fn()}
        onConsultationFinalized={onFinalizedSpy}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('Debendra Jena')).toBeInTheDocument();
      expect(screen.getByText('Aspirin, Ciprofloxacin')).toBeInTheDocument();
      expect(screen.getByText('Mild headache and dizziness')).toBeInTheDocument();
    });

    // Enter Chief Complaint & Treatment Plan
    fireEvent.change(screen.getByLabelText('1. Chief Complaint *'), {
      target: { value: 'Exertional chest tightness for 3 days' },
    });
    fireEvent.change(screen.getByLabelText('5. Treatment Plan (Doctor Authored)'), {
      target: { value: 'Beta blocker therapy + daily BP monitoring' },
    });

    // Enter Doctor Diagnosis
    fireEvent.change(screen.getByPlaceholderText('e.g. Essential Hypertension'), {
      target: { value: 'Stable Angina' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    expect(screen.getByText('Stable Angina')).toBeInTheDocument();

    // Add Prescription Medicine
    fireEvent.change(screen.getByPlaceholderText('Enter medicine name'), {
      target: { value: 'Metoprolol Succinate' },
    });
    fireEvent.change(screen.getByPlaceholderText('e.g. 500 mg'), {
      target: { value: '25 mg' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Add Medicine to Prescription/i }));

    // Trigger Explicit Save & Finalize Confirmation
    fireEvent.click(screen.getByRole('button', { name: /Save & Finalize Consultation/i }));
    await waitFor(() => {
      expect(screen.getByText('Sign & Finalize Consultation?')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Confirm, Finalize & Complete/i }));

    await waitFor(() => {
      expect(consultationApi.finalizeConsultation).toHaveBeenCalledTimes(1);
      expect(onFinalizedSpy).toHaveBeenCalledWith(finalizedMock);
      expect(screen.getByText(/Finalized & Immutable/i)).toBeInTheDocument();
    });
  });
});
