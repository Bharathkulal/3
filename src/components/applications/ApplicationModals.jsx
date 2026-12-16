import React, { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  AlertCircle,
  BellRing,
  Briefcase,
  Calendar,
  Loader2,
  Trash2,
  X,
} from 'lucide-react';
import { applicationsApi } from '../../services/careerApi';

export const APPLICATION_STAGES = [
  'Interested',
  'Applied',
  'Under Review',
  'Shortlisted',
  'Assessment',
  'Interview Scheduled',
  'Selected',
  'Rejected',
  'Withdrawn',
];

export const STAGE_BADGE_STYLES = {
  Interested: 'bg-slate-100 text-slate-700 border-slate-200',
  Applied: 'bg-blue-50 text-blue-700 border-blue-200',
  'Under Review': 'bg-indigo-50 text-indigo-700 border-indigo-200',
  Shortlisted: 'bg-amber-50 text-amber-800 border-amber-200',
  Assessment: 'bg-cyan-50 text-cyan-800 border-cyan-200',
  'Interview Scheduled': 'bg-orange-50 text-orange-700 border-orange-300 font-semibold',
  Selected: 'bg-emerald-50 text-emerald-700 border-emerald-200 font-semibold',
  Rejected: 'bg-red-50 text-red-700 border-red-200',
  Withdrawn: 'bg-neutral-100 text-neutral-600 border-neutral-200',
};

const INPUT_CLS =
  'w-full bg-white border border-neutral-300 focus:border-[#F97316] focus:ring-2 focus:ring-[#F97316]/15 rounded-xl px-3.5 py-2.5 text-sm text-[#111827] placeholder-neutral-400 outline-none transition';

function LightModalBackdrop({ open, onClose, title, subtitle, icon: Icon, maxWidth = 'max-w-2xl', children }) {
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
            className="fixed inset-0 bg-black/60 backdrop-blur-xs"
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: 12 }}
            transition={{ duration: 0.18 }}
            className={`relative z-10 w-full ${maxWidth} bg-white text-[#111827] border border-neutral-200 rounded-2xl shadow-2xl overflow-hidden my-auto`}
          >
            <div className="px-5 py-4 border-b border-neutral-200 flex items-center justify-between gap-3 bg-[#F8F9FA]">
              <div className="flex items-center gap-3 min-w-0">
                {Icon && (
                  <div className="w-9 h-9 rounded-xl bg-orange-50 border border-orange-200 flex items-center justify-center shrink-0">
                    <Icon className="w-4 h-4 text-[#F97316]" />
                  </div>
                )}
                <div className="min-w-0">
                  <h3 className="text-base font-bold text-[#111827] truncate">{title}</h3>
                  {subtitle && <p className="text-xs text-[#6B7280] truncate">{subtitle}</p>}
                </div>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close modal"
                className="p-1.5 rounded-lg hover:bg-neutral-200/70 text-[#6B7280] hover:text-[#111827] transition cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 max-h-[82vh] overflow-y-auto">{children}</div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

export function ApplicationFormModal({ open, onClose, application, resumes = [], onSaved }) {
  const isEdit = Boolean(application);
  const todayStr = new Date().toISOString().slice(0, 10);

  const [form, setForm] = useState({
    company_name: '',
    job_title: '',
    job_description: '',
    application_type: 'Job',
    company_website: '',
    application_url: '',
    applied_date: todayStr,
    status: 'Applied',
    location: '',
    salary: '',
    resume_id: '',
    resume_used: '',
    notes: '',
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    setError('');
    if (application) {
      setForm({
        company_name: application.company_name || '',
        job_title: application.job_title || '',
        job_description: application.job_description || '',
        application_type: application.application_type || 'Job',
        company_website: application.company_website || '',
        application_url: application.application_url || '',
        applied_date: (application.applied_date || todayStr).slice(0, 10),
        status: application.status || 'Applied',
        location: application.location || '',
        salary: application.salary || '',
        resume_id: application.resume_id || '',
        resume_used: application.resume_used || '',
        notes: application.notes || '',
      });
    } else {
      const firstResume = resumes[0];
      setForm({
        company_name: '',
        job_title: '',
        job_description: '',
        application_type: 'Job',
        company_website: '',
        application_url: '',
        applied_date: todayStr,
        status: 'Applied',
        location: '',
        salary: '',
        resume_id: firstResume?.id || '',
        resume_used: firstResume?.title || '',
        notes: '',
      });
    }
  }, [open, application, resumes, todayStr]);

  const handleResumeSelect = (rid) => {
    const match = resumes.find((r) => r.id === rid);
    setForm((prev) => ({
      ...prev,
      resume_id: rid,
      resume_used: match ? match.title : prev.resume_used,
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.company_name.trim() || !form.job_title.trim()) {
      setError('Company Name and Job/Internship Title are required.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const payload = {
        ...form,
        company_name: form.company_name.trim(),
        job_title: form.job_title.trim(),
        resume_id: form.resume_id || null,
      };
      const saved = isEdit
        ? await applicationsApi.update(application.id, payload)
        : await applicationsApi.create(payload);
      onSaved(saved);
      onClose();
    } catch (err) {
      setError(err.message || 'Unable to save application.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <LightModalBackdrop
      open={open}
      onClose={onClose}
      title={isEdit ? `Edit Application — ${application?.company_name}` : 'Add New Application'}
      subtitle="Track job & internship details, applied resume, URLs, and current pipeline stage"
      icon={Briefcase}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Company Name *</label>
            <input
              type="text"
              required
              value={form.company_name}
              onChange={(e) => setForm((p) => ({ ...p, company_name: e.target.value }))}
              placeholder="e.g., Infosys, Razorpay, Zoho"
              className={INPUT_CLS}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Job / Internship Title *</label>
            <input
              type="text"
              required
              value={form.job_title}
              onChange={(e) => setForm((p) => ({ ...p, job_title: e.target.value }))}
              placeholder="e.g., Python Backend Developer"
              className={INPUT_CLS}
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Application Type</label>
            <select
              value={form.application_type}
              onChange={(e) => setForm((p) => ({ ...p, application_type: e.target.value }))}
              className={INPUT_CLS}
            >
              <option value="Job">Job</option>
              <option value="Internship">Internship</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Current Status</label>
            <select
              value={form.status}
              onChange={(e) => setForm((p) => ({ ...p, status: e.target.value }))}
              className={INPUT_CLS}
            >
              {APPLICATION_STAGES.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Applied Date</label>
            <input
              type="date"
              value={form.applied_date}
              onChange={(e) => setForm((p) => ({ ...p, applied_date: e.target.value }))}
              className={INPUT_CLS}
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Location</label>
            <input
              type="text"
              value={form.location}
              onChange={(e) => setForm((p) => ({ ...p, location: e.target.value }))}
              placeholder="e.g., Bengaluru / Remote"
              className={INPUT_CLS}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Salary / Stipend</label>
            <input
              type="text"
              value={form.salary}
              onChange={(e) => setForm((p) => ({ ...p, salary: e.target.value }))}
              placeholder="e.g., 6 LPA or ₹25,000/month"
              className={INPUT_CLS}
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Company Website</label>
            <input
              type="text"
              value={form.company_website}
              onChange={(e) => setForm((p) => ({ ...p, company_website: e.target.value }))}
              placeholder="https://company.com"
              className={INPUT_CLS}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Application URL</label>
            <input
              type="text"
              value={form.application_url}
              onChange={(e) => setForm((p) => ({ ...p, application_url: e.target.value }))}
              placeholder="https://careers.company.com/job/..."
              className={INPUT_CLS}
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Select Bimba AI Resume</label>
            <select
              value={form.resume_id}
              onChange={(e) => handleResumeSelect(e.target.value)}
              className={INPUT_CLS}
            >
              <option value="">Custom / External Resume</option>
              {resumes.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.title}
                  {r.ats_score !== null && r.ats_score !== undefined ? ` (ATS ${r.ats_score}%)` : ''}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Resume Used Label</label>
            <input
              type="text"
              value={form.resume_used}
              onChange={(e) => setForm((p) => ({ ...p, resume_used: e.target.value }))}
              placeholder="e.g., Full-Stack Resume v2"
              className={INPUT_CLS}
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-[#374151] mb-1">Job Description</label>
          <textarea
            rows={3}
            value={form.job_description}
            onChange={(e) => setForm((p) => ({ ...p, job_description: e.target.value }))}
            placeholder="Paste key responsibilities, required stack, or eligibility details..."
            className={INPUT_CLS}
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-[#374151] mb-1">Personal Notes</label>
          <textarea
            rows={2}
            value={form.notes}
            onChange={(e) => setForm((p) => ({ ...p, notes: e.target.value }))}
            placeholder="Recruiter contact, referral name, or preparation checklist..."
            className={INPUT_CLS}
          />
        </div>

        <div className="pt-3 border-t border-neutral-200 flex justify-end gap-2.5">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2.5 rounded-xl bg-neutral-100 hover:bg-neutral-200 text-sm font-semibold text-[#374151] cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="px-5 py-2.5 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-sm font-semibold inline-flex items-center gap-2 disabled:opacity-60 cursor-pointer shadow-xs"
          >
            {saving && <Loader2 className="w-4 h-4 animate-spin" />}
            <span>{isEdit ? 'Save Changes' : 'Add Application'}</span>
          </button>
        </div>
      </form>
    </LightModalBackdrop>
  );
}

export function DeleteApplicationModal({ open, onClose, application, onDeleted }) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState('');

  const handleDelete = async () => {
    if (!application) return;
    setDeleting(true);
    setError('');
    try {
      await applicationsApi.remove(application.id);
      onDeleted(application.id);
      onClose();
    } catch (err) {
      setError(err.message || 'Unable to delete application.');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <LightModalBackdrop
      open={open}
      onClose={onClose}
      title="Delete Application?"
      subtitle="This action permanently removes the application and its interview timeline."
      icon={Trash2}
      maxWidth="max-w-md"
    >
      <div className="space-y-4">
        {error && (
          <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs">{error}</div>
        )}
        <p className="text-sm text-[#4B5563]">
          Are you sure you want to delete{' '}
          <span className="font-bold text-[#111827]">{application?.job_title}</span> at{' '}
          <span className="font-bold text-[#111827]">{application?.company_name}</span>?
        </p>
        <div className="pt-2 flex justify-end gap-2.5 border-t border-neutral-200">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl bg-neutral-100 hover:bg-neutral-200 text-sm font-semibold text-[#374151] cursor-pointer"
          >
            Keep It
          </button>
          <button
            type="button"
            disabled={deleting}
            onClick={handleDelete}
            className="px-4 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-sm font-semibold inline-flex items-center gap-2 disabled:opacity-60 cursor-pointer"
          >
            {deleting && <Loader2 className="w-4 h-4 animate-spin" />}
            <span>Delete Application</span>
          </button>
        </div>
      </div>
    </LightModalBackdrop>
  );
}

export function InterviewScheduleModal({ open, onClose, applicationId, onUpdated }) {
  const todayStr = new Date().toISOString().slice(0, 10);
  const [form, setForm] = useState({
    round_name: 'Technical Round 1',
    interview_date: todayStr,
    interview_time: '10:30 AM',
    location_or_mode: 'Online Video Call',
    meeting_link: '',
    prep_notes: '',
    reminder_enabled: true,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (open) {
      setError('');
      setForm({
        round_name: 'Technical Round 1',
        interview_date: todayStr,
        interview_time: '10:30 AM',
        location_or_mode: 'Online Video Call',
        meeting_link: '',
        prep_notes: '',
        reminder_enabled: true,
      });
    }
  }, [open, todayStr]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      const updated = await applicationsApi.addInterview(applicationId, form);
      onUpdated(updated);
      onClose();
    } catch (err) {
      setError(err.message || 'Unable to schedule interview.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <LightModalBackdrop
      open={open}
      onClose={onClose}
      title="Add Interview Round"
      subtitle="Save date, time, meeting link, and preparation checklist"
      icon={Calendar}
      maxWidth="max-w-lg"
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs">{error}</div>
        )}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Round Name *</label>
            <input
              type="text"
              required
              value={form.round_name}
              onChange={(e) => setForm((p) => ({ ...p, round_name: e.target.value }))}
              className={INPUT_CLS}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Mode / Location</label>
            <input
              type="text"
              value={form.location_or_mode}
              onChange={(e) => setForm((p) => ({ ...p, location_or_mode: e.target.value }))}
              placeholder="Google Meet / On-site"
              className={INPUT_CLS}
            />
          </div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Interview Date *</label>
            <input
              type="date"
              required
              value={form.interview_date}
              onChange={(e) => setForm((p) => ({ ...p, interview_date: e.target.value }))}
              className={INPUT_CLS}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Interview Time</label>
            <input
              type="text"
              value={form.interview_time}
              onChange={(e) => setForm((p) => ({ ...p, interview_time: e.target.value }))}
              placeholder="e.g., 2:30 PM"
              className={INPUT_CLS}
            />
          </div>
        </div>
        <div>
          <label className="block text-xs font-semibold text-[#374151] mb-1">Meeting Link</label>
          <input
            type="text"
            value={form.meeting_link}
            onChange={(e) => setForm((p) => ({ ...p, meeting_link: e.target.value }))}
            placeholder="https://meet.google.com/..."
            className={INPUT_CLS}
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-[#374151] mb-1">Interview Preparation Notes</label>
          <textarea
            rows={3}
            value={form.prep_notes}
            onChange={(e) => setForm((p) => ({ ...p, prep_notes: e.target.value }))}
            placeholder="Topics to revise, project talking points, questions for interviewer..."
            className={INPUT_CLS}
          />
        </div>
        <label className="flex items-center gap-2.5 text-xs text-[#374151] cursor-pointer">
          <input
            type="checkbox"
            checked={form.reminder_enabled}
            onChange={(e) => setForm((p) => ({ ...p, reminder_enabled: e.target.checked }))}
            className="w-4 h-4 accent-[#F97316]"
          />
          <span>Notify me automatically when this interview is upcoming</span>
        </label>
        <div className="pt-3 border-t border-neutral-200 flex justify-end gap-2.5">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2.5 rounded-xl bg-neutral-100 hover:bg-neutral-200 text-sm font-semibold text-[#374151] cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="px-5 py-2.5 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-sm font-semibold inline-flex items-center gap-2 disabled:opacity-60 cursor-pointer"
          >
            {saving && <Loader2 className="w-4 h-4 animate-spin" />}
            <span>Save Interview</span>
          </button>
        </div>
      </form>
    </LightModalBackdrop>
  );
}

export function ReminderModal({ open, onClose, applicationId, onUpdated }) {
  const todayStr = new Date().toISOString().slice(0, 10);
  const [form, setForm] = useState({
    title: 'Send polite follow-up email',
    remind_date: todayStr,
    remind_time: '10:00 AM',
    reminder_type: 'follow_up',
    note: '',
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (open) {
      setError('');
      setForm({
        title: 'Send polite follow-up email',
        remind_date: todayStr,
        remind_time: '10:00 AM',
        reminder_type: 'follow_up',
        note: '',
      });
    }
  }, [open, todayStr]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      const updated = await applicationsApi.addReminder(applicationId, form);
      onUpdated(updated);
      onClose();
    } catch (err) {
      setError(err.message || 'Unable to set reminder.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <LightModalBackdrop
      open={open}
      onClose={onClose}
      title="Set Follow-Up Reminder"
      subtitle="Receive an in-app notification on or before the reminder date"
      icon={BellRing}
      maxWidth="max-w-md"
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs">{error}</div>
        )}
        <div>
          <label className="block text-xs font-semibold text-[#374151] mb-1">Reminder Title *</label>
          <input
            type="text"
            required
            value={form.title}
            onChange={(e) => setForm((p) => ({ ...p, title: e.target.value }))}
            className={INPUT_CLS}
          />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Reminder Type</label>
            <select
              value={form.reminder_type}
              onChange={(e) => setForm((p) => ({ ...p, reminder_type: e.target.value }))}
              className={INPUT_CLS}
            >
              <option value="follow_up">Follow-up</option>
              <option value="interview">Interview Prep</option>
              <option value="deadline">Deadline</option>
              <option value="custom">Custom</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#374151] mb-1">Due Date *</label>
            <input
              type="date"
              required
              value={form.remind_date}
              onChange={(e) => setForm((p) => ({ ...p, remind_date: e.target.value }))}
              className={INPUT_CLS}
            />
          </div>
        </div>
        <div>
          <label className="block text-xs font-semibold text-[#374151] mb-1">Time (Optional)</label>
          <input
            type="text"
            value={form.remind_time}
            onChange={(e) => setForm((p) => ({ ...p, remind_time: e.target.value }))}
            placeholder="e.g., 10:00 AM"
            className={INPUT_CLS}
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-[#374151] mb-1">Note</label>
          <textarea
            rows={2}
            value={form.note}
            onChange={(e) => setForm((p) => ({ ...p, note: e.target.value }))}
            placeholder="Context for your follow-up or action item..."
            className={INPUT_CLS}
          />
        </div>
        <div className="pt-3 border-t border-neutral-200 flex justify-end gap-2.5">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2.5 rounded-xl bg-neutral-100 hover:bg-neutral-200 text-sm font-semibold text-[#374151] cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="px-5 py-2.5 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-sm font-semibold inline-flex items-center gap-2 disabled:opacity-60 cursor-pointer"
          >
            {saving && <Loader2 className="w-4 h-4 animate-spin" />}
            <span>Set Reminder</span>
          </button>
        </div>
      </form>
    </LightModalBackdrop>
  );
}
