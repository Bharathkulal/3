import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Activity,
  AlertCircle,
  Award,
  BarChart3,
  Bell,
  Building2,
  Calendar,
  CalendarCheck,
  CalendarClock,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Download,
  Edit3,
  ExternalLink,
  Eye,
  FileSpreadsheet,
  LayoutGrid,
  List,
  MapPin,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  UserCheck,
  Users,
  Video,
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
  ATTENDANCE_STYLES,
  DeleteInterviewModal,
  INTERVIEW_STATUS_OPTIONS,
  INTERVIEW_STATUS_STYLES,
  INTERVIEW_TYPES,
  RescheduleInterviewModal,
  RESULT_STYLES,
  ScheduleInterviewModal,
} from '../../components/placement/InterviewModals';
import { safeCompanyImageSrc } from '../../components/placement/CompanyModals';
import { safeExternalUrl } from '../../utils/safeUrl';

const STATUS_PIE_COLORS = {
  Draft: '#94A3B8',
  Scheduled: '#EA580C',
  Ongoing: '#0EA5E9',
  Completed: '#10B981',
  Rescheduled: '#F59E0B',
  Cancelled: '#EF4444',
};

const WEEK_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

function toIsoDate(d) {
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}

function getMonday(d) {
  const copy = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const day = copy.getDay(); // 0=Sun..6=Sat
  const diff = (day === 0 ? -6 : 1) - day;
  copy.setDate(copy.getDate() + diff);
  return copy;
}

function StatCard({ label, value, icon: Icon, active, onClick, highlight = false }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`text-left rounded-2xl p-4 border transition cursor-pointer ${
        active
          ? 'bg-orange-50 border-orange-500 ring-2 ring-orange-500/15'
          : highlight
          ? 'bg-gradient-to-br from-orange-50 to-white border-orange-200 hover:border-orange-400'
          : 'bg-white border-slate-200 hover:border-slate-300'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-slate-600 truncate">{label}</span>
        <div
          className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${
            active || highlight
              ? 'bg-orange-600 text-white'
              : 'bg-orange-50 border border-orange-200 text-orange-600'
          }`}
        >
          <Icon className="w-3.5 h-3.5" />
        </div>
      </div>
      <div className="text-2xl font-bold text-slate-900 mt-2">{value}</div>
    </button>
  );
}

export default function PlacementInterviewsPage() {
  const navigate = useNavigate();

  const [tab, setTab] = useState('overview'); // 'overview' | 'list' | 'calendar' | 'participants' | 'reports'
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  // List filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [companyFilter, setCompanyFilter] = useState('all');
  const [typeFilter, setTypeFilter] = useState('all');
  const [dateFilter, setDateFilter] = useState('');
  const [sortBy, setSortBy] = useState('upcoming');
  const [viewMode, setViewMode] = useState('grid');
  const [page, setPage] = useState(1);

  // Calendar state
  const [calView, setCalView] = useState('month'); // 'month' | 'week' | 'day'
  const [calCursor, setCalCursor] = useState(() => new Date());
  const [calCompany, setCalCompany] = useState('all');
  const [calType, setCalType] = useState('all');
  const [calStatus, setCalStatus] = useState('all');
  const [allCalendarItems, setAllCalendarItems] = useState([]);

  // Participants directory tab
  const [partSearch, setPartSearch] = useState('');
  const [partRows, setPartRows] = useState([]);
  const [partLoading, setPartLoading] = useState(false);

  // Reports analytics tab
  const [reportData, setReportData] = useState(null);
  const [reportLoading, setReportLoading] = useState(false);

  // Modals
  const [scheduleOpen, setScheduleOpen] = useState(false);
  const [editingInterview, setEditingInterview] = useState(null);
  const [defaultModalDate, setDefaultModalDate] = useState('');
  const [rescheduleTarget, setRescheduleTarget] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [busyId, setBusyId] = useState('');

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 3500);
  };

  const fetchList = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await placementApi.getInterviews({
        search,
        status: statusFilter,
        company_id: companyFilter,
        interview_type: typeFilter,
        date: dateFilter,
        sort: sortBy,
        page,
        page_size: 12,
      });
      setData(res);
    } catch (err) {
      setError(err.message || 'Unable to load interviews');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, companyFilter, typeFilter, dateFilter, sortBy, page]);

  useEffect(() => {
    fetchList();
  }, [fetchList]);

  const fetchCalendarItems = useCallback(async () => {
    try {
      const res = await placementApi.getInterviews({
        company_id: calCompany,
        interview_type: calType,
        status: calStatus,
        page: 1,
        page_size: 100,
      });
      setAllCalendarItems(res?.items || []);
    } catch {
      // ignore fallback to main list
    }
  }, [calCompany, calType, calStatus]);

  useEffect(() => {
    if (tab === 'calendar') {
      fetchCalendarItems();
    }
  }, [tab, fetchCalendarItems]);

  const fetchParticipants = useCallback(async () => {
    setPartLoading(true);
    try {
      const res = await placementApi.getStudentInterviewsDirectory(partSearch);
      setPartRows(res?.items || []);
    } catch (err) {
      setError(err.message || 'Unable to load participant records');
    } finally {
      setPartLoading(false);
    }
  }, [partSearch]);

  useEffect(() => {
    if (tab === 'participants') {
      fetchParticipants();
    }
  }, [tab, fetchParticipants]);

  const fetchReports = useCallback(async () => {
    setReportLoading(true);
    try {
      const res = await placementApi.getInterviewsPerformanceAnalytics();
      setReportData(res);
    } catch (err) {
      setError(err.message || 'Unable to load interview analytics');
    } finally {
      setReportLoading(false);
    }
  }, []);

  useEffect(() => {
    if (tab === 'reports') {
      fetchReports();
    }
  }, [tab, fetchReports]);

  const handleNotify = async (iv) => {
    setBusyId(iv.id);
    try {
      await placementApi.sendInterviewReminders(iv.id);
      showToast(`Reminder notifications dispatched for "${iv.interview_title}".`);
      fetchList();
    } catch (err) {
      showToast(err.message || 'Failed to send notifications');
    } finally {
      setBusyId('');
    }
  };

  const handleExportReport = async (fmt) => {
    try {
      await placementApi.exportCollegeInterviewReports(fmt);
      showToast(`Interview report exported (${fmt.toUpperCase()}).`);
    } catch (err) {
      showToast(err.message || 'Export failed');
    }
  };

  const openScheduleModal = (dateStr = '', iv = null) => {
    setDefaultModalDate(dateStr || '');
    setEditingInterview(iv);
    setScheduleOpen(true);
  };

  const analytics = data?.analytics || {};
  const items = data?.items || [];
  const companies = data?.companies || [];
  const drives = data?.drives || [];
  const existingInterviewers = data?.existing_interviewers || [];
  const todayStr = toIsoDate(new Date());

  // Calendar grid builders
  const monthDays = useMemo(() => {
    const year = calCursor.getFullYear();
    const month = calCursor.getMonth();
    const firstDay = new Date(year, month, 1);
    const startOffset = firstDay.getDay() === 0 ? 6 : firstDay.getDay() - 1;
    const gridStart = new Date(year, month, 1 - startOffset);
    return Array.from({ length: 42 }, (_, idx) => {
      const d = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + idx);
      return {
        date: d,
        iso: toIsoDate(d),
        inMonth: d.getMonth() === month,
      };
    });
  }, [calCursor]);

  const weekDays = useMemo(() => {
    const monday = getMonday(calCursor);
    return Array.from({ length: 7 }, (_, idx) => {
      const d = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + idx);
      return { date: d, iso: toIsoDate(d) };
    });
  }, [calCursor]);

  const calendarGrouped = useMemo(() => {
    const map = {};
    (allCalendarItems || []).forEach((iv) => {
      const k = iv.interview_date || '';
      if (!map[k]) map[k] = [];
      map[k].push(iv);
    });
    return map;
  }, [allCalendarItems]);

  const shiftCalendar = (dir) => {
    const d = new Date(calCursor);
    if (calView === 'month') d.setMonth(d.getMonth() + dir);
    else if (calView === 'week') d.setDate(d.getDate() + dir * 7);
    else d.setDate(d.getDate() + dir);
    setCalCursor(d);
  };

  return (
    <div className="space-y-6">
      {toast && (
        <div className="fixed bottom-5 right-5 z-50 bg-slate-900 text-white px-4 py-2.5 rounded-xl text-xs font-semibold shadow-lg flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-orange-400" /> {toast}
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-orange-700 bg-orange-50 border border-orange-200 px-2.5 py-0.5 rounded-full">
            <CalendarCheck className="w-3 h-3" /> Recruitment Scheduling
          </span>
          <h1 className="text-2xl font-bold text-slate-900 mt-1.5">Interview Management</h1>
          <p className="text-sm text-slate-600">
            Schedule interviews, coordinate panels, track attendance, evaluate candidates and publish round outcomes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => handleExportReport('csv')}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" /> CSV
          </button>
          <button
            type="button"
            onClick={() => handleExportReport('xlsx')}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer"
          >
            <FileSpreadsheet className="w-3.5 h-3.5" /> Excel
          </button>
          <button
            type="button"
            onClick={fetchList}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
          </button>
          <button
            type="button"
            onClick={() => openScheduleModal('', null)}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-sm font-semibold shadow-sm cursor-pointer"
          >
            <Plus className="w-4 h-4" /> Schedule Interview
          </button>
        </div>
      </div>

      {/* Sub-navigation Tabs */}
      <div className="flex items-center gap-1.5 overflow-x-auto bg-white border border-slate-200 rounded-2xl p-1.5">
        {[
          { id: 'overview', label: 'Overview Dashboard', icon: BarChart3 },
          { id: 'list', label: `All Interviews (${analytics.total_interviews ?? 0})`, icon: List },
          { id: 'calendar', label: 'Interview Calendar', icon: Calendar },
          { id: 'participants', label: 'Student Participants', icon: Users },
          { id: 'reports', label: 'Analytics & Reports', icon: Activity },
        ].map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition cursor-pointer ${
                active ? 'bg-orange-600 text-white shadow-sm' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <Icon className="w-3.5 h-3.5" /> {t.label}
            </button>
          );
        })}
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-red-50 border border-red-200 text-sm text-red-700 flex items-center justify-between">
          <span className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" /> {error}
          </span>
          <button
            type="button"
            onClick={fetchList}
            className="text-xs font-semibold px-3 py-1 rounded-lg bg-white border border-red-200 cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* TAB 1: OVERVIEW DASHBOARD */}
      {tab === 'overview' && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-6">
          {/* 8 Summary Cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 xl:grid-cols-8 gap-3">
            <StatCard
              label="Total Interviews"
              value={analytics.total_interviews ?? 0}
              icon={CalendarCheck}
              onClick={() => {
                setStatusFilter('all');
                setTab('list');
              }}
            />
            <StatCard
              label="Today's"
              value={analytics.todays_interviews ?? 0}
              icon={Clock}
              highlight={(analytics.todays_interviews ?? 0) > 0}
              onClick={() => {
                setDateFilter(todayStr);
                setTab('list');
              }}
            />
            <StatCard
              label="Upcoming"
              value={analytics.upcoming_interviews ?? 0}
              icon={Calendar}
              onClick={() => {
                setStatusFilter('Scheduled');
                setTab('list');
              }}
            />
            <StatCard
              label="Ongoing"
              value={analytics.ongoing_interviews ?? 0}
              icon={Activity}
              onClick={() => {
                setStatusFilter('Ongoing');
                setTab('list');
              }}
            />
            <StatCard
              label="Completed"
              value={analytics.completed_interviews ?? 0}
              icon={CheckCircle2}
              onClick={() => {
                setStatusFilter('Completed');
                setTab('list');
              }}
            />
            <StatCard
              label="Rescheduled"
              value={analytics.rescheduled_interviews ?? 0}
              icon={CalendarClock}
              onClick={() => {
                setStatusFilter('Rescheduled');
                setTab('list');
              }}
            />
            <StatCard
              label="Pending Evals"
              value={analytics.pending_evaluations ?? 0}
              icon={Sparkles}
              onClick={() => setTab('participants')}
            />
            <StatCard
              label="Selected"
              value={analytics.selected_students ?? 0}
              icon={Award}
              onClick={() => setTab('reports')}
            />
          </div>

          {/* Schedule Feeds */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            {[
              {
                title: "Today's Interview Schedule",
                list: analytics.todays_schedule || [],
                empty: 'No interviews scheduled for today.',
              },
              {
                title: 'Upcoming Interviews',
                list: analytics.upcoming_schedule || [],
                empty: 'No upcoming interviews scheduled.',
              },
              {
                title: 'Recently Completed',
                list: analytics.recently_completed || [],
                empty: 'No completed interviews yet.',
              },
            ].map((box) => (
              <div key={box.title} className="bg-white border border-slate-200 rounded-2xl p-5 flex flex-col">
                <div className="flex items-center justify-between mb-3">
                  <h2 className="text-sm font-bold text-slate-900">{box.title}</h2>
                  <button
                    type="button"
                    onClick={() => setTab('list')}
                    className="text-xs font-semibold text-orange-600 hover:text-orange-700 cursor-pointer"
                  >
                    View all
                  </button>
                </div>
                {box.list.length === 0 ? (
                  <p className="text-xs text-slate-500 py-6 text-center">{box.empty}</p>
                ) : (
                  <div className="space-y-2.5">
                    {box.list.map((iv) => (
                      <div
                        key={iv.id}
                        onClick={() => navigate(`/placement/interviews/${iv.id}`)}
                        className="p-3 rounded-xl bg-slate-50 hover:bg-orange-50/50 border border-slate-200 hover:border-orange-300 transition cursor-pointer"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="text-xs font-bold text-slate-900 truncate">{iv.interview_title}</p>
                            <p className="text-[11px] text-slate-600 truncate">
                              {iv.company_name} • {iv.job_role}
                            </p>
                          </div>
                          <span
                            className={`text-[10px] px-2 py-0.5 rounded-full border shrink-0 ${
                              INTERVIEW_STATUS_STYLES[iv.status] || INTERVIEW_STATUS_STYLES.Draft
                            }`}
                          >
                            {iv.status}
                          </span>
                        </div>
                        <div className="flex items-center justify-between text-[11px] text-slate-500 mt-2">
                          <span>
                            {iv.interview_date} • {iv.start_time}–{iv.end_time}
                          </span>
                          <span>{iv.students_count} students</span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          {/* Analytics Charts + Recent Activities */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            {/* Status Pie */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Interview Status Overview</h2>
              {(analytics.status_distribution || []).length === 0 ? (
                <p className="text-xs text-slate-500 py-10 text-center">No status distribution yet.</p>
              ) : (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={analytics.status_distribution}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="50%"
                        innerRadius={45}
                        outerRadius={78}
                        paddingAngle={3}
                      >
                        {analytics.status_distribution.map((entry) => (
                          <Cell key={entry.name} fill={STATUS_PIE_COLORS[entry.name] || '#64748B'} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
              <div className="flex flex-wrap gap-2 mt-2">
                {(analytics.status_distribution || []).map((s) => (
                  <span key={s.name} className="inline-flex items-center gap-1.5 text-[11px] text-slate-600">
                    <span
                      className="w-2.5 h-2.5 rounded-full"
                      style={{ backgroundColor: STATUS_PIE_COLORS[s.name] || '#64748B' }}
                    />
                    {s.name}: <strong>{s.value}</strong>
                  </span>
                ))}
              </div>
            </div>

            {/* Company-wise Bar */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Company-wise Interview Statistics</h2>
              {(analytics.company_wise_stats || []).length === 0 ? (
                <p className="text-xs text-slate-500 py-10 text-center">Schedule interviews to view company stats.</p>
              ) : (
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics.company_wise_stats}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="company_name" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="interviews" name="Interviews" fill="#EA580C" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="selected" name="Selected" fill="#10B981" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {/* Recent Activity */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Recent Interview Activities</h2>
              {(analytics.recent_activities || []).length === 0 ? (
                <p className="text-xs text-slate-500 py-10 text-center">No recent interview activity logged.</p>
              ) : (
                <div className="space-y-3 max-h-64 overflow-y-auto pr-1">
                  {analytics.recent_activities.map((a) => (
                    <div key={a.id} className="flex items-start gap-2.5 text-xs border-b border-slate-100 pb-2.5 last:border-0">
                      <span className="w-2 h-2 rounded-full bg-orange-600 mt-1.5 shrink-0" />
                      <div className="min-w-0">
                        <p className="font-semibold text-slate-900">{a.action}</p>
                        {a.detail && <p className="text-[11px] text-slate-600 break-words">{a.detail}</p>}
                        <p className="text-[10px] text-slate-400 mt-0.5">
                          {a.actor} • {a.timestamp?.slice(0, 16).replace('T', ' ')}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </motion.div>
      )}

      {/* TAB 2: ALL INTERVIEWS DIRECTORY */}
      {tab === 'list' && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          {/* Filters */}
          <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-col lg:flex-row gap-3 items-stretch lg:items-center justify-between">
            <div className="relative flex-1 min-w-[220px]">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search interview title, company, role, round..."
                className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-xl outline-none focus:border-orange-500"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
                className="px-3 py-2 text-xs font-medium bg-white border border-slate-300 rounded-xl outline-none"
              >
                <option value="all">All Statuses</option>
                {INTERVIEW_STATUS_OPTIONS.map((st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                ))}
              </select>

              <select
                value={companyFilter}
                onChange={(e) => {
                  setCompanyFilter(e.target.value);
                  setPage(1);
                }}
                className="px-3 py-2 text-xs font-medium bg-white border border-slate-300 rounded-xl outline-none"
              >
                <option value="all">All Companies</option>
                {companies.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.company_name}
                  </option>
                ))}
              </select>

              <select
                value={typeFilter}
                onChange={(e) => {
                  setTypeFilter(e.target.value);
                  setPage(1);
                }}
                className="px-3 py-2 text-xs font-medium bg-white border border-slate-300 rounded-xl outline-none"
              >
                <option value="all">All Types</option>
                {INTERVIEW_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>

              <input
                type="date"
                value={dateFilter}
                onChange={(e) => {
                  setDateFilter(e.target.value);
                  setPage(1);
                }}
                className="px-3 py-2 text-xs font-medium bg-white border border-slate-300 rounded-xl outline-none"
              />

              {dateFilter && (
                <button
                  type="button"
                  onClick={() => setDateFilter('')}
                  className="text-xs font-semibold text-orange-600 px-2 cursor-pointer"
                >
                  Clear date
                </button>
              )}

              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="px-3 py-2 text-xs font-medium bg-white border border-slate-300 rounded-xl outline-none"
              >
                <option value="upcoming">Sort: Earliest First</option>
                <option value="newest">Sort: Latest Date</option>
                <option value="created">Sort: Recently Created</option>
              </select>

              <div className="inline-flex rounded-xl border border-slate-300 overflow-hidden bg-slate-50">
                <button
                  type="button"
                  onClick={() => setViewMode('grid')}
                  className={`p-2 cursor-pointer ${viewMode === 'grid' ? 'bg-orange-600 text-white' : 'text-slate-600'}`}
                  title="Card View"
                >
                  <LayoutGrid className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode('table')}
                  className={`p-2 cursor-pointer ${viewMode === 'table' ? 'bg-orange-600 text-white' : 'text-slate-600'}`}
                  title="Table View"
                >
                  <List className="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>

          {loading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {[1, 2, 3].map((n) => (
                <div key={n} className="h-52 rounded-2xl bg-white border border-slate-200 animate-pulse" />
              ))}
            </div>
          ) : items.length === 0 ? (
            <div className="bg-white border border-slate-200 rounded-2xl p-10 text-center">
              <CalendarCheck className="w-10 h-10 text-slate-300 mx-auto mb-3" />
              <p className="text-sm font-bold text-slate-900">No interviews match these filters</p>
              <p className="text-xs text-slate-500 mt-1">Schedule a new interview or clear active search filters.</p>
              <button
                type="button"
                onClick={() => openScheduleModal('', null)}
                className="mt-4 inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" /> Schedule First Interview
              </button>
            </div>
          ) : viewMode === 'grid' ? (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {items.map((iv) => {
                const logoSrc = safeCompanyImageSrc(iv.company_logo);
                return (
                  <div
                    key={iv.id}
                    className="bg-white border border-slate-200 rounded-2xl p-5 hover:border-orange-300 transition flex flex-col justify-between"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex items-center gap-3 min-w-0">
                          {logoSrc ? (
                            <img src={logoSrc} alt="" className="w-10 h-10 rounded-xl object-cover border border-slate-200 shrink-0" />
                          ) : (
                            <div className="w-10 h-10 rounded-xl bg-orange-50 border border-orange-200 flex items-center justify-center text-orange-600 font-bold text-sm shrink-0">
                              {(iv.company_name || 'C').charAt(0).toUpperCase()}
                            </div>
                          )}
                          <div className="min-w-0">
                            <h3 className="text-sm font-bold text-slate-900 truncate">{iv.interview_title}</h3>
                            <p className="text-xs text-slate-600 truncate">
                              {iv.company_name} • {iv.job_role}
                            </p>
                          </div>
                        </div>
                        <span
                          className={`text-[10px] px-2.5 py-0.5 rounded-full border shrink-0 ${
                            INTERVIEW_STATUS_STYLES[iv.status] || INTERVIEW_STATUS_STYLES.Draft
                          }`}
                        >
                          {iv.status}
                        </span>
                      </div>

                      <div className="grid grid-cols-2 gap-2 text-xs text-slate-600 mt-4 bg-slate-50 rounded-xl p-3 border border-slate-200">
                        <div className="flex items-center gap-1.5 truncate">
                          <Calendar className="w-3.5 h-3.5 text-orange-600 shrink-0" />
                          <span className="truncate">{iv.interview_date}</span>
                        </div>
                        <div className="flex items-center gap-1.5 truncate">
                          <Clock className="w-3.5 h-3.5 text-orange-600 shrink-0" />
                          <span className="truncate">
                            {iv.start_time} – {iv.end_time}
                          </span>
                        </div>
                        <div className="flex items-center gap-1.5 truncate">
                          {iv.interview_mode === 'Online' ? (
                            <Video className="w-3.5 h-3.5 text-sky-600 shrink-0" />
                          ) : (
                            <MapPin className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                          )}
                          <span className="truncate">{iv.interview_mode}</span>
                        </div>
                        <div className="flex items-center gap-1.5 truncate">
                          <Users className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                          <span>{iv.students_count} Students</span>
                        </div>
                      </div>

                      <div className="flex items-center justify-between text-[11px] text-slate-500 mt-3">
                        <span>Round: <strong className="text-slate-700">{iv.interview_round}</strong></span>
                        <span>Attendance: <strong className="text-slate-700">{iv.attendance_percentage}%</strong></span>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-3 mt-4 border-t border-slate-100">
                      <button
                        type="button"
                        onClick={() => navigate(`/placement/interviews/${iv.id}`)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer"
                      >
                        <Eye className="w-3.5 h-3.5" /> Open Workspace
                      </button>

                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => openScheduleModal('', iv)}
                          title="Edit"
                          className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-600 cursor-pointer"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setRescheduleTarget(iv)}
                          title="Reschedule"
                          className="p-1.5 rounded-lg hover:bg-amber-50 text-amber-700 cursor-pointer"
                        >
                          <CalendarClock className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          disabled={busyId === iv.id}
                          onClick={() => handleNotify(iv)}
                          title="Send Reminders"
                          className="p-1.5 rounded-lg hover:bg-sky-50 text-sky-700 cursor-pointer"
                        >
                          <Bell className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeleteTarget(iv)}
                          title="Delete"
                          className="p-1.5 rounded-lg hover:bg-red-50 text-red-600 cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="bg-white border border-slate-200 rounded-2xl overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Interview & Role</th>
                    <th className="px-4 py-3 font-semibold">Company</th>
                    <th className="px-4 py-3 font-semibold">Date & Time</th>
                    <th className="px-4 py-3 font-semibold">Mode</th>
                    <th className="px-4 py-3 font-semibold">Students</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                    <th className="px-4 py-3 font-semibold text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {items.map((iv) => (
                    <tr key={iv.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <div className="font-bold text-slate-900">{iv.interview_title}</div>
                        <div className="text-slate-500">
                          {iv.job_role} • {iv.interview_round}
                        </div>
                      </td>
                      <td className="px-4 py-3 font-medium text-slate-800">{iv.company_name}</td>
                      <td className="px-4 py-3 text-slate-700">
                        <div>{iv.interview_date}</div>
                        <div className="text-slate-500">
                          {iv.start_time} – {iv.end_time}
                        </div>
                      </td>
                      <td className="px-4 py-3">{iv.interview_mode}</td>
                      <td className="px-4 py-3">
                        <span className="font-semibold text-slate-900">{iv.students_count}</span>{' '}
                        <span className="text-slate-500">({iv.attendance_percentage}% present)</span>
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`text-[10px] px-2.5 py-0.5 rounded-full border ${
                            INTERVIEW_STATUS_STYLES[iv.status] || INTERVIEW_STATUS_STYLES.Draft
                          }`}
                        >
                          {iv.status}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => navigate(`/placement/interviews/${iv.id}`)}
                          className="text-orange-600 font-semibold hover:underline mr-2.5 cursor-pointer"
                        >
                          Manage
                        </button>
                        <button
                          type="button"
                          onClick={() => setRescheduleTarget(iv)}
                          className="text-amber-700 font-semibold hover:underline mr-2.5 cursor-pointer"
                        >
                          Reschedule
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeleteTarget(iv)}
                          className="text-red-600 font-semibold hover:underline cursor-pointer"
                        >
                          Delete
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Pagination */}
          {(data?.total_pages || 1) > 1 && (
            <div className="flex items-center justify-between pt-2">
              <p className="text-xs text-slate-500">
                Page {data.page} of {data.total_pages} ({data.total} total)
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-semibold disabled:opacity-40 cursor-pointer"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={page >= (data?.total_pages || 1)}
                  onClick={() => setPage((p) => p + 1)}
                  className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-semibold disabled:opacity-40 cursor-pointer"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </motion.div>
      )}

      {/* TAB 3: INTERACTIVE CALENDAR (MONTHLY / WEEKLY / DAILY) */}
      {tab === 'calendar' && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => shiftCalendar(-1)}
                className="p-2 rounded-xl border border-slate-200 hover:bg-slate-50 cursor-pointer"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={() => setCalCursor(new Date())}
                className="px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold hover:bg-slate-50 cursor-pointer"
              >
                Today
              </button>
              <button
                type="button"
                onClick={() => shiftCalendar(1)}
                className="p-2 rounded-xl border border-slate-200 hover:bg-slate-50 cursor-pointer"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
              <h2 className="text-sm font-bold text-slate-900 ml-2">
                {calView === 'day'
                  ? toIsoDate(calCursor)
                  : calCursor.toLocaleString('en-US', { month: 'long', year: 'numeric' })}
              </h2>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                value={calCompany}
                onChange={(e) => setCalCompany(e.target.value)}
                className="px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-xl outline-none"
              >
                <option value="all">All Companies</option>
                {companies.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.company_name}
                  </option>
                ))}
              </select>
              <select
                value={calType}
                onChange={(e) => setCalType(e.target.value)}
                className="px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-xl outline-none"
              >
                <option value="all">All Types</option>
                {INTERVIEW_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
              <select
                value={calStatus}
                onChange={(e) => setCalStatus(e.target.value)}
                className="px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-xl outline-none"
              >
                <option value="all">All Statuses</option>
                {INTERVIEW_STATUS_OPTIONS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>

              <div className="inline-flex rounded-xl border border-slate-300 bg-slate-50 overflow-hidden">
                {[
                  { id: 'month', label: 'Monthly' },
                  { id: 'week', label: 'Weekly' },
                  { id: 'day', label: 'Daily' },
                ].map((v) => (
                  <button
                    key={v.id}
                    type="button"
                    onClick={() => setCalView(v.id)}
                    className={`px-3 py-1.5 text-xs font-semibold cursor-pointer ${
                      calView === v.id ? 'bg-orange-600 text-white' : 'text-slate-600 hover:bg-white'
                    }`}
                  >
                    {v.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {calView === 'month' && (
            <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
              <div className="grid grid-cols-7 bg-slate-50 border-b border-slate-200 text-center py-2 text-[11px] font-bold text-slate-600">
                {WEEK_DAYS.map((w) => (
                  <div key={w}>{w}</div>
                ))}
              </div>
              <div className="grid grid-cols-7 divide-x divide-y divide-slate-200">
                {monthDays.map((cell) => {
                  const dayEvents = calendarGrouped[cell.iso] || [];
                  const isToday = cell.iso === todayStr;
                  return (
                    <div
                      key={cell.iso}
                      className={`min-h-[110px] p-2 flex flex-col justify-between ${
                        cell.inMonth ? 'bg-white' : 'bg-slate-50/70 text-slate-400'
                      }`}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <span
                          className={`text-xs font-bold px-1.5 py-0.5 rounded-md ${
                            isToday ? 'bg-orange-600 text-white' : ''
                          }`}
                        >
                          {cell.date.getDate()}
                        </span>
                        <button
                          type="button"
                          onClick={() => openScheduleModal(cell.iso, null)}
                          title={`Schedule on ${cell.iso}`}
                          className="w-5 h-5 rounded-md hover:bg-orange-50 text-slate-400 hover:text-orange-600 flex items-center justify-center cursor-pointer"
                        >
                          <Plus className="w-3.5 h-3.5" />
                        </button>
                      </div>
                      <div className="space-y-1">
                        {dayEvents.slice(0, 3).map((ev) => (
                          <button
                            key={ev.id}
                            type="button"
                            onClick={() => navigate(`/placement/interviews/${ev.id}`)}
                            className="w-full text-left text-[10px] px-1.5 py-1 rounded-md bg-orange-50 border border-orange-200 text-orange-900 font-semibold truncate hover:bg-orange-100 cursor-pointer"
                          >
                            {ev.start_time} {ev.company_name} — {ev.interview_round}
                          </button>
                        ))}
                        {dayEvents.length > 3 && (
                          <span className="text-[10px] text-slate-500 font-medium pl-1">
                            +{dayEvents.length - 3} more
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {calView === 'week' && (
            <div className="grid grid-cols-1 md:grid-cols-7 gap-3">
              {weekDays.map((wd) => {
                const dayEvents = calendarGrouped[wd.iso] || [];
                const isToday = wd.iso === todayStr;
                return (
                  <div
                    key={wd.iso}
                    className={`bg-white border rounded-2xl p-3 flex flex-col min-h-[220px] ${
                      isToday ? 'border-orange-400 ring-2 ring-orange-500/15' : 'border-slate-200'
                    }`}
                  >
                    <div className="flex items-center justify-between pb-2 mb-2 border-b border-slate-100">
                      <div>
                        <p className="text-[11px] font-semibold text-slate-500">
                          {wd.date.toLocaleDateString('en-US', { weekday: 'short' })}
                        </p>
                        <p className="text-sm font-bold text-slate-900">{wd.iso}</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => openScheduleModal(wd.iso, null)}
                        className="p-1.5 rounded-lg bg-orange-50 text-orange-600 hover:bg-orange-100 cursor-pointer"
                      >
                        <Plus className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <div className="space-y-2 flex-1">
                      {dayEvents.length === 0 ? (
                        <p className="text-[11px] text-slate-400 text-center py-6">No interviews</p>
                      ) : (
                        dayEvents.map((ev) => (
                          <div
                            key={ev.id}
                            onClick={() => navigate(`/placement/interviews/${ev.id}`)}
                            className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 hover:border-orange-400 cursor-pointer"
                          >
                            <p className="text-[11px] font-bold text-slate-900 truncate">{ev.interview_title}</p>
                            <p className="text-[10px] text-slate-600">{ev.company_name}</p>
                            <p className="text-[10px] text-orange-700 font-semibold mt-1">
                              {ev.start_time} – {ev.end_time}
                            </p>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {calView === 'day' && (
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-base font-bold text-slate-900">Schedule for {toIsoDate(calCursor)}</h3>
                  <p className="text-xs text-slate-500">
                    Click an interview to manage panel, attendance, evaluations, or reschedule.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => openScheduleModal(toIsoDate(calCursor), null)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" /> Add on This Day
                </button>
              </div>
              {(calendarGrouped[toIsoDate(calCursor)] || []).length === 0 ? (
                <p className="text-sm text-slate-500 py-10 text-center">No interviews scheduled for this date.</p>
              ) : (
                <div className="space-y-2.5">
                  {(calendarGrouped[toIsoDate(calCursor)] || []).map((ev) => (
                    <div
                      key={ev.id}
                      className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200"
                    >
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-bold text-orange-700">
                            {ev.start_time} – {ev.end_time}
                          </span>
                          <span
                            className={`text-[10px] px-2 py-0.5 rounded-full border ${
                              INTERVIEW_STATUS_STYLES[ev.status] || INTERVIEW_STATUS_STYLES.Draft
                            }`}
                          >
                            {ev.status}
                          </span>
                        </div>
                        <h4 className="text-sm font-bold text-slate-900 mt-1">
                          {ev.interview_title} ({ev.company_name})
                        </h4>
                        <p className="text-xs text-slate-600">
                          {ev.job_role} • {ev.interview_mode} • {ev.students_count} assigned students
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setRescheduleTarget(ev)}
                          className="px-3 py-1.5 rounded-xl border border-slate-300 bg-white text-xs font-semibold text-slate-700 cursor-pointer"
                        >
                          Reschedule
                        </button>
                        <button
                          type="button"
                          onClick={() => navigate(`/placement/interviews/${ev.id}`)}
                          className="px-3 py-1.5 rounded-xl bg-orange-600 text-white text-xs font-semibold cursor-pointer"
                        >
                          Open
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </motion.div>
      )}

      {/* TAB 4: STUDENT INTERVIEW PARTICIPANTS DIRECTORY */}
      {tab === 'participants' && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="relative flex-1 max-w-md">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={partSearch}
                onChange={(e) => setPartSearch(e.target.value)}
                placeholder="Search student name, USN, department, company, role..."
                className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-xl outline-none focus:border-orange-500"
              />
            </div>
            <p className="text-xs text-slate-500">{partRows.length} interview participant records</p>
          </div>

          <div className="bg-white border border-slate-200 rounded-2xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                <tr>
                  <th className="px-4 py-3 font-semibold">Student</th>
                  <th className="px-4 py-3 font-semibold">Company & Role</th>
                  <th className="px-4 py-3 font-semibold">Round & Schedule</th>
                  <th className="px-4 py-3 font-semibold">Attendance</th>
                  <th className="px-4 py-3 font-semibold">Evaluation</th>
                  <th className="px-4 py-3 font-semibold">Result</th>
                  <th className="px-4 py-3 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {partLoading ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-10 text-center text-slate-500">
                      Loading student interview history...
                    </td>
                  </tr>
                ) : partRows.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-10 text-center text-slate-500">
                      No assigned interview participants found yet.
                    </td>
                  </tr>
                ) : (
                  partRows.map((row) => {
                    const resumeHref = safeExternalUrl(row.resume_url);
                    return (
                      <tr key={row.participant_id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3">
                          <div className="font-bold text-slate-900">{row.full_name}</div>
                          <div className="text-slate-500">
                            {row.usn || 'No USN'} • {row.department || 'General'}
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900">{row.company_name}</div>
                          <div className="text-slate-500">{row.job_role}</div>
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-medium text-slate-800">{row.interview_round}</div>
                          <div className="text-slate-500">
                            {row.interview_date} • {row.interview_time}
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`text-[10px] px-2.5 py-0.5 rounded-full border ${
                              ATTENDANCE_STYLES[row.attendance_status] || ATTENDANCE_STYLES.Pending
                            }`}
                          >
                            {row.attendance_status}
                          </span>
                        </td>
                        <td className="px-4 py-3 font-medium text-slate-800">{row.evaluation_status}</td>
                        <td className="px-4 py-3">
                          <span
                            className={`text-[10px] px-2.5 py-0.5 rounded-full border ${
                              RESULT_STYLES[row.result_status] || RESULT_STYLES['Pending Evaluation']
                            }`}
                          >
                            {row.result_status}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap space-x-2">
                          {resumeHref && (
                            <a
                              href={resumeHref}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 text-slate-700 font-semibold hover:underline"
                            >
                              Resume <ExternalLink className="w-3 h-3" />
                            </a>
                          )}
                          <button
                            type="button"
                            onClick={() => navigate(`/placement/students/${row.student_id}`)}
                            className="text-slate-700 font-semibold hover:underline cursor-pointer"
                          >
                            Profile
                          </button>
                          <button
                            type="button"
                            onClick={() => navigate(`/placement/interviews/${row.interview_id}`)}
                            className="text-orange-600 font-semibold hover:underline cursor-pointer"
                          >
                            Evaluate
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </motion.div>
      )}

      {/* TAB 5: ANALYTICS & REPORTS */}
      {tab === 'reports' && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
          {reportLoading ? (
            <div className="h-64 rounded-2xl bg-white border border-slate-200 animate-pulse" />
          ) : !reportData ? (
            <div className="bg-white border border-slate-200 rounded-2xl p-8 text-center text-sm text-slate-500">
              No analytics available yet.
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="bg-white border border-slate-200 rounded-2xl p-5">
                  <p className="text-xs font-medium text-slate-500">Total Interview Assignments</p>
                  <p className="text-2xl font-bold text-slate-900 mt-1">{reportData.total_participants}</p>
                </div>
                <div className="bg-white border border-slate-200 rounded-2xl p-5">
                  <p className="text-xs font-medium text-slate-500">Overall Attendance Rate</p>
                  <p className="text-2xl font-bold text-emerald-700 mt-1">{reportData.attendance_percentage}%</p>
                </div>
                <div className="bg-white border border-slate-200 rounded-2xl p-5">
                  <p className="text-xs font-medium text-slate-500">Progression / Selection Rate</p>
                  <p className="text-2xl font-bold text-orange-600 mt-1">{reportData.selection_percentage}%</p>
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                {/* Monthly Interview Trend */}
                <div className="bg-white border border-slate-200 rounded-2xl p-5">
                  <h3 className="text-sm font-bold text-slate-900 mb-3">Monthly Interview Statistics</h3>
                  {(reportData.monthly_statistics || []).length === 0 ? (
                    <p className="text-xs text-slate-500 py-8 text-center">No monthly history recorded.</p>
                  ) : (
                    <div className="h-56">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={reportData.monthly_statistics}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                          <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                          <Tooltip />
                          <Bar dataKey="count" name="Interviews" fill="#EA580C" radius={[6, 6, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>

                {/* Department Participation */}
                <div className="bg-white border border-slate-200 rounded-2xl p-5 overflow-x-auto">
                  <h3 className="text-sm font-bold text-slate-900 mb-3">Department-wise Interview Participation</h3>
                  {(reportData.department_participation || []).length === 0 ? (
                    <p className="text-xs text-slate-500 py-8 text-center">No participant department data yet.</p>
                  ) : (
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 text-slate-500">
                        <tr>
                          <th className="py-2">Department</th>
                          <th className="py-2">Total</th>
                          <th className="py-2">Present</th>
                          <th className="py-2">Next Round</th>
                          <th className="py-2">Selected</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {reportData.department_participation.map((d) => (
                          <tr key={d.department}>
                            <td className="py-2 font-semibold text-slate-900">{d.department}</td>
                            <td className="py-2">{d.total}</td>
                            <td className="py-2">{d.present}</td>
                            <td className="py-2 text-sky-700 font-semibold">{d.next_round}</td>
                            <td className="py-2 text-emerald-700 font-bold">{d.selected}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                {/* Round-wise Selection */}
                <div className="bg-white border border-slate-200 rounded-2xl p-5 overflow-x-auto">
                  <h3 className="text-sm font-bold text-slate-900 mb-3">Round-wise Selection Stats</h3>
                  {(reportData.round_selection_stats || []).length === 0 ? (
                    <p className="text-xs text-slate-500 py-8 text-center">No round outcomes yet.</p>
                  ) : (
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 text-slate-500">
                        <tr>
                          <th className="py-2">Round</th>
                          <th className="py-2">Candidates</th>
                          <th className="py-2">Next Round</th>
                          <th className="py-2">Selected</th>
                          <th className="py-2">Rejected</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {reportData.round_selection_stats.map((r) => (
                          <tr key={r.round_name}>
                            <td className="py-2 font-semibold text-slate-900">{r.round_name}</td>
                            <td className="py-2">{r.total}</td>
                            <td className="py-2 text-sky-700 font-semibold">{r.next_round}</td>
                            <td className="py-2 text-emerald-700 font-bold">{r.selected}</td>
                            <td className="py-2 text-red-600">{r.rejected}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>

                {/* Interviewer Performance Reports */}
                <div className="bg-white border border-slate-200 rounded-2xl p-5 overflow-x-auto">
                  <h3 className="text-sm font-bold text-slate-900 mb-3">Interviewer Evaluation Reports</h3>
                  {(reportData.interviewer_reports || []).length === 0 ? (
                    <p className="text-xs text-slate-500 py-8 text-center">No evaluations submitted yet.</p>
                  ) : (
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 text-slate-500">
                        <tr>
                          <th className="py-2">Interviewer</th>
                          <th className="py-2">Evaluations Submitted</th>
                          <th className="py-2">Average Rating Given</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {reportData.interviewer_reports.map((ir) => (
                          <tr key={ir.interviewer_name}>
                            <td className="py-2 font-semibold text-slate-900">{ir.interviewer_name}</td>
                            <td className="py-2">{ir.evaluations_count}</td>
                            <td className="py-2 font-bold text-orange-600">{ir.average_rating} / 5</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </div>
            </>
          )}
        </motion.div>
      )}

      {/* Modals */}
      <ScheduleInterviewModal
        open={scheduleOpen}
        onClose={() => setScheduleOpen(false)}
        interview={editingInterview}
        defaultDate={defaultModalDate}
        companies={companies}
        drives={drives}
        existingInterviewers={existingInterviewers}
        onSaved={() => {
          showToast(editingInterview ? 'Interview updated.' : 'Interview scheduled.');
          fetchList();
          if (tab === 'calendar') fetchCalendarItems();
        }}
      />

      <RescheduleInterviewModal
        open={Boolean(rescheduleTarget)}
        onClose={() => setRescheduleTarget(null)}
        interview={rescheduleTarget}
        onUpdated={() => {
          showToast('Interview rescheduled and students notified.');
          fetchList();
          if (tab === 'calendar') fetchCalendarItems();
        }}
      />

      <DeleteInterviewModal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        interview={deleteTarget}
        onDeleted={() => {
          showToast('Interview removed.');
          fetchList();
        }}
      />
    </div>
  );
}
