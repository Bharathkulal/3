import React, { useCallback, useEffect, useState } from 'react';
import {
  Users,
  FileCheck2,
  Award,
  Sparkles,
  Download,
  FileSpreadsheet,
  RefreshCw,
  AlertCircle,
  Loader2,
  Target,
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { adminApi } from '../services/adminApi';
import DashboardChart from '../components/DashboardChart';

const RANGE_OPTIONS = [
  { value: '30d', label: '30D' },
  { value: '6m', label: '6M' },
  { value: '12m', label: '12M' },
];

const REPORT_TYPES = [
  { id: 'users', label: 'Users Report' },
  { id: 'resumes', label: 'Resumes Report' },
  { id: 'applications', label: 'Applications Report' },
  { id: 'placements', label: 'Placement Drives Report' },
  { id: 'ai_usage', label: 'AI Gateway Usage Report' },
];

function MetricTile({ label, value, sublabel, icon: Icon }) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-4 sm:p-5 flex flex-col justify-between">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-slate-500">{label}</span>
        <div className="w-8 h-8 rounded-lg bg-orange-50 text-orange-600 flex items-center justify-center shrink-0">
          {Icon && <Icon className="w-4 h-4" />}
        </div>
      </div>
      <div className="mt-3 text-2xl font-bold text-slate-900 tabular-nums">{value}</div>
      {sublabel && <div className="mt-1.5 text-[11px] text-slate-400">{sublabel}</div>}
    </div>
  );
}

export default function ReportsAnalytics() {
  const [range, setRange] = useState('6m');
  const [overview, setOverview] = useState({ data: null, loading: true, error: '' });
  const [trends, setTrends] = useState({ data: null, loading: true, error: '' });
  const [depts, setDepts] = useState({ data: null, loading: true, error: '' });
  const [funnel, setFunnel] = useState({ data: null, loading: true, error: '' });

  const [reportType, setReportType] = useState('users');
  const [preview, setPreview] = useState({ data: null, loading: true, error: '' });
  const [exporting, setExporting] = useState('');
  const [banner, setBanner] = useState(null);

  const showToast = (tone, msg) => {
    setBanner({ tone, msg });
    setTimeout(() => setBanner(null), 4000);
  };

  const fetchAll = useCallback(async (r = range) => {
    setOverview((s) => ({ ...s, loading: true, error: '' }));
    setTrends((s) => ({ ...s, loading: true, error: '' }));
    setDepts((s) => ({ ...s, loading: true, error: '' }));
    setFunnel((s) => ({ ...s, loading: true, error: '' }));
    try {
      const [ov, tr, dp, fn] = await Promise.all([
        adminApi.getAnalyticsOverview(r),
        adminApi.getAnalyticsTrends(r),
        adminApi.getAnalyticsDepartments(),
        adminApi.getAnalyticsFunnel(),
      ]);
      setOverview({ data: ov, loading: false, error: '' });
      setTrends({ data: tr, loading: false, error: '' });
      setDepts({ data: dp, loading: false, error: '' });
      setFunnel({ data: fn, loading: false, error: '' });
    } catch (err) {
      setOverview({ data: null, loading: false, error: err.message });
      setTrends({ data: null, loading: false, error: err.message });
      setDepts({ data: null, loading: false, error: err.message });
      setFunnel({ data: null, loading: false, error: err.message });
    }
  }, [range]);

  const fetchPreview = useCallback(async (rt = reportType) => {
    setPreview((s) => ({ ...s, loading: true, error: '' }));
    try {
      setPreview({ data: await adminApi.getReportPreview(rt), loading: false, error: '' });
    } catch (err) {
      setPreview({ data: null, loading: false, error: err.message });
    }
  }, [reportType]);

  useEffect(() => { fetchAll(range); }, [range, fetchAll]);
  useEffect(() => { fetchPreview(reportType); }, [reportType, fetchPreview]);

  const handleExport = async (fmt) => {
    setExporting(fmt);
    try {
      await adminApi.exportReport(reportType, fmt);
      showToast('success', `Exported ${reportType} report as ${fmt.toUpperCase()}.`);
    } catch (err) {
      showToast('error', err.message || 'Export failed.');
    } finally {
      setExporting('');
    }
  };

  const ov = overview.data;
  const maxFunnel = Math.max(1, ...(funnel.data?.stages || []).map((s) => s.count));

  return (
    <div className="space-y-6 min-w-0">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900">
            Reports & Analytics
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Cross-platform growth intelligence, career conversion funnel, department metrics, and CSV/Excel exports.
          </p>
        </div>
        <button
          type="button"
          onClick={() => { fetchAll(range); fetchPreview(reportType); }}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer self-start sm:self-auto"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {banner && (
        <div className={`px-4 py-2.5 rounded-xl border text-xs font-medium ${banner.tone === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-red-50 border-red-200 text-red-700'}`}>
          {banner.msg}
        </div>
      )}

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <MetricTile
          label="Total Platform Users"
          value={(ov?.total_users ?? 0).toLocaleString()}
          sublabel={`${ov?.total_students ?? 0} students registered`}
          icon={Users}
        />
        <MetricTile
          label="Resume Completion"
          value={typeof ov?.resume_completion_pct === 'number' ? `${ov.resume_completion_pct}%` : '—'}
          sublabel={`${ov?.total_resumes ?? 0} total resumes`}
          icon={FileCheck2}
        />
        <MetricTile
          label="Average ATS Score"
          value={typeof ov?.avg_ats_score === 'number' ? ov.avg_ats_score : '—'}
          sublabel="Only analyzed resumes"
          icon={Target}
        />
        <MetricTile
          label="Application Conversion"
          value={typeof ov?.placement_conversion_pct === 'number' ? `${ov.placement_conversion_pct}%` : '—'}
          sublabel={`${ov?.total_placement_offers ?? 0} placement offers`}
          icon={Award}
        />
        <MetricTile
          label="AI Success Rate"
          value={typeof ov?.ai_success_rate_pct === 'number' ? `${ov.ai_success_rate_pct}%` : '—'}
          sublabel="Across logged AI requests"
          icon={Sparkles}
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <DashboardChart
          title="Platform Activity Trends"
          subtitle="Users, resumes, applications & AI requests over time"
          filterValue={range}
          filterOptions={RANGE_OPTIONS}
          onFilterChange={setRange}
          loading={trends.loading}
          empty={!(trends.data?.series || []).some((p) => p.users || p.resumes || p.applications || p.ai_requests)}
        >
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={trends.data?.series || []} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Area type="monotone" dataKey="users" name="Users" stroke="#0F172A" fill="#0F172A" fillOpacity={0.08} strokeWidth={2} />
              <Area type="monotone" dataKey="resumes" name="Resumes" stroke="#EA580C" fill="#EA580C" fillOpacity={0.12} strokeWidth={2} />
              <Area type="monotone" dataKey="applications" name="Applications" stroke="#10B981" fill="#10B981" fillOpacity={0.1} strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </DashboardChart>

        <DashboardChart
          title="Department Performance"
          subtitle="Students, resumes, applications & offers by department"
          loading={depts.loading}
          empty={!(depts.data?.items || []).length}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={depts.data?.items || []} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
              <XAxis dataKey="department" tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="students" name="Students" fill="#0F172A" radius={[4, 4, 0, 0]} />
              <Bar dataKey="resumes" name="Resumes" fill="#EA580C" radius={[4, 4, 0, 0]} />
              <Bar dataKey="offers" name="Offers" fill="#10B981" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </DashboardChart>
      </div>

      {/* Career Conversion Funnel */}
      <section className="bg-white border border-slate-200 rounded-xl p-5">
        <h2 className="text-sm font-semibold text-slate-900">Student Career Conversion Funnel</h2>
        <p className="text-xs text-slate-500 mt-0.5 mb-4">Real unique student progression from registration through placement offers.</p>
        {funnel.loading ? (
          <div className="space-y-3 animate-pulse">{Array.from({ length: 5 }).map((_, i) => <div key={i} className="h-8 bg-slate-100 rounded" />)}</div>
        ) : (
          <div className="space-y-3">
            {(funnel.data?.stages || []).map((st) => {
              const widthPct = Math.max(2, Math.round((st.count / maxFunnel) * 100));
              return (
                <div key={st.stage} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-700">{st.stage}</span>
                    <span className="font-semibold text-slate-900 tabular-nums">
                      {st.count.toLocaleString()}
                      {typeof st.pct_of_students === 'number' && (
                        <span className="ml-1.5 text-slate-400 font-normal">({st.pct_of_students}%)</span>
                      )}
                    </span>
                  </div>
                  <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
                    <div className="h-full rounded-full bg-orange-600 transition-all duration-500" style={{ width: `${st.count === 0 ? 0 : widthPct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Exportable Reports Center */}
      <section className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="p-4 sm:p-5 border-b border-slate-100 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Report Generator & Export</h2>
            <p className="text-xs text-slate-500 mt-0.5">Preview live MongoDB records (up to 50 rows) and export full CSV or Excel files.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              aria-label="Select report type"
              className="h-9 px-3 rounded-lg bg-slate-50 border border-slate-200 text-xs font-medium text-slate-700"
            >
              {REPORT_TYPES.map((r) => <option key={r.id} value={r.id}>{r.label}</option>)}
            </select>
            <button
              type="button"
              disabled={Boolean(exporting)}
              onClick={() => handleExport('csv')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50 cursor-pointer"
            >
              {exporting === 'csv' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
              Export CSV
            </button>
            <button
              type="button"
              disabled={Boolean(exporting)}
              onClick={() => handleExport('xlsx')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-orange-600 text-white text-xs font-semibold hover:bg-orange-700 disabled:opacity-50 cursor-pointer"
            >
              {exporting === 'xlsx' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileSpreadsheet className="w-3.5 h-3.5" />}
              Export Excel
            </button>
          </div>
        </div>

        {preview.loading ? (
          <div className="p-6 space-y-2 animate-pulse">{Array.from({ length: 5 }).map((_, i) => <div key={i} className="h-9 bg-slate-100 rounded" />)}</div>
        ) : preview.error ? (
          <div className="p-8 text-center text-xs text-red-700"><AlertCircle className="w-5 h-5 mx-auto mb-1" />{preview.error}</div>
        ) : (preview.data?.rows || []).length === 0 ? (
          <div className="p-10 text-center text-xs text-slate-500">No records available for this report yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse min-w-[600px]">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  {preview.data.columns.map((c) => <th key={c} className="py-3 px-4 whitespace-nowrap">{c}</th>)}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {preview.data.rows.map((row, rIdx) => (
                  <tr key={rIdx} className="hover:bg-slate-50/70">
                    {row.map((val, cIdx) => <td key={cIdx} className="py-2.5 px-4 text-slate-700 whitespace-nowrap">{String(val ?? '')}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {preview.data && (
          <div className="px-4 sm:px-5 py-2.5 border-t border-slate-100 text-[11px] text-slate-400">
            Showing {preview.data.rows.length} of {preview.data.total_rows.toLocaleString()} total rows in preview. Exports include all rows.
          </div>
        )}
      </section>
    </div>
  );
}
