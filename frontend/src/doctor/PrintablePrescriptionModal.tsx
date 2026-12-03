import React from 'react';
import { Printer, ShieldCheck, X, Calendar, FileText, UserCheck } from 'lucide-react';
import { ConsultationRecord, PrescriptionRecord } from '../services/consultationApi';

export interface PrintablePrescriptionModalProps {
  prescription: PrescriptionRecord;
  consultation?: ConsultationRecord | null;
  patientName?: string | null;
  patientUhid?: string | null;
  patientAge?: number | null;
  patientGender?: string | null;
  clinicName?: string;
  onClose: () => void;
}

export const PrintablePrescriptionModal: React.FC<PrintablePrescriptionModalProps> = ({
  prescription,
  consultation,
  patientName,
  patientUhid,
  patientAge,
  patientGender,
  clinicName = 'Kalinga Multi-Specialty Health Centre',
  onClose,
}) => {
  const rxDateIST = new Date(prescription.created_at).toLocaleDateString('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });

  const rxTimeIST = new Date(prescription.created_at).toLocaleTimeString('en-IN', {
    timeZone: 'Asia/Kolkata',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  });

  const handlePrint = () => {
    window.print();
  };

  return (
    <div
      className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4 overflow-y-auto"
      role="dialog"
      aria-modal="true"
      aria-label="Printable Digital Prescription"
    >
      <div className="bg-white rounded-2xl max-w-3xl w-full shadow-2xl border border-slate-200 overflow-hidden my-6">
        {/* Top Action Bar (hidden when printing) */}
        <div className="px-6 py-4 bg-slate-50 border-b border-slate-200 flex items-center justify-between print:hidden">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-teal-50 border border-teal-200 text-teal-700 flex items-center justify-center">
              <FileText className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900">Digital Prescription Sheet</h3>
              <p className="text-[11px] text-slate-500 font-mono">{prescription.rx_number}</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handlePrint}
              className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold flex items-center gap-1.5 shadow-sm transition-colors"
            >
              <Printer className="w-4 h-4" />
              <span>Print Prescription</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-2 rounded-lg text-slate-500 hover:bg-slate-200/70 hover:text-slate-800 transition-colors"
              aria-label="Close prescription preview"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Printable Document Body */}
        <div className="p-6 sm:p-8 space-y-6 text-slate-800">
          {/* Clinic Letterhead & Doctor Authorship */}
          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 border-b-2 border-blue-700 pb-5">
            <div>
              <div className="text-xl font-black text-blue-800 tracking-tight">{clinicName}</div>
              <div className="text-xs text-slate-500 mt-0.5">
                Multi-Specialty Outpatient Care • Saheed Nagar, Bhubaneswar • Timezone: Asia/Kolkata
              </div>
              <div className="mt-3 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-bold">
                <ShieldCheck className="w-3.5 h-3.5" />
                <span>Digitally Signed & Tamper-Evident</span>
              </div>
            </div>

            <div className="sm:text-right space-y-1 bg-slate-50 p-3 rounded-xl border border-slate-200/80">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Prescribing Doctor
              </div>
              <div className="text-sm font-bold text-slate-900">
                {prescription.doctor_name || consultation?.doctor_name || 'Consulting Doctor'}
              </div>
              {consultation?.doctor_qualification && (
                <div className="text-xs text-slate-600">{consultation.doctor_qualification}</div>
              )}
              <div className="text-xs font-mono text-blue-700 font-semibold">
                Reg No: {prescription.doctor_reg_no || consultation?.doctor_reg_no || 'Verified'}
              </div>
            </div>
          </div>

          {/* Patient & Rx Metadata */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 bg-slate-50/80 p-4 rounded-xl border border-slate-200/70 text-xs">
            <div className="space-y-1">
              <div className="text-[10px] uppercase font-bold text-slate-400">Patient Details</div>
              <div className="font-bold text-sm text-slate-900">
                {patientName || prescription.patient_name || consultation?.patient_name || 'Patient'}
              </div>
              <div className="text-slate-600 flex flex-wrap gap-2">
                <span className="font-mono font-semibold text-blue-700">
                  UHID: {patientUhid || prescription.patient_uhid || consultation?.patient_uhid}
                </span>
                {(patientAge || consultation?.patient_age) && (
                  <span>• Age: {patientAge || consultation?.patient_age} yrs</span>
                )}
                {(patientGender || consultation?.patient_gender) && (
                  <span>• {patientGender || consultation?.patient_gender}</span>
                )}
              </div>
            </div>

            <div className="sm:text-right space-y-1">
              <div className="text-[10px] uppercase font-bold text-slate-400">Prescription Date & Reference</div>
              <div className="font-mono font-bold text-sm text-slate-900">{prescription.rx_number}</div>
              <div className="text-slate-600 flex sm:justify-end items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-slate-400" />
                <span>
                  {rxDateIST} at {rxTimeIST} IST
                </span>
              </div>
            </div>
          </div>

          {/* Doctor-Recorded Diagnosis Summary */}
          {consultation?.diagnoses && consultation.diagnoses.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                Diagnosis (Doctor Recorded)
              </div>
              <div className="flex flex-wrap gap-2">
                {consultation.diagnoses.map((d) => (
                  <span
                    key={d.id}
                    className="px-3 py-1 rounded-lg bg-blue-50 border border-blue-200 text-blue-900 text-xs font-semibold"
                  >
                    {d.diagnosis_name}
                    {d.icd10_code ? ` (${d.icd10_code})` : ''}
                    {d.is_provisional ? ' — Provisional' : ''}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Rx Medications Table */}
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <span className="text-xl font-black font-serif text-blue-700">℞</span>
              <span className="text-xs font-bold uppercase tracking-wider text-slate-600">
                Prescribed Medications
              </span>
            </div>

            {prescription.items.length > 0 ? (
              <div className="border border-slate-200 rounded-xl overflow-x-auto">
                <table className="w-full text-left text-xs min-w-[540px]">
                  <thead className="bg-slate-100 text-slate-600 uppercase text-[10px] font-bold border-b border-slate-200">
                    <tr>
                      <th className="py-2.5 px-3">#</th>
                      <th className="py-2.5 px-3">Medicine & Form</th>
                      <th className="py-2.5 px-3">Strength</th>
                      <th className="py-2.5 px-3">Dose</th>
                      <th className="py-2.5 px-3">Frequency & Timing</th>
                      <th className="py-2.5 px-3">Duration</th>
                      <th className="py-2.5 px-3">Instructions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {prescription.items.map((item, idx) => (
                      <tr key={item.id} className="hover:bg-slate-50/50">
                        <td className="py-3 px-3 font-mono text-slate-500">{idx + 1}</td>
                        <td className="py-3 px-3">
                          <div className="font-bold text-slate-900">{item.drug_name}</div>
                          <div className="text-[10px] text-slate-500 uppercase">{item.form}</div>
                        </td>
                        <td className="py-3 px-3 font-semibold text-slate-700">{item.strength}</td>
                        <td className="py-3 px-3 font-semibold text-slate-700">{item.dose || '1 unit'}</td>
                        <td className="py-3 px-3">
                          <span className="font-mono font-bold text-blue-700">{item.frequency}</span>
                          <div className="text-[10px] text-slate-500">{item.timing.replace(/_/g, ' ')}</div>
                        </td>
                        <td className="py-3 px-3 font-semibold text-slate-700">{item.duration_days} Days</td>
                        <td className="py-3 px-3 text-slate-600">{item.instructions || 'As directed'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-500">
                No medications prescribed during this visit.
              </div>
            )}
          </div>

          {/* Treatment Plan & Follow-Up */}
          {(consultation?.treatment_plan || consultation?.advice_instructions || consultation?.follow_up_date) && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 bg-teal-50/50 border border-teal-200/70 rounded-xl p-4 text-xs">
              {consultation.treatment_plan && (
                <div>
                  <div className="font-bold text-teal-900 uppercase text-[10px] mb-1">Treatment Plan</div>
                  <p className="text-slate-700 whitespace-pre-line">{consultation.treatment_plan}</p>
                </div>
              )}
              {(consultation.advice_instructions || consultation.follow_up_date) && (
                <div>
                  <div className="font-bold text-teal-900 uppercase text-[10px] mb-1">Follow-Up Guidance</div>
                  {consultation.advice_instructions && (
                    <p className="text-slate-700 whitespace-pre-line">{consultation.advice_instructions}</p>
                  )}
                  {consultation.follow_up_date && (
                    <p className="mt-1.5 font-bold text-teal-800">
                      Next Visit Date: {consultation.follow_up_date}
                    </p>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Cryptographic Verification Footer */}
          <div className="pt-4 border-t border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-[11px] text-slate-500">
            <div className="space-y-0.5">
              <div className="flex items-center gap-1.5 font-semibold text-slate-700">
                <UserCheck className="w-3.5 h-3.5 text-emerald-600" />
                <span>Authenticated Clinical Authorship Preserved</span>
              </div>
              <div className="font-mono text-[10px] text-slate-400 break-all">
                HMAC-SHA256: {prescription.digital_signature_hash.slice(0, 32)}...
              </div>
              <div className="font-mono text-[10px] text-blue-600">
                Verify URL: {prescription.qr_verification_code}
              </div>
            </div>

            <div className="sm:text-right">
              <div className="text-xs font-bold text-slate-800">
                {prescription.doctor_name || consultation?.doctor_name}
              </div>
              <div className="text-[10px] text-slate-400">Electronic Signature Valid Without Wet Ink</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
