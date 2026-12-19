import React, { useCallback, useEffect, useState } from 'react';
import {
  Users,
  UserCheck,
  UserX,
  AlertTriangle,
  KeyRound,
  ShieldAlert,
  RefreshCw,
  Search,
  LogOut,
  Power,
  AlertCircle,
} from 'lucide-react';
import { adminApi } from '../services/adminApi';
import StatCard from '../components/StatCard';
import AdminPagination from '../components/AdminPagination';
import ConfirmActionModal from '../components/ConfirmActionModal';

function formatDateTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export default function Security() {
  const [tab, setTab] = useState('logins');
  const [overview, setOverview] = useState({ data: null, loading: true, error: '' });

  const [logins, setLogins] = useState({ data: null, loading: true, error: '' });
  const [lgnSearch, setLgnSearch] = useState('');
  const [lgnStatus, setLgnStatus] = useState('all');
  const [lgnPage, setLgnPage] = useState(1);

  const [accounts, setAccounts] = useState({ data: null, loading: true, error: '' });
  const [acctSearch, setAcctSearch] = useState('');
  const [acctPage, setAcctPage] = useState(1);

  const [sessions, setSessions] = useState({ data: null, loading: true, error: '' });
  const [events, setEvents] = useState({ data: null, loading: true, error: '' });

  const [confirmState, setConfirmState] = useState({ open: false, kind: '', target: null });
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState(null);

  const showToast = (tone, msg) => {
    setBanner({ tone, msg });
    setTimeout(() => setBanner(null), 4000);
  };

  const fetchOverview = useCallback(async () => {
    setOverview((s) => ({ ...s, loading: !s.data, error: '' }));
    try {
      setOverview({ data: await adminApi.getSecurityOverview(), loading: false, error: '' });
    } catch (err) {
      setOverview({ data: null, loading: false, error: err.message });
    }
  }, []);

  const fetchLogins = useCallback(async () => {
    setLogins((s) => ({ ...s, loading: true, error: '' }));
    try {
      setLogins({ data: await adminApi.getLoginActivity({ search: lgnSearch, status: lgnStatus, page: lgnPage, page_size: 15 }), loading: false, error: '' });
    } catch (err) {
      setLogins({ data: null, loading: false, error: err.message });
    }
  }, [lgnSearch, lgnStatus, lgnPage]);

  const fetchAccounts = useCallback(async () => {
    setAccounts((s) => ({ ...s, loading: true, error: '' }));
    try {
      setAccounts({ data: await adminApi.getSecurityAccounts({ search: acctSearch, page: acctPage, page_size: 15 }), loading: false, error: '' });
    } catch (err) {
      setAccounts({ data: null, loading: false, error: err.message });
    }
  }, [acctSearch, acctPage]);

  const fetchSessions = useCallback(async () => {
    setSessions((s) => ({ ...s, loading: true, error: '' }));
    try {
      setSessions({ data: await adminApi.getActiveSessions(), loading: false, error: '' });
    } catch (err) {
      setSessions({ data: null, loading: false, error: err.message });
    }
  }, []);

  const fetchEvents = useCallback(async () => {
    setEvents((s) => ({ ...s, loading: true, error: '' }));
    try {
      setEvents({ data: await adminApi.getSecurityEvents(40), loading: false, error: '' });
    } catch (err) {
      setEvents({ data: null, loading: false, error: err.message });
    }
  }, []);

  useEffect(() => { fetchOverview(); fetchSessions(); fetchEvents(); }, [fetchOverview, fetchSessions, fetchEvents]);
  useEffect(() => { const t = setTimeout(fetchLogins, 180); return () => clearTimeout(t); }, [fetchLogins]);
  useEffect(() => { const t = setTimeout(fetchAccounts, 180); return () => clearTimeout(t); }, [fetchAccounts]);

  const handleConfirm = async (reason) => {
    setBusy(true);
    try {
      if (confirmState.kind === 'revoke_session') {
        await adminApi.revokeSession(confirmState.target.id);
        showToast('success', 'Session revoked immediately.');
        fetchSessions();
        fetchOverview();
      } else if (confirmState.kind === 'revoke_all') {
        const res = await adminApi.revokeAllUserSessions(confirmState.target.id);
        showToast('success', `Revoked ${res.revoked_count ?? 0} active session(s).`);
        fetchSessions();
        fetchOverview();
      } else if (confirmState.kind === 'toggle_account') {
        const nextAction = confirmState.target.is_active ? 'deactivate' : 'activate';
        await adminApi.updateUserStatus(confirmState.target.id, nextAction, reason);
        showToast('success', `Account ${nextAction}d.`);
        fetchAccounts();
        fetchOverview();
      }
      setConfirmState({ open: false, kind: '', target: null });
    } catch (err) {
      showToast('error', err.message || 'Operation failed.');
    } finally {
      setBusy(false);
    }
  };

  const ov = overview.data;
  const repeated = logins.data?.repeated_failure_accounts || [];

  return (
    <div className="space-y-6 min-w-0">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900">
            Authentication & Security
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Monitor logins, repeated failures, tracked JWT sessions, account status, and security events.
          </p>
        </div>
        <button
          type="button"
          onClick={() => { fetchOverview(); fetchLogins(); fetchAccounts(); fetchSessions(); fetchEvents(); }}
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

      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-4">
        <StatCard label="Registered Accounts" value={ov?.total_accounts ?? 0} icon={Users} index={0} />
        <StatCard label="Active Accounts" value={ov?.active_accounts ?? 0} icon={UserCheck} index={1} />
        <StatCard label="Inactive / Suspended" value={(ov?.inactive_accounts ?? 0) + (ov?.suspended_accounts ?? 0)} icon={UserX} index={2} />
        <StatCard label="Login Failures (24h)" value={ov?.recent_login_failures_24h ?? 0} icon={AlertTriangle} index={3} />
        <StatCard label="Active Sessions" value={ov?.active_sessions ?? 0} icon={KeyRound} comparisonLabel="Tracked JWT sessions" index={4} />
        <StatCard label="Security Events" value={ov?.security_events_count ?? 0} icon={ShieldAlert} index={5} />
      </div>

      {/* Repeated Failure Alert */}
      {repeated.length > 0 && (
        <div className="rounded-xl bg-amber-50 border border-amber-200 p-4 text-xs text-amber-900 space-y-1.5">
          <div className="font-semibold flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4 text-amber-600" />
            Repeated Failed Login Attempts Detected (last 24h)
          </div>
          <div className="flex flex-wrap gap-2">
            {repeated.map((r) => (
              <span key={r.identifier} className="px-2.5 py-1 rounded-full bg-white border border-amber-200 font-mono text-[11px]">
                {r.identifier} ({r.failures_24h} fails)
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Tabs */}
      <div className="flex items-center gap-2 overflow-x-auto pb-1">
        {[
          { id: 'logins', label: 'Login Activity' },
          { id: 'sessions', label: `Active Sessions (${sessions.data?.total ?? 0})` },
          { id: 'accounts', label: 'Account Security' },
          { id: 'events', label: 'Security Events' },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`px-4 py-2 rounded-lg text-xs font-semibold whitespace-nowrap transition cursor-pointer ${
              tab === t.id ? 'bg-orange-600 text-white shadow-xs' : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* LOGIN ACTIVITY */}
      {tab === 'logins' && (
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row gap-3 justify-between">
            <div className="relative flex-1 max-w-sm">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input value={lgnSearch} onChange={(e) => { setLgnSearch(e.target.value); setLgnPage(1); }} placeholder="Search email, user, or IP..." className="w-full h-9 pl-9 pr-3 rounded-lg bg-slate-50 border border-slate-200 text-xs" />
            </div>
            <select value={lgnStatus} onChange={(e) => { setLgnStatus(e.target.value); setLgnPage(1); }} className="h-9 px-3 rounded-lg bg-slate-50 border border-slate-200 text-xs">
              <option value="all">All Attempts</option>
              <option value="success">Successful</option>
              <option value="failed">Failed</option>
            </select>
          </div>
          {(logins.data?.items || []).length === 0 ? (
            <div className="p-10 text-center text-xs text-slate-500">No login records found.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse min-w-[640px]">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 pl-5 pr-3">Identifier / User</th>
                    <th className="py-3 px-3">Role</th>
                    <th className="py-3 px-3">Status</th>
                    <th className="py-3 px-3">Reason</th>
                    <th className="py-3 px-3">IP</th>
                    <th className="py-3 pl-3 pr-5">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {logins.data.items.map((l) => (
                    <tr key={l.id} className="hover:bg-slate-50/70">
                      <td className="py-2.5 pl-5 pr-3">
                        <div className="font-semibold text-slate-900">{l.user_name || l.identifier}</div>
                        <div className="text-slate-500">{l.identifier}</div>
                      </td>
                      <td className="py-2.5 px-3 capitalize text-slate-600">{l.user_role ? l.user_role.replace('_', ' ') : '—'}</td>
                      <td className="py-2.5 px-3"><span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize ${l.status === 'success' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>{l.status}</span></td>
                      <td className="py-2.5 px-3 text-slate-600">{l.reason || '—'}</td>
                      <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500">{l.ip_address || '—'}</td>
                      <td className="py-2.5 pl-3 pr-5 text-slate-500 whitespace-nowrap">{formatDateTime(l.timestamp)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <AdminPagination page={lgnPage} totalPages={logins.data?.total_pages ?? 1} total={logins.data?.total ?? 0} loading={logins.loading} onPageChange={setLgnPage} />
        </div>
      )}

      {/* ACTIVE SESSIONS */}
      {tab === 'sessions' && (
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          <div className="p-4 border-b border-slate-100 text-xs text-slate-500">
            Real server-side tracked JWT sessions stored in MongoDB (<span className="font-mono">user_sessions</span>). Revoking a session immediately blocks its token.
          </div>
          {(sessions.data?.items || []).length === 0 ? (
            <div className="p-10 text-center text-xs text-slate-500">No active tracked sessions found.</div>
          ) : (
            <>
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-left border-collapse min-w-[660px]">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      <th className="py-3 pl-5 pr-3">User</th>
                      <th className="py-3 px-3">Role</th>
                      <th className="py-3 px-3">IP / Device</th>
                      <th className="py-3 px-3">Created</th>
                      <th className="py-3 px-3">Expires</th>
                      <th className="py-3 pl-3 pr-5 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-xs">
                    {sessions.data.items.map((s) => (
                      <tr key={s.id} className="hover:bg-slate-50/70">
                        <td className="py-2.5 pl-5 pr-3">
                          <div className="font-semibold text-slate-900">{s.user_name || 'User'}</div>
                          <div className="text-slate-500">{s.user_email}</div>
                        </td>
                        <td className="py-2.5 px-3 capitalize text-slate-600">{s.user_role.replace('_', ' ')}</td>
                        <td className="py-2.5 px-3">
                          <div className="font-mono text-[11px] text-slate-700">{s.ip_address || '—'}</div>
                          <div className="text-[10px] text-slate-400 truncate max-w-[200px]">{s.user_agent || 'Browser session'}</div>
                        </td>
                        <td className="py-2.5 px-3 text-slate-500 whitespace-nowrap">{formatDateTime(s.created_at)}</td>
                        <td className="py-2.5 px-3 text-slate-500 whitespace-nowrap">{formatDateTime(s.expires_at)}</td>
                        <td className="py-2.5 pl-3 pr-5 text-right">
                          <button
                            type="button"
                            onClick={() => setConfirmState({ open: true, kind: 'revoke_session', target: s })}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-red-200 bg-red-50 text-red-700 text-[11px] font-semibold hover:bg-red-100 cursor-pointer"
                          >
                            <LogOut className="w-3 h-3" /> Revoke
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="md:hidden divide-y divide-slate-100">
                {sessions.data.items.map((s) => (
                  <div key={s.id} className="p-4 space-y-2 text-xs">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="font-semibold text-slate-900 truncate">{s.user_name || 'User'}</div>
                        <div className="text-slate-500 truncate">{s.user_email}</div>
                      </div>
                      <span className="shrink-0 capitalize text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">{s.user_role.replace('_', ' ')}</span>
                    </div>
                    <div className="text-[11px] text-slate-500 font-mono truncate">{s.ip_address || '—'} · {formatDateTime(s.created_at)}</div>
                    <button
                      type="button"
                      onClick={() => setConfirmState({ open: true, kind: 'revoke_session', target: s })}
                      className="w-full inline-flex items-center justify-center gap-1.5 py-2 rounded-lg border border-red-200 bg-red-50 text-red-700 text-xs font-semibold cursor-pointer"
                    >
                      <LogOut className="w-3.5 h-3.5" /> Revoke Session
                    </button>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      {/* ACCOUNT SECURITY */}
      {tab === 'accounts' && (
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          <div className="p-4 border-b border-slate-100">
            <div className="relative max-w-sm">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input value={acctSearch} onChange={(e) => { setAcctSearch(e.target.value); setAcctPage(1); }} placeholder="Search accounts..." className="w-full h-9 pl-9 pr-3 rounded-lg bg-slate-50 border border-slate-200 text-xs" />
            </div>
          </div>
          {(accounts.data?.items || []).length === 0 ? (
            <div className="p-10 text-center text-xs text-slate-500">No accounts found.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse min-w-[680px]">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 pl-5 pr-3">Account</th>
                    <th className="py-3 px-3">Role</th>
                    <th className="py-3 px-3">Status</th>
                    <th className="py-3 px-3 text-center">Fails (24h)</th>
                    <th className="py-3 px-3">Last Login</th>
                    <th className="py-3 pl-3 pr-5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {accounts.data.items.map((a) => (
                    <tr key={a.id} className="hover:bg-slate-50/70">
                      <td className="py-2.5 pl-5 pr-3">
                        <div className="font-semibold text-slate-900">{a.full_name}</div>
                        <div className="text-slate-500">{a.email}</div>
                      </td>
                      <td className="py-2.5 px-3 capitalize text-slate-600">{a.role.replace('_', ' ')}</td>
                      <td className="py-2.5 px-3">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize ${a.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>{a.account_status}</span>
                      </td>
                      <td className="py-2.5 px-3 text-center font-semibold tabular-nums">{a.failed_attempts_24h > 0 ? <span className="text-red-600">{a.failed_attempts_24h}</span> : <span className="text-slate-400">0</span>}</td>
                      <td className="py-2.5 px-3 text-slate-500 whitespace-nowrap">{formatDateTime(a.last_login)}</td>
                      <td className="py-2.5 pl-3 pr-5 text-right whitespace-nowrap">
                        <div className="inline-flex gap-1.5">
                          <button type="button" onClick={() => setConfirmState({ open: true, kind: 'revoke_all', target: a })} className="px-2 py-1 rounded-lg border border-slate-200 text-[11px] font-medium text-slate-600 hover:border-red-300 cursor-pointer" title="Revoke all sessions">Revoke All</button>
                          <button type="button" onClick={() => setConfirmState({ open: true, kind: 'toggle_account', target: a })} className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:border-amber-300 cursor-pointer" title={a.is_active ? 'Deactivate' : 'Activate'}><Power className="w-3.5 h-3.5" /></button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <AdminPagination page={acctPage} totalPages={accounts.data?.total_pages ?? 1} total={accounts.data?.total ?? 0} loading={accounts.loading} onPageChange={setAcctPage} />
        </div>
      )}

      {/* SECURITY EVENTS */}
      {tab === 'events' && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 sm:p-5 space-y-3">
          {events.error ? (
            <div className="py-8 text-center text-xs text-red-700"><AlertCircle className="w-5 h-5 mx-auto mb-1" />{events.error}</div>
          ) : (events.data?.items || []).length === 0 ? (
            <div className="py-10 text-center text-xs text-slate-500">No security events recorded yet.</div>
          ) : events.data.items.map((ev) => (
            <div key={ev.id} className="rounded-xl border border-slate-200/80 bg-slate-50/50 p-3.5 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono font-semibold text-slate-900">{ev.action}</span>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize ${ev.status === 'success' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>{ev.status}</span>
                </div>
                <div className="text-slate-600 mt-0.5">{ev.description}</div>
                <div className="text-[11px] text-slate-400 mt-0.5">{ev.user_name}{ev.ip_address ? ` · ${ev.ip_address}` : ''}</div>
              </div>
              <div className="text-[11px] text-slate-500 whitespace-nowrap">{formatDateTime(ev.timestamp)}</div>
            </div>
          ))}
        </div>
      )}

      <ConfirmActionModal
        open={confirmState.open}
        title={
          confirmState.kind === 'revoke_session'
            ? 'Revoke Active Session'
            : confirmState.kind === 'revoke_all'
            ? 'Revoke All User Sessions'
            : confirmState.target?.is_active
            ? 'Deactivate Account'
            : 'Activate Account'
        }
        description={
          confirmState.kind === 'revoke_session'
            ? `Immediately invalidate this session for ${confirmState.target?.user_email || 'the user'}?`
            : confirmState.kind === 'revoke_all'
            ? `Sign out ${confirmState.target?.full_name || 'this user'} from all tracked active sessions?`
            : `Apply status change to ${confirmState.target?.full_name || 'this account'}?`
        }
        confirmLabel="Confirm"
        tone={confirmState.kind === 'toggle_account' && !confirmState.target?.is_active ? 'primary' : 'danger'}
        showReason={confirmState.kind === 'toggle_account'}
        loading={busy}
        onConfirm={handleConfirm}
        onCancel={() => !busy && setConfirmState({ open: false, kind: '', target: null })}
      />
    </div>
  );
}
