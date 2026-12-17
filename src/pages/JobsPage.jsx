import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import {
  BriefcaseBusiness,
  Search,
  MapPin,
  Bookmark,
  ExternalLink,
  CheckCircle2,
  RefreshCw,
  Loader2,
  AlertCircle,
  SlidersHorizontal,
  Sparkles,
  ChevronDown,
  ChevronUp,
  ShieldCheck,
  Database,
} from 'lucide-react';
import { jobsApi } from '../services/careerApi';
import { safeExternalUrl } from '../utils/safeUrl';
import CareerPreferencesModal from '../components/jobs/CareerPreferencesModal';
import JobDetailsModal from '../components/jobs/JobDetailsModal';

const DISCOVERY_TABS = [
  { id: 'all', label: 'All Matched' },
  { id: 'jobs', label: 'Jobs' },
  { id: 'internships', label: 'Internships' },
  { id: 'high_match', label: 'High Match (70%+)' },
  { id: 'remote', label: 'Remote' },
  { id: 'fresher', label: 'Fresher-Friendly' },
  { id: 'recent', label: 'Recent (7d)' },
  { id: 'saved', label: 'Saved' },
  { id: 'applied', label: 'Applied' },
];

export default function JobsPage() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState('');
  const [syncNotice, setSyncNotice] = useState('');

  // Intelligence, Preferences & Sources
  const [intelligence, setIntelligence] = useState(null);
  const [preferences, setPreferences] = useState(null);
  const [sourcesStatus, setSourcesStatus] = useState([]);
  const [showIntelDetails, setShowIntelDetails] = useState(false);
  const [showSourcesPanel, setShowSourcesPanel] = useState(false);
  const [prefsModalOpen, setPrefsModalOpen] = useState(false);

  // Filters & Sorting
  const [activeTab, setActiveTab] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [locationFilter, setLocationFilter] = useState('');
  const [workMode, setWorkMode] = useState('all');
  const [experienceLevel, setExperienceLevel] = useState('all');
  const [skillFilter, setSkillFilter] = useState('');
  const [minMatch, setMinMatch] = useState(0);
  const [salaryOnly, setSalaryOnly] = useState(false);
  const [sortBy, setSortBy] = useState('match');
  const [showMoreFilters, setShowMoreFilters] = useState(false);

  const [selectedJob, setSelectedJob] = useState(null);
  const [busyJobId, setBusyJobId] = useState(null);
  const [campusDrives, setCampusDrives] = useState([]);
  const [campusInterviews, setCampusInterviews] = useState([]);
  const [busyDriveId, setBusyDriveId] = useState(null);

  const buildQueryParams = (autoSync = true) => {
    const params = {
      q: searchQuery.trim() || undefined,
      location: locationFilter.trim() || undefined,
      workMode: activeTab === 'remote' ? 'Remote' : workMode,
      experienceLevel,
      skill: skillFilter.trim() || undefined,
      minMatch: activeTab === 'high_match' ? Math.max(70, minMatch) : minMatch,
      salaryOnly,
      publishedWithinDays: activeTab === 'recent' ? 7 : undefined,
      fresherOnly: activeTab === 'fresher',
      jobType:
        activeTab === 'jobs'
          ? 'Full-Time'
          : activeTab === 'internships'
          ? 'Internship'
          : 'all',
      savedOnly: activeTab === 'saved',
      appliedOnly: activeTab === 'applied',
      sortBy,
      autoSync,
    };
    return params;
  };

  const loadJobs = async (autoSync = true) => {
    setLoading(true);
    setError('');
    try {
      const list = await jobsApi.listJobs(buildQueryParams(autoSync));
      setJobs(Array.isArray(list) ? list : []);
    } catch (err) {
      setError(err.message || 'Failed to load matched opportunities.');
    } finally {
      setLoading(false);
    }
  };

  const loadMetadata = async () => {
    try {
      const [intelRes, prefsRes, srcRes, drvRes, ivRes] = await Promise.allSettled([
        jobsApi.getIntelligence(),
        jobsApi.getPreferences(),
        jobsApi.getSourcesStatus(),
        jobsApi.getCampusDrives(),
        jobsApi.getCampusInterviews(),
      ]);
      if (intelRes.status === 'fulfilled') setIntelligence(intelRes.value);
      if (prefsRes.status === 'fulfilled') setPreferences(prefsRes.value);
      if (srcRes.status === 'fulfilled') setSourcesStatus(srcRes.value || []);
      if (drvRes.status === 'fulfilled') setCampusDrives(drvRes.value?.items || []);
      if (ivRes.status === 'fulfilled') setCampusInterviews(ivRes.value?.items || []);
    } catch {
      // non-fatal
    }
  };

  useEffect(() => {
    loadMetadata();
  }, []);

  useEffect(() => {
    loadJobs(true);
  }, [activeTab, workMode, experienceLevel, salaryOnly, sortBy]);

  const handleSyncLive = async () => {
    setSyncing(true);
    setError('');
    setSyncNotice('');
    try {
      const res = await jobsApi.syncLiveJobs();
      if (res.sources_status?.length) setSourcesStatus(res.sources_status);
      const dedupMsg = res.deduped_count > 0 ? `, merged ${res.deduped_count} duplicate(s)` : '';
      setSyncNotice(
        `Synced ${res.fetched_count} unique live opportunities (${res.upserted_count} new${dedupMsg}) from ${res.sources_succeeded.join(', ')}.`
      );
      await loadJobs(false);
    } catch (err) {
      setError(err.message || 'Could not sync live jobs.');
    } finally {
      setSyncing(false);
    }
  };

  const handleSavePreferences = async (payload) => {
    const updated = await jobsApi.updatePreferences(payload);
    setPreferences(updated);
    await loadMetadata();
    await loadJobs(false);
  };

  const handleToggleSave = async (job) => {
    setBusyJobId(job.id);
    try {
      if (job.is_saved) {
        await jobsApi.unsaveJob(job.id);
      } else {
        await jobsApi.saveJob(job.id);
      }
      setJobs((prev) =>
        prev.map((j) => (j.id === job.id ? { ...j, is_saved: !job.is_saved } : j))
      );
      if (selectedJob?.id === job.id) {
        setSelectedJob((prev) => (prev ? { ...prev, is_saved: !job.is_saved } : null));
      }
    } catch (err) {
      setError(err.message || 'Failed to update saved state.');
    } finally {
      setBusyJobId(null);
    }
  };

  const handleTrackApplication = async (job, statusVal = 'Applied', notesVal = '') => {
    setBusyJobId(job.id);
    try {
      await jobsApi.applyToJob(job.id, { status: statusVal, notes: notesVal });
      setJobs((prev) =>
        prev.map((j) =>
          j.id === job.id
            ? { ...j, is_applied: true, application_status: statusVal, application_notes: notesVal }
            : j
        )
      );
      if (selectedJob?.id === job.id) {
        setSelectedJob((prev) =>
          prev
            ? { ...prev, is_applied: true, application_status: statusVal, application_notes: notesVal }
            : null
        );
      }
    } catch (err) {
      setError(err.message || 'Failed to track application.');
    } finally {
      setBusyJobId(null);
    }
  };

  const handleUpdateApplication = async (job, statusVal, notesVal) => {
    setBusyJobId(job.id);
    try {
      await jobsApi.updateApplicationStatus(job.id, { status: statusVal, notes: notesVal });
      setJobs((prev) =>
        prev.map((j) =>
          j.id === job.id
            ? { ...j, application_status: statusVal, application_notes: notesVal }
            : j
        )
      );
      if (selectedJob?.id === job.id) {
        setSelectedJob((prev) =>
          prev ? { ...prev, application_status: statusVal, application_notes: notesVal } : null
        );
      }
    } catch (err) {
      setError(err.message || 'Failed to update application status.');
    } finally {
      setBusyJobId(null);
    }
  };

  const handleRegisterCampusDrive = async (drv) => {
    setBusyDriveId(drv.id);
    setError('');
    try {
      const res = await jobsApi.registerCampusDrive(drv.id, {});
      setCampusDrives((prev) =>
        prev.map((d) =>
          d.id === drv.id
            ? {
                ...d,
                is_registered: true,
                application_status: res.application_status || 'Submitted',
                current_round_name: res.current_round_name || 'Application Submitted',
                eligibility_status: res.eligibility_status || d.eligibility_status,
              }
            : d
        )
      );
      setSyncNotice(`Registered for campus drive: ${drv.company_name} — ${drv.job_role}.`);
    } catch (err) {
      setError(err.message || 'Unable to register for campus placement drive.');
    } finally {
      setBusyDriveId(null);
    }
  };

  const activeProvidersCount = sourcesStatus.filter((s) => s.status === 'available').length;

  return (
    <div className="space-y-5 sm:space-y-6">
      {/* Header */}
      <div className="rounded-2xl bg-[#151515] border border-[#262626] p-5 sm:p-7 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <span className="text-[11px] font-mono uppercase tracking-widest text-[#D6B46A]">
            PHASE 6 • VERIFIED JOB &amp; INTERNSHIP MATCHING
          </span>
          <h1 className="text-2xl sm:text-3xl font-bold text-white tracking-tight mt-1">
            Opportunities Matched to Your Profile
          </h1>
          <p className="text-xs sm:text-sm text-[#A0A0A0] mt-1">
            Discover jobs and internships selected using your resume and career preferences.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          <button
            type="button"
            onClick={() => onNavigate && onNavigate('/applications')}
            className="flex-1 sm:flex-initial px-4 py-3 rounded-xl bg-[#1C1C1C] hover:bg-[#252525] border border-[#333] text-xs font-semibold text-white inline-flex items-center justify-center gap-2 cursor-pointer"
          >
            <Briefcase className="w-4 h-4 text-[#D6B46A]" />
            <span>My Applications</span>
          </button>

          <button
            type="button"
            onClick={() => setPrefsModalOpen(true)}
            className="flex-1 sm:flex-initial px-4 py-3 rounded-xl bg-[#1C1C1C] hover:bg-[#252525] border border-[#333] text-xs font-semibold text-white inline-flex items-center justify-center gap-2 cursor-pointer"
          >
            <SlidersHorizontal className="w-4 h-4 text-[#D6B46A]" />
            <span>Career Preferences</span>
          </button>

          <button
            type="button"
            onClick={handleSyncLive}
            disabled={syncing}
            className="flex-1 sm:flex-initial px-4 py-3 rounded-xl bg-[#D6B46A] hover:bg-[#E4C680] text-black font-bold text-xs uppercase tracking-wider inline-flex items-center justify-center gap-2 cursor-pointer disabled:opacity-60"
          >
            <RefreshCw className={`w-4 h-4 ${syncing ? 'animate-spin' : ''}`} />
            <span>{syncing ? 'Syncing Real Feeds...' : 'Sync Live Jobs'}</span>
          </button>
        </div>
      </div>

      {/* Resume Intelligence & Real Data Sources Strip */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
        <div className="lg:col-span-8 rounded-2xl bg-[#191919] border border-[#262626] p-4 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <ShieldCheck className="w-4 h-4 text-[#D6B46A] shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-bold text-white truncate">
                  {intelligence?.resume_title
                    ? `Matching Resume: ${intelligence.resume_title}`
                    : 'Profile-Based Matching'}
                  {intelligence?.is_approved_resume && (
                    <span className="ml-2 text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                      Approved
                    </span>
                  )}
                </div>
                <p className="text-[11px] text-[#A0A0A0] truncate">
                  {intelligence?.notice || 'Analyzing your verified resume signals...'}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setShowIntelDetails((v) => !v)}
              className="text-[11px] font-semibold text-[#D6B46A] inline-flex items-center gap-1 shrink-0 cursor-pointer"
            >
              <span>Signals</span>
              {showIntelDetails ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>

          {showIntelDetails && intelligence && (
            <div className="pt-2.5 border-t border-[#262626] space-y-2.5 text-xs">
              <div className="flex flex-wrap gap-2 text-[11px]">
                <span className="px-2 py-0.5 rounded bg-[#141414] border border-[#2C2C2C] text-white">
                  Level: <strong className="text-[#D6B46A]">{intelligence.candidate_level}</strong>
                </span>
                <span className="px-2 py-0.5 rounded bg-[#141414] border border-[#2C2C2C] text-white">
                  Verified Skills: <strong>{intelligence.skills?.all_verified_skills?.length || 0}</strong>
                </span>
                <span className="px-2 py-0.5 rounded bg-[#141414] border border-[#2C2C2C] text-white">
                  Projects: <strong>{intelligence.projects?.length || 0}</strong>
                </span>
                <span className="px-2 py-0.5 rounded bg-[#141414] border border-[#2C2C2C] text-white">
                  Internships: <strong>{intelligence.internships_count || 0}</strong>
                </span>
              </div>
              {intelligence.skills?.all_verified_skills?.length > 0 && (
                <div>
                  <span className="text-[10px] font-mono uppercase text-[#8E8E8E] block mb-1">
                    Verified Resume Skills (Never fabricated from JDs)
                  </span>
                  <div className="flex flex-wrap gap-1">
                    {intelligence.skills.all_verified_skills.slice(0, 18).map((s) => (
                      <span
                        key={s}
                        className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#121212] border border-[#2A2A2A] text-[#D4D4D4]"
                      >
                        {s}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {intelligence.inferred_interests?.length > 0 && (
                <div>
                  <span className="text-[10px] font-mono uppercase text-[#8E8E8E] block mb-1">
                    Target Interests (Kept separate from verified skills)
                  </span>
                  <div className="flex flex-wrap gap-1">
                    {intelligence.inferred_interests.map((it) => (
                      <span
                        key={it}
                        className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#26231C] border border-[#D6B46A]/35 text-[#D6B46A]"
                      >
                        {it}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="lg:col-span-4 rounded-2xl bg-[#191919] border border-[#262626] p-4 flex flex-col justify-between gap-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-bold text-white">
              <Database className="w-4 h-4 text-[#D6B46A]" />
              <span>Real Job Providers</span>
            </div>
            <button
              type="button"
              onClick={() => setShowSourcesPanel((v) => !v)}
              className="text-[11px] font-mono text-[#D6B46A] cursor-pointer hover:underline"
            >
              {activeProvidersCount}/{sourcesStatus.length || 5} Active
            </button>
          </div>
          <p className="text-[11px] text-[#A0A0A0]">
            No mock data. Normalized &amp; deduplicated across verified APIs.
          </p>
          {showSourcesPanel && (
            <div className="pt-2 border-t border-[#262626] space-y-1.5">
              {sourcesStatus.map((src) => (
                <div key={src.provider} className="text-[11px] flex items-center justify-between gap-2">
                  <span className="text-white font-medium">{src.provider}</span>
                  <span
                    className={`font-mono text-[10px] px-1.5 py-0.5 rounded ${
                      src.status === 'available'
                        ? 'bg-emerald-500/15 text-emerald-300'
                        : src.status === 'unconfigured'
                        ? 'bg-neutral-800 text-neutral-400'
                        : 'bg-red-500/15 text-red-300'
                    }`}
                    title={src.message}
                  >
                    {src.status === 'unconfigured' ? 'Key Needed' : src.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {syncNotice && (
        <div className="p-3.5 rounded-xl bg-[#131C14] border border-emerald-500/40 text-emerald-300 text-xs">
          {syncNotice}
        </div>
      )}

      {campusDrives.length > 0 && (
        <div className="rounded-2xl bg-[#161616] border border-[#D6B46A]/35 p-4 sm:p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-[10px] font-mono uppercase tracking-wider text-[#D6B46A]">
                CAMPUS PLACEMENT DRIVES
              </span>
              <h2 className="text-sm sm:text-base font-bold text-white">
                Published College Drives ({campusDrives.length})
              </h2>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {campusDrives.map((drv) => (
              <div
                key={drv.id}
                className="rounded-xl bg-[#101010] border border-[#262626] p-3.5 flex flex-col justify-between gap-3"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold text-white">{drv.drive_title}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#D6B46A]/15 text-[#D6B46A] border border-[#D6B46A]/35 font-semibold">
                      {drv.status}
                    </span>
                  </div>
                  <div className="text-[11px] text-[#A0A0A0]">
                    {drv.company_name} • {drv.job_role} • {drv.salary_package || 'Package TBD'}
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-[10px] pt-1">
                    <span className="px-2 py-0.5 rounded bg-[#1A1A1A] border border-[#2E2E2E] text-[#D4D4D4]">
                      Eligibility: {drv.eligibility_status}
                    </span>
                    {drv.registration_deadline && (
                      <span className="text-[#8E8E8E]">Deadline: {drv.registration_deadline}</span>
                    )}
                  </div>
                </div>
                <div className="flex items-center justify-between gap-2 pt-2 border-t border-[#222222]">
                  {drv.is_registered ? (
                    <span className="text-[11px] text-emerald-400 font-semibold inline-flex items-center gap-1">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      {drv.application_status} ({drv.current_round_name})
                    </span>
                  ) : (
                    <button
                      type="button"
                      disabled={busyDriveId === drv.id}
                      onClick={() => handleRegisterCampusDrive(drv)}
                      className="px-3.5 py-1.5 rounded-lg bg-[#D6B46A] hover:bg-[#E4C680] text-black text-xs font-bold cursor-pointer disabled:opacity-50"
                    >
                      {busyDriveId === drv.id ? 'Registering...' : 'Register for Drive'}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {campusInterviews.length > 0 && (
        <div className="rounded-2xl bg-[#161616] border border-[#D6B46A]/35 p-4 sm:p-5 space-y-3">
          <div>
            <span className="text-[10px] font-mono uppercase tracking-wider text-[#D6B46A]">
              SCHEDULED CAMPUS INTERVIEWS
            </span>
            <h2 className="text-sm sm:text-base font-bold text-white">
              Your Assigned Interviews ({campusInterviews.length})
            </h2>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {campusInterviews.map((iv) => {
              const link = safeExternalUrl(iv.meeting_link);
              return (
                <div
                  key={iv.id}
                  className="rounded-xl bg-[#101010] border border-[#262626] p-3.5 flex flex-col justify-between gap-2.5"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-bold text-white">{iv.interview_title}</span>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#D6B46A]/15 text-[#D6B46A] border border-[#D6B46A]/35 font-semibold">
                        {iv.status}
                      </span>
                    </div>
                    <div className="text-[11px] text-[#A0A0A0]">
                      {iv.company_name} • {iv.job_role} • {iv.interview_round}
                    </div>
                    <div className="text-[11px] text-[#D4D4D4]">
                      {iv.interview_date} ({iv.start_time} – {iv.end_time}) • {iv.interview_mode}
                      {iv.interview_venue ? ` • ${iv.interview_venue}` : ''}
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-[10px] pt-1">
                      <span className="px-2 py-0.5 rounded bg-[#1A1A1A] border border-[#2E2E2E] text-[#D4D4D4]">
                        Attendance: {iv.attendance_status}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-[#1A1A1A] border border-[#2E2E2E] text-[#D6B46A]">
                        Outcome: {iv.result_status}
                      </span>
                    </div>
                    {iv.instructions && (
                      <p className="text-[10px] text-[#9A9A9A] pt-1">Note: {iv.instructions}</p>
                    )}
                    {iv.results_published && iv.result_remarks && (
                      <p className="text-[10px] text-emerald-300 pt-0.5">Remarks: {iv.result_remarks}</p>
                    )}
                    {Array.isArray(iv.published_feedback) && iv.published_feedback.length > 0 && (
                      <div className="mt-1.5 p-2 rounded-lg bg-[#161616] border border-[#2A2A2A] text-[10px] text-[#C4C4C4] space-y-0.5">
                        {iv.published_feedback.map((fb, idx) => (
                          <div key={idx}>
                            <strong className="text-white">{fb.interviewer_name}:</strong> {fb.average_score}/5 ({fb.final_recommendation})
                            {fb.improvement_suggestions ? ` — ${fb.improvement_suggestions}` : ''}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  {link && (
                    <div className="pt-2 border-t border-[#222222]">
                      <a
                        href={link}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#D6B46A] hover:bg-[#E4C680] text-black text-xs font-bold"
                      >
                        Join Interview <ExternalLink className="w-3 h-3" />
                      </a>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {error && (
        <div className="p-4 rounded-xl bg-[#1C1212] border border-red-500/40 text-red-200 text-xs flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-red-400 shrink-0" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={() => loadJobs(false)}
            className="px-3 py-1 rounded-lg bg-[#2A1818] text-white text-xs cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* Curated Discovery Tabs */}
      <div className="flex items-center gap-1.5 overflow-x-auto pb-1 no-scrollbar">
        {DISCOVERY_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`px-3 py-2 rounded-xl text-xs font-semibold whitespace-nowrap cursor-pointer transition-colors ${
              activeTab === tab.id
                ? 'bg-[#D6B46A] text-black'
                : 'bg-[#191919] text-[#A0A0A0] hover:text-white border border-[#262626]'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Search, Filters & Sorting */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          loadJobs(false);
        }}
        className="rounded-2xl bg-[#191919] border border-[#262626] p-4 sm:p-5 space-y-3.5"
      >
        <div className="grid grid-cols-1 sm:grid-cols-12 gap-3">
          <div className="relative sm:col-span-5">
            <Search className="w-4 h-4 text-[#A0A0A0] absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Role, company, or keyword..."
              className="w-full bg-[#0B0B0B] border border-[#262626] focus:border-[#D6B46A] rounded-xl pl-10 pr-3 py-2.5 text-sm text-white outline-none"
            />
          </div>

          <div className="relative sm:col-span-3">
            <MapPin className="w-4 h-4 text-[#A0A0A0] absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={locationFilter}
              onChange={(e) => setLocationFilter(e.target.value)}
              placeholder="Location (Bengaluru, Remote...)"
              className="w-full bg-[#0B0B0B] border border-[#262626] focus:border-[#D6B46A] rounded-xl pl-10 pr-3 py-2.5 text-sm text-white outline-none"
            />
          </div>

          <div className="sm:col-span-2">
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="w-full bg-[#0B0B0B] border border-[#262626] focus:border-[#D6B46A] rounded-xl px-3 py-2.5 text-xs text-white outline-none h-full"
            >
              <option value="match">Sort: Highest Match</option>
              <option value="newest">Sort: Newest</option>
              <option value="relevance">Sort: Most Relevant</option>
              <option value="salary">Sort: Salary / Stipend</option>
            </select>
          </div>

          <button
            type="submit"
            className="sm:col-span-2 py-2.5 px-4 rounded-xl bg-[#151515] hover:bg-[#222222] border border-[#D6B46A]/40 text-xs font-bold text-[#D6B46A] uppercase cursor-pointer"
          >
            Apply Filters
          </button>
        </div>

        {/* Work Mode & Advanced Filter Toggle */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <div className="flex flex-wrap gap-1.5">
            {['all', 'Remote', 'Hybrid', 'On-site'].map((wm) => (
              <button
                key={wm}
                type="button"
                onClick={() => setWorkMode(wm)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-mono cursor-pointer transition-colors ${
                  workMode === wm
                    ? 'bg-[#26231C] border border-[#D6B46A]/50 text-[#D6B46A]'
                    : 'bg-[#151515] text-[#A0A0A0] border border-[#262626]'
                }`}
              >
                {wm === 'all' ? 'All Modes' : wm}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => setShowMoreFilters((v) => !v)}
            className="text-xs font-semibold text-[#A0A0A0] hover:text-white inline-flex items-center gap-1 cursor-pointer"
          >
            <span>More Filters</span>
            {showMoreFilters ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>
        </div>

        {showMoreFilters && (
          <div className="pt-3 border-t border-[#262626] grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <label className="block text-[10px] font-mono uppercase text-[#8E8E8E] mb-1">
                Experience Level
              </label>
              <select
                value={experienceLevel}
                onChange={(e) => setExperienceLevel(e.target.value)}
                className="w-full bg-[#0B0B0B] border border-[#262626] rounded-xl px-3 py-2 text-xs text-white outline-none"
              >
                <option value="all">All Levels</option>
                <option value="Fresher">Fresher / Student</option>
                <option value="Entry-level">Entry-level</option>
                <option value="Mid-level">Mid-level</option>
                <option value="Senior">Senior</option>
              </select>
            </div>

            <div>
              <label className="block text-[10px] font-mono uppercase text-[#8E8E8E] mb-1">
                Required Skill
              </label>
              <input
                type="text"
                value={skillFilter}
                onChange={(e) => setSkillFilter(e.target.value)}
                placeholder="e.g. Python, React, SQL"
                className="w-full bg-[#0B0B0B] border border-[#262626] rounded-xl px-3 py-2 text-xs text-white outline-none"
              />
            </div>

            <div>
              <label className="block text-[10px] font-mono uppercase text-[#8E8E8E] mb-1">
                Min Match Score: {minMatch}%
              </label>
              <input
                type="range"
                min={0}
                max={90}
                step={5}
                value={minMatch}
                onChange={(e) => setMinMatch(Number(e.target.value))}
                className="w-full accent-[#D6B46A] mt-1.5"
              />
            </div>

            <label className="flex items-center gap-2 p-2.5 rounded-xl bg-[#141414] border border-[#262626] cursor-pointer self-end">
              <input
                type="checkbox"
                checked={salaryOnly}
                onChange={(e) => setSalaryOnly(e.target.checked)}
                className="accent-[#D6B46A] w-4 h-4"
              />
              <span className="text-xs text-[#D4D4D4]">Disclosed Salary Only</span>
            </label>
          </div>
        )}
      </form>

      {/* Listings */}
      {loading ? (
        <div className="py-16 text-center space-y-3">
          <Loader2 className="w-7 h-7 animate-spin text-[#D6B46A] mx-auto" />
          <p className="text-xs font-mono text-[#A0A0A0]">
            Matching verified openings against your resume...
          </p>
        </div>
      ) : jobs.length === 0 ? (
        <div className="rounded-2xl bg-[#191919] border border-[#262626] p-10 text-center space-y-3">
          <BriefcaseBusiness className="w-8 h-8 text-[#D6B46A] mx-auto" />
          <h3 className="text-sm font-bold text-white">No matching opportunities found</h3>
          <p className="text-xs text-[#A0A0A0] max-w-md mx-auto">
            Adjust your filters or click &ldquo;Sync Live Jobs&rdquo; to fetch real verified openings
            from Remotive, Arbeitnow, The Muse, and configured regional APIs.
          </p>
        </div>
      ) : (
        <div className="space-y-3.5">
          {jobs.map((job) => (
            <motion.div
              key={job.id}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              className="rounded-2xl bg-[#191919] border border-[#262626] hover:border-[#D6B46A]/45 p-5 space-y-3.5 transition-colors"
            >
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                <div className="space-y-1.5 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-base font-bold text-white">{job.title}</h2>
                    <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-[#151515] border border-[#262626] text-[#D6B46A]">
                      {job.job_type}
                    </span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#151515] border border-[#262626] text-[#A0A0A0]">
                      {job.work_mode}
                    </span>
                    {job.fresher_friendly && (
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 border border-emerald-500/30 text-emerald-300">
                        Fresher Friendly
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-[#A0A0A0]">
                    <strong className="text-white">{job.company_name}</strong> • {job.location} •{' '}
                    <span className={job.salary ? 'text-[#D6B46A]' : 'text-[#888]'}>
                      {job.salary_display || job.salary || 'Not disclosed'}
                    </span>
                  </p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  {typeof job.match_percentage === 'number' && (
                    <span className="text-xs font-mono font-bold px-3 py-1.5 rounded-xl bg-[#151515] border border-[#D6B46A]/45 text-[#D6B46A] inline-flex items-center gap-1">
                      <Sparkles className="w-3 h-3" /> {job.match_percentage}% Match
                    </span>
                  )}
                  <button
                    type="button"
                    disabled={busyJobId === job.id}
                    onClick={() => handleToggleSave(job)}
                    className={`p-2 rounded-xl border cursor-pointer ${
                      job.is_saved
                        ? 'bg-[#26231C] border-[#D6B46A]/50 text-[#D6B46A]'
                        : 'bg-[#151515] border-[#262626] text-[#A0A0A0] hover:text-white'
                    }`}
                    title={job.is_saved ? 'Remove from saved' : 'Save job'}
                  >
                    <Bookmark className="w-4 h-4" fill={job.is_saved ? 'currentColor' : 'none'} />
                  </button>
                </div>
              </div>

              {/* Compact 5-Category Score Pill Summary */}
              {job.score_breakdown?.length > 0 && (
                <div className="flex flex-wrap gap-1.5 text-[10px] font-mono text-[#A0A0A0]">
                  {job.score_breakdown.map((cat) => (
                    <span
                      key={cat.key}
                      className="px-2 py-0.5 rounded bg-[#141414] border border-[#242424]"
                    >
                      {cat.label}: <span className="text-white">{cat.score}/{cat.max_score}</span>
                    </span>
                  ))}
                </div>
              )}

              {/* Verified Matching & Missing Skills */}
              {job.skills_required?.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {job.skills_required.map((sk) => {
                    const isMatched = job.matched_skills?.includes(sk);
                    return (
                      <span
                        key={sk}
                        className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
                          isMatched
                            ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                            : 'bg-[#151515] border-[#262626] text-[#A0A0A0]'
                        }`}
                      >
                        {sk}
                      </span>
                    );
                  })}
                </div>
              )}

              {/* Footer */}
              <div className="pt-2.5 border-t border-[#262626] flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono text-[#A0A0A0]">
                  <span>
                    Source: {(job.sources?.length ? job.sources : [job.source]).join(' + ')}
                  </span>
                  {job.experience_requirements !== 'Not disclosed' && (
                    <span>• {job.experience_requirements}</span>
                  )}
                  {job.is_applied && (
                    <span className="inline-flex items-center gap-1 text-emerald-400">
                      <CheckCircle2 className="w-3.5 h-3.5" /> {job.application_status || 'Applied'}
                    </span>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
                  <button
                    type="button"
                    onClick={() => setSelectedJob(job)}
                    className="flex-1 sm:flex-initial px-3.5 py-2 rounded-xl bg-[#151515] hover:bg-[#222222] border border-[#262626] text-xs font-semibold text-white cursor-pointer"
                  >
                    Match Details
                  </button>
                  {!job.is_applied && (
                    <button
                      type="button"
                      disabled={busyJobId === job.id}
                      onClick={() => handleTrackApplication(job)}
                      className="flex-1 sm:flex-initial px-3.5 py-2 rounded-xl bg-[#26231C] border border-[#D6B46A]/40 text-xs font-semibold text-[#D6B46A] cursor-pointer"
                    >
                      Mark Applied
                    </button>
                  )}
                  {safeExternalUrl(job.external_url) && (
                    <a
                      href={safeExternalUrl(job.external_url)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex-1 sm:flex-initial px-4 py-2 rounded-xl bg-[#D6B46A] hover:bg-[#E4C680] text-black font-bold text-xs inline-flex items-center justify-center gap-1.5"
                    >
                      <span>Apply</span>
                      <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                  )}
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      )}

      {/* Career Preferences Modal */}
      {preferences && (
        <CareerPreferencesModal
          isOpen={prefsModalOpen}
          onClose={() => setPrefsModalOpen(false)}
          initialPreferences={preferences}
          onSave={handleSavePreferences}
        />
      )}

      {/* Full Job Details & Match Analysis Modal */}
      <JobDetailsModal
        job={selectedJob}
        onClose={() => setSelectedJob(null)}
        onToggleSave={handleToggleSave}
        onTrackApplication={handleTrackApplication}
        onUpdateApplication={handleUpdateApplication}
        busyJobId={busyJobId}
      />
    </div>
  );
}
