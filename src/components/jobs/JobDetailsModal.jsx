import React, { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  X,
  ExternalLink,
  ArrowUpRight,
  CheckCircle2,
  AlertTriangle,
  Sparkles,
  Bookmark,
  GraduationCap,
  Briefcase,
  FolderGit2,
  Calendar,
  MapPin,
  ShieldCheck,
  Loader2,
  Info,
} from 'lucide-react';
import { jobsApi } from '../../services/careerApi';
import { safeExternalUrl } from '../../utils/safeUrl';

function formatDate(iso) {
  if (!iso) return 'Not disclosed';
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
  } catch {
    return iso;
  }
}

export default function JobDetailsModal({
  job,
  onClose,
  onToggleSave,
  onTrackApplication,
  onUpdateApplication,
  busyJobId,
}) {
  const [aiAnalysis, setAiAnalysis] = useState(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState('');
  const [notes, setNotes] = useState(job?.application_notes || '');
  const [appStatus, setAppStatus] = useState(job?.application_status || 'Applied');

  useEffect(() => {
    setAiAnalysis(null);
    setAiError('');
    setNotes(job?.application_notes || '');
    setAppStatus(job?.application_status || 'Applied');
  }, [job?.id]);

  useEffect(() => {
    if (!job) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [job, onClose]);

  if (!job) return null;

  const safeOriginalUrl = safeExternalUrl(job.original_listing_url);
  const safeExternalApplyUrl = safeExternalUrl(job.external_url);

  const handleRunAI = async () => {
    setAiLoading(true);
    setAiError('');
    try {
      const res = await jobsApi.analyzeJobWithAI(job.id);
      setAiAnalysis(res);
    } catch (err) {
      setAiError(err.message || 'Could not run AI analysis right now.');
    } finally {
      setAiLoading(false);
    }
  };

  const breakdown = job.score_breakdown || [];
  const explanation = job.match_explanation;

  return (
    <AnimatePresence>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={job.title}
        className="fixed inset-0 z-50 flex items-end sm:items-center justify-center sm:p-4 bg-black/85 backdrop-blur-xs"
      >
        <motion.div
          initial={{ opacity: 0, y: 24, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 24, scale: 0.98 }}
          className="w-full sm:max-w-3xl bg-[#141414] border border-[#292929] rounded-t-2xl sm:rounded-2xl max-h-[92vh] overflow-y-auto"
        >
          {/* Sticky Top Bar */}
          <div className="sticky top-0 z-10 bg-[#141414]/95 backdrop-blur-xs border-b border-[#262626] p-4 sm:p-6 flex items-start justify-between gap-3">
            <div className="flex items-start gap-3 min-w-0">
              {job.company_logo && (
                <img
                  src={job.company_logo}
                  alt={job.company_name}
                  className="w-11 h-11 rounded-xl object-contain bg-white p-1 shrink-0"
                />
              )}
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg sm:text-xl font-bold text-white leading-tight">
                    {job.title}
                  </h2>
                  {job.fresher_friendly && (
                    <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/40 text-emerald-300">
                      Fresher Friendly
                    </span>
                  )}
                </div>
                <p className="text-xs sm:text-sm text-[#D6B46A] font-medium mt-0.5">
                  {job.company_name}
                </p>
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[#A0A0A0] mt-1">
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="w-3 h-3 text-[#D6B46A]" /> {job.location}
                  </span>
                  <span>• {job.work_mode}</span>
                  <span>• {job.job_type}</span>
                </div>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                disabled={busyJobId === job.id}
                onClick={() => onToggleSave(job)}
                className={`p-2 rounded-xl border cursor-pointer ${
                  job.is_saved
                    ? 'bg-[#26231C] border-[#D6B46A]/50 text-[#D6B46A]'
                    : 'bg-[#1A1A1A] border-[#262626] text-[#A0A0A0] hover:text-white'
                }`}
                title={job.is_saved ? 'Remove bookmark' : 'Save opportunity'}
              >
                <Bookmark className="w-4 h-4" fill={job.is_saved ? 'currentColor' : 'none'} />
              </button>
              <button
                type="button"
                onClick={onClose}
                className="p-2 rounded-xl bg-[#1A1A1A] border border-[#262626] text-[#A0A0A0] hover:text-white cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="p-4 sm:p-6 space-y-5">
            {/* Key Metadata Grid */}
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
              <div className="p-3 rounded-xl bg-[#191919] border border-[#262626]">
                <div className="text-[10px] font-mono uppercase text-[#8E8E8E]">Salary / Stipend</div>
                <div className="font-semibold text-white mt-0.5 truncate">
                  {job.salary_display || job.salary || 'Not disclosed'}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-[#191919] border border-[#262626]">
                <div className="text-[10px] font-mono uppercase text-[#8E8E8E]">Experience Req.</div>
                <div className="font-semibold text-white mt-0.5 truncate">
                  {job.experience_requirements || 'Not disclosed'}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-[#191919] border border-[#262626]">
                <div className="text-[10px] font-mono uppercase text-[#8E8E8E]">Education Req.</div>
                <div className="font-semibold text-white mt-0.5 truncate">
                  {job.education_requirements || 'Not disclosed'}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-[#191919] border border-[#262626]">
                <div className="text-[10px] font-mono uppercase text-[#8E8E8E] flex items-center gap-1">
                  <Calendar className="w-3 h-3" /> Published
                </div>
                <div className="text-white mt-0.5">{formatDate(job.posted_at)}</div>
              </div>
              <div className="p-3 rounded-xl bg-[#191919] border border-[#262626]">
                <div className="text-[10px] font-mono uppercase text-[#8E8E8E]">Deadline</div>
                <div className="text-white mt-0.5">
                  {job.expiry_date ? formatDate(job.expiry_date) : 'Not disclosed'}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-[#191919] border border-[#262626]">
                <div className="text-[10px] font-mono uppercase text-[#8E8E8E]">Source Verified</div>
                <div className="text-[#D6B46A] mt-0.5 truncate">
                  {(job.sources?.length ? job.sources : [job.source]).join(', ')} •{' '}
                  {formatDate(job.last_verified_at)}
                </div>
              </div>
            </div>

            {/* Your Match Analysis Panel */}
            <div className="rounded-2xl bg-[#181818] border border-[#D6B46A]/35 p-4 sm:p-5 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#262626] pb-3.5">
                <div>
                  <span className="text-[10px] font-mono uppercase tracking-wider text-[#D6B46A]">
                    Your Match Analysis
                  </span>
                  <h3 className="text-base font-bold text-white mt-0.5">
                    Job Match: {typeof job.match_percentage === 'number' ? `${job.match_percentage}%` : '--'}
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={handleRunAI}
                  disabled={aiLoading}
                  className="px-3.5 py-2 rounded-xl bg-[#26231C] hover:bg-[#322D22] border border-[#D6B46A]/45 text-xs font-semibold text-[#D6B46A] inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-60"
                >
                  {aiLoading ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="w-3.5 h-3.5" />
                  )}
                  <span>{aiLoading ? 'Analyzing...' : 'Deep AI Fit Analysis'}</span>
                </button>
              </div>

              {/* 5-Category Transparent Score Breakdown */}
              {breakdown.length > 0 && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {breakdown.map((cat) => {
                    const pct = cat.max_score > 0 ? Math.round((cat.score / cat.max_score) * 100) : 0;
                    return (
                      <div
                        key={cat.key}
                        className="p-3 rounded-xl bg-[#121212] border border-[#242424] space-y-1.5"
                      >
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-semibold text-white">{cat.label}</span>
                          <span className="font-mono font-bold text-[#D6B46A]">
                            {cat.score}/{cat.max_score}
                          </span>
                        </div>
                        <div className="w-full h-1.5 rounded-full bg-[#242424] overflow-hidden">
                          <div
                            className="h-full rounded-full bg-[#D6B46A]"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        {cat.reason && (
                          <p className="text-[11px] text-[#9A9A9A] leading-snug">{cat.reason}</p>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Matching vs Missing Skills */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="p-3 rounded-xl bg-[#121914] border border-emerald-500/25 space-y-2">
                  <div className="text-[11px] font-semibold text-emerald-300 flex items-center gap-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Verified Matching Skills ({job.matched_skills?.length || 0})
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {job.matched_skills?.length ? (
                      job.matched_skills.map((sk) => (
                        <span
                          key={sk}
                          className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/35 text-emerald-200"
                        >
                          {sk}
                        </span>
                      ))
                    ) : (
                      <span className="text-[11px] text-[#9A9A9A]">No matching tags extracted.</span>
                    )}
                  </div>
                </div>

                <div className="p-3 rounded-xl bg-[#1D1513] border border-amber-500/25 space-y-2">
                  <div className="text-[11px] font-semibold text-amber-300 flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5" /> Missing / Unverified Skills ({job.missing_skills?.length || 0})
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {job.missing_skills?.length ? (
                      job.missing_skills.map((sk) => (
                        <span
                          key={sk}
                          className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/10 border border-amber-500/30 text-amber-200"
                        >
                          {sk}
                        </span>
                      ))
                    ) : (
                      <span className="text-[11px] text-emerald-300">
                        All extracted required skills verified on your resume!
                      </span>
                    )}
                  </div>
                </div>
              </div>

              {/* Relevant Projects, Education & Experience Notes */}
              {explanation && (
                <div className="space-y-3 text-xs">
                  {explanation.relevant_projects?.length > 0 && (
                    <div className="flex items-start gap-2 text-[#D4D4D4]">
                      <FolderGit2 className="w-4 h-4 text-[#D6B46A] shrink-0 mt-0.5" />
                      <div>
                        <span className="font-semibold text-white">Relevant Projects: </span>
                        {explanation.relevant_projects.join(', ')}
                      </div>
                    </div>
                  )}

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-[11px]">
                    <div className="p-2.5 rounded-xl bg-[#121212] border border-[#242424] flex items-start gap-2">
                      <GraduationCap className="w-4 h-4 text-[#D6B46A] shrink-0 mt-0.5" />
                      <div>
                        <div className="font-semibold text-white">Education Match</div>
                        <div className="text-[#A0A0A0]">{explanation.education_compatibility}</div>
                      </div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-[#121212] border border-[#242424] flex items-start gap-2">
                      <Briefcase className="w-4 h-4 text-[#D6B46A] shrink-0 mt-0.5" />
                      <div>
                        <div className="font-semibold text-white">Experience Compatibility</div>
                        <div className="text-[#A0A0A0]">{explanation.experience_compatibility}</div>
                      </div>
                    </div>
                  </div>

                  {explanation.why_matches?.length > 0 && (
                    <div className="space-y-1">
                      <div className="text-[11px] font-semibold text-white">Why This Matches You</div>
                      <ul className="list-disc pl-4 space-y-0.5 text-[11px] text-[#BDBDBD]">
                        {explanation.why_matches.map((line, i) => (
                          <li key={i}>{line}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {explanation.missing_requirements?.length > 0 && (
                    <div className="space-y-1">
                      <div className="text-[11px] font-semibold text-amber-300">
                        Missing Requirements / Gaps
                      </div>
                      <ul className="list-disc pl-4 space-y-0.5 text-[11px] text-amber-200/85">
                        {explanation.missing_requirements.map((line, i) => (
                          <li key={i}>{line}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {explanation.recommendations?.length > 0 && (
                    <div className="space-y-1">
                      <div className="text-[11px] font-semibold text-[#D6B46A]">
                        Verified Preparation Recommendations
                      </div>
                      <ul className="list-disc pl-4 space-y-0.5 text-[11px] text-[#CFCFCF]">
                        {explanation.recommendations.map((line, i) => (
                          <li key={i}>{line}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}

              {/* On-Demand Deep AI Analysis Output */}
              {aiError && (
                <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-200">
                  {aiError}
                </div>
              )}
              {aiAnalysis && (
                <div className="p-3.5 rounded-xl bg-[#121212] border border-[#D6B46A]/40 space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-[#D6B46A] flex items-center gap-1.5">
                      <ShieldCheck className="w-4 h-4" /> AI Semantic Comparison
                    </span>
                    <span className="text-[10px] font-mono text-[#8E8E8E]">
                      {aiAnalysis.provider_used}
                    </span>
                  </div>
                  <p className="text-[#D4D4D4] leading-relaxed">{aiAnalysis.semantic_fit_summary}</p>
                  {aiAnalysis.aligned_project_highlights?.length > 0 && (
                    <div>
                      <div className="font-semibold text-white text-[11px]">Project Highlights:</div>
                      <ul className="list-disc pl-4 text-[11px] text-[#BDBDBD]">
                        {aiAnalysis.aligned_project_highlights.map((x, idx) => (
                          <li key={idx}>{x}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {aiAnalysis.application_tips?.length > 0 && (
                    <div>
                      <div className="font-semibold text-white text-[11px]">Application Tips:</div>
                      <ul className="list-disc pl-4 text-[11px] text-[#BDBDBD]">
                        {aiAnalysis.application_tips.map((x, idx) => (
                          <li key={idx}>{x}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}

              <p className="text-[10px] text-[#8A8A8A] flex items-start gap-1.5 pt-1">
                <Info className="w-3.5 h-3.5 shrink-0 mt-0.5 text-[#D6B46A]" />
                <span>
                  {explanation?.disclaimer ||
                    'Match score is a compatibility estimate based on your verified resume and does not guarantee shortlisting or employment.'}
                </span>
              </p>
            </div>

            {/* Required & Preferred Skills */}
            {(job.skills_required?.length > 0 || job.preferred_skills?.length > 0) && (
              <div className="space-y-2">
                {job.skills_required?.length > 0 && (
                  <div>
                    <div className="text-xs font-semibold text-white mb-1.5">Required Skills</div>
                    <div className="flex flex-wrap gap-1.5">
                      {job.skills_required.map((sk) => (
                        <span
                          key={sk}
                          className="text-[11px] font-mono px-2.5 py-1 rounded-lg bg-[#1C1C1C] border border-[#2C2C2C] text-[#D4D4D4]"
                        >
                          {sk}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
                {job.preferred_skills?.length > 0 && (
                  <div>
                    <div className="text-xs font-semibold text-[#A0A0A0] mb-1.5">
                      Preferred / Nice to Have
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {job.preferred_skills.map((sk) => (
                        <span
                          key={sk}
                          className="text-[11px] font-mono px-2.5 py-1 rounded-lg bg-[#161616] border border-[#262626] text-[#9A9A9A]"
                        >
                          {sk}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Full Job Description */}
            <div className="space-y-1.5">
              <h4 className="text-xs font-mono uppercase tracking-wider text-[#A0A0A0]">
                Job Description
              </h4>
              <div className="p-4 rounded-xl bg-[#101010] border border-[#242424] text-xs text-[#C6C6C6] leading-relaxed whitespace-pre-wrap">
                {job.description || 'No additional description provided by source.'}
              </div>
            </div>

            {/* Application Tracking Controls */}
            <div className="p-4 rounded-xl bg-[#191919] border border-[#262626] space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold text-white">Application Tracking</span>
                {job.is_applied && (
                  <span className="text-[11px] font-mono text-emerald-400 inline-flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Status: {job.application_status || 'Applied'}
                  </span>
                )}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <select
                  value={appStatus}
                  onChange={(e) => setAppStatus(e.target.value)}
                  className="bg-[#0B0B0B] border border-[#262626] rounded-xl px-3 py-2 text-xs text-white outline-none"
                >
                  {['Interested', 'Applied', 'Under Review', 'Shortlisted', 'Assessment', 'Interview Scheduled', 'Selected', 'Rejected', 'Withdrawn'].map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Optional notes (referral, follow-up date...)"
                  className="sm:col-span-2 bg-[#0B0B0B] border border-[#262626] rounded-xl px-3 py-2 text-xs text-white outline-none"
                />
              </div>
              <div className="flex flex-wrap justify-end gap-2">
                {!job.is_applied && (
                  <button
                    type="button"
                    disabled={busyJobId === job.id}
                    onClick={() => onTrackApplication(job, 'Interested', notes)}
                    className="px-3.5 py-2 rounded-xl bg-[#181818] hover:bg-[#222222] border border-[#333333] text-xs font-semibold text-white cursor-pointer"
                  >
                    Save to Tracker (Interested)
                  </button>
                )}
                <button
                  type="button"
                  disabled={busyJobId === job.id}
                  onClick={() =>
                    job.is_applied
                      ? onUpdateApplication(job, appStatus, notes)
                      : onTrackApplication(job, appStatus, notes)
                  }
                  className="px-4 py-2 rounded-xl bg-[#26231C] border border-[#D6B46A]/45 text-xs font-semibold text-[#D6B46A] cursor-pointer"
                >
                  {job.is_applied ? 'Update Tracking Status' : 'Save & Track Application'}
                </button>
              </div>
            </div>

            {/* Footer Action Links */}
            <div className="pt-3 border-t border-[#262626] flex flex-wrap justify-between items-center gap-2.5">
              {safeOriginalUrl && (
                <a
                  href={safeOriginalUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="px-4 py-2.5 rounded-xl bg-[#1A1A1A] hover:bg-[#222] border border-[#2C2C2C] text-xs font-semibold text-white inline-flex items-center gap-1.5"
                >
                  <span>View Original Job</span>
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              )}

              {safeExternalApplyUrl && (
                <a
                  href={safeExternalApplyUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex-1 sm:flex-initial px-5 py-2.5 rounded-xl bg-[#D6B46A] hover:bg-[#E4C680] text-black font-bold text-xs inline-flex items-center justify-center gap-1.5"
                >
                  <span>Apply on Company Website</span>
                  <ArrowUpRight className="w-4 h-4" />
                </a>
              )}
            </div>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
}
