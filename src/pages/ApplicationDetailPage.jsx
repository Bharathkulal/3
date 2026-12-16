import React, { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  AlertCircle,
  ArrowLeft,
  BellRing,
  Briefcase,
  Calendar,
  Check,
  CheckCircle2,
  Clock,
  Edit3,
  ExternalLink,
  FileText,
  Globe,
  GraduationCap,
  Loader2,
  MapPin,
  Plus,
  Send,
  Trash2,
} from 'lucide-react';
import { applicationsApi } from '../services/careerApi';
import {
  APPLICATION_STAGES,
  ApplicationFormModal,
  DeleteApplicationModal,
  InterviewScheduleModal,
  ReminderModal,
  STAGE_BADGE_STYLES,
} from '../components/applications/ApplicationModals';
import { safeExternalUrl } from '../utils/safeUrl';

function formatTimestamp(iso) {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleString(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return String(iso);
  }
}

export default function ApplicationDetailPage({ onNavigate }) {
  const { applicationId } = useParams();

  const [app, setApp] = useState(null);
  const [resumes, setResumes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  // Stage update controls
  const [nextStage, setNextStage] = useState('Applied');
  const [stageNote, setStageNote] = useState('');
  const [updatingStage, setUpdatingStage] = useState(false);

  // Modals
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [interviewOpen, setInterviewOpen] = useState(false);
  const [reminderOpen, setReminderOpen] = useState(false);

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 4000);
  };

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [detailRes, listRes] = await Promise.all([
        applicationsApi.getDetail(applicationId),
        applicationsApi.list({ page_size: 1 }),
      ]);
      setApp(detailRes);
      setNextStage(detailRes.status || 'Applied');
      setResumes(listRes?.resumes || []);
    } catch (err) {
      setError(err.message || 'Unable to load application timeline.');
    } finally {
      setLoading(false);
    }
  }, [applicationId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleStatusUpdate = async (e) => {
    e.preventDefault();
    if (!app) return;
    setUpdatingStage(true);
    try {
      const updated = await applicationsApi.updateStatus(app.id, {
        status: nextStage,
        note: stageNote.trim(),
      });
      setApp(updated);
      setStageNote('');
      showToast(`Pipeline status updated to "${updated.status}".`);
    } catch (err) {
      showToast(err.message || 'Unable to update status.');
    } finally {
      setUpdatingStage(false);
    }
  };

  const handleToggleInterviewStatus = async (iv, newStatus) => {
    try {
      const updated = await applicationsApi.updateInterview(app.id, iv.id, { status: newStatus });
      setApp(updated);
      showToast(`Interview marked as ${newStatus}.`);
    } catch (err) {
      showToast(err.message || 'Could not update interview.');
    }
  };

  const handleDeleteInterview = async (ivId) => {
    try {
      const updated = await applicationsApi.deleteInterview(app.id, ivId);
      setApp(updated);
      showToast('Interview removed.');
    } catch (err) {
      showToast(err.message || 'Could not remove interview.');
    }
  };

  const handleToggleReminder = async (rem) => {
    try {
      const updated = await applicationsApi.updateReminder(app.id, rem.id, {
        is_completed: !rem.is_completed,
      });
      setApp(updated);
    } catch (err) {
      showToast(err.message || 'Could not update reminder.');
    }
  };

  const handleDeleteReminder = async (remId) => {
    try {
      const updated = await applicationsApi.deleteReminder(app.id, remId);
      setApp(updated);
      showToast('Reminder deleted.');
    } catch (err) {
      showToast(err.message || 'Could not delete reminder.');
    }
  };

  if (loading) {
    return (
      <div className="bg-white text-[#111827] rounded-3xl border border-neutral-200 p-6 sm:p-10 space-y-5">
        <div className="h-7 w-48 bg-neutral-100 rounded-xl animate-pulse" />
        <div className="h-32 bg-neutral-100 rounded-2xl animate-pulse" />
        <div className="h-48 bg-neutral-100 rounded-2xl animate-pulse" />
      </div>
    );
  }

  if (error || !app) {
    return (
      <div className="bg-white text-[#111827] rounded-3xl border border-neutral-200 p-8 text-center space-y-4">
        <AlertCircle className="w-10 h-10 text-red-500 mx-auto" />
        <h2 className="text-lg font-bold">Application Not Found</h2>
        <p className="text-xs text-[#6B7280] max-w-md mx-auto">{error}</p>
        <div className="flex justify-center gap-3">
          <button
            type="button"
            onClick={() => onNavigate && onNavigate('/applications')}
            className="px-4 py-2 rounded-xl bg-neutral-100 text-xs font-semibold text-[#111827] cursor-pointer"
          >
            Back to Applications
          </button>
          <button
            type="button"
            onClick={loadDetail}
            className="px-4 py-2 rounded-xl bg-[#F97316] text-white text-xs font-bold cursor-pointer"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  const badgeCls = STAGE_BADGE_STYLES[app.status] || STAGE_BADGE_STYLES.Applied;
  const companyHref = safeExternalUrl(app.company_website);
  const applyHref = safeExternalUrl(app.application_url);

  const mainTrackStages = APPLICATION_STAGES.filter((s) => s !== 'Rejected' && s !== 'Withdrawn');
  const currentMainIdx = mainTrackStages.indexOf(app.status);
  const isTerminalExit = app.status === 'Rejected' || app.status === 'Withdrawn';

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="bg-white text-[#111827] rounded-3xl border border-neutral-200 shadow-sm p-4 sm:p-6 lg:p-8 space-y-6 overflow-x-hidden"
    >
      {toast && (
        <div className="px-4 py-3 rounded-xl bg-orange-50 border border-orange-200 text-[#9A3412] text-xs font-medium flex items-center justify-between">
          <span>{toast}</span>
          <button type="button" onClick={() => setToast('')} className="cursor-pointer">
            ×
          </button>
        </div>
      )}

      {/* Top Navigation & Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => onNavigate && onNavigate('/applications')}
          className="inline-flex items-center gap-2 text-xs font-semibold text-[#4B5563] hover:text-[#F97316] cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Application Tracker</span>
        </button>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setInterviewOpen(true)}
            className="px-3.5 py-2 rounded-xl bg-[#F8F9FA] hover:bg-neutral-100 border border-neutral-200 text-xs font-semibold text-[#111827] inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Calendar className="w-3.5 h-3.5 text-[#F97316]" />
            <span>Add Interview</span>
          </button>

          <button
            type="button"
            onClick={() => setReminderOpen(true)}
            className="px-3.5 py-2 rounded-xl bg-[#F8F9FA] hover:bg-neutral-100 border border-neutral-200 text-xs font-semibold text-[#111827] inline-flex items-center gap-1.5 cursor-pointer"
          >
            <BellRing className="w-3.5 h-3.5 text-[#F97316]" />
            <span>Set Reminder</span>
          </button>

          <button
            type="button"
            onClick={() => setEditOpen(true)}
            className="px-3.5 py-2 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Edit3 className="w-3.5 h-3.5" />
            <span>Edit Details</span>
          </button>

          <button
            type="button"
            onClick={() => setDeleteOpen(true)}
            aria-label="Delete application"
            className="p-2 rounded-xl bg-red-50 hover:bg-red-100 border border-red-200 text-red-600 cursor-pointer"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Hero Summary Card */}
      <div className="bg-[#F8F9FA] border border-neutral-200 rounded-2xl p-5 space-y-4">
        <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
          <div className="space-y-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-white border border-neutral-200 text-[11px] font-semibold text-[#374151]">
                {app.application_type === 'Internship' ? (
                  <GraduationCap className="w-3.5 h-3.5 text-[#F97316]" />
                ) : (
                  <Briefcase className="w-3.5 h-3.5 text-[#F97316]" />
                )}
                {app.application_type}
              </span>
              <span className={`text-[11px] px-3 py-0.5 rounded-full border ${badgeCls}`}>
                {app.status}
              </span>
            </div>

            <h1 className="text-xl sm:text-2xl font-bold text-[#111827] break-words">{app.job_title}</h1>

            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#4B5563]">
              <span className="font-semibold text-[#111827]">{app.company_name}</span>
              {app.location && (
                <span className="inline-flex items-center gap-1">
                  <MapPin className="w-3.5 h-3.5 text-[#F97316]" />
                  {app.location}
                </span>
              )}
              {app.salary && <span>Compensation: {app.salary}</span>}
              {app.applied_date && <span>Applied: {app.applied_date}</span>}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            {companyHref && (
              <a
                href={companyHref}
                target="_blank"
                rel="noopener noreferrer"
                className="px-3.5 py-2 rounded-xl bg-white hover:bg-neutral-100 border border-neutral-300 text-xs font-semibold text-[#111827] inline-flex items-center gap-1.5"
              >
                <Globe className="w-3.5 h-3.5 text-[#F97316]" />
                <span>Website</span>
              </a>
            )}
            {applyHref && (
              <a
                href={applyHref}
                target="_blank"
                rel="noopener noreferrer"
                className="px-3.5 py-2 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-xs font-bold inline-flex items-center gap-1.5"
              >
                <span>Application Link</span>
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            )}
          </div>
        </div>

        {/* Visual Pipeline Progress Stepper */}
        <div className="pt-4 border-t border-neutral-200 space-y-2.5">
          <div className="text-[11px] font-bold uppercase tracking-wider text-[#6B7280]">
            Visual Application Pipeline
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
            {mainTrackStages.map((stage, idx) => {
              const reached = !isTerminalExit && currentMainIdx >= idx;
              const isCurrent = app.status === stage;
              return (
                <div
                  key={stage}
                  className={`rounded-xl px-2.5 py-2 border text-center transition ${
                    isCurrent
                      ? 'bg-[#F97316] text-white border-[#EA580C] font-bold shadow-xs'
                      : reached
                      ? 'bg-orange-50 text-[#9A3412] border-orange-200 font-semibold'
                      : 'bg-white text-[#6B7280] border-neutral-200'
                  }`}
                >
                  <div className="text-[11px] leading-tight">{stage}</div>
                </div>
              );
            })}
          </div>
          {isTerminalExit && (
            <div className="text-xs font-semibold px-3 py-1.5 rounded-xl bg-red-50 border border-red-200 text-red-700 inline-block">
              Current Stage: {app.status}
              {app.rejection_reason ? ` — ${app.rejection_reason}` : ''}
            </div>
          )}
        </div>
      </div>

      {/* Main Content Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left 2 Cols: Update Stage, Timeline, Interviews */}
        <div className="lg:col-span-2 space-y-6">
          {/* Quick Status Update Card */}
          <form
            onSubmit={handleStatusUpdate}
            className="bg-[#F8F9FA] border border-neutral-200 rounded-2xl p-5 space-y-3"
          >
            <h2 className="text-sm font-bold text-[#111827]">Update Application Status</h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <select
                value={nextStage}
                onChange={(e) => setNextStage(e.target.value)}
                className="bg-white border border-neutral-300 focus:border-[#F97316] rounded-xl px-3 py-2.5 text-xs text-[#111827] outline-none"
              >
                {APPLICATION_STAGES.map((st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                ))}
              </select>
              <input
                type="text"
                value={stageNote}
                onChange={(e) => setStageNote(e.target.value)}
                placeholder="Optional timeline note (e.g., Cleared coding assessment)"
                className="sm:col-span-2 bg-white border border-neutral-300 focus:border-[#F97316] rounded-xl px-3 py-2.5 text-xs text-[#111827] outline-none"
              />
            </div>
            <div className="flex justify-end">
              <button
                type="submit"
                disabled={updatingStage}
                className="px-4 py-2 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-xs font-bold inline-flex items-center gap-1.5 disabled:opacity-60 cursor-pointer"
              >
                {updatingStage ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                <span>Log Status Update</span>
              </button>
            </div>
          </form>

          {/* Status Change History Timeline */}
          <div className="bg-white border border-neutral-200 rounded-2xl p-5 space-y-4">
            <h2 className="text-sm font-bold text-[#111827]">Application Timeline &amp; History</h2>
            <div className="relative pl-6 space-y-4 before:content-[''] before:absolute before:left-2 before:top-2 before:bottom-2 before:w-0.5 before:bg-orange-200">
              {[...(app.status_history || [])].reverse().map((entry) => {
                const stCls = STAGE_BADGE_STYLES[entry.status] || STAGE_BADGE_STYLES.Applied;
                return (
                  <div key={entry.id} className="relative">
                    <span className="absolute -left-[21px] top-1.5 w-3 h-3 rounded-full bg-[#F97316] ring-4 ring-orange-50" />
                    <div className="bg-[#F8F9FA] border border-neutral-200 rounded-xl p-3.5 space-y-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className={`text-[11px] px-2.5 py-0.5 rounded-full border ${stCls}`}>
                            {entry.status}
                          </span>
                          <span className="text-[11px] text-[#6B7280]">by {entry.changed_by || 'Student'}</span>
                        </div>
                        <span className="text-[11px] font-mono text-[#6B7280]">
                          {formatTimestamp(entry.changed_at)}
                        </span>
                      </div>
                      {entry.note && <p className="text-xs text-[#374151] pt-1">{entry.note}</p>}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Interview History & Scheduled Rounds */}
          <div className="bg-white border border-neutral-200 rounded-2xl p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-bold text-[#111827]">Interview Schedule &amp; Preparation Notes</h2>
              <button
                type="button"
                onClick={() => setInterviewOpen(true)}
                className="px-3 py-1.5 rounded-xl bg-orange-50 hover:bg-orange-100 border border-orange-200 text-[#EA580C] text-xs font-bold inline-flex items-center gap-1 cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Schedule Interview</span>
              </button>
            </div>

            {(app.interviews || []).length === 0 ? (
              <div className="text-center py-8 bg-[#F8F9FA] border border-dashed border-neutral-300 rounded-xl space-y-1.5">
                <Calendar className="w-7 h-7 text-[#F97316] mx-auto" />
                <p className="text-xs font-semibold text-[#111827]">No interviews logged yet</p>
                <p className="text-[11px] text-[#6B7280]">
                  Add interview dates, meeting links, and prep checklists to receive automatic reminders.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {app.interviews.map((iv) => {
                  const meetHref = safeExternalUrl(iv.meeting_link);
                  return (
                    <div
                      key={iv.id}
                      className="bg-[#F8F9FA] border border-neutral-200 rounded-xl p-4 space-y-2.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="text-sm font-bold text-[#111827]">{iv.round_name}</div>
                          <div className="text-xs text-[#4B5563]">
                            {iv.interview_date} {iv.interview_time ? `• ${iv.interview_time}` : ''} •{' '}
                            {iv.location_or_mode}
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5">
                          <select
                            aria-label="Interview status"
                            value={iv.status}
                            onChange={(e) => handleToggleInterviewStatus(iv, e.target.value)}
                            className="bg-white border border-neutral-300 rounded-lg px-2 py-1 text-[11px] font-semibold text-[#111827]"
                          >
                            <option value="scheduled">Scheduled</option>
                            <option value="completed">Completed</option>
                            <option value="cancelled">Cancelled</option>
                          </select>
                          {meetHref && (
                            <a
                              href={meetHref}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="px-2.5 py-1 rounded-lg bg-[#F97316] text-white text-[11px] font-bold inline-flex items-center gap-1"
                            >
                              <span>Join Link</span>
                              <ExternalLink className="w-3 h-3" />
                            </a>
                          )}
                          <button
                            type="button"
                            onClick={() => handleDeleteInterview(iv.id)}
                            aria-label="Remove interview"
                            className="p-1.5 rounded-lg bg-red-50 text-red-600 cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>

                      {iv.prep_notes && (
                        <div className="bg-white border border-neutral-200 rounded-lg p-3 text-xs text-[#374151] whitespace-pre-line">
                          <span className="font-semibold text-[#111827] block mb-0.5">Prep Notes:</span>
                          {iv.prep_notes}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Right Col: Application Metadata & Follow-up Reminders */}
        <div className="space-y-6">
          {/* Application Details Card */}
          <div className="bg-[#F8F9FA] border border-neutral-200 rounded-2xl p-5 space-y-3.5">
            <h2 className="text-sm font-bold text-[#111827]">Application Details</h2>
            <div className="space-y-2.5 text-xs">
              <div className="bg-white border border-neutral-200 rounded-xl p-3">
                <div className="text-[11px] text-[#6B7280]">Resume Used</div>
                <div className="font-semibold text-[#111827] mt-0.5 flex items-center gap-1.5">
                  <FileText className="w-3.5 h-3.5 text-[#F97316]" />
                  <span>{app.resume_used || 'Not linked'}</span>
                </div>
              </div>

              <div className="bg-white border border-neutral-200 rounded-xl p-3">
                <div className="text-[11px] text-[#6B7280]">Personal Notes</div>
                <div className="text-[#374151] mt-0.5 whitespace-pre-line">
                  {app.notes || 'No personal notes added.'}
                </div>
              </div>

              <div className="bg-white border border-neutral-200 rounded-xl p-3">
                <div className="text-[11px] text-[#6B7280]">Job Description</div>
                <div className="text-[#374151] mt-0.5 whitespace-pre-line max-h-56 overflow-y-auto">
                  {app.job_description || 'No description saved.'}
                </div>
              </div>
            </div>
          </div>

          {/* Follow-up Reminders Card */}
          <div className="bg-[#F8F9FA] border border-neutral-200 rounded-2xl p-5 space-y-3.5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-bold text-[#111827]">Follow-Up Reminders</h2>
              <button
                type="button"
                onClick={() => setReminderOpen(true)}
                className="px-2.5 py-1 rounded-lg bg-[#F97316] text-white text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
              >
                <Plus className="w-3 h-3" />
                <span>Add</span>
              </button>
            </div>

            {(app.reminders || []).length === 0 ? (
              <p className="text-xs text-[#6B7280] py-4 text-center">
                No follow-up reminders yet.
              </p>
            ) : (
              <div className="space-y-2.5">
                {app.reminders.map((rem) => (
                  <div
                    key={rem.id}
                    className={`bg-white border border-neutral-200 rounded-xl p-3 space-y-1 ${
                      rem.is_completed ? 'opacity-65' : ''
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => handleToggleReminder(rem)}
                        className="flex items-start gap-2 text-left cursor-pointer"
                      >
                        <span
                          className={`mt-0.5 w-4 h-4 rounded border flex items-center justify-center shrink-0 ${
                            rem.is_completed
                              ? 'bg-emerald-500 border-emerald-600 text-white'
                              : 'bg-white border-neutral-300'
                          }`}
                        >
                          {rem.is_completed && <Check className="w-3 h-3" />}
                        </span>
                        <div>
                          <div
                            className={`text-xs font-bold ${
                              rem.is_completed ? 'line-through text-[#6B7280]' : 'text-[#111827]'
                            }`}
                          >
                            {rem.title}
                          </div>
                          <div className="text-[11px] text-[#4B5563]">
                            {rem.remind_date} {rem.remind_time ? `• ${rem.remind_time}` : ''}
                          </div>
                        </div>
                      </button>

                      <button
                        type="button"
                        onClick={() => handleDeleteReminder(rem.id)}
                        aria-label="Delete reminder"
                        className="text-red-500 hover:text-red-700 cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>

                    {rem.note && <p className="text-[11px] text-[#6B7280] pl-6">{rem.note}</p>}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Modals */}
      <ApplicationFormModal
        open={editOpen}
        onClose={() => setEditOpen(false)}
        application={app}
        resumes={resumes}
        onSaved={(updated) => {
          setApp(updated);
          showToast('Application details updated.');
        }}
      />

      <DeleteApplicationModal
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        application={app}
        onDeleted={() => {
          if (onNavigate) onNavigate('/applications');
        }}
      />

      <InterviewScheduleModal
        open={interviewOpen}
        onClose={() => setInterviewOpen(false)}
        applicationId={app.id}
        onUpdated={(updated) => {
          setApp(updated);
          showToast('Interview round scheduled and added to timeline.');
        }}
      />

      <ReminderModal
        open={reminderOpen}
        onClose={() => setReminderOpen(false)}
        applicationId={app.id}
        onUpdated={(updated) => {
          setApp(updated);
          showToast('Follow-up reminder saved.');
        }}
      />
    </motion.div>
  );
}
