import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Activity,
  AlertCircle,
  Bell,
  Building2,
  Calendar,
  CheckCircle2,
  Database,
  Download,
  Edit3,
  FileSpreadsheet,
  KeyRound,
  Lock,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  Settings,
  Shield,
  ShieldCheck,
  Trash2,
  Upload,
  UserCheck,
  UserPlus,
  Users,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';
import {
  AcademicYearFormModal,
  DepartmentFormModal,
  OfficerAccountModal,
  ResetOfficerPasswordModal,
} from '../../components/placement/SettingsModals';

const MODULE_LABELS = {
  dashboard: 'Dashboard',
  student_management: 'Student Management',
  company_management: 'Company Management',
  job_internship_management: 'Job & Internship Management',
  placement_drives: 'Placement Drives',
  interview_management: 'Interview Management',
  application_tracking: 'Application Tracking',
  placement_analytics: 'Placement Analytics',
  announcements: 'Announcements',
  reports_export: 'Reports & Export',
  settings: 'Settings',
};

const ACTION_LABELS = {
  view: 'View',
  create: 'Create',
  edit: 'Edit',
  delete: 'Delete',
  export: 'Export',
  manage: 'Manage',
};

const SECTIONS = [
  { id: 'general', label: 'General Settings', icon: Settings },
  { id: 'users', label: 'Users & Roles', icon: Users },
  { id: 'permissions', label: 'Permissions Matrix', icon: ShieldCheck },
  { id: 'departments', label: 'Departments', icon: Building2 },
  { id: 'academic', label: 'Academic Years', icon: Calendar },
  { id: 'notifications', label: 'Notifications', icon: Bell },
  { id: 'security', label: 'Security Policy', icon: Lock },
  { id: 'audit', label: 'Audit Logs', icon: Activity },
  { id: 'data', label: 'Data Management', icon: Database },
];

const INPUT_CLS =
  'w-full bg-white border border-slate-300 focus:border-orange-500 focus:ring-2 focus:ring-orange-500/15 rounded-xl px-3.5 py-2 text-sm text-slate-900 placeholder-slate-400 outline-none transition';

function KpiCard({ label, value, icon: Icon, highlight = false }) {
  return (
    <div
      className={`rounded-2xl p-4 border ${
        highlight ? 'bg-gradient-to-br from-orange-50 to-white border-orange-200' : 'bg-white border-slate-200'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium text-slate-600 truncate">{label}</span>
        <div
          className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${
            highlight ? 'bg-orange-600 text-white' : 'bg-orange-50 border border-orange-200 text-orange-600'
          }`}
        >
          <Icon className="w-3.5 h-3.5" />
        </div>
      </div>
      <div className="text-lg font-bold text-slate-900 mt-2 truncate">{value}</div>
    </div>
  );
}

export default function PlacementSettingsPage() {
  const navigate = useNavigate();
  const outletCtx = useOutletContext() || {};
  const refreshPermissions = outletCtx.refreshPermissions;

  const [tab, setTab] = useState('general');
  const [overview, setOverview] = useState(null);
  const [users, setUsers] = useState([]);
  const [roles, setRoles] = useState([]);
  const [permMeta, setPermMeta] = useState({ modules: [], actions: [], roles: [] });
  const [selectedRoleName, setSelectedRoleName] = useState('Placement Officer');
  const [permDraft, setPermDraft] = useState({});
  const [newRoleName, setNewRoleName] = useState('');

  const [departments, setDepartments] = useState([]);
  const [academicYears, setAcademicYears] = useState([]);
  const [loginActivity, setLoginActivity] = useState([]);
  const [auditData, setAuditData] = useState(null);
  const [auditSearch, setAuditSearch] = useState('');
  const [auditModule, setAuditModule] = useState('all');
  const [auditPage, setAuditPage] = useState(1);
  const [dataMgmt, setDataMgmt] = useState(null);

  // Forms synced with overview
  const [genForm, setGenForm] = useState(null);
  const [notifForm, setNotifForm] = useState(null);
  const [secForm, setSecForm] = useState(null);
  const [dmForm, setDmForm] = useState(null);

  // Modals
  const [userModalOpen, setUserModalOpen] = useState(false);
  const [editingUser, setEditingUser] = useState(null);
  const [resetPwUser, setResetPwUser] = useState(null);
  const [deptModalOpen, setDeptModalOpen] = useState(false);
  const [editingDept, setEditingDept] = useState(null);
  const [ayModalOpen, setAyModalOpen] = useState(false);
  const [editingAy, setEditingAy] = useState(null);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 3500);
  };

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [ov, rList, dList] = await Promise.all([
        placementApi.getSettings(),
        placementApi.getSettingsRoles(),
        placementApi.getSettingsDepartments(),
      ]);
      setOverview(ov);
      setGenForm(ov.general);
      setNotifForm(ov.notifications);
      setSecForm(ov.security);
      setDmForm(ov.data_management);
      setRoles(rList || []);
      setDepartments(dList || []);
    } catch (err) {
      setError(err.message || 'Unable to load portal settings');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const loadSectionData = useCallback(async () => {
    try {
      if (tab === 'users') {
        const [u, r] = await Promise.all([placementApi.getSettingsUsers(), placementApi.getSettingsRoles()]);
        setUsers(u || []);
        setRoles(r || []);
      } else if (tab === 'permissions') {
        const p = await placementApi.getPermissionsMatrix();
        setPermMeta(p);
        const match = (p.roles || []).find((r) => r.role_name === selectedRoleName) || p.roles?.[0];
        if (match) {
          setSelectedRoleName(match.role_name);
          setPermDraft(match.permissions || {});
        }
      } else if (tab === 'departments') {
        const [d, u] = await Promise.all([placementApi.getSettingsDepartments(), placementApi.getSettingsUsers()]);
        setDepartments(d || []);
        setUsers(u || []);
      } else if (tab === 'academic') {
        const ay = await placementApi.getAcademicYears();
        setAcademicYears(ay || []);
      } else if (tab === 'security') {
        const acts = await placementApi.getLoginActivity(30);
        setLoginActivity(acts || []);
      } else if (tab === 'audit') {
        const logs = await placementApi.getAuditLogs({ module: auditModule, search: auditSearch, page: auditPage, page_size: 20 });
        setAuditData(logs);
      } else if (tab === 'data') {
        const dm = await placementApi.getDataManagement();
        setDataMgmt(dm);
      }
    } catch (err) {
      showToast(err.message || 'Section load warning');
    }
  }, [tab, selectedRoleName, auditModule, auditSearch, auditPage]);

  useEffect(() => {
    loadSectionData();
  }, [loadSectionData]);

  const isSuperAdmin = overview?.my_role === 'Super Admin';
  const canEdit = isSuperAdmin || Boolean(overview?.my_permissions?.settings?.edit);
  const canManage = isSuperAdmin || Boolean(overview?.my_permissions?.settings?.manage);

  const handleSaveGeneral = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await placementApi.updateSettings({ general: genForm });
      setOverview(res);
      showToast('General college settings saved.');
    } catch (err) {
      showToast(err.message || 'Save failed');
    } finally {
      setSaving(false);
    }
  };

  const handleResetGeneral = async () => {
    if (!window.confirm('Reset General Settings to institution defaults?')) return;
    setSaving(true);
    try {
      const res = await placementApi.resetGeneralSettings();
      setOverview(res);
      setGenForm(res.general);
      showToast('General settings reset to defaults.');
    } catch (err) {
      showToast(err.message || 'Reset failed');
    } finally {
      setSaving(false);
    }
  };

  const handleLogoUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await placementApi.uploadCollegeLogo(file);
      setOverview(res);
      setGenForm(res.general);
      showToast('College logo updated.');
    } catch (err) {
      showToast(err.message || 'Logo upload failed');
    }
    e.target.value = '';
  };

  const handleSaveNotifications = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await placementApi.updateNotificationSettings(notifForm);
      setOverview(res);
      showToast('Notification preferences saved.');
    } catch (err) {
      showToast(err.message || 'Save failed');
    } finally {
      setSaving(false);
    }
  };

  const handleSaveSecurity = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await placementApi.updateSecuritySettings(secForm);
      setOverview(res);
      showToast('Security policy saved.');
    } catch (err) {
      showToast(err.message || 'Save failed (Super Admin / Manage permission required)');
    } finally {
      setSaving(false);
    }
  };

  const handleTogglePermCell = (mod, act) => {
    if (!isSuperAdmin || selectedRoleName === 'Super Admin') return;
    setPermDraft((prev) => ({
      ...prev,
      [mod]: {
        ...(prev[mod] || {}),
        [act]: !(prev[mod]?.[act]),
      },
    }));
  };

  const handleSavePermissions = async () => {
    setSaving(true);
    try {
      await placementApi.updateRolePermissions(selectedRoleName, permDraft);
      showToast(`Permissions updated for "${selectedRoleName}".`);
      loadSectionData();
      refreshPermissions?.();
    } catch (err) {
      showToast(err.message || 'Permission update failed');
    } finally {
      setSaving(false);
    }
  };

  const handleCreateCustomRole = async () => {
    if (!newRoleName.trim()) return;
    try {
      const created = await placementApi.createSettingsRole({
        role_name: newRoleName.trim(),
        description: 'Custom role',
        permissions: {},
      });
      setNewRoleName('');
      setSelectedRoleName(created.role_name);
      showToast(`Created role "${created.role_name}".`);
      loadSectionData();
    } catch (err) {
      showToast(err.message || 'Failed to create role');
    }
  };

  const summary = overview?.summary || {};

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
            <Shield className="w-3 h-3" /> Administration & RBAC ({overview?.my_role || 'Officer'})
          </span>
          <h1 className="text-2xl font-bold text-slate-900 mt-1.5">Settings & Permissions</h1>
          <p className="text-sm text-slate-600">
            Configure institution settings, officer accounts, dynamic RBAC matrices, departments, academic years, security, and audit logs.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            loadOverview();
            loadSectionData();
          }}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer self-start lg:self-auto"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-center justify-between">
          <span className="flex items-center gap-2"><AlertCircle className="w-4 h-4" /> {error}</span>
          <button type="button" onClick={loadOverview} className="px-3 py-1 rounded-lg bg-white border border-red-200 font-semibold cursor-pointer">Retry</button>
        </div>
      )}

      {/* 6 Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-3">
        <KpiCard label="Total Admin Users" value={summary.total_admin_users ?? 0} icon={Users} />
        <KpiCard label="Active Officers" value={summary.active_placement_officers ?? 0} icon={UserCheck} highlight />
        <KpiCard label="Dept Coordinators" value={summary.department_coordinators ?? 0} icon={Shield} />
        <KpiCard label="Active Departments" value={summary.active_departments ?? 0} icon={Building2} />
        <KpiCard label="Current Academic Year" value={summary.current_academic_year || '—'} icon={Calendar} highlight />
        <KpiCard label="Security Status" value={summary.security_status || 'Protected'} icon={Lock} />
      </div>

      {/* Sidebar + Main Settings Pane */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-3 bg-white border border-slate-200 rounded-2xl p-2.5 h-fit space-y-1">
          {SECTIONS.map((s) => {
            const Icon = s.icon;
            const active = tab === s.id;
            return (
              <button
                key={s.id}
                type="button"
                onClick={() => setTab(s.id)}
                className={`w-full flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition cursor-pointer ${
                  active ? 'bg-orange-600 text-white shadow-xs' : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{s.label}</span>
              </button>
            );
          })}
        </div>

        <div className="lg:col-span-9 space-y-5">
          {/* 1. GENERAL SETTINGS */}
          {tab === 'general' && genForm && (
            <motion.form initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} onSubmit={handleSaveGeneral} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div>
                  <h2 className="text-base font-bold text-slate-900">General Institution Settings</h2>
                  <p className="text-xs text-slate-500">Official college details displayed on placement drives, reports, and portal headers.</p>
                </div>
                {canEdit && (
                  <button type="button" onClick={handleResetGeneral} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer">
                    <RotateCcw className="w-3.5 h-3.5" /> Reset to Defaults
                  </button>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-4 p-3.5 rounded-xl bg-slate-50 border border-slate-200">
                {genForm.college_logo ? (
                  <img src={genForm.college_logo} alt="College Logo" className="w-14 h-14 rounded-xl object-cover border border-slate-300 bg-white" />
                ) : (
                  <div className="w-14 h-14 rounded-xl bg-orange-50 border border-orange-200 flex items-center justify-center text-orange-600 font-bold text-lg">
                    {(genForm.college_name || 'C').charAt(0).toUpperCase()}
                  </div>
                )}
                <div className="space-y-1">
                  <div className="text-xs font-bold text-slate-800">Institution Logo</div>
                  <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-300 text-xs font-semibold cursor-pointer hover:bg-slate-100">
                    <Upload className="w-3.5 h-3.5" /> Upload Logo
                    <input type="file" accept=".png,.jpg,.jpeg" onChange={handleLogoUpload} className="hidden" />
                  </label>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="sm:col-span-2">
                  <label className="font-semibold text-slate-700 block mb-1">College Name *</label>
                  <input required value={genForm.college_name} onChange={(e) => setGenForm({ ...genForm, college_name: e.target.value })} className={INPUT_CLS} />
                </div>
                <div>
                  <label className="font-semibold text-slate-700 block mb-1">Current Academic Year *</label>
                  <input required value={genForm.current_academic_year} onChange={(e) => setGenForm({ ...genForm, current_academic_year: e.target.value })} placeholder="2026-27" className={INPUT_CLS} />
                </div>
                <div>
                  <label className="font-semibold text-slate-700 block mb-1">Primary Graduation Batch</label>
                  <input value={genForm.graduation_batch} onChange={(e) => setGenForm({ ...genForm, graduation_batch: e.target.value })} placeholder="2027" className={INPUT_CLS} />
                </div>
                <div>
                  <label className="font-semibold text-slate-700 block mb-1">Placement Contact Email</label>
                  <input type="email" value={genForm.contact_email} onChange={(e) => setGenForm({ ...genForm, contact_email: e.target.value })} className={INPUT_CLS} />
                </div>
                <div>
                  <label className="font-semibold text-slate-700 block mb-1">Contact Number</label>
                  <input value={genForm.contact_number} onChange={(e) => setGenForm({ ...genForm, contact_number: e.target.value })} className={INPUT_CLS} />
                </div>
                <div className="sm:col-span-2">
                  <label className="font-semibold text-slate-700 block mb-1">Institution Website</label>
                  <input value={genForm.institution_website} onChange={(e) => setGenForm({ ...genForm, institution_website: e.target.value })} placeholder="https://college.edu" className={INPUT_CLS} />
                </div>
                <div className="sm:col-span-2">
                  <label className="font-semibold text-slate-700 block mb-1">College Address</label>
                  <input value={genForm.college_address} onChange={(e) => setGenForm({ ...genForm, college_address: e.target.value })} className={INPUT_CLS} />
                </div>
                <div className="sm:col-span-2">
                  <label className="font-semibold text-slate-700 block mb-1">Placement Department Information</label>
                  <textarea rows={3} value={genForm.placement_department_info} onChange={(e) => setGenForm({ ...genForm, placement_department_info: e.target.value })} className={INPUT_CLS} />
                </div>
              </div>

              {canEdit && (
                <div className="flex justify-end pt-2">
                  <button type="submit" disabled={saving} className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer">
                    <Save className="w-3.5 h-3.5" /> {saving ? 'Saving...' : 'Save General Settings'}
                  </button>
                </div>
              )}
            </motion.form>
          )}

          {/* 2. USER & ROLE MANAGEMENT */}
          {tab === 'users' && (
            <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-slate-900">Placement Officer Accounts</h2>
                  <p className="text-xs text-slate-500">Manage Super Admins, Placement Heads, Officers, Department Coordinators, and Viewers.</p>
                </div>
                {canManage && (
                  <button
                    type="button"
                    onClick={() => {
                      setEditingUser(null);
                      setUserModalOpen(true);
                    }}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer"
                  >
                    <UserPlus className="w-3.5 h-3.5" /> Create Officer Account
                  </button>
                )}
              </div>

              <div className="overflow-x-auto border border-slate-200 rounded-xl">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                    <tr>
                      <th className="px-4 py-3">Officer</th>
                      <th className="px-4 py-3">Role</th>
                      <th className="px-4 py-3">Departments</th>
                      <th className="px-4 py-3">Status & Activity</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {users.map((u) => (
                      <tr key={u.id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3">
                          <div className="font-bold text-slate-900">{u.full_name}</div>
                          <div className="text-slate-500">{u.email}{u.username ? ` • @${u.username}` : ''}</div>
                        </td>
                        <td className="px-4 py-3">
                          <span className="px-2.5 py-0.5 rounded-full bg-orange-50 text-orange-700 border border-orange-200 font-semibold text-[11px]">
                            {u.admin_role}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-slate-600">
                          {u.assigned_departments?.length > 0 ? u.assigned_departments.join(', ') : 'All'}
                        </td>
                        <td className="px-4 py-3">
                          <div className={u.is_active ? 'text-emerald-700 font-semibold' : 'text-red-600 font-semibold'}>
                            {u.is_active ? 'Active' : 'Deactivated'}
                          </div>
                          <div className="text-[11px] text-slate-400">
                            {u.recent_actions_count} audit action(s)
                          </div>
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap space-x-2">
                          {canManage && (
                            <>
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingUser(u);
                                  setUserModalOpen(true);
                                }}
                                className="text-slate-700 font-semibold hover:underline cursor-pointer"
                              >
                                Edit
                              </button>
                              <button
                                type="button"
                                onClick={() => setResetPwUser(u)}
                                className="text-amber-700 font-semibold hover:underline cursor-pointer"
                              >
                                Reset Password
                              </button>
                              <button
                                type="button"
                                onClick={async () => {
                                  try {
                                    await placementApi.toggleSettingsUserActive(u.id, !u.is_active);
                                    showToast(`Account ${!u.is_active ? 'activated' : 'deactivated'}.`);
                                    loadSectionData();
                                    loadOverview();
                                  } catch (err) {
                                    showToast(err.message || 'Toggle failed');
                                  }
                                }}
                                className="text-orange-600 font-semibold hover:underline cursor-pointer"
                              >
                                {u.is_active ? 'Deactivate' : 'Activate'}
                              </button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </motion.div>
          )}

          {/* 3. PERMISSIONS MATRIX */}
          {tab === 'permissions' && (
            <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-slate-900">Dynamic Role-Based Access Control (RBAC)</h2>
                  <p className="text-xs text-slate-500">
                    Customize module permissions per role. Enforced on both React navigation and FastAPI endpoints.
                  </p>
                </div>
                {isSuperAdmin && (
                  <div className="flex items-center gap-1.5">
                    <input
                      value={newRoleName}
                      onChange={(e) => setNewRoleName(e.target.value)}
                      placeholder="New custom role..."
                      className="px-3 py-1.5 text-xs border border-slate-300 rounded-xl outline-none"
                    />
                    <button type="button" onClick={handleCreateCustomRole} className="px-3 py-1.5 rounded-xl border border-slate-300 bg-slate-50 text-xs font-semibold cursor-pointer">
                      Add Role
                    </button>
                  </div>
                )}
              </div>

              <div className="flex flex-wrap gap-1.5">
                {(permMeta.roles || []).map((r) => (
                  <button
                    key={r.role_key}
                    type="button"
                    onClick={() => {
                      setSelectedRoleName(r.role_name);
                      setPermDraft(r.permissions || {});
                    }}
                    className={`px-3 py-1.5 rounded-xl text-xs font-semibold border cursor-pointer ${
                      selectedRoleName === r.role_name
                        ? 'bg-orange-600 text-white border-orange-600'
                        : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    {r.role_name} ({r.users_count})
                  </button>
                ))}
              </div>

              {selectedRoleName === 'Super Admin' && (
                <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-800">
                  <strong>Protected Role:</strong> Super Admin retains full permissions to prevent accidental administrative lockout.
                </div>
              )}

              <div className="overflow-x-auto border border-slate-200 rounded-xl">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                    <tr>
                      <th className="px-4 py-3">Module</th>
                      {(permMeta.actions || []).map((act) => (
                        <th key={act} className="px-3 py-3 text-center">{ACTION_LABELS[act] || act}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(permMeta.modules || []).map((mod) => (
                      <tr key={mod} className="hover:bg-slate-50/60">
                        <td className="px-4 py-2.5 font-semibold text-slate-900">{MODULE_LABELS[mod] || mod}</td>
                        {(permMeta.actions || []).map((act) => (
                          <td key={act} className="px-3 py-2.5 text-center">
                            <input
                              type="checkbox"
                              disabled={!isSuperAdmin || selectedRoleName === 'Super Admin'}
                              checked={Boolean(permDraft?.[mod]?.[act])}
                              onChange={() => handleTogglePermCell(mod, act)}
                              className="w-4 h-4 accent-orange-600 cursor-pointer disabled:opacity-60"
                            />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {isSuperAdmin && selectedRoleName !== 'Super Admin' && (
                <div className="flex justify-end">
                  <button type="button" disabled={saving} onClick={handleSavePermissions} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer">
                    <Save className="w-3.5 h-3.5" /> {saving ? 'Saving...' : `Save Permissions for ${selectedRoleName}`}
                  </button>
                </div>
              )}
            </motion.div>
          )}

          {/* 4. DEPARTMENTS */}
          {tab === 'departments' && (
            <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-slate-900">Department Management</h2>
                  <p className="text-xs text-slate-500">Create departments, assign coordinators, manage access scopes, and inspect student counts.</p>
                </div>
                {canManage && (
                  <button
                    type="button"
                    onClick={() => {
                      setEditingDept(null);
                      setDeptModalOpen(true);
                    }}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Department
                  </button>
                )}
              </div>

              <div className="overflow-x-auto border border-slate-200 rounded-xl">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                    <tr>
                      <th className="px-4 py-3">Department</th>
                      <th className="px-4 py-3">Coordinator</th>
                      <th className="px-4 py-3">Students (Elig. / Placed)</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {departments.map((d) => (
                      <tr key={d.id}>
                        <td className="px-4 py-3">
                          <div className="font-bold text-slate-900">{d.name} ({d.code})</div>
                          <div className="text-[11px] text-slate-500">{d.access_scope === 'full' ? 'Full Access' : 'Department Scoped'}</div>
                        </td>
                        <td className="px-4 py-3">{d.coordinator_name || 'Unassigned'}</td>
                        <td className="px-4 py-3">
                          <strong>{d.students_count}</strong> ({d.eligible_students_count} eligible • {d.placed_students_count} placed)
                        </td>
                        <td className="px-4 py-3">
                          <span className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${d.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
                            {d.is_active ? 'Active' : 'Inactive'}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap space-x-2">
                          {canManage && (
                            <>
                              <button type="button" onClick={() => { setEditingDept(d); setDeptModalOpen(true); }} className="text-slate-700 font-semibold hover:underline cursor-pointer">Edit</button>
                              <button
                                type="button"
                                onClick={async () => {
                                  await placementApi.toggleSettingsDepartmentActive(d.id, !d.is_active);
                                  showToast('Department status updated.');
                                  loadSectionData();
                                  loadOverview();
                                }}
                                className="text-orange-600 font-semibold hover:underline cursor-pointer"
                              >
                                {d.is_active ? 'Deactivate' : 'Activate'}
                              </button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </motion.div>
          )}

          {/* 5. ACADEMIC YEARS & ELIGIBILITY */}
          {tab === 'academic' && (
            <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-slate-900">Academic Year, Batch & Eligibility Rules</h2>
                  <p className="text-xs text-slate-500">Manage admission cohorts, graduation batches, and college/department CGPA eligibility rules.</p>
                </div>
                {canManage && (
                  <button type="button" onClick={() => { setEditingAy(null); setAyModalOpen(true); }} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer">
                    <Plus className="w-3.5 h-3.5" /> Add Academic Year
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {academicYears.map((ay) => (
                  <div key={ay.id} className={`p-4 rounded-2xl border space-y-2 ${ay.is_current ? 'bg-orange-50/50 border-orange-300' : 'bg-white border-slate-200'}`}>
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-bold text-slate-900">{ay.year_label}</span>
                      {ay.is_current && (
                        <span className="text-[10px] px-2.5 py-0.5 rounded-full bg-orange-600 text-white font-bold">Active Current Year</span>
                      )}
                    </div>
                    <div className="text-xs text-slate-600 space-y-0.5">
                      <div>Admission Year: <strong>{ay.admission_year || '—'}</strong> • Batches: <strong>{ay.graduation_batches?.join(', ') || '—'}</strong></div>
                      <div>Min CGPA: <strong>{ay.min_eligible_cgpa}</strong> • Max Backlogs: <strong>{ay.max_backlogs ?? 'Any'}</strong></div>
                      <div>Enrolled Students: <strong>{ay.students_count}</strong></div>
                    </div>
                    {canManage && (
                      <div className="flex gap-2 pt-2 border-t border-slate-100 text-xs">
                        <button type="button" onClick={() => { setEditingAy(ay); setAyModalOpen(true); }} className="text-orange-600 font-semibold hover:underline cursor-pointer">Edit Rules</button>
                        {!ay.is_current && (
                          <button
                            type="button"
                            onClick={async () => {
                              if (!window.confirm(`Delete academic year ${ay.year_label}?`)) return;
                              await placementApi.deleteAcademicYear(ay.id);
                              showToast('Academic year deleted.');
                              loadSectionData();
                            }}
                            className="text-red-600 font-semibold hover:underline cursor-pointer"
                          >
                            Delete
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </motion.div>
          )}

          {/* 6. NOTIFICATION SETTINGS */}
          {tab === 'notifications' && notifForm && (
            <motion.form initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} onSubmit={handleSaveNotifications} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
              <div>
                <h2 className="text-base font-bold text-slate-900">Notification Channel Preferences</h2>
                <p className="text-xs text-slate-500">Control in-app and email alerts across drives, interviews, announcements, and applications.</p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                {[
                  ['in_app_notifications', 'In-App Student Notifications'],
                  ['email_notifications', 'Email Notifications (SMTP)'],
                  ['placement_drive_notifications', 'Placement Drive Publish Alerts'],
                  ['interview_reminders', 'Interview Schedule Reminders'],
                  ['announcement_notifications', 'Campus Announcement Alerts'],
                  ['application_status_notifications', 'Application Status Updates'],
                ].map(([key, label]) => (
                  <label key={key} className="flex items-center justify-between p-3.5 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
                    <span className="font-semibold text-slate-800">{label}</span>
                    <input
                      type="checkbox"
                      checked={Boolean(notifForm[key])}
                      onChange={(e) => setNotifForm({ ...notifForm, [key]: e.target.checked })}
                      className="w-4 h-4 accent-orange-600"
                    />
                  </label>
                ))}
              </div>
              {canEdit && (
                <div className="flex justify-end">
                  <button type="submit" disabled={saving} className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer">
                    <Save className="w-3.5 h-3.5" /> {saving ? 'Saving...' : 'Save Notification Settings'}
                  </button>
                </div>
              )}
            </motion.form>
          )}

          {/* 7. SECURITY SETTINGS */}
          {tab === 'security' && secForm && (
            <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
              <form onSubmit={handleSaveSecurity} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
                <div>
                  <h2 className="text-base font-bold text-slate-900">Password Policy & Session Security</h2>
                  <p className="text-xs text-slate-500">Enforced when creating officer accounts and resetting passwords.</p>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                  <div>
                    <label className="font-semibold text-slate-700 block mb-1">Min Password Length</label>
                    <input type="number" min="6" max="64" value={secForm.min_password_length} onChange={(e) => setSecForm({ ...secForm, min_password_length: Number(e.target.value) })} className={INPUT_CLS} />
                  </div>
                  <div>
                    <label className="font-semibold text-slate-700 block mb-1">Session Timeout (minutes)</label>
                    <input type="number" min="15" value={secForm.session_timeout_minutes} onChange={(e) => setSecForm({ ...secForm, session_timeout_minutes: Number(e.target.value) })} className={INPUT_CLS} />
                  </div>
                  <div>
                    <label className="font-semibold text-slate-700 block mb-1">Max Failed Attempts</label>
                    <input type="number" min="3" value={secForm.max_failed_login_attempts} onChange={(e) => setSecForm({ ...secForm, max_failed_login_attempts: Number(e.target.value) })} className={INPUT_CLS} />
                  </div>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                  {[
                    ['require_uppercase', 'Require Uppercase Letter'],
                    ['require_number', 'Require Numeric Digit'],
                    ['require_special_char', 'Require Special Character'],
                    ['optional_two_factor_auth', 'Enable Optional Two-Factor Auth (2FA)'],
                    ['track_login_activity', 'Track Login & Failed Attempts'],
                  ].map(([k, lbl]) => (
                    <label key={k} className="inline-flex items-center gap-2 p-2.5 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
                      <input type="checkbox" checked={Boolean(secForm[k])} onChange={(e) => setSecForm({ ...secForm, [k]: e.target.checked })} className="accent-orange-600" />
                      <span className="font-medium text-slate-800">{lbl}</span>
                    </label>
                  ))}
                </div>
                {canManage && (
                  <div className="flex justify-end">
                    <button type="submit" disabled={saving} className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer">
                      <Save className="w-3.5 h-3.5" /> {saving ? 'Saving...' : 'Save Security Policy'}
                    </button>
                  </div>
                )}
              </form>

              <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-3">
                <h3 className="text-sm font-bold text-slate-900">Recent Login & Failed Login Activity</h3>
                <div className="overflow-x-auto border border-slate-200 rounded-xl">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                      <tr>
                        <th className="px-4 py-2.5">Identifier / User</th>
                        <th className="px-4 py-2.5">Outcome</th>
                        <th className="px-4 py-2.5">Details</th>
                        <th className="px-4 py-2.5">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {loginActivity.length === 0 ? (
                        <tr><td colSpan={4} className="px-4 py-6 text-center text-slate-500">No login activity recorded yet.</td></tr>
                      ) : (
                        loginActivity.map((la) => (
                          <tr key={la.id}>
                            <td className="px-4 py-2.5 font-semibold text-slate-900">{la.user_name || la.identifier}</td>
                            <td className="px-4 py-2.5">
                              <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${la.status === 'success' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
                                {la.status.toUpperCase()}
                              </span>
                            </td>
                            <td className="px-4 py-2.5 text-slate-600">{la.reason} {la.ip_address ? `(${la.ip_address})` : ''}</td>
                            <td className="px-4 py-2.5 text-slate-500">{la.timestamp?.slice(0, 19).replace('T', ' ')}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </motion.div>
          )}

          {/* 8. AUDIT LOGS */}
          {tab === 'audit' && (
            <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-slate-900">Immutable Audit Logs</h2>
                  <p className="text-xs text-slate-500">Append-only record of administrative actions, RBAC updates, logins, and data exports.</p>
                </div>
                <button type="button" onClick={() => placementApi.exportAuditLogsCsv({ module: auditModule, search: auditSearch })} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-xs font-semibold cursor-pointer">
                  <Download className="w-3.5 h-3.5" /> Export CSV
                </button>
              </div>

              <div className="flex flex-wrap gap-2">
                <div className="relative flex-1 min-w-[200px]">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input value={auditSearch} onChange={(e) => { setAuditSearch(e.target.value); setAuditPage(1); }} placeholder="Search user, action, description..." className="w-full pl-8 pr-3 py-2 text-xs border border-slate-300 rounded-xl outline-none" />
                </div>
                <select value={auditModule} onChange={(e) => { setAuditModule(e.target.value); setAuditPage(1); }} className="px-3 py-2 text-xs border border-slate-300 rounded-xl bg-white">
                  <option value="all">All Modules</option>
                  {(auditData?.modules || []).map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </div>

              <div className="overflow-x-auto border border-slate-200 rounded-xl">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                    <tr>
                      <th className="px-4 py-2.5">User</th>
                      <th className="px-4 py-2.5">Action</th>
                      <th className="px-4 py-2.5">Module</th>
                      <th className="px-4 py-2.5">Description</th>
                      <th className="px-4 py-2.5">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(auditData?.items || []).length === 0 ? (
                      <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-500">No audit events recorded yet.</td></tr>
                    ) : (
                      auditData.items.map((log) => (
                        <tr key={log.id}>
                          <td className="px-4 py-2.5">
                            <div className="font-bold text-slate-900">{log.user_name}</div>
                            <div className="text-[10px] text-slate-500">{log.user_role}</div>
                          </td>
                          <td className="px-4 py-2.5 font-semibold text-orange-700">{log.action}</td>
                          <td className="px-4 py-2.5">{log.module}</td>
                          <td className="px-4 py-2.5 text-slate-600">{log.description}</td>
                          <td className="px-4 py-2.5 text-slate-500 whitespace-nowrap">{log.timestamp?.slice(0, 19).replace('T', ' ')}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </motion.div>
          )}

          {/* 9. DATA MANAGEMENT */}
          {tab === 'data' && dmForm && (
            <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-5">
              <div>
                <h2 className="text-base font-bold text-slate-900">Data Management, Exports & Backup Status</h2>
                <p className="text-xs text-slate-500">Non-destructive institution exports, MongoDB backup visibility, and retention settings.</p>
              </div>

              {dataMgmt && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200">
                    <div className="text-emerald-800 font-medium">Database Status</div>
                    <div className="font-bold text-emerald-900 mt-1 uppercase">{dataMgmt.database_status}</div>
                  </div>
                  <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 sm:col-span-3">
                    <div className="text-slate-500 font-medium">Backup & Snapshot Policy</div>
                    <div className="font-bold text-slate-900 mt-1">{dataMgmt.backup_status}</div>
                  </div>
                </div>
              )}

              <div className="flex flex-wrap gap-2.5">
                <button type="button" onClick={() => placementApi.exportSettingsStudents('csv')} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer">
                  <Download className="w-3.5 h-3.5" /> Export Student Data (CSV)
                </button>
                <button type="button" onClick={() => placementApi.exportSettingsStudents('xlsx')} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold cursor-pointer">
                  <FileSpreadsheet className="w-3.5 h-3.5" /> Export Student Data (Excel)
                </button>
                <button type="button" onClick={() => navigate('/placement/reports')} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold cursor-pointer">
                  Open Placement Reports Center
                </button>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs pt-2 border-t border-slate-100">
                <div>
                  <label className="font-semibold text-slate-700 block mb-1">Audit Retention (days)</label>
                  <input type="number" min="30" value={dmForm.audit_retention_days} onChange={(e) => setDmForm({ ...dmForm, audit_retention_days: Number(e.target.value) })} className={INPUT_CLS} />
                </div>
                <div>
                  <label className="font-semibold text-slate-700 block mb-1">Student Archive Retention (years)</label>
                  <input type="number" min="1" value={dmForm.student_archive_retention_years} onChange={(e) => setDmForm({ ...dmForm, student_archive_retention_years: Number(e.target.value) })} className={INPUT_CLS} />
                </div>
              </div>
              {canManage && (
                <div className="flex justify-end">
                  <button
                    type="button"
                    disabled={saving}
                    onClick={async () => {
                      setSaving(true);
                      try {
                        const res = await placementApi.updateDataManagement(dmForm);
                        setOverview(res);
                        showToast('Retention settings saved.');
                      } finally {
                        setSaving(false);
                      }
                    }}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-900 hover:bg-orange-600 text-white text-xs font-semibold cursor-pointer"
                  >
                    <Save className="w-3.5 h-3.5" /> Save Retention Policy
                  </button>
                </div>
              )}
            </motion.div>
          )}
        </div>
      </div>

      {/* Modals */}
      <OfficerAccountModal
        open={userModalOpen}
        onClose={() => setUserModalOpen(false)}
        user={editingUser}
        roles={roles}
        departments={departments}
        onSaved={() => {
          showToast(editingUser ? 'Officer updated.' : 'Officer account created.');
          loadSectionData();
          loadOverview();
        }}
      />

      <ResetOfficerPasswordModal
        open={Boolean(resetPwUser)}
        onClose={() => setResetPwUser(null)}
        user={resetPwUser}
        onSaved={() => showToast('Password reset successfully.')}
      />

      <DepartmentFormModal
        open={deptModalOpen}
        onClose={() => setDeptModalOpen(false)}
        dept={editingDept}
        users={users}
        onSaved={() => {
          showToast(editingDept ? 'Department updated.' : 'Department created.');
          loadSectionData();
          loadOverview();
        }}
      />

      <AcademicYearFormModal
        open={ayModalOpen}
        onClose={() => setAyModalOpen(false)}
        yearObj={editingAy}
        departments={departments}
        onSaved={() => {
          showToast('Academic year saved.');
          loadSectionData();
          loadOverview();
        }}
      />
    </div>
  );
}
