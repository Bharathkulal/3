import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  AlertCircle,
  Award,
  BarChart3,
  Building2,
  Calendar,
  CalendarRange,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Copy,
  Download,
  Edit3,
  Eye,
  LayoutGrid,
  List,
  Lock,
  Plus,
  RefreshCw,
  Search,
  Send,
  Trash2,
  Users,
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
import { placementApi } from '../../services/placementApi';
import DriveWizardModal from '../../components/placement/DriveWizardModal';
import {
  DeleteDriveModal,
  DRIVE_STATUS_OPTIONS,
  DRIVE_STATUS_STYLES,
} from '../../components/placement/DriveModals';
import { safeCompanyImageSrc } from '../../components/placement/CompanyModals';

const STATUS_PIE_COLORS = {
  Draft: '#94A3B8',
  Upcoming: '#0EA5E9',
  'Registration Open': '#EA580C',
  'Registration Closed': '#F59E0B',
  Ongoing: '#6366F1',
  Completed: '#10B981',
  Cancelled: '#EF4444',
};

function DriveStatCard({ label, value, icon: Icon, active, onClick, highlight = false }) {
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

export default function PlacementDrivesPage() {
  const navigate = useNavigate();

  const [data, setData] = useState(null);
  const [companyWise, setCompanyWise] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  // Query state
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [companyId, setCompanyId] = useState('all');
  const [department, setDepartment] = useState('all');
  const [sortBy, setSortBy] = useState('created_at');
  const [sortOrder, setSortOrder] = useState('desc');
  const [page, setPage] = useState(1);

  // UI view state
  const [tabMode, setTabMode] = useState('drives'); // 'drives' | 'analytics'
  const [layoutMode, setLayoutMode] = useState('cards'); // 'cards' | 'table'
  const [wizardOpen, setWizardOpen] = useState(false);
  const [editingDrive, setEditingDrive] = useState(null);
  const [deletingDrive, setDeletingDrive] = useState(null);
  const [busyDriveId, setBusyDriveId] = useState('');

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

  const fetchDrives = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [res, cwRes] = await Promise.all([
        placementApi.getDrives({
          search: search || undefined,
          status: statusFilter,
          company_id: companyId,
          department,
          sort_by: sortBy,
          sort_order: sortOrder,
          page,
          page_size: 12,
        }),
        placementApi.getDrivesCompanyWiseAnalytics().catch(() => ({ items: [] })),
      ]);
      setData(res);
      setCompanyWise(cwRes?.items || []);
    } catch (err) {
      setError(err.message || 'Unable to load placement drives.');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, companyId, department, sortBy, sortOrder, page]);

  useEffect(() => {
    fetchDrives();
  }, [fetchDrives]);

  const handlePublishToggle = async (drv) => {
    setBusyDriveId(drv.id);
    try {
      const willPublish = !drv.is_published;
      await placementApi.publishDrive(drv.id, willPublish, willPublish);
      showToast(
        willPublish
          ? `"${drv.drive_title}" published and eligible students notified.`
          : `"${drv.drive_title}" moved back to Draft.`
      );
      fetchDrives();
    } catch (err) {
      showToast(err.message || 'Publish action failed.');
    } finally {
      setBusyDriveId('');
    }
  };

  const handleCloseRegistration = async (drv) => {
    setBusyDriveId(drv.id);
    try {
      await placementApi.overrideDriveStatus(drv.id, 'Registration Closed', 'Registration closed by officer', true);
      showToast(`Closed registrations for "${drv.drive_title}".`);
      fetchDrives();
    } catch (err) {
      showToast(err.message || 'Failed to close registration.');
    } finally {
      setBusyDriveId('');
    }
  };

  const handleDuplicate = async (drv) => {
    setBusyDriveId(drv.id);
    try {
      await placementApi.duplicateDrive(drv.id);
      showToast(`Duplicated "${drv.drive_title}" as Draft.`);
      fetchDrives();
    } catch (err) {
      showToast(err.message || 'Duplicate failed.');
    } finally {
      setBusyDriveId('');
    }
  };

  const an = data?.analytics || {};
  const items = data?.items || [];
  const companies = data?.companies || [];
  const departments = data?.departments || [];
  const totalPages = data?.total_pages || 1;

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      {toast && (
        <div className="px-4 py-3 rounded-xl bg-orange-50 border border-orange-200 text-orange-900 text-xs font-medium flex items-center justify-between gap-2">
          <span>{toast}</span>
          <button type="button" onClick={() => setToast('')} className="text-orange-800 cursor-pointer">
            ×
          </button>
        </div>
      )}

      {/* Header */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 sm:p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-orange-50 border border-orange-200 text-orange-700 text-[11px] font-semibold mb-2">
            <CalendarRange className="w-3.5 h-3.5" />
            <span>CAMPUS RECRUITMENT DRIVES</span>
          </span>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
            Placement Drives Management
          </h1>
          <p className="text-xs sm:text-sm text-slate-600 mt-1">
            Organize campus drives, automate student eligibility checks, manage multi-round interviews, and publish final offers.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          <button
            type="button"
            onClick={() => placementApi.exportCompanyWiseDriveReport()}
            className="px-3.5 py-2.5 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5 text-orange-600" />
            <span>Company Report CSV</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setEditingDrive(null);
              setWizardOpen(true);
            }}
            className="px-4 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer shadow-xs"
          >
            <Plus className="w-4 h-4" />
            <span>Create Placement Drive</span>
          </button>
        </div>
      </div>

      {/* 8 Overview Statistics Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4">
        <DriveStatCard
          label="Total Placement Drives"
          value={an.total_drives ?? 0}
          icon={CalendarRange}
          highlight
          active={statusFilter === 'all'}
          onClick={() => {
            setStatusFilter('all');
            setPage(1);
          }}
        />
        <DriveStatCard
          label="Upcoming Drives"
          value={(an.upcoming_drives ?? 0) + (an.registration_open_drives ?? 0)}
          icon={Calendar}
          active={statusFilter === 'Upcoming'}
          onClick={() => {
            setStatusFilter(statusFilter === 'Upcoming' ? 'all' : 'Upcoming');
            setPage(1);
          }}
        />
        <DriveStatCard
          label="Ongoing Drives"
          value={an.ongoing_drives ?? 0}
          icon={RefreshCw}
          active={statusFilter === 'Ongoing'}
          onClick={() => {
            setStatusFilter(statusFilter === 'Ongoing' ? 'all' : 'Ongoing');
            setPage(1);
          }}
        />
        <DriveStatCard
          label="Completed Drives"
          value={an.completed_drives ?? 0}
          icon={CheckCircle2}
          active={statusFilter === 'Completed'}
          onClick={() => {
            setStatusFilter(statusFilter === 'Completed' ? 'all' : 'Completed');
            setPage(1);
          }}
        />
        <DriveStatCard
          label="Cancelled Drives"
          value={an.cancelled_drives ?? 0}
          icon={XCircle}
          active={statusFilter === 'Cancelled'}
          onClick={() => {
            setStatusFilter(statusFilter === 'Cancelled' ? 'all' : 'Cancelled');
            setPage(1);
          }}
        />
        <DriveStatCard
          label="Total Registered Students"
          value={an.total_registered_students ?? 0}
          icon={Users}
          onClick={() => setTabMode('analytics')}
        />
        <DriveStatCard
          label="Total Selected Students"
          value={an.total_selected_students ?? 0}
          icon={Award}
          onClick={() => setTabMode('analytics')}
        />
        <DriveStatCard
          label="Total Offers Generated"
          value={an.total_offers_generated ?? 0}
          icon={Send}
          onClick={() => setTabMode('analytics')}
        />
      </div>

      {/* Mode Switch Bar */}
      <div className="bg-white border border-slate-200 rounded-2xl p-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setTabMode('drives')}
            className={`px-4 py-2 rounded-xl text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer ${
              tabMode === 'drives'
                ? 'bg-orange-600 text-white'
                : 'bg-slate-50 text-slate-700 border border-slate-200'
            }`}
          >
            <CalendarRange className="w-3.5 h-3.5" />
            <span>All Drives ({data?.total ?? 0})</span>
          </button>

          <button
            type="button"
            onClick={() => setTabMode('analytics')}
            className={`px-4 py-2 rounded-xl text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer ${
              tabMode === 'analytics'
                ? 'bg-orange-600 text-white'
                : 'bg-slate-50 text-slate-700 border border-slate-200'
            }`}
          >
            <BarChart3 className="w-3.5 h-3.5" />
            <span>Analytics &amp; Overview</span>
          </button>
        </div>

        {tabMode === 'drives' && (
          <div className="flex items-center bg-slate-100 rounded-xl p-1">
            <button
              type="button"
              onClick={() => setLayoutMode('cards')}
              aria-label="Card layout"
              className={`p-1.5 rounded-lg cursor-pointer ${
                layoutMode === 'cards' ? 'bg-white text-orange-600 shadow-xs' : 'text-slate-500'
              }`}
            >
              <LayoutGrid className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => setLayoutMode('table')}
              aria-label="Table layout"
              className={`p-1.5 rounded-lg cursor-pointer ${
                layoutMode === 'table' ? 'bg-white text-orange-600 shadow-xs' : 'text-slate-500'
              }`}
            >
              <List className="w-4 h-4" />
            </button>
          </div>
        )}
      </div>

      {/* Error Banner */}
      {error && (
        <div className="bg-red-50 border border-red-200 rounded-2xl p-4 flex items-center justify-between gap-3 text-xs text-red-800">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
            <span>{error}</span>
          </div>
          <button type="button" onClick={fetchDrives} className="px-3 py-1.5 rounded-lg bg-red-600 text-white font-semibold cursor-pointer">
            Retry
          </button>
        </div>
      )}

      {/* DRIVES DIRECTORY VIEW */}
      {tabMode === 'drives' && (
        <div className="space-y-5">
          {/* Search & Filter Row */}
          <div className="bg-white border border-slate-200 rounded-2xl p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search drive, company, role..."
                className="w-full bg-slate-50 border border-slate-200 focus:border-orange-500 focus:bg-white rounded-xl pl-9 pr-3 py-2 text-xs text-slate-900 outline-none"
              />
            </div>

            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-900 outline-none"
            >
              <option value="all">All Statuses</option>
              {DRIVE_STATUS_OPTIONS.map((st) => (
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
              className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-900 outline-none"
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
              className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-900 outline-none"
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
                className="flex-1 bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-900 outline-none"
              >
                <option value="created_at:desc">Newest Created</option>
                <option value="deadline:asc">Nearest Deadline</option>
                <option value="registered:desc">Most Registered</option>
                <option value="company:asc">Company (A–Z)</option>
                <option value="title:asc">Drive Title (A–Z)</option>
              </select>
              <button
                type="button"
                onClick={fetchDrives}
                aria-label="Refresh drives"
                className="px-3 rounded-xl bg-slate-50 border border-slate-200 text-orange-600 cursor-pointer"
              >
                <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </div>

          {loading && !data ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {[1, 2, 3].map((i) => (
                <div key={i} className="h-56 rounded-2xl bg-white border border-slate-200 animate-pulse" />
              ))}
            </div>
          ) : items.length === 0 ? (
            <div className="bg-white border border-dashed border-slate-300 rounded-2xl p-10 text-center space-y-3">
              <CalendarRange className="w-10 h-10 text-orange-500 mx-auto" />
              <h3 className="text-base font-bold text-slate-900">No Placement Drives Yet</h3>
              <p className="text-xs text-slate-500 max-w-md mx-auto">
                Create your first campus placement drive using the 5-step wizard to link a registered company, set eligibility rules, and invite students.
              </p>
              <button
                type="button"
                onClick={() => {
                  setEditingDrive(null);
                  setWizardOpen(true);
                }}
                className="px-5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold cursor-pointer"
              >
                + Create First Placement Drive
              </button>
            </div>
          ) : layoutMode === 'cards' ? (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {items.map((drv) => {
                const logoSrc = safeCompanyImageSrc(drv.company_logo);
                const stBadge = DRIVE_STATUS_STYLES[drv.status] || DRIVE_STATUS_STYLES.Draft;
                const busy = busyDriveId === drv.id;

                return (
                  <div
                    key={drv.id}
                    className="bg-white border border-slate-200 hover:border-orange-300 rounded-2xl p-5 flex flex-col justify-between gap-4 transition shadow-2xs"
                  >
                    <div className="space-y-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-start gap-3 min-w-0">
                          <div className="w-11 h-11 rounded-xl bg-slate-100 border border-slate-200 flex items-center justify-center shrink-0 overflow-hidden">
                            {logoSrc ? (
                              <img src={logoSrc} alt={drv.company_name} className="w-full h-full object-cover" />
                            ) : (
                              <Building2 className="w-5 h-5 text-orange-600" />
                            )}
                          </div>
                          <div className="min-w-0">
                            <button
                              type="button"
                              onClick={() => navigate(`/placement/drives/${drv.id}`)}
                              className="text-sm font-bold text-slate-900 hover:text-orange-600 text-left line-clamp-1 cursor-pointer"
                            >
                              {drv.drive_title}
                            </button>
                            <div className="text-xs text-slate-500 truncate">
                              {drv.company_name} • {drv.job_role}
                            </div>
                          </div>
                        </div>

                        <span className={`text-[10px] px-2.5 py-0.5 rounded-full border shrink-0 ${stBadge}`}>
                          {drv.status}
                        </span>
                      </div>

                      <div className="grid grid-cols-3 gap-2 text-center bg-slate-50 border border-slate-200 rounded-xl p-2.5">
                        <div>
                          <div className="text-xs font-bold text-slate-900">{drv.registered_count}</div>
                          <div className="text-[10px] text-slate-500">Registered</div>
                        </div>
                        <div>
                          <div className="text-xs font-bold text-orange-600">{drv.shortlisted_count}</div>
                          <div className="text-[10px] text-slate-500">Shortlisted</div>
                        </div>
                        <div>
                          <div className="text-xs font-bold text-emerald-700">{drv.selected_count}</div>
                          <div className="text-[10px] text-slate-500">Selected</div>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
                        <span className="font-semibold text-slate-900">{drv.salary_package || 'CTC TBD'}</span>
                        <span>Due: {drv.registration_deadline || 'Open'}</span>
                      </div>
                    </div>

                    <div className="pt-3 border-t border-slate-200 flex flex-wrap items-center justify-between gap-1.5">
                      <div className="flex flex-wrap items-center gap-1">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handlePublishToggle(drv)}
                          className={`px-2.5 py-1.5 rounded-lg text-[11px] font-bold cursor-pointer ${
                            drv.is_published
                              ? 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                              : 'bg-orange-600 text-white hover:bg-orange-700'
                          }`}
                        >
                          {drv.is_published ? 'Unpublish' : 'Publish'}
                        </button>
                        {drv.status === 'Registration Open' && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleCloseRegistration(drv)}
                            title="Close Registration"
                            className="p-1.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-700 cursor-pointer"
                          >
                            <Lock className="w-3.5 h-3.5" />
                          </button>
                        )}
                        <button
                          type="button"
                          title="Edit Drive"
                          onClick={() => {
                            setEditingDrive(drv);
                            setWizardOpen(true);
                          }}
                          className="p-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 cursor-pointer"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          title="Duplicate Drive"
                          disabled={busy}
                          onClick={() => handleDuplicate(drv)}
                          className="p-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 cursor-pointer"
                        >
                          <Copy className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          title="Delete Drive"
                          onClick={() => setDeletingDrive(drv)}
                          className="p-1.5 rounded-lg bg-red-50 hover:bg-red-100 text-red-600 cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>

                      <button
                        type="button"
                        onClick={() => navigate(`/placement/drives/${drv.id}`)}
                        className="px-3 py-1.5 rounded-lg bg-orange-50 hover:bg-orange-600 hover:text-white border border-orange-200 text-orange-700 text-[11px] font-bold inline-flex items-center gap-1 transition cursor-pointer"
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
            <div className="bg-white border border-slate-200 rounded-2xl overflow-x-auto">
              <table className="w-full text-left text-xs min-w-[840px]">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="py-3 px-4 font-semibold">Drive &amp; Company</th>
                    <th className="py-3 px-3 font-semibold">Role</th>
                    <th className="py-3 px-3 font-semibold">Package</th>
                    <th className="py-3 px-3 font-semibold">Deadline</th>
                    <th className="py-3 px-3 font-semibold">Registered</th>
                    <th className="py-3 px-3 font-semibold">Selected</th>
                    <th className="py-3 px-3 font-semibold">Status</th>
                    <th className="py-3 px-4 text-right font-semibold">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {items.map((drv) => {
                    const stBadge = DRIVE_STATUS_STYLES[drv.status] || DRIVE_STATUS_STYLES.Draft;
                    return (
                      <tr key={drv.id} className="hover:bg-orange-50/35">
                        <td className="py-3 px-4">
                          <button
                            type="button"
                            onClick={() => navigate(`/placement/drives/${drv.id}`)}
                            className="font-bold text-slate-900 hover:text-orange-600 block text-left cursor-pointer"
                          >
                            {drv.drive_title}
                          </button>
                          <div className="text-[11px] text-slate-500">{drv.company_name}</div>
                        </td>
                        <td className="py-3 px-3 text-slate-700">{drv.job_role}</td>
                        <td className="py-3 px-3 font-semibold text-slate-900">{drv.salary_package || 'TBD'}</td>
                        <td className="py-3 px-3 text-slate-600">{drv.registration_deadline || '—'}</td>
                        <td className="py-3 px-3 font-semibold text-slate-900">{drv.registered_count}</td>
                        <td className="py-3 px-3 font-semibold text-emerald-700">{drv.selected_count}</td>
                        <td className="py-3 px-3">
                          <span className={`text-[10px] px-2.5 py-0.5 rounded-full border ${stBadge}`}>
                            {drv.status}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => {
                                setEditingDrive(drv);
                                setWizardOpen(true);
                              }}
                              className="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 text-[11px] font-semibold cursor-pointer"
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => navigate(`/placement/drives/${drv.id}`)}
                              className="px-2.5 py-1 rounded-lg bg-orange-600 text-white text-[11px] font-bold cursor-pointer"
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

          {totalPages > 1 && (
            <div className="flex items-center justify-between text-xs text-slate-600">
              <span>
                Page {page} of {totalPages} ({data?.total || 0} drives)
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="p-2 rounded-xl bg-white border border-slate-200 disabled:opacity-40 cursor-pointer"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="p-2 rounded-xl bg-white border border-slate-200 disabled:opacity-40 cursor-pointer"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ANALYTICS VIEW */}
      {tabMode === 'analytics' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            {/* Registration Activity BarChart */}
            <div className="lg:col-span-2 bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-bold text-slate-900">Registration &amp; Selection Activity</h2>
              {(an.registration_activity || []).length === 0 ? (
                <div className="h-56 flex items-center justify-center text-xs text-slate-400">
                  No placement drives created yet.
                </div>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={an.registration_activity}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="drive_title" tick={{ fill: '#475569', fontSize: 10 }} />
                      <YAxis allowDecimals={false} tick={{ fill: '#475569', fontSize: 10 }} />
                      <Tooltip />
                      <Bar dataKey="registered" name="Registered" fill="#EA580C" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="shortlisted" name="Shortlisted" fill="#0EA5E9" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="selected" name="Selected" fill="#10B981" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {/* Drive Status Distribution */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-bold text-slate-900">Drive Status Distribution</h2>
              {(an.status_distribution || []).length === 0 ? (
                <div className="h-56 flex items-center justify-center text-xs text-slate-400">
                  No status metrics yet.
                </div>
              ) : (
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={an.status_distribution}
                        dataKey="count"
                        nameKey="status"
                        innerRadius={40}
                        outerRadius={72}
                        paddingAngle={4}
                      >
                        {an.status_distribution.map((e) => (
                          <Cell key={e.status} fill={STATUS_PIE_COLORS[e.status] || '#EA580C'} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Upcoming & Recent Drives */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
              <h2 className="text-sm font-bold text-slate-900">Upcoming &amp; Recently Completed Drives</h2>
              {(an.upcoming_drives_list || []).length === 0 && (an.recently_completed_drives || []).length === 0 ? (
                <p className="text-xs text-slate-500 py-6 text-center">No drives scheduled yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {[...(an.upcoming_drives_list || []), ...(an.recently_completed_drives || [])].slice(0, 6).map((d) => (
                    <button
                      key={d.id}
                      type="button"
                      onClick={() => navigate(`/placement/drives/${d.id}`)}
                      className="w-full text-left bg-slate-50 hover:bg-orange-50/50 border border-slate-200 rounded-xl p-3 flex items-center justify-between gap-2 cursor-pointer"
                    >
                      <div>
                        <div className="text-xs font-bold text-slate-900">{d.drive_title}</div>
                        <div className="text-[11px] text-slate-500">
                          {d.company_name} • {d.drive_date || d.registration_deadline || 'TBD'}
                        </div>
                      </div>
                      <span className={`text-[10px] px-2.5 py-0.5 rounded-full border ${DRIVE_STATUS_STYLES[d.status] || ''}`}>
                        {d.status}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Company-wise Recruitment Stats */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-bold text-slate-900">Company-Wise Recruitment Statistics</h2>
              {companyWise.length === 0 ? (
                <p className="text-xs text-slate-500 py-6 text-center">No company drive stats yet.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-[11px] text-slate-500 border-b border-slate-200">
                      <tr>
                        <th className="py-2 pr-3">Company</th>
                        <th className="py-2 px-2">Drives</th>
                        <th className="py-2 px-2">Registered</th>
                        <th className="py-2 px-2">Selected</th>
                        <th className="py-2 pl-2">Offers</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {companyWise.map((cw) => (
                        <tr key={cw.company_name}>
                          <td className="py-2.5 pr-3 font-semibold text-slate-900">{cw.company_name}</td>
                          <td className="py-2.5 px-2">{cw.drives_count}</td>
                          <td className="py-2.5 px-2">{cw.registered_count}</td>
                          <td className="py-2.5 px-2 font-bold text-orange-600">{cw.selected_count}</td>
                          <td className="py-2.5 pl-2 font-bold text-emerald-700">{cw.offers_count}</td>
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

      {/* 5-Step Wizard Modal */}
      <DriveWizardModal
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        drive={editingDrive}
        companies={companies}
        onSaved={() => {
          showToast(editingDrive ? 'Placement drive updated.' : 'Placement drive created.');
          fetchDrives();
        }}
      />

      {/* Delete Confirmation Modal */}
      <DeleteDriveModal
        open={Boolean(deletingDrive)}
        onClose={() => setDeletingDrive(null)}
        drive={deletingDrive}
        onDeleted={() => {
          showToast('Placement drive deleted.');
          fetchDrives();
        }}
      />
    </motion.div>
  );
}
