import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  fetchDoctors,
  fetchSpecialties,
  fetchDoctorDetail,
  createDoctor,
  updateDoctor,
  updateDoctorStatus,
  deactivateDoctor,
  activateDoctor,
  assignDoctorSpecialty,
  removeDoctorSpecialty,
  addDoctorSchedule,
  deleteDoctorSchedule,
  addDoctorLeave,
  deleteDoctorLeave,
  updateQueueSettings,
  createSpecialty,
  CreateDoctorPayload,
} from '../services/doctorApi';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { SupportedLanguage } from '../localization';

interface DoctorManagementProps {
  currentLanguage: SupportedLanguage;
}

export const DoctorManagement: React.FC<DoctorManagementProps> = ({ currentLanguage: _currentLanguage }) => {
  const queryClient = useQueryClient();

  // Search & Filter state
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedSpecialtyId, setSelectedSpecialtyId] = useState<string>('');

  // Modals state
  const [isAddDoctorOpen, setIsAddDoctorOpen] = useState(false);
  const [isAddSpecialtyOpen, setIsAddSpecialtyOpen] = useState(false);
  const [selectedDoctorId, setSelectedDoctorId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'profile' | 'specialties' | 'schedules' | 'leaves' | 'queue'>('profile');

  // Form states for Add Doctor
  const [newDoctor, setNewDoctor] = useState<CreateDoctorPayload>({
    full_name: '',
    email: '',
    phone: '',
    password: '',
    medical_reg_no: '',
    qualification: '',
    room_number: '',
    consultation_fee: 500,
    avg_consult_minutes: 15,
    primary_specialty_id: '',
    secondary_specialty_ids: [],
    daily_token_limit: 50,
    auto_call_next: false,
    buffer_minutes: 0,
  });

  // Form states for Add Specialty
  const [newSpecialty, setNewSpecialty] = useState({ name: '', code: '', description: '' });

  // Schedule builder form state
  const [newSchedule, setNewSchedule] = useState({
    day_of_week: 0,
    shift_name: 'Morning Shift',
    start_time: '09:00:00',
    end_time: '13:00:00',
    slot_duration_mins: 15,
    max_online_slots: 10,
    max_walkin_slots: 20,
  });

  // Leave builder form state
  const [newLeave, setNewLeave] = useState({
    start_date: new Date().toISOString().split('T')[0],
    end_date: new Date().toISOString().split('T')[0],
    reason: '',
    leave_type: 'ANNUAL' as 'ANNUAL' | 'CASUAL' | 'SICK' | 'CONFERENCE',
  });

  // Error & Feedback notices
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  // Queries
  const { data: specialties = [] } = useQuery({
    queryKey: ['specialties'],
    queryFn: () => fetchSpecialties(false),
  });

  const {
    data: doctors = [],
    isLoading: isLoadingDoctors,
  } = useQuery({
    queryKey: ['doctors', selectedSpecialtyId, searchTerm],
    queryFn: () =>
      fetchDoctors({
        specialty_id: selectedSpecialtyId || undefined,
        search: searchTerm || undefined,
      }),
  });

  const {
    data: doctorDetail,
    refetch: refetchDetail,
  } = useQuery({
    queryKey: ['doctor-detail', selectedDoctorId],
    queryFn: () => (selectedDoctorId ? fetchDoctorDetail(selectedDoctorId) : Promise.reject()),
    enabled: !!selectedDoctorId,
  });

  // Mutations
  const createDoctorMutation = useMutation({
    mutationFn: createDoctor,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['doctors'] });
      setIsAddDoctorOpen(false);
      setActionSuccess('Doctor successfully registered with primary schedule & credentials.');
      setTimeout(() => setActionSuccess(null), 4000);
    },
    onError: (err: any) => {
      setActionError(err.response?.data?.error?.message || err.response?.data?.detail || 'Failed to create doctor');
    },
  });

  const createSpecialtyMutation = useMutation({
    mutationFn: createSpecialty,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['specialties'] });
      setIsAddSpecialtyOpen(false);
      setActionSuccess('Specialty successfully added.');
      setTimeout(() => setActionSuccess(null), 4000);
    },
    onError: (err: any) => {
      setActionError(err.response?.data?.error?.message || 'Failed to create specialty');
    },
  });

  // Quick action mutations
  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => updateDoctorStatus(id, status),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['doctors'] });
      if (selectedDoctorId) queryClient.invalidateQueries({ queryKey: ['doctor-detail', selectedDoctorId] });
    },
  });

  const deactivationMutation = useMutation({
    mutationFn: (id: string) => deactivateDoctor(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['doctors'] });
      if (selectedDoctorId) queryClient.invalidateQueries({ queryKey: ['doctor-detail', selectedDoctorId] });
      setActionSuccess('Doctor deactivated.');
      setTimeout(() => setActionSuccess(null), 3000);
    },
  });

  const activationMutation = useMutation({
    mutationFn: (id: string) => activateDoctor(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['doctors'] });
      if (selectedDoctorId) queryClient.invalidateQueries({ queryKey: ['doctor-detail', selectedDoctorId] });
      setActionSuccess('Doctor reactivated.');
      setTimeout(() => setActionSuccess(null), 3000);
    },
  });

  // Calculate statistics
  const totalDoctors = doctors.length;
  const activeDoctors = doctors.filter((d) => d.is_active && d.status !== 'OFF_DUTY').length;
  const onLeaveDoctors = doctors.filter((d) => !!d.leave_notice).length;
  const totalSpecialties = specialties.length;

  const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

  return (
    <div className="space-y-6">
      {/* Toast Feedback */}
      {actionSuccess && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-3 rounded-xl flex items-center justify-between text-sm shadow-sm animate-fade-in">
          <div className="flex items-center gap-2">
            <span className="text-emerald-500 font-bold">✓</span>
            <span>{actionSuccess}</span>
          </div>
          <button onClick={() => setActionSuccess(null)} className="text-emerald-600 hover:text-emerald-900 font-bold">
            ✕
          </button>
        </div>
      )}

      {actionError && (
        <div className="bg-rose-50 border border-rose-200 text-rose-800 px-4 py-3 rounded-xl flex items-center justify-between text-sm shadow-sm animate-fade-in">
          <div className="flex items-center gap-2">
            <span className="text-rose-500 font-bold">⚠</span>
            <span>{actionError}</span>
          </div>
          <button onClick={() => setActionError(null)} className="text-rose-600 hover:text-rose-900 font-bold">
            ✕
          </button>
        </div>
      )}

      {/* Header and Actions */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl sm:text-2xl font-black text-slate-900">Doctor & Specialty Administration</h2>
          <p className="text-xs sm:text-sm text-slate-500">
            Configure multi-specialty clinical staff, weekly shift schedules, leave calendar, and queue thresholds.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Button
            variant="outline"
            onClick={() => setIsAddSpecialtyOpen(true)}
            className="text-xs flex items-center gap-1.5"
          >
            <span>+ Add Specialty</span>
          </Button>
          <Button
            variant="primary"
            onClick={() => {
              if (specialties.length > 0) {
                setNewDoctor((prev) => ({ ...prev, primary_specialty_id: specialties[0].id }));
              }
              setIsAddDoctorOpen(true);
            }}
            className="text-xs flex items-center gap-1.5"
          >
            <span>+ Onboard Doctor</span>
          </Button>
        </div>
      </div>

      {/* KPI Stats Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card title="Total Doctors" subtitle="Accredited Staff" className="bg-white">
          <div className="text-3xl font-black text-blue-600">{totalDoctors}</div>
        </Card>
        <Card title="Active On Duty" subtitle="Consulting Today" className="bg-white">
          <div className="text-3xl font-black text-emerald-600">{activeDoctors}</div>
        </Card>
        <Card title="On Leave" subtitle="Blocked Slots" className="bg-white">
          <div className="text-3xl font-black text-amber-500">{onLeaveDoctors}</div>
        </Card>
        <Card title="Specialties" subtitle="Clinical Disciplines" className="bg-white">
          <div className="text-3xl font-black text-indigo-600">{totalSpecialties}</div>
        </Card>
      </div>

      {/* Search & Filter Toolbar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div className="flex-1 min-w-[240px]">
          <input
            type="text"
            placeholder="Search by doctor name, qualification, or cabin room..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full text-xs sm:text-sm px-3.5 py-2.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs font-semibold text-slate-500">Filter Specialty:</span>
          <select
            value={selectedSpecialtyId}
            onChange={(e) => setSelectedSpecialtyId(e.target.value)}
            className="text-xs sm:text-sm px-3 py-2 rounded-lg border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">All Specialties ({specialties.length})</option>
            {specialties.map((spec) => (
              <option key={spec.id} value={spec.id}>
                {spec.name} ({spec.doctor_count} doctors)
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Doctors Table / Cards */}
      <div className="bg-white rounded-xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs sm:text-sm">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold uppercase text-[11px] tracking-wider">
              <tr>
                <th className="py-3 px-4">Doctor & Qualification</th>
                <th className="py-3 px-4">Specialties</th>
                <th className="py-3 px-4">Cabin & Fee</th>
                <th className="py-3 px-4">Working Days</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {doctors.map((doc) => {
                const statusColors = {
                  AVAILABLE: 'bg-emerald-50 text-emerald-700 border-emerald-200',
                  ON_BREAK: 'bg-amber-50 text-amber-700 border-amber-200',
                  IN_CONSULTATION: 'bg-blue-50 text-blue-700 border-blue-200',
                  OFF_DUTY: 'bg-slate-100 text-slate-600 border-slate-200',
                };

                return (
                  <tr key={doc.id} className={`hover:bg-slate-50/70 transition-colors ${!doc.is_active ? 'opacity-60 bg-slate-50/30' : ''}`}>
                    <td className="py-3 px-4">
                      <div className="font-bold text-slate-900 flex items-center gap-2">
                        <span>{doc.full_name}</span>
                        {!doc.is_active && (
                          <span className="text-[10px] bg-rose-100 text-rose-700 px-1.5 py-0.5 rounded font-bold">
                            Deactivated
                          </span>
                        )}
                      </div>
                      <div className="text-xs text-slate-500">{doc.qualification}</div>
                      {doc.leave_notice && (
                        <div className="mt-1 text-[11px] text-amber-600 font-medium flex items-center gap-1">
                          <span>📅</span> {doc.leave_notice}
                        </div>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex flex-wrap gap-1">
                        {doc.primary_specialty && (
                          <span className="bg-blue-50 text-blue-700 border border-blue-200 text-[11px] px-2 py-0.5 rounded-full font-semibold">
                            ★ {doc.primary_specialty.name}
                          </span>
                        )}
                        {doc.specialties
                          .filter((s) => !s.is_primary)
                          .map((s) => (
                            <span
                              key={s.specialty_id}
                              className="bg-slate-100 text-slate-700 border border-slate-200 text-[10px] px-1.5 py-0.5 rounded-full"
                            >
                              {s.name}
                            </span>
                          ))}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-800">{doc.room_number}</div>
                      <div className="text-xs text-slate-500">₹{doc.consultation_fee} • {doc.avg_consult_minutes}m</div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex flex-wrap gap-1">
                        {DAYS.map((d) => {
                          const isWorking = doc.active_working_days.includes(d);
                          return (
                            <span
                              key={d}
                              className={`text-[10px] px-1.5 py-0.5 rounded font-mono ${
                                isWorking ? 'bg-teal-50 text-teal-700 border border-teal-200 font-bold' : 'text-slate-300'
                              }`}
                            >
                              {d}
                            </span>
                          );
                        })}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <select
                        value={doc.status}
                        onChange={(e) => statusMutation.mutate({ id: doc.id, status: e.target.value })}
                        disabled={!doc.is_active}
                        className={`text-xs font-semibold px-2 py-1 rounded-full border focus:outline-none ${
                          statusColors[doc.status] || 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        <option value="AVAILABLE">AVAILABLE</option>
                        <option value="ON_BREAK">ON_BREAK</option>
                        <option value="IN_CONSULTATION">IN_CONSULTATION</option>
                        <option value="OFF_DUTY">OFF_DUTY</option>
                      </select>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <Button
                          variant="outline"
                          onClick={() => {
                            setSelectedDoctorId(doc.id);
                            setActiveTab('profile');
                          }}
                          className="text-xs px-2.5 py-1.5"
                        >
                          Configure
                        </Button>
                        {doc.is_active ? (
                          <Button
                            variant="destructive"
                            onClick={() => {
                              if (window.confirm(`Deactivate Dr. ${doc.full_name}? They will be removed from booking.`)) {
                                deactivationMutation.mutate(doc.id);
                              }
                            }}
                            className="text-xs px-2.5 py-1.5"
                          >
                            Deactivate
                          </Button>
                        ) : (
                          <Button
                            variant="secondary"
                            onClick={() => activationMutation.mutate(doc.id)}
                            className="text-xs px-2.5 py-1.5"
                          >
                            Activate
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
              {doctors.length === 0 && !isLoadingDoctors && (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-400">
                    No doctors match the selected search criteria.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* --------------------------------------------------------------------- */}
      {/* Configure Doctor Modal (Tabs: Profile, Specialties, Schedules, Leaves, Queue) */}
      {/* --------------------------------------------------------------------- */}
      {selectedDoctorId && doctorDetail && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-white rounded-2xl max-w-3xl w-full shadow-2xl border border-slate-200 overflow-hidden my-8">
            {/* Modal Header */}
            <div className="bg-slate-900 text-white p-6 flex items-center justify-between">
              <div>
                <div className="text-xs text-blue-400 uppercase tracking-wider font-semibold">Doctor Configuration</div>
                <h3 className="text-xl font-bold">{doctorDetail.full_name}</h3>
                <p className="text-xs text-slate-300">
                  Reg No: {doctorDetail.medical_reg_no} • Cabin: {doctorDetail.room_number} • Fee: ₹{doctorDetail.consultation_fee}
                </p>
              </div>
              <button
                onClick={() => setSelectedDoctorId(null)}
                className="text-slate-400 hover:text-white text-xl font-bold p-1"
              >
                ✕
              </button>
            </div>

            {/* Modal Navigation Tabs */}
            <div className="flex border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
              <button
                onClick={() => setActiveTab('profile')}
                className={`py-3 px-4 border-b-2 transition-colors ${
                  activeTab === 'profile' ? 'border-blue-600 text-blue-600 bg-white font-bold' : 'border-transparent hover:text-slate-900'
                }`}
              >
                Profile & Fees
              </button>
              <button
                onClick={() => setActiveTab('specialties')}
                className={`py-3 px-4 border-b-2 transition-colors ${
                  activeTab === 'specialties' ? 'border-blue-600 text-blue-600 bg-white font-bold' : 'border-transparent hover:text-slate-900'
                }`}
              >
                Specialties ({doctorDetail.specialties.length})
              </button>
              <button
                onClick={() => setActiveTab('schedules')}
                className={`py-3 px-4 border-b-2 transition-colors ${
                  activeTab === 'schedules' ? 'border-blue-600 text-blue-600 bg-white font-bold' : 'border-transparent hover:text-slate-900'
                }`}
              >
                Working Schedules ({doctorDetail.schedules.length})
              </button>
              <button
                onClick={() => setActiveTab('leaves')}
                className={`py-3 px-4 border-b-2 transition-colors ${
                  activeTab === 'leaves' ? 'border-blue-600 text-blue-600 bg-white font-bold' : 'border-transparent hover:text-slate-900'
                }`}
              >
                Leaves & Holidays ({doctorDetail.upcoming_leaves.length})
              </button>
              <button
                onClick={() => setActiveTab('queue')}
                className={`py-3 px-4 border-b-2 transition-colors ${
                  activeTab === 'queue' ? 'border-blue-600 text-blue-600 bg-white font-bold' : 'border-transparent hover:text-slate-900'
                }`}
              >
                Queue Settings
              </button>
            </div>

            {/* Tab Body */}
            <div className="p-6 max-h-[60vh] overflow-y-auto space-y-6">
              {/* Tab 1: Profile & Fees */}
              {activeTab === 'profile' && (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="text-xs font-semibold text-slate-700">Phone Number</label>
                      <input
                        type="text"
                        defaultValue={doctorDetail.phone}
                        id="doc-edit-phone"
                        className="w-full text-xs p-2.5 rounded-lg border border-slate-300 mt-1"
                      />
                    </div>
                    <div>
                      <label className="text-xs font-semibold text-slate-700">Email Address</label>
                      <input
                        type="email"
                        defaultValue={doctorDetail.email || ''}
                        id="doc-edit-email"
                        className="w-full text-xs p-2.5 rounded-lg border border-slate-300 mt-1"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="text-xs font-semibold text-slate-700">Qualification</label>
                      <input
                        type="text"
                        defaultValue={doctorDetail.qualification}
                        id="doc-edit-qual"
                        className="w-full text-xs p-2.5 rounded-lg border border-slate-300 mt-1"
                      />
                    </div>
                    <div>
                      <label className="text-xs font-semibold text-slate-700">Consultation Room / Cabin</label>
                      <input
                        type="text"
                        defaultValue={doctorDetail.room_number}
                        id="doc-edit-room"
                        className="w-full text-xs p-2.5 rounded-lg border border-slate-300 mt-1"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="text-xs font-semibold text-slate-700">Consultation Fee (₹)</label>
                      <input
                        type="number"
                        defaultValue={doctorDetail.consultation_fee}
                        id="doc-edit-fee"
                        className="w-full text-xs p-2.5 rounded-lg border border-slate-300 mt-1"
                      />
                    </div>
                    <div>
                      <label className="text-xs font-semibold text-slate-700">Average Consultation Duration (Mins)</label>
                      <input
                        type="number"
                        defaultValue={doctorDetail.avg_consult_minutes}
                        id="doc-edit-mins"
                        className="w-full text-xs p-2.5 rounded-lg border border-slate-300 mt-1"
                      />
                    </div>
                  </div>

                  <div className="pt-4 border-t flex justify-end">
                    <Button
                      variant="primary"
                      onClick={async () => {
                        const phone = (document.getElementById('doc-edit-phone') as HTMLInputElement).value;
                        const email = (document.getElementById('doc-edit-email') as HTMLInputElement).value;
                        const qual = (document.getElementById('doc-edit-qual') as HTMLInputElement).value;
                        const room = (document.getElementById('doc-edit-room') as HTMLInputElement).value;
                        const fee = parseFloat((document.getElementById('doc-edit-fee') as HTMLInputElement).value);
                        const mins = parseInt((document.getElementById('doc-edit-mins') as HTMLInputElement).value);

                        try {
                          await updateDoctor(doctorDetail.id, {
                            phone,
                            email: email || undefined,
                            qualification: qual,
                            room_number: room,
                            consultation_fee: fee,
                            avg_consult_minutes: mins,
                          });
                          queryClient.invalidateQueries({ queryKey: ['doctors'] });
                          refetchDetail();
                          setActionSuccess('Doctor profile updated successfully.');
                          setTimeout(() => setActionSuccess(null), 3000);
                        } catch (err: any) {
                          setActionError(err.response?.data?.error?.message || 'Update failed');
                        }
                      }}
                    >
                      Save Profile Changes
                    </Button>
                  </div>
                </div>
              )}

              {/* Tab 2: Specialties */}
              {activeTab === 'specialties' && (
                <div className="space-y-4">
                  <div className="space-y-2">
                    <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider">Assigned Specialties</h4>
                    <div className="divide-y border rounded-xl overflow-hidden">
                      {doctorDetail.specialties.map((spec) => (
                        <div key={spec.specialty_id} className="p-3 flex items-center justify-between bg-white text-xs">
                          <div>
                            <span className="font-bold text-slate-900">{spec.name}</span>
                            <span className="text-slate-400 font-mono ml-2">({spec.code})</span>
                            {spec.is_primary && (
                              <span className="ml-2 bg-blue-100 text-blue-700 text-[10px] px-2 py-0.5 rounded-full font-bold">
                                PRIMARY
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-2">
                            {!spec.is_primary && (
                              <button
                                onClick={async () => {
                                  await assignDoctorSpecialty(doctorDetail.id, spec.specialty_id, true);
                                  refetchDetail();
                                  queryClient.invalidateQueries({ queryKey: ['doctors'] });
                                }}
                                className="text-blue-600 hover:underline font-semibold"
                              >
                                Make Primary
                              </button>
                            )}
                            {doctorDetail.specialties.length > 1 && (
                              <button
                                onClick={async () => {
                                  try {
                                    await removeDoctorSpecialty(doctorDetail.id, spec.specialty_id);
                                    refetchDetail();
                                    queryClient.invalidateQueries({ queryKey: ['doctors'] });
                                  } catch (err: any) {
                                    setActionError(err.response?.data?.error?.message || 'Cannot remove specialty');
                                  }
                                }}
                                className="text-rose-600 hover:underline"
                              >
                                Remove
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Assign Additional Specialty Form */}
                  <div className="bg-slate-50 p-4 rounded-xl border space-y-3">
                    <h5 className="text-xs font-bold text-slate-800">Assign Additional Specialty</h5>
                    <div className="flex items-center gap-3">
                      <select id="add-sec-spec-id" className="flex-1 text-xs p-2 rounded-lg border bg-white">
                        {specialties
                          .filter((s) => !doctorDetail.specialties.some((ds) => ds.specialty_id === s.id))
                          .map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.name} ({s.code})
                            </option>
                          ))}
                      </select>
                      <Button
                        variant="primary"
                        className="text-xs px-3 py-1.5"
                        onClick={async () => {
                          const specEl = document.getElementById('add-sec-spec-id') as HTMLSelectElement;
                          if (!specEl || !specEl.value) return;
                          try {
                            await assignDoctorSpecialty(doctorDetail.id, specEl.value, false);
                            refetchDetail();
                            queryClient.invalidateQueries({ queryKey: ['doctors'] });
                          } catch (err: any) {
                            setActionError(err.response?.data?.error?.message || 'Failed to assign specialty');
                          }
                        }}
                      >
                        + Assign
                      </Button>
                    </div>
                  </div>
                </div>
              )}

              {/* Tab 3: Schedules */}
              {activeTab === 'schedules' && (
                <div className="space-y-4">
                  <div className="space-y-2">
                    <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider">Weekly Working Shifts</h4>
                    <div className="divide-y border rounded-xl overflow-hidden">
                      {doctorDetail.schedules.map((sched) => (
                        <div key={sched.id} className="p-3 flex items-center justify-between bg-white text-xs">
                          <div>
                            <span className="font-bold text-slate-900 w-24 inline-block">{sched.day_name}</span>
                            <span className="font-semibold text-slate-700 ml-2">{sched.shift_name}</span>
                            <span className="text-blue-600 font-mono ml-2">
                              {sched.start_time.slice(0, 5)} - {sched.end_time.slice(0, 5)}
                            </span>
                            <span className="text-slate-400 ml-2 text-[11px]">
                              ({sched.slot_duration_mins}m slots • max {sched.max_online_slots} online / {sched.max_walkin_slots} walk-in)
                            </span>
                          </div>
                          <button
                            onClick={async () => {
                              try {
                                await deleteDoctorSchedule(doctorDetail.id, sched.id);
                                refetchDetail();
                                queryClient.invalidateQueries({ queryKey: ['doctors'] });
                              } catch (err: any) {
                                setActionError(err.response?.data?.error?.message || 'Failed to delete shift');
                              }
                            }}
                            className="text-rose-600 hover:underline font-semibold"
                          >
                            Delete
                          </button>
                        </div>
                      ))}
                      {doctorDetail.schedules.length === 0 && (
                        <div className="p-4 text-center text-slate-400 text-xs">No active schedules configured.</div>
                      )}
                    </div>
                  </div>

                  {/* Add New Schedule Shift Form */}
                  <div className="bg-slate-50 p-4 rounded-xl border space-y-3">
                    <h5 className="text-xs font-bold text-slate-800">Add New Weekly Shift (Validates Overlaps)</h5>
                    <div className="grid grid-cols-3 gap-3">
                      <div>
                        <label className="text-[11px] font-semibold text-slate-600">Day of Week</label>
                        <select
                          value={newSchedule.day_of_week}
                          onChange={(e) => setNewSchedule({ ...newSchedule, day_of_week: parseInt(e.target.value) })}
                          className="w-full text-xs p-2 rounded-lg border bg-white mt-1"
                        >
                          {['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'].map((d, i) => (
                            <option key={d} value={i}>
                              {d}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="text-[11px] font-semibold text-slate-600">Shift Name</label>
                        <input
                          type="text"
                          value={newSchedule.shift_name}
                          onChange={(e) => setNewSchedule({ ...newSchedule, shift_name: e.target.value })}
                          className="w-full text-xs p-2 rounded-lg border mt-1"
                        />
                      </div>
                      <div>
                        <label className="text-[11px] font-semibold text-slate-600">Slot Duration (Mins)</label>
                        <input
                          type="number"
                          value={newSchedule.slot_duration_mins}
                          onChange={(e) => setNewSchedule({ ...newSchedule, slot_duration_mins: parseInt(e.target.value) })}
                          className="w-full text-xs p-2 rounded-lg border mt-1"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-4 gap-3">
                      <div>
                        <label className="text-[11px] font-semibold text-slate-600">Start Time</label>
                        <input
                          type="time"
                          step="1"
                          value={newSchedule.start_time.slice(0, 5)}
                          onChange={(e) => setNewSchedule({ ...newSchedule, start_time: `${e.target.value}:00` })}
                          className="w-full text-xs p-2 rounded-lg border mt-1"
                        />
                      </div>
                      <div>
                        <label className="text-[11px] font-semibold text-slate-600">End Time</label>
                        <input
                          type="time"
                          step="1"
                          value={newSchedule.end_time.slice(0, 5)}
                          onChange={(e) => setNewSchedule({ ...newSchedule, end_time: `${e.target.value}:00` })}
                          className="w-full text-xs p-2 rounded-lg border mt-1"
                        />
                      </div>
                      <div>
                        <label className="text-[11px] font-semibold text-slate-600">Max Online</label>
                        <input
                          type="number"
                          value={newSchedule.max_online_slots}
                          onChange={(e) => setNewSchedule({ ...newSchedule, max_online_slots: parseInt(e.target.value) })}
                          className="w-full text-xs p-2 rounded-lg border mt-1"
                        />
                      </div>
                      <div>
                        <label className="text-[11px] font-semibold text-slate-600">Max Walk-in</label>
                        <input
                          type="number"
                          value={newSchedule.max_walkin_slots}
                          onChange={(e) => setNewSchedule({ ...newSchedule, max_walkin_slots: parseInt(e.target.value) })}
                          className="w-full text-xs p-2 rounded-lg border mt-1"
                        />
                      </div>
                    </div>

                    <div className="flex justify-end">
                      <Button
                        variant="primary"
                        className="text-xs px-3 py-1.5"
                        onClick={async () => {
                          try {
                            await addDoctorSchedule(doctorDetail.id, newSchedule);
                            refetchDetail();
                            queryClient.invalidateQueries({ queryKey: ['doctors'] });
                            setActionSuccess('Shift added without conflict.');
                            setTimeout(() => setActionSuccess(null), 3000);
                          } catch (err: any) {
                            setActionError(err.response?.data?.error?.message || err.response?.data?.detail || 'Schedule conflict');
                          }
                        }}
                      >
                        + Add Shift
                      </Button>
                    </div>
                  </div>
                </div>
              )}

              {/* Tab 4: Leaves & Holidays */}
              {activeTab === 'leaves' && (
                <div className="space-y-4">
                  <div className="space-y-2">
                    <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider">Scheduled Leaves & Holidays</h4>
                    <div className="divide-y border rounded-xl overflow-hidden">
                      {doctorDetail.upcoming_leaves.map((leave) => (
                        <div key={leave.id} className="p-3 flex items-center justify-between bg-white text-xs">
                          <div>
                            <span className="font-bold text-slate-900">
                              {leave.start_date} to {leave.end_date}
                            </span>
                            <span className="ml-2 bg-amber-100 text-amber-800 text-[10px] px-2 py-0.5 rounded-full font-bold uppercase">
                              {leave.leave_type}
                            </span>
                            <div className="text-slate-500 mt-0.5">{leave.reason}</div>
                          </div>
                          <button
                            onClick={async () => {
                              try {
                                await deleteDoctorLeave(doctorDetail.id, leave.id);
                                refetchDetail();
                                queryClient.invalidateQueries({ queryKey: ['doctors'] });
                                setActionSuccess('Leave cancelled.');
                                setTimeout(() => setActionSuccess(null), 3000);
                              } catch (err: any) {
                                setActionError(err.response?.data?.error?.message || 'Failed to delete leave');
                              }
                            }}
                            className="text-rose-600 hover:underline font-semibold"
                          >
                            Cancel Leave
                          </button>
                        </div>
                      ))}
                      {doctorDetail.upcoming_leaves.length === 0 && (
                        <div className="p-4 text-center text-slate-400 text-xs">No upcoming leaves scheduled.</div>
                      )}
                    </div>
                  </div>

                  {/* Add Leave Form */}
                  <div className="bg-slate-50 p-4 rounded-xl border space-y-3">
                    <h5 className="text-xs font-bold text-slate-800">Schedule Leave / Block Slots</h5>
                    <div className="grid grid-cols-3 gap-3">
                      <div>
                        <label className="text-[11px] font-semibold text-slate-600">Start Date</label>
                        <input
                          type="date"
                          value={newLeave.start_date}
                          onChange={(e) => setNewLeave({ ...newLeave, start_date: e.target.value })}
                          className="w-full text-xs p-2 rounded-lg border mt-1"
                        />
                      </div>
                      <div>
                        <label className="text-[11px] font-semibold text-slate-600">End Date</label>
                        <input
                          type="date"
                          value={newLeave.end_date}
                          onChange={(e) => setNewLeave({ ...newLeave, end_date: e.target.value })}
                          className="w-full text-xs p-2 rounded-lg border mt-1"
                        />
                      </div>
                      <div>
                        <label className="text-[11px] font-semibold text-slate-600">Leave Type</label>
                        <select
                          value={newLeave.leave_type}
                          onChange={(e) => setNewLeave({ ...newLeave, leave_type: e.target.value as any })}
                          className="w-full text-xs p-2 rounded-lg border bg-white mt-1"
                        >
                          <option value="ANNUAL">Annual Leave</option>
                          <option value="CASUAL">Casual Leave</option>
                          <option value="SICK">Medical / Sick</option>
                          <option value="CONFERENCE">Conference / CME</option>
                        </select>
                      </div>
                    </div>
                    <div>
                      <label className="text-[11px] font-semibold text-slate-600">Reason / Notice to Display</label>
                      <input
                        type="text"
                        placeholder="e.g. Attending Cardiology Summit / Family Emergency"
                        value={newLeave.reason}
                        onChange={(e) => setNewLeave({ ...newLeave, reason: e.target.value })}
                        className="w-full text-xs p-2 rounded-lg border mt-1"
                      />
                    </div>
                    <div className="flex justify-end">
                      <Button
                        variant="primary"
                        className="text-xs px-3 py-1.5"
                        onClick={async () => {
                          if (!newLeave.reason.trim()) {
                            setActionError('Leave reason is required');
                            return;
                          }
                          try {
                            await addDoctorLeave(doctorDetail.id, newLeave);
                            refetchDetail();
                            queryClient.invalidateQueries({ queryKey: ['doctors'] });
                            setActionSuccess('Doctor leave booked. Slot generation blocked.');
                            setTimeout(() => setActionSuccess(null), 3000);
                          } catch (err: any) {
                            setActionError(err.response?.data?.error?.message || 'Failed to book leave');
                          }
                        }}
                      >
                        + Book Leave
                      </Button>
                    </div>
                  </div>
                </div>
              )}

              {/* Tab 5: Queue Settings */}
              {activeTab === 'queue' && (
                <div className="space-y-4">
                  <div className="space-y-3 bg-slate-50 p-4 rounded-xl border">
                    <h5 className="text-xs font-bold text-slate-800">Doctor-Specific Queue Parameters</h5>
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="text-xs font-semibold text-slate-700">Daily Token Limit</label>
                        <input
                          type="number"
                          id="queue-limit"
                          defaultValue={doctorDetail.daily_token_limit}
                          className="w-full text-xs p-2.5 rounded-lg border mt-1"
                        />
                        <p className="text-[11px] text-slate-500 mt-1">Maximum tokens issued per day before auto-cutoff.</p>
                      </div>
                      <div>
                        <label className="text-xs font-semibold text-slate-700">Buffer Time Between Consultations (Mins)</label>
                        <input
                          type="number"
                          id="queue-buffer"
                          defaultValue={doctorDetail.buffer_minutes}
                          className="w-full text-xs p-2.5 rounded-lg border mt-1"
                        />
                        <p className="text-[11px] text-slate-500 mt-1">Rest or preparation gap between consecutive patients.</p>
                      </div>
                    </div>

                    <div className="flex items-center gap-3 pt-2">
                      <input
                        type="checkbox"
                        id="queue-autocall"
                        defaultChecked={doctorDetail.auto_call_next}
                        className="w-4 h-4 rounded text-blue-600 focus:ring-blue-500"
                      />
                      <label htmlFor="queue-autocall" className="text-xs font-semibold text-slate-800 cursor-pointer">
                        Enable Auto-Call Next Patient upon Consultation Completion
                      </label>
                    </div>

                    <div className="flex justify-end pt-3">
                      <Button
                        variant="primary"
                        onClick={async () => {
                          const limit = parseInt((document.getElementById('queue-limit') as HTMLInputElement).value);
                          const buffer = parseInt((document.getElementById('queue-buffer') as HTMLInputElement).value);
                          const autocall = (document.getElementById('queue-autocall') as HTMLInputElement).checked;

                          try {
                            await updateQueueSettings(doctorDetail.id, {
                              daily_token_limit: limit,
                              buffer_minutes: buffer,
                              auto_call_next: autocall,
                            });
                            refetchDetail();
                            setActionSuccess('Queue settings saved.');
                            setTimeout(() => setActionSuccess(null), 3000);
                          } catch (err: any) {
                            setActionError(err.response?.data?.error?.message || 'Failed to update queue settings');
                          }
                        }}
                      >
                        Save Queue Configuration
                      </Button>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Modal Footer */}
            <div className="p-4 bg-slate-50 border-t flex justify-end">
              <Button variant="outline" onClick={() => setSelectedDoctorId(null)}>
                Close
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* --------------------------------------------------------------------- */}
      {/* Add Doctor Modal */}
      {/* --------------------------------------------------------------------- */}
      {isAddDoctorOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-white rounded-2xl max-w-2xl w-full shadow-2xl border border-slate-200 overflow-hidden my-8">
            <div className="bg-blue-600 text-white p-6 flex items-center justify-between">
              <div>
                <h3 className="text-xl font-bold">Onboard New Doctor</h3>
                <p className="text-xs text-blue-100">Creates user account, clinical profile, and initial schedule.</p>
              </div>
              <button onClick={() => setIsAddDoctorOpen(false)} className="text-blue-200 hover:text-white text-xl font-bold">
                ✕
              </button>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                createDoctorMutation.mutate(newDoctor);
              }}
              className="p-6 space-y-4 max-h-[70vh] overflow-y-auto"
            >
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-semibold text-slate-700">Full Name *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Dr. Ramesh Kumar"
                    value={newDoctor.full_name}
                    onChange={(e) => setNewDoctor({ ...newDoctor, full_name: e.target.value })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">Phone Number *</label>
                  <input
                    type="tel"
                    required
                    placeholder="+919800000099"
                    value={newDoctor.phone}
                    onChange={(e) => setNewDoctor({ ...newDoctor, phone: e.target.value })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-semibold text-slate-700">Email Address</label>
                  <input
                    type="email"
                    placeholder="doctor@clinicflow.example.com"
                    value={newDoctor.email}
                    onChange={(e) => setNewDoctor({ ...newDoctor, email: e.target.value })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">Temporary Password *</label>
                  <input
                    type="password"
                    required
                    placeholder="Min 6 characters"
                    value={newDoctor.password}
                    onChange={(e) => setNewDoctor({ ...newDoctor, password: e.target.value })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-semibold text-slate-700">Medical Reg No (MCI / State) *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. MCI-99201"
                    value={newDoctor.medical_reg_no}
                    onChange={(e) => setNewDoctor({ ...newDoctor, medical_reg_no: e.target.value })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">Qualifications *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. MBBS, MD (Medicine)"
                    value={newDoctor.qualification}
                    onChange={(e) => setNewDoctor({ ...newDoctor, qualification: e.target.value })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-4">
                <div>
                  <label className="text-xs font-semibold text-slate-700">Cabin / Room *</label>
                  <input
                    type="text"
                    required
                    placeholder="Cabin 115"
                    value={newDoctor.room_number}
                    onChange={(e) => setNewDoctor({ ...newDoctor, room_number: e.target.value })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">Consultation Fee (₹) *</label>
                  <input
                    type="number"
                    required
                    value={newDoctor.consultation_fee}
                    onChange={(e) => setNewDoctor({ ...newDoctor, consultation_fee: parseFloat(e.target.value) })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-700">Avg Consult Mins *</label>
                  <input
                    type="number"
                    required
                    value={newDoctor.avg_consult_minutes}
                    onChange={(e) => setNewDoctor({ ...newDoctor, avg_consult_minutes: parseInt(e.target.value) })}
                    className="w-full text-xs p-2.5 rounded-lg border mt-1"
                  />
                </div>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-700">Primary Specialty *</label>
                <select
                  required
                  value={newDoctor.primary_specialty_id}
                  onChange={(e) => setNewDoctor({ ...newDoctor, primary_specialty_id: e.target.value })}
                  className="w-full text-xs p-2.5 rounded-lg border bg-white mt-1"
                >
                  <option value="">Select Primary Specialty</option>
                  {specialties.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name} ({s.code})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-700">Secondary Specialties (Optional)</label>
                <div className="grid grid-cols-2 gap-2 mt-1.5 p-3 bg-slate-50 rounded-lg border">
                  {specialties
                    .filter((s) => s.id !== newDoctor.primary_specialty_id)
                    .map((s) => {
                      const isChecked = newDoctor.secondary_specialty_ids.includes(s.id);
                      return (
                        <label key={s.id} className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={isChecked}
                            onChange={(e) => {
                              if (e.target.checked) {
                                setNewDoctor({
                                  ...newDoctor,
                                  secondary_specialty_ids: [...newDoctor.secondary_specialty_ids, s.id],
                                });
                              } else {
                                setNewDoctor({
                                  ...newDoctor,
                                  secondary_specialty_ids: newDoctor.secondary_specialty_ids.filter((id) => id !== s.id),
                                });
                              }
                            }}
                            className="rounded text-blue-600"
                          />
                          <span>{s.name}</span>
                        </label>
                      );
                    })}
                </div>
              </div>

              <div className="p-4 bg-slate-50 border-t flex justify-end gap-3 mt-6">
                <Button variant="outline" type="button" onClick={() => setIsAddDoctorOpen(false)}>
                  Cancel
                </Button>
                <Button variant="primary" type="submit" isLoading={createDoctorMutation.isPending}>
                  Create Doctor Profile
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* --------------------------------------------------------------------- */}
      {/* Add Specialty Modal */}
      {/* --------------------------------------------------------------------- */}
      {isAddSpecialtyOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full shadow-2xl border border-slate-200 overflow-hidden">
            <div className="bg-indigo-600 text-white p-5 flex items-center justify-between">
              <div>
                <h3 className="text-lg font-bold">Add Clinical Specialty</h3>
                <p className="text-xs text-indigo-100">Register a new medical discipline.</p>
              </div>
              <button onClick={() => setIsAddSpecialtyOpen(false)} className="text-indigo-200 hover:text-white text-xl font-bold">
                ✕
              </button>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                createSpecialtyMutation.mutate(newSpecialty);
              }}
              className="p-5 space-y-3"
            >
              <div>
                <label className="text-xs font-semibold text-slate-700">Specialty Name *</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Neurology"
                  value={newSpecialty.name}
                  onChange={(e) => setNewSpecialty({ ...newSpecialty, name: e.target.value })}
                  className="w-full text-xs p-2.5 rounded-lg border mt-1"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-700">Unique Code (2-6 letters) *</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. NEU"
                  value={newSpecialty.code}
                  onChange={(e) => setNewSpecialty({ ...newSpecialty, code: e.target.value.toUpperCase() })}
                  className="w-full text-xs p-2.5 rounded-lg border mt-1 font-mono uppercase"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-700">Description</label>
                <textarea
                  rows={2}
                  placeholder="Disorders of the nervous system and brain"
                  value={newSpecialty.description}
                  onChange={(e) => setNewSpecialty({ ...newSpecialty, description: e.target.value })}
                  className="w-full text-xs p-2.5 rounded-lg border mt-1"
                />
              </div>

              <div className="pt-3 border-t flex justify-end gap-3">
                <Button variant="outline" type="button" onClick={() => setIsAddSpecialtyOpen(false)}>
                  Cancel
                </Button>
                <Button variant="primary" type="submit" isLoading={createSpecialtyMutation.isPending}>
                  Add Specialty
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
