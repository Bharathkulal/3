import React, { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Users,
  UserCheck,
  UserX,
  BadgeCheck,
  UserPlus,
  Search,
  RefreshCw,
  Eye,
  Edit3,
  ShieldAlert,
  ShieldCheck,
  Power,
  X,
  ArrowUpDown,
  AlertCircle,
  FileText,
  Briefcase,
  Activity,
  Mail,
  Phone,
  Building2,
  GraduationCap,
  Calendar,
  MapPin,
  Loader2,
} from 'lucide-react';
import { adminApi } from '../services/adminApi';
import StatCard from '../components/StatCard';
import AdminPagination from '../components/AdminPagination';
import ConfirmActionModal from '../components/ConfirmActionModal';

function formatDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

const STATUS_BADGES = {
  active: 'bg-emerald-50 text-emerald-700 border-emerald-200/70',
  inactive: 'bg-slate-100 text-slate-600 border-slate-200',
  suspended: 'bg-red-50 text-red-700 border-red-200/70',
};

function Avatar({ name, url, size = 'md' }) {
  const dims = size === 'lg' ? 'w-12 h-12 text-base' : 'w-8 h-8 text-xs';
  if (url) {
    return (
      <img
        src={url}
        alt={name}
        className={`${dims} rounded-full object-cover border border-slate-200 shrink-0`}
      />
    );
  }
  return (
    <div
      className={`${dims} rounded-full bg-orange-50 text-orange-700 font-semibold flex items-center justify-center shrink-0`}
    >
      {(name || 'U').charAt(0).toUpperCase()}
    </div>
  );
}

export default function UserManagement() {
  const [stats, setStats] = useState({ data: null, loading: true, error: '' });
  const [list, setList] = useState({ data: null, loading: true, error: '' });

  const [search, setSearch] = useState('');
  const [department, setDepartment] = useState('all');
  const [college, setCollege] = useState('all');
  const [academicYear, setAcademicYear] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [sortOrder, setSortOrder] = useState('desc');
  const [page, setPage] = useState(1);

  const [selectedUserId, setSelectedUserId] = useState(null);
  const [detail, setDetail] = useState({ data: null, loading: false, error: '' });
  const [detailTab, setDetailTab] = useState('overview');

  const [editOpen, setEditOpen] = useState(false);
  const [editForm, setEditForm] = useState({});
  const [editSaving, setEditSaving] = useState(false);
  const [actionBanner, setActionBanner] = useState(null);

  const [confirmState, setConfirmState] = useState({ open: false, user: null, action: null });
  const [actionLoading, setActionLoading] = useState(false);

  const showToast = (tone, message) => {
    setActionBanner({ tone, message });
    setTimeout(() => setActionBanner(null), 4000);
  };

  const fetchStats = useCallback(async () => {
    setStats((s) => ({ ...s, loading: !s.data, error: '' }));
    try {
      const data = await adminApi.getUserManagementStats();
      setStats({ data, loading: false, error: '' });
    } catch (err) {
      setStats({ data: null, loading: false, error: err.message });
    }
  }, []);

  const fetchList = useCallback(async () => {
    setList((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getUsers({
        search,
        department,
        college,
        academic_year: academicYear,
        status: statusFilter,
        sort_order: sortOrder,
        page,
        page_size: 10,
      });
      setList({ data, loading: false, error: '' });
    } catch (err) {
      setList({ data: null, loading: false, error: err.message });
    }
  }, [search, department, college, academicYear, statusFilter, sortOrder, page]);

  useEffect(() => {
    fetchStats();
  }, [fetchStats]);

  useEffect(() => {
    const t = setTimeout(fetchList, 180);
    return () => clearTimeout(t);
  }, [fetchList]);

  const openDetail = async (userId) => {
    setSelectedUserId(userId);
    setDetailTab('overview');
    setEditOpen(false);
    setDetail({ data: null, loading: true, error: '' });
    try {
      const data = await adminApi.getUserDetail(userId);
      setDetail({ data, loading: false, error: '' });
    } catch (err) {
      setDetail({ data: null, loading: false, error: err.message });
    }
  };

  const startEdit = () => {
    const d = detail.data;
    if (!d) return;
    setEditForm({
      full_name: d.full_name || '',
      student_id: d.student_id || '',
      department: d.department || '',
      college_name: d.college_name || '',
      academic_year: d.academic_year || '',
      phone: d.phone || '',
      location: d.location || '',
      is_verified: Boolean(d.is_verified),
    });
    setEditOpen(true);
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    if (!selectedUserId) return;
    setEditSaving(true);
    try {
      const updated = await adminApi.updateUser(selectedUserId, editForm);
      setDetail({ data: updated, loading: false, error: '' });
      setEditOpen(false);
      showToast('success', 'User profile updated successfully.');
      fetchList();
      fetchStats();
    } catch (err) {
      showToast('error', err.message || 'Failed to update user.');
    } finally {
      setEditSaving(false);
    }
  };

  const handleConfirmStatus = async (reason) => {
    if (!confirmState.user || !confirmState.action) return;
    setActionLoading(true);
    try {
      const updated = await adminApi.updateUserStatus(
        confirmState.user.id,
        confirmState.action,
        reason
      );
      if (selectedUserId === confirmState.user.id) {
        setDetail({ data: updated, loading: false, error: '' });
      }
      setConfirmState({ open: false, user: null, action: null });
      showToast('success', `Account ${confirmState.action} completed.`);
      fetchList();
      fetchStats();
    } catch (err) {
      showToast('error', err.message || 'Action failed.');
    } finally {
      setActionLoading(false);
    }
  };

  const items = list.data?.items || [];
  const opts = list.data?.filter_options || { departments: [], colleges: [], academic_years: [] };
  const s = stats.data;

  const confirmMeta = {
    activate: { title: 'Activate Account', label: 'Activate', tone: 'primary', desc: 'Restore login access for this user account.' },
    deactivate: { title: 'Deactivate Account', label: 'Deactivate', tone: 'warning', desc: 'Disable login access until reactivated by an administrator.' },
    suspend: { title: 'Suspend Account', label: 'Suspend', tone: 'danger', desc: 'Immediately suspend this account and block all authenticated API access.' },
    restore: { title: 'Restore Suspended Account', label: 'Restore', tone: 'primary', desc: 'Lift the suspension and restore full access for this user.' },
  }[confirmState.action] || { title: 'Confirm Action', label: 'Confirm', tone: 'primary', desc: '' };

  return (
    <div className="space-y-6 min-w-0">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900">
            User Management
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Monitor, verify, and manage registered Bimba AI user accounts.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            fetchStats();
            fetchList();
          }}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition cursor-pointer self-start sm:self-auto"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${list.loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {/* Feedback Banner */}
      <AnimatePresence>
        {actionBanner && (
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            className={`px-4 py-2.5 rounded-xl border text-xs font-medium ${
              actionBanner.tone === 'success'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-red-50 border-red-200 text-red-700'
            }`}
          >
            {actionBanner.message}
          </motion.div>
        )}
      </AnimatePresence>

      {/* Overview Cards */}
      {stats.loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4 animate-pulse">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-28 rounded-xl bg-white border border-slate-200" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
          <StatCard label="Total Users" value={s?.total_users ?? 0} icon={Users} comparisonLabel="All registered accounts" index={0} />
          <StatCard label="Active Users" value={s?.active_users ?? 0} icon={UserCheck} comparisonLabel="Currently enabled" index={1} />
          <StatCard label="Inactive Users" value={(s?.inactive_users ?? 0) + (s?.suspended_users ?? 0)} icon={UserX} comparisonLabel={`${s?.suspended_users ?? 0} suspended`} index={2} />
          <StatCard label="Verified Users" value={s?.verified_users ?? 0} icon={BadgeCheck} comparisonLabel="Email/account verified" index={3} />
          <StatCard label="New Registrations" value={s?.new_registrations_30d ?? 0} icon={UserPlus} comparisonLabel="Joined in last 30 days" index={4} />
        </div>
      )}

      {/* Search & Filters */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
          <div className="relative lg:col-span-2">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search name, email, student ID..."
              className="w-full h-9 pl-9 pr-3 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none focus:bg-white focus:border-orange-500 focus:ring-2 focus:ring-orange-500/15"
            />
          </div>

          <select
            value={department}
            onChange={(e) => {
              setDepartment(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by department"
            className="h-9 px-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700 focus:outline-none focus:border-orange-500"
          >
            <option value="all">All Departments</option>
            {opts.departments.map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>

          <select
            value={college}
            onChange={(e) => {
              setCollege(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by college"
            className="h-9 px-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700 focus:outline-none focus:border-orange-500"
          >
            <option value="all">All Colleges</option>
            {opts.colleges.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>

          <select
            value={academicYear}
            onChange={(e) => {
              setAcademicYear(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by academic year"
            className="h-9 px-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700 focus:outline-none focus:border-orange-500"
          >
            <option value="all">All Academic Years</option>
            {opts.academic_years.map((y) => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>

          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by account status"
            className="h-9 px-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700 focus:outline-none focus:border-orange-500"
          >
            <option value="all">All Statuses</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
            <option value="suspended">Suspended</option>
          </select>
        </div>

        <div className="flex items-center justify-between gap-2 text-xs text-slate-500">
          <button
            type="button"
            onClick={() => setSortOrder((o) => (o === 'desc' ? 'asc' : 'desc'))}
            className="inline-flex items-center gap-1.5 font-medium text-slate-600 hover:text-orange-600 cursor-pointer"
          >
            <ArrowUpDown className="w-3.5 h-3.5" />
            Registration Date: {sortOrder === 'desc' ? 'Newest First' : 'Oldest First'}
          </button>

          {(search || department !== 'all' || college !== 'all' || academicYear !== 'all' || statusFilter !== 'all') && (
            <button
              type="button"
              onClick={() => {
                setSearch('');
                setDepartment('all');
                setCollege('all');
                setAcademicYear('all');
                setStatusFilter('all');
                setPage(1);
              }}
              className="text-orange-600 font-semibold hover:underline cursor-pointer"
            >
              Reset filters
            </button>
          )}
        </div>
      </div>

      {/* Users Table */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        {list.loading ? (
          <div className="p-5 space-y-3 animate-pulse">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="h-12 bg-slate-100 rounded-lg" />
            ))}
          </div>
        ) : list.error ? (
          <div className="p-10 text-center space-y-2">
            <AlertCircle className="w-5 h-5 text-red-500 mx-auto" />
            <p className="text-xs text-red-700">{list.error}</p>
            <button type="button" onClick={fetchList} className="px-3 py-1.5 rounded-lg border border-red-200 text-xs font-medium text-red-700 cursor-pointer">
              Retry
            </button>
          </div>
        ) : items.length === 0 ? (
          <div className="p-12 text-center space-y-2">
            <Users className="w-8 h-8 text-slate-300 mx-auto" />
            <p className="text-sm font-medium text-slate-700">No users matched your filters</p>
            <p className="text-xs text-slate-500">Adjust your search criteria or reset filters to view accounts.</p>
          </div>
        ) : (
          <>
            {/* Desktop Table */}
            <div className="hidden lg:block overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 pl-5 pr-3">User</th>
                    <th className="py-3 px-3">Student ID</th>
                    <th className="py-3 px-3">Department</th>
                    <th className="py-3 px-3">College</th>
                    <th className="py-3 px-3">Year</th>
                    <th className="py-3 px-3">Registered</th>
                    <th className="py-3 px-3">Status</th>
                    <th className="py-3 pl-3 pr-5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-[13px]">
                  {items.map((u) => (
                    <tr key={u.id} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-3 pl-5 pr-3">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <Avatar name={u.full_name} url={u.avatar_url} />
                          <div className="min-w-0">
                            <div className="font-semibold text-slate-900 truncate flex items-center gap-1 max-w-[190px]">
                              <span className="truncate">{u.full_name}</span>
                              {u.is_verified && <BadgeCheck className="w-3.5 h-3.5 text-sky-500 shrink-0" />}
                            </div>
                            <div className="text-xs text-slate-500 truncate max-w-[190px]">{u.email}</div>
                          </div>
                        </div>
                      </td>
                      <td className="py-3 px-3 text-xs font-mono text-slate-600">{u.student_id || '—'}</td>
                      <td className="py-3 px-3 text-xs text-slate-700">{u.department || '—'}</td>
                      <td className="py-3 px-3 text-xs text-slate-600 max-w-[180px] truncate">{u.college_name || '—'}</td>
                      <td className="py-3 px-3 text-xs text-slate-600 whitespace-nowrap">{u.academic_year || '—'}</td>
                      <td className="py-3 px-3 text-xs text-slate-500 whitespace-nowrap">{formatDate(u.created_at)}</td>
                      <td className="py-3 px-3">
                        <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold capitalize border ${STATUS_BADGES[u.account_status] || STATUS_BADGES.active}`}>
                          {u.account_status}
                        </span>
                      </td>
                      <td className="py-3 pl-3 pr-5 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => openDetail(u.id)}
                            title="View profile"
                            className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:border-orange-300 hover:text-orange-700 transition cursor-pointer"
                          >
                            <Eye className="w-3.5 h-3.5" />
                          </button>
                          {u.account_status === 'suspended' ? (
                            <button
                              type="button"
                              onClick={() => setConfirmState({ open: true, user: u, action: 'restore' })}
                              title="Restore account"
                              className="p-1.5 rounded-lg border border-emerald-200 text-emerald-700 hover:bg-emerald-50 transition cursor-pointer"
                            >
                              <ShieldCheck className="w-3.5 h-3.5" />
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => setConfirmState({ open: true, user: u, action: u.account_status === 'active' ? 'deactivate' : 'activate' })}
                              title={u.account_status === 'active' ? 'Deactivate account' : 'Activate account'}
                              className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:border-amber-300 hover:text-amber-700 transition cursor-pointer"
                            >
                              <Power className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Mobile / Tablet Card View */}
            <div className="lg:hidden divide-y divide-slate-100">
              {items.map((u) => (
                <div key={u.id} className="p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <Avatar name={u.full_name} url={u.avatar_url} />
                      <div className="min-w-0">
                        <div className="text-sm font-semibold text-slate-900 truncate flex items-center gap-1">
                          <span className="truncate">{u.full_name}</span>
                          {u.is_verified && <BadgeCheck className="w-3.5 h-3.5 text-sky-500 shrink-0" />}
                        </div>
                        <div className="text-xs text-slate-500 truncate">{u.email}</div>
                      </div>
                    </div>
                    <span className={`shrink-0 px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize border ${STATUS_BADGES[u.account_status] || STATUS_BADGES.active}`}>
                      {u.account_status}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] text-slate-500">
                    <span className="truncate">ID: <strong className="text-slate-700 font-mono">{u.student_id || '—'}</strong></span>
                    <span className="truncate">Dept: <strong className="text-slate-700">{u.department || '—'}</strong></span>
                    <span className="truncate col-span-2">{u.college_name || 'No college assigned'}</span>
                    <span>Year: {u.academic_year || '—'}</span>
                    <span className="text-right">{formatDate(u.created_at)}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openDetail(u.id)}
                      className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 rounded-lg border border-slate-200 bg-slate-50 text-xs font-medium text-slate-700 cursor-pointer"
                    >
                      <Eye className="w-3.5 h-3.5" /> View Details
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirmState({ open: true, user: u, action: u.account_status === 'suspended' ? 'restore' : u.account_status === 'active' ? 'deactivate' : 'activate' })}
                      className="px-3 py-2 rounded-lg border border-slate-200 text-xs font-medium text-slate-700 cursor-pointer"
                    >
                      {u.account_status === 'suspended' ? 'Restore' : u.account_status === 'active' ? 'Deactivate' : 'Activate'}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}

        <AdminPagination
          page={page}
          totalPages={list.data?.total_pages ?? 1}
          total={list.data?.total ?? 0}
          loading={list.loading}
          onPageChange={setPage}
        />
      </div>

      {/* User Details Slide-Over Drawer */}
      <AnimatePresence>
        {selectedUserId && (
          <div className="fixed inset-0 z-50 flex justify-end">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setSelectedUserId(null)}
              className="fixed inset-0 bg-slate-900/40 backdrop-blur-[2px]"
            />
            <motion.aside
              initial={{ x: '100%' }}
              animate={{ x: 0 }}
              exit={{ x: '100%' }}
              transition={{ duration: 0.24, ease: [0.16, 1, 0.3, 1] }}
              className="relative z-10 w-full max-w-xl bg-white h-full border-l border-slate-200 shadow-2xl flex flex-col"
            >
              <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between shrink-0">
                <h2 className="text-sm font-semibold text-slate-900">User Account Details</h2>
                <button
                  type="button"
                  onClick={() => setSelectedUserId(null)}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto p-5 space-y-5">
                {detail.loading ? (
                  <div className="py-16 flex justify-center">
                    <Loader2 className="w-6 h-6 text-orange-600 animate-spin" />
                  </div>
                ) : detail.error ? (
                  <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
                    {detail.error}
                  </div>
                ) : detail.data ? (
                  <>
                    <div className="flex items-start gap-3">
                      <Avatar name={detail.data.full_name} url={detail.data.avatar_url} size="lg" />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <h3 className="text-base font-bold text-slate-900 truncate">{detail.data.full_name}</h3>
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize border ${STATUS_BADGES[detail.data.account_status]}`}>
                            {detail.data.account_status}
                          </span>
                        </div>
                        <p className="text-xs text-slate-500 mt-0.5 truncate">{detail.data.email}</p>
                        <div className="flex flex-wrap gap-1.5 mt-2.5">
                          <button type="button" onClick={startEdit} className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-white text-[11px] font-semibold text-slate-700 hover:border-orange-300 cursor-pointer">
                            <Edit3 className="w-3 h-3" /> Edit Info
                          </button>
                          {detail.data.account_status !== 'active' && (
                            <button type="button" onClick={() => setConfirmState({ open: true, user: detail.data, action: detail.data.account_status === 'suspended' ? 'restore' : 'activate' })} className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-[11px] font-semibold hover:bg-emerald-700 cursor-pointer">
                              <ShieldCheck className="w-3 h-3" /> {detail.data.account_status === 'suspended' ? 'Restore' : 'Activate'}
                            </button>
                          )}
                          {detail.data.account_status === 'active' && (
                            <button type="button" onClick={() => setConfirmState({ open: true, user: detail.data, action: 'deactivate' })} className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-amber-200 bg-amber-50 text-amber-800 text-[11px] font-semibold cursor-pointer">
                              <Power className="w-3 h-3" /> Deactivate
                            </button>
                          )}
                          {detail.data.account_status !== 'suspended' && (
                            <button type="button" onClick={() => setConfirmState({ open: true, user: detail.data, action: 'suspend' })} className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-red-200 bg-red-50 text-red-700 text-[11px] font-semibold cursor-pointer">
                              <ShieldAlert className="w-3 h-3" /> Suspend
                            </button>
                          )}
                        </div>
                      </div>
                    </div>

                    {editOpen ? (
                      <form onSubmit={handleSaveEdit} className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
                        <div className="text-xs font-semibold text-slate-900">Edit Permitted Information</div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                          <div>
                            <label className="block text-slate-600 mb-1">Full Name</label>
                            <input required value={editForm.full_name} onChange={(e) => setEditForm((f) => ({ ...f, full_name: e.target.value }))} className="w-full h-9 px-2.5 rounded-lg border border-slate-200 bg-white" />
                          </div>
                          <div>
                            <label className="block text-slate-600 mb-1">Student ID / USN</label>
                            <input value={editForm.student_id} onChange={(e) => setEditForm((f) => ({ ...f, student_id: e.target.value }))} className="w-full h-9 px-2.5 rounded-lg border border-slate-200 bg-white" />
                          </div>
                          <div>
                            <label className="block text-slate-600 mb-1">Department</label>
                            <input value={editForm.department} onChange={(e) => setEditForm((f) => ({ ...f, department: e.target.value }))} className="w-full h-9 px-2.5 rounded-lg border border-slate-200 bg-white" />
                          </div>
                          <div>
                            <label className="block text-slate-600 mb-1">Academic Year</label>
                            <input value={editForm.academic_year} onChange={(e) => setEditForm((f) => ({ ...f, academic_year: e.target.value }))} className="w-full h-9 px-2.5 rounded-lg border border-slate-200 bg-white" />
                          </div>
                          <div className="sm:col-span-2">
                            <label className="block text-slate-600 mb-1">College</label>
                            <input value={editForm.college_name} onChange={(e) => setEditForm((f) => ({ ...f, college_name: e.target.value }))} className="w-full h-9 px-2.5 rounded-lg border border-slate-200 bg-white" />
                          </div>
                          <div>
                            <label className="block text-slate-600 mb-1">Phone</label>
                            <input value={editForm.phone} onChange={(e) => setEditForm((f) => ({ ...f, phone: e.target.value }))} className="w-full h-9 px-2.5 rounded-lg border border-slate-200 bg-white" />
                          </div>
                          <div>
                            <label className="block text-slate-600 mb-1">Location</label>
                            <input value={editForm.location} onChange={(e) => setEditForm((f) => ({ ...f, location: e.target.value }))} className="w-full h-9 px-2.5 rounded-lg border border-slate-200 bg-white" />
                          </div>
                        </div>
                        <label className="flex items-center gap-2 text-xs text-slate-700">
                          <input type="checkbox" checked={editForm.is_verified} onChange={(e) => setEditForm((f) => ({ ...f, is_verified: e.target.checked }))} />
                          Mark account as verified
                        </label>
                        <div className="flex justify-end gap-2 pt-1">
                          <button type="button" onClick={() => setEditOpen(false)} className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium cursor-pointer">Cancel</button>
                          <button type="submit" disabled={editSaving} className="px-3.5 py-1.5 rounded-lg bg-orange-600 text-white text-xs font-semibold hover:bg-orange-700 cursor-pointer disabled:opacity-60">
                            {editSaving ? 'Saving...' : 'Save Changes'}
                          </button>
                        </div>
                      </form>
                    ) : (
                      <>
                        {/* Tabs */}
                        <div className="flex border-b border-slate-200 gap-4 text-xs font-semibold">
                          {[
                            { id: 'overview', label: 'Profile' },
                            { id: 'resumes', label: `Resumes (${detail.data.resumes_count})` },
                            { id: 'applications', label: `Applications (${detail.data.applications_count})` },
                            { id: 'activity', label: 'Activity' },
                          ].map((t) => (
                            <button
                              key={t.id}
                              type="button"
                              onClick={() => setDetailTab(t.id)}
                              className={`pb-2.5 border-b-2 transition cursor-pointer ${
                                detailTab === t.id
                                  ? 'border-orange-600 text-orange-600'
                                  : 'border-transparent text-slate-500 hover:text-slate-800'
                              }`}
                            >
                              {t.label}
                            </button>
                          ))}
                        </div>

                        {detailTab === 'overview' && (
                          <div className="space-y-4 text-xs">
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 bg-slate-50 border border-slate-200/80 rounded-xl p-4">
                              <div className="flex items-center gap-2 text-slate-700"><Mail className="w-3.5 h-3.5 text-slate-400" /><span className="truncate">{detail.data.email}</span></div>
                              <div className="flex items-center gap-2 text-slate-700"><Phone className="w-3.5 h-3.5 text-slate-400" /><span>{detail.data.phone || 'Not provided'}</span></div>
                              <div className="flex items-center gap-2 text-slate-700"><GraduationCap className="w-3.5 h-3.5 text-slate-400" /><span>{detail.data.department || '—'} · {detail.data.academic_year || '—'}</span></div>
                              <div className="flex items-center gap-2 text-slate-700"><Building2 className="w-3.5 h-3.5 text-slate-400" /><span className="truncate">{detail.data.college_name || '—'}</span></div>
                              <div className="flex items-center gap-2 text-slate-700"><MapPin className="w-3.5 h-3.5 text-slate-400" /><span>{detail.data.location || 'Not provided'}</span></div>
                              <div className="flex items-center gap-2 text-slate-700"><Calendar className="w-3.5 h-3.5 text-slate-400" /><span>Joined {formatDate(detail.data.created_at)}</span></div>
                            </div>
                            <div className="grid grid-cols-2 gap-3">
                              <div className="rounded-xl border border-slate-200 p-3">
                                <div className="text-[11px] text-slate-500">Verification</div>
                                <div className="text-sm font-semibold text-slate-900 mt-0.5">{detail.data.is_verified ? 'Verified' : 'Unverified'}</div>
                              </div>
                              <div className="rounded-xl border border-slate-200 p-3">
                                <div className="text-[11px] text-slate-500">Student ID / USN</div>
                                <div className="text-sm font-semibold font-mono text-slate-900 mt-0.5">{detail.data.student_id || '—'}</div>
                              </div>
                            </div>
                            {detail.data.status_reason && (
                              <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-amber-800">
                                <div className="font-semibold">Status Note</div>
                                <div className="mt-0.5">{detail.data.status_reason}</div>
                              </div>
                            )}
                          </div>
                        )}

                        {detailTab === 'resumes' && (
                          <div className="space-y-2.5">
                            {detail.data.resumes.length === 0 ? (
                              <p className="text-xs text-slate-500 py-6 text-center">No resumes found for this user.</p>
                            ) : detail.data.resumes.map((r) => (
                              <div key={r.id} className="rounded-xl border border-slate-200 p-3 flex items-center justify-between gap-2 text-xs">
                                <div className="flex items-center gap-2.5 min-w-0">
                                  <FileText className="w-4 h-4 text-orange-600 shrink-0" />
                                  <div className="min-w-0">
                                    <div className="font-semibold text-slate-900 truncate">{r.title}</div>
                                    <div className="text-[11px] text-slate-500 capitalize">{r.processing_status} · {formatDate(r.created_at)}</div>
                                  </div>
                                </div>
                                {typeof r.ats_score === 'number' && (
                                  <span className="px-2 py-0.5 rounded-full bg-orange-50 text-orange-700 font-semibold text-[11px]">ATS {r.ats_score}</span>
                                )}
                              </div>
                            ))}
                          </div>
                        )}

                        {detailTab === 'applications' && (
                          <div className="space-y-2.5">
                            {detail.data.applications.length === 0 ? (
                              <p className="text-xs text-slate-500 py-6 text-center">No applications recorded for this user.</p>
                            ) : detail.data.applications.map((a) => (
                              <div key={a.id} className="rounded-xl border border-slate-200 p-3 flex items-center justify-between gap-2 text-xs">
                                <div className="flex items-center gap-2.5 min-w-0">
                                  <Briefcase className="w-4 h-4 text-slate-500 shrink-0" />
                                  <div className="min-w-0">
                                    <div className="font-semibold text-slate-900 truncate">{a.job_title}</div>
                                    <div className="text-[11px] text-slate-500 truncate">{a.company_name} · {formatDate(a.applied_at)}</div>
                                  </div>
                                </div>
                                <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-semibold text-[11px] shrink-0">{a.status}</span>
                              </div>
                            ))}
                          </div>
                        )}

                        {detailTab === 'activity' && (
                          <div className="space-y-3">
                            {detail.data.activity_history.length === 0 ? (
                              <p className="text-xs text-slate-500 py-6 text-center">No activity events found.</p>
                            ) : detail.data.activity_history.map((ev) => (
                              <div key={ev.id} className="flex items-start gap-2.5 text-xs">
                                <Activity className="w-4 h-4 text-orange-500 mt-0.5 shrink-0" />
                                <div className="min-w-0 flex-1">
                                  <div className="font-semibold text-slate-900">{ev.action}</div>
                                  <div className="text-slate-600">{ev.detail}</div>
                                  <div className="text-[10px] text-slate-400 mt-0.5">{formatDate(ev.timestamp)}</div>
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </>
                    )}
                  </>
                ) : null}
              </div>
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      <ConfirmActionModal
        open={confirmState.open}
        title={confirmMeta.title}
        description={`${confirmMeta.desc} (${confirmState.user?.full_name || ''})`}
        confirmLabel={confirmMeta.label}
        tone={confirmMeta.tone}
        showReason={true}
        loading={actionLoading}
        onConfirm={handleConfirmStatus}
        onCancel={() => !actionLoading && setConfirmState({ open: false, user: null, action: null })}
      />
    </div>
  );
}
