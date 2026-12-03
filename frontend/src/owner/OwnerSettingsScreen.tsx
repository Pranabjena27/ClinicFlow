import React, { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bell,
  Building2,
  Check,
  Clock,
  Globe,
  Monitor,
  Plus,
  Save,
  Settings,
  Sliders,
  Stethoscope,
  UserCheck,
  UserPlus,
  Users,
} from 'lucide-react';
import { SupportedLanguage } from '../localization';
import {
  ClinicOperationalSettings,
  ClinicProfile,
  createStaffAccount,
  fetchOwnerSettings,
  fetchStaffAccounts,
  StaffAccount,
  StaffCreatePayload,
  updateClinicProfile,
  updateClinicSettings,
  updateStaffAccount,
} from '../services/ownerApi';
import { DoctorManagement } from './DoctorManagement';
import { TVDisplayConfigManager } from './TVDisplayConfigManager';

export interface OwnerSettingsScreenProps {
  currentLanguage: SupportedLanguage;
}

type SettingsSection =
  | 'clinic-profile'
  | 'doctors-schedules'
  | 'reception-staff'
  | 'queue-limits'
  | 'language-waiting-room'
  | 'notifications';

const WORKING_DAYS = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'] as const;
const LANGUAGE_OPTIONS: { code: 'en' | 'hi' | 'or'; label: string }[] = [
  { code: 'en', label: 'English' },
  { code: 'hi', label: 'Hindi (हिन्दी)' },
  { code: 'or', label: 'Odia (ଓଡ଼ିଆ)' },
];

export const OwnerSettingsScreen: React.FC<OwnerSettingsScreenProps> = ({ currentLanguage }) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [section, setSection] = useState<SettingsSection>('clinic-profile');
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  const { data: fullSettings, isLoading } = useQuery({
    queryKey: ['owner-full-settings'],
    queryFn: fetchOwnerSettings,
  });

  const { data: staffAccounts = [], isLoading: isLoadingStaff } = useQuery({
    queryKey: ['owner-staff-accounts'],
    queryFn: () => fetchStaffAccounts(),
  });

  // Editable Profile Form State
  const [profileForm, setProfileForm] = useState<ClinicProfile | null>(null);
  // Editable Operational Settings Form State
  const [settingsForm, setSettingsForm] = useState<ClinicOperationalSettings | null>(null);

  // New Receptionist/Staff Form State
  const [newStaff, setNewStaff] = useState<StaffCreatePayload>({
    full_name: '',
    phone: '',
    email: '',
    password: '',
    role: 'RECEPTIONIST',
  });
  const [editingStaffId, setEditingStaffId] = useState<string | null>(null);
  const [editingStaffName, setEditingStaffName] = useState<string>('');
  const [editingStaffPhone, setEditingStaffPhone] = useState<string>('');
  const [editingStaffEmail, setEditingStaffEmail] = useState<string>('');

  useEffect(() => {
    if (fullSettings) {
      setProfileForm(fullSettings.clinic_profile);
      setSettingsForm(fullSettings.settings);
    }
  }, [fullSettings]);

  const clearBanners = () => {
    setSaveNotice(null);
    setSaveError(null);
  };

  const extractErrMsg = (err: unknown): string => {
    const ex = err as { response?: { data?: { message?: string; detail?: string } }; message?: string };
    return ex?.response?.data?.message || ex?.response?.data?.detail || ex?.message || 'Operation failed';
  };

  const profileMutation = useMutation({
    mutationFn: (payload: Parameters<typeof updateClinicProfile>[0]) => updateClinicProfile(payload),
    onSuccess: (updated) => {
      setProfileForm(updated);
      queryClient.invalidateQueries({ queryKey: ['owner-full-settings'] });
      setSaveNotice('Clinic profile and timings saved.');
      setSaveError(null);
    },
    onError: (err) => setSaveError(extractErrMsg(err)),
  });

  const settingsMutation = useMutation({
    mutationFn: (payload: Parameters<typeof updateClinicSettings>[0]) => updateClinicSettings(payload),
    onSuccess: (updated) => {
      setSettingsForm(updated);
      queryClient.invalidateQueries({ queryKey: ['owner-full-settings'] });
      setSaveNotice('Operational clinic settings saved.');
      setSaveError(null);
    },
    onError: (err) => setSaveError(extractErrMsg(err)),
  });

  const createStaffMutation = useMutation({
    mutationFn: (payload: StaffCreatePayload) => createStaffAccount(payload),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['owner-staff-accounts'] });
      setNewStaff({ full_name: '', phone: '', email: '', password: '', role: 'RECEPTIONIST' });
      setSaveNotice(`Created ${created.role} account for ${created.full_name}.`);
      setSaveError(null);
    },
    onError: (err) => setSaveError(extractErrMsg(err)),
  });

  const updateStaffMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Parameters<typeof updateStaffAccount>[1] }) =>
      updateStaffAccount(id, payload),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ['owner-staff-accounts'] });
      setEditingStaffId(null);
      setSaveNotice(`Updated staff account ${updated.full_name}.`);
      setSaveError(null);
    },
    onError: (err) => setSaveError(extractErrMsg(err)),
  });

  const toggleWorkingDay = (day: string) => {
    if (!profileForm) return;
    const exists = profileForm.working_days.includes(day);
    const updatedDays = exists
      ? profileForm.working_days.filter((d) => d !== day)
      : [...profileForm.working_days, day];
    setProfileForm({ ...profileForm, working_days: updatedDays });
  };

  const toggleSettingLanguage = (field: 'supported_languages' | 'audio_languages', langCode: string) => {
    if (!settingsForm) return;
    const current = settingsForm[field];
    const next = current.includes(langCode) ? current.filter((c) => c !== langCode) : [...current, langCode];
    setSettingsForm({ ...settingsForm, [field]: next });
  };

  const startEditStaff = (member: StaffAccount) => {
    clearBanners();
    setEditingStaffId(member.id);
    setEditingStaffName(member.full_name);
    setEditingStaffPhone(member.phone);
    setEditingStaffEmail(member.email || '');
  };

  if (isLoading || !profileForm || !settingsForm) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center text-sm text-slate-500">
        Loading clinic configuration...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Settings Header & Sub-Navigation */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-black text-slate-900 flex items-center gap-2">
              <Settings className="w-5 h-5 text-sky-600" />
              <span>{t('settings.title')}</span>
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Configure clinic profile, timings, doctors &amp; schedules, specialties, reception staff, queue policies,
              limits, trilingual defaults, waiting room TVs, and notifications.
            </p>
          </div>
          <span className="text-[11px] font-mono bg-slate-100 text-slate-700 px-3 py-1 rounded-lg">
            Reg: {profileForm.registration_number}
          </span>
        </div>

        <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-100">
          {[
            { id: 'clinic-profile' as const, label: t('settings.clinicProfile'), icon: Building2 },
            { id: 'doctors-schedules' as const, label: t('settings.doctorsSchedules'), icon: Stethoscope },
            { id: 'reception-staff' as const, label: t('settings.receptionStaff'), icon: Users },
            { id: 'queue-limits' as const, label: t('settings.queueLimits'), icon: Sliders },
            { id: 'language-waiting-room' as const, label: t('settings.languageWaitingRoom'), icon: Monitor },
            { id: 'notifications' as const, label: t('settings.notifications'), icon: Bell },
          ].map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  clearBanners();
                  setSection(tab.id);
                }}
                className={`px-3.5 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5 transition-all ${
                  section === tab.id
                    ? 'bg-sky-600 text-white shadow-sm'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {saveNotice && (
          <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold flex items-center gap-2">
            <Check className="w-4 h-4 shrink-0" />
            <span>{saveNotice}</span>
          </div>
        )}
        {saveError && (
          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-semibold">
            {saveError}
          </div>
        )}
      </div>

      {/* SECTION 1: Clinic Profile & Timings */}
      {section === 'clinic-profile' && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            clearBanners();
            profileMutation.mutate({
              name: profileForm.name,
              phone: profileForm.phone,
              email: profileForm.email,
              address: profileForm.address,
              city: profileForm.city,
              state: profileForm.state,
              pincode: profileForm.pincode,
              opening_time: profileForm.opening_time,
              closing_time: profileForm.closing_time,
              working_days: profileForm.working_days,
            });
          }}
          className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 space-y-6"
        >
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <div>
              <h3 className="text-base font-bold text-slate-900">Clinic Profile &amp; Operating Timings</h3>
              <p className="text-xs text-slate-500">Details shown on prescriptions, TV displays, and booking confirmations.</p>
            </div>
            <button
              type="submit"
              disabled={profileMutation.isPending}
              className="px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold flex items-center gap-1.5 shadow-sm disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              <span>{profileMutation.isPending ? 'Saving...' : 'Save Clinic Profile & Timings'}</span>
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label htmlFor="clinic-name" className="block text-xs font-bold text-slate-700 mb-1">
                Clinic Name
              </label>
              <input
                id="clinic-name"
                type="text"
                required
                value={profileForm.name}
                onChange={(e) => setProfileForm({ ...profileForm, name: e.target.value })}
                className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-sky-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="clinic-phone" className="block text-xs font-bold text-slate-700 mb-1">
                Clinic Phone
              </label>
              <input
                id="clinic-phone"
                type="text"
                required
                value={profileForm.phone}
                onChange={(e) => setProfileForm({ ...profileForm, phone: e.target.value })}
                className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-sky-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="clinic-email" className="block text-xs font-bold text-slate-700 mb-1">
                Contact Email
              </label>
              <input
                id="clinic-email"
                type="email"
                required
                value={profileForm.email}
                onChange={(e) => setProfileForm({ ...profileForm, email: e.target.value })}
                className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-sky-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="clinic-address" className="block text-xs font-bold text-slate-700 mb-1">
                Street Address
              </label>
              <input
                id="clinic-address"
                type="text"
                required
                value={profileForm.address}
                onChange={(e) => setProfileForm({ ...profileForm, address: e.target.value })}
                className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-xl focus:ring-2 focus:ring-sky-500 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-3 gap-3">
              <div>
                <label htmlFor="clinic-city" className="block text-xs font-bold text-slate-700 mb-1">
                  City
                </label>
                <input
                  id="clinic-city"
                  type="text"
                  value={profileForm.city}
                  onChange={(e) => setProfileForm({ ...profileForm, city: e.target.value })}
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
                />
              </div>
              <div>
                <label htmlFor="clinic-state" className="block text-xs font-bold text-slate-700 mb-1">
                  State
                </label>
                <input
                  id="clinic-state"
                  type="text"
                  value={profileForm.state}
                  onChange={(e) => setProfileForm({ ...profileForm, state: e.target.value })}
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
                />
              </div>
              <div>
                <label htmlFor="clinic-pincode" className="block text-xs font-bold text-slate-700 mb-1">
                  PIN Code
                </label>
                <input
                  id="clinic-pincode"
                  type="text"
                  value={profileForm.pincode}
                  onChange={(e) => setProfileForm({ ...profileForm, pincode: e.target.value })}
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="clinic-open-time" className="block text-xs font-bold text-slate-700 mb-1">
                  Opening Time (IST)
                </label>
                <div className="relative flex items-center">
                  <Clock className="w-4 h-4 text-slate-400 absolute left-3 pointer-events-none" />
                  <input
                    id="clinic-open-time"
                    type="time"
                    value={profileForm.opening_time}
                    onChange={(e) => setProfileForm({ ...profileForm, opening_time: e.target.value })}
                    className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-xl"
                  />
                </div>
              </div>
              <div>
                <label htmlFor="clinic-close-time" className="block text-xs font-bold text-slate-700 mb-1">
                  Closing Time (IST)
                </label>
                <div className="relative flex items-center">
                  <Clock className="w-4 h-4 text-slate-400 absolute left-3 pointer-events-none" />
                  <input
                    id="clinic-close-time"
                    type="time"
                    value={profileForm.closing_time}
                    onChange={(e) => setProfileForm({ ...profileForm, closing_time: e.target.value })}
                    className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-xl"
                  />
                </div>
              </div>
            </div>
          </div>

          <div className="pt-2">
            <span className="block text-xs font-bold text-slate-700 mb-2">Clinic Working Days</span>
            <div className="flex flex-wrap gap-2">
              {WORKING_DAYS.map((day) => {
                const selected = profileForm.working_days.includes(day);
                return (
                  <button
                    key={day}
                    type="button"
                    onClick={() => toggleWorkingDay(day)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition-all ${
                      selected
                        ? 'bg-sky-600 border-sky-600 text-white'
                        : 'bg-slate-50 border-slate-300 text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    {day}
                  </button>
                );
              })}
            </div>
          </div>
        </form>
      )}

      {/* SECTION 2: Doctor Accounts, Schedules & Specialties */}
      {section === 'doctors-schedules' && <DoctorManagement currentLanguage={currentLanguage} />}

      {/* SECTION 3: Receptionist & Staff Accounts */}
      {section === 'reception-staff' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Create Staff Account Form */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              clearBanners();
              createStaffMutation.mutate({
                ...newStaff,
                email: newStaff.email?.trim() || undefined,
              });
            }}
            className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5 space-y-4 h-fit"
          >
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <UserPlus className="w-4 h-4 text-sky-600" />
              <span>Add Receptionist / Staff Account</span>
            </h3>

            <div>
              <label htmlFor="staff-role" className="block text-xs font-bold text-slate-700 mb-1">
                Account Role
              </label>
              <select
                id="staff-role"
                value={newStaff.role}
                onChange={(e) =>
                  setNewStaff({
                    ...newStaff,
                    role: e.target.value as StaffCreatePayload['role'],
                  })
                }
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl bg-white"
              >
                <option value="RECEPTIONIST">Receptionist (Front Desk)</option>
                <option value="NURSE">Nurse / Triage</option>
                <option value="TV_DISPLAY">Waiting Room TV Account</option>
                <option value="ADMIN">Clinic Administrator</option>
              </select>
            </div>

            <div>
              <label htmlFor="staff-fullname" className="block text-xs font-bold text-slate-700 mb-1">
                Full Name
              </label>
              <input
                id="staff-fullname"
                type="text"
                required
                value={newStaff.full_name}
                onChange={(e) => setNewStaff({ ...newStaff, full_name: e.target.value })}
                placeholder="e.g. Ananya Das"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
              />
            </div>

            <div>
              <label htmlFor="staff-phone" className="block text-xs font-bold text-slate-700 mb-1">
                Mobile Number
              </label>
              <input
                id="staff-phone"
                type="text"
                required
                value={newStaff.phone}
                onChange={(e) => setNewStaff({ ...newStaff, phone: e.target.value })}
                placeholder="+919800000010"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
              />
            </div>

            <div>
              <label htmlFor="staff-email" className="block text-xs font-bold text-slate-700 mb-1">
                Email (Optional)
              </label>
              <input
                id="staff-email"
                type="email"
                value={newStaff.email || ''}
                onChange={(e) => setNewStaff({ ...newStaff, email: e.target.value })}
                placeholder="reception@clinicflow.org"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
              />
            </div>

            <div>
              <label htmlFor="staff-password" className="block text-xs font-bold text-slate-700 mb-1">
                Initial Password (min 8 chars)
              </label>
              <input
                id="staff-password"
                type="password"
                required
                minLength={8}
                value={newStaff.password}
                onChange={(e) => setNewStaff({ ...newStaff, password: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
              />
            </div>

            <button
              type="submit"
              disabled={createStaffMutation.isPending}
              className="w-full py-2.5 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold flex items-center justify-center gap-1.5 shadow-sm disabled:opacity-50"
            >
              <Plus className="w-4 h-4" />
              <span>{createStaffMutation.isPending ? 'Creating...' : 'Create Staff Account'}</span>
            </button>
          </form>

          {/* Existing Staff Accounts Table */}
          <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <UserCheck className="w-4 h-4 text-emerald-600" />
                <span>Clinic Receptionist &amp; Operations Accounts</span>
              </h3>
              <span className="text-xs text-slate-500">{staffAccounts.length} accounts</span>
            </div>

            {isLoadingStaff ? (
              <div className="p-8 text-center text-xs text-slate-500">Loading staff accounts...</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600 uppercase text-[10px] font-bold">
                    <tr>
                      <th className="px-4 py-3">Staff Member</th>
                      <th className="px-3 py-3">Role</th>
                      <th className="px-3 py-3">Contact</th>
                      <th className="px-3 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {staffAccounts.map((member) => (
                      <tr key={member.id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3">
                          {editingStaffId === member.id ? (
                            <input
                              type="text"
                              value={editingStaffName}
                              onChange={(e) => setEditingStaffName(e.target.value)}
                              className="px-2 py-1 border border-slate-300 rounded-lg text-xs w-full"
                            />
                          ) : (
                            <p className="font-bold text-slate-900">{member.full_name}</p>
                          )}
                        </td>
                        <td className="px-3 py-3">
                          <span className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-bold text-[10px]">
                            {member.role}
                          </span>
                        </td>
                        <td className="px-3 py-3">
                          {editingStaffId === member.id ? (
                            <div className="space-y-1">
                              <input
                                type="text"
                                value={editingStaffPhone}
                                onChange={(e) => setEditingStaffPhone(e.target.value)}
                                className="px-2 py-1 border border-slate-300 rounded-lg text-xs w-full"
                              />
                              <input
                                type="email"
                                value={editingStaffEmail}
                                onChange={(e) => setEditingStaffEmail(e.target.value)}
                                placeholder="email"
                                className="px-2 py-1 border border-slate-300 rounded-lg text-xs w-full"
                              />
                            </div>
                          ) : (
                            <div>
                              <p className="font-mono text-slate-800">{member.phone}</p>
                              <p className="text-[11px] text-slate-500">{member.email || '—'}</p>
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-3">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                              member.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
                            }`}
                          >
                            {member.is_active ? 'ACTIVE' : 'DISABLED'}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right space-x-2">
                          {editingStaffId === member.id ? (
                            <>
                              <button
                                type="button"
                                onClick={() =>
                                  updateStaffMutation.mutate({
                                    id: member.id,
                                    payload: {
                                      full_name: editingStaffName,
                                      phone: editingStaffPhone,
                                      email: editingStaffEmail.trim() || null,
                                    },
                                  })
                                }
                                className="px-2.5 py-1 rounded-lg bg-emerald-600 text-white font-bold"
                              >
                                Save
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditingStaffId(null)}
                                className="px-2.5 py-1 rounded-lg bg-slate-200 text-slate-700 font-bold"
                              >
                                Cancel
                              </button>
                            </>
                          ) : (
                            <>
                              <button
                                type="button"
                                onClick={() => startEditStaff(member)}
                                className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold"
                              >
                                Edit
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  updateStaffMutation.mutate({
                                    id: member.id,
                                    payload: { is_active: !member.is_active },
                                  })
                                }
                                className={`px-2.5 py-1 rounded-lg font-bold ${
                                  member.is_active
                                    ? 'bg-rose-50 hover:bg-rose-100 text-rose-700'
                                    : 'bg-emerald-50 hover:bg-emerald-100 text-emerald-700'
                                }`}
                              >
                                {member.is_active ? 'Disable' : 'Activate'}
                              </button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* SECTION 4: Queue Policies & Appointment Limits */}
      {section === 'queue-limits' && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            clearBanners();
            settingsMutation.mutate({
              daily_walkin_cutoff_time: settingsForm.daily_walkin_cutoff_time || undefined,
              online_appointment_grace_minutes: settingsForm.online_appointment_grace_minutes,
              default_queue_ordering_policy: settingsForm.default_queue_ordering_policy,
              skipped_patient_return_policy: settingsForm.skipped_patient_return_policy,
              max_advance_booking_days: settingsForm.max_advance_booking_days,
              default_online_slots_per_shift: settingsForm.default_online_slots_per_shift,
              default_walkin_slots_per_shift: settingsForm.default_walkin_slots_per_shift,
              allow_same_day_online_booking: settingsForm.allow_same_day_online_booking,
              max_appointments_per_patient_per_day: settingsForm.max_appointments_per_patient_per_day,
            });
          }}
          className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 space-y-6"
        >
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <div>
              <h3 className="text-base font-bold text-slate-900">Queue Policies &amp; Appointment Limits</h3>
              <p className="text-xs text-slate-500">
                Clinic-wide queue ordering rules, skipped token return rules, cutoffs, and booking limits.
              </p>
            </div>
            <button
              type="submit"
              disabled={settingsMutation.isPending}
              className="px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold flex items-center gap-1.5 shadow-sm disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              <span>{settingsMutation.isPending ? 'Saving...' : 'Save Queue & Limit Policies'}</span>
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            <div>
              <label htmlFor="policy-ordering" className="block text-xs font-bold text-slate-700 mb-1">
                Default Queue Ordering Policy
              </label>
              <select
                id="policy-ordering"
                value={settingsForm.default_queue_ordering_policy}
                onChange={(e) =>
                  setSettingsForm({ ...settingsForm, default_queue_ordering_policy: e.target.value })
                }
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl bg-white"
              >
                <option value="SLOT_AND_EMERGENCY">Slot Time + Emergency Priority</option>
                <option value="APPOINTMENT_TIME_FIRST">Appointment Time First</option>
                <option value="ARRIVAL_TIME_FIRST">Physical Arrival First</option>
                <option value="FIFO_STRICT">Strict FIFO Token Order</option>
              </select>
            </div>

            <div>
              <label htmlFor="policy-return" className="block text-xs font-bold text-slate-700 mb-1">
                Skipped Patient Return Policy
              </label>
              <select
                id="policy-return"
                value={settingsForm.skipped_patient_return_policy}
                onChange={(e) =>
                  setSettingsForm({ ...settingsForm, skipped_patient_return_policy: e.target.value })
                }
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl bg-white"
              >
                <option value="NEXT_IN_LINE">Reinstate Next in Line</option>
                <option value="AFTER_TWO_PATIENTS">Reinstate After 2 Patients</option>
                <option value="END_OF_QUEUE">Move to End of Active Queue</option>
              </select>
            </div>

            <div>
              <label htmlFor="walkin-cutoff" className="block text-xs font-bold text-slate-700 mb-1">
                Daily Walk-In Cutoff Time (IST)
              </label>
              <input
                id="walkin-cutoff"
                type="time"
                value={settingsForm.daily_walkin_cutoff_time || '20:00'}
                onChange={(e) => setSettingsForm({ ...settingsForm, daily_walkin_cutoff_time: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
              />
            </div>

            <div>
              <label htmlFor="grace-mins" className="block text-xs font-bold text-slate-700 mb-1">
                Online Arrival Grace Window (mins)
              </label>
              <input
                id="grace-mins"
                type="number"
                min={5}
                max={120}
                value={settingsForm.online_appointment_grace_minutes}
                onChange={(e) =>
                  setSettingsForm({ ...settingsForm, online_appointment_grace_minutes: Number(e.target.value) })
                }
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
              />
            </div>

            <div>
              <label htmlFor="max-advance-days" className="block text-xs font-bold text-slate-700 mb-1">
                Max Advance Booking Window (days)
              </label>
              <input
                id="max-advance-days"
                type="number"
                min={1}
                max={90}
                value={settingsForm.max_advance_booking_days}
                onChange={(e) =>
                  setSettingsForm({ ...settingsForm, max_advance_booking_days: Number(e.target.value) })
                }
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
              />
            </div>

            <div>
              <label htmlFor="max-patient-day" className="block text-xs font-bold text-slate-700 mb-1">
                Max Appointments / Patient / Day
              </label>
              <input
                id="max-patient-day"
                type="number"
                min={1}
                max={10}
                value={settingsForm.max_appointments_per_patient_per_day}
                onChange={(e) =>
                  setSettingsForm({
                    ...settingsForm,
                    max_appointments_per_patient_per_day: Number(e.target.value),
                  })
                }
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
              />
            </div>

            <div>
              <label htmlFor="default-online-slots" className="block text-xs font-bold text-slate-700 mb-1">
                Default Online Slots / Shift
              </label>
              <input
                id="default-online-slots"
                type="number"
                min={1}
                max={100}
                value={settingsForm.default_online_slots_per_shift}
                onChange={(e) =>
                  setSettingsForm({ ...settingsForm, default_online_slots_per_shift: Number(e.target.value) })
                }
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
              />
            </div>

            <div>
              <label htmlFor="default-walkin-slots" className="block text-xs font-bold text-slate-700 mb-1">
                Default Walk-In Quota / Shift
              </label>
              <input
                id="default-walkin-slots"
                type="number"
                min={1}
                max={200}
                value={settingsForm.default_walkin_slots_per_shift}
                onChange={(e) =>
                  setSettingsForm({ ...settingsForm, default_walkin_slots_per_shift: Number(e.target.value) })
                }
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
              />
            </div>

            <div className="flex items-center pt-5">
              <label className="flex items-center gap-2.5 cursor-pointer text-xs font-bold text-slate-700">
                <input
                  type="checkbox"
                  checked={settingsForm.allow_same_day_online_booking}
                  onChange={(e) =>
                    setSettingsForm({ ...settingsForm, allow_same_day_online_booking: e.target.checked })
                  }
                  className="w-4 h-4 rounded text-sky-600"
                />
                <span>Allow Same-Day Online Slot Bookings</span>
              </label>
            </div>
          </div>
        </form>
      )}

      {/* SECTION 5: Language Defaults & Waiting Room Settings */}
      {section === 'language-waiting-room' && (
        <div className="space-y-6">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              clearBanners();
              settingsMutation.mutate({
                default_language: settingsForm.default_language,
                supported_languages: settingsForm.supported_languages,
                enable_audio_chime: settingsForm.enable_audio_chime,
                audio_languages: settingsForm.audio_languages,
                waiting_room_refresh_seconds: settingsForm.waiting_room_refresh_seconds,
                waiting_room_show_next_count: settingsForm.waiting_room_show_next_count,
                waiting_room_mask_patient_names: settingsForm.waiting_room_mask_patient_names,
              });
            }}
            className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 space-y-6"
          >
            <div className="flex items-center justify-between border-b border-slate-100 pb-4">
              <div>
                <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                  <Globe className="w-4 h-4 text-indigo-600" />
                  <span>Language Defaults &amp; Waiting Room Display Defaults</span>
                </h3>
                <p className="text-xs text-slate-500">
                  Manage English, Hindi (हिन्दी), and Odia (ଓଡ଼ିଆ) defaults, audio chimes, and waiting room privacy.
                </p>
              </div>
              <button
                type="submit"
                disabled={settingsMutation.isPending}
                className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold flex items-center gap-1.5 shadow-sm disabled:opacity-50"
              >
                <Save className="w-3.5 h-3.5" />
                <span>{settingsMutation.isPending ? 'Saving...' : 'Save Language & TV Defaults'}</span>
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
              <div>
                <label htmlFor="default-lang" className="block text-xs font-bold text-slate-700 mb-1">
                  Default Clinic Language
                </label>
                <select
                  id="default-lang"
                  value={settingsForm.default_language}
                  onChange={(e) => setSettingsForm({ ...settingsForm, default_language: e.target.value })}
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl bg-white"
                >
                  {LANGUAGE_OPTIONS.map((opt) => (
                    <option key={opt.code} value={opt.code}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="tv-refresh-secs" className="block text-xs font-bold text-slate-700 mb-1">
                  TV Fallback Refresh Interval (sec)
                </label>
                <input
                  id="tv-refresh-secs"
                  type="number"
                  min={5}
                  max={120}
                  value={settingsForm.waiting_room_refresh_seconds}
                  onChange={(e) =>
                    setSettingsForm({ ...settingsForm, waiting_room_refresh_seconds: Number(e.target.value) })
                  }
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
                />
              </div>

              <div>
                <label htmlFor="tv-next-count" className="block text-xs font-bold text-slate-700 mb-1">
                  Upcoming Tokens Shown on TV
                </label>
                <input
                  id="tv-next-count"
                  type="number"
                  min={1}
                  max={10}
                  value={settingsForm.waiting_room_show_next_count}
                  onChange={(e) =>
                    setSettingsForm({ ...settingsForm, waiting_room_show_next_count: Number(e.target.value) })
                  }
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-5 pt-2">
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
                <span className="text-xs font-bold text-slate-700 block">Enabled Portal &amp; Print Languages</span>
                <div className="flex flex-wrap gap-3">
                  {LANGUAGE_OPTIONS.map((opt) => (
                    <label key={opt.code} className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                      <input
                        type="checkbox"
                        checked={settingsForm.supported_languages.includes(opt.code)}
                        onChange={() => toggleSettingLanguage('supported_languages', opt.code)}
                        className="w-4 h-4 rounded text-indigo-600"
                      />
                      <span>{opt.label}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
                <span className="text-xs font-bold text-slate-700 block">TV Audio Callout Languages</span>
                <div className="flex flex-wrap gap-3">
                  {LANGUAGE_OPTIONS.map((opt) => (
                    <label key={opt.code} className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                      <input
                        type="checkbox"
                        checked={settingsForm.audio_languages.includes(opt.code)}
                        onChange={() => toggleSettingLanguage('audio_languages', opt.code)}
                        className="w-4 h-4 rounded text-indigo-600"
                      />
                      <span>{opt.label}</span>
                    </label>
                  ))}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap gap-6 pt-1">
              <label className="flex items-center gap-2 text-xs font-bold text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={settingsForm.enable_audio_chime}
                  onChange={(e) => setSettingsForm({ ...settingsForm, enable_audio_chime: e.target.checked })}
                  className="w-4 h-4 rounded text-indigo-600"
                />
                <span>Enable Audio Chime &amp; Voice Callout on Token Call</span>
              </label>

              <label className="flex items-center gap-2 text-xs font-bold text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={settingsForm.waiting_room_mask_patient_names}
                  onChange={(e) =>
                    setSettingsForm({ ...settingsForm, waiting_room_mask_patient_names: e.target.checked })
                  }
                  className="w-4 h-4 rounded text-indigo-600"
                />
                <span>Display Masked Patient Initials by Default (Zero Full Names)</span>
              </label>
            </div>
          </form>

          {/* Per-Screen Multi-TV Configuration Manager */}
          <TVDisplayConfigManager />
        </div>
      )}

      {/* SECTION 6: Notification Preferences */}
      {section === 'notifications' && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            clearBanners();
            settingsMutation.mutate({
              notify_sms_enabled: settingsForm.notify_sms_enabled,
              notify_whatsapp_enabled: settingsForm.notify_whatsapp_enabled,
              notify_email_enabled: settingsForm.notify_email_enabled,
              notify_on_appointment_confirm: settingsForm.notify_on_appointment_confirm,
              notify_on_token_issued: settingsForm.notify_on_token_issued,
              notify_near_turn_threshold: settingsForm.notify_near_turn_threshold,
            });
          }}
          className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 space-y-6"
        >
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <div>
              <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <Bell className="w-4 h-4 text-amber-600" />
                <span>Patient &amp; Clinic Notification Preferences</span>
              </h3>
              <p className="text-xs text-slate-500">
                Configure active delivery channels and automated appointment/queue triggers.
              </p>
            </div>
            <button
              type="submit"
              disabled={settingsMutation.isPending}
              className="px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold flex items-center gap-1.5 shadow-sm disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              <span>{settingsMutation.isPending ? 'Saving...' : 'Save Notification Preferences'}</span>
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">Delivery Channels</h4>
              <label className="flex items-center gap-2.5 text-xs font-bold text-slate-800 cursor-pointer">
                <input
                  type="checkbox"
                  checked={settingsForm.notify_sms_enabled}
                  onChange={(e) => setSettingsForm({ ...settingsForm, notify_sms_enabled: e.target.checked })}
                  className="w-4 h-4 rounded text-sky-600"
                />
                <span>SMS Alerts (India DLT Gateway)</span>
              </label>
              <label className="flex items-center gap-2.5 text-xs font-bold text-slate-800 cursor-pointer">
                <input
                  type="checkbox"
                  checked={settingsForm.notify_whatsapp_enabled}
                  onChange={(e) => setSettingsForm({ ...settingsForm, notify_whatsapp_enabled: e.target.checked })}
                  className="w-4 h-4 rounded text-sky-600"
                />
                <span>WhatsApp Business Queue Updates</span>
              </label>
              <label className="flex items-center gap-2.5 text-xs font-bold text-slate-800 cursor-pointer">
                <input
                  type="checkbox"
                  checked={settingsForm.notify_email_enabled}
                  onChange={(e) => setSettingsForm({ ...settingsForm, notify_email_enabled: e.target.checked })}
                  className="w-4 h-4 rounded text-sky-600"
                />
                <span>Email Confirmations &amp; Receipts</span>
              </label>
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">Automated Event Triggers</h4>
              <label className="flex items-center gap-2.5 text-xs font-bold text-slate-800 cursor-pointer">
                <input
                  type="checkbox"
                  checked={settingsForm.notify_on_appointment_confirm}
                  onChange={(e) =>
                    setSettingsForm({ ...settingsForm, notify_on_appointment_confirm: e.target.checked })
                  }
                  className="w-4 h-4 rounded text-sky-600"
                />
                <span>Send Booking Confirmation on Appointment Reserve</span>
              </label>
              <label className="flex items-center gap-2.5 text-xs font-bold text-slate-800 cursor-pointer">
                <input
                  type="checkbox"
                  checked={settingsForm.notify_on_token_issued}
                  onChange={(e) => setSettingsForm({ ...settingsForm, notify_on_token_issued: e.target.checked })}
                  className="w-4 h-4 rounded text-sky-600"
                />
                <span>Send Token Number &amp; Cabin Alert at Check-In</span>
              </label>
              <div className="pt-1">
                <label htmlFor="near-turn-threshold" className="block text-xs font-bold text-slate-700 mb-1">
                  Near-Turn Alert Lead Count (patients ahead)
                </label>
                <input
                  id="near-turn-threshold"
                  type="number"
                  min={1}
                  max={10}
                  value={settingsForm.notify_near_turn_threshold}
                  onChange={(e) =>
                    setSettingsForm({ ...settingsForm, notify_near_turn_threshold: Number(e.target.value) })
                  }
                  className="w-32 px-3 py-1.5 text-sm border border-slate-300 rounded-xl bg-white"
                />
              </div>
            </div>
          </div>
        </form>
      )}
    </div>
  );
};
