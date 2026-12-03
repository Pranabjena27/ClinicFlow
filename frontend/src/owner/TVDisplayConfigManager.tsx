import React, { useState, useEffect, useCallback } from 'react';
import { Monitor, Plus, Trash2, Megaphone, Eye, CheckCircle2, AlertTriangle, Save } from 'lucide-react';
import {
  createTVDisplay,
  deleteTVDisplay,
  listTVDisplays,
  TVDisplayConfig,
  TVLayoutMode,
  updateTVDisplay,
} from '../services/tvDisplayApi';
import { fetchDoctors, DoctorSummary } from '../services/doctorApi';

export const TVDisplayConfigManager: React.FC = () => {
  const [displays, setDisplays] = useState<TVDisplayConfig[]>([]);
  const [doctors, setDoctors] = useState<DoctorSummary[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [saving, setSaving] = useState<boolean>(false);
  const [feedback, setFeedback] = useState<{ text: string; isError?: boolean } | null>(null);

  // Create / Edit Form State
  const [editingId, setEditingId] = useState<string | null>(null);
  const [screenCode, setScreenCode] = useState<string>('LOBBY-MAIN');
  const [displayName, setDisplayName] = useState<string>('Main Waiting Lobby TV');
  const [layoutMode, setLayoutMode] = useState<TVLayoutMode>('MULTI_COLUMN');
  const [selectedDoctorIds, setSelectedDoctorIds] = useState<string[]>([]);
  const [announcementText, setAnnouncementText] = useState<string>('');
  const [announcementEnabled, setAnnouncementEnabled] = useState<boolean>(false);
  const [showMaskedNames, setShowMaskedNames] = useState<boolean>(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [tvList, docList] = await Promise.all([
        listTVDisplays(false),
        fetchDoctors({ is_available_only: false }),
      ]);
      setDisplays(tvList);
      setDoctors(docList);
    } catch (err: unknown) {
      const e = err as { response?: { data?: { message?: string; detail?: string } }; message?: string };
      setFeedback({
        text: e?.response?.data?.message || e?.response?.data?.detail || 'Sign in as Clinic Owner to configure TVs.',
        isError: true,
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const resetForm = () => {
    setEditingId(null);
    setScreenCode('');
    setDisplayName('');
    setLayoutMode('MULTI_COLUMN');
    setSelectedDoctorIds([]);
    setAnnouncementText('');
    setAnnouncementEnabled(false);
    setShowMaskedNames(false);
  };

  const handleEdit = (tv: TVDisplayConfig) => {
    setEditingId(tv.id);
    setScreenCode(tv.screen_code);
    setDisplayName(tv.display_name);
    setLayoutMode(tv.layout_mode);
    setSelectedDoctorIds(tv.visible_doctor_ids);
    setAnnouncementText(tv.announcement_text || '');
    setAnnouncementEnabled(tv.announcement_enabled);
    setShowMaskedNames(tv.show_masked_patient_name);
  };

  const toggleDoctorSelection = (docId: string) => {
    setSelectedDoctorIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFeedback(null);
    try {
      if (editingId) {
        await updateTVDisplay(editingId, {
          display_name: displayName.trim(),
          layout_mode: layoutMode,
          visible_doctor_ids: selectedDoctorIds,
          announcement_text: announcementText.trim() || null,
          announcement_enabled: announcementEnabled,
          show_masked_patient_name: showMaskedNames,
        });
        setFeedback({ text: `Updated TV Display "${displayName}" successfully.` });
      } else {
        await createTVDisplay({
          screen_code: screenCode.trim().toUpperCase(),
          display_name: displayName.trim(),
          layout_mode: layoutMode,
          visible_doctor_ids: selectedDoctorIds,
          announcement_text: announcementText.trim() || null,
          announcement_enabled: announcementEnabled,
          show_masked_patient_name: showMaskedNames,
        });
        setFeedback({ text: `Created TV Display "${displayName}" (${screenCode.toUpperCase()}).` });
      }
      resetForm();
      await loadAll();
    } catch (err: unknown) {
      const ex = err as { response?: { data?: { message?: string; detail?: string } }; message?: string };
      setFeedback({
        text: ex?.response?.data?.message || ex?.response?.data?.detail || ex?.message || 'Failed to save TV screen.',
        isError: true,
      });
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm('Remove this TV display screen configuration?')) return;
    try {
      await deleteTVDisplay(id);
      setFeedback({ text: 'TV screen configuration deleted.' });
      await loadAll();
    } catch (err: unknown) {
      const ex = err as { response?: { data?: { message?: string; detail?: string } } };
      setFeedback({
        text: ex?.response?.data?.message || ex?.response?.data?.detail || 'Delete failed.',
        isError: true,
      });
    }
  };

  return (
    <div className="space-y-6">
      {feedback && (
        <div
          className={`p-4 rounded-xl border flex items-center gap-2 text-xs font-semibold ${
            feedback.isError
              ? 'bg-rose-50 border-rose-200 text-rose-800'
              : 'bg-teal-50 border-teal-200 text-teal-800'
          }`}
        >
          {feedback.isError ? <AlertTriangle className="w-4 h-4" /> : <CheckCircle2 className="w-4 h-4" />}
          <span>{feedback.text}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Configured Screens List */}
        <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200 p-5 space-y-4 shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div className="flex items-center gap-2">
              <Monitor className="w-5 h-5 text-blue-600" />
              <h3 className="text-base font-bold text-slate-900">Configured Waiting Room TVs</h3>
            </div>
            <button
              type="button"
              onClick={resetForm}
              className="px-3 py-1.5 rounded-lg bg-blue-50 hover:bg-blue-100 text-blue-700 text-xs font-bold flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>New TV</span>
            </button>
          </div>

          {loading ? (
            <div className="py-8 text-center text-xs text-slate-400">Loading TV configurations...</div>
          ) : displays.length > 0 ? (
            <div className="space-y-3">
              {displays.map((tv) => (
                <div
                  key={tv.id}
                  className="p-4 rounded-xl border border-slate-200/80 bg-slate-50/70 space-y-2 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-bold text-slate-900 text-sm">{tv.display_name}</div>
                      <div className="font-mono text-[11px] text-blue-700 font-semibold">{tv.screen_code}</div>
                    </div>
                    <span className="px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-800 text-[10px] font-bold">
                      {tv.layout_mode.replace('_', ' ')}
                    </span>
                  </div>

                  <div className="text-slate-600">
                    Visible Doctors:{' '}
                    <strong>
                      {tv.visible_doctor_ids.length > 0 ? `${tv.visible_doctor_ids.length} selected` : 'All Active Doctors'}
                    </strong>
                  </div>

                  {tv.announcement_enabled && tv.announcement_text && (
                    <div className="p-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 flex items-center gap-1.5">
                      <Megaphone className="w-3.5 h-3.5 flex-shrink-0" />
                      <span className="truncate">{tv.announcement_text}</span>
                    </div>
                  )}

                  <div className="pt-2 border-t border-slate-200/70 flex items-center justify-between">
                    <button
                      type="button"
                      onClick={() => handleEdit(tv)}
                      className="text-blue-600 hover:text-blue-800 font-bold flex items-center gap-1"
                    >
                      <Eye className="w-3.5 h-3.5" />
                      <span>Edit Doctors &amp; Layout</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(tv.id)}
                      className="text-rose-500 hover:text-rose-700 p-1"
                      title="Delete TV Config"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="py-10 text-center text-xs text-slate-400">
              No custom TV screens configured yet. Create one to control per-TV visible doctors and announcements.
            </div>
          )}
        </div>

        {/* Right: TV Configuration Editor */}
        <form
          onSubmit={handleSubmit}
          className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 p-6 space-y-4 shadow-sm text-xs"
        >
          <h3 className="text-base font-bold text-slate-900 border-b border-slate-100 pb-3">
            {editingId ? `Edit Screen: ${screenCode}` : 'Configure Waiting Room TV Screen'}
          </h3>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="font-bold text-slate-700 block mb-1">Screen Code *</label>
              <input
                type="text"
                required
                disabled={Boolean(editingId)}
                value={screenCode}
                onChange={(e) => setScreenCode(e.target.value)}
                placeholder="e.g. LOBBY-MAIN"
                className="w-full px-3 py-2 border border-slate-300 rounded-xl font-mono uppercase disabled:bg-slate-100"
              />
            </div>
            <div>
              <label className="font-bold text-slate-700 block mb-1">TV Display Name *</label>
              <input
                type="text"
                required
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="e.g. Ground Floor Main Lobby TV"
                className="w-full px-3 py-2 border border-slate-300 rounded-xl"
              />
            </div>
          </div>

          {/* Layout Mode Selector */}
          <div>
            <label className="font-bold text-slate-700 block mb-1.5">Screen Layout Mode</label>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              {(
                [
                  { mode: 'SINGLE_DOCTOR', label: 'One Doctor (Hero)' },
                  { mode: 'TWO_DOCTORS', label: 'Two Doctors (Split)' },
                  { mode: 'MULTI_COLUMN', label: 'Multiple Doctors (Grid)' },
                ] as Array<{ mode: TVLayoutMode; label: string }>
              ).map((opt) => (
                <button
                  key={opt.mode}
                  type="button"
                  onClick={() => setLayoutMode(opt.mode)}
                  className={`py-2.5 px-3 rounded-xl border font-bold text-center transition-all ${
                    layoutMode === opt.mode
                      ? 'bg-blue-600 text-white border-blue-600 shadow-sm'
                      : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {/* Visible Doctors Multi-Select */}
          <div className="space-y-1.5">
            <label className="font-bold text-slate-700 block">
              Visible Doctors on This TV (Leave empty to show all active doctors)
            </label>
            <div className="max-h-44 overflow-y-auto border border-slate-200 rounded-xl p-3 grid grid-cols-1 sm:grid-cols-2 gap-2 bg-slate-50/50">
              {doctors.map((d) => {
                const checked = selectedDoctorIds.includes(d.id);
                return (
                  <label
                    key={d.id}
                    className={`flex items-center gap-2 p-2 rounded-lg border cursor-pointer ${
                      checked ? 'bg-blue-50 border-blue-300 text-blue-900' : 'bg-white border-slate-200 text-slate-700'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleDoctorSelection(d.id)}
                      className="rounded border-slate-300"
                    />
                    <div className="min-w-0">
                      <div className="font-bold truncate">{d.full_name}</div>
                      <div className="text-[10px] text-slate-500">
                        {d.primary_specialty?.name || 'General'} • Cabin {d.room_number}
                      </div>
                    </div>
                  </label>
                );
              })}
            </div>
          </div>

          {/* Clinic Announcement Configuration */}
          <div className="p-4 rounded-xl bg-amber-50/50 border border-amber-200 space-y-2.5">
            <div className="flex items-center justify-between">
              <label className="font-bold text-amber-950 flex items-center gap-1.5">
                <Megaphone className="w-4 h-4 text-amber-600" />
                <span>Clinic Announcement Banner</span>
              </label>
              <label className="flex items-center gap-1.5 font-semibold text-amber-900 cursor-pointer">
                <input
                  type="checkbox"
                  checked={announcementEnabled}
                  onChange={(e) => setAnnouncementEnabled(e.target.checked)}
                />
                <span>Enable on TV</span>
              </label>
            </div>
            <textarea
              rows={2}
              value={announcementText}
              onChange={(e) => setAnnouncementText(e.target.value)}
              placeholder="e.g. Dr. Mohapatra OPD resumes at 4:00 PM today. Please wear masks inside consulting zones."
              className="w-full px-3 py-2 bg-white border border-amber-300 rounded-xl"
            />
          </div>

          {/* Privacy Setting */}
          <label className="flex items-center gap-2 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={showMaskedNames}
              onChange={(e) => setShowMaskedNames(e.target.checked)}
            />
            <div>
              <span className="font-bold text-slate-800 block">Show Masked Initials (e.g. S*** P***)</span>
              <span className="text-[11px] text-slate-500">
                Unchecked displays Token Numbers ONLY. Full names, phones, addresses, and diagnoses are never exposed.
              </span>
            </div>
          </label>

          <div className="flex justify-end gap-3 pt-2">
            {editingId && (
              <button
                type="button"
                onClick={resetForm}
                className="px-4 py-2 rounded-xl border border-slate-300 text-slate-700 font-semibold hover:bg-slate-50"
              >
                Cancel Edit
              </button>
            )}
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold flex items-center gap-2 shadow-sm disabled:opacity-50"
            >
              <Save className="w-4 h-4" />
              <span>{saving ? 'Saving...' : editingId ? 'Update TV Screen' : 'Save TV Screen'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
