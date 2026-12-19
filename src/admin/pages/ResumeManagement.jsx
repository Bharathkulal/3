import React, { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  FileUp,
  FileCheck2,
  Sparkles,
  AlertTriangle,
  Clock,
  Search,
  RefreshCw,
  Eye,
  ExternalLink,
  RotateCw,
  X,
  FileText,
  AlertCircle,
  Loader2,
  CheckCircle2,
  History,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  LineChart,
  Line,
} from 'recharts';
import { adminApi } from '../services/adminApi';
import StatCard from '../components/StatCard';
import DashboardChart from '../components/DashboardChart';
import AdminPagination from '../components/AdminPagination';
import ConfirmActionModal from '../components/ConfirmActionModal';

const STATUS_STYLES = {
  completed: 'bg-emerald-50 text-emerald-700 border-emerald-200/70',
  pending: 'bg-amber-50 text-amber-700 border-amber-200/70',
  failed: 'bg-red-50 text-red-700 border-red-200/70',
};

const PIE_COLORS = ['#EA580C', '#0F172A', '#10B981', '#EF4444', '#64748B'];

function formatDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function formatBytes(bytes) {
  if (typeof bytes !== 'number' || Number.isNaN(bytes) || bytes < 0) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function ResumeManagement() {
  const [analytics, setAnalytics] = useState({ data: null, loading: true, error: '' });
  const [list, setList] = useState({ data: null, loading: true, error: '' });

  const [search, setSearch] = useState('');
  const [fileFormat, setFileFormat] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [page, setPage] = useState(1);

  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState({ data: null, history: null, loading: false, error: '' });
  const [detailTab, setDetailTab] = useState('metadata');

  const [retryModal, setRetryModal] = useState({ open: false, resume: null });
  const [retrying, setRetrying] = useState(false);
  const [banner, setBanner] = useState(null);

  const showToast = (tone, message) => {
    setBanner({ tone, message });
    setTimeout(() => setBanner(null), 4000);
  };

  const fetchAnalytics = useCallback(async () => {
    setAnalytics((s) => ({ ...s, loading: !s.data, error: '' }));
    try {
      setAnalytics({ data: await adminApi.getResumeAnalytics(), loading: false, error: '' });
    } catch (err) {
      setAnalytics({ data: null, loading: false, error: err.message });
    }
  }, []);

  const fetchList = useCallback(async () => {
    setList((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getResumes({
        search,
        file_format: fileFormat,
        status: statusFilter,
        date_from: dateFrom,
        date_to: dateTo,
        page,
        page_size: 10,
      });
      setList({ data, loading: false, error: '' });
    } catch (err) {
      setList({ data: null, loading: false, error: err.message });
    }
  }, [search, fileFormat, statusFilter, dateFrom, dateTo, page]);

  useEffect(() => { fetchAnalytics(); }, [fetchAnalytics]);
  useEffect(() => { const t = setTimeout(fetchList, 180); return () => clearTimeout(t); }, [fetchList]);

  const openDetail = async (id) => {
    setSelectedId(id);
    setDetailTab('metadata');
    setDetail({ data: null, history: null, loading: true, error: '' });
    try {
      const [d, h] = await Promise.all([
        adminApi.getResumeDetail(id),
        adminApi.getResumeHistory(id),
      ]);
      setDetail({ data: d, history: h, loading: false, error: '' });
    } catch (err) {
      setDetail({ data: null, history: null, loading: false, error: err.message });
    }
  };

  const handleOpenOriginal = async (resumeId) => {
    try {
      const res = await adminApi.getResumeAccess(resumeId);
      if (!res.available || !res.url) {
        showToast('error', res.message || 'Original file preview is not available for this record.');
        return;
      }
      window.open(res.url, '_blank', 'noopener,noreferrer');
    } catch (err) {
      showToast('error', err.message || 'Failed to retrieve file access URL.');
    }
  };

  const handleConfirmRetry = async () => {
    if (!retryModal.resume) return;
    setRetrying(true);
    try {
      const res = await adminApi.retryResume(retryModal.resume.id);
      setRetryModal({ open: false, resume: null });
      showToast('success', res.message || 'Resume queued for retry.');
      fetchList();
      fetchAnalytics();
      if (selectedId === retryModal.resume.id) openDetail(selectedId);
    } catch (err) {
      showToast('error', err.message || 'Retry failed.');
    } finally {
      setRetrying(false);
    }
  };

  const sum = analytics.data?.summary;
  const items = list.data?.items || [];

  return (
    <div className="space-y-6 min-w-0">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900">
            Resume Management
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Monitor resume uploads, processing health, generated documents, and failed parsing jobs.
          </p>
        </div>
        <button
          type="button"
          onClick={() => { fetchAnalytics(); fetchList(); }}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition cursor-pointer self-start sm:self-auto"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${list.loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {banner && (
        <div className={`px-4 py-2.5 rounded-xl border text-xs font-medium ${banner.tone === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-red-50 border-red-200 text-red-700'}`}>
          {banner.message}
        </div>
      )}

      {/* Overview KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <StatCard label="Uploaded Resumes" value={sum?.total_uploaded ?? 0} icon={FileUp} index={0} />
        <StatCard label="Successfully Processed" value={sum?.successfully_processed ?? 0} icon={FileCheck2} index={1} />
        <StatCard label="Generated Resumes" value={sum?.generated_resumes ?? 0} icon={Sparkles} index={2} />
        <StatCard label="Failed Processing" value={sum?.failed_processing ?? 0} icon={AlertTriangle} index={3} />
        <StatCard label="Pending Processing" value={sum?.pending_processing ?? 0} icon={Clock} index={4} />
      </div>

      {/* Filters */}
      <div className="bg-white border border-slate-200 rounded-xl p-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="relative lg:col-span-2">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
              placeholder="Search student, email, or filename..."
              className="w-full h-9 pl-9 pr-3 rounded-lg bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-orange-500"
            />
          </div>
          <select value={fileFormat} onChange={(e) => { setFileFormat(e.target.value); setPage(1); }} className="h-9 px-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700">
            <option value="all">All Formats</option>
            <option value="PDF">PDF</option>
            <option value="DOCX">DOCX</option>
            <option value="BUILDER">Builder</option>
          </select>
          <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }} className="h-9 px-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700">
            <option value="all">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="pending">Pending</option>
            <option value="failed">Failed</option>
          </select>
          <div className="flex gap-2">
            <input type="date" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setPage(1); }} aria-label="From date" className="flex-1 min-w-0 h-9 px-2 rounded-lg bg-slate-50 border border-slate-200 text-[11px]" />
            <input type="date" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setPage(1); }} aria-label="To date" className="flex-1 min-w-0 h-9 px-2 rounded-lg bg-slate-50 border border-slate-200 text-[11px]" />
          </div>
        </div>
      </div>

      {/* Table */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        {list.loading ? (
          <div className="p-6 space-y-3 animate-pulse">{Array.from({ length: 5 }).map((_, i) => <div key={i} className="h-12 bg-slate-100 rounded-lg" />)}</div>
        ) : list.error ? (
          <div className="p-10 text-center text-xs text-red-700"><AlertCircle className="w-5 h-5 mx-auto mb-1" />{list.error}</div>
        ) : items.length === 0 ? (
          <div className="p-12 text-center space-y-2">
            <FileText className="w-8 h-8 text-slate-300 mx-auto" />
            <p className="text-sm font-medium text-slate-700">No resume records found</p>
          </div>
        ) : (
          <>
            <div className="hidden lg:block overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 pl-5 pr-3">Student</th>
                    <th className="py-3 px-3">Resume Filename</th>
                    <th className="py-3 px-3">Format</th>
                    <th className="py-3 px-3">Size</th>
                    <th className="py-3 px-3">Uploaded</th>
                    <th className="py-3 px-3">Status</th>
                    <th className="py-3 px-3 text-center">ATS</th>
                    <th className="py-3 pl-3 pr-5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {items.map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50/70">
                      <td className="py-3 pl-5 pr-3">
                        <div className="font-semibold text-slate-900 truncate max-w-[160px]">{r.student_name}</div>
                        <div className="text-slate-500 truncate max-w-[160px]">{r.student_email}</div>
                      </td>
                      <td className="py-3 px-3 font-medium text-slate-800 truncate max-w-[200px]">{r.filename}</td>
                      <td className="py-3 px-3"><span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-mono text-[10px] font-semibold">{r.file_format}</span></td>
                      <td className="py-3 px-3 text-slate-500 whitespace-nowrap">{formatBytes(r.file_size_bytes)}</td>
                      <td className="py-3 px-3 text-slate-500 whitespace-nowrap">{formatDate(r.upload_date)}</td>
                      <td className="py-3 px-3">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize border ${STATUS_STYLES[r.processing_status] || STATUS_STYLES.pending}`}>
                          {r.processing_status}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-center font-semibold tabular-nums">
                        {typeof r.ats_score === 'number' ? <span className="text-orange-700">{r.ats_score}</span> : <span className="text-slate-300">—</span>}
                      </td>
                      <td className="py-3 pl-3 pr-5 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1.5">
                          <button type="button" onClick={() => openDetail(r.id)} title="View metadata & history" className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:border-orange-300 cursor-pointer"><Eye className="w-3.5 h-3.5" /></button>
                          {r.has_preview_url && (
                            <button type="button" onClick={() => handleOpenOriginal(r.id)} title="Open original file" className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:border-sky-300 cursor-pointer"><ExternalLink className="w-3.5 h-3.5" /></button>
                          )}
                          {r.has_error && (
                            <button type="button" onClick={() => setRetryModal({ open: true, resume: r })} title="Retry failed processing" className="p-1.5 rounded-lg border border-amber-200 bg-amber-50 text-amber-700 hover:bg-amber-100 cursor-pointer"><RotateCw className="w-3.5 h-3.5" /></button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="lg:hidden divide-y divide-slate-100">
              {items.map((r) => (
                <div key={r.id} className="p-4 space-y-2.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-slate-900 truncate">{r.filename}</div>
                      <div className="text-slate-500 truncate">{r.student_name} · {r.student_email}</div>
                    </div>
                    <span className={`shrink-0 px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize border ${STATUS_STYLES[r.processing_status]}`}>{r.processing_status}</span>
                  </div>
                  <div className="flex items-center justify-between text-[11px] text-slate-500">
                    <span>{r.file_format} · {formatBytes(r.file_size_bytes)}</span>
                    <span>{typeof r.ats_score === 'number' ? `ATS ${r.ats_score}` : formatDate(r.upload_date)}</span>
                  </div>
                  <div className="flex gap-2">
                    <button type="button" onClick={() => openDetail(r.id)} className="flex-1 py-1.5 rounded-lg border border-slate-200 bg-slate-50 font-medium">Details</button>
                    {r.has_error && (
                      <button type="button" onClick={() => setRetryModal({ open: true, resume: r })} className="px-3 py-1.5 rounded-lg bg-amber-600 text-white font-semibold">Retry</button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
        <AdminPagination page={page} totalPages={list.data?.total_pages ?? 1} total={list.data?.total ?? 0} loading={list.loading} onPageChange={setPage} />
      </div>

      {/* Analytics Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <DashboardChart title="PDF vs DOCX Uploads" subtitle="File format breakdown" loading={analytics.loading} empty={!(analytics.data?.format_distribution || []).length}>
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie data={analytics.data?.format_distribution || []} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={52} outerRadius={86} paddingAngle={3}>
                {(analytics.data?.format_distribution || []).map((entry, idx) => <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />)}
              </Pie>
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
            </PieChart>
          </ResponsiveContainer>
        </DashboardChart>

        <DashboardChart title="Successful vs Failed Processing" subtitle="Pipeline processing health" loading={analytics.loading} empty={!(analytics.data?.success_vs_failed || []).some((d) => d.value > 0)}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={analytics.data?.success_vs_failed || []} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <Tooltip />
              <Bar dataKey="value" name="Resumes" radius={[4, 4, 0, 0]} maxBarSize={48}>
                {(analytics.data?.success_vs_failed || []).map((entry) => (
                  <Cell key={entry.name} fill={entry.name === 'Successful' ? '#10B981' : entry.name === 'Failed' ? '#EF4444' : '#F59E0B'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </DashboardChart>

        <div className="lg:col-span-2">
          <DashboardChart title="Monthly Uploads & Generation Trends" subtitle="Last 6 months of resume activity" loading={analytics.loading} empty={!(analytics.data?.monthly_trends || []).some((p) => p.uploads > 0 || p.generated > 0 || p.succeeded > 0)}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={analytics.data?.monthly_trends || []} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="uploads" name="Uploaded" stroke="#0F172A" strokeWidth={2} />
                <Line type="monotone" dataKey="generated" name="Generated" stroke="#EA580C" strokeWidth={2} />
                <Line type="monotone" dataKey="failed" name="Failed" stroke="#EF4444" strokeWidth={1.8} strokeDasharray="4 3" />
              </LineChart>
            </ResponsiveContainer>
          </DashboardChart>
        </div>
      </div>

      {/* Resume Detail Drawer */}
      <AnimatePresence>
        {selectedId && (
          <div className="fixed inset-0 z-50 flex justify-end">
            <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setSelectedId(null)} className="fixed inset-0 bg-slate-900/40 backdrop-blur-[2px]" />
            <motion.aside initial={{ x: '100%' }} animate={{ x: 0 }} exit={{ x: '100%' }} transition={{ duration: 0.24, ease: [0.16, 1, 0.3, 1] }} className="relative z-10 w-full max-w-lg bg-white h-full border-l border-slate-200 shadow-2xl flex flex-col">
              <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">Resume Metadata & Diagnostics</h2>
                <button type="button" onClick={() => setSelectedId(null)} className="p-1.5 rounded-lg text-slate-400 hover:bg-slate-100 cursor-pointer"><X className="w-4 h-4" /></button>
              </div>
              <div className="flex-1 overflow-y-auto p-5 space-y-4">
                {detail.loading ? (
                  <div className="py-16 flex justify-center"><Loader2 className="w-6 h-6 text-orange-600 animate-spin" /></div>
                ) : detail.error ? (
                  <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">{detail.error}</div>
                ) : detail.data ? (
                  <>
                    <div>
                      <div className="text-base font-bold text-slate-900">{detail.data.filename}</div>
                      <div className="text-xs text-slate-500 mt-0.5">{detail.data.student_name} · {detail.data.student_email}</div>
                      <div className="flex flex-wrap gap-2 mt-3">
                        {detail.data.has_preview_url && (
                          <button type="button" onClick={() => handleOpenOriginal(detail.data.id)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-orange-600 text-white text-xs font-semibold cursor-pointer"><ExternalLink className="w-3.5 h-3.5" /> Open Original</button>
                        )}
                        {detail.data.can_retry && (
                          <button type="button" onClick={() => setRetryModal({ open: true, resume: detail.data })} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-amber-200 bg-amber-50 text-amber-800 text-xs font-semibold cursor-pointer"><RotateCw className="w-3.5 h-3.5" /> Retry Processing</button>
                        )}
                      </div>
                    </div>

                    <div className="flex border-b border-slate-200 gap-4 text-xs font-semibold">
                      <button type="button" onClick={() => setDetailTab('metadata')} className={`pb-2 border-b-2 cursor-pointer ${detailTab === 'metadata' ? 'border-orange-600 text-orange-600' : 'border-transparent text-slate-500'}`}>Metadata</button>
                      <button type="button" onClick={() => setDetailTab('history')} className={`pb-2 border-b-2 cursor-pointer ${detailTab === 'history' ? 'border-orange-600 text-orange-600' : 'border-transparent text-slate-500'}`}>Processing History</button>
                    </div>

                    {detailTab === 'metadata' ? (
                      <div className="space-y-3 text-xs">
                        <div className="grid grid-cols-2 gap-3 bg-slate-50 border border-slate-200/80 rounded-xl p-3.5">
                          <div><div className="text-slate-400">Format</div><div className="font-semibold text-slate-900">{detail.data.file_format}</div></div>
                          <div><div className="text-slate-400">Size</div><div className="font-semibold text-slate-900">{formatBytes(detail.data.file_size_bytes)}</div></div>
                          <div><div className="text-slate-400">Extraction</div><div className="font-semibold capitalize text-slate-900">{detail.data.extraction_status}</div></div>
                          <div><div className="text-slate-400">AI Parsing</div><div className="font-semibold capitalize text-slate-900">{detail.data.ai_parsing_status}</div></div>
                          <div><div className="text-slate-400">ATS Score</div><div className="font-semibold text-orange-700">{typeof detail.data.ats_score === 'number' ? detail.data.ats_score : 'Not analyzed'}</div></div>
                          <div><div className="text-slate-400">Uploaded</div><div className="font-semibold text-slate-900">{formatDate(detail.data.upload_date)}</div></div>
                        </div>
                        {detail.data.error_message && (
                          <div className="rounded-xl bg-red-50 border border-red-200 p-3.5 text-red-800">
                            <div className="font-semibold">Processing Error</div>
                            <div className="mt-1 font-mono text-[11px] break-words">{detail.data.error_message}</div>
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="space-y-3 text-xs">
                        {[...(detail.history?.processing_steps || []), ...(detail.history?.phase2_stages || []), ...(detail.history?.retry_history || [])].length === 0 ? (
                          <div className="py-6 text-center text-slate-500">No detailed step logs stored.</div>
                        ) : (
                          [...(detail.history?.processing_steps || []), ...(detail.history?.phase2_stages || []), ...(detail.history?.retry_history || [])].map((st, idx) => (
                            <div key={idx} className="flex items-start gap-2.5 rounded-lg border border-slate-100 bg-slate-50/50 p-3">
                              {st.status === 'completed' ? <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" /> : <History className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />}
                              <div className="min-w-0 flex-1">
                                <div className="font-semibold text-slate-900">{st.step} <span className="font-normal text-slate-500">({st.status})</span></div>
                                {st.detail && <div className="text-slate-600 mt-0.5 break-words">{st.detail}</div>}
                              </div>
                            </div>
                          ))
                        )}
                      </div>
                    )}
                  </>
                ) : null}
              </div>
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      <ConfirmActionModal
        open={retryModal.open}
        title="Retry Failed Resume Processing"
        description={`Queue "${retryModal.resume?.filename || 'this resume'}" for reprocessing? The original uploaded file and any student edits remain strictly untouched.`}
        confirmLabel="Queue Retry"
        tone="warning"
        loading={retrying}
        onConfirm={handleConfirmRetry}
        onCancel={() => !retrying && setRetryModal({ open: false, resume: null })}
      />
    </div>
  );
}
