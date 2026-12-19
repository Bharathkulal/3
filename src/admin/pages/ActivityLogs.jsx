import React, { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  ScrollText,
  Clock,
  Users,
  ShieldCheck,
  ShieldAlert,
  Search,
  RefreshCw,
  Eye,
  X,
  AlertCircle,
} from 'lucide-react';
import { adminApi } from '../services/adminApi';
import StatCard from '../components/StatCard';
import AdminPagination from '../components/AdminPagination';

function formatDateTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export default function ActivityLogs() {
  const [stats, setStats] = useState({ data: null, loading: true, error: '' });
  const [list, setList] = useState({ data: null, loading: true, error: '' });

  const [search, setSearch] = useState('');
  const [role, setRole] = useState('all');
  const [moduleFilter, setModuleFilter] = useState('all');
  const [actionFilter, setActionFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [page, setPage] = useState(1);

  const [selected, setSelected] = useState(null);

  const fetchStats = useCallback(async () => {
    setStats((s) => ({ ...s, loading: !s.data, error: '' }));
    try {
      setStats({ data: await adminApi.getActivityLogStats(), loading: false, error: '' });
    } catch (err) {
      setStats({ data: null, loading: false, error: err.message });
    }
  }, []);

  const fetchList = useCallback(async () => {
    setList((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getActivityLogs({
        search,
        role,
        module: moduleFilter,
        action: actionFilter,
        status: statusFilter,
        date_from: dateFrom,
        date_to: dateTo,
        page,
        page_size: 15,
      });
      setList({ data, loading: false, error: '' });
    } catch (err) {
      setList({ data: null, loading: false, error: err.message });
    }
  }, [search, role, moduleFilter, actionFilter, statusFilter, dateFrom, dateTo, page]);

  useEffect(() => { fetchStats(); }, [fetchStats]);
  useEffect(() => { const t = setTimeout(fetchList, 180); return () => clearTimeout(t); }, [fetchList]);

  const s = stats.data;
  const items = list.data?.items || [];
  const modules = list.data?.modules || [];
  const actions = list.data?.actions || [];

  return (
    <div className="space-y-6 min-w-0">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900">
            Activity Logs
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Audit platform activity across authentication, users, resumes, placements, and admin operations.
          </p>
        </div>
        <button
          type="button"
          onClick={() => { fetchStats(); fetchList(); }}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer self-start sm:self-auto"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${list.loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {/* Overview KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <StatCard label="Total Activities" value={s?.total_activities ?? 0} icon={ScrollText} index={0} />
        <StatCard label="Today's Activities" value={s?.todays_activities ?? 0} icon={Clock} index={1} />
        <StatCard label="User Activities" value={s?.user_activities ?? 0} icon={Users} index={2} />
        <StatCard label="Admin Activities" value={s?.admin_activities ?? 0} icon={ShieldCheck} index={3} />
        <StatCard label="Security Events" value={s?.security_events ?? 0} icon={ShieldAlert} index={4} />
      </div>

      {/* Filters */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
          <div className="relative lg:col-span-2">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
              placeholder="Search user name, email, description..."
              className="w-full h-9 pl-9 pr-3 rounded-lg bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-orange-500"
            />
          </div>
          <select value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }} className="h-9 px-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700">
            <option value="all">All Roles</option>
            <option value="student">Student</option>
            <option value="placement_officer">Placement Officer</option>
            <option value="admin">Admin</option>
          </select>
          <select value={moduleFilter} onChange={(e) => { setModuleFilter(e.target.value); setPage(1); }} className="h-9 px-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700">
            <option value="all">All Modules</option>
            {modules.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
          <select value={actionFilter} onChange={(e) => { setActionFilter(e.target.value); setPage(1); }} className="h-9 px-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700">
            <option value="all">All Actions</option>
            {actions.map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
          <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }} className="h-9 px-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700">
            <option value="all">All Status</option>
            <option value="success">Success</option>
            <option value="failed">Failed</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-slate-500">Date range:</span>
          <input type="date" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setPage(1); }} className="h-8 px-2 rounded-lg bg-slate-50 border border-slate-200 text-xs" />
          <span className="text-slate-400">to</span>
          <input type="date" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setPage(1); }} className="h-8 px-2 rounded-lg bg-slate-50 border border-slate-200 text-xs" />
          {(search || role !== 'all' || moduleFilter !== 'all' || actionFilter !== 'all' || statusFilter !== 'all' || dateFrom || dateTo) && (
            <button
              type="button"
              onClick={() => { setSearch(''); setRole('all'); setModuleFilter('all'); setActionFilter('all'); setStatusFilter('all'); setDateFrom(''); setDateTo(''); setPage(1); }}
              className="ml-auto text-orange-600 font-semibold hover:underline cursor-pointer"
            >
              Reset filters
            </button>
          )}
        </div>
      </div>

      {/* Table */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        {list.loading ? (
          <div className="p-6 space-y-2 animate-pulse">{Array.from({ length: 6 }).map((_, i) => <div key={i} className="h-11 bg-slate-100 rounded-lg" />)}</div>
        ) : list.error ? (
          <div className="p-10 text-center text-xs text-red-700"><AlertCircle className="w-5 h-5 mx-auto mb-1" />{list.error}</div>
        ) : items.length === 0 ? (
          <div className="p-12 text-center space-y-2">
            <ScrollText className="w-8 h-8 text-slate-300 mx-auto" />
            <p className="text-sm font-medium text-slate-700">No activity logs recorded</p>
            <p className="text-xs text-slate-500">Only real platform operations are recorded here.</p>
          </div>
        ) : (
          <>
            <div className="hidden lg:block overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 pl-5 pr-3">Actor</th>
                    <th className="py-3 px-3">Role</th>
                    <th className="py-3 px-3">Action / Module</th>
                    <th className="py-3 px-3">Description</th>
                    <th className="py-3 px-3">IP</th>
                    <th className="py-3 px-3">Date & Time</th>
                    <th className="py-3 px-3">Status</th>
                    <th className="py-3 pl-3 pr-5 text-right">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {items.map((a) => (
                    <tr key={a.id} className="hover:bg-slate-50/70">
                      <td className="py-3 pl-5 pr-3">
                        <div className="font-semibold text-slate-900 truncate max-w-[150px]">{a.user_name}</div>
                        <div className="text-slate-500 truncate max-w-[150px]">{a.user_email || '—'}</div>
                      </td>
                      <td className="py-3 px-3 capitalize text-slate-600">{a.user_role.replace('_', ' ')}</td>
                      <td className="py-3 px-3">
                        <div className="font-mono text-[11px] font-semibold text-slate-800">{a.action}</div>
                        <div className="text-[10px] uppercase tracking-wider text-orange-600">{a.module}</div>
                      </td>
                      <td className="py-3 px-3 text-slate-600 max-w-[240px] truncate">{a.description}</td>
                      <td className="py-3 px-3 font-mono text-[11px] text-slate-500">{a.ip_address || '—'}</td>
                      <td className="py-3 px-3 text-slate-500 whitespace-nowrap">{formatDateTime(a.timestamp)}</td>
                      <td className="py-3 px-3">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize ${a.status === 'success' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
                          {a.status}
                        </span>
                      </td>
                      <td className="py-3 pl-3 pr-5 text-right">
                        <button type="button" onClick={() => setSelected(a)} className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:border-orange-300 cursor-pointer">
                          <Eye className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="lg:hidden divide-y divide-slate-100">
              {items.map((a) => (
                <div key={a.id} className="p-4 space-y-2 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-slate-900 truncate">{a.action}</div>
                      <div className="text-slate-500 truncate">{a.user_name} · {a.module}</div>
                    </div>
                    <span className={`shrink-0 px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize ${a.status === 'success' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>{a.status}</span>
                  </div>
                  <p className="text-slate-600">{a.description}</p>
                  <div className="flex items-center justify-between text-[11px] text-slate-400">
                    <span>{formatDateTime(a.timestamp)}</span>
                    <button type="button" onClick={() => setSelected(a)} className="text-orange-600 font-semibold">Inspect</button>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
        <AdminPagination page={page} totalPages={list.data?.total_pages ?? 1} total={list.data?.total ?? 0} loading={list.loading} onPageChange={setPage} />
      </div>

      {/* Activity Detail Modal */}
      <AnimatePresence>
        {selected && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setSelected(null)} className="fixed inset-0 bg-slate-900/40 backdrop-blur-[2px]" />
            <motion.div initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.96 }} className="relative z-10 w-full max-w-lg bg-white border border-slate-200 rounded-2xl shadow-xl overflow-hidden">
              <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-900">Activity Event Details</h3>
                <button type="button" onClick={() => setSelected(null)} className="p-1 rounded-lg text-slate-400 hover:bg-slate-100 cursor-pointer"><X className="w-4 h-4" /></button>
              </div>
              <div className="p-5 space-y-3 text-xs">
                <div className="grid grid-cols-2 gap-3 bg-slate-50 border border-slate-200/80 rounded-xl p-3.5">
                  <div><div className="text-slate-400">Event ID</div><div className="font-mono text-slate-800 truncate">{selected.id}</div></div>
                  <div><div className="text-slate-400">Timestamp</div><div className="text-slate-800">{formatDateTime(selected.timestamp)}</div></div>
                  <div><div className="text-slate-400">Actor</div><div className="font-semibold text-slate-900">{selected.user_name}</div></div>
                  <div><div className="text-slate-400">Role</div><div className="capitalize text-slate-800">{selected.user_role.replace('_', ' ')}</div></div>
                  <div><div className="text-slate-400">Module / Action</div><div className="font-mono text-slate-800">{selected.module} / {selected.action}</div></div>
                  <div><div className="text-slate-400">IP Address</div><div className="font-mono text-slate-800">{selected.ip_address || 'Not collected'}</div></div>
                </div>
                <div className="rounded-xl border border-slate-200 p-3.5">
                  <div className="text-slate-400 mb-1">Description</div>
                  <div className="text-slate-800 leading-relaxed">{selected.description}</div>
                </div>
                {Object.keys(selected.metadata || {}).length > 0 && (
                  <div className="rounded-xl border border-slate-200 p-3.5">
                    <div className="text-slate-400 mb-1">Sanitized Metadata</div>
                    <pre className="text-[11px] font-mono text-slate-700 overflow-x-auto">{JSON.stringify(selected.metadata, null, 2)}</pre>
                  </div>
                )}
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
