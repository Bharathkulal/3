import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  AlertCircle,
  Archive,
  Award,
  BarChart3,
  Briefcase,
  Building2,
  Calendar,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Copy,
  Edit3,
  Eye,
  FileEdit,
  GraduationCap,
  LayoutGrid,
  List,
  Loader2,
  MapPin,
  PauseCircle,
  PlayCircle,
  Plus,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { placementApi } from '../../services/placementApi';
import {
  OpportunityFormModal,
  OPPORTUNITY_STATUS_OPTIONS,
  OPPORTUNITY_STATUS_STYLES,
} from '../../components/placement/OpportunityModals';
import { safeCompanyImageSrc } from '../../components/placement/CompanyModals';

function OppMetricCard({ label, value, icon: Icon, highlight = false, subtitle }) {
  return (
    <div
      className={`rounded-2xl p-4 border transition-colors ${
        highlight
          ? 'bg-gradient-to-br from-[#D6B46A]/18 to-[#161616] border-[#D6B46A]/45'
          : 'bg-[#141414] border-[#262626]'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium text-[#A0A0A0] truncate">{label}</span>
        <div
          className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${
            highlight
              ? 'bg-[#D6B46A] text-black'
              : 'bg-[#1E1E1E] border border-[#2D2D2D] text-[#D6B46A]'
          }`}
        >
          <Icon className="w-3.5 h-3.5" />
        </div>
      </div>
      <div className="text-2xl font-bold text-white mt-2">{value}</div>
      {subtitle && <div className="text-[11px] text-[#8A8A8A] mt-0.5 truncate">{subtitle}</div>}
    </div>
  );
}

const FILTER_INPUT_CLS =
  'w-full bg-[#121212] border border-[#2A2A2A] focus:border-[#D6B46A] rounded-xl px-3 py-2 text-xs text-white placeholder-[#6B6B6B] outline-none transition';

export default function PlacementOpportunitiesPage() {
  const navigate = useNavigate();

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  // Query state
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [oppTypeTab, setOppTypeTab] = useState('all'); // 'all' | 'job' | 'internship'
  const [oppStatus, setOppStatus] = useState('all');
  const [companyId, setCompanyId] = useState('all');
  const [department, setDepartment] = useState('all');
  const [sortBy, setSortBy] = useState('created_at');
  const [sortOrder, setSortOrder] = useState('desc');
  const [page, setPage] = useState(1);

  // UI view state
  const [panelView, setPanelView] = useState('directory'); // 'directory' | 'analytics'
  const [layoutMode, setLayoutMode] = useState('cards'); // 'cards' | 'table'
  const [modalOpen, setModalOpen] = useState(false);
  const [modalType, setModalType] = useState('job');
  const [editingOpp, setEditingOpp] = useState(null);
  const [archivingExpired, setArchivingExpired] = useState(false);
  const [rowBusyId, setRowBusyId] = useState('');

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 4000);
  };

  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(searchInput);
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput]);

  const fetchOpportunities = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await placementApi.getOpportunities({
        search: search || undefined,
        opportunity_type: oppTypeTab,
        opp_status: oppStatus,
        company_id: companyId,
        department,
        sort_by: sortBy,
        sort_order: sortOrder,
        page,
        page_size: 12,
      });
      setData(res);
    } catch (err) {
      setError(err.message || 'Unable to load placement opportunities.');
    } finally {
      setLoading(false);
    }
  }, [search, oppTypeTab, oppStatus, companyId, department, sortBy, sortOrder, page]);

  useEffect(() => {
    fetchOpportunities();
  }, [fetchOpportunities]);

  const openCreateModal = (type) => {
    setEditingOpp(null);
    setModalType(type);
    setModalOpen(true);
  };

  const openEditModal = (opp) => {
    setEditingOpp(opp);
    setModalType(opp.opportunity_type || 'job');
    setModalOpen(true);
  };

  const handleQuickStatus = async (opp, nextStatus) => {
    setRowBusyId(opp.id);
    try {
      await placementApi.updateOpportunityStatus(opp.id, nextStatus);
      showToast(`"${opp.title}" marked as ${nextStatus}.`);
      fetchOpportunities();
    } catch (err) {
      showToast(err.message || 'Status update failed.');
    } finally {
      setRowBusyId('');
    }
  };

  const handleDuplicate = async (opp) => {
    setRowBusyId(opp.id);
    try {
      await placementApi.duplicateOpportunity(opp.id);
      showToast(`Duplicated "${opp.title}" as a Draft.`);
      fetchOpportunities();
    } catch (err) {
      showToast(err.message || 'Duplicate failed.');
    } finally {
      setRowBusyId('');
    }
  };

  const handleArchiveExpired = async () => {
    setArchivingExpired(true);
    try {
      const res = await placementApi.archiveExpiredOpportunities();
      const count = res?.archived_count || 0;
      showToast(
        count > 0
          ? `Archived ${count} expired opportunity record(s).`
          : 'No expired opportunities pending archival.'
      );
      fetchOpportunities();
    } catch (err) {
      showToast(err.message || 'Failed to archive expired opportunities.');
    } finally {
      setArchivingExpired(false);
    }
  };

  const analytics = data?.analytics || {};
  const items = data?.items || [];
  const companies = data?.companies || [];
  const departments = data?.departments || [];
  const totalPages = data?.total_pages || 1;

  const pieData = [
    { name: 'Jobs', value: analytics.job_vs_internship?.jobs || 0, color: '#D6B46A' },
    { name: 'Internships', value: analytics.job_vs_internship?.internships || 0, color: '#52525B' },
  ].filter((d) => d.value > 0);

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

      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-[#222222] pb-5">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#D6B46A]/10 border border-[#D6B46A]/30 text-[#D6B46A] text-[11px] font-semibold mb-2">
            <Briefcase className="w-3.5 h-3.5" />
            <span>PLACEMENT OPPORTUNITY STUDIO</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
            Jobs & Internships Management
          </h1>
          <p className="text-xs sm:text-sm text-[#A0A0A0] mt-1">
            Publish campus roles linked to registered companies, evaluate real student eligibility, review resumes, and run AI candidate matching.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          <button
            type="button"
            onClick={handleArchiveExpired}
            disabled={archivingExpired}
            className="px-3.5 py-2.5 rounded-xl bg-[#161616] hover:bg-[#1E1E1E] border border-[#2B2B2B] text-xs font-semibold text-[#D4D4D4] inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
          >
            {archivingExpired ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Archive className="w-3.5 h-3.5 text-[#D6B46A]" />}
            <span>Archive Expired</span>
          </button>

          <button
            type="button"
            onClick={() => openCreateModal('internship')}
            className="px-3.5 py-2.5 rounded-xl bg-[#191919] hover:bg-[#242424] border border-[#D6B46A]/45 text-xs font-bold text-[#E4C680] inline-flex items-center gap-1.5 cursor-pointer"
          >
            <GraduationCap className="w-4 h-4 text-[#D6B46A]" />
            <span>+ Create Internship</span>
          </button>

          <button
            type="button"
            onClick={() => openCreateModal('job')}
            className="px-4 py-2.5 rounded-xl bg-[#D6B46A] hover:bg-[#E4C680] text-black text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            <span>+ Create Job</span>
          </button>
        </div>
      </div>

      {/* 8 Overview KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4">
        <OppMetricCard
          label="Total Opportunities"
          value={analytics.total_opportunities ?? 0}
          icon={Briefcase}
          highlight
        />
        <OppMetricCard
          label="Active Job Openings"
          value={analytics.active_job_openings ?? 0}
          icon={CheckCircle2}
        />
        <OppMetricCard
          label="Active Internships"
          value={analytics.active_internships ?? 0}
          icon={GraduationCap}
        />
        <OppMetricCard
          label="Draft Opportunities"
          value={analytics.draft_opportunities ?? 0}
          icon={FileEdit}
        />
        <OppMetricCard
          label="Expired / Deadline Passed"
          value={analytics.expired_opportunities ?? 0}
          icon={Clock}
        />
        <OppMetricCard
          label="Total Student Applications"
          value={analytics.total_applications ?? 0}
          icon={Users}
        />
        <OppMetricCard
          label="Shortlisted Students"
          value={analytics.shortlisted_students ?? 0}
          icon={Sparkles}
        />
        <OppMetricCard
          label="Selected Students"
          value={analytics.selected_students ?? 0}
          icon={Award}
        />
      </div>

      {/* Mode Switch Tabs + Opportunity Type Tabs */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-[#141414] border border-[#262626] rounded-2xl p-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { id: 'all', label: 'All Opportunities' },
            { id: 'job', label: 'Jobs Only' },
            { id: 'internship', label: 'Internships Only' },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => {
                setOppTypeTab(t.id);
                setPanelView('directory');
                setPage(1);
              }}
              className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer ${
                panelView === 'directory' && oppTypeTab === t.id
                  ? 'bg-[#D6B46A] text-black font-bold'
                  : 'bg-[#101010] text-[#B8B8B8] border border-[#242424] hover:border-[#D6B46A]/45'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setPanelView('directory')}
            className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer ${
              panelView === 'directory'
                ? 'bg-[#1F1F1F] text-[#D6B46A] border border-[#D6B46A]/45'
                : 'bg-[#101010] text-[#9A9A9A] border border-[#242424]'
            }`}
          >
            <List className="w-3.5 h-3.5" />
            <span>Listings</span>
          </button>

          <button
            type="button"
            onClick={() => setPanelView('analytics')}
            className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer ${
              panelView === 'analytics'
                ? 'bg-[#D6B46A] text-black font-bold'
                : 'bg-[#101010] text-[#9A9A9A] border border-[#242424] hover:border-[#D6B46A]/45'
            }`}
          >
            <BarChart3 className="w-3.5 h-3.5" />
            <span>Analytics</span>
          </button>

          {panelView === 'directory' && (
            <div className="hidden sm:flex items-center bg-[#101010] border border-[#242424] rounded-xl p-0.5 ml-1">
              <button
                type="button"
                aria-label="Card layout"
                onClick={() => setLayoutMode('cards')}
                className={`p-1.5 rounded-lg cursor-pointer ${
                  layoutMode === 'cards' ? 'bg-[#D6B46A] text-black' : 'text-[#8E8E8E]'
                }`}
              >
                <LayoutGrid className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                aria-label="Table layout"
                onClick={() => setLayoutMode('table')}
                className={`p-1.5 rounded-lg cursor-pointer ${
                  layoutMode === 'table' ? 'bg-[#D6B46A] text-black' : 'text-[#8E8E8E]'
                }`}
              >
                <List className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Error State */}
      {error && (
        <div className="bg-red-500/10 border border-red-500/40 rounded-2xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
            <div>
              <div className="text-sm font-bold text-red-300">Failed to Load Opportunities</div>
              <div className="text-xs text-red-200/85 mt-0.5">{error}</div>
            </div>
          </div>
          <button
            type="button"
            onClick={fetchOpportunities}
            className="px-4 py-2 rounded-xl bg-red-500/20 hover:bg-red-500/30 text-xs font-bold text-white cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* DIRECTORY VIEW */}
      {panelView === 'directory' && (
        <div className="space-y-5">
          {/* Search & Filters */}
          <div className="bg-[#141414] border border-[#262626] rounded-2xl p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <div className="relative sm:col-span-2 lg:col-span-1">
              <Search className="w-3.5 h-3.5 text-[#7A7A7A] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search title, company, skill..."
                className="w-full bg-[#121212] border border-[#2A2A2A] focus:border-[#D6B46A] rounded-xl pl-8 pr-3 py-2 text-xs text-white placeholder-[#6B6B6B] outline-none"
              />
            </div>

            <select
              value={oppStatus}
              onChange={(e) => {
                setOppStatus(e.target.value);
                setPage(1);
              }}
              className={FILTER_INPUT_CLS}
            >
              <option value="all">All Statuses</option>
              {OPPORTUNITY_STATUS_OPTIONS.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>

            <select
              value={companyId}
              onChange={(e) => {
                setCompanyId(e.target.value);
                setPage(1);
              }}
              className={FILTER_INPUT_CLS}
            >
              <option value="all">All Companies</option>
              {companies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>

            <select
              value={department}
              onChange={(e) => {
                setDepartment(e.target.value);
                setPage(1);
              }}
              className={FILTER_INPUT_CLS}
            >
              <option value="all">All Departments</option>
              {departments.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>

            <div className="flex gap-2">
              <select
                value={`${sortBy}:${sortOrder}`}
                onChange={(e) => {
                  const [sb, so] = e.target.value.split(':');
                  setSortBy(sb);
                  setSortOrder(so);
                  setPage(1);
                }}
                className={FILTER_INPUT_CLS}
              >
                <option value="created_at:desc">Newest First</option>
                <option value="applications:desc">Most Applications</option>
                <option value="deadline:asc">Nearest Deadline</option>
                <option value="title:asc">Title (A–Z)</option>
                <option value="company:asc">Company (A–Z)</option>
              </select>

              <button
                type="button"
                aria-label="Refresh listings"
                onClick={fetchOpportunities}
                className="px-3 rounded-xl bg-[#121212] border border-[#2A2A2A] hover:border-[#D6B46A] text-[#D6B46A] cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </div>

          {/* Loading Skeleton */}
          {loading && !data ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {[1, 2, 3, 4, 5, 6].map((i) => (
                <div key={i} className="h-56 rounded-2xl bg-[#141414] border border-[#242424] animate-pulse" />
              ))}
            </div>
          ) : items.length === 0 ? (
            <div className="bg-[#141414] border border-dashed border-[#2B2B2B] rounded-2xl p-10 text-center space-y-3">
              <Briefcase className="w-10 h-10 text-[#D6B46A]/60 mx-auto" />
              <h3 className="text-base font-bold text-white">No Opportunities Found</h3>
              <p className="text-xs text-[#9A9A9A] max-w-md mx-auto">
                {companies.length === 0
                  ? 'Register at least one partner company in Company Management first, then publish your first Job or Internship.'
                  : 'Create a campus job or internship opening to start tracking eligibility, resumes, and AI candidate matches.'}
              </p>
              <div className="flex flex-wrap justify-center gap-2.5 pt-2">
                {companies.length === 0 && (
                  <button
                    type="button"
                    onClick={() => navigate('/placement/companies')}
                    className="px-4 py-2 rounded-xl bg-[#1B1B1B] border border-[#2F2F2F] text-xs font-semibold text-white cursor-pointer"
                  >
                    Go to Company Management
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => openCreateModal('job')}
                  className="px-4 py-2 rounded-xl bg-[#D6B46A] text-black text-xs font-bold cursor-pointer"
                >
                  + Create Job
                </button>
                <button
                  type="button"
                  onClick={() => openCreateModal('internship')}
                  className="px-4 py-2 rounded-xl bg-[#1D1D1D] border border-[#D6B46A]/45 text-[#E4C680] text-xs font-bold cursor-pointer"
                >
                  + Create Internship
                </button>
              </div>
            </div>
          ) : layoutMode === 'cards' ? (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {items.map((opp) => {
                const isIntern = opp.opportunity_type === 'internship';
                const logo = safeCompanyImageSrc(opp.company_logo_url);
                const statusBadge =
                  OPPORTUNITY_STATUS_STYLES[opp.opportunity_status] || OPPORTUNITY_STATUS_STYLES.Draft;
                const busy = rowBusyId === opp.id;

                return (
                  <div
                    key={opp.id}
                    className="bg-[#141414] border border-[#262626] hover:border-[#D6B46A]/45 rounded-2xl p-4 flex flex-col justify-between gap-4 transition"
                  >
                    <div className="space-y-3">
                      <div className="flex items-start justify-between gap-2.5">
                        <div className="flex items-start gap-3 min-w-0">
                          <div className="w-10 h-10 rounded-xl bg-[#1C1C1C] border border-[#2D2D2D] flex items-center justify-center shrink-0 overflow-hidden">
                            {logo ? (
                              <img src={logo} alt={opp.company_name} className="w-full h-full object-cover" />
                            ) : isIntern ? (
                              <GraduationCap className="w-4 h-4 text-[#D6B46A]" />
                            ) : (
                              <Building2 className="w-4 h-4 text-[#D6B46A]" />
                            )}
                          </div>
                          <div className="min-w-0">
                            <button
                              type="button"
                              onClick={() => navigate(`/placement/opportunities/${opp.id}`)}
                              className="text-sm font-bold text-white hover:text-[#D6B46A] text-left line-clamp-1 cursor-pointer"
                            >
                              {opp.title}
                            </button>
                            <div className="text-[11px] text-[#A0A0A0] truncate">{opp.company_name}</div>
                          </div>
                        </div>

                        <span className={`text-[10px] px-2.5 py-0.5 rounded-full border shrink-0 ${statusBadge}`}>
                          {opp.opportunity_status}
                        </span>
                      </div>

                      <div className="flex flex-wrap gap-1.5 text-[10px]">
                        <span className="px-2 py-0.5 rounded bg-[#D6B46A]/10 text-[#D6B46A] border border-[#D6B46A]/30 font-semibold uppercase">
                          {isIntern ? 'Internship' : 'Job'}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-[#1B1B1B] text-[#CCCCCC] border border-[#292929]">
                          {isIntern ? opp.stipend || opp.salary || 'Stipend N/A' : opp.salary || 'CTC N/A'}
                        </span>
                        {opp.work_mode && (
                          <span className="px-2 py-0.5 rounded bg-[#1B1B1B] text-[#B8B8B8] border border-[#292929]">
                            {opp.work_mode}
                          </span>
                        )}
                        {isIntern && opp.ppo_possible && (
                          <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/35">
                            PPO
                          </span>
                        )}
                      </div>

                      <div className="grid grid-cols-3 gap-2 text-center bg-[#101010] border border-[#222222] rounded-xl p-2.5">
                        <div>
                          <div className="text-xs font-bold text-emerald-300">{opp.eligible_count}</div>
                          <div className="text-[10px] text-[#8E8E8E]">Eligible</div>
                        </div>
                        <div>
                          <div className="text-xs font-bold text-white">{opp.applications_count}</div>
                          <div className="text-[10px] text-[#8E8E8E]">Applied</div>
                        </div>
                        <div>
                          <div className="text-xs font-bold text-[#D6B46A]">{opp.selected_count}</div>
                          <div className="text-[10px] text-[#8E8E8E]">Selected</div>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#929292]">
                        <span className="inline-flex items-center gap-1 truncate">
                          <MapPin className="w-3 h-3" />
                          {opp.location || 'Campus'}
                        </span>
                        {opp.application_deadline && (
                          <span className="inline-flex items-center gap-1">
                            <Calendar className="w-3 h-3" />
                            Due {opp.application_deadline}
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Card Actions */}
                    <div className="pt-3 border-t border-[#222222] flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5">
                        {opp.opportunity_status === 'Draft' && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleQuickStatus(opp, 'Applications Open')}
                            className="px-2.5 py-1.5 rounded-lg bg-[#D6B46A] text-black text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                          >
                            <Send className="w-3 h-3" />
                            <span>Publish</span>
                          </button>
                        )}
                        {opp.opportunity_status === 'Applications Open' && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleQuickStatus(opp, 'Applications Paused')}
                            className="px-2.5 py-1.5 rounded-lg bg-amber-500/15 border border-amber-500/35 text-amber-300 text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer"
                          >
                            <PauseCircle className="w-3 h-3" />
                            <span>Pause</span>
                          </button>
                        )}
                        {(opp.opportunity_status === 'Applications Paused' ||
                          opp.opportunity_status === 'Published') && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleQuickStatus(opp, 'Applications Open')}
                            className="px-2.5 py-1.5 rounded-lg bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer"
                          >
                            <PlayCircle className="w-3 h-3" />
                            <span>Open</span>
                          </button>
                        )}
                        <button
                          type="button"
                          title="Edit opportunity"
                          onClick={() => openEditModal(opp)}
                          className="p-1.5 rounded-lg bg-[#1A1A1A] hover:bg-[#242424] border border-[#2C2C2C] text-[#CCCCCC] cursor-pointer"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          title="Duplicate opportunity"
                          disabled={busy}
                          onClick={() => handleDuplicate(opp)}
                          className="p-1.5 rounded-lg bg-[#1A1A1A] hover:bg-[#242424] border border-[#2C2C2C] text-[#CCCCCC] cursor-pointer"
                        >
                          <Copy className="w-3.5 h-3.5" />
                        </button>
                      </div>

                      <button
                        type="button"
                        onClick={() => navigate(`/placement/opportunities/${opp.id}`)}
                        className="px-3 py-1.5 rounded-lg bg-[#1C1C1C] hover:bg-[#D6B46A] hover:text-black border border-[#2E2E2E] text-[11px] font-semibold text-[#E4C680] inline-flex items-center gap-1 transition cursor-pointer"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        <span>Manage</span>
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="bg-[#141414] border border-[#262626] rounded-2xl overflow-x-auto">
              <table className="w-full text-left text-xs min-w-[780px]">
                <thead className="bg-[#101010] border-b border-[#242424] text-[#8E8E8E]">
                  <tr>
                    <th className="py-3 px-4 font-semibold">Opportunity</th>
                    <th className="py-3 px-3 font-semibold">Type</th>
                    <th className="py-3 px-3 font-semibold">Package / Stipend</th>
                    <th className="py-3 px-3 font-semibold">Eligible</th>
                    <th className="py-3 px-3 font-semibold">Applied</th>
                    <th className="py-3 px-3 font-semibold">Status</th>
                    <th className="py-3 px-4 text-right font-semibold">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#202020]">
                  {items.map((opp) => {
                    const isIntern = opp.opportunity_type === 'internship';
                    const statusBadge =
                      OPPORTUNITY_STATUS_STYLES[opp.opportunity_status] || OPPORTUNITY_STATUS_STYLES.Draft;
                    return (
                      <tr key={opp.id} className="hover:bg-[#191919]/70 transition">
                        <td className="py-3 px-4">
                          <button
                            type="button"
                            onClick={() => navigate(`/placement/opportunities/${opp.id}`)}
                            className="font-bold text-white hover:text-[#D6B46A] block text-left cursor-pointer"
                          >
                            {opp.title}
                          </button>
                          <div className="text-[11px] text-[#8E8E8E]">{opp.company_name}</div>
                        </td>
                        <td className="py-3 px-3 text-[#CCCCCC]">
                          {isIntern ? 'Internship' : 'Job'}
                        </td>
                        <td className="py-3 px-3 text-[#D6B46A] font-medium">
                          {isIntern ? opp.stipend || opp.salary || '—' : opp.salary || '—'}
                        </td>
                        <td className="py-3 px-3 text-emerald-300 font-semibold">{opp.eligible_count}</td>
                        <td className="py-3 px-3 text-white font-semibold">{opp.applications_count}</td>
                        <td className="py-3 px-3">
                          <span className={`text-[10px] px-2.5 py-0.5 rounded-full border ${statusBadge}`}>
                            {opp.opportunity_status}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => openEditModal(opp)}
                              className="px-2.5 py-1 rounded-lg bg-[#1B1B1B] border border-[#2D2D2D] text-[11px] text-[#CCCCCC] cursor-pointer"
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => navigate(`/placement/opportunities/${opp.id}`)}
                              className="px-2.5 py-1 rounded-lg bg-[#D6B46A] text-black text-[11px] font-bold cursor-pointer"
                            >
                              Manage
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between pt-2 text-xs text-[#A0A0A0]">
              <span>
                Page {page} of {totalPages} ({data?.total || 0} opportunities)
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="p-2 rounded-xl bg-[#141414] border border-[#262626] disabled:opacity-40 cursor-pointer"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="p-2 rounded-xl bg-[#141414] border border-[#262626] disabled:opacity-40 cursor-pointer"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ANALYTICS VIEW */}
      {panelView === 'analytics' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            {/* Applications per Opportunity BarChart */}
            <div className="lg:col-span-2 bg-[#141414] border border-[#262626] rounded-2xl p-5 space-y-3">
              <div>
                <h2 className="text-sm font-bold text-white">Applications & Selections per Opportunity</h2>
                <p className="text-[11px] text-[#8E8E8E]">Calculated strictly from live campus records</p>
              </div>
              {(analytics.applications_per_opportunity || []).length === 0 ? (
                <div className="h-56 flex items-center justify-center text-xs text-[#7A7A7A]">
                  No opportunities recorded yet to chart.
                </div>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics.applications_per_opportunity.slice(0, 8)}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#242424" />
                      <XAxis dataKey="title" tick={{ fill: '#9A9A9A', fontSize: 10 }} interval={0} />
                      <YAxis tick={{ fill: '#9A9A9A', fontSize: 10 }} allowDecimals={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#111111',
                          borderColor: '#2D2D2D',
                          borderRadius: '12px',
                          fontSize: '11px',
                          color: '#FFFFFF',
                        }}
                      />
                      <Bar dataKey="applications" name="Applications" fill="#D6B46A" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="shortlisted" name="Shortlisted" fill="#60A5FA" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="selected" name="Selected" fill="#34D399" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {/* Job vs Internship Distribution */}
            <div className="bg-[#141414] border border-[#262626] rounded-2xl p-5 space-y-3">
              <div>
                <h2 className="text-sm font-bold text-white">Job vs Internship Distribution</h2>
                <p className="text-[11px] text-[#8E8E8E]">Campus opportunity split</p>
              </div>
              {pieData.length === 0 ? (
                <div className="h-56 flex items-center justify-center text-xs text-[#7A7A7A]">
                  No opportunities created yet.
                </div>
              ) : (
                <>
                  <div className="h-44 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie data={pieData} dataKey="value" nameKey="name" innerRadius={40} outerRadius={68} paddingAngle={4}>
                          {pieData.map((entry) => (
                            <Cell key={entry.name} fill={entry.color} />
                          ))}
                        </Pie>
                        <Tooltip
                          contentStyle={{
                            backgroundColor: '#111111',
                            borderColor: '#2D2D2D',
                            borderRadius: '12px',
                            fontSize: '11px',
                            color: '#FFFFFF',
                          }}
                        />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-xs text-center">
                    <div className="bg-[#101010] border border-[#232323] rounded-xl p-2.5">
                      <div className="text-[11px] text-[#9A9A9A]">Jobs</div>
                      <div className="text-base font-bold text-[#D6B46A]">{analytics.job_vs_internship?.jobs || 0}</div>
                    </div>
                    <div className="bg-[#101010] border border-[#232323] rounded-xl p-2.5">
                      <div className="text-[11px] text-[#9A9A9A]">Internships</div>
                      <div className="text-base font-bold text-white">{analytics.job_vs_internship?.internships || 0}</div>
                    </div>
                  </div>
                </>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Department-wise Applications */}
            <div className="bg-[#141414] border border-[#262626] rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-bold text-white">Department-Wise Applications</h2>
              {(analytics.dept_applications || []).length === 0 ? (
                <p className="text-xs text-[#7D7D7D] py-6 text-center">No student applications recorded yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {analytics.dept_applications.map((d) => (
                    <div
                      key={d.department}
                      className="flex items-center justify-between bg-[#101010] border border-[#222222] rounded-xl px-3.5 py-2.5 text-xs"
                    >
                      <span className="font-semibold text-white">{d.department}</span>
                      <span className="px-2.5 py-0.5 rounded-full bg-[#D6B46A]/15 text-[#D6B46A] font-bold">
                        {d.applications} application(s)
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Company-wise Recruitment Stats */}
            <div className="bg-[#141414] border border-[#262626] rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-bold text-white">Company-Wise Recruitment Statistics</h2>
              {(analytics.company_stats || []).length === 0 ? (
                <p className="text-xs text-[#7D7D7D] py-6 text-center">No company opportunities recorded yet.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-[11px] text-[#8E8E8E] border-b border-[#242424]">
                      <tr>
                        <th className="py-2 pr-3">Company</th>
                        <th className="py-2 px-2">Roles</th>
                        <th className="py-2 px-2">Applied</th>
                        <th className="py-2 px-2">Shortlisted</th>
                        <th className="py-2 pl-2">Selected</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#202020]">
                      {analytics.company_stats.map((cs) => (
                        <tr key={cs.company_name}>
                          <td className="py-2.5 pr-3 font-semibold text-white">{cs.company_name}</td>
                          <td className="py-2.5 px-2 text-[#CCCCCC]">{cs.opportunities_count}</td>
                          <td className="py-2.5 px-2 text-[#CCCCCC]">{cs.applications_count}</td>
                          <td className="py-2.5 px-2 text-sky-300">{cs.shortlisted_count}</td>
                          <td className="py-2.5 pl-2 text-[#D6B46A] font-bold">{cs.selected_count}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Create / Edit Opportunity Modal */}
      <OpportunityFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        opportunity={editingOpp}
        defaultType={modalType}
        companies={companies}
        onSaved={() => {
          showToast(editingOpp ? 'Opportunity updated.' : 'New opportunity created.');
          fetchOpportunities();
        }}
      />
    </motion.div>
  );
}
