import React, { useCallback, useEffect, useState } from 'react';
import {
  Sparkles,
  CheckCircle2,
  XCircle,
  GitBranch,
  Timer,
  RefreshCw,
  ArrowUp,
  ArrowDown,
  Zap,
  Save,
  AlertCircle,
  ShieldCheck,
  Loader2,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { adminApi } from '../services/adminApi';
import StatCard from '../components/StatCard';
import DashboardChart from '../components/DashboardChart';
import AdminPagination from '../components/AdminPagination';

const RANGE_OPTIONS = [
  { value: '30d', label: '30D' },
  { value: '6m', label: '6M' },
  { value: '12m', label: '12M' },
];

const HEALTH_BADGES = {
  operational: 'bg-emerald-50 text-emerald-700 border-emerald-200/70',
  degraded: 'bg-amber-50 text-amber-700 border-amber-200/70',
  unavailable: 'bg-red-50 text-red-700 border-red-200/70',
  unknown: 'bg-slate-100 text-slate-600 border-slate-200',
};

function formatDateTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export default function AIManagement() {
  const [overview, setOverview] = useState({ data: null, loading: true, error: '' });
  const [providers, setProviders] = useState({ data: [], loading: true, error: '' });
  const [analytics, setAnalytics] = useState({ data: null, loading: true, error: '' });
  const [range, setRange] = useState('6m');

  const [config, setConfig] = useState({
    provider_order: ['gemini', 'groq', 'openrouter'],
    enabled_providers: { gemini: true, groq: true, openrouter: true },
    timeout_seconds: 30,
    rate_limit_per_min: 60,
  });
  const [savingConfig, setSavingConfig] = useState(false);
  const [probingId, setProbingId] = useState('');
  const [banner, setBanner] = useState(null);

  const [logs, setLogs] = useState({ data: null, loading: true, error: '' });
  const [logProvider, setLogProvider] = useState('all');
  const [logStatus, setLogStatus] = useState('all');
  const [fallbackOnly, setFallbackOnly] = useState(false);
  const [logPage, setLogPage] = useState(1);

  const showToast = (tone, message) => {
    setBanner({ tone, message });
    setTimeout(() => setBanner(null), 4500);
  };

  const fetchCore = useCallback(async () => {
    setOverview((s) => ({ ...s, loading: !s.data, error: '' }));
    setProviders((s) => ({ ...s, loading: s.data.length === 0, error: '' }));
    try {
      const [ov, pv, cfg] = await Promise.all([
        adminApi.getAIManagementOverview(),
        adminApi.getAIProviders(),
        adminApi.getAIConfig(),
      ]);
      setOverview({ data: ov, loading: false, error: '' });
      setProviders({ data: pv, loading: false, error: '' });
      setConfig({
        provider_order: cfg.provider_order,
        enabled_providers: cfg.enabled_providers,
        timeout_seconds: cfg.timeout_seconds,
        rate_limit_per_min: cfg.rate_limit_per_min,
      });
    } catch (err) {
      setOverview({ data: null, loading: false, error: err.message });
      setProviders({ data: [], loading: false, error: err.message });
    }
  }, []);

  const fetchAnalytics = useCallback(async (r = range) => {
    setAnalytics((s) => ({ ...s, loading: true, error: '' }));
    try {
      setAnalytics({ data: await adminApi.getAIAnalytics(r), loading: false, error: '' });
    } catch (err) {
      setAnalytics({ data: null, loading: false, error: err.message });
    }
  }, [range]);

  const fetchLogs = useCallback(async () => {
    setLogs((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await adminApi.getAIRequests({
        provider: logProvider,
        status: logStatus,
        fallback_only: fallbackOnly,
        page: logPage,
        page_size: 12,
      });
      setLogs({ data, loading: false, error: '' });
    } catch (err) {
      setLogs({ data: null, loading: false, error: err.message });
    }
  }, [logProvider, logStatus, fallbackOnly, logPage]);

  useEffect(() => { fetchCore(); }, [fetchCore]);
  useEffect(() => { fetchAnalytics(range); }, [range, fetchAnalytics]);
  useEffect(() => { fetchLogs(); }, [fetchLogs]);

  const moveProvider = (idx, dir) => {
    const next = [...config.provider_order];
    const target = idx + dir;
    if (target < 0 || target >= next.length) return;
    [next[idx], next[target]] = [next[target], next[idx]];
    setConfig((c) => ({ ...c, provider_order: next }));
  };

  const toggleProvider = (pid) => {
    setConfig((c) => ({
      ...c,
      enabled_providers: { ...c.enabled_providers, [pid]: !c.enabled_providers[pid] },
    }));
  };

  const handleSaveConfig = async () => {
    setSavingConfig(true);
    try {
      const saved = await adminApi.updateAIConfig(config);
      setConfig({
        provider_order: saved.provider_order,
        enabled_providers: saved.enabled_providers,
        timeout_seconds: saved.timeout_seconds,
        rate_limit_per_min: saved.rate_limit_per_min,
      });
      showToast('success', 'AI Gateway fallback chain & settings updated.');
      fetchCore();
    } catch (err) {
      showToast('error', err.message || 'Failed to save AI settings.');
    } finally {
      setSavingConfig(false);
    }
  };

  const handleProbe = async (pid) => {
    setProbingId(pid);
    try {
      const res = await adminApi.testAIProvider(pid);
      showToast(res.ok ? 'success' : 'error', res.message);
      fetchCore();
      fetchLogs();
      fetchAnalytics(range);
    } catch (err) {
      showToast('error', err.message || 'Probe failed.');
    } finally {
      setProbingId('');
    }
  };

  const ov = overview.data;
  const provMap = Object.fromEntries((providers.data || []).map((p) => [p.id, p]));
  const logItems = logs.data?.items || [];

  return (
    <div className="space-y-6 min-w-0">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900">
            AI Management
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Monitor usage, latency, fallback routing, and live provider health across Gemini, Groq, and OpenRouter.
          </p>
        </div>
        <button
          type="button"
          onClick={() => { fetchCore(); fetchAnalytics(range); fetchLogs(); }}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer self-start sm:self-auto"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {banner && (
        <div className={`px-4 py-2.5 rounded-xl border text-xs font-medium ${banner.tone === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-red-50 border-red-200 text-red-700'}`}>
          {banner.message}
        </div>
      )}

      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <StatCard label="Total AI Requests" value={ov?.total_requests ?? 0} icon={Sparkles} comparisonLabel={`Source: ${ov?.data_source || 'ai_request_logs'}`} index={0} />
        <StatCard label="Successful Requests" value={ov?.successful_requests ?? 0} icon={CheckCircle2} comparisonLabel={typeof ov?.success_rate_pct === 'number' ? `${ov.success_rate_pct}% success rate` : 'No requests yet'} index={1} />
        <StatCard label="Failed Requests" value={ov?.failed_requests ?? 0} icon={XCircle} comparisonLabel="Sanitized telemetry logs" index={2} />
        <StatCard label="Fallbacks Used" value={ov?.fallback_count ?? 0} icon={GitBranch} comparisonLabel="Auto-switched provider" index={3} />
        <div className="bg-white border border-slate-200 rounded-xl p-4 sm:p-5 flex flex-col justify-between">
          <div className="flex items-start justify-between gap-2">
            <span className="text-xs font-medium text-slate-500">Avg Latency</span>
            <div className="w-9 h-9 rounded-lg bg-orange-50 text-orange-600 flex items-center justify-center"><Timer className="w-[18px] h-[18px]" /></div>
          </div>
          <div className="mt-3 text-2xl font-bold text-slate-900 tabular-nums">
            {typeof ov?.avg_latency_ms === 'number' ? `${ov.avg_latency_ms} ms` : '—'}
          </div>
          <p className="mt-2 text-[11px] text-slate-400">
            Active: <strong className="text-slate-600 capitalize">{ov?.current_provider || 'Unverified'}</strong>
          </p>
        </div>
      </div>

      {/* Fallback Chain Config + Provider Controls */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        <section className="xl:col-span-2 bg-white border border-slate-200 rounded-xl p-5 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Provider Fallback Chain</h2>
              <p className="text-xs text-slate-500 mt-0.5">Reorder priorities, toggle availability, or run a live connectivity probe.</p>
            </div>
            <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" /> Keys hidden
            </span>
          </div>

          <div className="space-y-3">
            {config.provider_order.map((pid, idx) => {
              const p = provMap[pid];
              const enabled = Boolean(config.enabled_providers[pid]);
              const badge = HEALTH_BADGES[p?.health_status || 'unknown'];
              return (
                <div key={pid} className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="flex items-start gap-3 min-w-0">
                    <div className="w-7 h-7 rounded-lg bg-white border border-slate-200 text-xs font-bold text-slate-700 flex items-center justify-center shrink-0">
                      #{idx + 1}
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-sm font-semibold text-slate-900">{p?.name || pid}</span>
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize border ${badge}`}>
                          {p?.health_status || 'unknown'}
                        </span>
                        {!p?.configured && (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-200 text-slate-600">Key missing</span>
                        )}
                      </div>
                      <div className="text-[11px] font-mono text-slate-500 mt-0.5">
                        {p?.model || '—'} · {p?.successes ?? 0} ok / {p?.failures ?? 0} err
                        {typeof p?.avg_latency_ms === 'number' ? ` · ${p.avg_latency_ms}ms avg` : ''}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0 flex-wrap">
                    <div className="inline-flex border border-slate-200 rounded-lg bg-white overflow-hidden">
                      <button type="button" disabled={idx === 0} onClick={() => moveProvider(idx, -1)} className="p-1.5 hover:bg-slate-50 disabled:opacity-30 cursor-pointer" title="Move up"><ArrowUp className="w-3.5 h-3.5" /></button>
                      <button type="button" disabled={idx === config.provider_order.length - 1} onClick={() => moveProvider(idx, 1)} className="p-1.5 hover:bg-slate-50 disabled:opacity-30 cursor-pointer border-l border-slate-200" title="Move down"><ArrowDown className="w-3.5 h-3.5" /></button>
                    </div>
                    <button
                      type="button"
                      onClick={() => toggleProvider(pid)}
                      className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold border transition cursor-pointer ${
                        enabled
                          ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                          : 'bg-white border-slate-200 text-slate-500'
                      }`}
                    >
                      {enabled ? 'Enabled' : 'Disabled'}
                    </button>
                    <button
                      type="button"
                      disabled={!p?.configured || Boolean(probingId)}
                      onClick={() => handleProbe(pid)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-orange-200 bg-orange-50 text-orange-700 text-[11px] font-semibold hover:bg-orange-100 disabled:opacity-40 cursor-pointer"
                    >
                      {probingId === pid ? <Loader2 className="w-3 h-3 animate-spin" /> : <Zap className="w-3 h-3" />}
                      Test
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Runtime Parameters */}
        <section className="bg-white border border-slate-200 rounded-xl p-5 flex flex-col justify-between gap-4">
          <div className="space-y-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Gateway Policy</h2>
              <p className="text-xs text-slate-500 mt-0.5">Controls applied to live AI requests.</p>
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Request Timeout (seconds)</label>
                <input
                  type="number"
                  min={5}
                  max={120}
                  value={config.timeout_seconds}
                  onChange={(e) => setConfig((c) => ({ ...c, timeout_seconds: Number(e.target.value) }))}
                  className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200 focus:outline-none focus:bg-white focus:border-orange-500"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Rate Limit (requests / min / user)</label>
                <input
                  type="number"
                  min={5}
                  max={300}
                  value={config.rate_limit_per_min}
                  onChange={(e) => setConfig((c) => ({ ...c, rate_limit_per_min: Number(e.target.value) }))}
                  className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200 focus:outline-none focus:bg-white focus:border-orange-500"
                />
              </div>
              <div className="rounded-lg bg-slate-50 border border-slate-200/80 p-3 text-[11px] text-slate-500">
                Active chain: <strong className="text-slate-800">{config.provider_order.map((p) => p.charAt(0).toUpperCase() + p.slice(1)).join(' → ')}</strong>
              </div>
            </div>
          </div>
          <button
            type="button"
            disabled={savingConfig}
            onClick={handleSaveConfig}
            className="w-full inline-flex items-center justify-center gap-2 py-2.5 rounded-lg bg-orange-600 text-white text-xs font-semibold hover:bg-orange-700 disabled:opacity-60 transition cursor-pointer"
          >
            {savingConfig ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
            {savingConfig ? 'Saving...' : 'Save Configuration'}
          </button>
        </section>
      </div>

      {/* Analytics Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <DashboardChart
          title="AI Request Volume"
          subtitle="Successful, failed & fallback requests"
          filterValue={range}
          filterOptions={RANGE_OPTIONS}
          onFilterChange={setRange}
          loading={analytics.loading}
          empty={!(analytics.data?.series || []).some((p) => p.total > 0)}
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={analytics.data?.series || []} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Line type="monotone" dataKey="succeeded" name="Succeeded" stroke="#10B981" strokeWidth={2} />
              <Line type="monotone" dataKey="failed" name="Failed" stroke="#EF4444" strokeWidth={2} />
              <Line type="monotone" dataKey="fallbacks" name="Fallbacks" stroke="#EA580C" strokeWidth={1.8} strokeDasharray="4 3" />
            </LineChart>
          </ResponsiveContainer>
        </DashboardChart>

        <DashboardChart
          title="Provider Distribution"
          subtitle="Handled requests by AI provider"
          loading={analytics.loading}
          empty={!(analytics.data?.by_provider || []).some((p) => p.requests > 0)}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={analytics.data?.by_provider || []} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="successes" name="Successes" fill="#10B981" radius={[4, 4, 0, 0]} />
              <Bar dataKey="failures" name="Failures" fill="#EF4444" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </DashboardChart>
      </div>

      {/* Telemetry Request Logs */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">AI Request Telemetry Logs</h2>
            <p className="text-xs text-slate-500 mt-0.5">Sanitized execution metadata — prompts and API keys are never stored.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select value={logProvider} onChange={(e) => { setLogProvider(e.target.value); setLogPage(1); }} className="h-8 px-2.5 rounded-lg bg-slate-50 border border-slate-200">
              <option value="all">All Providers</option>
              <option value="gemini">Gemini</option>
              <option value="groq">Groq</option>
              <option value="openrouter">OpenRouter</option>
            </select>
            <select value={logStatus} onChange={(e) => { setLogStatus(e.target.value); setLogPage(1); }} className="h-8 px-2.5 rounded-lg bg-slate-50 border border-slate-200">
              <option value="all">All Status</option>
              <option value="success">Success</option>
              <option value="failed">Failed</option>
            </select>
            <label className="inline-flex items-center gap-1.5 text-slate-600 px-2">
              <input type="checkbox" checked={fallbackOnly} onChange={(e) => { setFallbackOnly(e.target.checked); setLogPage(1); }} />
              Fallback only
            </label>
          </div>
        </div>

        {logs.loading ? (
          <div className="p-6 space-y-2 animate-pulse">{Array.from({ length: 5 }).map((_, i) => <div key={i} className="h-10 bg-slate-100 rounded-lg" />)}</div>
        ) : logs.error ? (
          <div className="p-8 text-center text-xs text-red-700"><AlertCircle className="w-5 h-5 mx-auto mb-1" />{logs.error}</div>
        ) : logItems.length === 0 ? (
          <div className="p-10 text-center text-xs text-slate-500">No AI request logs match the current filter.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse min-w-[680px]">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <th className="py-3 pl-5 pr-3">Timestamp</th>
                  <th className="py-3 px-3">Provider / Model</th>
                  <th className="py-3 px-3">Status</th>
                  <th className="py-3 px-3">Latency</th>
                  <th className="py-3 px-3">Attempts Chain</th>
                  <th className="py-3 pl-3 pr-5">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {logItems.map((lg) => (
                  <tr key={lg.id} className="hover:bg-slate-50/70">
                    <td className="py-2.5 pl-5 pr-3 text-slate-500 whitespace-nowrap">{formatDateTime(lg.created_at)}</td>
                    <td className="py-2.5 px-3">
                      <div className="font-semibold text-slate-900 capitalize">{lg.provider || 'None'}</div>
                      <div className="text-[10px] font-mono text-slate-500">{lg.model || '—'}</div>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize ${lg.status === 'success' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
                        {lg.status}
                      </span>
                      {lg.fallback_used && <span className="ml-1.5 px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 text-[10px] font-semibold">FB</span>}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-600">{lg.latency_ms ? `${lg.latency_ms}ms` : '—'}</td>
                    <td className="py-2.5 px-3 font-mono text-[10px] text-slate-500">{lg.attempts_chain.join(' → ') || '—'}</td>
                    <td className="py-2.5 pl-3 pr-5 text-[11px] text-slate-500 max-w-[240px] truncate">{lg.error_reason || (lg.is_health_probe ? 'Connectivity probe' : 'OK')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <AdminPagination page={logPage} totalPages={logs.data?.total_pages ?? 1} total={logs.data?.total ?? 0} loading={logs.loading} onPageChange={setLogPage} />
      </div>
    </div>
  );
}
