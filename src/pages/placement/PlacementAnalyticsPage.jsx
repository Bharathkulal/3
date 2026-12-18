import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Activity,
  AlertCircle,
  Award,
  BarChart3,
  Briefcase,
  Building2,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileText,
  Filter,
  GraduationCap,
  IndianRupee,
  Layers,
  Loader2,
  RefreshCw,
  RotateCcw,
  Search,
  Sparkles,
  TrendingUp,
  UserCheck,
  Users,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { placementApi } from '../../services/placementApi';

const DEFAULT_FILTERS = {
  academic_year: 'all',
  department: 'all',
  graduation_year: 'all',
  company_id: 'all',
  job_type: 'all',
  placement_status: 'all',
  min_package: '',
  max_package: '',
  search: '',
};

const REPORT_TYPES = [
  { id: 'overall', label: 'Overall Placement Report', desc: 'Department & executive placement KPIs' },
  { id: 'department', label: 'Department-wise Placement Report', desc: 'Eligibility, placement %, and package stats per branch' },
  { id: 'student', label: 'Student Placement Report', desc: 'Student placement statuses, offers, and packages' },
  { id: 'company', label: 'Company-wise Recruitment Report', desc: 'Visits, funnel counts, hires, and average CTC' },
  { id: 'salary', label: 'Salary Statistics Report', desc: 'Company-wise min, average, and highest packages' },
  { id: 'year_comparison', label: 'Academic Year Comparison Report', desc: 'Side-by-side YoY placement growth analysis' },
];

const PIE_COLORS = ['#EA580C', '#CBD5E1', '#0EA5E9', '#10B981'];

function fmtLpa(val) {
  return val !== null && val !== undefined ? `${val} LPA` : 'Not Disclosed';
}

function KpiCard({ label, value, subtext, icon: Icon, highlight = false }) {
  return (
    <div
      className={`rounded-2xl p-4 border transition ${
        highlight
          ? 'bg-gradient-to-br from-orange-50 to-white border-orange-200'
          : 'bg-white border-slate-200'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold text-slate-600 leading-tight">{label}</span>
        <div
          className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${
            highlight
              ? 'bg-orange-600 text-white'
              : 'bg-orange-50 border border-orange-200 text-orange-600'
          }`}
        >
          <Icon className="w-3.5 h-3.5" />
        </div>
      </div>
      <div className="text-xl font-extrabold text-slate-900 mt-2">{value}</div>
      {subtext && <p className="text-[10px] text-slate-500 mt-1 truncate">{subtext}</p>}
    </div>
  );
}

export default function PlacementAnalyticsPage({ defaultTab = 'overview' }) {
  const navigate = useNavigate();

  const [tab, setTab] = useState(defaultTab);
  const [filters, setFilters] = useState(DEFAULT_FILTERS);

  const [overview, setOverview] = useState(null);
  const [placementStats, setPlacementStats] = useState(null);
  const [deptStats, setDeptStats] = useState(null);
  const [salaryStats, setSalaryStats] = useState(null);
  const [companyStats, setCompanyStats] = useState(null);
  const [recruitmentStats, setRecruitmentStats] = useState(null);
  const [studentStats, setStudentStats] = useState(null);
  const [studentSlice, setStudentSlice] = useState('all'); // 'all' | 'top' | 'multi' | 'highest' | 'process' | 'awaiting'
  const [studentPage, setStudentPage] = useState(1);

  const [trends, setTrends] = useState(null);
  const [yearComp, setYearComp] = useState(null);
  const [yearA, setYearA] = useState('');
  const [yearB, setYearB] = useState('');

  const [reportType, setReportType] = useState('overall');
  const [reportPreview, setReportPreview] = useState(null);
  const [exportBusy, setExportBusy] = useState('');

  const [loading, setLoading] = useState(true);
  const [sectionLoading, setSectionLoading] = useState(false);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  useEffect(() => {
    setTab(defaultTab);
  }, [defaultTab]);

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 3500);
  };

  const loadCoreAnalytics = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [ov, pl, rec] = await Promise.all([
        placementApi.getAnalyticsOverview(filters),
        placementApi.getPlacementStatistics(filters),
        placementApi.getRecruitmentStatistics(filters),
      ]);
      setOverview(ov);
      setPlacementStats(pl);
      setRecruitmentStats(rec);
    } catch (err) {
      setError(err.message || 'Unable to load placement analytics');
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    loadCoreAnalytics();
  }, [loadCoreAnalytics]);

  const loadTabDetails = useCallback(async () => {
    setSectionLoading(true);
    try {
      if (tab === 'departments') {
        const res = await placementApi.getDepartmentStatistics(filters);
        setDeptStats(res);
      } else if (tab === 'salary') {
        const res = await placementApi.getSalaryStatistics(filters);
        setSalaryStats(res);
      } else if (tab === 'companies') {
        const res = await placementApi.getCompanyStatistics(filters);
        setCompanyStats(res);
      } else if (tab === 'students') {
        const res = await placementApi.getStudentStatistics(filters, studentPage, 20);
        setStudentStats(res);
      } else if (tab === 'trends') {
        const [tr, yc] = await Promise.all([
          placementApi.getPlacementTrends(filters),
          placementApi.getYearComparison(filters, yearA, yearB),
        ]);
        setTrends(tr);
        setYearComp(yc);
        if (!yearA && yc?.year_a) setYearA(yc.year_a);
        if (!yearB && yc?.year_b) setYearB(yc.year_b);
      } else if (tab === 'reports') {
        const rep = await placementApi.getAnalyticsReportPreview(reportType, filters, {
          year_a: yearA || undefined,
          year_b: yearB || undefined,
        });
        setReportPreview(rep);
      }
    } catch (err) {
      setError(err.message || 'Failed to load section analytics');
    } finally {
      setSectionLoading(false);
    }
  }, [tab, filters, studentPage, yearA, yearB, reportType]);

  useEffect(() => {
    loadTabDetails();
  }, [loadTabDetails]);

  const updateFilter = (key, value) => {
    setFilters((prev) => ({ ...prev, [key]: value }));
    setStudentPage(1);
  };

  const resetFilters = () => {
    setFilters(DEFAULT_FILTERS);
    setStudentPage(1);
  };

  const handleDownloadReport = async (fmt) => {
    setExportBusy(fmt);
    try {
      await placementApi.downloadAnalyticsReport(reportType, fmt, filters, {
        year_a: yearA || undefined,
        year_b: yearB || undefined,
      });
      showToast(`Downloaded ${reportType.replace('_', ' ')} report (${fmt.toUpperCase()}).`);
    } catch (err) {
      showToast(err.message || `Export failed (${fmt.toUpperCase()})`);
    } finally {
      setExportBusy('');
    }
  };

  const avail = overview?.available_filters || {};

  const displayedStudents = (() => {
    if (!studentStats) return [];
    if (studentSlice === 'top') return studentStats.top_placed_students || [];
    if (studentSlice === 'multi') return studentStats.multiple_offer_students || [];
    if (studentSlice === 'highest') return studentStats.highest_package_students || [];
    if (studentSlice === 'process') return studentStats.students_in_process || [];
    if (studentSlice === 'awaiting') return studentStats.students_awaiting_placement || [];
    return studentStats.students || [];
  })();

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
            <BarChart3 className="w-3 h-3" /> Placement Intelligence & Reports
          </span>
          <h1 className="text-2xl font-bold text-slate-900 mt-1.5">Placement Analytics Dashboard</h1>
          <p className="text-sm text-slate-600">
            Real-time placement performance, package benchmarks, company hiring funnels, YoY trends, and exportable reports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              loadCoreAnalytics();
              loadTabDetails();
            }}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading || sectionLoading ? 'animate-spin' : ''}`} /> Refresh
          </button>
          <button
            type="button"
            onClick={() => setTab('reports')}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold shadow-sm cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" /> Generate Report
          </button>
        </div>
      </div>

      {/* Global Filters */}
      <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
            <Filter className="w-3.5 h-3.5 text-orange-600" /> Global Analytics Filters
          </div>
          <button
            type="button"
            onClick={resetFilters}
            className="inline-flex items-center gap-1 text-xs font-semibold text-orange-600 hover:text-orange-700 cursor-pointer"
          >
            <RotateCcw className="w-3 h-3" /> Reset All
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-8 gap-2.5">
          <select
            value={filters.academic_year}
            onChange={(e) => updateFilter('academic_year', e.target.value)}
            aria-label="Filter by Academic Year"
            className="px-2.5 py-2 text-xs bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-orange-500"
          >
            <option value="all">All Academic Years</option>
            {(avail.academic_years || []).map((ay) => (
              <option key={ay} value={ay}>
                {ay}
              </option>
            ))}
          </select>

          <select
            value={filters.department}
            onChange={(e) => updateFilter('department', e.target.value)}
            aria-label="Filter by Department"
            className="px-2.5 py-2 text-xs bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-orange-500"
          >
            <option value="all">All Departments</option>
            {(avail.departments || []).map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>

          <select
            value={filters.graduation_year}
            onChange={(e) => updateFilter('graduation_year', e.target.value)}
            aria-label="Filter by Graduation Year"
            className="px-2.5 py-2 text-xs bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-orange-500"
          >
            <option value="all">All Grad Years</option>
            {(avail.graduation_years || []).map((gy) => (
              <option key={gy} value={gy}>
                Batch {gy}
              </option>
            ))}
          </select>

          <select
            value={filters.company_id}
            onChange={(e) => updateFilter('company_id', e.target.value)}
            aria-label="Filter by Company"
            className="px-2.5 py-2 text-xs bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-orange-500"
          >
            <option value="all">All Companies</option>
            {(avail.companies || []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            value={filters.job_type}
            onChange={(e) => updateFilter('job_type', e.target.value)}
            aria-label="Filter by Job or Internship"
            className="px-2.5 py-2 text-xs bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-orange-500"
          >
            <option value="all">Jobs & Internships</option>
            <option value="Full-Time">Full-Time Jobs</option>
            <option value="Internship">Internships</option>
          </select>

          <select
            value={filters.placement_status}
            onChange={(e) => updateFilter('placement_status', e.target.value)}
            aria-label="Filter by Placement Status"
            className="px-2.5 py-2 text-xs bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-orange-500"
          >
            <option value="all">All Statuses</option>
            {(avail.placement_statuses || []).map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </select>

          <div className="flex items-center gap-1.5">
            <input
              type="number"
              min="0"
              step="0.5"
              value={filters.min_package}
              onChange={(e) => updateFilter('min_package', e.target.value)}
              placeholder="Min LPA"
              className="w-1/2 px-2 py-2 text-xs bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-orange-500"
            />
            <input
              type="number"
              min="0"
              step="0.5"
              value={filters.max_package}
              onChange={(e) => updateFilter('max_package', e.target.value)}
              placeholder="Max LPA"
              className="w-1/2 px-2 py-2 text-xs bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-orange-500"
            />
          </div>

          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              value={filters.search}
              onChange={(e) => updateFilter('search', e.target.value)}
              placeholder="Search student / USN..."
              className="w-full pl-8 pr-2.5 py-2 text-xs bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-orange-500"
            />
          </div>
        </div>
      </div>

      {/* Section Tabs */}
      <div className="flex items-center gap-1.5 overflow-x-auto bg-white border border-slate-200 rounded-2xl p-1.5">
        {[
          { id: 'overview', label: 'Overview & Funnel', icon: BarChart3 },
          { id: 'salary', label: 'Salary & Packages', icon: IndianRupee },
          { id: 'departments', label: 'Department Analytics', icon: GraduationCap },
          { id: 'companies', label: 'Company Recruitment', icon: Building2 },
          { id: 'students', label: 'Student Performance', icon: Users },
          { id: 'trends', label: 'Trends & YoY Comparison', icon: TrendingUp },
          { id: 'reports', label: 'Reports & Export', icon: Download },
        ].map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition cursor-pointer ${
                active ? 'bg-orange-600 text-white shadow-sm' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <Icon className="w-3.5 h-3.5" /> {t.label}
            </button>
          );
        })}
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-center justify-between">
          <span className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" /> {error}
          </span>
          <button
            type="button"
            onClick={loadCoreAnalytics}
            className="px-3 py-1 rounded-lg bg-white border border-red-200 font-semibold cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* 12 Overview Summary KPI Cards */}
      {loading && !overview ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-3">
          {Array.from({ length: 12 }).map((_, idx) => (
            <div key={idx} className="h-24 rounded-2xl bg-white border border-slate-200 animate-pulse" />
          ))}
        </div>
      ) : overview && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-3">
          <KpiCard label="Total Registered Students" value={overview.total_registered_students} icon={Users} />
          <KpiCard label="Placement Eligible" value={overview.eligible_students} icon={UserCheck} />
          <KpiCard label="Total Placed Students" value={overview.placed_students} icon={Award} highlight />
          <KpiCard
            label="Not Yet Placed (Elig.)"
            value={overview.students_not_yet_placed}
            subtext={`Total unplaced: ${overview.unplaced_total_students}`}
            icon={Layers}
          />
          <KpiCard
            label="Placement Percentage"
            value={`${overview.placement_percentage}%`}
            subtext="Placed / Eligible"
            icon={TrendingUp}
            highlight
          />
          <KpiCard label="Companies Visited" value={overview.total_companies_visited} icon={Building2} />
          <KpiCard label="Total Job Offers" value={overview.total_job_offers} icon={Briefcase} />
          <KpiCard label="Total Internship Offers" value={overview.total_internship_offers} icon={Sparkles} />
          <KpiCard label="In Recruitment Process" value={overview.students_in_process} icon={Activity} />
          <KpiCard
            label="Highest Package"
            value={fmtLpa(overview.highest_package_lpa)}
            subtext={`${overview.packages_disclosed_count} disclosed`}
            icon={IndianRupee}
          />
          <KpiCard
            label="Average Package"
            value={fmtLpa(overview.average_package_lpa)}
            subtext={overview.packages_missing_count > 0 ? `${overview.packages_missing_count} undisclosed` : 'All offers disclosed'}
            icon={IndianRupee}
          />
          <KpiCard label="Median Package" value={fmtLpa(overview.median_package_lpa)} icon={IndianRupee} />
        </div>
      )}

      {/* TAB 1: OVERVIEW & RECRUITMENT FUNNEL */}
      {tab === 'overview' && overview && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Placed vs Unplaced Pie */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Placed vs Unplaced Students</h2>
              {overview.total_registered_students === 0 ? (
                <p className="text-xs text-slate-500 py-12 text-center">No student records match active filters.</p>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={placementStats?.placed_vs_unplaced || []}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="50%"
                        innerRadius={52}
                        outerRadius={86}
                        paddingAngle={3}
                      >
                        {(placementStats?.placed_vs_unplaced || []).map((entry, idx) => (
                          <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip />
                      <Legend />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {/* Recruitment Funnel */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-sm font-bold text-slate-900">Recruitment Conversion Funnel</h2>
                <span className="text-xs font-bold text-orange-700 bg-orange-50 border border-orange-200 px-2.5 py-0.5 rounded-full">
                  Conversion: {recruitmentStats?.selection_conversion_rate ?? 0}%
                </span>
              </div>
              {(recruitmentStats?.students_applied ?? 0) === 0 ? (
                <p className="text-xs text-slate-500 py-12 text-center">No campus applications recorded yet.</p>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={recruitmentStats?.funnel_stages || []} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                      <YAxis dataKey="stage" type="category" width={90} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="students_count" name="Students" fill="#EA580C" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Department Performance Bar */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Department-wise Placement Performance</h2>
              {(placementStats?.department_performance || []).length === 0 ? (
                <p className="text-xs text-slate-500 py-12 text-center">No department data available.</p>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={placementStats.department_performance}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="department" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="eligible_students" name="Eligible" fill="#94A3B8" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="placed_students" name="Placed" fill="#EA580C" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {/* Year-wise Placement % */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Year-wise Placement Percentage</h2>
              {(placementStats?.year_wise_placement || []).length === 0 ? (
                <p className="text-xs text-slate-500 py-12 text-center">No yearly history available.</p>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={placementStats.year_wise_placement}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="academic_year" tick={{ fontSize: 11 }} />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} unit="%" />
                      <Tooltip />
                      <Bar dataKey="placement_percentage" name="Placement %" fill="#0EA5E9" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>
        </motion.div>
      )}

      {/* TAB 2: SALARY & PACKAGES */}
      {tab === 'salary' && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
          {sectionLoading && !salaryStats ? (
            <div className="h-64 rounded-2xl bg-white border border-slate-200 animate-pulse" />
          ) : salaryStats && (
            <>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                <KpiCard label="Highest Package" value={fmtLpa(salaryStats.highest_package_lpa)} icon={IndianRupee} highlight />
                <KpiCard label="Average Package" value={fmtLpa(salaryStats.average_package_lpa)} icon={IndianRupee} />
                <KpiCard label="Median Package" value={fmtLpa(salaryStats.median_package_lpa)} icon={IndianRupee} />
                <KpiCard label="Minimum Disclosed" value={fmtLpa(salaryStats.minimum_package_lpa)} icon={IndianRupee} />
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <div className="bg-white border border-slate-200 rounded-2xl p-5">
                  <h2 className="text-sm font-bold text-slate-900 mb-3">Salary Distribution (LPA)</h2>
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={salaryStats.distribution}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                        <XAxis dataKey="range_label" tick={{ fontSize: 11 }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Bar dataKey="offers_count" name="Offers" fill="#EA580C" radius={[6, 6, 0, 0]} />
                        <Bar dataKey="students_count" name="Unique Students" fill="#0F172A" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="bg-white border border-slate-200 rounded-2xl p-5">
                  <h2 className="text-sm font-bold text-slate-900 mb-3">Package Comparison Across Departments</h2>
                  {(salaryStats.department_comparison || []).length === 0 ? (
                    <p className="text-xs text-slate-500 py-12 text-center">No department salary data yet.</p>
                  ) : (
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={salaryStats.department_comparison}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                          <XAxis dataKey="department" tick={{ fontSize: 11 }} />
                          <YAxis tick={{ fontSize: 11 }} unit=" LPA" />
                          <Tooltip />
                          <Legend />
                          <Bar dataKey="average_package_lpa" name="Average LPA" fill="#0EA5E9" radius={[6, 6, 0, 0]} />
                          <Bar dataKey="highest_package_lpa" name="Highest LPA" fill="#EA580C" radius={[6, 6, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>
              </div>

              <div className="bg-white border border-slate-200 rounded-2xl overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                    <tr>
                      <th className="px-4 py-3">Company</th>
                      <th className="px-4 py-3">Offers</th>
                      <th className="px-4 py-3">Min Package</th>
                      <th className="px-4 py-3">Average Package</th>
                      <th className="px-4 py-3">Highest Package</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(salaryStats.company_comparison || []).length === 0 ? (
                      <tr>
                        <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                          No disclosed offer packages available for this selection.
                        </td>
                      </tr>
                    ) : (
                      salaryStats.company_comparison.map((c) => (
                        <tr key={c.company_name}>
                          <td className="px-4 py-3 font-bold text-slate-900">{c.company_name}</td>
                          <td className="px-4 py-3">{c.offers_count}</td>
                          <td className="px-4 py-3">{fmtLpa(c.minimum_package_lpa)}</td>
                          <td className="px-4 py-3 font-semibold text-sky-700">{fmtLpa(c.average_package_lpa)}</td>
                          <td className="px-4 py-3 font-bold text-orange-600">{fmtLpa(c.highest_package_lpa)}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </motion.div>
      )}

      {/* TAB 3: DEPARTMENT ANALYTICS */}
      {tab === 'departments' && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
          {sectionLoading && !deptStats ? (
            <div className="h-64 rounded-2xl bg-white border border-slate-200 animate-pulse" />
          ) : deptStats && (
            <>
              <div className="bg-white border border-slate-200 rounded-2xl p-5">
                <h2 className="text-sm font-bold text-slate-900 mb-3">Department-wise Placement Comparison</h2>
                {(deptStats.departments || []).length === 0 ? (
                  <p className="text-xs text-slate-500 py-10 text-center">No departments found for selected filters.</p>
                ) : (
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={deptStats.departments}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                        <XAxis dataKey="department" tick={{ fontSize: 11 }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Legend />
                        <Bar dataKey="total_students" name="Registered" fill="#CBD5E1" radius={[6, 6, 0, 0]} />
                        <Bar dataKey="eligible_students" name="Eligible" fill="#64748B" radius={[6, 6, 0, 0]} />
                        <Bar dataKey="placed_students" name="Placed" fill="#EA580C" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="bg-white border border-slate-200 rounded-2xl overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                    <tr>
                      <th className="px-4 py-3">Department</th>
                      <th className="px-4 py-3">Registered</th>
                      <th className="px-4 py-3">Eligible</th>
                      <th className="px-4 py-3">Placed</th>
                      <th className="px-4 py-3">Unplaced</th>
                      <th className="px-4 py-3">Placement %</th>
                      <th className="px-4 py-3">Offers (Job/Intern)</th>
                      <th className="px-4 py-3">Avg Package</th>
                      <th className="px-4 py-3">Highest Package</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {deptStats.departments.map((d) => (
                      <tr key={d.department} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3 font-bold text-slate-900">{d.department}</td>
                        <td className="px-4 py-3">{d.total_students}</td>
                        <td className="px-4 py-3">{d.eligible_students}</td>
                        <td className="px-4 py-3 font-bold text-emerald-700">{d.placed_students}</td>
                        <td className="px-4 py-3">{d.unplaced_students}</td>
                        <td className="px-4 py-3 font-bold text-orange-600">{d.placement_percentage}%</td>
                        <td className="px-4 py-3">
                          {d.total_offers} <span className="text-slate-400">({d.job_offers}/{d.internship_offers})</span>
                        </td>
                        <td className="px-4 py-3">{fmtLpa(d.average_package_lpa)}</td>
                        <td className="px-4 py-3 font-semibold">{fmtLpa(d.highest_package_lpa)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </motion.div>
      )}

      {/* TAB 4: COMPANY RECRUITMENT ANALYTICS */}
      {tab === 'companies' && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
          {sectionLoading && !companyStats ? (
            <div className="h-64 rounded-2xl bg-white border border-slate-200 animate-pulse" />
          ) : companyStats && (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <KpiCard label="Companies Visited" value={companyStats.companies_visited} icon={Building2} />
                <KpiCard label="Companies Offering Placements" value={companyStats.companies_offering_placements} icon={Award} highlight />
              </div>

              <div className="bg-white border border-slate-200 rounded-2xl p-5">
                <h2 className="text-sm font-bold text-slate-900 mb-3">Top Recruiting Companies Comparison</h2>
                {(companyStats.top_recruiting_companies || []).length === 0 ? (
                  <p className="text-xs text-slate-500 py-10 text-center">No company hiring records available yet.</p>
                ) : (
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={companyStats.top_recruiting_companies}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                        <XAxis dataKey="company_name" tick={{ fontSize: 11 }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Legend />
                        <Bar dataKey="students_registered" name="Registered" fill="#94A3B8" radius={[6, 6, 0, 0]} />
                        <Bar dataKey="students_shortlisted" name="Shortlisted" fill="#0EA5E9" radius={[6, 6, 0, 0]} />
                        <Bar dataKey="total_offers" name="Offers" fill="#EA580C" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="bg-white border border-slate-200 rounded-2xl overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                    <tr>
                      <th className="px-4 py-3">Company & Industry</th>
                      <th className="px-4 py-3">Visits</th>
                      <th className="px-4 py-3">Registered</th>
                      <th className="px-4 py-3">Shortlisted</th>
                      <th className="px-4 py-3">Interviewed</th>
                      <th className="px-4 py-3">Selected</th>
                      <th className="px-4 py-3">Offers (Job/Intern)</th>
                      <th className="px-4 py-3">Avg Package</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {companyStats.companies.map((c) => (
                      <tr key={c.company_id || c.company_name} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3">
                          <div className="font-bold text-slate-900">{c.company_name}</div>
                          <div className="text-slate-500">{c.industry} • {c.collaboration_status}</div>
                        </td>
                        <td className="px-4 py-3">{c.recruitment_visits}</td>
                        <td className="px-4 py-3">{c.students_registered}</td>
                        <td className="px-4 py-3">{c.students_shortlisted}</td>
                        <td className="px-4 py-3">{c.students_interviewed}</td>
                        <td className="px-4 py-3 font-bold text-emerald-700">{c.students_selected}</td>
                        <td className="px-4 py-3 font-bold text-orange-600">
                          {c.total_offers} <span className="font-normal text-slate-500">({c.job_offers}/{c.internship_offers})</span>
                        </td>
                        <td className="px-4 py-3">{fmtLpa(c.average_package_lpa)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </motion.div>
      )}

      {/* TAB 5: STUDENT PERFORMANCE ANALYTICS */}
      {tab === 'students' && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          <div className="flex flex-wrap items-center gap-2 bg-white border border-slate-200 rounded-2xl p-3">
            {[
              { id: 'all', label: `All Filtered (${studentStats?.total_matching ?? 0})` },
              { id: 'top', label: 'Top Placed Students' },
              { id: 'multi', label: `Multiple Offers (${studentStats?.multiple_offer_students?.length ?? 0})` },
              { id: 'highest', label: 'Highest Packages' },
              { id: 'process', label: 'In Recruitment Process' },
              { id: 'awaiting', label: 'Awaiting Placement' },
            ].map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setStudentSlice(s.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold cursor-pointer transition ${
                  studentSlice === s.id
                    ? 'bg-orange-600 text-white'
                    : 'bg-slate-50 border border-slate-200 text-slate-700 hover:bg-slate-100'
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>

          <div className="bg-white border border-slate-200 rounded-2xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                <tr>
                  <th className="px-4 py-3">Student</th>
                  <th className="px-4 py-3">Department & CGPA</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Offers</th>
                  <th className="px-4 py-3">Highest Package</th>
                  <th className="px-4 py-3">Companies</th>
                  <th className="px-4 py-3 text-right">Profile</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sectionLoading && !studentStats ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-10 text-center text-slate-500">Loading student analytics...</td>
                  </tr>
                ) : displayedStudents.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-10 text-center text-slate-500">No students match this segment and active filters.</td>
                  </tr>
                ) : (
                  displayedStudents.map((stu) => (
                    <tr key={stu.student_id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <div className="font-bold text-slate-900">{stu.full_name}</div>
                        <div className="text-slate-500">{stu.usn || 'No USN'} • {stu.graduation_year || stu.academic_year}</div>
                      </td>
                      <td className="px-4 py-3">
                        {stu.department} • CGPA <strong>{stu.cgpa ?? '—'}</strong>
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`text-[10px] px-2.5 py-0.5 rounded-full border font-semibold ${
                            stu.is_placed
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              : stu.eligible
                              ? 'bg-orange-50 text-orange-700 border-orange-200'
                              : 'bg-slate-100 text-slate-600 border-slate-200'
                          }`}
                        >
                          {stu.placement_status}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-bold">{stu.offers_count}</td>
                      <td className="px-4 py-3 font-bold text-orange-600">{fmtLpa(stu.highest_package_lpa)}</td>
                      <td className="px-4 py-3 max-w-[200px] truncate">{stu.companies_offered?.join(', ') || '—'}</td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => navigate(`/placement/students/${stu.student_id}`)}
                          className="text-orange-600 font-semibold hover:underline cursor-pointer"
                        >
                          View Profile
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {studentSlice === 'all' && (studentStats?.total_pages || 1) > 1 && (
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Page {studentStats.page} of {studentStats.total_pages}</span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={studentPage <= 1}
                  onClick={() => setStudentPage((p) => Math.max(1, p - 1))}
                  className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white font-semibold disabled:opacity-40 cursor-pointer"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={studentPage >= studentStats.total_pages}
                  onClick={() => setStudentPage((p) => p + 1)}
                  className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white font-semibold disabled:opacity-40 cursor-pointer"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </motion.div>
      )}

      {/* TAB 6: PLACEMENT TRENDS & YOY COMPARISON */}
      {tab === 'trends' && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
          {/* Year Comparison Selector */}
          <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-bold text-slate-900">Academic Year Comparison</h2>
                <p className="text-xs text-slate-500">Compare placement growth across selected academic years.</p>
              </div>
              <div className="flex items-center gap-2 text-xs">
                <select
                  value={yearB}
                  onChange={(e) => setYearB(e.target.value)}
                  className="px-3 py-1.5 bg-slate-50 border border-slate-300 rounded-xl font-semibold"
                >
                  {(avail.academic_years || []).map((ay) => (
                    <option key={ay} value={ay}>Baseline: {ay}</option>
                  ))}
                  {yearB && !(avail.academic_years || []).includes(yearB) && (
                    <option value={yearB}>Baseline: {yearB}</option>
                  )}
                </select>
                <span className="font-bold text-slate-400">vs</span>
                <select
                  value={yearA}
                  onChange={(e) => setYearA(e.target.value)}
                  className="px-3 py-1.5 bg-orange-50 border border-orange-300 rounded-xl font-semibold text-orange-800"
                >
                  {(avail.academic_years || []).map((ay) => (
                    <option key={ay} value={ay}>Target: {ay}</option>
                  ))}
                </select>
              </div>
            </div>

            {yearComp && (
              <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
                <KpiCard
                  label="Placement % Growth"
                  value={`${yearComp.placement_percentage_growth >= 0 ? '+' : ''}${yearComp.placement_percentage_growth}%`}
                  subtext={`${yearComp.metrics_b.placement_percentage}% -> ${yearComp.metrics_a.placement_percentage}%`}
                  icon={TrendingUp}
                  highlight
                />
                <KpiCard
                  label="Placed Students Delta"
                  value={`${yearComp.placed_students_delta >= 0 ? '+' : ''}${yearComp.placed_students_delta}`}
                  subtext={`${yearComp.metrics_b.placed_students} -> ${yearComp.metrics_a.placed_students}`}
                  icon={Award}
                />
                <KpiCard
                  label="Total Offers Delta"
                  value={`${yearComp.total_offers_delta >= 0 ? '+' : ''}${yearComp.total_offers_delta}`}
                  subtext={`${yearComp.metrics_b.total_offers} -> ${yearComp.metrics_a.total_offers}`}
                  icon={Briefcase}
                />
                <KpiCard
                  label="Companies Delta"
                  value={`${yearComp.companies_visited_delta >= 0 ? '+' : ''}${yearComp.companies_visited_delta}`}
                  subtext={`${yearComp.metrics_b.companies_visited} -> ${yearComp.metrics_a.companies_visited}`}
                  icon={Building2}
                />
                <KpiCard
                  label="Avg Package Delta"
                  value={
                    yearComp.average_package_delta !== null
                      ? `${yearComp.average_package_delta >= 0 ? '+' : ''}${yearComp.average_package_delta} LPA`
                      : 'N/A'
                  }
                  icon={IndianRupee}
                />
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="bg-white border border-slate-200 rounded-2xl p-5">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Monthly Placement Activity</h2>
              {(trends?.monthly_activities || []).length === 0 ? (
                <p className="text-xs text-slate-500 py-10 text-center">No timestamped drive or offer activity yet.</p>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={trends.monthly_activities}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Area type="monotone" dataKey="drives_count" name="Drives" stroke="#0EA5E9" fill="#0EA5E9" fillOpacity={0.18} />
                      <Area type="monotone" dataKey="interviews_count" name="Interviews" stroke="#6366F1" fill="#6366F1" fillOpacity={0.15} />
                      <Area type="monotone" dataKey="offers_count" name="Offers" stroke="#EA580C" fill="#EA580C" fillOpacity={0.25} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="bg-white border border-slate-200 rounded-2xl p-5">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Internship vs Full-Time Placement Trends</h2>
              {(trends?.internship_vs_fulltime_trends || []).length === 0 ? (
                <p className="text-xs text-slate-500 py-10 text-center">No offer type trends available.</p>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={trends.internship_vs_fulltime_trends}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="academic_year" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="full_time_offers" name="Full-Time Offers" fill="#EA580C" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="internship_offers" name="Internship Offers" fill="#10B981" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-2xl p-5">
            <h2 className="text-sm font-bold text-slate-900 mb-3">Company Participation Trend</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trends?.company_participation_trends || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="academic_year" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="companies_visited" name="Companies Visited" stroke="#0F172A" strokeWidth={2} />
                  <Line type="monotone" dataKey="total_offers" name="Total Offers" stroke="#EA580C" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </motion.div>
      )}

      {/* TAB 7: REPORTS & EXPORT */}
      {tab === 'reports' && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {REPORT_TYPES.map((rt) => {
              const active = reportType === rt.id;
              return (
                <button
                  key={rt.id}
                  type="button"
                  onClick={() => setReportType(rt.id)}
                  className={`text-left p-4 rounded-2xl border transition cursor-pointer ${
                    active
                      ? 'bg-orange-50 border-orange-500 ring-2 ring-orange-500/15'
                      : 'bg-white border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <div className="text-xs font-bold text-slate-900">{rt.label}</div>
                  <div className="text-[11px] text-slate-500 mt-1">{rt.desc}</div>
                </button>
              );
            })}
          </div>

          <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-100">
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  {reportPreview?.report_title || 'Report Preview'}
                </h2>
                {reportPreview && (
                  <p className="text-xs text-slate-500 mt-0.5">
                    {reportPreview.college_name} • {reportPreview.academic_year_label} • Generated {reportPreview.generated_at?.slice(0, 19).replace('T', ' ')} UTC
                  </p>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {['pdf', 'xlsx', 'csv'].map((fmt) => (
                  <button
                    key={fmt}
                    type="button"
                    disabled={Boolean(exportBusy)}
                    onClick={() => handleDownloadReport(fmt)}
                    className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold cursor-pointer ${
                      fmt === 'pdf'
                        ? 'bg-orange-600 hover:bg-orange-700 text-white'
                        : 'border border-slate-300 bg-white hover:bg-slate-50 text-slate-800'
                    }`}
                  >
                    {exportBusy === fmt ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : fmt === 'xlsx' ? (
                      <FileSpreadsheet className="w-3.5 h-3.5" />
                    ) : fmt === 'pdf' ? (
                      <FileText className="w-3.5 h-3.5" />
                    ) : (
                      <Download className="w-3.5 h-3.5" />
                    )}
                    Export {fmt.toUpperCase()}
                  </button>
                ))}
              </div>
            </div>

            {sectionLoading && !reportPreview ? (
              <div className="h-48 rounded-xl bg-slate-50 animate-pulse" />
            ) : reportPreview && (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
                  {Object.entries(reportPreview.summary_metrics || {}).map(([k, v]) => (
                    <div key={k} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                      <div className="text-[10px] font-medium text-slate-500">{k}</div>
                      <div className="text-xs font-bold text-slate-900 mt-0.5">{String(v)}</div>
                    </div>
                  ))}
                </div>

                <div className="overflow-x-auto border border-slate-200 rounded-xl">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                      <tr>
                        {reportPreview.columns.map((c) => (
                          <th key={c} className="px-3.5 py-2.5 font-semibold whitespace-nowrap">{c}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {reportPreview.rows.length === 0 ? (
                        <tr>
                          <td colSpan={Math.max(1, reportPreview.columns.length)} className="px-4 py-8 text-center text-slate-500">
                            No rows matching active filters for this report.
                          </td>
                        </tr>
                      ) : (
                        reportPreview.rows.map((r, ridx) => (
                          <tr key={ridx} className="hover:bg-slate-50/70">
                            {r.map((val, cidx) => (
                              <td key={cidx} className="px-3.5 py-2.5 whitespace-nowrap">
                                {val !== null && val !== undefined ? String(val) : '—'}
                              </td>
                            ))}
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        </motion.div>
      )}
    </div>
  );
}
