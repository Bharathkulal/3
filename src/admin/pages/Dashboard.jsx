import React, { useCallback, useEffect, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import {
  Users,
  GraduationCap,
  FileText,
  Briefcase,
  CalendarRange,
  Sparkles,
  RefreshCw,
  Calendar,
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  Cell,
} from 'recharts';
import { adminApi } from '../services/adminApi';
import StatCard from '../components/StatCard';
import DashboardChart from '../components/DashboardChart';
import RecentUsersTable from '../components/RecentUsersTable';
import RecentActivities from '../components/RecentActivities';
import SystemStatus from '../components/SystemStatus';
import AIOverviewCard from '../components/AIOverviewCard';

const RANGE_OPTIONS = [
  { value: '30d', label: '30D' },
  { value: '6m', label: '6M' },
  { value: '12m', label: '12M' },
];

const ACTIVITY_RANGE_OPTIONS = [
  { value: '30d', label: '30D' },
  { value: '90d', label: '90D' },
  { value: '12m', label: '12M' },
];

const APP_STAGE_COLORS = {
  Applied: '#64748B',
  Shortlisted: '#EA580C',
  'Interview Scheduled': '#0EA5E9',
  Selected: '#10B981',
  Rejected: '#EF4444',
  Interested: '#94A3B8',
  'Under Review': '#F59E0B',
  Assessment: '#0284C7',
  Withdrawn: '#CBD5E1',
};

function CustomTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-white border border-slate-200 rounded-lg shadow-md px-3 py-2 text-xs">
      <div className="font-semibold text-slate-900 mb-1">{label}</div>
      <div className="space-y-1">
        {payload.map((entry) => (
          <div key={entry.dataKey || entry.name} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-slate-600">
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ backgroundColor: entry.color || entry.fill }}
              />
              {entry.name}
            </span>
            <span className="font-semibold text-slate-900 tabular-nums">
              {Number(entry.value ?? 0).toLocaleString()}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function StatsSkeletonGrid() {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-4 animate-pulse">
      {Array.from({ length: 6 }).map((_, i) => (
        <div key={i} className="h-32 rounded-xl bg-white border border-slate-200 p-4 space-y-3">
          <div className="flex justify-between">
            <div className="h-3 w-20 bg-slate-200 rounded" />
            <div className="w-8 h-8 rounded-lg bg-slate-100" />
          </div>
          <div className="h-7 w-14 bg-slate-200 rounded" />
          <div className="h-2.5 w-28 bg-slate-100 rounded" />
        </div>
      ))}
    </div>
  );
}

export default function Dashboard() {
  const outlet = useOutletContext() || {};
  const { setNotifications, globalSearch = '' } = outlet;

  const [userRange, setUserRange] = useState('6m');
  const [resumeRange, setResumeRange] = useState('6m');
  const [appRange, setAppRange] = useState('6m');
  const [activityRange, setActivityRange] = useState('30d');

  const [tableSearch, setTableSearch] = useState('');
  const [tablePage, setTablePage] = useState(1);

  const [overview, setOverview] = useState({ data: null, loading: true, error: '' });
  const [userStats, setUserStats] = useState({ data: null, loading: true, error: '' });
  const [resumeStats, setResumeStats] = useState({ data: null, loading: true, error: '' });
  const [appStats, setAppStats] = useState({ data: null, loading: true, error: '' });
  const [activityStats, setActivityStats] = useState({ data: null, loading: true, error: '' });
  const [recentUsers, setRecentUsers] = useState({ data: null, loading: true, error: '' });
  const [activities, setActivities] = useState({ data: null, loading: true, error: '' });
  const [systemHealth, setSystemHealth] = useState({ data: null, loading: true, error: '' });
  const [aiStats, setAiStats] = useState({ data: null, loading: true, error: '' });
  const [refreshing, setRefreshing] = useState(false);

  const effectiveSearch = tableSearch || globalSearch;

  const fetchOverview = useCallback(async () => {
    setOverview((s) => ({ ...s, loading: !s.data, error: '' }));
    try {
      const data = await adminApi.getOverview();
      setOverview({ data, loading: false, error: '' });
    } catch (err) {
      setOverview({ data: null, loading: false, error: err.message });
    }
  }, []);

  const fetchUserStats = useCallback(async (range = userRange) => {
    setUserStats((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getUserStatistics(range);
      setUserStats({ data, loading: false, error: '' });
    } catch (err) {
      setUserStats({ data: null, loading: false, error: err.message });
    }
  }, [userRange]);

  const fetchResumeStats = useCallback(async (range = resumeRange) => {
    setResumeStats((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getResumeStatistics(range);
      setResumeStats({ data, loading: false, error: '' });
    } catch (err) {
      setResumeStats({ data: null, loading: false, error: err.message });
    }
  }, [resumeRange]);

  const fetchAppStats = useCallback(async (range = appRange) => {
    setAppStats((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getApplicationStatistics(range);
      setAppStats({ data, loading: false, error: '' });
    } catch (err) {
      setAppStats({ data: null, loading: false, error: err.message });
    }
  }, [appRange]);

  const fetchPlatformActivity = useCallback(async (range = activityRange) => {
    setActivityStats((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getPlatformActivity(range);
      setActivityStats({ data, loading: false, error: '' });
    } catch (err) {
      setActivityStats({ data: null, loading: false, error: err.message });
    }
  }, [activityRange]);

  const fetchRecentUsers = useCallback(async (search = effectiveSearch, page = tablePage) => {
    setRecentUsers((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getRecentUsers({ search, role: 'student', page, pageSize: 5 });
      setRecentUsers({ data, loading: false, error: '' });
    } catch (err) {
      setRecentUsers({ data: null, loading: false, error: err.message });
    }
  }, [effectiveSearch, tablePage]);

  const fetchActivities = useCallback(async () => {
    setActivities((s) => ({ ...s, loading: !s.data, error: '' }));
    try {
      const data = await adminApi.getRecentActivities(12);
      setActivities({ data, loading: false, error: '' });
      setNotifications?.(data.items || []);
    } catch (err) {
      setActivities({ data: null, loading: false, error: err.message });
    }
  }, [setNotifications]);

  const fetchSystemHealth = useCallback(async () => {
    setSystemHealth((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getSystemHealth();
      setSystemHealth({ data, loading: false, error: '' });
    } catch (err) {
      setSystemHealth({ data: null, loading: false, error: err.message });
    }
  }, []);

  const fetchAIStats = useCallback(async () => {
    setAiStats((s) => ({ ...s, loading: !s.data, error: '' }));
    try {
      const data = await adminApi.getAIStatistics();
      setAiStats({ data, loading: false, error: '' });
    } catch (err) {
      setAiStats({ data: null, loading: false, error: err.message });
    }
  }, []);

  useEffect(() => {
    fetchOverview();
    fetchActivities();
    fetchSystemHealth();
    fetchAIStats();
  }, [fetchOverview, fetchActivities, fetchSystemHealth, fetchAIStats]);

  useEffect(() => {
    fetchUserStats(userRange);
  }, [userRange, fetchUserStats]);

  useEffect(() => {
    fetchResumeStats(resumeRange);
  }, [resumeRange, fetchResumeStats]);

  useEffect(() => {
    fetchAppStats(appRange);
  }, [appRange, fetchAppStats]);

  useEffect(() => {
    fetchPlatformActivity(activityRange);
  }, [activityRange, fetchPlatformActivity]);

  useEffect(() => {
    setTablePage(1);
  }, [globalSearch]);

  useEffect(() => {
    const timer = setTimeout(() => {
      fetchRecentUsers(effectiveSearch, tablePage);
    }, 200);
    return () => clearTimeout(timer);
  }, [effectiveSearch, tablePage, fetchRecentUsers]);

  const handleRefreshAll = async () => {
    setRefreshing(true);
    await Promise.allSettled([
      fetchOverview(),
      fetchUserStats(userRange),
      fetchResumeStats(resumeRange),
      fetchAppStats(appRange),
      fetchPlatformActivity(activityRange),
      fetchRecentUsers(effectiveSearch, tablePage),
      fetchActivities(),
      fetchSystemHealth(),
      fetchAIStats(),
    ]);
    setRefreshing(false);
  };

  const todayFormatted = new Date().toLocaleDateString(undefined, {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });

  const ov = overview.data;
  const kpiCards = ov
    ? [
        { ...ov.total_students, icon: GraduationCap },
        { ...ov.total_users, icon: Users },
        { ...ov.total_resumes, icon: FileText },
        { ...ov.total_applications, icon: Briefcase },
        { ...ov.total_placement_drives, icon: CalendarRange },
        { ...ov.total_ai_requests, icon: Sparkles },
      ]
    : [];

  const userHasPoints = (userStats.data?.series || []).some(
    (p) => p.total_registrations > 0 || p.cumulative_users > 0
  );
  const resumeHasPoints = (resumeStats.data?.series || []).some(
    (p) => p.uploaded > 0 || p.processed > 0 || p.generated > 0 || p.failed > 0
  );
  const appHasPoints = (appStats.data?.by_status || []).some((s) => s.count > 0);
  const activitySeries =
    activityRange === '12m'
      ? activityStats.data?.monthly_series || []
      : activityStats.data?.daily_series || [];
  const activityHasPoints = activitySeries.some((p) => p.active_users > 0 || p.events_count > 0);

  return (
    <div className="space-y-6 min-w-0">
      {/* Welcome Section */}
      <section className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl sm:text-[28px] font-bold tracking-tight text-slate-900">
            Welcome back, Admin
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Here&apos;s what&apos;s happening across your Bimba AI platform.
          </p>
        </div>

        <div className="flex items-center gap-2.5 flex-wrap shrink-0">
          <span className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white border border-slate-200 text-xs font-medium text-slate-600">
            <Calendar className="w-3.5 h-3.5 text-slate-400" />
            {todayFormatted}
          </span>
          <button
            type="button"
            onClick={handleRefreshAll}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-orange-600 text-white text-xs font-semibold hover:bg-orange-700 disabled:opacity-60 transition cursor-pointer shadow-xs"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            {refreshing ? 'Refreshing...' : 'Refresh'}
          </button>
        </div>
      </section>

      {/* Statistics Cards (6 KPIs) */}
      {overview.loading ? (
        <StatsSkeletonGrid />
      ) : overview.error ? (
        <div className="bg-white border border-red-200 rounded-xl p-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
          <div>
            <div className="text-sm font-semibold text-red-700">Failed to load platform overview</div>
            <p className="text-xs text-red-600 mt-0.5">{overview.error}</p>
          </div>
          <button
            type="button"
            onClick={fetchOverview}
            className="px-3.5 py-1.5 rounded-lg bg-red-600 text-white text-xs font-semibold hover:bg-red-700 transition cursor-pointer"
          >
            Retry
          </button>
        </div>
      ) : (
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-4">
          {kpiCards.map((card, idx) => (
            <StatCard
              key={card.key}
              label={card.label}
              value={card.value}
              icon={card.icon}
              growthPct={card.growth_pct}
              comparisonLabel={card.comparison_label}
              index={idx}
            />
          ))}
        </section>
      )}

      {/* Analytics Section (2x2 Charts) */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Chart 1 – User Registration Growth */}
        <DashboardChart
          title="User Registration Growth"
          subtitle="Monthly registrations, student sign-ups & cumulative growth"
          filterValue={userRange}
          filterOptions={RANGE_OPTIONS}
          onFilterChange={setUserRange}
          loading={userStats.loading}
          error={userStats.error}
          empty={!userHasPoints}
          emptyMessage="No user registration records found for this period."
          onRetry={() => fetchUserStats(userRange)}
          footer={
            userStats.data && (
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-slate-500">
                <span>
                  Active: <strong className="text-slate-800 tabular-nums">{userStats.data.active_users}</strong>
                </span>
                <span>
                  Inactive: <strong className="text-slate-800 tabular-nums">{userStats.data.inactive_users}</strong>
                </span>
                <span>
                  Officers: <strong className="text-slate-800 tabular-nums">{userStats.data.total_placement_officers}</strong>
                </span>
              </div>
            )
          }
        >
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={userStats.data?.series || []} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <defs>
                <linearGradient id="adminUserOrange" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#EA580C" stopOpacity={0.18} />
                  <stop offset="95%" stopColor="#EA580C" stopOpacity={0.01} />
                </linearGradient>
                <linearGradient id="adminStudentSlate" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#0F172A" stopOpacity={0.1} />
                  <stop offset="95%" stopColor="#0F172A" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <Tooltip content={<CustomTooltip />} />
              <Legend wrapperStyle={{ fontSize: 11, paddingTop: 8 }} />
              <Area
                type="monotone"
                dataKey="cumulative_users"
                name="Total Users"
                stroke="#EA580C"
                strokeWidth={2}
                fill="url(#adminUserOrange)"
              />
              <Area
                type="monotone"
                dataKey="cumulative_students"
                name="Students"
                stroke="#0F172A"
                strokeWidth={2}
                fill="url(#adminStudentSlate)"
              />
              <Line
                type="monotone"
                dataKey="total_registrations"
                name="New Sign-ups"
                stroke="#F59E0B"
                strokeWidth={1.75}
                dot={{ r: 2.5 }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </DashboardChart>

        {/* Chart 2 – Resume Statistics */}
        <DashboardChart
          title="Resume Statistics"
          subtitle="Uploaded, processed, generated & failed resumes"
          filterValue={resumeRange}
          filterOptions={RANGE_OPTIONS}
          onFilterChange={setResumeRange}
          loading={resumeStats.loading}
          error={resumeStats.error}
          empty={!resumeHasPoints}
          emptyMessage="No resume processing activity recorded in this period."
          onRetry={() => fetchResumeStats(resumeRange)}
          footer={
            resumeStats.data && (
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-slate-500">
                <span>
                  Uploaded: <strong className="text-slate-800 tabular-nums">{resumeStats.data.uploaded_resumes}</strong>
                </span>
                <span>
                  Processed: <strong className="text-emerald-700 tabular-nums">{resumeStats.data.processed_resumes}</strong>
                </span>
                <span>
                  Generated: <strong className="text-orange-700 tabular-nums">{resumeStats.data.generated_resumes}</strong>
                </span>
                <span>
                  Failed: <strong className="text-red-600 tabular-nums">{resumeStats.data.failed_resumes}</strong>
                </span>
              </div>
            )
          }
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={resumeStats.data?.series || []} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <Tooltip content={<CustomTooltip />} />
              <Legend wrapperStyle={{ fontSize: 11, paddingTop: 8 }} />
              <Bar dataKey="uploaded" name="Uploaded" fill="#64748B" radius={[4, 4, 0, 0]} maxBarSize={24} />
              <Bar dataKey="processed" name="Processed" fill="#10B981" radius={[4, 4, 0, 0]} maxBarSize={24} />
              <Bar dataKey="generated" name="Generated" fill="#EA580C" radius={[4, 4, 0, 0]} maxBarSize={24} />
              <Bar dataKey="failed" name="Failed" fill="#EF4444" radius={[4, 4, 0, 0]} maxBarSize={24} />
            </BarChart>
          </ResponsiveContainer>
        </DashboardChart>

        {/* Chart 3 – Application Statistics */}
        <DashboardChart
          title="Application Statistics"
          subtitle="Pipeline breakdown across application stages"
          filterValue={appRange}
          filterOptions={RANGE_OPTIONS}
          onFilterChange={setAppRange}
          loading={appStats.loading}
          error={appStats.error}
          empty={!appHasPoints}
          emptyMessage="No student applications recorded yet."
          onRetry={() => fetchAppStats(appRange)}
          footer={
            appStats.data && (
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
                <span>Total: <strong className="text-slate-800 tabular-nums">{appStats.data.total_applications}</strong></span>
                <span>Applied: <strong className="text-slate-700 tabular-nums">{appStats.data.applied}</strong></span>
                <span>Shortlisted: <strong className="text-orange-600 tabular-nums">{appStats.data.shortlisted}</strong></span>
                <span>Interview: <strong className="text-sky-600 tabular-nums">{appStats.data.interview_scheduled}</strong></span>
                <span>Selected: <strong className="text-emerald-600 tabular-nums">{appStats.data.selected}</strong></span>
                <span>Rejected: <strong className="text-red-600 tabular-nums">{appStats.data.rejected}</strong></span>
              </div>
            )
          }
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={appStats.data?.by_status || []}
              layout="vertical"
              margin={{ top: 4, right: 18, left: 10, bottom: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" horizontal={false} />
              <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <YAxis
                type="category"
                dataKey="status"
                width={118}
                tick={{ fontSize: 11, fill: '#475569' }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip content={<CustomTooltip />} />
              <Bar dataKey="count" name="Applications" radius={[0, 4, 4, 0]} maxBarSize={24}>
                {(appStats.data?.by_status || []).map((entry) => (
                  <Cell
                    key={entry.status}
                    fill={APP_STAGE_COLORS[entry.status] || '#64748B'}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </DashboardChart>

        {/* Chart 4 – Platform Activity */}
        <DashboardChart
          title="Platform Activity"
          subtitle="Daily & monthly active users derived from real event timestamps"
          filterValue={activityRange}
          filterOptions={ACTIVITY_RANGE_OPTIONS}
          onFilterChange={setActivityRange}
          loading={activityStats.loading}
          error={activityStats.error}
          empty={!activityHasPoints}
          emptyMessage="No user activity events recorded in this period."
          onRetry={() => fetchPlatformActivity(activityRange)}
          footer={
            activityStats.data && (
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-slate-500">
                <span>
                  DAU (24h): <strong className="text-slate-900 tabular-nums">{activityStats.data.daily_active_users}</strong>
                </span>
                <span>
                  MAU (30d): <strong className="text-orange-700 tabular-nums">{activityStats.data.monthly_active_users}</strong>
                </span>
                <span>
                  Total Events: <strong className="text-slate-800 tabular-nums">{activityStats.data.total_activity_events}</strong>
                </span>
              </div>
            )
          }
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={activitySeries} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <Tooltip content={<CustomTooltip />} />
              <Legend wrapperStyle={{ fontSize: 11, paddingTop: 8 }} />
              <Line
                type="monotone"
                dataKey="active_users"
                name="Active Users"
                stroke="#EA580C"
                strokeWidth={2.2}
                dot={{ r: 3 }}
                activeDot={{ r: 5 }}
              />
              <Line
                type="monotone"
                dataKey="events_count"
                name="Activity Events"
                stroke="#0F172A"
                strokeWidth={1.8}
                strokeDasharray="4 3"
                dot={{ r: 2 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </DashboardChart>
      </section>

      {/* Recent Students & Recent Activities */}
      <section className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        <div className="xl:col-span-2 min-w-0">
          <RecentUsersTable
            data={recentUsers.data}
            loading={recentUsers.loading}
            error={recentUsers.error}
            search={tableSearch}
            onSearchChange={(val) => {
              setTableSearch(val);
              setTablePage(1);
            }}
            page={tablePage}
            onPageChange={setTablePage}
            onRetry={() => fetchRecentUsers(effectiveSearch, tablePage)}
          />
        </div>
        <div className="min-w-0">
          <RecentActivities
            items={activities.data?.items || []}
            loading={activities.loading}
            error={activities.error}
            onRetry={fetchActivities}
          />
        </div>
      </section>

      {/* System Status & AI Service Overview */}
      <section className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <SystemStatus
          health={systemHealth.data}
          loading={systemHealth.loading}
          error={systemHealth.error}
          onRetry={fetchSystemHealth}
        />
        <AIOverviewCard
          stats={aiStats.data}
          loading={aiStats.loading}
          error={aiStats.error}
        />
      </section>
    </div>
  );
}
