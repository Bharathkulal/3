import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertCircle,
  Award,
  Layers,
  Loader2,
  SlidersHorizontal,
  Trash2,
  X,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';

export const DRIVE_STATUS_OPTIONS = [
  'Draft',
  'Upcoming',
  'Registration Open',
  'Registration Closed',
  'Ongoing',
  'Completed',
  'Cancelled',
];

export const DRIVE_STATUS_STYLES = {
  Draft: 'bg-slate-100 text-slate-700 border-slate-200',
  Upcoming: 'bg-sky-50 text-sky-700 border-sky-200',
  'Registration Open': 'bg-orange-600 text-white border-orange-600 font-bold',
  'Registration Closed': 'bg-amber-50 text-amber-800 border-amber-200',
  Ongoing: 'bg-indigo-50 text-indigo-700 border-indigo-200 font-semibold',
  Completed: 'bg-emerald-50 text-emerald-700 border-emerald-200 font-semibold',
  Cancelled: 'bg-red-50 text-red-700 border-red-200',
};

export const DRIVE_ELIGIBILITY_STYLES = {
  Eligible: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  'Pending Verification': 'bg-amber-50 text-amber-800 border-amber-200',
  'Not Eligible': 'bg-red-50 text-red-700 border-red-200',
};

export const DRIVE_APPLICANT_STYLES = {
  Submitted: 'bg-slate-100 text-slate-700 border-slate-200',
  Approved: 'bg-sky-50 text-sky-700 border-sky-200',
  Shortlisted: 'bg-orange-50 text-orange-700 border-orange-200 font-semibold',
  'In Progress': 'bg-indigo-50 text-indigo-700 border-indigo-200',
  Selected: 'bg-emerald-50 text-emerald-700 border-emerald-200 font-bold',
  Waitlisted: 'bg-amber-50 text-amber-800 border-amber-200',
  Rejected: 'bg-red-50 text-red-700 border-red-200',
};

export const RESULT_CATEGORY_OPTIONS = [
  'Pending Results',
  'Selected',
  'Waitlisted',
  'Offer Accepted',
  'Offer Declined',
  'Rejected',
];

const INPUT_CLS =
  'w-full bg-white border border-slate-300 focus:border-orange-500 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 outline-none';

function CleanModal({ open, onClose, title, subtitle, icon: Icon, maxWidth = 'max-w-lg', children }) {
  return (
    <AnimatePresence>
      {open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 overflow-y-auto"
          role="dialog"
          aria-modal="true"
        >
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-slate-900/55 backdrop-blur-xs"
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.97, y: 10 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.97, y: 10 }}
            className={`relative z-10 w-full ${maxWidth} bg-white text-slate-900 border border-slate-200 rounded-2xl shadow-2xl overflow-hidden my-auto`}
          >
            <div className="px-5 py-4 border-b border-slate-200 bg-slate-50 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5 min-w-0">
                {Icon && (
                  <div className="w-8 h-8 rounded-xl bg-orange-50 border border-orange-200 flex items-center justify-center shrink-0">
                    <Icon className="w-4 h-4 text-orange-600" />
                  </div>
                )}
                <div className="min-w-0">
                  <h3 className="text-sm font-bold text-slate-900 truncate">{title}</h3>
                  {subtitle && <p className="text-xs text-slate-500 truncate">{subtitle}</p>}
                </div>
              </div>
              <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-500 cursor-pointer">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 max-h-[80vh] overflow-y-auto">{children}</div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

export function DeleteDriveModal({ open, onClose, drive, onDeleted }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const handleConfirm = async () => {
    if (!drive) return;
    setBusy(true);
    setErr('');
    try {
      await placementApi.deleteDrive(drive.id);
      onDeleted(drive.id);
      onClose();
    } catch (e) {
      setErr(e.message || 'Unable to delete placement drive.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <CleanModal
      open={open}
      onClose={onClose}
      title="Delete Placement Drive?"
      subtitle="Removes the drive and its registrations."
      icon={Trash2}
      maxWidth="max-w-md"
    >
      <div className="space-y-4">
        {err && <div className="p-3 rounded-xl bg-red-50 text-red-700 text-xs">{err}</div>}
        <p className="text-sm text-slate-600">
          Are you sure you want to delete <strong>{drive?.drive_title}</strong> ({drive?.company_name})?
        </p>
        <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl bg-slate-100 text-xs font-semibold text-slate-700 cursor-pointer">
            Cancel
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={handleConfirm}
            className="px-4 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
          >
            {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>Delete Drive</span>
          </button>
        </div>
      </div>
    </CleanModal>
  );
}

export function DriveStatusModal({ open, onClose, drive, onUpdated }) {
  const [statusVal, setStatusVal] = useState('Registration Open');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (open && drive) {
      setStatusVal(drive.status || 'Registration Open');
      setReason('');
    }
  }, [open, drive]);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const updated = await placementApi.overrideDriveStatus(drive.id, statusVal, reason, true);
      onUpdated(updated);
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <CleanModal
      open={open}
      onClose={onClose}
      title="Override Drive Status"
      subtitle={drive?.drive_title}
      icon={SlidersHorizontal}
      maxWidth="max-w-md"
    >
      <form onSubmit={submit} className="space-y-4">
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Drive Status</label>
          <select value={statusVal} onChange={(e) => setStatusVal(e.target.value)} className={INPUT_CLS}>
            {DRIVE_STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Reason / Note</label>
          <input
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Optional reason for manual status override"
            className={INPUT_CLS}
          />
        </div>
        <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl bg-slate-100 text-xs font-semibold text-slate-700 cursor-pointer">
            Cancel
          </button>
          <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-orange-600 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer">
            {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>Save Status</span>
          </button>
        </div>
      </form>
    </CleanModal>
  );
}

export function RoundFormModal({ open, onClose, driveId, round = null, onSaved }) {
  const isEdit = Boolean(round);
  const [form, setForm] = useState({
    name: '',
    order: '8',
    is_optional: false,
    round_date: '',
    round_time: '',
    venue_or_link: '',
    instructions: '',
    status: 'pending',
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (!open) return;
    setErr('');
    if (round) {
      setForm({
        name: round.name || '',
        order: String(round.order ?? 1),
        is_optional: Boolean(round.is_optional),
        round_date: round.round_date || '',
        round_time: round.round_time || '',
        venue_or_link: round.venue_or_link || '',
        instructions: round.instructions || '',
        status: round.status || 'pending',
      });
    } else {
      setForm({
        name: '',
        order: '8',
        is_optional: false,
        round_date: '',
        round_time: '',
        venue_or_link: '',
        instructions: '',
        status: 'pending',
      });
    }
  }, [open, round]);

  const submit = async (e) => {
    e.preventDefault();
    if (!form.name.trim()) {
      setErr('Round name is required.');
      return;
    }
    setBusy(true);
    setErr('');
    try {
      const payload = {
        ...form,
        name: form.name.trim(),
        order: Math.max(1, Number(form.order) || 1),
      };
      const updated = isEdit
        ? await placementApi.updateDriveRound(driveId, round.id, payload)
        : await placementApi.addDriveRound(driveId, payload);
      onSaved(updated);
      onClose();
    } catch (e2) {
      setErr(e2.message || 'Unable to save round.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <CleanModal
      open={open}
      onClose={onClose}
      title={isEdit ? `Edit Round — ${round?.name}` : 'Add Custom Recruitment Round'}
      icon={Layers}
    >
      <form onSubmit={submit} className="space-y-3.5">
        {err && <div className="p-3 rounded-xl bg-red-50 text-red-700 text-xs">{err}</div>}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="sm:col-span-2">
            <label className="block text-xs font-semibold text-slate-700 mb-1">Round Name *</label>
            <input type="text" required value={form.name} onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))} placeholder="e.g., Coding Round / Case Study" className={INPUT_CLS} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Order</label>
            <input type="number" min="1" value={form.order} onChange={(e) => setForm((p) => ({ ...p, order: e.target.value }))} className={INPUT_CLS} />
          </div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Round Date</label>
            <input type="date" value={form.round_date} onChange={(e) => setForm((p) => ({ ...p, round_date: e.target.value }))} className={INPUT_CLS} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Round Time</label>
            <input type="text" value={form.round_time} onChange={(e) => setForm((p) => ({ ...p, round_time: e.target.value }))} placeholder="10:30 AM" className={INPUT_CLS} />
          </div>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Venue / Meeting Link</label>
          <input type="text" value={form.venue_or_link} onChange={(e) => setForm((p) => ({ ...p, venue_or_link: e.target.value }))} placeholder="Lab 204 or Teams URL" className={INPUT_CLS} />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Instructions for Candidates</label>
          <textarea rows={2} value={form.instructions} onChange={(e) => setForm((p) => ({ ...p, instructions: e.target.value }))} className={INPUT_CLS} />
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
          <input type="checkbox" checked={form.is_optional} onChange={(e) => setForm((p) => ({ ...p, is_optional: e.target.checked }))} className="accent-orange-600" />
          <span>Mark this round as optional</span>
        </label>
        <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl bg-slate-100 text-xs font-semibold text-slate-700 cursor-pointer">
            Cancel
          </button>
          <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-orange-600 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer">
            {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>Save Round</span>
          </button>
        </div>
      </form>
    </CleanModal>
  );
}

export function SingleResultModal({ open, onClose, driveId, applicant, onSaved }) {
  const [form, setForm] = useState({
    result_category: 'Selected',
    final_ctc: '',
    offer_date: '',
    offer_status: 'Offered',
    remarks: '',
  });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (open && applicant) {
      setForm({
        result_category: applicant.result_category || 'Selected',
        final_ctc: applicant.final_ctc || '',
        offer_date: applicant.offer_date || new Date().toISOString().slice(0, 10),
        offer_status: applicant.offer_status || 'Offered',
        remarks: applicant.officer_remarks || '',
      });
    }
  }, [open, applicant]);

  const submit = async (e) => {
    e.preventDefault();
    if (!applicant) return;
    setBusy(true);
    try {
      const updated = await placementApi.updateSingleDriveResult(driveId, applicant.student_id, form);
      onSaved(updated);
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <CleanModal
      open={open}
      onClose={onClose}
      title={`Update Final Result — ${applicant?.full_name}`}
      subtitle={applicant?.usn || applicant?.email}
      icon={Award}
      maxWidth="max-w-md"
    >
      <form onSubmit={submit} className="space-y-3.5">
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Result Category</label>
          <select value={form.result_category} onChange={(e) => setForm((p) => ({ ...p, result_category: e.target.value }))} className={INPUT_CLS}>
            {RESULT_CATEGORY_OPTIONS.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Final CTC</label>
            <input type="text" value={form.final_ctc} onChange={(e) => setForm((p) => ({ ...p, final_ctc: e.target.value }))} placeholder="6.5 LPA" className={INPUT_CLS} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Offer Date</label>
            <input type="date" value={form.offer_date} onChange={(e) => setForm((p) => ({ ...p, offer_date: e.target.value }))} className={INPUT_CLS} />
          </div>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Offer Status</label>
          <input type="text" value={form.offer_status} onChange={(e) => setForm((p) => ({ ...p, offer_status: e.target.value }))} placeholder="Offered / Accepted / Declined" className={INPUT_CLS} />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Remarks</label>
          <textarea rows={2} value={form.remarks} onChange={(e) => setForm((p) => ({ ...p, remarks: e.target.value }))} className={INPUT_CLS} />
        </div>
        <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl bg-slate-100 text-xs font-semibold text-slate-700 cursor-pointer">
            Cancel
          </button>
          <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-orange-600 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer">
            {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>Save Result</span>
          </button>
        </div>
      </form>
    </CleanModal>
  );
}
