import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Building2,
  CalendarRange,
  Check,
  CheckCircle2,
  FileText,
  GraduationCap,
  Loader2,
  Plus,
  Send,
  Trash2,
  X,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';

const STEPS = [
  { id: 1, title: 'Company Info', icon: Building2 },
  { id: 2, title: 'Drive Details', icon: FileText },
  { id: 3, title: 'Eligibility', icon: GraduationCap },
  { id: 4, title: 'Schedule', icon: CalendarRange },
  { id: 5, title: 'Review & Publish', icon: CheckCircle2 },
];

const INPUT_CLS =
  'w-full bg-white border border-slate-300 focus:border-orange-500 focus:ring-2 focus:ring-orange-500/15 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 outline-none transition';

function splitCsv(text) {
  return String(text || '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
}

export default function DriveWizardModal({ open, onClose, drive = null, companies = [], onSaved }) {
  const isEdit = Boolean(drive);
  const [step, setStep] = useState(1);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const [form, setForm] = useState({
    company_id: '',
    company_name: '',
    company_logo: '',
    company_website: '',
    hr_name: '',
    hr_email: '',
    hr_phone: '',

    drive_title: '',
    job_role: '',
    job_description: '',
    job_type: 'Full-Time',
    employment_type: 'Full-Time',
    work_location: '',
    work_mode: 'On-site',
    salary_package: '',
    min_salary: '',
    max_salary: '',
    vacancies: '1',
    bond_details: '',

    eligible_departments_text: '',
    eligible_courses_text: '',
    min_cgpa: '',
    min_10th_percentage: '',
    min_12th_percentage: '',
    max_backlogs: '',
    backlog_policy: '',
    graduation_year: '',
    tech_skills_text: '',
    soft_skills_text: '',
    additional_eligibility_requirements: '',

    registration_start_date: '',
    registration_deadline: '',
    pre_placement_talk_date: '',
    aptitude_test_date: '',
    technical_interview_date: '',
    hr_interview_date: '',
    final_result_date: '',
    drive_venue_or_link: '',
    custom_dates: [],
  });

  useEffect(() => {
    if (!open) return;
    setStep(1);
    setError('');
    if (drive) {
      setForm({
        company_id: drive.company_id || '',
        company_name: drive.company_name || '',
        company_logo: drive.company_logo || '',
        company_website: drive.company_website || '',
        hr_name: drive.hr_name || '',
        hr_email: drive.hr_email || '',
        hr_phone: drive.hr_phone || '',
        drive_title: drive.drive_title || '',
        job_role: drive.job_role || '',
        job_description: drive.job_description || '',
        job_type: drive.job_type || 'Full-Time',
        employment_type: drive.employment_type || 'Full-Time',
        work_location: drive.work_location || '',
        work_mode: drive.work_mode || 'On-site',
        salary_package: drive.salary_package || '',
        min_salary: drive.min_salary ?? '',
        max_salary: drive.max_salary ?? '',
        vacancies: String(drive.vacancies ?? 1),
        bond_details: drive.bond_details || '',
        eligible_departments_text: (drive.eligible_departments || []).join(', '),
        eligible_courses_text: (drive.eligible_courses || []).join(', '),
        min_cgpa: drive.min_cgpa ?? '',
        min_10th_percentage: drive.min_10th_percentage ?? '',
        min_12th_percentage: drive.min_12th_percentage ?? '',
        max_backlogs: drive.max_backlogs ?? '',
        backlog_policy: drive.backlog_policy || '',
        graduation_year: drive.graduation_year || '',
        tech_skills_text: (drive.required_technical_skills || []).join(', '),
        soft_skills_text: (drive.required_soft_skills || []).join(', '),
        additional_eligibility_requirements: drive.additional_eligibility_requirements || '',
        registration_start_date: drive.registration_start_date || '',
        registration_deadline: drive.registration_deadline || '',
        pre_placement_talk_date: drive.pre_placement_talk_date || '',
        aptitude_test_date: drive.aptitude_test_date || '',
        technical_interview_date: drive.technical_interview_date || '',
        hr_interview_date: drive.hr_interview_date || '',
        final_result_date: drive.final_result_date || '',
        drive_venue_or_link: drive.drive_venue_or_link || '',
        custom_dates: Array.isArray(drive.custom_dates) ? drive.custom_dates : [],
      });
    } else {
      const firstComp = companies[0];
      setForm({
        company_id: firstComp?.id || '',
        company_name: firstComp?.name || '',
        company_logo: firstComp?.logo_url || '',
        company_website: firstComp?.website || '',
        hr_name: firstComp?.hr_name || '',
        hr_email: firstComp?.hr_email || '',
        hr_phone: firstComp?.hr_phone || '',
        drive_title: '',
        job_role: '',
        job_description: '',
        job_type: 'Full-Time',
        employment_type: 'Full-Time',
        work_location: firstComp?.location || '',
        work_mode: 'On-site',
        salary_package: '',
        min_salary: '',
        max_salary: '',
        vacancies: '1',
        bond_details: '',
        eligible_departments_text: '',
        eligible_courses_text: '',
        min_cgpa: '',
        min_10th_percentage: '',
        min_12th_percentage: '',
        max_backlogs: '',
        backlog_policy: '',
        graduation_year: '',
        tech_skills_text: '',
        soft_skills_text: '',
        additional_eligibility_requirements: '',
        registration_start_date: '',
        registration_deadline: '',
        pre_placement_talk_date: '',
        aptitude_test_date: '',
        technical_interview_date: '',
        hr_interview_date: '',
        final_result_date: '',
        drive_venue_or_link: '',
        custom_dates: [],
      });
    }
  }, [open, drive, companies]);

  const handleSelectCompany = (cid) => {
    const comp = companies.find((c) => c.id === cid);
    if (!comp) {
      setForm((p) => ({ ...p, company_id: '' }));
      return;
    }
    setForm((p) => ({
      ...p,
      company_id: comp.id,
      company_name: comp.name || '',
      company_logo: comp.logo_url || '',
      company_website: comp.website || '',
      hr_name: comp.hr_name || '',
      hr_email: comp.hr_email || '',
      hr_phone: comp.hr_phone || '',
      work_location: p.work_location || comp.location || '',
    }));
  };

  const addCustomDate = () => {
    setForm((p) => ({
      ...p,
      custom_dates: [...p.custom_dates, { id: `cd_${Date.now()}`, label: '', date: '', time: '', notes: '' }],
    }));
  };

  const updateCustomDate = (idx, field, value) => {
    setForm((p) => ({
      ...p,
      custom_dates: p.custom_dates.map((cd, i) => (i === idx ? { ...cd, [field]: value } : cd)),
    }));
  };

  const removeCustomDate = (idx) => {
    setForm((p) => ({
      ...p,
      custom_dates: p.custom_dates.filter((_, i) => i !== idx),
    }));
  };

  const validateStep = (currStep) => {
    setError('');
    if (currStep === 1 && !form.company_name.trim()) {
      setError('Please select a company or enter the Company Name.');
      return false;
    }
    if (currStep === 2 && (!form.drive_title.trim() || !form.job_role.trim())) {
      setError('Please provide both Drive Title and Job Role.');
      return false;
    }
    return true;
  };

  const handleNext = () => {
    if (!validateStep(step)) return;
    setStep((s) => Math.min(5, s + 1));
  };

  const handleSubmit = async (publishNow) => {
    if (!validateStep(1) || !validateStep(2)) return;
    setSaving(true);
    setError('');
    try {
      const payload = {
        company_id: form.company_id || null,
        company_name: form.company_name.trim(),
        company_logo: form.company_logo.trim(),
        company_website: form.company_website.trim(),
        hr_name: form.hr_name.trim(),
        hr_email: form.hr_email.trim(),
        hr_phone: form.hr_phone.trim(),

        drive_title: form.drive_title.trim(),
        job_role: form.job_role.trim(),
        job_description: form.job_description.trim(),
        job_type: form.job_type,
        employment_type: form.employment_type,
        work_location: form.work_location.trim(),
        work_mode: form.work_mode,
        salary_package: form.salary_package.trim(),
        min_salary: form.min_salary !== '' ? Number(form.min_salary) : null,
        max_salary: form.max_salary !== '' ? Number(form.max_salary) : null,
        vacancies: Math.max(1, Number(form.vacancies) || 1),
        bond_details: form.bond_details.trim(),

        eligible_departments: splitCsv(form.eligible_departments_text),
        eligible_courses: splitCsv(form.eligible_courses_text),
        min_cgpa: form.min_cgpa !== '' ? Number(form.min_cgpa) : null,
        min_10th_percentage: form.min_10th_percentage !== '' ? Number(form.min_10th_percentage) : null,
        min_12th_percentage: form.min_12th_percentage !== '' ? Number(form.min_12th_percentage) : null,
        max_backlogs: form.max_backlogs !== '' ? Number(form.max_backlogs) : null,
        backlog_policy: form.backlog_policy.trim(),
        graduation_year: form.graduation_year.trim(),
        required_technical_skills: splitCsv(form.tech_skills_text),
        required_soft_skills: splitCsv(form.soft_skills_text),
        additional_eligibility_requirements: form.additional_eligibility_requirements.trim(),

        registration_start_date: form.registration_start_date,
        registration_deadline: form.registration_deadline,
        pre_placement_talk_date: form.pre_placement_talk_date,
        aptitude_test_date: form.aptitude_test_date,
        technical_interview_date: form.technical_interview_date,
        hr_interview_date: form.hr_interview_date,
        final_result_date: form.final_result_date,
        drive_venue_or_link: form.drive_venue_or_link.trim(),
        custom_dates: form.custom_dates.filter((cd) => cd.label?.trim() || cd.date?.trim()),
      };

      const saved = isEdit
        ? await placementApi.updateDrive(drive.id, payload)
        : await placementApi.createDrive({ ...payload, publish_now: publishNow });
      onSaved(saved);
      onClose();
    } catch (err) {
      setError(err.message || 'Unable to save placement drive.');
    } finally {
      setSaving(false);
    }
  };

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
            transition={{ duration: 0.18 }}
            className="relative z-10 w-full max-w-4xl bg-white text-slate-900 border border-slate-200 rounded-2xl shadow-2xl overflow-hidden my-auto"
          >
            {/* Header */}
            <div className="px-5 py-4 border-b border-slate-200 bg-slate-50 flex items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  {isEdit ? `Edit Placement Drive — ${drive?.drive_title}` : 'Create New Placement Drive'}
                </h2>
                <p className="text-xs text-slate-500">Step {step} of 5 • {STEPS[step - 1].title}</p>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close drive wizard"
                className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-500 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Stepper Strip */}
            <div className="px-5 py-3 border-b border-slate-200 bg-white grid grid-cols-5 gap-2">
              {STEPS.map((st) => {
                const Icon = st.icon;
                const active = step === st.id;
                const done = step > st.id;
                return (
                  <button
                    key={st.id}
                    type="button"
                    onClick={() => setStep(st.id)}
                    className={`flex items-center justify-center sm:justify-start gap-2 px-2.5 py-2 rounded-xl text-xs font-semibold border transition cursor-pointer ${
                      active
                        ? 'bg-orange-600 text-white border-orange-600'
                        : done
                        ? 'bg-orange-50 text-orange-700 border-orange-200'
                        : 'bg-slate-50 text-slate-500 border-slate-200'
                    }`}
                  >
                    {done ? <Check className="w-3.5 h-3.5 shrink-0" /> : <Icon className="w-3.5 h-3.5 shrink-0" />}
                    <span className="hidden sm:inline truncate">{st.title}</span>
                  </button>
                );
              })}
            </div>

            {/* Body */}
            <div className="p-5 max-h-[68vh] overflow-y-auto space-y-4">
              {error && (
                <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              {step === 1 && (
                <div className="space-y-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Select Registered Company (Auto-fills details)
                    </label>
                    <select
                      value={form.company_id}
                      onChange={(e) => handleSelectCompany(e.target.value)}
                      className={INPUT_CLS}
                    >
                      <option value="">-- Enter / Custom Company --</option>
                      {companies.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name} {c.location ? `(${c.location})` : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Company Name *</label>
                      <input
                        type="text"
                        value={form.company_name}
                        onChange={(e) => setForm((p) => ({ ...p, company_name: e.target.value }))}
                        placeholder="e.g., Infosys, TCS, Wipro"
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Company Website</label>
                      <input
                        type="text"
                        value={form.company_website}
                        onChange={(e) => setForm((p) => ({ ...p, company_website: e.target.value }))}
                        placeholder="https://company.com"
                        className={INPUT_CLS}
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">HR / Recruiter Name</label>
                      <input
                        type="text"
                        value={form.hr_name}
                        onChange={(e) => setForm((p) => ({ ...p, hr_name: e.target.value }))}
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">HR Contact Email</label>
                      <input
                        type="email"
                        value={form.hr_email}
                        onChange={(e) => setForm((p) => ({ ...p, hr_email: e.target.value }))}
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">HR Contact Number</label>
                      <input
                        type="text"
                        value={form.hr_phone}
                        onChange={(e) => setForm((p) => ({ ...p, hr_phone: e.target.value }))}
                        className={INPUT_CLS}
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Company Logo URL (Optional)</label>
                    <input
                      type="text"
                      value={form.company_logo}
                      onChange={(e) => setForm((p) => ({ ...p, company_logo: e.target.value }))}
                      placeholder="Auto-filled if company has a logo"
                      className={INPUT_CLS}
                    />
                  </div>
                </div>
              )}

              {step === 2 && (
                <div className="space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Drive Title *</label>
                      <input
                        type="text"
                        value={form.drive_title}
                        onChange={(e) => setForm((p) => ({ ...p, drive_title: e.target.value }))}
                        placeholder="e.g., Infosys Campus Recruitment 2026"
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Job Role / Designation *</label>
                      <input
                        type="text"
                        value={form.job_role}
                        onChange={(e) => setForm((p) => ({ ...p, job_role: e.target.value }))}
                        placeholder="e.g., Systems Engineer"
                        className={INPUT_CLS}
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Job Description</label>
                    <textarea
                      rows={3}
                      value={form.job_description}
                      onChange={(e) => setForm((p) => ({ ...p, job_description: e.target.value }))}
                      placeholder="Responsibilities, training period, tech stack, and role expectations..."
                      className={INPUT_CLS}
                    />
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Job Type</label>
                      <select
                        value={form.job_type}
                        onChange={(e) => setForm((p) => ({ ...p, job_type: e.target.value }))}
                        className={INPUT_CLS}
                      >
                        <option value="Full-Time">Full-Time</option>
                        <option value="Internship">Internship</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Employment Type</label>
                      <select
                        value={form.employment_type}
                        onChange={(e) => setForm((p) => ({ ...p, employment_type: e.target.value }))}
                        className={INPUT_CLS}
                      >
                        <option value="Full-Time">Full-Time</option>
                        <option value="Internship + PPO">Internship + PPO</option>
                        <option value="Contract">Contract</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Work Mode</label>
                      <select
                        value={form.work_mode}
                        onChange={(e) => setForm((p) => ({ ...p, work_mode: e.target.value }))}
                        className={INPUT_CLS}
                      >
                        <option value="On-site">On-site</option>
                        <option value="Hybrid">Hybrid</option>
                        <option value="Remote">Remote</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Vacancies</label>
                      <input
                        type="number"
                        min="1"
                        value={form.vacancies}
                        onChange={(e) => setForm((p) => ({ ...p, vacancies: e.target.value }))}
                        className={INPUT_CLS}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Work Location</label>
                      <input
                        type="text"
                        value={form.work_location}
                        onChange={(e) => setForm((p) => ({ ...p, work_location: e.target.value }))}
                        placeholder="Bengaluru / Mysuru"
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Salary Package (CTC)</label>
                      <input
                        type="text"
                        value={form.salary_package}
                        onChange={(e) => setForm((p) => ({ ...p, salary_package: e.target.value }))}
                        placeholder="e.g., 4.5 - 6.5 LPA"
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Min Salary (LPA)</label>
                      <input
                        type="number"
                        step="0.1"
                        value={form.min_salary}
                        onChange={(e) => setForm((p) => ({ ...p, min_salary: e.target.value }))}
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Max Salary (LPA)</label>
                      <input
                        type="number"
                        step="0.1"
                        value={form.max_salary}
                        onChange={(e) => setForm((p) => ({ ...p, max_salary: e.target.value }))}
                        className={INPUT_CLS}
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Bond / Service Agreement Details</label>
                    <input
                      type="text"
                      value={form.bond_details}
                      onChange={(e) => setForm((p) => ({ ...p, bond_details: e.target.value }))}
                      placeholder="e.g., None or 12 months service agreement"
                      className={INPUT_CLS}
                    />
                  </div>
                </div>
              )}

              {step === 3 && (
                <div className="space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Eligible Departments (comma-separated)
                      </label>
                      <input
                        type="text"
                        value={form.eligible_departments_text}
                        onChange={(e) => setForm((p) => ({ ...p, eligible_departments_text: e.target.value }))}
                        placeholder="BCA, BSc, MCA (leave blank for All)"
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Eligible Courses (comma-separated)
                      </label>
                      <input
                        type="text"
                        value={form.eligible_courses_text}
                        onChange={(e) => setForm((p) => ({ ...p, eligible_courses_text: e.target.value }))}
                        placeholder="BCA AI-ML, BSc Computer Science"
                        className={INPUT_CLS}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Min CGPA</label>
                      <input
                        type="number"
                        step="0.1"
                        min="0"
                        max="10"
                        value={form.min_cgpa}
                        onChange={(e) => setForm((p) => ({ ...p, min_cgpa: e.target.value }))}
                        placeholder="6.0"
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Min 10th %</label>
                      <input
                        type="number"
                        step="0.5"
                        min="0"
                        max="100"
                        value={form.min_10th_percentage}
                        onChange={(e) => setForm((p) => ({ ...p, min_10th_percentage: e.target.value }))}
                        placeholder="60"
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Min 12th %</label>
                      <input
                        type="number"
                        step="0.5"
                        min="0"
                        max="100"
                        value={form.min_12th_percentage}
                        onChange={(e) => setForm((p) => ({ ...p, min_12th_percentage: e.target.value }))}
                        placeholder="60"
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Max Backlogs</label>
                      <input
                        type="number"
                        min="0"
                        value={form.max_backlogs}
                        onChange={(e) => setForm((p) => ({ ...p, max_backlogs: e.target.value }))}
                        placeholder="0"
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Grad Year</label>
                      <input
                        type="text"
                        value={form.graduation_year}
                        onChange={(e) => setForm((p) => ({ ...p, graduation_year: e.target.value }))}
                        placeholder="2026"
                        className={INPUT_CLS}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Required Technical Skills (comma-separated)
                      </label>
                      <input
                        type="text"
                        value={form.tech_skills_text}
                        onChange={(e) => setForm((p) => ({ ...p, tech_skills_text: e.target.value }))}
                        placeholder="Python, SQL, React"
                        className={INPUT_CLS}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Required Soft Skills (comma-separated)
                      </label>
                      <input
                        type="text"
                        value={form.soft_skills_text}
                        onChange={(e) => setForm((p) => ({ ...p, soft_skills_text: e.target.value }))}
                        placeholder="Communication, Teamwork"
                        className={INPUT_CLS}
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Backlog Policy &amp; Additional Requirements</label>
                    <textarea
                      rows={2}
                      value={form.additional_eligibility_requirements}
                      onChange={(e) => setForm((p) => ({ ...p, additional_eligibility_requirements: e.target.value }))}
                      placeholder="No active backlogs at the time of joining; valid college ID required..."
                      className={INPUT_CLS}
                    />
                  </div>
                </div>
              )}

              {step === 4 && (
                <div className="space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
                    {[
                      ['registration_start_date', 'Registration Start Date'],
                      ['registration_deadline', 'Registration Deadline'],
                      ['pre_placement_talk_date', 'Pre-Placement Talk Date'],
                      ['aptitude_test_date', 'Aptitude Test Date'],
                      ['technical_interview_date', 'Technical Interview Date'],
                      ['hr_interview_date', 'HR Interview Date'],
                      ['final_result_date', 'Final Result Date'],
                    ].map(([fieldKey, lbl]) => (
                      <div key={fieldKey}>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">{lbl}</label>
                        <input
                          type="date"
                          value={form[fieldKey]}
                          onChange={(e) => setForm((p) => ({ ...p, [fieldKey]: e.target.value }))}
                          className={INPUT_CLS}
                        />
                      </div>
                    ))}
                    <div className="sm:col-span-2">
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Drive Venue / Meeting Link</label>
                      <input
                        type="text"
                        value={form.drive_venue_or_link}
                        onChange={(e) => setForm((p) => ({ ...p, drive_venue_or_link: e.target.value }))}
                        placeholder="College Auditorium or Microsoft Teams / Zoom URL"
                        className={INPUT_CLS}
                      />
                    </div>
                  </div>

                  {/* Custom Dates */}
                  <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-slate-800">Additional Custom Dates</span>
                      <button
                        type="button"
                        onClick={addCustomDate}
                        className="px-3 py-1 rounded-lg bg-orange-600 text-white text-xs font-semibold inline-flex items-center gap-1 cursor-pointer"
                      >
                        <Plus className="w-3.5 h-3.5" />
                        <span>Add Date</span>
                      </button>
                    </div>
                    {form.custom_dates.length === 0 ? (
                      <p className="text-xs text-slate-500">No extra recruitment dates added.</p>
                    ) : (
                      <div className="space-y-2">
                        {form.custom_dates.map((cd, idx) => (
                          <div key={cd.id || idx} className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-center">
                            <input
                              type="text"
                              value={cd.label}
                              onChange={(e) => updateCustomDate(idx, 'label', e.target.value)}
                              placeholder="Event (e.g., Group Discussion)"
                              className="sm:col-span-5 bg-white border border-slate-300 rounded-lg px-3 py-1.5 text-xs"
                            />
                            <input
                              type="date"
                              value={cd.date}
                              onChange={(e) => updateCustomDate(idx, 'date', e.target.value)}
                              className="sm:col-span-3 bg-white border border-slate-300 rounded-lg px-3 py-1.5 text-xs"
                            />
                            <input
                              type="text"
                              value={cd.time}
                              onChange={(e) => updateCustomDate(idx, 'time', e.target.value)}
                              placeholder="10:00 AM"
                              className="sm:col-span-3 bg-white border border-slate-300 rounded-lg px-3 py-1.5 text-xs"
                            />
                            <button
                              type="button"
                              onClick={() => removeCustomDate(idx)}
                              aria-label="Remove custom date"
                              className="sm:col-span-1 p-1.5 rounded-lg bg-red-50 text-red-600 cursor-pointer flex justify-center"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {step === 5 && (
                <div className="space-y-4">
                  <div className="bg-orange-50 border border-orange-200 rounded-xl p-4">
                    <div className="text-xs font-bold text-orange-800">Ready to Save or Publish</div>
                    <p className="text-xs text-orange-700 mt-0.5">
                      Publishing opens student visibility and notifies eligible students immediately. Saving as Draft lets you refine details before announcing.
                    </p>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                    <div className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 space-y-1">
                      <div className="font-bold text-slate-800">Company &amp; Role</div>
                      <div>Company: <strong>{form.company_name || '—'}</strong></div>
                      <div>Drive Title: <strong>{form.drive_title || '—'}</strong></div>
                      <div>Job Role: <strong>{form.job_role || '—'}</strong> ({form.job_type})</div>
                      <div>CTC / Stipend: <strong>{form.salary_package || 'Not specified'}</strong> • Vacancies: {form.vacancies}</div>
                    </div>

                    <div className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 space-y-1">
                      <div className="font-bold text-slate-800">Eligibility &amp; Schedule</div>
                      <div>Departments: <strong>{form.eligible_departments_text || 'All Departments'}</strong></div>
                      <div>Min CGPA: <strong>{form.min_cgpa || 'None'}</strong> • Max Backlogs: <strong>{form.max_backlogs || 'Any'}</strong></div>
                      <div>Registration Deadline: <strong>{form.registration_deadline || 'Not set'}</strong></div>
                      <div>Venue / Link: <strong>{form.drive_venue_or_link || 'TBD'}</strong></div>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Footer */}
            <div className="px-5 py-4 border-t border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-2.5">
              <div>
                {step > 1 ? (
                  <button
                    type="button"
                    onClick={() => setStep((s) => Math.max(1, s - 1))}
                    className="px-4 py-2 rounded-xl bg-white border border-slate-300 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5 cursor-pointer"
                  >
                    <ArrowLeft className="w-3.5 h-3.5" />
                    <span>Back</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={onClose}
                    className="px-4 py-2 rounded-xl bg-white border border-slate-300 text-xs font-semibold text-slate-700 cursor-pointer"
                  >
                    Cancel
                  </button>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {step < 5 ? (
                  <button
                    type="button"
                    onClick={handleNext}
                    className="px-5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
                  >
                    <span>Next Step</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                ) : (
                  <>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => handleSubmit(false)}
                      className="px-4 py-2.5 rounded-xl bg-white border border-slate-300 hover:bg-slate-100 text-slate-800 text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                      <span>{isEdit ? 'Save Changes' : 'Save as Draft'}</span>
                    </button>
                    {!isEdit && (
                      <button
                        type="button"
                        disabled={saving}
                        onClick={() => handleSubmit(true)}
                        className="px-5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
                      >
                        {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                        <span>Publish Drive</span>
                      </button>
                    )}
                  </>
                )}
              </div>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
