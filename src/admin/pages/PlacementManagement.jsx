import React, { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Building2,
  UserCog,
  CalendarRange,
  Briefcase,
  Users,
  Award,
  Search,
  RefreshCw,
  CheckCircle2,
  Power,
  Eye,
  X,
  MapPin,
  Globe,
  Mail,
  AlertCircle,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  PieChart,
  Pie,
  Cell,
} from 'recharts';
import { adminApi } from '../services/adminApi';
import StatCard from '../components/StatCard';
import DashboardChart from '../components/DashboardChart';
import AdminPagination from '../components/AdminPagination';
import ConfirmActionModal from '../components/ConfirmActionModal';

const PIE_COLORS = ['#EA580C', '#0F172A', '#10B981', '#0EA5E9', '#F59E0B', '#64748B'];

function formatDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

const VERIFY_BADGES = {
  verified: 'bg-emerald-50 text-emerald-700 border-emerald-200/70',
  pending: 'bg-amber-50 text-amber-700 border-amber-200/70',
  rejected: 'bg-red-50 text-red-700 border-red-200/70',
};

export default function PlacementManagement() {
  const [tab, setTab] = useState('colleges');
  const [overview, setOverview] = useState({ data: null, loading: true, error: '' });
  const [stats, setStats] = useState({ data: null, loading: true, error: '' });

  const [colleges, setColleges] = useState({ data: null, loading: true, error: '' });
  const [colSearch, setColSearch] = useState('');
  const [colVerify, setColVerify] = useState('all');
  const [colPage, setColPage] = useState(1);
  const [selectedCollege, setSelectedCollege] = useState(null);

  const [officers, setOfficers] = useState({ data: null, loading: true, error: '' });
  const [offSearch, setOffSearch] = useState('');
  const [offPage, setOffPage] = useState(1);

  const [drives, setDrives] = useState({ data: null, loading: true, error: '' });
  const [drvSearch, setDrvSearch] = useState('');
  const [drvPage, setDrvPage] = useState(1);

  const [activities, setActivities] = useState({ data: null, loading: true, error: '' });
  const [actCategory, setActCategory] = useState('all');

  const [confirmState, setConfirmState] = useState({ open: false, type: null, item: null, payload: null });
  const [actionLoading, setActionLoading] = useState(false);
  const [banner, setBanner] = useState(null);

  const showToast = (tone, message) => {
    setBanner({ tone, message });
    setTimeout(() => setBanner(null), 4000);
  };

  const fetchOverview = useCallback(async () => {
    setOverview((s) => ({ ...s, loading: !s.data, error: '' }));
    try {
      setOverview({ data: await adminApi.getPlacementOverview(), loading: false, error: '' });
    } catch (err) {
      setOverview({ data: null, loading: false, error: err.message });
    }
  }, []);

  const fetchStats = useCallback(async () => {
    setStats((s) => ({ ...s, loading: !s.data, error: '' }));
    try {
      setStats({ data: await adminApi.getPlacementStatistics(), loading: false, error: '' });
    } catch (err) {
      setStats({ data: null, loading: false, error: err.message });
    }
  }, []);

  const fetchColleges = useCallback(async () => {
    setColleges((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getPlacementColleges({ search: colSearch, verification_status: colVerify, page: colPage, page_size: 10 });
      setColleges({ data, loading: false, error: '' });
    } catch (err) {
      setColleges({ data: null, loading: false, error: err.message });
    }
  }, [colSearch, colVerify, colPage]);

  const fetchOfficers = useCallback(async () => {
    setOfficers((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getPlacementOfficers({ search: offSearch, page: offPage, page_size: 10 });
      setOfficers({ data, loading: false, error: '' });
    } catch (err) {
      setOfficers({ data: null, loading: false, error: err.message });
    }
  }, [offSearch, offPage]);

  const fetchDrives = useCallback(async () => {
    setDrives((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getPlacementDrives({ search: drvSearch, page: drvPage, page_size: 10 });
      setDrives({ data, loading: false, error: '' });
    } catch (err) {
      setDrives({ data: null, loading: false, error: err.message });
    }
  }, [drvSearch, drvPage]);

  const fetchActivities = useCallback(async () => {
    setActivities((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getPlacementActivities({ category: actCategory, limit: 40 });
      setActivities({ data, loading: false, error: '' });
    } catch (err) {
      setActivities({ data: null, loading: false, error: err.message });
    }
  }, [actCategory]);

  useEffect(() => {
    fetchOverview();
    fetchStats();
  }, [fetchOverview, fetchStats]);

  useEffect(() => { const t = setTimeout(fetchColleges, 180); return () => clearTimeout(t); }, [fetchColleges]);
  useEffect(() => { const t = setTimeout(fetchOfficers, 180); return () => clearTimeout(t); }, [fetchOfficers]);
  useEffect(() => { const t = setTimeout(fetchDrives, 180); return () => clearTimeout(t); }, [fetchDrives]);
  useEffect(() => { fetchActivities(); }, [fetchActivities]);

  const handleConfirm = async (reason) => {
    setActionLoading(true);
    try {
      if (confirmState.type === 'college') {
        const updated = await adminApi.updatePlacementCollegeStatus(confirmState.item.college_id, {
          ...confirmState.payload,
          note: reason,
        });
        if (selectedCollege?.college_id === updated.college_id) setSelectedCollege(updated);
        fetchColleges();
        showToast('success', 'College status updated.');
      } else if (confirmState.type === 'officer') {
        await adminApi.updatePlacementOfficerStatus(confirmState.item.id, confirmState.payload.is_active, reason);
        fetchOfficers();
        showToast('success', 'Placement officer access updated.');
      }
      setConfirmState({ open: false, type: null, item: null, payload: null });
    } catch (err) {
      showToast('error', err.message || 'Failed to update status.');
    } finally {
      setActionLoading(false);
    }
  };

  const ov = overview.data;
  const st = stats.data;

  return (
    <div className="space-y-6 min-w-0">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900">
            Placement Management
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Monitor colleges, placement officers, drives, and campus recruitment activity across the platform.
          </p>
        </div>
        <button
          type="button"
          onClick={() => { fetchOverview(); fetchStats(); fetchColleges(); fetchOfficers(); fetchDrives(); fetchActivities(); }}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition cursor-pointer self-start sm:self-auto"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {banner && (
        <div className={`px-4 py-2.5 rounded-xl border text-xs font-medium ${banner.tone === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-red-50 border-red-200 text-red-700'}`}>
          {banner.message}
        </div>
      )}

      {/* Overview KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-4">
        <StatCard label="Total Colleges" value={ov?.total_colleges ?? 0} icon={Building2} index={0} />
        <StatCard label="Placement Officers" value={ov?.total_placement_officers ?? 0} icon={UserCog} index={1} />
        <StatCard label="Placement Drives" value={ov?.total_placement_drives ?? 0} icon={CalendarRange} index={2} />
        <StatCard label="Total Companies" value={ov?.total_companies ?? 0} icon={Briefcase} index={3} />
        <StatCard label="Student Registrations" value={ov?.total_student_registrations ?? 0} icon={Users} index={4} />
        <StatCard label="Placement Offers" value={ov?.total_placement_offers ?? 0} icon={Award} index={5} />
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-2 overflow-x-auto pb-1">
        {[
          { id: 'colleges', label: 'Colleges' },
          { id: 'officers', label: 'Placement Officers' },
          { id: 'drives', label: 'Drives & Activity' },
          { id: 'analytics', label: 'Statistics & Charts' },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`px-4 py-2 rounded-lg text-xs font-semibold whitespace-nowrap transition cursor-pointer ${
              tab === t.id
                ? 'bg-orange-600 text-white shadow-xs'
                : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* COLLEGES TAB */}
      {tab === 'colleges' && (
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row gap-3 justify-between">
            <div className="relative flex-1 max-w-sm">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input value={colSearch} onChange={(e) => { setColSearch(e.target.value); setColPage(1); }} placeholder="Search colleges..." className="w-full h-9 pl-9 pr-3 rounded-lg bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-orange-500" />
            </div>
            <select value={colVerify} onChange={(e) => { setColVerify(e.target.value); setColPage(1); }} className="h-9 px-3 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700">
              <option value="all">All Verification</option>
              <option value="verified">Verified</option>
              <option value="pending">Pending</option>
              <option value="rejected">Rejected</option>
            </select>
          </div>

          {colleges.loading ? (
            <div className="p-6 space-y-3 animate-pulse">{Array.from({ length: 4 }).map((_, i) => <div key={i} className="h-12 bg-slate-100 rounded-lg" />)}</div>
          ) : colleges.error ? (
            <div className="p-8 text-center text-xs text-red-700"><AlertCircle className="w-5 h-5 mx-auto mb-1" />{colleges.error}</div>
          ) : (colleges.data?.items || []).length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-500">No colleges found.</div>
          ) : (
            <>
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      <th className="py-3 pl-5 pr-3">College</th>
                      <th className="py-3 px-3">Location</th>
                      <th className="py-3 px-3 text-center">Students</th>
                      <th className="py-3 px-3 text-center">Officers</th>
                      <th className="py-3 px-3">Registered</th>
                      <th className="py-3 px-3">Verification</th>
                      <th className="py-3 px-3">Status</th>
                      <th className="py-3 pl-3 pr-5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-xs">
                    {colleges.data.items.map((c) => (
                      <tr key={c.college_id} className="hover:bg-slate-50/70">
                        <td className="py-3 pl-5 pr-3">
                          <div className="flex items-center gap-2.5">
                            {c.college_logo ? (
                              <img src={c.college_logo} alt={c.college_name} className="w-8 h-8 rounded-lg object-cover border border-slate-200 shrink-0" />
                            ) : (
                              <div className="w-8 h-8 rounded-lg bg-orange-50 text-orange-600 flex items-center justify-center shrink-0"><Building2 className="w-4 h-4" /></div>
                            )}
                            <span className="font-semibold text-slate-900 truncate max-w-[200px]">{c.college_name}</span>
                          </div>
                        </td>
                        <td className="py-3 px-3 text-slate-600 truncate max-w-[160px]">{c.location || '—'}</td>
                        <td className="py-3 px-3 text-center font-semibold tabular-nums">{c.registered_students}</td>
                        <td className="py-3 px-3 text-center font-semibold tabular-nums">{c.placement_officers}</td>
                        <td className="py-3 px-3 text-slate-500 whitespace-nowrap">{formatDate(c.registration_date)}</td>
                        <td className="py-3 px-3">
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize border ${VERIFY_BADGES[c.verification_status]}`}>{c.verification_status}</span>
                        </td>
                        <td className="py-3 px-3">
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${c.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}`}>{c.is_active ? 'Active' : 'Inactive'}</span>
                        </td>
                        <td className="py-3 pl-3 pr-5 text-right whitespace-nowrap">
                          <div className="inline-flex gap-1.5">
                            <button type="button" onClick={() => setSelectedCollege(c)} className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:border-orange-300 cursor-pointer" title="View college details"><Eye className="w-3.5 h-3.5" /></button>
                            {c.verification_status !== 'verified' && (
                              <button type="button" onClick={() => setConfirmState({ open: true, type: 'college', item: c, payload: { verification_status: 'verified' } })} className="p-1.5 rounded-lg border border-emerald-200 text-emerald-700 hover:bg-emerald-50 cursor-pointer" title="Verify college"><CheckCircle2 className="w-3.5 h-3.5" /></button>
                            )}
                            <button type="button" onClick={() => setConfirmState({ open: true, type: 'college', item: c, payload: { is_active: !c.is_active } })} className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:border-amber-300 cursor-pointer" title={c.is_active ? 'Deactivate access' : 'Activate access'}><Power className="w-3.5 h-3.5" /></button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="md:hidden divide-y divide-slate-100">
                {colleges.data.items.map((c) => (
                  <div key={c.college_id} className="p-4 space-y-2.5 text-xs">
                    <div className="flex items-start justify-between gap-2">
                      <div className="font-semibold text-slate-900">{c.college_name}</div>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize border ${VERIFY_BADGES[c.verification_status]}`}>{c.verification_status}</span>
                    </div>
                    <div className="text-slate-500">{c.location || 'Location unspecified'} · {c.registered_students} students · {c.placement_officers} officers</div>
                    <div className="flex gap-2">
                      <button type="button" onClick={() => setSelectedCollege(c)} className="flex-1 py-1.5 rounded-lg border border-slate-200 bg-slate-50 font-medium">Details</button>
                      {c.verification_status !== 'verified' && (
                        <button type="button" onClick={() => setConfirmState({ open: true, type: 'college', item: c, payload: { verification_status: 'verified' } })} className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-semibold">Verify</button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
          <AdminPagination page={colPage} totalPages={colleges.data?.total_pages ?? 1} total={colleges.data?.total ?? 0} loading={colleges.loading} onPageChange={setColPage} />
        </div>
      )}

      {/* OFFICERS TAB */}
      {tab === 'officers' && (
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          <div className="p-4 border-b border-slate-100">
            <div className="relative max-w-sm">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input value={offSearch} onChange={(e) => { setOffSearch(e.target.value); setOffPage(1); }} placeholder="Search officers..." className="w-full h-9 pl-9 pr-3 rounded-lg bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-orange-500" />
            </div>
          </div>
          {officers.loading ? (
            <div className="p-6 space-y-3 animate-pulse">{Array.from({ length: 4 }).map((_, i) => <div key={i} className="h-12 bg-slate-100 rounded-lg" />)}</div>
          ) : (officers.data?.items || []).length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-500">No placement officers found.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse min-w-[640px]">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 pl-5 pr-3">Officer</th>
                    <th className="py-3 px-3">Assigned College</th>
                    <th className="py-3 px-3">Department</th>
                    <th className="py-3 px-3">Last Login</th>
                    <th className="py-3 px-3">Status</th>
                    <th className="py-3 pl-3 pr-5 text-right">Access</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {officers.data.items.map((o) => (
                    <tr key={o.id} className="hover:bg-slate-50/70">
                      <td className="py-3 pl-5 pr-3">
                        <div className="font-semibold text-slate-900">{o.full_name}</div>
                        <div className="text-slate-500">{o.email}</div>
                      </td>
                      <td className="py-3 px-3 text-slate-700">{o.college_name || '—'}</td>
                      <td className="py-3 px-3 text-slate-600">{o.department || '—'}</td>
                      <td className="py-3 px-3 text-slate-500 whitespace-nowrap">{formatDate(o.last_login)}</td>
                      <td className="py-3 px-3">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${o.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}`}>{o.is_active ? 'Active' : 'Inactive'}</span>
                      </td>
                      <td className="py-3 pl-3 pr-5 text-right">
                        <button
                          type="button"
                          onClick={() => setConfirmState({ open: true, type: 'officer', item: o, payload: { is_active: !o.is_active } })}
                          className="px-2.5 py-1.5 rounded-lg border border-slate-200 text-[11px] font-semibold text-slate-700 hover:border-orange-300 cursor-pointer"
                        >
                          {o.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <AdminPagination page={offPage} totalPages={officers.data?.total_pages ?? 1} total={officers.data?.total ?? 0} loading={officers.loading} onPageChange={setOffPage} />
        </div>
      )}

      {/* DRIVES & ACTIVITY TAB */}
      {tab === 'drives' && (
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
          <div className="xl:col-span-2 bg-white border border-slate-200 rounded-xl overflow-hidden min-w-0">
            <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row gap-3 justify-between">
              <div className="text-sm font-semibold text-slate-900">Placement Drives</div>
              <div className="relative w-full sm:w-56">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input value={drvSearch} onChange={(e) => { setDrvSearch(e.target.value); setDrvPage(1); }} placeholder="Search drives..." className="w-full h-8 pl-8 pr-3 rounded-lg bg-slate-50 border border-slate-200 text-xs" />
              </div>
            </div>
            {(drives.data?.items || []).length === 0 ? (
              <div className="p-10 text-center text-xs text-slate-500">No placement drives recorded yet.</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse min-w-[560px]">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      <th className="py-3 pl-5 pr-3">Drive / Company</th>
                      <th className="py-3 px-3">College</th>
                      <th className="py-3 px-3">Year</th>
                      <th className="py-3 px-3 text-center">Regs</th>
                      <th className="py-3 px-3 text-center">Offers</th>
                      <th className="py-3 pl-3 pr-5">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-xs">
                    {drives.data.items.map((d) => (
                      <tr key={d.id} className="hover:bg-slate-50/70">
                        <td className="py-3 pl-5 pr-3">
                          <div className="font-semibold text-slate-900">{d.title}</div>
                          <div className="text-slate-500">{d.company_name}</div>
                        </td>
                        <td className="py-3 px-3 text-slate-600">{d.college_name || '—'}</td>
                        <td className="py-3 px-3 text-slate-600">{d.academic_year || '—'}</td>
                        <td className="py-3 px-3 text-center tabular-nums font-semibold">{d.registrations_count}</td>
                        <td className="py-3 px-3 text-center tabular-nums font-semibold text-emerald-700">{d.offers_count}</td>
                        <td className="py-3 pl-3 pr-5"><span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[10px] font-semibold">{d.status}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <AdminPagination page={drvPage} totalPages={drives.data?.total_pages ?? 1} total={drives.data?.total ?? 0} loading={drives.loading} onPageChange={setDrvPage} />
          </div>

          <div className="bg-white border border-slate-200 rounded-xl flex flex-col min-w-0">
            <div className="p-4 border-b border-slate-100 flex items-center justify-between gap-2">
              <div className="text-sm font-semibold text-slate-900">Placement Activity Feed</div>
              <select value={actCategory} onChange={(e) => setActCategory(e.target.value)} className="h-8 px-2 rounded-lg bg-slate-50 border border-slate-200 text-[11px]">
                <option value="all">All</option>
                <option value="drive">Drives</option>
                <option value="company">Companies</option>
                <option value="job">Jobs</option>
                <option value="internship">Internships</option>
                <option value="interview">Interviews</option>
                <option value="announcement">Announcements</option>
              </select>
            </div>
            <div className="p-4 space-y-3 max-h-[420px] overflow-y-auto">
              {(activities.data?.items || []).length === 0 ? (
                <div className="py-8 text-center text-xs text-slate-500">No activity records yet.</div>
              ) : activities.data.items.map((a) => (
                <div key={a.id} className="rounded-lg border border-slate-100 bg-slate-50/50 p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900 truncate">{a.title}</span>
                    <span className="text-[10px] uppercase font-semibold text-orange-600 shrink-0">{a.category}</span>
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5 truncate">{a.subtitle}{a.college_name ? ` · ${a.college_name}` : ''}</div>
                  <div className="text-[10px] text-slate-400 mt-1">{formatDate(a.timestamp)}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ANALYTICS TAB */}
      {tab === 'analytics' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <DashboardChart
            title="College-Wise Placement Activity"
            subtitle="Drives and offers per institution"
            loading={stats.loading}
            empty={!(st?.college_activity || []).length}
          >
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={st?.college_activity || []} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="value" name="Drives" fill="#EA580C" radius={[4, 4, 0, 0]} />
                <Bar dataKey="secondary" name="Offers" fill="#10B981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </DashboardChart>

          <DashboardChart
            title="Drives by Academic Year"
            subtitle="Annual placement drive volume"
            loading={stats.loading}
            empty={!(st?.drives_by_year || []).length}
          >
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={st?.drives_by_year || []} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                <Tooltip />
                <Bar dataKey="value" name="Drives" fill="#0F172A" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </DashboardChart>

          <DashboardChart
            title="Company Participation"
            subtitle="Top recruiting organizations by drive count"
            loading={stats.loading}
            empty={!(st?.company_participation || []).length}
          >
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={st?.company_participation || []} layout="vertical" margin={{ top: 4, right: 18, left: 10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" horizontal={false} />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                <YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 11, fill: '#475569' }} axisLine={false} tickLine={false} />
                <Tooltip />
                <Bar dataKey="value" name="Drives" fill="#EA580C" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </DashboardChart>

          <DashboardChart
            title="Student Participation & Offers"
            subtitle="Drive registration status distribution"
            loading={stats.loading}
            empty={!(st?.student_participation || []).length}
          >
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={st?.student_participation || []} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={52} outerRadius={86} paddingAngle={3}>
                  {(st?.student_participation || []).map((entry, idx) => (
                    <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
              </PieChart>
            </ResponsiveContainer>
          </DashboardChart>
        </div>
      )}

      {/* College Detail Modal */}
      <AnimatePresence>
        {selectedCollege && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setSelectedCollege(null)} className="fixed inset-0 bg-slate-900/40 backdrop-blur-[2px]" />
            <motion.div initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.96 }} className="relative z-10 w-full max-w-md bg-white border border-slate-200 rounded-2xl shadow-xl overflow-hidden">
              <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-900">College Details</h3>
                <button type="button" onClick={() => setSelectedCollege(null)} className="p-1 rounded-lg text-slate-400 hover:bg-slate-100 cursor-pointer"><X className="w-4 h-4" /></button>
              </div>
              <div className="p-5 space-y-4 text-xs">
                <div className="flex items-center gap-3">
                  <div className="w-11 h-11 rounded-xl bg-orange-50 text-orange-600 flex items-center justify-center shrink-0"><Building2 className="w-5 h-5" /></div>
                  <div>
                    <div className="text-base font-bold text-slate-900">{selectedCollege.college_name}</div>
                    <span className={`inline-flex mt-1 px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize border ${VERIFY_BADGES[selectedCollege.verification_status]}`}>{selectedCollege.verification_status}</span>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3 bg-slate-50 border border-slate-200/80 rounded-xl p-3.5">
                  <div><div className="text-slate-400">Students</div><div className="text-sm font-bold text-slate-900">{selectedCollege.registered_students}</div></div>
                  <div><div className="text-slate-400">Officers</div><div className="text-sm font-bold text-slate-900">{selectedCollege.placement_officers}</div></div>
                  <div><div className="text-slate-400">Drives</div><div className="text-sm font-bold text-slate-900">{selectedCollege.total_drives}</div></div>
                  <div><div className="text-slate-400">Offers</div><div className="text-sm font-bold text-emerald-700">{selectedCollege.total_offers}</div></div>
                </div>
                <div className="space-y-2 text-slate-600">
                  <div className="flex items-center gap-2"><MapPin className="w-3.5 h-3.5 text-slate-400" />{selectedCollege.location || 'Location not specified'}</div>
                  <div className="flex items-center gap-2"><Mail className="w-3.5 h-3.5 text-slate-400" />{selectedCollege.contact_email || 'No contact email'}</div>
                  <div className="flex items-center gap-2"><Globe className="w-3.5 h-3.5 text-slate-400" />{selectedCollege.website || 'No website listed'}</div>
                </div>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      <ConfirmActionModal
        open={confirmState.open}
        title={confirmState.type === 'college' ? 'Update College Status' : 'Update Officer Access'}
        description={
          confirmState.type === 'college'
            ? `Apply this change to ${confirmState.item?.college_name || 'this college'}? Student and placement data will not be deleted.`
            : `${confirmState.payload?.is_active ? 'Activate' : 'Deactivate'} access for ${confirmState.item?.full_name || 'this officer'}? Their RBAC permissions will remain unchanged.`
        }
        confirmLabel="Confirm"
        tone={confirmState.payload?.is_active === false ? 'warning' : 'primary'}
        showReason={true}
        loading={actionLoading}
        onConfirm={handleConfirm}
        onCancel={() => !actionLoading && setConfirmState({ open: false, type: null, item: null, payload: null })}
      />
    </div>
  );
}
