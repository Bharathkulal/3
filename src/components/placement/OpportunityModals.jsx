import React, { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  X,
  Briefcase,
  GraduationCap,
  Edit3,
  Loader2,
  AlertCircle,
  UserCheck,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';

export const OPPORTUNITY_STATUS_OPTIONS = [
  'Draft',
  'Published',
  'Applications Open',
  'Applications Paused',
  'Deadline Passed',
  'Closed',
  'Archived',
];

export const OPPORTUNITY_STATUS_STYLES = {
  Draft: 'bg-zinc-900 text-zinc-300 border-zinc-700',
  Published: 'bg-sky-500/15 text-sky-300 border-sky-500/35',
  'Applications Open': 'bg-[#D6B46A] text-black border-[#E4C680] font-bold',
  'Applications Paused': 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  'Deadline Passed': 'bg-orange-500/15 text-orange-300 border-orange-500/35',
  Closed: 'bg-red-500/10 text-red-300 border-red-500/35',
  Archived: 'bg-zinc-900/80 text-zinc-500 border-zinc-800',
};

export const APPLICATION_STATUS_OPTIONS = [
  'Applied',
  'Under Review',
  'Shortlisted',
  'Interview Scheduled',
  'Selected',
  'Rejected',
  'Withdrawn',
];

export const APPLICATION_STATUS_STYLES = {
  Applied: 'bg-zinc-900 text-zinc-200 border-zinc-700',
  'Under Review': 'bg-sky-500/15 text-sky-300 border-sky-500/35',
  Shortlisted: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/35',
  'Interview Scheduled': 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  Selected: 'bg-[#D6B46A] text-black border-[#E4C680] font-bold',
  Rejected: 'bg-red-500/15 text-red-300 border-red-500/35',
  Withdrawn: 'bg-zinc-900 text-zinc-500 border-zinc-800',
};

export const ELIGIBILITY_BADGE_STYLES = {
  Eligible: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
  'Needs Verification': 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  Ineligible: 'bg-red-500/15 text-red-300 border-red-500/35',
};

function ModalBackdrop({ open, onClose, title, subtitle, icon: Icon, maxWidth = 'max-w-3xl', children }) {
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
            className="fixed inset-0 bg-black/75 backdrop-blur-xs"
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: 12 }}
            transition={{ duration: 0.2 }}
            className={`relative z-10 w-full ${maxWidth} bg-[#141414] text-white border border-[#2A2A2A] rounded-2xl shadow-2xl overflow-hidden my-auto`}
          >
            <div className="px-5 py-4 border-b border-[#242424] flex items-center justify-between gap-3 bg-[#111111]">
              <div className="flex items-center gap-2.5 min-w-0">
                {Icon && (
                  <div className="w-8 h-8 rounded-xl bg-[#D6B46A]/15 border border-[#D6B46A]/35 flex items-center justify-center shrink-0">
                    <Icon className="w-4 h-4 text-[#D6B46A]" />
                  </div>
                )}
                <div className="min-w-0">
                  <h2 className="text-sm sm:text-base font-bold text-white truncate">{title}</h2>
                  {subtitle && <p className="text-[11px] text-[#A0A0A0] truncate">{subtitle}</p>}
                </div>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close modal"
                className="p-1.5 rounded-lg text-[#A0A0A0] hover:text-white hover:bg-[#222222] transition cursor-pointer"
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

const INPUT_CLS =
  'w-full bg-[#0D0D0D] border border-[#2B2B2B] focus:border-[#D6B46A] rounded-xl px-3.5 py-2.5 text-xs text-white placeholder-[#666666] outline-none transition';

export function OpportunityFormModal({
  open,
  onClose,
  opportunity,
  defaultType = 'job',
  companies = [],
  onSaved,
}) {
  const isEdit = Boolean(opportunity);
  const [oppType, setOppType] = useState(defaultType);
  const [form, setForm] = useState({
    title: '',
    company_id: '',
    description: '',
    job_category: '',
    tech_skills_text: '',
    soft_skills_text: '',
    required_qualifications: '',
    departments_text: '',
    min_cgpa: '',
    max_backlogs: '',
    graduation_year: '',
    location: '',
    work_mode: 'On-site',
    employment_type: 'Full-Time',
    salary: '',
    application_deadline: '',
    vacancies: '1',
    selection_process: '',
    additional_requirements: '',
    duration_preset: '6 months',
    custom_duration: '',
    stipend: '',
    start_date: '',
    ppo_possible: false,
    opportunity_status: 'Draft',
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    setError('');
    if (opportunity) {
      const t = opportunity.opportunity_type === 'internship' ? 'internship' : 'job';
      setOppType(t);
      const dur = opportunity.duration || '3 months';
      const isPreset = ['1 month', '3 months', '6 months'].includes(dur);
      setForm({
        title: opportunity.title || '',
        company_id: opportunity.company_id || companies[0]?.id || '',
        description: opportunity.description || '',
        job_category: opportunity.job_category || '',
        tech_skills_text: (opportunity.skills_required || []).join(', '),
        soft_skills_text: (opportunity.soft_skills_required || []).join(', '),
        required_qualifications: opportunity.required_qualifications || '',
        departments_text: (opportunity.eligible_departments || []).join(', '),
        min_cgpa:
          opportunity.min_cgpa !== null && opportunity.min_cgpa !== undefined
            ? String(opportunity.min_cgpa)
            : '',
        max_backlogs:
          opportunity.max_backlogs !== null && opportunity.max_backlogs !== undefined
            ? String(opportunity.max_backlogs)
            : '',
        graduation_year: opportunity.graduation_year || '',
        location: opportunity.location || '',
        work_mode: opportunity.work_mode || 'On-site',
        employment_type: opportunity.employment_type || (t === 'internship' ? 'Internship' : 'Full-Time'),
        salary: opportunity.salary || '',
        application_deadline: opportunity.application_deadline || '',
        vacancies: String(opportunity.vacancies || 1),
        selection_process: opportunity.selection_process || '',
        additional_requirements: opportunity.additional_requirements || '',
        duration_preset: isPreset ? dur : 'Custom',
        custom_duration: isPreset ? '' : dur,
        stipend: opportunity.stipend || opportunity.salary || '',
        start_date: opportunity.start_date || '',
        ppo_possible: Boolean(opportunity.ppo_possible),
        opportunity_status: opportunity.opportunity_status || 'Draft',
      });
    } else {
      const t = defaultType === 'internship' ? 'internship' : 'job';
      setOppType(t);
      const firstCo = companies[0];
      setForm({
        title: '',
        company_id: firstCo?.id || '',
        description: '',
        job_category: '',
        tech_skills_text: '',
        soft_skills_text: '',
        required_qualifications: '',
        departments_text: '',
        min_cgpa: '',
        max_backlogs: '',
        graduation_year: '',
        location: firstCo?.location || '',
        work_mode: 'On-site',
        employment_type: t === 'internship' ? 'Internship' : 'Full-Time',
        salary: '',
        application_deadline: '',
        vacancies: '1',
        selection_process: '',
        additional_requirements: '',
        duration_preset: '6 months',
        custom_duration: '',
        stipend: '',
        start_date: '',
        ppo_possible: false,
        opportunity_status: 'Draft',
      });
    }
  }, [open, opportunity, defaultType, companies]);

  const handleCompanySelect = (cid) => {
    const match = companies.find((c) => c.id === cid);
    setForm((prev) => ({
      ...prev,
      company_id: cid,
      location: prev.location || match?.location || '',
    }));
  };

  const handleSubmit = async (e, overrideStatus = null) => {
    e.preventDefault();
    if (!form.company_id) {
      setError('Please select a registered company from Company Management.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const splitList = (txt) =>
        txt
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean);

      const finalDuration =
        oppType === 'internship'
          ? form.duration_preset === 'Custom'
            ? form.custom_duration.trim()
            : form.duration_preset
          : '';

      const payload = {
        opportunity_type: oppType,
        title: form.title.trim(),
        company_id: form.company_id,
        description: form.description.trim(),
        job_category: oppType === 'job' ? form.job_category.trim() : 'Internship',
        skills_required: splitList(form.tech_skills_text),
        soft_skills_required: splitList(form.soft_skills_text),
        required_qualifications: form.required_qualifications.trim(),
        eligible_departments: splitList(form.departments_text),
        min_cgpa: form.min_cgpa.trim() !== '' ? Number(form.min_cgpa) : null,
        max_backlogs: form.max_backlogs.trim() !== '' ? Number(form.max_backlogs) : null,
        graduation_year: form.graduation_year.trim(),
        location: form.location.trim(),
        work_mode: form.work_mode,
        employment_type: oppType === 'internship' ? 'Internship' : form.employment_type,
        salary: oppType === 'internship' ? form.stipend.trim() : form.salary.trim(),
        stipend: oppType === 'internship' ? form.stipend.trim() : '',
        duration: finalDuration,
        start_date: oppType === 'internship' ? form.start_date.trim() : '',
        ppo_possible: oppType === 'internship' ? Boolean(form.ppo_possible) : false,
        application_deadline: form.application_deadline.trim(),
        vacancies: Math.max(1, parseInt(form.vacancies, 10) || 1),
        selection_process: form.selection_process.trim(),
        additional_requirements: form.additional_requirements.trim(),
        opportunity_status: overrideStatus || form.opportunity_status,
      };

      if (isEdit) {
        const updated = await placementApi.updateOpportunity(opportunity.id, payload);
        onSaved(updated, 'Opportunity updated cleanly.');
      } else {
        const created = await placementApi.createOpportunity(payload);
        onSaved(
          created,
          created.is_active
            ? `Published ${created.title} and notified eligible students.`
            : `Saved ${created.title} as ${created.opportunity_status}.`
        );
      }
      onClose();
    } catch (err) {
      setError(err.message || 'Unable to save opportunity.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <ModalBackdrop
      open={open}
      onClose={onClose}
      title={
        isEdit
          ? `Edit ${oppType === 'internship' ? 'Internship' : 'Job'} — ${opportunity?.title}`
          : oppType === 'internship'
          ? 'Create Campus Internship Opportunity'
          : 'Create Campus Job Opportunity'
      }
      subtitle="Connected to registered Companies, Student Eligibility, Applications & AI Matching."
      icon={isEdit ? Edit3 : oppType === 'internship' ? GraduationCap : Briefcase}
    >
      <form onSubmit={(e) => handleSubmit(e, null)} className="space-y-4">
        {!isEdit && (
          <div className="grid grid-cols-2 gap-2 p-1 rounded-xl bg-[#0D0D0D] border border-[#262626] text-xs">
            <button
              type="button"
              onClick={() => setOppType('job')}
              className={`py-2 rounded-lg font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer transition ${
                oppType === 'job' ? 'bg-[#D6B46A] text-black' : 'text-[#A0A0A0] hover:text-white'
              }`}
            >
              <Briefcase className="w-3.5 h-3.5" /> Job Opportunity
            </button>
            <button
              type="button"
              onClick={() => setOppType('internship')}
              className={`py-2 rounded-lg font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer transition ${
                oppType === 'internship'
                  ? 'bg-[#D6B46A] text-black'
                  : 'text-[#A0A0A0] hover:text-white'
              }`}
            >
              <GraduationCap className="w-3.5 h-3.5" /> Internship Opportunity
            </button>
          </div>
        )}

        {companies.length === 0 && (
          <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/35 text-xs text-amber-200">
            No active companies found in Company Management. Register a company at{' '}
            <span className="font-mono font-bold">/placement/companies</span> first to create opportunities.
          </div>
        )}

        {error && (
          <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/40 text-xs text-red-300 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 text-xs">
          <div>
            <label className="block text-[#A0A0A0] mb-1 font-medium">
              {oppType === 'internship' ? 'Internship Title *' : 'Job Title *'}
            </label>
            <input
              type="text"
              required
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder={
                oppType === 'internship'
                  ? 'e.g., AI / Python Summer Intern'
                  : 'e.g., Junior Software Engineer'
              }
              className={INPUT_CLS}
            />
          </div>

          <div>
            <label className="block text-[#A0A0A0] mb-1 font-medium">Company *</label>
            <select
              required
              value={form.company_id}
              onChange={(e) => handleCompanySelect(e.target.value)}
              className={INPUT_CLS}
            >
              <option value="">Select Registered Company...</option>
              {companies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} {c.location ? `(${c.location})` : ''}
                </option>
              ))}
            </select>
          </div>

          <div className="sm:col-span-2">
            <label className="block text-[#A0A0A0] mb-1 font-medium">
              {oppType === 'internship' ? 'Internship Description' : 'Job Description'}
            </label>
            <textarea
              rows={3}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="Role responsibilities, tech stack, learning outcomes, and expectations..."
              className={INPUT_CLS}
            />
          </div>

          {oppType === 'job' ? (
            <>
              <div>
                <label className="block text-[#A0A0A0] mb-1 font-medium">Job Category</label>
                <input
                  type="text"
                  value={form.job_category}
                  onChange={(e) => setForm({ ...form, job_category: e.target.value })}
                  placeholder="Software Engineering, Data Analytics..."
                  className={INPUT_CLS}
                />
              </div>
              <div>
                <label className="block text-[#A0A0A0] mb-1 font-medium">Employment Type</label>
                <select
                  value={form.employment_type}
                  onChange={(e) => setForm({ ...form, employment_type: e.target.value })}
                  className={INPUT_CLS}
                >
                  <option value="Full-Time">Full-Time</option>
                  <option value="Part-Time">Part-Time</option>
                  <option value="Contract">Contract</option>
                </select>
              </div>
              <div>
                <label className="block text-[#A0A0A0] mb-1 font-medium">Salary Package (LPA)</label>
                <input
                  type="text"
                  value={form.salary}
                  onChange={(e) => setForm({ ...form, salary: e.target.value })}
                  placeholder="e.g., 5.5 LPA"
                  className={INPUT_CLS}
                />
              </div>
              <div>
                <label className="block text-[#A0A0A0] mb-1 font-medium">Required Qualifications</label>
                <input
                  type="text"
                  value={form.required_qualifications}
                  onChange={(e) => setForm({ ...form, required_qualifications: e.target.value })}
                  placeholder="BCA / B.Sc CS / MCA"
                  className={INPUT_CLS}
                />
              </div>
            </>
          ) : (
            <>
              <div>
                <label className="block text-[#A0A0A0] mb-1 font-medium">Duration</label>
                <select
                  value={form.duration_preset}
                  onChange={(e) => setForm({ ...form, duration_preset: e.target.value })}
                  className={INPUT_CLS}
                >
                  <option value="1 month">1 month</option>
                  <option value="3 months">3 months</option>
                  <option value="6 months">6 months</option>
                  <option value="Custom">Custom</option>
                </select>
              </div>
              {form.duration_preset === 'Custom' ? (
                <div>
                  <label className="block text-[#A0A0A0] mb-1 font-medium">Custom Duration</label>
                  <input
                    type="text"
                    value={form.custom_duration}
                    onChange={(e) => setForm({ ...form, custom_duration: e.target.value })}
                    placeholder="e.g., 4 months or 12 weeks"
                    className={INPUT_CLS}
                  />
                </div>
              ) : (
                <div>
                  <label className="block text-[#A0A0A0] mb-1 font-medium">Start Date</label>
                  <input
                    type="date"
                    value={form.start_date}
                    onChange={(e) => setForm({ ...form, start_date: e.target.value })}
                    className={INPUT_CLS}
                  />
                </div>
              )}
              <div>
                <label className="block text-[#A0A0A0] mb-1 font-medium">Stipend</label>
                <input
                  type="text"
                  value={form.stipend}
                  onChange={(e) => setForm({ ...form, stipend: e.target.value })}
                  placeholder="e.g., ₹15,000 / month or Unpaid"
                  className={INPUT_CLS}
                />
              </div>
              <label className="flex items-center gap-2.5 bg-[#0D0D0D] border border-[#2B2B2B] rounded-xl px-3.5 py-2.5 cursor-pointer self-end">
                <input
                  type="checkbox"
                  checked={form.ppo_possible}
                  onChange={(e) => setForm({ ...form, ppo_possible: e.target.checked })}
                  className="accent-[#D6B46A] w-4 h-4"
                />
                <span className="text-xs font-medium text-white">
                  Pre-Placement Offer (PPO) Possible
                </span>
              </label>
            </>
          )}

          <div>
            <label className="block text-[#A0A0A0] mb-1 font-medium">
              Required Technical Skills (comma-sep)
            </label>
            <input
              type="text"
              value={form.tech_skills_text}
              onChange={(e) => setForm({ ...form, tech_skills_text: e.target.value })}
              placeholder="Python, FastAPI, React, SQL"
              className={INPUT_CLS}
            />
          </div>
          <div>
            <label className="block text-[#A0A0A0] mb-1 font-medium">
              Required Soft Skills (comma-sep)
            </label>
            <input
              type="text"
              value={form.soft_skills_text}
              onChange={(e) => setForm({ ...form, soft_skills_text: e.target.value })}
              placeholder="Communication, Teamwork, Problem Solving"
              className={INPUT_CLS}
            />
          </div>

          <div>
            <label className="block text-[#A0A0A0] mb-1 font-medium">
              Eligible Departments (comma-sep, blank = All)
            </label>
            <input
              type="text"
              value={form.departments_text}
              onChange={(e) => setForm({ ...form, departments_text: e.target.value })}
              placeholder="BCA, B.Sc, CS, MCA"
              className={INPUT_CLS}
            />
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block text-[#A0A0A0] mb-1 font-medium">Min CGPA</label>
              <input
                type="number"
                step="0.1"
                min="0"
                max="10"
                value={form.min_cgpa}
                onChange={(e) => setForm({ ...form, min_cgpa: e.target.value })}
                placeholder="7.0"
                className={INPUT_CLS}
              />
            </div>
            <div>
              <label className="block text-[#A0A0A0] mb-1 font-medium">Max Backlogs</label>
              <input
                type="number"
                min="0"
                max="50"
                value={form.max_backlogs}
                onChange={(e) => setForm({ ...form, max_backlogs: e.target.value })}
                placeholder="0"
                className={INPUT_CLS}
              />
            </div>
            <div>
              <label className="block text-[#A0A0A0] mb-1 font-medium">Batch Year</label>
              <input
                type="text"
                value={form.graduation_year}
                onChange={(e) => setForm({ ...form, graduation_year: e.target.value })}
                placeholder="2026"
                className={INPUT_CLS}
              />
            </div>
          </div>

          <div>
            <label className="block text-[#A0A0A0] mb-1 font-medium">Location</label>
            <input
              type="text"
              value={form.location}
              onChange={(e) => setForm({ ...form, location: e.target.value })}
              placeholder="Bengaluru / Mangaluru"
              className={INPUT_CLS}
            />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-[#A0A0A0] mb-1 font-medium">Work Mode</label>
              <select
                value={form.work_mode}
                onChange={(e) => setForm({ ...form, work_mode: e.target.value })}
                className={INPUT_CLS}
              >
                <option value="On-site">On-site</option>
                <option value="Hybrid">Hybrid</option>
                <option value="Remote">Remote</option>
              </select>
            </div>
            <div>
              <label className="block text-[#A0A0A0] mb-1 font-medium">
                {oppType === 'internship' ? 'Positions' : 'Vacancies'}
              </label>
              <input
                type="number"
                min="1"
                value={form.vacancies}
                onChange={(e) => setForm({ ...form, vacancies: e.target.value })}
                className={INPUT_CLS}
              />
            </div>
          </div>

          <div>
            <label className="block text-[#A0A0A0] mb-1 font-medium">Application Deadline</label>
            <input
              type="date"
              value={form.application_deadline}
              onChange={(e) => setForm({ ...form, application_deadline: e.target.value })}
              className={INPUT_CLS}
            />
          </div>
          <div>
            <label className="block text-[#A0A0A0] mb-1 font-medium">Status</label>
            <select
              value={form.opportunity_status}
              onChange={(e) => setForm({ ...form, opportunity_status: e.target.value })}
              className={INPUT_CLS}
            >
              <option value="Draft">Draft</option>
              <option value="Published">Published</option>
              <option value="Applications Open">Applications Open</option>
              <option value="Applications Paused">Applications Paused</option>
              <option value="Closed">Closed</option>
              <option value="Archived">Archived</option>
            </select>
          </div>

          {oppType === 'job' && (
            <div className="sm:col-span-2">
              <label className="block text-[#A0A0A0] mb-1 font-medium">Selection Process</label>
              <input
                type="text"
                value={form.selection_process}
                onChange={(e) => setForm({ ...form, selection_process: e.target.value })}
                placeholder="Aptitude Test -> Technical Round -> HR Interview"
                className={INPUT_CLS}
              />
            </div>
          )}

          <div className="sm:col-span-2">
            <label className="block text-[#A0A0A0] mb-1 font-medium">Additional Requirements</label>
            <textarea
              rows={2}
              value={form.additional_requirements}
              onChange={(e) => setForm({ ...form, additional_requirements: e.target.value })}
              placeholder="Bond info, relocation flexibility, laptop requirements..."
              className={INPUT_CLS}
            />
          </div>
        </div>

        <div className="pt-3 flex flex-wrap justify-end gap-2.5 border-t border-[#242424]">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl bg-[#1D1D1D] hover:bg-[#262626] text-xs font-semibold text-[#D4D4D4] cursor-pointer"
          >
            Cancel
          </button>
          {!isEdit && (
            <button
              type="button"
              disabled={saving || companies.length === 0}
              onClick={(e) => handleSubmit(e, 'Draft')}
              className="px-4 py-2 rounded-xl bg-[#1E1E1E] hover:bg-[#292929] border border-[#D6B46A]/40 text-xs font-semibold text-[#E4C680] disabled:opacity-50 cursor-pointer"
            >
              Save as Draft
            </button>
          )}
          <button
            type="submit"
            disabled={saving || companies.length === 0}
            className="px-5 py-2 rounded-xl bg-[#D6B46A] hover:bg-[#E4C680] text-black text-xs font-bold inline-flex items-center gap-2 disabled:opacity-50 cursor-pointer"
          >
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>{isEdit ? 'Save Opportunity' : 'Save & Publish'}</span>
          </button>
        </div>
      </form>
    </ModalBackdrop>
  );
}

export function ApplicationDecisionModal({ open, onClose, oppId, application, onUpdated }) {
  const [statusVal, setStatusVal] = useState('Under Review');
  const [reason, setReason] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (open && application) {
      setStatusVal(application.application_status || 'Applied');
      setReason(application.rejection_reason || application.notes || '');
      setError('');
    }
  }, [open, application]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!application) return;
    if (statusVal === 'Rejected' && !reason.trim()) {
      setError('Please record a clear reason when rejecting a student application.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const updated = await placementApi.updateOpportunityApplication(oppId, application.id, {
        status: statusVal,
        reason: reason.trim(),
      });
      onUpdated(updated);
      onClose();
    } catch (err) {
      setError(err.message || 'Unable to update application status.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <ModalBackdrop
      open={open}
      onClose={onClose}
      title={`Review Application — ${application?.full_name || 'Student'}`}
      subtitle={`${application?.usn || application?.email || ''} • Eligibility: ${application?.eligibility_status || ''}`}
      icon={UserCheck}
      maxWidth="max-w-md"
    >
      <form onSubmit={handleSubmit} className="space-y-4 text-xs">
        {error && (
          <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/40 text-red-300 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
        <div>
          <label className="block text-[#A0A0A0] mb-1 font-medium">Application Status</label>
          <select
            value={statusVal}
            onChange={(e) => setStatusVal(e.target.value)}
            className={INPUT_CLS}
          >
            {APPLICATION_STATUS_OPTIONS.map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-[#A0A0A0] mb-1 font-medium">
            {statusVal === 'Rejected' ? 'Rejection Reason (Required) *' : 'Review Note / Feedback'}
          </label>
          <textarea
            rows={3}
            required={statusVal === 'Rejected'}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder={
              statusVal === 'Rejected'
                ? 'e.g., CGPA below company threshold or technical round feedback...'
                : 'Shortlisted for technical interview on Friday...'
            }
            className={INPUT_CLS}
          />
        </div>
        <div className="pt-2 flex justify-end gap-2.5 border-t border-[#242424]">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl bg-[#1D1D1D] hover:bg-[#262626] font-semibold text-[#D4D4D4] cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="px-5 py-2 rounded-xl bg-[#D6B46A] hover:bg-[#E4C680] text-black font-bold inline-flex items-center gap-2 disabled:opacity-50 cursor-pointer"
          >
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>Update & Notify Student</span>
          </button>
        </div>
      </form>
    </ModalBackdrop>
  );
}
