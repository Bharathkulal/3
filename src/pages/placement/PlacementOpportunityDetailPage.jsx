import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  AlertCircle,
  Archive,
  ArrowLeft,
  Bell,
  Briefcase,
  Building2,
  Calendar,
  CheckCircle2,
  Clock,
  Copy,
  Download,
  Edit3,
  ExternalLink,
  FileText,
  GraduationCap,
  HelpCircle,
  Loader2,
  MapPin,
  PauseCircle,
  PlayCircle,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  UserCheck,
  Users,
  XCircle,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';
import {
  APPLICATION_STATUS_OPTIONS,
  APPLICATION_STATUS_STYLES,
  ELIGIBILITY_BADGE_STYLES,
  OpportunityFormModal,
  OPPORTUNITY_STATUS_OPTIONS,
  OPPORTUNITY_STATUS_STYLES,
  ApplicationDecisionModal,
} from '../../components/placement/OpportunityModals';
import { safeCompanyImageSrc } from '../../components/placement/CompanyModals';
import { safeExternalUrl } from '../../utils/safeUrl';

function InfoRow({ label, value }) {
  return (
    <div className="bg-[#101010] border border-[#222222] rounded-xl px-3.5 py-2.5">
      <div className="text-[11px] text-[#8E8E8E] font-medium">{label}</div>
      <div className="text-xs text-white font-semibold mt-0.5 break-words">{value || 'Not specified'}</div>
    </div>
  );
}

export default function PlacementOpportunityDetailPage() {
  const { opportunityId } = useParams();
  const navigate = useNavigate();

  const [opp, setOpp] = useState(null);
  const [companies, setCompanies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  const [activeTab, setActiveTab] = useState('overview');
  const [editOpen, setEditOpen] = useState(false);
  const [statusBusy, setStatusBusy] = useState(false);
  const [notifyBusy, setNotifyBusy] = useState(false);
  const [dupBusy, setDupBusy] = useState(false);

  // Eligibility tab filters
  const [eligFilter, setEligFilter] = useState('all');
  const [eligSearch, setEligSearch] = useState('');

  // Applications tab filters & modal
  const [appStatusFilter, setAppStatusFilter] = useState('all');
  const [appSearch, setAppSearch] = useState('');
  const [decisionApp, setDecisionApp] = useState(null);
  const [exporting, setExporting] = useState('');

  // AI Matching state
  const [aiRunning, setAiRunning] = useState(false);
  const [aiError, setAiError] = useState('');

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 4000);
  };

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await placementApi.getOpportunityDetail(opportunityId);
      setOpp(res);
    } catch (err) {
      setError(err.message || 'Unable to load opportunity details.');
    } finally {
      setLoading(false);
    }
  }, [opportunityId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleOpenEdit = async () => {
    if (companies.length === 0) {
      try {
        const res = await placementApi.getOpportunities({ page_size: 1 });
        setCompanies(res.companies || []);
      } catch {
        setCompanies(opp?.company_id ? [{ id: opp.company_id, name: opp.company_name }] : []);
      }
    }
    setEditOpen(true);
  };

  const handleStatusChange = async (newStatus) => {
    if (!opp || !newStatus || newStatus === opp.opportunity_status) return;
    setStatusBusy(true);
    try {
      const res = await placementApi.updateOpportunityStatus(opp.id, newStatus);
      setOpp((prev) => ({
        ...prev,
        opportunity_status: res.opportunity_status,
        is_active: res.is_active,
      }));
      showToast(`Opportunity status updated to "${res.opportunity_status}".`);
    } catch (err) {
      showToast(err.message || 'Failed to update status.');
    } finally {
      setStatusBusy(false);
    }
  };

  const handleDuplicate = async () => {
    if (!opp) return;
    setDupBusy(true);
    try {
      const copy = await placementApi.duplicateOpportunity(opp.id);
      showToast('Opportunity duplicated as Draft.');
      navigate(`/placement/opportunities/${copy.id}`);
    } catch (err) {
      showToast(err.message || 'Failed to duplicate opportunity.');
    } finally {
      setDupBusy(false);
    }
  };

  const handleNotifyDeadline = async () => {
    if (!opp) return;
    setNotifyBusy(true);
    try {
      const res = await placementApi.notifyOpportunityDeadline(opp.id);
      showToast(`Sent deadline & opportunity alert to ${res.notified_count || 0} student(s).`);
    } catch (err) {
      showToast(err.message || 'Failed to notify students.');
    } finally {
      setNotifyBusy(false);
    }
  };

  const handleExportApps = async (format) => {
    if (!opp) return;
    setExporting(format);
    try {
      await placementApi.exportOpportunityApplications(opp.id, format);
      showToast(`Applicant report exported as ${format.toUpperCase()}.`);
    } catch (err) {
      showToast(err.message || 'Export failed.');
    } finally {
      setExporting('');
    }
  };

  const handleRunAiMatch = async () => {
    if (!opp) return;
    setAiRunning(true);
    setAiError('');
    try {
      const result = await placementApi.runOpportunityAIMatch(opp.id);
      setOpp((prev) => ({ ...prev, ai_match_result: result }));
      showToast(`AI matched ${result.candidates?.length || 0} student(s) via ${result.provider_used || 'Bimba AI'}.`);
    } catch (err) {
      setAiError(
        err.message ||
          'AI matching service is currently unavailable. Please verify your AI provider keys and retry.'
      );
    } finally {
      setAiRunning(false);
    }
  };

  const filteredEligStudents = useMemo(() => {
    const list = opp?.eligibility_students || [];
    const q = eligSearch.trim().toLowerCase();
    return list.filter((s) => {
      if (eligFilter !== 'all' && s.eligibility_status !== eligFilter) return false;
      if (q) {
        const hay = `${s.full_name} ${s.usn} ${s.department} ${s.email}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [opp, eligFilter, eligSearch]);

  const filteredApplications = useMemo(() => {
    const list = opp?.applications || [];
    const q = appSearch.trim().toLowerCase();
    return list.filter((a) => {
      if (appStatusFilter !== 'all' && a.application_status !== appStatusFilter) return false;
      if (q) {
        const hay = `${a.full_name} ${a.usn} ${a.department} ${a.email}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [opp, appStatusFilter, appSearch]);

  if (loading) {
    return (
      <div className="bg-[#0B0B0B] text-white rounded-3xl border border-[#222222] p-6 sm:p-10 space-y-6">
        <div className="h-8 w-56 bg-[#181818] rounded-xl animate-pulse" />
        <div className="h-36 bg-[#141414] rounded-2xl border border-[#222222] animate-pulse" />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-28 bg-[#141414] rounded-2xl border border-[#222222] animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  if (error || !opp) {
    return (
      <div className="bg-[#0B0B0B] text-white rounded-3xl border border-[#222222] p-8 text-center space-y-4">
        <AlertCircle className="w-10 h-10 text-red-400 mx-auto" />
        <h2 className="text-lg font-bold">Unable to Open Opportunity</h2>
        <p className="text-xs text-[#A0A0A0] max-w-md mx-auto">{error || 'Opportunity not found.'}</p>
        <div className="flex justify-center gap-3">
          <button
            type="button"
            onClick={() => navigate('/placement/opportunities')}
            className="px-4 py-2 rounded-xl bg-[#1A1A1A] border border-[#2E2E2E] text-xs font-semibold text-white cursor-pointer"
          >
            Back to Opportunities
          </button>
          <button
            type="button"
            onClick={loadDetail}
            className="px-4 py-2 rounded-xl bg-[#D6B46A] text-black text-xs font-bold cursor-pointer"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  const isInternship = opp.opportunity_type === 'internship';
  const logoSrc = safeCompanyImageSrc(opp.company_logo_url);
  const statusStyle =
    OPPORTUNITY_STATUS_STYLES[opp.opportunity_status] || OPPORTUNITY_STATUS_STYLES.Draft;
  const aiResult = opp.ai_match_result;

  const tabs = [
    { id: 'overview', label: 'Overview & Criteria', icon: Briefcase },
    {
      id: 'eligibility',
      label: `Eligible Students (${opp.eligible_count}/${(opp.eligibility_students || []).length})`,
      icon: CheckCircle2,
    },
    {
      id: 'applications',
      label: `Applications (${(opp.applications || []).length})`,
      icon: Users,
    },
    {
      id: 'ai_matching',
      label: 'AI Student Matching',
      icon: Sparkles,
    },
  ];

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="bg-[#0B0B0B] text-white rounded-3xl border border-[#222222] p-4 sm:p-6 lg:p-8 space-y-6 overflow-x-hidden"
    >
      {toast && (
        <div className="px-4 py-3 rounded-xl bg-[#D6B46A]/15 border border-[#D6B46A]/45 text-[#E4C680] text-xs font-medium flex items-center justify-between gap-2">
          <span>{toast}</span>
          <button type="button" onClick={() => setToast('')} className="text-[#E4C680] hover:text-white cursor-pointer">
            ×
          </button>
        </div>
      )}

      {/* Top Back & Actions Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => navigate('/placement/opportunities')}
          className="inline-flex items-center gap-2 text-xs font-semibold text-[#C8C8C8] hover:text-[#D6B46A] transition cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Jobs & Internships</span>
        </button>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={loadDetail}
            className="px-3 py-2 rounded-xl bg-[#161616] border border-[#2A2A2A] hover:border-[#D6B46A]/50 text-xs font-semibold text-[#D4D4D4] inline-flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Refresh</span>
          </button>

          <button
            type="button"
            onClick={handleDuplicate}
            disabled={dupBusy}
            className="px-3 py-2 rounded-xl bg-[#161616] border border-[#2A2A2A] hover:border-[#D6B46A]/50 text-xs font-semibold text-[#D4D4D4] inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
          >
            {dupBusy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Copy className="w-3.5 h-3.5 text-[#D6B46A]" />}
            <span>Duplicate</span>
          </button>

          <button
            type="button"
            onClick={handleNotifyDeadline}
            disabled={notifyBusy}
            className="px-3 py-2 rounded-xl bg-[#161616] border border-[#2A2A2A] hover:border-[#D6B46A]/50 text-xs font-semibold text-[#D4D4D4] inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
          >
            {notifyBusy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Bell className="w-3.5 h-3.5 text-[#D6B46A]" />}
            <span>Notify Students</span>
          </button>

          <button
            type="button"
            onClick={handleOpenEdit}
            className="px-4 py-2 rounded-xl bg-[#D6B46A] hover:bg-[#E4C680] text-black text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Edit3 className="w-3.5 h-3.5" />
            <span>Edit</span>
          </button>
        </div>
      </div>

      {/* Hero Header Card */}
      <div className="bg-[#141414] border border-[#262626] rounded-2xl p-5 space-y-5">
        <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
          <div className="flex items-start gap-4 min-w-0">
            <div className="w-14 h-14 rounded-2xl bg-[#1D1D1D] border border-[#2E2E2E] flex items-center justify-center shrink-0 overflow-hidden">
              {logoSrc ? (
                <img src={logoSrc} alt={opp.company_name} className="w-full h-full object-cover" />
              ) : isInternship ? (
                <GraduationCap className="w-6 h-6 text-[#D6B46A]" />
              ) : (
                <Building2 className="w-6 h-6 text-[#D6B46A]" />
              )}
            </div>
            <div className="min-w-0 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[10px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-[#D6B46A]/15 text-[#D6B46A] border border-[#D6B46A]/35">
                  {isInternship ? 'Internship' : 'Full-Time / Job'}
                </span>
                <span className={`text-[10px] px-2.5 py-0.5 rounded-full border ${statusStyle}`}>
                  {opp.opportunity_status}
                </span>
                {isInternship && opp.ppo_possible && (
                  <span className="text-[10px] font-semibold px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/35">
                    PPO Possible
                  </span>
                )}
              </div>

              <h1 className="text-xl sm:text-2xl font-bold text-white break-words">{opp.title}</h1>

              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#A0A0A0]">
                {opp.company_id ? (
                  <button
                    type="button"
                    onClick={() => navigate(`/placement/companies/${opp.company_id}`)}
                    className="inline-flex items-center gap-1.5 text-[#D6B46A] hover:underline font-medium cursor-pointer"
                  >
                    <Building2 className="w-3.5 h-3.5" />
                    <span>{opp.company_name}</span>
                  </button>
                ) : (
                  <span className="inline-flex items-center gap-1.5 text-[#D4D4D4]">
                    <Building2 className="w-3.5 h-3.5 text-[#D6B46A]" />
                    <span>{opp.company_name}</span>
                  </span>
                )}
                <span className="inline-flex items-center gap-1">
                  <MapPin className="w-3.5 h-3.5 text-[#8E8E8E]" />
                  {opp.location || 'Campus / Remote'} ({opp.work_mode || 'On-site'})
                </span>
                {opp.application_deadline && (
                  <span className="inline-flex items-center gap-1">
                    <Calendar className="w-3.5 h-3.5 text-[#8E8E8E]" />
                    Deadline: {opp.application_deadline}
                  </span>
                )}
              </div>
            </div>
          </div>

          {/* Lifecycle Transition Controls */}
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            {opp.opportunity_status === 'Draft' && (
              <button
                type="button"
                disabled={statusBusy}
                onClick={() => handleStatusChange('Applications Open')}
                className="px-3.5 py-2 rounded-xl bg-[#D6B46A] hover:bg-[#E4C680] text-black text-xs font-bold inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
              >
                <Send className="w-3.5 h-3.5" />
                <span>Publish & Open</span>
              </button>
            )}
            {(opp.opportunity_status === 'Published' || opp.opportunity_status === 'Applications Paused') && (
              <button
                type="button"
                disabled={statusBusy}
                onClick={() => handleStatusChange('Applications Open')}
                className="px-3.5 py-2 rounded-xl bg-[#D6B46A] hover:bg-[#E4C680] text-black text-xs font-bold inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
              >
                <PlayCircle className="w-3.5 h-3.5" />
                <span>Open Applications</span>
              </button>
            )}
            {opp.opportunity_status === 'Applications Open' && (
              <button
                type="button"
                disabled={statusBusy}
                onClick={() => handleStatusChange('Applications Paused')}
                className="px-3.5 py-2 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-amber-300 text-xs font-semibold inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
              >
                <PauseCircle className="w-3.5 h-3.5" />
                <span>Pause</span>
              </button>
            )}
            <select
              aria-label="Change opportunity status"
              disabled={statusBusy}
              value={opp.opportunity_status}
              onChange={(e) => handleStatusChange(e.target.value)}
              className="bg-[#0D0D0D] border border-[#2B2B2B] focus:border-[#D6B46A] rounded-xl px-3 py-2 text-xs text-white outline-none cursor-pointer"
            >
              {OPPORTUNITY_STATUS_OPTIONS.map((st) => (
                <option key={st} value={st}>
                  Status: {st}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Summary Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 pt-2 border-t border-[#222222]">
          <div className="bg-[#101010] border border-[#222222] rounded-xl px-3 py-2.5">
            <div className="text-[10px] text-[#8E8E8E]">Compensation</div>
            <div className="text-sm font-bold text-[#D6B46A] mt-0.5 truncate">
              {isInternship ? opp.stipend || opp.salary || 'Not specified' : opp.salary || 'Not specified'}
            </div>
          </div>
          <div className="bg-[#101010] border border-[#222222] rounded-xl px-3 py-2.5">
            <div className="text-[10px] text-[#8E8E8E]">Vacancies</div>
            <div className="text-sm font-bold text-white mt-0.5">{opp.vacancies ?? 1}</div>
          </div>
          <div className="bg-[#101010] border border-[#222222] rounded-xl px-3 py-2.5">
            <div className="text-[10px] text-[#8E8E8E]">Eligible Students</div>
            <div className="text-sm font-bold text-emerald-300 mt-0.5">{opp.eligible_count}</div>
          </div>
          <div className="bg-[#101010] border border-[#222222] rounded-xl px-3 py-2.5">
            <div className="text-[10px] text-[#8E8E8E]">Needs Verification</div>
            <div className="text-sm font-bold text-amber-300 mt-0.5">{opp.needs_verification_count}</div>
          </div>
          <div className="bg-[#101010] border border-[#222222] rounded-xl px-3 py-2.5">
            <div className="text-[10px] text-[#8E8E8E]">Applications</div>
            <div className="text-sm font-bold text-white mt-0.5">{opp.applications_count}</div>
          </div>
          <div className="bg-[#101010] border border-[#222222] rounded-xl px-3 py-2.5">
            <div className="text-[10px] text-[#8E8E8E]">Shortlisted / Selected</div>
            <div className="text-sm font-bold text-[#E4C680] mt-0.5">
              {opp.shortlisted_count} / {opp.selected_count}
            </div>
          </div>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-[#222222] pb-3">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`px-4 py-2 rounded-xl text-xs font-semibold inline-flex items-center gap-2 transition cursor-pointer ${
                active
                  ? 'bg-[#D6B46A] text-black font-bold'
                  : 'bg-[#141414] border border-[#262626] text-[#C4C4C4] hover:border-[#D6B46A]/45'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: Overview & Criteria */}
      {activeTab === 'overview' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 space-y-5">
            <div className="bg-[#141414] border border-[#262626] rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-bold text-white">Role Description</h2>
              <p className="text-xs text-[#C8C8C8] leading-relaxed whitespace-pre-line">
                {opp.description || 'No description provided yet.'}
              </p>
            </div>

            <div className="bg-[#141414] border border-[#262626] rounded-2xl p-5 space-y-4">
              <h2 className="text-sm font-bold text-white">Required Skills & Qualifications</h2>
              <div>
                <div className="text-[11px] text-[#8E8E8E] mb-2 font-medium">Technical Skills</div>
                {(opp.skills_required || []).length > 0 ? (
                  <div className="flex flex-wrap gap-2">
                    {opp.skills_required.map((sk) => (
                      <span
                        key={sk}
                        className="px-2.5 py-1 rounded-lg bg-[#D6B46A]/10 border border-[#D6B46A]/35 text-[#E4C680] text-xs font-medium"
                      >
                        {sk}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#7A7A7A]">No specific technical skills listed.</p>
                )}
              </div>

              {!isInternship && (opp.soft_skills_required || []).length > 0 && (
                <div>
                  <div className="text-[11px] text-[#8E8E8E] mb-2 font-medium">Soft Skills</div>
                  <div className="flex flex-wrap gap-2">
                    {opp.soft_skills_required.map((sk) => (
                      <span
                        key={sk}
                        className="px-2.5 py-1 rounded-lg bg-[#1C1C1C] border border-[#2D2D2D] text-[#D4D4D4] text-xs"
                      >
                        {sk}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
                <InfoRow label="Required Qualifications" value={opp.required_qualifications} />
                <InfoRow label="Selection Process" value={opp.selection_process} />
              </div>

              {opp.additional_requirements && (
                <InfoRow label="Additional Requirements" value={opp.additional_requirements} />
              )}
            </div>
          </div>

          <div className="space-y-4">
            <div className="bg-[#141414] border border-[#262626] rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-bold text-white">Eligibility Rules & Logistics</h2>
              <div className="grid grid-cols-1 gap-2.5">
                <InfoRow
                  label="Eligible Departments"
                  value={
                    (opp.eligible_departments || []).length > 0
                      ? opp.eligible_departments.join(', ')
                      : 'All Departments'
                  }
                />
                <InfoRow
                  label="Minimum CGPA"
                  value={opp.min_cgpa !== null && opp.min_cgpa !== undefined ? `${opp.min_cgpa}` : 'No minimum'}
                />
                <InfoRow
                  label="Maximum Backlogs Allowed"
                  value={
                    opp.max_backlogs !== null && opp.max_backlogs !== undefined
                      ? `${opp.max_backlogs}`
                      : 'Not restricted'
                  }
                />
                <InfoRow label="Target Graduation Year" value={opp.graduation_year || 'Any Batch'} />
                <InfoRow label="Category" value={opp.job_category} />
                <InfoRow label="Employment Type" value={opp.employment_type} />
                {isInternship && (
                  <>
                    <InfoRow label="Duration" value={opp.duration} />
                    <InfoRow label="Stipend" value={opp.stipend} />
                    <InfoRow label="Tentative Start Date" value={opp.start_date} />
                    <InfoRow label="PPO Possibility" value={opp.ppo_possible ? 'Yes (Pre-Placement Offer)' : 'No'} />
                  </>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Eligible Students */}
      {activeTab === 'eligibility' && (
        <div className="bg-[#141414] border border-[#262626] rounded-2xl p-4 sm:p-5 space-y-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-white">Automated Student Eligibility Evaluation</h2>
              <p className="text-[11px] text-[#9A9A9A] mt-0.5">
                Calculated from live Student Management records. Students with missing academic fields are flagged as{' '}
                <span className="text-amber-300 font-semibold">Needs Verification</span> and never auto-rejected.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {[
                { key: 'all', label: `All (${(opp.eligibility_students || []).length})` },
                { key: 'Eligible', label: `Eligible (${opp.eligible_count})` },
                { key: 'Needs Verification', label: `Needs Verification (${opp.needs_verification_count})` },
                { key: 'Ineligible', label: `Ineligible (${opp.ineligible_count})` },
              ].map((pill) => (
                <button
                  key={pill.key}
                  type="button"
                  onClick={() => setEligFilter(pill.key)}
                  className={`px-3 py-1.5 rounded-xl text-[11px] font-semibold border transition cursor-pointer ${
                    eligFilter === pill.key
                      ? 'bg-[#D6B46A] text-black border-[#E4C680] font-bold'
                      : 'bg-[#101010] border-[#292929] text-[#C4C4C4] hover:border-[#D6B46A]/45'
                  }`}
                >
                  {pill.label}
                </button>
              ))}
            </div>
          </div>

          <div className="relative max-w-md">
            <Search className="w-3.5 h-3.5 text-[#7A7A7A] absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={eligSearch}
              onChange={(e) => setEligSearch(e.target.value)}
              placeholder="Search student by name, USN, department, or email..."
              className="w-full bg-[#0D0D0D] border border-[#2A2A2A] focus:border-[#D6B46A] rounded-xl pl-9 pr-3.5 py-2 text-xs text-white placeholder-[#6B6B6B] outline-none"
            />
          </div>

          {filteredEligStudents.length === 0 ? (
            <div className="text-center py-10 text-xs text-[#8E8E8E]">
              No college students match the current eligibility filter.
            </div>
          ) : (
            <div className="space-y-2.5">
              {filteredEligStudents.map((st) => {
                const badgeCls =
                  ELIGIBILITY_BADGE_STYLES[st.eligibility_status] || ELIGIBILITY_BADGE_STYLES['Needs Verification'];
                return (
                  <div
                    key={st.student_id}
                    className="bg-[#101010] border border-[#232323] rounded-xl p-3.5 flex flex-col lg:flex-row lg:items-center justify-between gap-3"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => navigate(`/placement/students/${st.student_id}`)}
                          className="text-xs font-bold text-white hover:text-[#D6B46A] cursor-pointer"
                        >
                          {st.full_name}
                        </button>
                        {st.usn && (
                          <span className="text-[11px] font-mono text-[#D6B46A] bg-[#D6B46A]/10 px-2 py-0.5 rounded">
                            {st.usn}
                          </span>
                        )}
                        <span className={`text-[10px] font-semibold px-2.5 py-0.5 rounded-full border ${badgeCls}`}>
                          {st.eligibility_status}
                        </span>
                      </div>

                      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[#9A9A9A]">
                        <span>Dept: {st.department || 'Not set'}</span>
                        <span>CGPA: {st.cgpa !== null && st.cgpa !== undefined ? st.cgpa : 'Missing'}</span>
                        <span>Backlogs: {st.backlogs !== null && st.backlogs !== undefined ? st.backlogs : 'Missing'}</span>
                        <span>Grad Year: {st.graduation_year || 'Not set'}</span>
                        <span>
                          Resume: {st.has_resume ? 'Uploaded' : 'Not uploaded'}
                          {st.latest_ats_score !== null && st.latest_ats_score !== undefined
                            ? ` (ATS ${st.latest_ats_score}%)`
                            : ''}
                        </span>
                      </div>

                      {(st.reasons || []).length > 0 && (
                        <div className="text-[11px] text-[#C8C8C8] flex flex-wrap gap-1.5 pt-1">
                          {st.reasons.map((r, idx) => (
                            <span
                              key={idx}
                              className="px-2 py-0.5 rounded bg-[#181818] border border-[#282828] text-[10px] text-[#B8B8B8]"
                            >
                              {r}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {(st.matched_skills || []).slice(0, 4).map((m) => (
                        <span
                          key={m}
                          className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/10 border border-emerald-500/30 text-emerald-300"
                        >
                          ✓ {m}
                        </span>
                      ))}
                      {(st.missing_skills || []).slice(0, 3).map((m) => (
                        <span
                          key={m}
                          className="text-[10px] px-2 py-0.5 rounded bg-red-500/10 border border-red-500/30 text-red-300"
                        >
                          ✕ {m}
                        </span>
                      ))}
                      <button
                        type="button"
                        onClick={() => navigate(`/placement/students/${st.student_id}`)}
                        className="px-3 py-1.5 rounded-lg bg-[#1A1A1A] hover:bg-[#242424] border border-[#2D2D2D] text-[11px] font-semibold text-white cursor-pointer"
                      >
                        Profile
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 3: Student Applications */}
      {activeTab === 'applications' && (
        <div className="bg-[#141414] border border-[#262626] rounded-2xl p-4 sm:p-5 space-y-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-white">Student Applications</h2>
              <p className="text-[11px] text-[#9A9A9A] mt-0.5">
                Review resumes, inspect eligibility, shortlist candidates, reject with recorded feedback, or export applicants.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={Boolean(exporting)}
                onClick={() => handleExportApps('csv')}
                className="px-3 py-1.5 rounded-xl bg-[#1A1A1A] border border-[#2C2C2C] hover:border-[#D6B46A]/50 text-xs font-semibold text-[#D4D4D4] inline-flex items-center gap-1.5 cursor-pointer"
              >
                {exporting === 'csv' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5 text-[#D6B46A]" />}
                <span>Export CSV</span>
              </button>
              <button
                type="button"
                disabled={Boolean(exporting)}
                onClick={() => handleExportApps('xlsx')}
                className="px-3 py-1.5 rounded-xl bg-[#1A1A1A] border border-[#2C2C2C] hover:border-[#D6B46A]/50 text-xs font-semibold text-[#D4D4D4] inline-flex items-center gap-1.5 cursor-pointer"
              >
                {exporting === 'xlsx' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5 text-[#D6B46A]" />}
                <span>Export Excel</span>
              </button>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row gap-3">
            <div className="relative flex-1">
              <Search className="w-3.5 h-3.5 text-[#7A7A7A] absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={appSearch}
                onChange={(e) => setAppSearch(e.target.value)}
                placeholder="Search applicants by name, USN, department..."
                className="w-full bg-[#0D0D0D] border border-[#2A2A2A] focus:border-[#D6B46A] rounded-xl pl-9 pr-3.5 py-2 text-xs text-white placeholder-[#6B6B6B] outline-none"
              />
            </div>
            <select
              value={appStatusFilter}
              onChange={(e) => setAppStatusFilter(e.target.value)}
              className="bg-[#0D0D0D] border border-[#2A2A2A] focus:border-[#D6B46A] rounded-xl px-3.5 py-2 text-xs text-white outline-none"
            >
              <option value="all">All Statuses</option>
              {APPLICATION_STATUS_OPTIONS.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
          </div>

          {filteredApplications.length === 0 ? (
            <div className="text-center py-12 border border-dashed border-[#2A2A2A] rounded-2xl space-y-2">
              <Users className="w-8 h-8 text-[#555555] mx-auto" />
              <p className="text-xs font-semibold text-[#C8C8C8]">No applications recorded yet</p>
              <p className="text-[11px] text-[#7D7D7D]">
                Once you publish this opportunity (`Applications Open`), eligible students can apply from their portal.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {filteredApplications.map((app) => {
                const appBadge =
                  APPLICATION_STATUS_STYLES[app.application_status] || APPLICATION_STATUS_STYLES.Applied;
                const eligBadge =
                  ELIGIBILITY_BADGE_STYLES[app.eligibility_status] || ELIGIBILITY_BADGE_STYLES['Needs Verification'];
                const safeResumeUrl = safeExternalUrl(app.resume_url);

                return (
                  <div
                    key={app.id}
                    className="bg-[#101010] border border-[#242424] rounded-xl p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4"
                  >
                    <div className="space-y-1.5 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => navigate(`/placement/students/${app.student_id}`)}
                          className="text-sm font-bold text-white hover:text-[#D6B46A] cursor-pointer"
                        >
                          {app.full_name}
                        </button>
                        {app.usn && (
                          <span className="text-[11px] font-mono text-[#D6B46A] bg-[#D6B46A]/10 px-2 py-0.5 rounded">
                            {app.usn}
                          </span>
                        )}
                        <span className={`text-[10px] px-2.5 py-0.5 rounded-full border ${appBadge}`}>
                          {app.application_status}
                        </span>
                        <span className={`text-[10px] px-2.5 py-0.5 rounded-full border ${eligBadge}`}>
                          {app.eligibility_status}
                        </span>
                        {app.ai_match_percentage !== null && app.ai_match_percentage !== undefined && (
                          <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-[#D6B46A]/15 border border-[#D6B46A]/40 text-[#E4C680]">
                            AI Match: {app.ai_match_percentage}%
                          </span>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[#9A9A9A]">
                        <span>Dept: {app.department || 'Not set'}</span>
                        <span>CGPA: {app.cgpa !== null && app.cgpa !== undefined ? app.cgpa : 'N/A'}</span>
                        <span>
                          Applied: {app.applied_at ? String(app.applied_at).slice(0, 10) : 'Recently'}
                        </span>
                        {app.latest_ats_score !== null && app.latest_ats_score !== undefined && (
                          <span className="text-[#D6B46A] font-medium">ATS Score: {app.latest_ats_score}%</span>
                        )}
                      </div>

                      {(app.rejection_reason || app.notes) && (
                        <div className="text-[11px] text-[#CCCCCC] bg-[#161616] border border-[#262626] rounded-lg px-3 py-1.5">
                          <span className="text-[#8E8E8E] font-medium">Note: </span>
                          {app.rejection_reason || app.notes}
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {safeResumeUrl ? (
                        <a
                          href={safeResumeUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="px-3 py-1.5 rounded-xl bg-[#1A1A1A] hover:bg-[#242424] border border-[#2E2E2E] text-xs font-semibold text-[#E4C680] inline-flex items-center gap-1.5"
                        >
                          <FileText className="w-3.5 h-3.5" />
                          <span>Resume</span>
                          <ExternalLink className="w-3 h-3" />
                        </a>
                      ) : (
                        <button
                          type="button"
                          onClick={() => navigate(`/placement/students/${app.student_id}`)}
                          className="px-3 py-1.5 rounded-xl bg-[#1A1A1A] hover:bg-[#242424] border border-[#2E2E2E] text-xs font-semibold text-[#C8C8C8] inline-flex items-center gap-1.5 cursor-pointer"
                        >
                          <FileText className="w-3.5 h-3.5 text-[#8E8E8E]" />
                          <span>View Profile</span>
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => setDecisionApp(app)}
                        className="px-3.5 py-1.5 rounded-xl bg-[#D6B46A] hover:bg-[#E4C680] text-black text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
                      >
                        <UserCheck className="w-3.5 h-3.5" />
                        <span>Update Status</span>
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 4: AI Student Matching */}
      {activeTab === 'ai_matching' && (
        <div className="bg-[#141414] border border-[#262626] rounded-2xl p-4 sm:p-5 space-y-5">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-[#222222] pb-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-[#D6B46A]" />
                <h2 className="text-sm font-bold text-white">AI-Powered Candidate Matching</h2>
              </div>
              <p className="text-xs text-[#9A9A9A] max-w-2xl">
                Uses Bimba AI (Gemini → Groq → OpenRouter fallback) to extract real requirements from the description
                and match them strictly against verified student resumes and profiles. Never fabricates qualifications.
              </p>
            </div>

            <button
              type="button"
              disabled={aiRunning}
              onClick={handleRunAiMatch}
              className="px-4 py-2.5 rounded-xl bg-[#D6B46A] hover:bg-[#E4C680] text-black text-xs font-bold inline-flex items-center gap-2 disabled:opacity-50 shrink-0 cursor-pointer"
            >
              {aiRunning ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
              <span>{aiResult ? 'Re-run AI Matching' : 'Run AI Student Matching'}</span>
            </button>
          </div>

          {aiError && (
            <div className="p-4 rounded-2xl bg-red-500/10 border border-red-500/40 text-red-200 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-start gap-2.5">
                <AlertCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
                <div>
                  <div className="font-bold text-red-300">AI Matching Unavailable</div>
                  <div className="text-red-200/90 mt-0.5">{aiError}</div>
                </div>
              </div>
              <button
                type="button"
                onClick={handleRunAiMatch}
                className="px-3.5 py-1.5 rounded-xl bg-red-500/20 hover:bg-red-500/30 border border-red-400/40 text-xs font-semibold text-white shrink-0 cursor-pointer"
              >
                Retry
              </button>
            </div>
          )}

          {!aiResult && !aiError && (
            <div className="text-center py-12 border border-dashed border-[#2A2A2A] rounded-2xl space-y-3">
              <Sparkles className="w-9 h-9 text-[#D6B46A] mx-auto" />
              <div className="text-sm font-semibold text-white">Ready to Analyze Candidates</div>
              <p className="text-xs text-[#8E8E8E] max-w-md mx-auto">
                Click &ldquo;Run AI Student Matching&rdquo; to evaluate your registered college students against this
                opportunity&apos;s description and skills.
              </p>
            </div>
          )}

          {aiResult && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 bg-[#101010] border border-[#232323] rounded-xl px-4 py-3 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[#8E8E8E]">Analyzed JD Skills:</span>
                  {(aiResult.analyzed_skills || []).length > 0 ? (
                    aiResult.analyzed_skills.map((sk) => (
                      <span
                        key={sk}
                        className="px-2 py-0.5 rounded bg-[#D6B46A]/15 border border-[#D6B46A]/35 text-[#E4C680] text-[11px]"
                      >
                        {sk}
                      </span>
                    ))
                  ) : (
                    <span className="text-[#9A9A9A]">Derived from description & qualifications</span>
                  )}
                </div>
                <div className="text-[11px] text-[#8E8E8E] font-mono">
                  Provider: {aiResult.provider_used || 'Bimba AI'} •{' '}
                  {aiResult.generated_at ? String(aiResult.generated_at).slice(0, 16).replace('T', ' ') : ''}
                </div>
              </div>

              {(aiResult.candidates || []).length === 0 ? (
                <div className="text-center py-10 text-xs text-[#8E8E8E]">
                  No registered college students found to evaluate for this campus.
                </div>
              ) : (
                <div className="space-y-3">
                  {aiResult.candidates.map((cand, idx) => {
                    const eligBadge =
                      ELIGIBILITY_BADGE_STYLES[cand.eligibility_status] ||
                      ELIGIBILITY_BADGE_STYLES['Needs Verification'];
                    return (
                      <div
                        key={cand.student_id}
                        className="bg-[#101010] border border-[#242424] rounded-2xl p-4 space-y-3"
                      >
                        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                          <div className="flex flex-wrap items-center gap-2.5">
                            <span className="w-6 h-6 rounded-lg bg-[#D6B46A]/15 border border-[#D6B46A]/40 text-[#D6B46A] text-xs font-bold flex items-center justify-center">
                              #{idx + 1}
                            </span>
                            <button
                              type="button"
                              onClick={() => navigate(`/placement/students/${cand.student_id}`)}
                              className="text-sm font-bold text-white hover:text-[#D6B46A] cursor-pointer"
                            >
                              {cand.full_name}
                            </button>
                            {cand.usn && (
                              <span className="text-[11px] font-mono text-[#D6B46A] bg-[#D6B46A]/10 px-2 py-0.5 rounded">
                                {cand.usn}
                              </span>
                            )}
                            <span className={`text-[10px] px-2.5 py-0.5 rounded-full border ${eligBadge}`}>
                              {cand.eligibility_status}
                            </span>
                          </div>

                          <div className="flex items-center gap-3 shrink-0">
                            <div className="text-right">
                              <div className="text-[10px] text-[#8E8E8E]">Compatibility</div>
                              <div className="text-base font-bold text-[#D6B46A]">{cand.match_percentage}%</div>
                            </div>
                            <button
                              type="button"
                              onClick={() => navigate(`/placement/students/${cand.student_id}`)}
                              className="px-3 py-1.5 rounded-xl bg-[#1A1A1A] hover:bg-[#242424] border border-[#2E2E2E] text-xs font-semibold text-white cursor-pointer"
                            >
                              View Student
                            </button>
                          </div>
                        </div>

                        <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[#9A9A9A]">
                          <span>Dept: {cand.department || 'Not set'}</span>
                          <span>CGPA: {cand.cgpa !== null && cand.cgpa !== undefined ? cand.cgpa : 'N/A'}</span>
                          <span>Resume: {cand.resume_title || 'Profile Data Only'}</span>
                        </div>

                        {cand.ai_summary && (
                          <p className="text-xs text-[#CCCCCC] leading-relaxed">{cand.ai_summary}</p>
                        )}

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                          <div>
                            <div className="text-[10px] uppercase tracking-wider text-emerald-400 font-semibold mb-1.5">
                              Matching Skills
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {(cand.matching_skills || []).length > 0 ? (
                                cand.matching_skills.map((sk) => (
                                  <span
                                    key={sk}
                                    className="px-2 py-0.5 rounded bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-[11px]"
                                  >
                                    ✓ {sk}
                                  </span>
                                ))
                              ) : (
                                <span className="text-[11px] text-[#777777]">None matched yet</span>
                              )}
                            </div>
                          </div>

                          <div>
                            <div className="text-[10px] uppercase tracking-wider text-red-400 font-semibold mb-1.5">
                              Missing Skills
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {(cand.missing_skills || []).length > 0 ? (
                                cand.missing_skills.map((sk) => (
                                  <span
                                    key={sk}
                                    className="px-2 py-0.5 rounded bg-red-500/10 border border-red-500/30 text-red-300 text-[11px]"
                                  >
                                    {sk}
                                  </span>
                                ))
                              ) : (
                                <span className="text-[11px] text-emerald-300">All listed skills present</span>
                              )}
                            </div>
                          </div>
                        </div>

                        {(cand.relevant_experience || []).length > 0 && (
                          <div>
                            <div className="text-[10px] uppercase tracking-wider text-[#D6B46A] font-semibold mb-1">
                              Relevant Resume Experience / Projects
                            </div>
                            <ul className="list-disc list-inside text-xs text-[#C2C2C2] space-y-0.5">
                              {cand.relevant_experience.map((exp, i) => (
                                <li key={i}>{exp}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Edit Opportunity Modal */}
      <OpportunityFormModal
        open={editOpen}
        onClose={() => setEditOpen(false)}
        opportunity={opp}
        defaultType={opp.opportunity_type}
        companies={companies}
        onSaved={() => {
          showToast('Opportunity updated successfully.');
          loadDetail();
        }}
      />

      {/* Update Application Status Modal */}
      <ApplicationDecisionModal
        open={Boolean(decisionApp)}
        onClose={() => setDecisionApp(null)}
        oppId={opp.id}
        application={decisionApp}
        onUpdated={(updatedApp) => {
          setOpp((prev) => ({
            ...prev,
            applications: (prev?.applications || []).map((a) => (a.id === updatedApp.id ? updatedApp : a)),
          }));
          showToast(`Application updated to "${updatedApp.application_status}" and student notified.`);
          loadDetail();
        }}
      />
    </motion.div>
  );
}
