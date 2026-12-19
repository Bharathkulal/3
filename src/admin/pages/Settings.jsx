import React, { useCallback, useEffect, useState } from 'react';
import {
  Globe,
  Sliders,
  Sparkles,
  Bell,
  HardDrive,
  Lock,
  History,
  Save,
  RotateCcw,
  CheckCircle2,
  AlertCircle,
  Loader2,
} from 'lucide-react';
import { adminApi } from '../services/adminApi';
import ConfirmActionModal from '../components/ConfirmActionModal';

const TABS = [
  { id: 'general', label: 'General', icon: Globe },
  { id: 'platform', label: 'Platform', icon: Sliders },
  { id: 'ai', label: 'AI Config', icon: Sparkles },
  { id: 'notifications', label: 'Notifications', icon: Bell },
  { id: 'storage', label: 'Storage', icon: HardDrive },
  { id: 'security', label: 'Security Policy', icon: Lock },
  { id: 'history', label: 'Change History', icon: History },
];

function ToggleRow({ label, description, checked, onChange }) {
  return (
    <label className="flex items-start justify-between gap-4 py-3 border-b border-slate-100 last:border-b-0 cursor-pointer">
      <div className="min-w-0">
        <div className="text-xs font-semibold text-slate-900">{label}</div>
        {description && <div className="text-[11px] text-slate-500 mt-0.5">{description}</div>}
      </div>
      <input
        type="checkbox"
        checked={Boolean(checked)}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 w-4 h-4 accent-orange-600 shrink-0 cursor-pointer"
      />
    </label>
  );
}

function formatDateTime(iso) {
  if (!iso) return 'Never';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export default function Settings() {
  const [tab, setTab] = useState('general');
  const [loaded, setLoaded] = useState(null);
  const [draft, setDraft] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [banner, setBanner] = useState(null);

  const showToast = (tone, message) => {
    setBanner({ tone, message });
    setTimeout(() => setBanner(null), 4500);
  };

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [cfg, hist] = await Promise.all([
        adminApi.getSettings(),
        adminApi.getSettingsHistory(30),
      ]);
      setLoaded(cfg);
      setDraft(JSON.parse(JSON.stringify(cfg)));
      setHistory(hist.items || []);
    } catch (err) {
      setError(err.message || 'Failed to load platform settings.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadAll(); }, [loadAll]);

  const setSecField = (sec, key, val) => {
    setDraft((prev) => ({
      ...prev,
      [sec]: { ...prev[sec], [key]: val },
    }));
  };

  const handleSave = async (changeNote) => {
    if (!draft) return;
    setSaving(true);
    try {
      const saved = await adminApi.updateSettings({
        general: draft.general,
        platform: draft.platform,
        ai: {
          ai_features_enabled: draft.ai.ai_features_enabled,
          resume_parsing_enabled: draft.ai.resume_parsing_enabled,
          provider_order: draft.ai.provider_order,
          enabled_providers: draft.ai.enabled_providers,
          timeout_seconds: draft.ai.timeout_seconds,
          rate_limit_per_min: draft.ai.rate_limit_per_min,
        },
        notifications: draft.notifications,
        security: draft.security,
        change_note: changeNote || '',
      });
      setLoaded(saved);
      setDraft(JSON.parse(JSON.stringify(saved)));
      const hist = await adminApi.getSettingsHistory(30);
      setHistory(hist.items || []);
      setConfirmOpen(false);
      showToast('success', 'Settings saved and applied to active platform configuration.');
    } catch (err) {
      showToast('error', err.message || 'Failed to save settings.');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="py-20 flex justify-center">
        <Loader2 className="w-6 h-6 text-orange-600 animate-spin" />
      </div>
    );
  }

  if (error || !draft) {
    return (
      <div className="bg-white border border-red-200 rounded-xl p-8 text-center space-y-2">
        <AlertCircle className="w-6 h-6 text-red-500 mx-auto" />
        <p className="text-sm text-red-700">{error}</p>
        <button type="button" onClick={loadAll} className="px-4 py-2 rounded-lg bg-red-600 text-white text-xs font-semibold cursor-pointer">Retry</button>
      </div>
    );
  }

  return (
    <div className="space-y-6 min-w-0">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900">
            Settings & Configuration
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Last updated: <strong className="text-slate-700">{formatDateTime(loaded?.updated_at)}</strong>
            {loaded?.updated_by ? ` by ${loaded.updated_by}` : ''}
          </p>
        </div>
        <div className="flex items-center gap-2 w-full sm:w-auto shrink-0">
          <button
            type="button"
            onClick={() => setDraft(JSON.parse(JSON.stringify(loaded)))}
            className="flex-1 sm:flex-none inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Cancel Changes
          </button>
          <button
            type="button"
            onClick={() => setConfirmOpen(true)}
            className="flex-1 sm:flex-none inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-orange-600 text-white text-xs font-semibold hover:bg-orange-700 cursor-pointer shadow-xs"
          >
            <Save className="w-3.5 h-3.5" /> Save Changes
          </button>
        </div>
      </div>

      {banner && (
        <div className={`px-4 py-2.5 rounded-xl border text-xs font-medium flex items-center gap-2 ${banner.tone === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-red-50 border-red-200 text-red-700'}`}>
          {banner.tone === 'success' ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertCircle className="w-4 h-4 shrink-0" />}
          {banner.message}
        </div>
      )}

      {/* Tabs */}
      <div className="flex items-center gap-2 overflow-x-auto pb-1">
        {TABS.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold whitespace-nowrap transition cursor-pointer ${
                active
                  ? 'bg-orange-600 text-white shadow-xs'
                  : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* Tab Content Card */}
      <div className="bg-white border border-slate-200 rounded-xl p-5 sm:p-6">
        {tab === 'general' && (
          <div className="space-y-4 max-w-2xl text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Application Name</label>
                <input value={draft.general.app_name} onChange={(e) => setSecField('general', 'app_name', e.target.value)} className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200 focus:bg-white focus:border-orange-500" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Support Email</label>
                <input type="email" value={draft.general.support_email} onChange={(e) => setSecField('general', 'support_email', e.target.value)} className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200 focus:bg-white focus:border-orange-500" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Application Logo URL</label>
                <input value={draft.general.app_logo_url} onChange={(e) => setSecField('general', 'app_logo_url', e.target.value)} placeholder="https://..." className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200 focus:bg-white focus:border-orange-500" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Default Time Zone</label>
                <input value={draft.general.default_timezone} onChange={(e) => setSecField('general', 'default_timezone', e.target.value)} className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200 focus:bg-white focus:border-orange-500" />
              </div>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Application Description</label>
              <textarea rows={2} value={draft.general.app_description} onChange={(e) => setSecField('general', 'app_description', e.target.value)} className="w-full px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 focus:bg-white focus:border-orange-500" />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Contact Information</label>
              <input value={draft.general.contact_info} onChange={(e) => setSecField('general', 'contact_info', e.target.value)} placeholder="Office address or phone" className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200 focus:bg-white focus:border-orange-500" />
            </div>
            <ToggleRow
              label="Maintenance Mode"
              description="Flags maintenance status via /api/platform/status without locking out administrators."
              checked={draft.general.maintenance_mode}
              onChange={(v) => setSecField('general', 'maintenance_mode', v)}
            />
          </div>
        )}

        {tab === 'platform' && (
          <div className="space-y-4 max-w-2xl">
            <ToggleRow
              label="Student Registration"
              description="Actively enforced on POST /api/v1/auth/register — disabling blocks new student sign-ups."
              checked={draft.platform.student_registration_enabled}
              onChange={(v) => setSecField('platform', 'student_registration_enabled', v)}
            />
            <ToggleRow
              label="Placement Portal"
              description="Controls public platform flag for campus placement portal availability."
              checked={draft.platform.placement_portal_enabled}
              onChange={(v) => setSecField('platform', 'placement_portal_enabled', v)}
            />
            <ToggleRow
              label="Resume Upload"
              description="Enable or disable student resume uploads."
              checked={draft.platform.resume_upload_enabled}
              onChange={(v) => setSecField('platform', 'resume_upload_enabled', v)}
            />
            <ToggleRow
              label="Jobs & Internship Module"
              description="Controls platform flag for student job & internship discovery."
              checked={draft.platform.jobs_module_enabled}
              onChange={(v) => setSecField('platform', 'jobs_module_enabled', v)}
            />
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Max Resume Upload Size (MB)</label>
                <input type="number" min={1} max={50} value={draft.platform.max_resume_upload_mb} onChange={(e) => setSecField('platform', 'max_resume_upload_mb', Number(e.target.value))} className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Default Pagination Size</label>
                <input type="number" min={5} max={100} value={draft.platform.default_pagination_size} onChange={(e) => setSecField('platform', 'default_pagination_size', Number(e.target.value))} className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200" />
              </div>
            </div>
          </div>
        )}

        {tab === 'ai' && (
          <div className="space-y-4 max-w-2xl">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div className="rounded-xl bg-slate-50 border border-slate-200/80 p-3.5">
                <div className="text-slate-400">Gateway Status</div>
                <div className="text-sm font-bold capitalize text-slate-900 mt-0.5">{draft.ai.gateway_status}</div>
              </div>
              <div className="rounded-xl bg-slate-50 border border-slate-200/80 p-3.5">
                <div className="text-slate-400">Active Chain</div>
                <div className="text-sm font-bold text-orange-700 mt-0.5">{(draft.ai.provider_order || []).join(' → ')}</div>
              </div>
            </div>
            <ToggleRow label="AI Features Enabled" description="Master switch for AI-powered assistant & generation features." checked={draft.ai.ai_features_enabled} onChange={(v) => setSecField('ai', 'ai_features_enabled', v)} />
            <ToggleRow label="AI Resume Parsing" description="Controls automated Phase 2 AI resume parsing." checked={draft.ai.resume_parsing_enabled} onChange={(v) => setSecField('ai', 'resume_parsing_enabled', v)} />
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs pt-2">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Request Timeout (seconds)</label>
                <input type="number" min={5} max={120} value={draft.ai.timeout_seconds} onChange={(e) => setSecField('ai', 'timeout_seconds', Number(e.target.value))} className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Rate Limit (req / min)</label>
                <input type="number" min={5} max={300} value={draft.ai.rate_limit_per_min} onChange={(e) => setSecField('ai', 'rate_limit_per_min', Number(e.target.value))} className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200" />
              </div>
            </div>
            <p className="text-[11px] text-slate-400">API keys are managed solely via server environment variables and are never exposed in this interface.</p>
          </div>
        )}

        {tab === 'notifications' && (
          <div className="space-y-1 max-w-2xl">
            <ToggleRow label="Account Registration Alerts" description="Show in-app admin alerts for new student sign-ups." checked={draft.notifications.in_app_registration_alerts} onChange={(v) => setSecField('notifications', 'in_app_registration_alerts', v)} />
            <ToggleRow label="Resume Processing Notifications" description="Notify administrators on resume parsing failures." checked={draft.notifications.resume_processing_notifications} onChange={(v) => setSecField('notifications', 'resume_processing_notifications', v)} />
            <ToggleRow label="Placement Notifications" description="In-app alerts for drives, interviews, and announcements." checked={draft.notifications.placement_notifications} onChange={(v) => setSecField('notifications', 'placement_notifications', v)} />
            <ToggleRow label="System Alert Notifications" description="Surface degraded health or security lockout alerts." checked={draft.notifications.system_alert_notifications} onChange={(v) => setSecField('notifications', 'system_alert_notifications', v)} />
            <ToggleRow label="Email Notifications" description="Note: Requires an external SMTP provider configuration on the backend." checked={draft.notifications.email_notifications_enabled} onChange={(v) => setSecField('notifications', 'email_notifications_enabled', v)} />
          </div>
        )}

        {tab === 'storage' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4">
              <div className="text-slate-500">Cloudinary Status</div>
              <div className={`text-base font-bold capitalize mt-1 ${draft.storage.cloudinary_configured ? 'text-emerald-700' : 'text-red-600'}`}>
                {draft.storage.cloudinary_status}
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4">
              <div className="text-slate-500">Resume Records</div>
              <div className="text-base font-bold text-slate-900 mt-1 tabular-nums">{draft.storage.resume_records_count}</div>
            </div>
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4">
              <div className="text-slate-500">Generated Documents</div>
              <div className="text-base font-bold text-slate-900 mt-1 tabular-nums">{draft.storage.generated_documents_count}</div>
            </div>
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4">
              <div className="text-slate-500">Upload Limits</div>
              <div className="text-base font-bold text-slate-900 mt-1">
                {draft.storage.max_upload_mb} MB · {(draft.storage.allowed_formats || []).join(', ').toUpperCase()}
              </div>
            </div>
          </div>
        )}

        {tab === 'security' && (
          <div className="space-y-4 max-w-2xl text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Minimum Password Length</label>
                <input type="number" min={6} max={64} value={draft.security.min_password_length} onChange={(e) => setSecField('security', 'min_password_length', Number(e.target.value))} className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">JWT Token Expiration (minutes)</label>
                <input type="number" min={15} max={10080} value={draft.security.token_expire_minutes} onChange={(e) => setSecField('security', 'token_expire_minutes', Number(e.target.value))} className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Max Failed Login Attempts</label>
                <input type="number" min={3} max={20} value={draft.security.max_failed_login_attempts} onChange={(e) => setSecField('security', 'max_failed_login_attempts', Number(e.target.value))} className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Account Lockout Duration (minutes)</label>
                <input type="number" min={1} max={1440} value={draft.security.lockout_minutes} onChange={(e) => setSecField('security', 'lockout_minutes', Number(e.target.value))} className="w-full h-9 px-3 rounded-lg bg-slate-50 border border-slate-200" />
              </div>
            </div>
            <ToggleRow label="Require Uppercase Letter" description="Enforced live on POST /api/v1/auth/register." checked={draft.security.require_uppercase} onChange={(v) => setSecField('security', 'require_uppercase', v)} />
            <ToggleRow label="Require Numeric Digit" description="Enforced live on POST /api/v1/auth/register." checked={draft.security.require_number} onChange={(v) => setSecField('security', 'require_number', v)} />
            <ToggleRow label="Require Email Verification" description="Policy flag (email sending requires SMTP setup)." checked={draft.security.email_verification_required} onChange={(v) => setSecField('security', 'email_verification_required', v)} />
          </div>
        )}

        {tab === 'history' && (
          <div className="space-y-3">
            {history.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-500">No configuration changes recorded yet.</div>
            ) : (
              history.map((h) => (
                <div key={h.id} className="rounded-xl border border-slate-200 bg-slate-50/50 p-3.5 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <div className="font-semibold text-slate-900">
                      Updated {h.sections_changed.join(', ')}
                    </div>
                    {h.change_note && <div className="text-slate-600 mt-0.5">{h.change_note}</div>}
                    <div className="text-[11px] text-slate-400 mt-0.5">By {h.updated_by}</div>
                  </div>
                  <div className="text-[11px] text-slate-500 whitespace-nowrap">{formatDateTime(h.timestamp)}</div>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      <ConfirmActionModal
        open={confirmOpen}
        title="Apply Configuration Changes"
        description="Saving will persist these settings to MongoDB and immediately apply supported auth, registration, lockout, and AI gateway rules."
        confirmLabel="Save & Apply"
        tone="primary"
        showReason={true}
        reasonPlaceholder="Optional change note for audit history..."
        loading={saving}
        onConfirm={handleSave}
        onCancel={() => !saving && setConfirmOpen(false)}
      />
    </div>
  );
}
