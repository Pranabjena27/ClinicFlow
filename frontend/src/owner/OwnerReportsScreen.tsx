import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { formatClinicDate, formatLocaleNumber, SupportedLanguage } from '../localization';
import {
  Activity,
  BarChart3,
  Calendar,
  CheckCircle2,
  Clock,
  Download,
  FileSpreadsheet,
  Filter,
  Hourglass,
  RefreshCw,
  ShieldCheck,
  UserCheck,
  Users,
  UserX,
  XCircle,
} from 'lucide-react';
import { fetchDoctors } from '../services/doctorApi';
import {
  downloadOperationalReport,
  fetchOperationalReport,
  ReportPeriod,
} from '../services/ownerApi';

function getTodayISTDate(): string {
  const now = new Date();
  const istString = now.toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
  return istString;
}

export const OwnerReportsScreen: React.FC = () => {
  const { t, i18n } = useTranslation();
  const activeLang = ((i18n.language || 'en').slice(0, 2) as SupportedLanguage) || 'en';
  const [period, setPeriod] = useState<ReportPeriod>('DAILY');
  const [targetDate, setTargetDate] = useState<string>(getTodayISTDate);
  const [selectedDoctorId, setSelectedDoctorId] = useState<string>('');
  const [exportingFormat, setExportingFormat] = useState<'csv' | 'json' | null>(null);
  const [exportNotice, setExportNotice] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const { data: doctors = [] } = useQuery({
    queryKey: ['owner-report-doctors'],
    queryFn: () => fetchDoctors({ is_available_only: false }),
  });

  const {
    data: report,
    isLoading,
    isFetching,
    error,
    refetch,
  } = useQuery({
    queryKey: ['owner-operational-report', period, targetDate, selectedDoctorId],
    queryFn: () =>
      fetchOperationalReport({
        period,
        target_date: targetDate,
        doctor_id: selectedDoctorId || undefined,
      }),
  });

  const handleExport = async (exportFormat: 'csv' | 'json') => {
    setExportingFormat(exportFormat);
    setExportError(null);
    setExportNotice(null);
    try {
      const { blob, filename } = await downloadOperationalReport({
        period,
        target_date: targetDate,
        doctor_id: selectedDoctorId || undefined,
        export_format: exportFormat,
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
      setExportNotice(`Exported ${filename} (zero-PHI operational summary).`);
    } catch (err: unknown) {
      const ex = err as { response?: { data?: { message?: string } }; message?: string };
      setExportError(ex?.response?.data?.message || ex?.message || 'Report export failed');
    } finally {
      setExportingFormat(null);
    }
  };

  const summary = report?.summary;
  const totalDenominator = Math.max(1, summary?.total_appointments ?? 0);

  return (
    <div className="space-y-6">
      {/* Screen Header & Controls */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-black text-slate-900 flex items-center gap-2">
              <BarChart3 className="w-5 h-5 text-sky-600" />
              <span>{t('owner.reportsTitle')}</span>
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">{t('owner.reportsSubtitle')}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => refetch()}
              disabled={isFetching}
              className="px-3.5 py-2 rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 text-xs font-bold text-slate-700 flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? 'animate-spin' : ''}`} />
              <span>{t('buttons.refresh')}</span>
            </button>

            <button
              type="button"
              onClick={() => handleExport('csv')}
              disabled={exportingFormat !== null || !report}
              className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold flex items-center gap-1.5 shadow-sm disabled:opacity-50"
            >
              <FileSpreadsheet className="w-3.5 h-3.5" />
              <span>{exportingFormat === 'csv' ? 'Exporting...' : t('owner.exportCsv')}</span>
            </button>

            <button
              type="button"
              onClick={() => handleExport('json')}
              disabled={exportingFormat !== null || !report}
              className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold flex items-center gap-1.5 shadow-sm disabled:opacity-50"
            >
              <Download className="w-3.5 h-3.5" />
              <span>{exportingFormat === 'json' ? 'Exporting...' : t('owner.exportJson')}</span>
            </button>
          </div>
        </div>

        {/* Period Switcher, Date Selector & Doctor Filter */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-3 border-t border-slate-100">
          <div>
            <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1.5">
              Report Period
            </label>
            <div className="grid grid-cols-3 gap-1.5 bg-slate-100 p-1 rounded-xl">
              {(['DAILY', 'WEEKLY', 'MONTHLY'] as ReportPeriod[]).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setPeriod(p)}
                  className={`py-1.5 rounded-lg text-xs font-bold transition-all ${
                    period === p
                      ? 'bg-white text-sky-700 shadow-sm'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {p === 'DAILY'
                    ? t('owner.periodDaily')
                    : p === 'WEEKLY'
                    ? t('owner.periodWeekly')
                    : t('owner.periodMonthly')}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label
              htmlFor="owner-report-date"
              className="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1.5"
            >
              Reference Date (IST)
            </label>
            <div className="relative flex items-center">
              <Calendar className="w-4 h-4 text-slate-400 absolute left-3 pointer-events-none" />
              <input
                id="owner-report-date"
                type="date"
                value={targetDate}
                onChange={(e) => setTargetDate(e.target.value)}
                className="w-full pl-9 pr-3 py-2 text-xs font-semibold border border-slate-300 rounded-xl focus:ring-2 focus:ring-sky-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="owner-report-doctor"
              className="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1.5"
            >
              Doctor Filter
            </label>
            <div className="relative flex items-center">
              <Filter className="w-4 h-4 text-slate-400 absolute left-3 pointer-events-none" />
              <select
                id="owner-report-doctor"
                value={selectedDoctorId}
                onChange={(e) => setSelectedDoctorId(e.target.value)}
                className="w-full pl-9 pr-3 py-2 text-xs font-semibold border border-slate-300 rounded-xl bg-white focus:ring-2 focus:ring-sky-500 focus:outline-none"
              >
                <option value="">All Clinic Doctors</option>
                {doctors.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.full_name} ({doc.primary_specialty?.name || 'General'})
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* Date Window & Privacy Notice */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          {report && (
            <span className="px-2.5 py-1 rounded-lg bg-sky-50 text-sky-800 font-semibold border border-sky-200">
              {formatClinicDate(report.start_date, activeLang)} — {formatClinicDate(report.end_date, activeLang)} (
              {report.clinic_name})
            </span>
          )}
          <span className="flex items-center gap-1.5 text-emerald-700 font-medium">
            <ShieldCheck className="w-4 h-4" />
            <span>{t('owner.zeroPhiNotice')}</span>
          </span>
        </div>

        {exportNotice && (
          <div className="p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold">
            {exportNotice}
          </div>
        )}
        {exportError && (
          <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-semibold">
            {exportError}
          </div>
        )}
      </div>

      {isLoading && (
        <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center text-sm text-slate-500">
          Calculating clinic statistics from live database records...
        </div>
      )}

      {error && (
        <div className="bg-rose-50 border border-rose-200 rounded-2xl p-6 text-rose-800 text-sm font-medium">
          Failed to load operational report. Confirm your Owner session and retry.
        </div>
      )}

      {report && summary && (
        <>
          {/* Primary KPI Cards */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
            <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
              <div className="flex items-center justify-between text-slate-500 text-xs font-bold">
                <span>{t('owner.totalAppointments')}</span>
                <Users className="w-4 h-4 text-sky-600" />
              </div>
              <p className="text-2xl font-black text-slate-900 mt-2">
                {formatLocaleNumber(summary.total_appointments, activeLang, 0)}
              </p>
              <p className="text-[11px] text-slate-500 mt-1">
                {summary.online_appointments} online • {summary.walkin_patients} walk-in
              </p>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
              <div className="flex items-center justify-between text-slate-500 text-xs font-bold">
                <span>{t('owner.onlineAppointments')}</span>
                <Calendar className="w-4 h-4 text-indigo-600" />
              </div>
              <p className="text-2xl font-black text-indigo-700 mt-2">
                {formatLocaleNumber(summary.online_appointments, activeLang, 0)}
              </p>
              <p className="text-[11px] text-slate-500 mt-1">Booked awaiting arrival: {summary.booked_count}</p>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
              <div className="flex items-center justify-between text-slate-500 text-xs font-bold">
                <span>{t('owner.walkInPatients')}</span>
                <Activity className="w-4 h-4 text-teal-600" />
              </div>
              <p className="text-2xl font-black text-teal-700 mt-2">
                {formatLocaleNumber(summary.walkin_patients, activeLang, 0)}
              </p>
              <p className="text-[11px] text-slate-500 mt-1">Direct counter check-ins</p>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
              <div className="flex items-center justify-between text-slate-500 text-xs font-bold">
                <span>{t('owner.totalCheckedIn')}</span>
                <UserCheck className="w-4 h-4 text-blue-600" />
              </div>
              <p className="text-2xl font-black text-blue-700 mt-2">
                {formatLocaleNumber(summary.total_checked_in, activeLang, 0)}
              </p>
              <p className="text-[11px] text-slate-500 mt-1">Active in clinic now: {summary.active_checked_in}</p>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
              <div className="flex items-center justify-between text-slate-500 text-xs font-bold">
                <span>{t('owner.completedConsults')}</span>
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              </div>
              <p className="text-2xl font-black text-emerald-700 mt-2">
                {formatLocaleNumber(summary.completed_consultations, activeLang, 0)}
              </p>
              <p className="text-[11px] text-slate-500 mt-1">Finalized visits</p>
            </div>
          </div>

          {/* Secondary Status Distinction & Timing Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <div className="bg-amber-50/70 rounded-2xl border border-amber-200 p-4">
              <div className="flex items-center justify-between text-amber-800 text-xs font-bold">
                <span>{t('owner.pendingPatients')}</span>
                <Hourglass className="w-4 h-4" />
              </div>
              <p className="text-2xl font-black text-amber-900 mt-2">
                {formatLocaleNumber(summary.pending_patients, activeLang, 0)}
              </p>
              <p className="text-[11px] text-amber-700 mt-1">
                {summary.booked_count} booked + {summary.active_checked_in} checked-in
              </p>
            </div>

            <div className="bg-rose-50/70 rounded-2xl border border-rose-200 p-4">
              <div className="flex items-center justify-between text-rose-800 text-xs font-bold">
                <span>{t('owner.cancelledAppointments')}</span>
                <XCircle className="w-4 h-4" />
              </div>
              <p className="text-2xl font-black text-rose-900 mt-2">
                {formatLocaleNumber(summary.cancelled_appointments, activeLang, 0)}
              </p>
              <p className="text-[11px] text-rose-700 mt-1">
                {((summary.cancelled_appointments / totalDenominator) * 100).toFixed(1)}% of total
              </p>
            </div>

            <div className="bg-orange-50/70 rounded-2xl border border-orange-200 p-4">
              <div className="flex items-center justify-between text-orange-800 text-xs font-bold">
                <span>{t('owner.noShowPatients')}</span>
                <UserX className="w-4 h-4" />
              </div>
              <p className="text-2xl font-black text-orange-900 mt-2">
                {formatLocaleNumber(summary.no_show_patients, activeLang, 0)}
              </p>
              <p className="text-[11px] text-orange-700 mt-1">
                {((summary.no_show_patients / totalDenominator) * 100).toFixed(1)}% of total
              </p>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
              <div className="flex items-center justify-between text-slate-500 text-xs font-bold">
                <span>{t('owner.avgWaitTime')}</span>
                <Clock className="w-4 h-4 text-sky-600" />
              </div>
              <p className="text-2xl font-black text-slate-900 mt-2">
                {report.wait_sample_count > 0 ? `${report.avg_waiting_minutes} min` : '0 min'}
              </p>
              <p className="text-[11px] text-slate-500 mt-1">
                Measured across {report.wait_sample_count} called tokens
              </p>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
              <div className="flex items-center justify-between text-slate-500 text-xs font-bold">
                <span>{t('owner.avgConsultDuration')}</span>
                <Clock className="w-4 h-4 text-emerald-600" />
              </div>
              <p className="text-2xl font-black text-slate-900 mt-2">
                {report.consultation_sample_count > 0 ? `${report.avg_consultation_minutes} min` : '0 min'}
              </p>
              <p className="text-[11px] text-slate-500 mt-1">
                Measured across {report.consultation_sample_count} completed consults
              </p>
            </div>
          </div>

          {/* Outcome Lifecycle Distribution Bar */}
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-slate-900">
                Status Separation: Booked vs Checked-In vs Completed vs Cancelled vs No-Show
              </h3>
              <span className="text-xs text-slate-500 font-medium">
                {summary.total_appointments} total records in selected window
              </span>
            </div>
            <div className="h-3.5 w-full rounded-full bg-slate-100 overflow-hidden flex">
              <div
                title={`Completed: ${summary.completed_consultations}`}
                style={{ width: `${(summary.completed_consultations / totalDenominator) * 100}%` }}
                className="bg-emerald-500"
              />
              <div
                title={`Active Checked-In: ${summary.active_checked_in}`}
                style={{ width: `${(summary.active_checked_in / totalDenominator) * 100}%` }}
                className="bg-blue-500"
              />
              <div
                title={`Booked Awaiting Arrival: ${summary.booked_count}`}
                style={{ width: `${(summary.booked_count / totalDenominator) * 100}%` }}
                className="bg-amber-400"
              />
              <div
                title={`Cancelled: ${summary.cancelled_appointments}`}
                style={{ width: `${(summary.cancelled_appointments / totalDenominator) * 100}%` }}
                className="bg-rose-500"
              />
              <div
                title={`No-Show: ${summary.no_show_patients}`}
                style={{ width: `${(summary.no_show_patients / totalDenominator) * 100}%` }}
                className="bg-orange-500"
              />
            </div>
            <div className="flex flex-wrap gap-4 text-[11px] font-semibold text-slate-600">
              <span className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
                Completed ({summary.completed_consultations})
              </span>
              <span className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-blue-500" />
                Checked-In Active ({summary.active_checked_in})
              </span>
              <span className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-amber-400" />
                Booked Awaiting Check-In ({summary.booked_count})
              </span>
              <span className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-rose-500" />
                Cancelled ({summary.cancelled_appointments})
              </span>
              <span className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-orange-500" />
                No-Show ({summary.no_show_patients})
              </span>
            </div>
          </div>

          {/* Doctor-Wise Patient Counts & Performance Table */}
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Doctor-Wise Patient Counts &amp; Turnaround Times</h3>
              <span className="text-xs text-slate-500">{report.doctor_breakdown.length} doctors shown</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 uppercase text-[10px] font-bold">
                  <tr>
                    <th className="px-4 py-3">Doctor</th>
                    <th className="px-3 py-3">Cabin</th>
                    <th className="px-3 py-3 text-right">Total</th>
                    <th className="px-3 py-3 text-right">Online</th>
                    <th className="px-3 py-3 text-right">Walk-In</th>
                    <th className="px-3 py-3 text-right">Booked</th>
                    <th className="px-3 py-3 text-right">Checked-In</th>
                    <th className="px-3 py-3 text-right">Completed</th>
                    <th className="px-3 py-3 text-right">Pending</th>
                    <th className="px-3 py-3 text-right">Cancelled</th>
                    <th className="px-3 py-3 text-right">No-Show</th>
                    <th className="px-3 py-3 text-right">Avg Wait</th>
                    <th className="px-4 py-3 text-right">Avg Consult</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {report.doctor_breakdown.map((row) => (
                    <tr key={row.doctor_id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <p className="font-bold text-slate-900">{row.doctor_name}</p>
                        <p className="text-[11px] text-slate-500">{row.specialty}</p>
                      </td>
                      <td className="px-3 py-3 font-mono text-slate-700">{row.room_number}</td>
                      <td className="px-3 py-3 text-right font-black text-slate-900">{row.total_appointments}</td>
                      <td className="px-3 py-3 text-right text-indigo-700 font-semibold">{row.online_appointments}</td>
                      <td className="px-3 py-3 text-right text-teal-700 font-semibold">{row.walkin_patients}</td>
                      <td className="px-3 py-3 text-right text-amber-700 font-semibold">{row.booked_count}</td>
                      <td className="px-3 py-3 text-right text-blue-700 font-semibold">{row.total_checked_in}</td>
                      <td className="px-3 py-3 text-right text-emerald-700 font-bold">{row.completed_consultations}</td>
                      <td className="px-3 py-3 text-right text-slate-700 font-semibold">{row.pending_patients}</td>
                      <td className="px-3 py-3 text-right text-rose-700 font-semibold">{row.cancelled_appointments}</td>
                      <td className="px-3 py-3 text-right text-orange-700 font-semibold">{row.no_show_patients}</td>
                      <td className="px-3 py-3 text-right font-mono text-slate-700">{row.avg_waiting_minutes}m</td>
                      <td className="px-4 py-3 text-right font-mono text-slate-700">{row.avg_consultation_minutes}m</td>
                    </tr>
                  ))}
                  {report.doctor_breakdown.length === 0 && (
                    <tr>
                      <td colSpan={13} className="px-4 py-8 text-center text-slate-500">
                        No doctors matched the selected filter.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Daily Trend Breakdown (shown when Weekly or Monthly or multi-day) */}
          {report.daily_breakdown.length > 1 && (
            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
              <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900">
                  {period === 'WEEKLY' ? 'Weekly' : 'Monthly'} Date-Wise Breakdown
                </h3>
                <span className="text-xs text-slate-500">{report.daily_breakdown.length} days</span>
              </div>
              <div className="overflow-x-auto max-h-80">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600 uppercase text-[10px] font-bold sticky top-0">
                    <tr>
                      <th className="px-4 py-2.5">Date</th>
                      <th className="px-3 py-2.5 text-right">Total</th>
                      <th className="px-3 py-2.5 text-right">Online</th>
                      <th className="px-3 py-2.5 text-right">Walk-In</th>
                      <th className="px-3 py-2.5 text-right">Checked-In</th>
                      <th className="px-3 py-2.5 text-right">Completed</th>
                      <th className="px-3 py-2.5 text-right">Pending</th>
                      <th className="px-3 py-2.5 text-right">Cancelled</th>
                      <th className="px-4 py-2.5 text-right">No-Show</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {report.daily_breakdown.map((d) => (
                      <tr key={d.report_date} className="hover:bg-slate-50/70">
                        <td className="px-4 py-2 font-mono font-semibold text-slate-800">{d.report_date}</td>
                        <td className="px-3 py-2 text-right font-bold">{d.total_appointments}</td>
                        <td className="px-3 py-2 text-right">{d.online_appointments}</td>
                        <td className="px-3 py-2 text-right">{d.walkin_patients}</td>
                        <td className="px-3 py-2 text-right">{d.total_checked_in}</td>
                        <td className="px-3 py-2 text-right text-emerald-700 font-semibold">
                          {d.completed_consultations}
                        </td>
                        <td className="px-3 py-2 text-right">{d.pending_patients}</td>
                        <td className="px-3 py-2 text-right text-rose-700">{d.cancelled_appointments}</td>
                        <td className="px-4 py-2 text-right text-orange-700">{d.no_show_patients}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};
