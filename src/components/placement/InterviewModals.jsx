import React, { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertCircle,
  Award,
  Calendar,
  CalendarClock,
  Check,
  ClipboardCheck,
  FileText,
  Loader2,
  Plus,
  Search,
  Star,
  Trash2,
  UserPlus,
  Users,
  X,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';
import { safeExternalUrl } from '../../utils/safeUrl';

export const INTERVIEW_TYPES = [
  'Technical Interview',
  'HR Interview',
  'Aptitude Interview',
  'Coding Interview',
  'Group Discussion',
  'Personal Interview',
  'Final Interview',
];

export const INTERVIEW_STATUS_OPTIONS = [
  'Draft',
  'Scheduled',
  'Ongoing',
  'Completed',
  'Rescheduled',
  'Cancelled',
];

export const INTERVIEW_STATUS_STYLES = {
  Draft: 'bg-slate-100 text-slate-700 border-slate-200',
  Scheduled: 'bg-orange-600 text-white border-orange-600 font-bold',
  Ongoing: 'bg-sky-50 text-sky-700 border-sky-200 font-semibold',
  Completed: 'bg-emerald-50 text-emerald-700 border-emerald-200 font-semibold',
  Rescheduled: 'bg-amber-50 text-amber-800 border-amber-200 font-semibold',
  Cancelled: 'bg-red-50 text-red-700 border-red-200',
};

export const ATTENDANCE_OPTIONS = ['Pending', 'Present', 'Absent', 'Late', 'Excused', 'Rescheduled'];

export const ATTENDANCE_STYLES = {
  Pending: 'bg-slate-100 text-slate-600 border-slate-200',
  Present: 'bg-emerald-50 text-emerald-700 border-emerald-200 font-semibold',
  Absent: 'bg-red-50 text-red-700 border-red-200',
  Late: 'bg-amber-50 text-amber-800 border-amber-200',
  Excused: 'bg-sky-50 text-sky-700 border-sky-200',
  Rescheduled: 'bg-orange-50 text-orange-700 border-orange-200',
};

export const RESULT_OPTIONS = [
  'Pending Evaluation',
  'Next Round',
  'On Hold',
  'Selected',
  'Rejected',
];

export const RESULT_STYLES = {
  'Pending Evaluation': 'bg-slate-100 text-slate-700 border-slate-200',
  'Next Round': 'bg-sky-50 text-sky-700 border-sky-200 font-bold',
  'On Hold': 'bg-amber-50 text-amber-800 border-amber-200',
  Selected: 'bg-emerald-50 text-emerald-700 border-emerald-200 font-bold',
  Rejected: 'bg-red-50 text-red-700 border-red-200',
};

export const RECOMMENDATION_OPTIONS = [
  'Strongly Recommended',
  'Recommended',
  'Hold',
  'Not Recommended',
];

const INPUT_CLS =
  'w-full bg-white border border-slate-300 focus:border-orange-500 focus:ring-2 focus:ring-orange-500/15 rounded-xl px-3.5 py-2 text-sm text-slate-900 placeholder-slate-400 outline-none transition';

function LightDialog({ open, onClose, title, subtitle, icon: Icon, maxWidth = 'max-w-3xl', children }) {
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 overflow-y-auto" role="dialog" aria-modal="true">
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
            <div className="p-5 max-h-[82vh] overflow-y-auto">{children}</div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

export function ScheduleInterviewModal({
  open,
  onClose,
  interview = null,
  defaultDate = '',
  companies = [],
  drives = [],
  existingInterviewers = [],
  onSaved,
}) {
  const isEdit = Boolean(interview);
  const todayStr = defaultDate || new Date().toISOString().slice(0, 10);

  const [section, setSection] = useState('details'); // 'details' | 'students' | 'panel'
  const [form, setForm] = useState({
    company_id: '',
    company_name: '',
    drive_id: '',
    drive_title: '',
    interview_title: '',
    interview_description: '',
    interview_type: 'Technical Interview',
    interview_round: 'Technical Interview',
    job_role: '',
    interview_date: todayStr,
    start_time: '10:00',
    end_time: '11:30',
    interview_mode: 'Online',
    interview_venue: '',
    meeting_link: '',
    instructions: '',
    send_notifications: true,
  });

  const [selectedStudentIds, setSelectedStudentIds] = useState([]);
  const [panelMembers, setPanelMembers] = useState([]);
  const [newPanel, setNewPanel] = useState({ name: '', designation: '', company: '', email: '', phone: '' });
  const [studentSearch, setStudentSearch] = useState('');
  const [candidatePool, setCandidatePool] = useState([]);
  const [loadingPool, setLoadingPool] = useState(false);

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    setError('');
    setSection('details');
    if (interview) {
      setForm({
        company_id: interview.company_id || '',
        company_name: interview.company_name || '',
        drive_id: interview.drive_id || '',
        drive_title: interview.drive_title || '',
        interview_title: interview.interview_title || '',
        interview_description: interview.interview_description || '',
        interview_type: interview.interview_type || 'Technical Interview',
        interview_round: interview.interview_round || 'Technical Interview',
        job_role: interview.job_role || '',
        interview_date: interview.interview_date || todayStr,
        start_time: interview.start_time || '10:00',
        end_time: interview.end_time || '11:30',
        interview_mode: interview.interview_mode || 'Online',
        interview_venue: interview.interview_venue || '',
        meeting_link: interview.meeting_link || '',
        instructions: interview.instructions || '',
        send_notifications: true,
      });
      setSelectedStudentIds([]);
      setPanelMembers([]);
    } else {
      const c0 = companies[0];
      setForm({
        company_id: c0?.id || '',
        company_name: c0?.name || '',
        drive_id: '',
        drive_title: '',
        interview_title: '',
        interview_description: '',
        interview_type: 'Technical Interview',
        interview_round: 'Technical Interview',
        job_role: '',
        interview_date: defaultDate || todayStr,
        start_time: '10:00',
        end_time: '11:30',
        interview_mode: 'Online',
        interview_venue: '',
        meeting_link: '',
        instructions: '',
        send_notifications: true,
      });
      setSelectedStudentIds([]);
      setPanelMembers([]);
    }
  }, [open, interview, defaultDate, companies, todayStr]);

  // Load candidate pool: if drive_id is chosen, load drive applicants/eligible students; otherwise load student directory
  useEffect(() => {
    if (!open || isEdit) return;
    let active = true;
    setLoadingPool(true);

    const loadPool = async () => {
      try {
        if (form.drive_id) {
          const dRes = await placementApi.getDriveDetail(form.drive_id);
          if (!active) return;
          const pool = (dRes.applicants || []).map((a) => ({
            student_id: a.student_id,
            full_name: a.full_name,
            usn: a.usn,
            department: a.department,
            eligibility_status: a.eligibility_status,
            application_status: a.application_status,
            resume_url: a.resume_url,
            is_shortlisted: ['Shortlisted', 'Approved', 'In Progress'].includes(a.application_status),
          }));
          setCandidatePool(pool);
        } else {
          const sRes = await placementApi.getStudents({ page_size: 100 });
          if (!active) return;
          const pool = (sRes.items || []).map((s) => ({
            student_id: s.id,
            full_name: s.full_name,
            usn: s.usn,
            department: s.department,
            eligibility_status: s.eligible ? 'Eligible' : 'Needs Review',
            application_status: s.placement_status,
            resume_url: s.resume_url || '',
            is_shortlisted: false,
          }));
          setCandidatePool(pool);
        }
      } catch {
        if (active) setCandidatePool([]);
      } finally {
        if (active) setLoadingPool(false);
      }
    };
    loadPool();
    return () => {
      active = false;
    };
  }, [open, isEdit, form.drive_id]);

  const handleSelectCompany = (cid) => {
    const c = companies.find((x) => x.id === cid);
    setForm((p) => ({
      ...p,
      company_id: cid,
      company_name: c?.name || p.company_name,
    }));
  };

  const handleSelectDrive = (did) => {
    const d = drives.find((x) => x.id === did);
    if (!d) {
      setForm((p) => ({ ...p, drive_id: '', drive_title: '' }));
      return;
    }
    setForm((p) => ({
      ...p,
      drive_id: d.id,
      drive_title: d.drive_title || '',
      company_id: d.company_id || p.company_id,
      company_name: d.company_name || p.company_name,
      job_role: p.job_role || d.job_role || '',
      interview_title: p.interview_title || `${d.company_name} — ${p.interview_round}`,
    }));
  };

  const addPanelRow = () => {
    if (!newPanel.name.trim()) return;
    setPanelMembers((prev) => [
      ...prev,
      { ...newPanel, id: `pm_${Date.now()}_${prev.length}`, company: newPanel.company || form.company_name },
    ]);
    setNewPanel({ name: '', designation: '', company: '', email: '', phone: '' });
  };

  const toggleExistingInterviewer = (iv) => {
    const exists = panelMembers.some(
      (p) => (iv.email && p.email === iv.email) || p.name === iv.name
    );
    if (exists) {
      setPanelMembers((prev) =>
        prev.filter((p) => !((iv.email && p.email === iv.email) || p.name === iv.name))
      );
    } else {
      setPanelMembers((prev) => [...prev, { ...iv }]);
    }
  };

  const selectAllShortlisted = () => {
    const ids = candidatePool.filter((c) => c.is_shortlisted).map((c) => c.student_id);
    setSelectedStudentIds((prev) => Array.from(new Set([...prev, ...ids])));
  };

  const filteredPool = useMemo(() => {
    const q = studentSearch.trim().toLowerCase();
    return candidatePool.filter((c) => {
      if (!q) return true;
      return `${c.full_name} ${c.usn} ${c.department}`.toLowerCase().includes(q);
    });
  }, [candidatePool, studentSearch]);

  const handleSubmit = async (saveAsDraft = false) => {
    setError('');
    if (!form.company_name.trim() || !form.interview_title.trim() || !form.job_role.trim()) {
      setError('Company Name, Interview Title, and Job Role are required.');
      setSection('details');
      return;
    }
    setSaving(true);
    try {
      const saved = isEdit
        ? await placementApi.updateInterview(interview.id, {
            ...form,
            notify_students: form.send_notifications,
          })
        : await placementApi.createInterview({
            ...form,
            company_id: form.company_id || null,
            drive_id: form.drive_id || null,
            student_ids: selectedStudentIds,
            panel_members: panelMembers,
            save_as_draft: saveAsDraft,
          });
      onSaved(saved);
      onClose();
    } catch (err) {
      setError(err.message || 'Could not schedule interview.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <LightDialog
      open={open}
      onClose={onClose}
      title={isEdit ? `Edit Interview — ${interview?.interview_title}` : 'Schedule New Interview'}
      subtitle="Configure company, placement drive, time slot, students, and interviewer panel"
      icon={CalendarClock}
      maxWidth="max-w-4xl"
    >
      <div className="space-y-4">
        {error && (
          <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {!isEdit && (
          <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
            {[
              { id: 'details', label: '1. Info & Schedule' },
              { id: 'students', label: `2. Students (${selectedStudentIds.length})` },
              { id: 'panel', label: `3. Panel (${panelMembers.length})` },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setSection(t.id)}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-bold cursor-pointer ${
                  section === t.id
                    ? 'bg-orange-600 text-white'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        )}

        {section === 'details' && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Select Company</label>
                <select value={form.company_id} onChange={(e) => handleSelectCompany(e.target.value)} className={INPUT_CLS}>
                  <option value="">-- Custom / Manual Company --</option>
                  {companies.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Link Placement Drive (Optional)</label>
                <select value={form.drive_id} onChange={(e) => handleSelectDrive(e.target.value)} className={INPUT_CLS}>
                  <option value="">-- Standalone / All College Students --</option>
                  {drives.map((d) => (
                    <option key={d.id} value={d.id}>{d.drive_title} ({d.company_name})</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Company Name *</label>
                <input type="text" value={form.company_name} onChange={(e) => setForm((p) => ({ ...p, company_name: e.target.value }))} className={INPUT_CLS} />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Interview Title *</label>
                <input type="text" value={form.interview_title} onChange={(e) => setForm((p) => ({ ...p, interview_title: e.target.value }))} placeholder="e.g., Infosys Technical Panel A" className={INPUT_CLS} />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Job Role *</label>
                <input type="text" value={form.job_role} onChange={(e) => setForm((p) => ({ ...p, job_role: e.target.value }))} placeholder="e.g., Systems Engineer" className={INPUT_CLS} />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Interview Type</label>
                <select
                  value={form.interview_type}
                  onChange={(e) =>
                    setForm((p) => ({ ...p, interview_type: e.target.value, interview_round: e.target.value }))
                  }
                  className={INPUT_CLS}
                >
                  {INTERVIEW_TYPES.map((tp) => (
                    <option key={tp} value={tp}>{tp}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Interview Round Label</label>
                <input type="text" value={form.interview_round} onChange={(e) => setForm((p) => ({ ...p, interview_round: e.target.value }))} className={INPUT_CLS} />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Interview Date *</label>
                <input type="date" value={form.interview_date} onChange={(e) => setForm((p) => ({ ...p, interview_date: e.target.value }))} className={INPUT_CLS} />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Start Time *</label>
                <input type="time" value={form.start_time} onChange={(e) => setForm((p) => ({ ...p, start_time: e.target.value }))} className={INPUT_CLS} />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">End Time *</label>
                <input type="time" value={form.end_time} onChange={(e) => setForm((p) => ({ ...p, end_time: e.target.value }))} className={INPUT_CLS} />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Mode</label>
                <select value={form.interview_mode} onChange={(e) => setForm((p) => ({ ...p, interview_mode: e.target.value }))} className={INPUT_CLS}>
                  <option value="Online">Online</option>
                  <option value="Offline">Offline</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Venue</label>
                <input type="text" value={form.interview_venue} onChange={(e) => setForm((p) => ({ ...p, interview_venue: e.target.value }))} placeholder="Placement Seminar Hall 1" className={INPUT_CLS} />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Meeting Link</label>
                <input type="text" value={form.meeting_link} onChange={(e) => setForm((p) => ({ ...p, meeting_link: e.target.value }))} placeholder="https://meet.google.com/..." className={INPUT_CLS} />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Instructions for Students &amp; Description</label>
              <textarea rows={2} value={form.instructions} onChange={(e) => setForm((p) => ({ ...p, instructions: e.target.value }))} placeholder="Join 10 minutes early with resume copy..." className={INPUT_CLS} />
            </div>
          </div>
        )}

        {section === 'students' && !isEdit && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={studentSearch}
                  onChange={(e) => setStudentSearch(e.target.value)}
                  placeholder="Search students by name, USN, dept..."
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl pl-8 pr-3 py-2 text-xs outline-none"
                />
              </div>
              {form.drive_id && (
                <button
                  type="button"
                  onClick={selectAllShortlisted}
                  className="px-3 py-2 rounded-xl bg-orange-50 border border-orange-200 text-orange-700 text-xs font-bold cursor-pointer"
                >
                  Select Shortlisted Applicants
                </button>
              )}
            </div>

            {loadingPool ? (
              <div className="py-8 text-center text-xs text-slate-500">Loading students...</div>
            ) : filteredPool.length === 0 ? (
              <div className="py-8 text-center text-xs text-slate-500">No students found in this scope.</div>
            ) : (
              <div className="max-h-64 overflow-y-auto space-y-2 pr-1">
                {filteredPool.map((c) => {
                  const checked = selectedStudentIds.includes(c.student_id);
                  const rUrl = safeExternalUrl(c.resume_url);
                  return (
                    <div
                      key={c.student_id}
                      className={`p-2.5 rounded-xl border flex items-center justify-between gap-2 text-xs ${
                        checked ? 'bg-orange-50 border-orange-300' : 'bg-slate-50 border-slate-200'
                      }`}
                    >
                      <label className="flex items-center gap-2.5 cursor-pointer flex-1 min-w-0">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) =>
                            setSelectedStudentIds((prev) =>
                              e.target.checked
                                ? [...prev, c.student_id]
                                : prev.filter((id) => id !== c.student_id)
                            )
                          }
                          className="w-4 h-4 accent-orange-600"
                        />
                        <div className="min-w-0">
                          <div className="font-bold text-slate-900 truncate">
                            {c.full_name} {c.usn ? `(${c.usn})` : ''}
                          </div>
                          <div className="text-[11px] text-slate-500">
                            {c.department} • {c.eligibility_status}
                            {c.is_shortlisted ? ' • Shortlisted' : ''}
                          </div>
                        </div>
                      </label>
                      {rUrl && (
                        <a href={rUrl} target="_blank" rel="noopener noreferrer" className="text-[11px] font-semibold text-orange-600 hover:underline shrink-0">
                          Resume
                        </a>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {section === 'panel' && !isEdit && (
          <div className="space-y-4">
            {existingInterviewers.length > 0 && (
              <div className="space-y-2">
                <div className="text-xs font-bold text-slate-700">Quick-Add Existing Interviewers</div>
                <div className="flex flex-wrap gap-2">
                  {existingInterviewers.map((iv) => {
                    const active = panelMembers.some((p) => p.name === iv.name && p.email === iv.email);
                    return (
                      <button
                        key={iv.id || iv.name}
                        type="button"
                        onClick={() => toggleExistingInterviewer(iv)}
                        className={`px-3 py-1.5 rounded-xl text-xs font-semibold border cursor-pointer ${
                          active
                            ? 'bg-orange-600 text-white border-orange-600'
                            : 'bg-slate-50 text-slate-700 border-slate-200'
                        }`}
                      >
                        + {iv.name} {iv.designation ? `(${iv.designation})` : ''}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            <div className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 space-y-2.5">
              <div className="text-xs font-bold text-slate-800">Add Interviewer</div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <input type="text" value={newPanel.name} onChange={(e) => setNewPanel((p) => ({ ...p, name: e.target.value }))} placeholder="Interviewer Name *" className={INPUT_CLS} />
                <input type="text" value={newPanel.designation} onChange={(e) => setNewPanel((p) => ({ ...p, designation: e.target.value }))} placeholder="Designation (e.g., Tech Lead)" className={INPUT_CLS} />
                <input type="email" value={newPanel.email} onChange={(e) => setNewPanel((p) => ({ ...p, email: e.target.value }))} placeholder="Email" className={INPUT_CLS} />
                <input type="text" value={newPanel.phone} onChange={(e) => setNewPanel((p) => ({ ...p, phone: e.target.value }))} placeholder="Contact Number" className={INPUT_CLS} />
              </div>
              <button type="button" onClick={addPanelRow} className="px-3.5 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-bold inline-flex items-center gap-1 cursor-pointer">
                <Plus className="w-3.5 h-3.5" />
                <span>Add to Panel</span>
              </button>
            </div>

            {panelMembers.length > 0 && (
              <div className="space-y-1.5">
                {panelMembers.map((pm, idx) => (
                  <div key={pm.id || idx} className="bg-white border border-slate-200 rounded-xl px-3 py-2 flex items-center justify-between text-xs">
                    <div>
                      <strong>{pm.name}</strong> {pm.designation ? `• ${pm.designation}` : ''} {pm.email ? `• ${pm.email}` : ''}
                    </div>
                    <button
                      type="button"
                      onClick={() => setPanelMembers((prev) => prev.filter((_, i) => i !== idx))}
                      className="text-red-600 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <label className="flex items-center gap-2 text-xs text-slate-700 pt-1 cursor-pointer">
          <input
            type="checkbox"
            checked={form.send_notifications}
            onChange={(e) => setForm((p) => ({ ...p, send_notifications: e.target.checked }))}
            className="w-4 h-4 accent-orange-600"
          />
          <span>Send in-app schedule notifications to assigned students</span>
        </label>

        <div className="pt-3 border-t border-slate-200 flex flex-wrap justify-between items-center gap-2">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl bg-slate-100 text-xs font-semibold text-slate-700 cursor-pointer">
            Cancel
          </button>
          <div className="flex flex-wrap gap-2">
            {!isEdit && (
              <button
                type="button"
                disabled={saving}
                onClick={() => handleSubmit(true)}
                className="px-4 py-2 rounded-xl bg-white border border-slate-300 text-xs font-bold text-slate-800 cursor-pointer"
              >
                Save as Draft
              </button>
            )}
            <button
              type="button"
              disabled={saving}
              onClick={() => handleSubmit(false)}
              className="px-5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
            >
              {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              <span>{isEdit ? 'Save Changes' : 'Schedule Interview'}</span>
            </button>
          </div>
        </div>
      </div>
    </LightDialog>
  );
}

export function RescheduleInterviewModal({ open, onClose, interview, onUpdated }) {
  const [form, setForm] = useState({
    interview_date: '',
    start_time: '',
    end_time: '',
    interview_venue: '',
    meeting_link: '',
    reason: '',
    notify_students: true,
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (open && interview) {
      setErr('');
      setForm({
        interview_date: interview.interview_date || '',
        start_time: interview.start_time || '10:00',
        end_time: interview.end_time || '11:30',
        interview_venue: interview.interview_venue || '',
        meeting_link: interview.meeting_link || '',
        reason: '',
        notify_students: true,
      });
    }
  }, [open, interview]);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr('');
    try {
      const updated = await placementApi.rescheduleInterview(interview.id, form);
      onUpdated(updated);
      onClose();
    } catch (e2) {
      setErr(e2.message || 'Unable to reschedule.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <LightDialog open={open} onClose={onClose} title="Reschedule Interview" subtitle={interview?.interview_title} icon={CalendarClock} maxWidth="max-w-md">
      <form onSubmit={submit} className="space-y-3.5">
        {err && <div className="p-3 rounded-xl bg-red-50 text-red-700 text-xs">{err}</div>}
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">New Date *</label>
          <input type="date" required value={form.interview_date} onChange={(e) => setForm((p) => ({ ...p, interview_date: e.target.value }))} className={INPUT_CLS} />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Start Time *</label>
            <input type="time" required value={form.start_time} onChange={(e) => setForm((p) => ({ ...p, start_time: e.target.value }))} className={INPUT_CLS} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">End Time *</label>
            <input type="time" required value={form.end_time} onChange={(e) => setForm((p) => ({ ...p, end_time: e.target.value }))} className={INPUT_CLS} />
          </div>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Venue / Link</label>
          <input type="text" value={form.meeting_link || form.interview_venue} onChange={(e) => setForm((p) => ({ ...p, meeting_link: e.target.value, interview_venue: e.target.value }))} className={INPUT_CLS} />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Reason for Rescheduling</label>
          <input type="text" value={form.reason} onChange={(e) => setForm((p) => ({ ...p, reason: e.target.value }))} placeholder="Panel availability changed..." className={INPUT_CLS} />
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
          <input type="checkbox" checked={form.notify_students} onChange={(e) => setForm((p) => ({ ...p, notify_students: e.target.checked }))} className="accent-orange-600" />
          <span>Notify assigned students of schedule change</span>
        </label>
        <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl bg-slate-100 text-xs font-semibold text-slate-700 cursor-pointer">Cancel</button>
          <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-orange-600 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer">
            {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>Save New Slot</span>
          </button>
        </div>
      </form>
    </LightDialog>
  );
}

const EVAL_CRITERIA = [
  ['technical_knowledge', 'Technical Knowledge'],
  ['communication_skills', 'Communication Skills'],
  ['problem_solving_skills', 'Problem-Solving Skills'],
  ['programming_skills', 'Programming Skills'],
  ['confidence', 'Confidence'],
  ['subject_knowledge', 'Subject Knowledge'],
  ['overall_performance', 'Overall Performance'],
];

export function EvaluationModal({ open, onClose, interviewId, student, panelMembers = [], onSubmitted }) {
  const [form, setForm] = useState({
    interviewer_name: '',
    interviewer_email: '',
    technical_knowledge: 4,
    communication_skills: 4,
    problem_solving_skills: 4,
    programming_skills: 4,
    confidence: 4,
    subject_knowledge: 4,
    overall_performance: 4,
    strengths: '',
    weaknesses: '',
    improvement_suggestions: '',
    interviewer_comments: '',
    additional_remarks: '',
    final_recommendation: 'Recommended',
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (open) {
      setErr('');
      const pm0 = panelMembers[0];
      setForm({
        interviewer_name: pm0?.name || 'Placement Panel',
        interviewer_email: pm0?.email || '',
        technical_knowledge: 4,
        communication_skills: 4,
        problem_solving_skills: 4,
        programming_skills: 4,
        confidence: 4,
        subject_knowledge: 4,
        overall_performance: 4,
        strengths: '',
        weaknesses: '',
        improvement_suggestions: '',
        interviewer_comments: '',
        additional_remarks: '',
        final_recommendation: 'Recommended',
      });
    }
  }, [open, panelMembers]);

  const liveAvg = useMemo(() => {
    const sum = EVAL_CRITERIA.reduce((acc, [k]) => acc + Number(form[k] || 3), 0);
    return (sum / EVAL_CRITERIA.length).toFixed(2);
  }, [form]);

  const submit = async (e) => {
    e.preventDefault();
    if (!student || !form.interviewer_name.trim()) {
      setErr('Interviewer Name is required.');
      return;
    }
    setBusy(true);
    setErr('');
    try {
      const updated = await placementApi.submitInterviewEvaluation(interviewId, {
        ...form,
        student_id: student.student_id,
      });
      onSubmitted(updated);
      onClose();
    } catch (e2) {
      setErr(e2.message || 'Failed to submit evaluation.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <LightDialog
      open={open}
      onClose={onClose}
      title={`Evaluate Candidate — ${student?.full_name}`}
      subtitle={`${student?.usn || ''} • Private evaluator scorecard (Average: ${liveAvg} / 5.0)`}
      icon={ClipboardCheck}
      maxWidth="max-w-2xl"
    >
      <form onSubmit={submit} className="space-y-4">
        {err && <div className="p-3 rounded-xl bg-red-50 text-red-700 text-xs">{err}</div>}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Interviewer Name *</label>
            <input type="text" required value={form.interviewer_name} onChange={(e) => setForm((p) => ({ ...p, interviewer_name: e.target.value }))} className={INPUT_CLS} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Final Recommendation</label>
            <select value={form.final_recommendation} onChange={(e) => setForm((p) => ({ ...p, final_recommendation: e.target.value }))} className={INPUT_CLS}>
              {RECOMMENDATION_OPTIONS.map((r) => (
                <option key={r} value={r}>{r}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 space-y-2.5">
          <div className="flex items-center justify-between text-xs font-bold text-slate-800">
            <span>Evaluation Criteria (1–5 Scale)</span>
            <span className="text-orange-600">Average: {liveAvg} / 5</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {EVAL_CRITERIA.map(([key, label]) => (
              <div key={key} className="bg-white border border-slate-200 rounded-lg p-2.5 flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-slate-700">{label}</span>
                <div className="flex items-center gap-1">
                  {[1, 2, 3, 4, 5].map((n) => (
                    <button
                      key={n}
                      type="button"
                      onClick={() => setForm((p) => ({ ...p, [key]: n }))}
                      className={`w-6 h-6 rounded text-xs font-bold cursor-pointer ${
                        form[key] === n ? 'bg-orange-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                      }`}
                    >
                      {n}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Strengths</label>
            <textarea rows={2} value={form.strengths} onChange={(e) => setForm((p) => ({ ...p, strengths: e.target.value }))} className={INPUT_CLS} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Weaknesses</label>
            <textarea rows={2} value={form.weaknesses} onChange={(e) => setForm((p) => ({ ...p, weaknesses: e.target.value }))} className={INPUT_CLS} />
          </div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Improvement Suggestions</label>
            <textarea rows={2} value={form.improvement_suggestions} onChange={(e) => setForm((p) => ({ ...p, improvement_suggestions: e.target.value }))} className={INPUT_CLS} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Interviewer Comments</label>
            <textarea rows={2} value={form.interviewer_comments} onChange={(e) => setForm((p) => ({ ...p, interviewer_comments: e.target.value }))} className={INPUT_CLS} />
          </div>
        </div>

        <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl bg-slate-100 text-xs font-semibold text-slate-700 cursor-pointer">Cancel</button>
          <button type="submit" disabled={busy} className="px-5 py-2 rounded-xl bg-orange-600 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer">
            {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>Submit Evaluation</span>
          </button>
        </div>
      </form>
    </LightDialog>
  );
}

export function DeleteInterviewModal({ open, onClose, interview, onDeleted }) {
  const [busy, setBusy] = useState(false);

  const confirm = async () => {
    if (!interview) return;
    setBusy(true);
    try {
      await placementApi.deleteInterview(interview.id);
      onDeleted(interview.id);
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <LightDialog open={open} onClose={onClose} title="Delete Interview?" subtitle="Deletes the interview, attendance, and evaluations." icon={Trash2} maxWidth="max-w-md">
      <div className="space-y-4">
        <p className="text-sm text-slate-600">
          Delete <strong>{interview?.interview_title}</strong> ({interview?.company_name})?
        </p>
        <div className="flex justify-end gap-2 border-t border-slate-200 pt-2">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl bg-slate-100 text-xs font-semibold text-slate-700 cursor-pointer">Cancel</button>
          <button type="button" disabled={busy} onClick={confirm} className="px-4 py-2 rounded-xl bg-red-600 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer">
            {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>Delete</span>
          </button>
        </div>
      </div>
    </LightDialog>
  );
}
