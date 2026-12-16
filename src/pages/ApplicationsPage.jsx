import React, { useCallback, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import {
  AlertCircle,
  BarChart3,
  BellRing,
  Briefcase,
  Calendar,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Edit3,
  ExternalLink,
  Eye,
  FileText,
  GraduationCap,
  Loader2,
  MapPin,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  TrendingUp,
  UserCheck,
  XCircle,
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
import { applicationsApi } from '../services/careerApi';
import {
  APPLICATION_STAGES,
  ApplicationFormModal,
  DeleteApplicationModal,
  STAGE_BADGE_STYLES,
} from '../components/applications/ApplicationModals';
import { safeExternalUrl } from '../utils/safeUrl';

const STATUS_CHART_COLORS = {
  Interested: '#64748B',
  Applied: '#3B82F6',
  'Under Review': '#6366F1',
  Shortlisted: '#F59E0B',
  Assessment: '#06B6D4',
  'Interview Scheduled': '#F97316',
  Selected: '#10B981',
  Rejected: '#EF4444',
  Withdrawn: '#9CA3AF',
};

function KpiCard({ label, value, icon: Icon, active, onClick, accent = false }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`text-left rounded-2xl p-4 border transition cursor-pointer ${
        active
          ? 'bg-orange-50 border-[#F97316] ring-2 ring-[#F97316]/15'
          : accent
          ? 'bg-gradient-to-br from-orange-50 to-white border-orange-200 hover:border-[#F97316]/60'
          : 'bg-[#F8F9FA] border-neutral-200 hover:border-neutral-300'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-[#4B5563] truncate">{label}</span>
        <div
          className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${
            active || accent
              ? 'bg-[#F97316] text-white'
              : 'bg-white border border-neutral-200 text-[#F97316]'
          }`}
        >
          <Icon className="w-3.5 h-3.5" />
        </div>
      </div>
      <div className="text-2xl font-bold text-[#111827] mt-2">{value}</div>
    </button>
  );
}

export default function ApplicationsPage({ onNavigate }) {
  const [analytics, setAnalytics] = useState(null);
  const [listData, setListData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  // Query state
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [appType, setAppType] = useState('all');
  const [sortBy, setSortBy] = useState('applied_date');
  const [sortOrder, setSortOrder] = useState('desc');
  const [page, setPage] = useState(1);

  // UI toggles & modals
  const [showCharts, setShowCharts] = useState(true);
  const [formOpen, setFormOpen] = useState(false);
  const [editingApp, setEditingApp] = useState(null);
  const [deletingApp, setDeletingApp] = useState(null);
  const [busyId, setBusyId] = useState('');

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

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [anRes, listRes] = await Promise.all([
        applicationsApi.getAnalytics(),
        applicationsApi.list({
          search: search || undefined,
          status: statusFilter,
          app_type: appType,
          sort_by: sortBy,
          sort_order: sortOrder,
          page,
          page_size: 12,
        }),
      ]);
      setAnalytics(anRes);
      setListData(listRes);
    } catch (err) {
      setError(err.message || 'Unable to load your applications.');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, appType, sortBy, sortOrder, page]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleQuickStatusChange = async (app, nextStatus) => {
    if (!nextStatus || nextStatus === app.status) return;
    setBusyId(app.id);
    try {
      await applicationsApi.updateStatus(app.id, { status: nextStatus, note: '' });
      showToast(`Moved ${app.company_name} (${app.job_title}) to "${nextStatus}".`);
      loadData();
    } catch (err) {
      showToast(err.message || 'Failed to update status.');
    } finally {
      setBusyId('');
    }
  };

  const items = listData?.items || [];
  const resumes = listData?.resumes || [];
  const totalPages = listData?.total_pages || 1;
  const an = analytics || {};

  const statusDist = an.status_distribution || [];
  const monthlyActivity = an.monthly_activity || [];
  const typePieData = [
    { name: 'Jobs', value: an.jobs_count || 0, color: '#F97316' },
    { name: 'Internships', value: an.internships_count || 0, color: '#1F2937' },
  ].filter((d) => d.value > 0);

  const upcomingInterviews = an.upcoming_interviews || [];
  const upcomingReminders = an.upcoming_reminders || [];

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="bg-white text-[#111827] rounded-3xl border border-neutral-200 shadow-sm p-4 sm:p-6 lg:p-8 space-y-6 overflow-x-hidden"
    >
      {toast && (
        <div className="px-4 py-3 rounded-xl bg-orange-50 border border-orange-200 text-[#9A3412] text-xs font-medium flex items-center justify-between gap-2">
          <span>{toast}</span>
          <button type="button" onClick={() => setToast('')} className="text-[#9A3412] hover:text-black cursor-pointer">
            ×
          </button>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-neutral-200 pb-5">
        <div>
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-orange-50 border border-orange-200 text-[#EA580C] text-[11px] font-semibold mb-2">
            <Briefcase className="w-3.5 h-3.5" />
            <span>CENTRALIZED APPLICATION TRACKER</span>
          </span>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#111827]">
            My Job &amp; Internship Applications
          </h1>
          <p className="text-xs sm:text-sm text-[#4B5563] mt-1">
            Monitor every stage from Interested to Selected, manage interviews, set follow-up reminders, and view real progress charts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          <button
            type="button"
            onClick={() => onNavigate && onNavigate('/jobs')}
            className="flex-1 sm:flex-initial px-4 py-2.5 rounded-xl bg-[#F8F9FA] hover:bg-neutral-100 border border-neutral-200 text-xs font-semibold text-[#111827] inline-flex items-center justify-center gap-1.5 cursor-pointer"
          >
            <Sparkles className="w-4 h-4 text-[#F97316]" />
            <span>Browse Jobs</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setEditingApp(null);
              setFormOpen(true);
            }}
            className="flex-1 sm:flex-initial px-4 py-2.5 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-xs font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer shadow-xs"
          >
            <Plus className="w-4 h-4" />
            <span>Add Application</span>
          </button>
        </div>
      </div>

      {/* 7 Summary KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
        <KpiCard
          label="Total Applications"
          value={an.total_applications ?? 0}
          icon={Briefcase}
          accent
          active={statusFilter === 'all'}
          onClick={() => {
            setStatusFilter('all');
            setPage(1);
          }}
        />
        <KpiCard
          label="Applied"
          value={an.applied ?? 0}
          icon={CheckCircle2}
          active={statusFilter === 'Applied'}
          onClick={() => {
            setStatusFilter(statusFilter === 'Applied' ? 'all' : 'Applied');
            setPage(1);
          }}
        />
        <KpiCard
          label="Under Review"
          value={an.under_review ?? 0}
          icon={Clock}
          active={statusFilter === 'Under Review'}
          onClick={() => {
            setStatusFilter(statusFilter === 'Under Review' ? 'all' : 'Under Review');
            setPage(1);
          }}
        />
        <KpiCard
          label="Shortlisted"
          value={an.shortlisted ?? 0}
          icon={UserCheck}
          active={statusFilter === 'Shortlisted'}
          onClick={() => {
            setStatusFilter(statusFilter === 'Shortlisted' ? 'all' : 'Shortlisted');
            setPage(1);
          }}
        />
        <KpiCard
          label="Interview Scheduled"
          value={an.interview_scheduled ?? 0}
          icon={Calendar}
          active={statusFilter === 'Interview Scheduled'}
          onClick={() => {
            setStatusFilter(statusFilter === 'Interview Scheduled' ? 'all' : 'Interview Scheduled');
            setPage(1);
          }}
        />
        <KpiCard
          label="Selected"
          value={an.selected ?? 0}
          icon={TrendingUp}
          active={statusFilter === 'Selected'}
          onClick={() => {
            setStatusFilter(statusFilter === 'Selected' ? 'all' : 'Selected');
            setPage(1);
          }}
        />
        <KpiCard
          label="Rejected"
          value={an.rejected ?? 0}
          icon={XCircle}
          active={statusFilter === 'Rejected'}
          onClick={() => {
            setStatusFilter(statusFilter === 'Rejected' ? 'all' : 'Rejected');
            setPage(1);
          }}
        />
      </div>

      {/* Upcoming Interviews & Follow-Up Reminders */}
      {(upcomingInterviews.length > 0 || upcomingReminders.length > 0) && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="rounded-2xl bg-[#F8F9FA] border border-neutral-200 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Calendar className="w-4 h-4 text-[#F97316]" />
                <h2 className="text-sm font-bold text-[#111827]">Upcoming Interviews</h2>
              </div>
              <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-orange-100 text-[#EA580C]">
                {upcomingInterviews.length}
              </span>
            </div>
            {upcomingInterviews.length === 0 ? (
              <p className="text-xs text-[#6B7280] py-2">No upcoming interviews scheduled yet.</p>
            ) : (
              <div className="space-y-2">
                {upcomingInterviews.slice(0, 4).map((iv) => {
                  const meetHref = safeExternalUrl(iv.meeting_link);
                  return (
                    <div
                      key={iv.interview_id}
                      className="bg-white border border-neutral-200 rounded-xl p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <button
                          type="button"
                          onClick={() => onNavigate && onNavigate(`/applications/${iv.application_id}`)}
                          className="text-xs font-bold text-[#111827] hover:text-[#F97316] text-left truncate block cursor-pointer"
                        >
                          {iv.company_name} — {iv.round_name}
                        </button>
                        <div className="text-[11px] text-[#4B5563] mt-0.5">
                          {iv.interview_date} {iv.interview_time ? `• ${iv.interview_time}` : ''} • {iv.location_or_mode}
                        </div>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        {meetHref && (
                          <a
                            href={meetHref}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="px-2.5 py-1 rounded-lg bg-[#F97316] hover:bg-[#EA580C] text-white text-[11px] font-semibold inline-flex items-center gap-1"
                          >
                            <span>Join</span>
                            <ExternalLink className="w-3 h-3" />
                          </a>
                        )}
                        <button
                          type="button"
                          onClick={() => onNavigate && onNavigate(`/applications/${iv.application_id}`)}
                          className="px-2.5 py-1 rounded-lg bg-neutral-100 hover:bg-neutral-200 text-[11px] font-semibold text-[#111827] cursor-pointer"
                        >
                          Timeline
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="rounded-2xl bg-[#F8F9FA] border border-neutral-200 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <BellRing className="w-4 h-4 text-[#F97316]" />
                <h2 className="text-sm font-bold text-[#111827]">Pending Follow-Up Reminders</h2>
              </div>
              <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-orange-100 text-[#EA580C]">
                {upcomingReminders.length}
              </span>
            </div>
            {upcomingReminders.length === 0 ? (
              <p className="text-xs text-[#6B7280] py-2">No pending reminders. Open any application to add follow-up alerts.</p>
            ) : (
              <div className="space-y-2">
                {upcomingReminders.slice(0, 4).map((rem) => (
                  <div
                    key={rem.reminder_id}
                    className="bg-white border border-neutral-200 rounded-xl p-3 flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <button
                        type="button"
                        onClick={() => onNavigate && onNavigate(`/applications/${rem.application_id}`)}
                        className="text-xs font-bold text-[#111827] hover:text-[#F97316] text-left truncate block cursor-pointer"
                      >
                        {rem.title} ({rem.company_name})
                      </button>
                      <div className="text-[11px] text-[#4B5563] mt-0.5">
                        Due {rem.remind_date} {rem.remind_time ? `• ${rem.remind_time}` : ''}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => onNavigate && onNavigate(`/applications/${rem.application_id}`)}
                      className="px-2.5 py-1 rounded-lg bg-neutral-100 hover:bg-neutral-200 text-[11px] font-semibold text-[#111827] shrink-0 cursor-pointer"
                    >
                      Open
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Interactive Analytics Toggle + Charts */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <BarChart3 className="w-4 h-4 text-[#F97316]" />
            <h2 className="text-sm font-bold text-[#111827]">Application Analytics</h2>
          </div>
          <button
            type="button"
            onClick={() => setShowCharts((v) => !v)}
            className="text-xs font-semibold text-[#F97316] hover:underline cursor-pointer"
          >
            {showCharts ? 'Hide Charts' : 'Show Charts'}
          </button>
        </div>

        {showCharts && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {/* Status Distribution */}
            <div className="bg-[#F8F9FA] border border-neutral-200 rounded-2xl p-4 space-y-2">
              <div className="text-xs font-bold text-[#111827]">Application Status Distribution</div>
              {statusDist.length === 0 ? (
                <div className="h-48 flex items-center justify-center text-xs text-[#6B7280]">
                  Add or track applications to see stage distribution.
                </div>
              ) : (
                <div className="h-52 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={statusDist}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                      <XAxis dataKey="status" tick={{ fill: '#4B5563', fontSize: 10 }} />
                      <YAxis allowDecimals={false} tick={{ fill: '#4B5563', fontSize: 10 }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#FFFFFF',
                          borderColor: '#E5E7EB',
                          borderRadius: '12px',
                          fontSize: '12px',
                          color: '#111827',
                        }}
                      />
                      <Bar dataKey="count" name="Applications" radius={[6, 6, 0, 0]}>
                        {statusDist.map((entry) => (
                          <Cell
                            key={entry.status}
                            fill={STATUS_CHART_COLORS[entry.status] || '#F97316'}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {/* Monthly Application Activity */}
            <div className="bg-[#F8F9FA] border border-neutral-200 rounded-2xl p-4 space-y-2">
              <div className="text-xs font-bold text-[#111827]">Monthly Application Activity</div>
              {monthlyActivity.every((m) => m.count === 0) ? (
                <div className="h-48 flex items-center justify-center text-xs text-[#6B7280]">
                  No monthly application activity recorded yet.
                </div>
              ) : (
                <div className="h-52 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={monthlyActivity}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                      <XAxis dataKey="label" tick={{ fill: '#4B5563', fontSize: 10 }} />
                      <YAxis allowDecimals={false} tick={{ fill: '#4B5563', fontSize: 10 }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#FFFFFF',
                          borderColor: '#E5E7EB',
                          borderRadius: '12px',
                          fontSize: '12px',
                          color: '#111827',
                        }}
                      />
                      <Bar dataKey="jobs" name="Jobs" stackId="a" fill="#F97316" radius={[0, 0, 0, 0]} />
                      <Bar dataKey="internships" name="Internships" stackId="a" fill="#1F2937" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {/* Job vs Internship */}
            <div className="bg-[#F8F9FA] border border-neutral-200 rounded-2xl p-4 space-y-2">
              <div className="text-xs font-bold text-[#111827]">Job vs Internship Applications</div>
              {typePieData.length === 0 ? (
                <div className="h-48 flex items-center justify-center text-xs text-[#6B7280]">
                  No jobs or internships tracked yet.
                </div>
              ) : (
                <>
                  <div className="h-40 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={typePieData}
                          dataKey="value"
                          nameKey="name"
                          innerRadius={38}
                          outerRadius={62}
                          paddingAngle={4}
                        >
                          {typePieData.map((entry) => (
                            <Cell key={entry.name} fill={entry.color} />
                          ))}
                        </Pie>
                        <Tooltip
                          contentStyle={{
                            backgroundColor: '#FFFFFF',
                            borderColor: '#E5E7EB',
                            borderRadius: '12px',
                            fontSize: '12px',
                            color: '#111827',
                          }}
                        />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-center text-xs">
                    <div className="bg-white border border-neutral-200 rounded-xl p-2">
                      <div className="text-[11px] text-[#6B7280]">Jobs</div>
                      <div className="text-base font-bold text-[#F97316]">{an.jobs_count || 0}</div>
                    </div>
                    <div className="bg-white border border-neutral-200 rounded-xl p-2">
                      <div className="text-[11px] text-[#6B7280]">Internships</div>
                      <div className="text-base font-bold text-[#111827]">{an.internships_count || 0}</div>
                    </div>
                  </div>
                </>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Error State */}
      {error && (
        <div className="p-4 rounded-2xl bg-red-50 border border-red-200 text-red-800 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={loadData}
            className="px-3.5 py-1.5 rounded-xl bg-red-600 text-white text-xs font-semibold shrink-0 cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* Search, Filters & Sort Bar */}
      <div className="bg-[#F8F9FA] border border-neutral-200 rounded-2xl p-3.5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="relative">
          <Search className="w-4 h-4 text-neutral-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search company, role, location..."
            className="w-full bg-white border border-neutral-300 focus:border-[#F97316] rounded-xl pl-9 pr-3 py-2 text-xs text-[#111827] outline-none"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="bg-white border border-neutral-300 focus:border-[#F97316] rounded-xl px-3 py-2 text-xs text-[#111827] outline-none"
        >
          <option value="all">All Pipeline Stages</option>
          {APPLICATION_STAGES.map((st) => (
            <option key={st} value={st}>
              {st}
            </option>
          ))}
        </select>

        <select
          value={appType}
          onChange={(e) => {
            setAppType(e.target.value);
            setPage(1);
          }}
          className="bg-white border border-neutral-300 focus:border-[#F97316] rounded-xl px-3 py-2 text-xs text-[#111827] outline-none"
        >
          <option value="all">Jobs &amp; Internships</option>
          <option value="Job">Jobs Only</option>
          <option value="Internship">Internships Only</option>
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
            className="flex-1 bg-white border border-neutral-300 focus:border-[#F97316] rounded-xl px-3 py-2 text-xs text-[#111827] outline-none"
          >
            <option value="applied_date:desc">Applied Date (Newest)</option>
            <option value="applied_date:asc">Applied Date (Oldest)</option>
            <option value="status:asc">Status Pipeline Order</option>
            <option value="company:asc">Company (A–Z)</option>
            <option value="updated_at:desc">Recently Updated</option>
          </select>

          <button
            type="button"
            aria-label="Refresh applications"
            onClick={loadData}
            className="px-3 rounded-xl bg-white border border-neutral-300 hover:border-[#F97316] text-[#F97316] cursor-pointer"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Loading / Empty / List Views */}
      {loading && !listData ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-24 rounded-2xl bg-neutral-100 animate-pulse" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="bg-[#F8F9FA] border border-dashed border-neutral-300 rounded-2xl p-10 text-center space-y-3">
          <Briefcase className="w-10 h-10 text-[#F97316] mx-auto" />
          <h3 className="text-base font-bold text-[#111827]">No Applications Tracked Yet</h3>
          <p className="text-xs text-[#6B7280] max-w-md mx-auto">
            Add your external job/internship applications manually or save roles directly from Bimba AI&apos;s Jobs &amp; Internships board.
          </p>
          <div className="flex flex-wrap justify-center gap-2.5 pt-2">
            <button
              type="button"
              onClick={() => onNavigate && onNavigate('/jobs')}
              className="px-4 py-2.5 rounded-xl bg-white border border-neutral-300 text-xs font-semibold text-[#111827] cursor-pointer"
            >
              Explore Matched Jobs
            </button>
            <button
              type="button"
              onClick={() => {
                setEditingApp(null);
                setFormOpen(true);
              }}
              className="px-4 py-2.5 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-xs font-bold cursor-pointer"
            >
              + Add First Application
            </button>
          </div>
        </div>
      ) : (
        <>
          {/* Desktop Table View */}
          <div className="hidden md:block bg-white border border-neutral-200 rounded-2xl overflow-x-auto">
            <table className="w-full text-left text-xs min-w-[820px]">
              <thead className="bg-[#F8F9FA] border-b border-neutral-200 text-[#4B5563]">
                <tr>
                  <th className="py-3 px-4 font-semibold">Company &amp; Role</th>
                  <th className="py-3 px-3 font-semibold">Type</th>
                  <th className="py-3 px-3 font-semibold">Applied Date</th>
                  <th className="py-3 px-3 font-semibold">Resume &amp; Compensation</th>
                  <th className="py-3 px-3 font-semibold">Status Pipeline</th>
                  <th className="py-3 px-4 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100">
                {items.map((app) => {
                  const badgeCls = STAGE_BADGE_STYLES[app.status] || STAGE_BADGE_STYLES.Applied;
                  return (
                    <tr key={app.id} className="hover:bg-orange-50/35 transition">
                      <td className="py-3.5 px-4">
                        <button
                          type="button"
                          onClick={() => onNavigate && onNavigate(`/applications/${app.id}`)}
                          className="font-bold text-sm text-[#111827] hover:text-[#F97316] text-left block cursor-pointer"
                        >
                          {app.job_title}
                        </button>
                        <div className="text-xs text-[#4B5563] mt-0.5 flex flex-wrap items-center gap-2">
                          <span className="font-medium text-[#374151]">{app.company_name}</span>
                          {app.location && (
                            <span className="inline-flex items-center gap-0.5 text-[#6B7280]">
                              • <MapPin className="w-3 h-3" /> {app.location}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="py-3.5 px-3">
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-neutral-100 border border-neutral-200 text-[11px] font-semibold text-[#374151]">
                          {app.application_type === 'Internship' ? (
                            <GraduationCap className="w-3 h-3 text-[#F97316]" />
                          ) : (
                            <Briefcase className="w-3 h-3 text-[#F97316]" />
                          )}
                          {app.application_type}
                        </span>
                      </td>
                      <td className="py-3.5 px-3 text-[#374151]">
                        <div>{app.applied_date || '—'}</div>
                        {app.next_interview_date && (
                          <div className="text-[11px] text-[#EA580C] font-semibold mt-0.5">
                            Interview: {app.next_interview_date}
                          </div>
                        )}
                      </td>
                      <td className="py-3.5 px-3">
                        <div className="text-[#111827] font-medium truncate max-w-[180px]">
                          {app.resume_used || 'Not specified'}
                        </div>
                        {app.salary && <div className="text-[11px] text-[#6B7280]">{app.salary}</div>}
                      </td>
                      <td className="py-3.5 px-3">
                        <select
                          aria-label={`Change status for ${app.company_name}`}
                          disabled={busyId === app.id}
                          value={app.status}
                          onChange={(e) => handleQuickStatusChange(app, e.target.value)}
                          className={`rounded-full px-3 py-1 text-[11px] border outline-none cursor-pointer ${badgeCls}`}
                        >
                          {APPLICATION_STAGES.map((st) => (
                            <option key={st} value={st} className="bg-white text-[#111827]">
                              {st}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => onNavigate && onNavigate(`/applications/${app.id}`)}
                            className="px-2.5 py-1.5 rounded-lg bg-[#F97316] hover:bg-[#EA580C] text-white text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer"
                          >
                            <Eye className="w-3.5 h-3.5" />
                            <span>Timeline</span>
                          </button>
                          <button
                            type="button"
                            title="Edit application"
                            onClick={() => {
                              setEditingApp(app);
                              setFormOpen(true);
                            }}
                            className="p-1.5 rounded-lg bg-neutral-100 hover:bg-neutral-200 text-[#374151] cursor-pointer"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            title="Delete application"
                            onClick={() => setDeletingApp(app)}
                            className="p-1.5 rounded-lg bg-red-50 hover:bg-red-100 text-red-600 cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Mobile Card View */}
          <div className="md:hidden space-y-3">
            {items.map((app) => {
              const badgeCls = STAGE_BADGE_STYLES[app.status] || STAGE_BADGE_STYLES.Applied;
              return (
                <div
                  key={app.id}
                  className="bg-[#F8F9FA] border border-neutral-200 rounded-2xl p-4 space-y-3"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <button
                        type="button"
                        onClick={() => onNavigate && onNavigate(`/applications/${app.id}`)}
                        className="text-sm font-bold text-[#111827] hover:text-[#F97316] text-left cursor-pointer"
                      >
                        {app.job_title}
                      </button>
                      <div className="text-xs font-medium text-[#4B5563] mt-0.5">{app.company_name}</div>
                    </div>
                    <span className={`text-[10px] px-2.5 py-0.5 rounded-full border shrink-0 ${badgeCls}`}>
                      {app.status}
                    </span>
                  </div>

                  <div className="flex flex-wrap gap-2 text-[11px] text-[#4B5563]">
                    <span className="px-2 py-0.5 rounded bg-white border border-neutral-200 font-medium">
                      {app.application_type}
                    </span>
                    {app.applied_date && <span>Applied: {app.applied_date}</span>}
                    {app.location && <span>• {app.location}</span>}
                    {app.salary && <span>• {app.salary}</span>}
                  </div>

                  {app.resume_used && (
                    <div className="text-[11px] text-[#4B5563] flex items-center gap-1.5">
                      <FileText className="w-3.5 h-3.5 text-[#F97316]" />
                      <span className="truncate">Resume: {app.resume_used}</span>
                    </div>
                  )}

                  <div>
                    <label className="block text-[10px] font-semibold uppercase tracking-wider text-[#6B7280] mb-1">
                      Quick Stage Update
                    </label>
                    <select
                      disabled={busyId === app.id}
                      value={app.status}
                      onChange={(e) => handleQuickStatusChange(app, e.target.value)}
                      className="w-full bg-white border border-neutral-300 rounded-xl px-3 py-2 text-xs text-[#111827] outline-none"
                    >
                      {APPLICATION_STAGES.map((st) => (
                        <option key={st} value={st}>
                          {st}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="pt-2 border-t border-neutral-200 flex items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => onNavigate && onNavigate(`/applications/${app.id}`)}
                      className="flex-1 py-2 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-xs font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      <Eye className="w-3.5 h-3.5" />
                      <span>View Timeline</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setEditingApp(app);
                        setFormOpen(true);
                      }}
                      className="px-3 py-2 rounded-xl bg-white border border-neutral-300 text-xs font-semibold text-[#374151] cursor-pointer"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeletingApp(app)}
                      aria-label="Delete application"
                      className="p-2 rounded-xl bg-red-50 border border-red-200 text-red-600 cursor-pointer"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {totalPages > 1 && (
            <div className="flex items-center justify-between pt-2 text-xs text-[#4B5563]">
              <span>
                Page {page} of {totalPages} ({listData?.total || 0} applications)
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="p-2 rounded-xl bg-[#F8F9FA] border border-neutral-200 disabled:opacity-40 cursor-pointer"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="p-2 rounded-xl bg-[#F8F9FA] border border-neutral-200 disabled:opacity-40 cursor-pointer"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {/* Add / Edit Modal */}
      <ApplicationFormModal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        application={editingApp}
        resumes={resumes}
        onSaved={() => {
          showToast(editingApp ? 'Application updated.' : 'New application added to tracker.');
          loadData();
        }}
      />

      {/* Delete Confirmation Modal */}
      <DeleteApplicationModal
        open={Boolean(deletingApp)}
        onClose={() => setDeletingApp(null)}
        application={deletingApp}
        onDeleted={() => {
          showToast('Application deleted.');
          loadData();
        }}
      />
    </motion.div>
  );
}
