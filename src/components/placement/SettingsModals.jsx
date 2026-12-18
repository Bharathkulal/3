import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertCircle,
  Building2,
  Calendar,
  KeyRound,
  Loader2,
  Plus,
  Shield,
  Trash2,
  UserPlus,
  X,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';

const INPUT_CLS =
  'w-full bg-white border border-slate-300 focus:border-orange-500 focus:ring-2 focus:ring-orange-500/15 rounded-xl px-3.5 py-2 text-sm text-slate-900 placeholder-slate-400 outline-none transition';

function LightModal({ open, onClose, title, subtitle, maxWidth = 'max-w-2xl', children }) {
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 overflow-y-auto" role="dialog" aria-modal="true">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-slate-900/55 backdrop-blur-xs"
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.98, y: 10 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.98, y: 10 }}
            className={`relative z-10 w-full ${maxWidth} bg-white border border-slate-200 rounded-2xl shadow-2xl overflow-hidden my-auto`}
          >
            <div className="flex items-start justify-between gap-4 px-5 py-4 border-b border-slate-200 bg-slate-50/70">
              <div>
                <h2 className="text-base font-bold text-slate-900">{title}</h2>
                {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
              </div>
              <button type="button" onClick={onClose} className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 cursor-pointer">
                <X className="w-4 h-4" />
              </button>
            </div>
            {children}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

export function OfficerAccountModal({ open, onClose, user = null, roles = [], departments = [], onSaved }) {
  const isEdit = Boolean(user);
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    username: '',
    password: '',
    admin_role: 'Placement Officer',
    designation: '',
    phone: '',
    assigned_departments: [],
    is_active: true,
    two_factor_enabled: false,
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (!open) return;
    setErr('');
    if (user) {
      setForm({
        full_name: user.full_name || '',
        email: user.email || '',
        username: user.username || '',
        password: '',
        admin_role: user.admin_role || 'Placement Officer',
        designation: user.designation || '',
        phone: user.phone || '',
        assigned_departments: user.assigned_departments || [],
        is_active: user.is_active !== false,
        two_factor_enabled: Boolean(user.two_factor_enabled),
      });
    } else {
      setForm({
        full_name: '',
        email: '',
        username: '',
        password: '',
        admin_role: 'Placement Officer',
        designation: '',
        phone: '',
        assigned_departments: [],
        is_active: true,
        two_factor_enabled: false,
      });
    }
  }, [open, user]);

  const toggleDept = (dname) => {
    setForm((prev) => ({
      ...prev,
      assigned_departments: prev.assigned_departments.includes(dname)
        ? prev.assigned_departments.filter((x) => x !== dname)
        : [...prev.assigned_departments, dname],
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErr('');
    setBusy(true);
    try {
      if (isEdit) {
        const { password, username, ...upd } = form;
        await placementApi.updateSettingsUser(user.id, upd);
      } else {
        await placementApi.createSettingsUser({
          ...form,
          username: form.username.trim() || undefined,
        });
      }
      onSaved?.();
      onClose();
    } catch (ex) {
      setErr(ex.message || 'Unable to save officer account.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <LightModal
      open={open}
      onClose={onClose}
      title={isEdit ? 'Edit Officer Account' : 'Create Placement Officer Account'}
      subtitle="Assign administrative role, department scope, and account security options."
    >
      <form onSubmit={handleSubmit} className="p-5 space-y-4 max-h-[75vh] overflow-y-auto">
        {err && (
          <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" /> {err}
          </div>
        )}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Full Name *</label>
            <input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className={INPUT_CLS} />
          </div>
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Email *</label>
            <input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className={INPUT_CLS} />
          </div>
          {!isEdit && (
            <>
              <div>
                <label className="font-semibold text-slate-700 block mb-1">Username (optional)</label>
                <input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} className={INPUT_CLS} />
              </div>
              <div>
                <label className="font-semibold text-slate-700 block mb-1">Password *</label>
                <input required type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className={INPUT_CLS} />
              </div>
            </>
          )}
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Assigned Role *</label>
            <select value={form.admin_role} onChange={(e) => setForm({ ...form, admin_role: e.target.value })} className={INPUT_CLS}>
              {roles.map((r) => (
                <option key={r.role_key} value={r.role_name}>{r.role_name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Designation</label>
            <input value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })} placeholder="e.g. Placement Coordinator" className={INPUT_CLS} />
          </div>
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Phone Number</label>
            <input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} className={INPUT_CLS} />
          </div>
        </div>

        {departments.length > 0 && (
          <div>
            <label className="text-xs font-semibold text-slate-700 block mb-1.5">Assigned Departments (optional)</label>
            <div className="flex flex-wrap gap-1.5">
              {departments.map((d) => {
                const active = form.assigned_departments.includes(d.name);
                return (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() => toggleDept(d.name)}
                    className={`px-3 py-1 rounded-full text-xs font-semibold border cursor-pointer ${
                      active ? 'bg-orange-600 text-white border-orange-600' : 'bg-white text-slate-700 border-slate-300'
                    }`}
                  >
                    {d.name}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <div className="flex flex-wrap gap-4 text-xs text-slate-700">
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} className="accent-orange-600" />
            Account Active
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={form.two_factor_enabled} onChange={(e) => setForm({ ...form, two_factor_enabled: e.target.checked })} className="accent-orange-600" />
            Require Optional 2FA
          </label>
        </div>

        <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
          <button type="button" onClick={onClose} className="px-3.5 py-2 rounded-xl border border-slate-300 text-xs font-semibold cursor-pointer">Cancel</button>
          <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer">
            {busy ? 'Saving...' : isEdit ? 'Save Account' : 'Create Account'}
          </button>
        </div>
      </form>
    </LightModal>
  );
}

export function ResetOfficerPasswordModal({ open, onClose, user, onSaved }) {
  const [pw, setPw] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (open) {
      setPw('');
      setErr('');
    }
  }, [open]);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr('');
    try {
      await placementApi.resetSettingsUserPassword(user.id, pw);
      onSaved?.();
      onClose();
    } catch (ex) {
      setErr(ex.message || 'Password reset failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <LightModal open={open} onClose={onClose} title="Reset Officer Password" subtitle={user?.full_name} maxWidth="max-w-md">
      <form onSubmit={submit} className="p-5 space-y-3">
        {err && <p className="text-xs text-red-600">{err}</p>}
        <div>
          <label className="text-xs font-semibold text-slate-700 block mb-1">New Password (validated against Security Policy)</label>
          <input required type="password" value={pw} onChange={(e) => setPw(e.target.value)} className={INPUT_CLS} />
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="px-3.5 py-2 rounded-xl border border-slate-300 text-xs font-semibold cursor-pointer">Cancel</button>
          <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-orange-600 text-white text-xs font-semibold cursor-pointer">
            {busy ? 'Updating...' : 'Reset Password'}
          </button>
        </div>
      </form>
    </LightModal>
  );
}

export function DepartmentFormModal({ open, onClose, dept = null, users = [], onSaved }) {
  const isEdit = Boolean(dept);
  const [form, setForm] = useState({
    name: '',
    code: '',
    description: '',
    coordinator_user_id: '',
    coordinator_name: '',
    access_scope: 'department_only',
    is_active: true,
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (!open) return;
    setErr('');
    if (dept) {
      setForm({
        name: dept.name || '',
        code: dept.code || '',
        description: dept.description || '',
        coordinator_user_id: dept.coordinator_user_id || '',
        coordinator_name: dept.coordinator_name || '',
        access_scope: dept.access_scope || 'department_only',
        is_active: dept.is_active !== false,
      });
    } else {
      setForm({ name: '', code: '', description: '', coordinator_user_id: '', coordinator_name: '', access_scope: 'department_only', is_active: true });
    }
  }, [open, dept]);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr('');
    try {
      const coord = users.find((u) => u.id === form.coordinator_user_id);
      const payload = { ...form, coordinator_name: coord ? coord.full_name : form.coordinator_name };
      if (isEdit) await placementApi.updateSettingsDepartment(dept.id, payload);
      else await placementApi.createSettingsDepartment(payload);
      onSaved?.();
      onClose();
    } catch (ex) {
      setErr(ex.message || 'Unable to save department.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <LightModal open={open} onClose={onClose} title={isEdit ? 'Edit Department' : 'Create Department'} maxWidth="max-w-lg">
      <form onSubmit={submit} className="p-5 space-y-3 text-xs">
        {err && <p className="text-red-600">{err}</p>}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Department Name *</label>
            <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Computer Science" className={INPUT_CLS} />
          </div>
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Code *</label>
            <input required value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} placeholder="e.g. CSE" className={INPUT_CLS} />
          </div>
        </div>
        <div>
          <label className="font-semibold text-slate-700 block mb-1">Assign Coordinator</label>
          <select value={form.coordinator_user_id} onChange={(e) => setForm({ ...form, coordinator_user_id: e.target.value })} className={INPUT_CLS}>
            <option value="">Unassigned</option>
            {users.map((u) => (
              <option key={u.id} value={u.id}>{u.full_name} ({u.admin_role})</option>
            ))}
          </select>
        </div>
        <div>
          <label className="font-semibold text-slate-700 block mb-1">Department Access Scope</label>
          <select value={form.access_scope} onChange={(e) => setForm({ ...form, access_scope: e.target.value })} className={INPUT_CLS}>
            <option value="department_only">Department Only (Scoped)</option>
            <option value="full">Full Cross-Department Access</option>
          </select>
        </div>
        <div>
          <label className="font-semibold text-slate-700 block mb-1">Description</label>
          <textarea rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className={INPUT_CLS} />
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="px-3.5 py-2 rounded-xl border border-slate-300 font-semibold cursor-pointer">Cancel</button>
          <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-orange-600 text-white font-semibold cursor-pointer">
            {busy ? 'Saving...' : 'Save Department'}
          </button>
        </div>
      </form>
    </LightModal>
  );
}

export function AcademicYearFormModal({ open, onClose, yearObj = null, departments = [], onSaved }) {
  const isEdit = Boolean(yearObj);
  const [form, setForm] = useState({
    year_label: '',
    admission_year: '',
    graduation_batches_str: '',
    is_current: false,
    is_active: true,
    min_eligible_cgpa: 6.0,
    max_backlogs: '',
    department_eligibility: [],
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (!open) return;
    setErr('');
    if (yearObj) {
      setForm({
        year_label: yearObj.year_label || '',
        admission_year: yearObj.admission_year || '',
        graduation_batches_str: (yearObj.graduation_batches || []).join(', '),
        is_current: Boolean(yearObj.is_current),
        is_active: yearObj.is_active !== false,
        min_eligible_cgpa: yearObj.min_eligible_cgpa ?? 6.0,
        max_backlogs: yearObj.max_backlogs ?? '',
        department_eligibility: yearObj.department_eligibility || [],
      });
    } else {
      setForm({
        year_label: '2027-28',
        admission_year: '2024',
        graduation_batches_str: '2027, 2028',
        is_current: false,
        is_active: true,
        min_eligible_cgpa: 6.0,
        max_backlogs: '',
        department_eligibility: [],
      });
    }
  }, [open, yearObj]);

  const setDeptRule = (deptName, field, val) => {
    setForm((prev) => {
      const list = [...prev.department_eligibility];
      const idx = list.findIndex((r) => r.department === deptName);
      const cur = idx >= 0 ? { ...list[idx] } : { department: deptName, min_cgpa: Number(prev.min_eligible_cgpa || 6.0), max_backlogs: null };
      cur[field] = val === '' ? null : Number(val);
      if (idx >= 0) list[idx] = cur;
      else list.push(cur);
      return { ...prev, department_eligibility: list };
    });
  };

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr('');
    try {
      const payload = {
        year_label: form.year_label.trim(),
        admission_year: form.admission_year.trim(),
        graduation_batches: form.graduation_batches_str.split(',').map((s) => s.trim()).filter(Boolean),
        is_current: Boolean(form.is_current),
        is_active: Boolean(form.is_active),
        min_eligible_cgpa: Number(form.min_eligible_cgpa),
        max_backlogs: form.max_backlogs === '' ? null : Number(form.max_backlogs),
        department_eligibility: form.department_eligibility,
      };
      if (isEdit) await placementApi.updateAcademicYear(yearObj.id, payload);
      else await placementApi.createAcademicYear(payload);
      onSaved?.();
      onClose();
    } catch (ex) {
      setErr(ex.message || 'Unable to save academic year.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <LightModal open={open} onClose={onClose} title={isEdit ? 'Edit Academic Year & Eligibility' : 'Add Academic Year'}>
      <form onSubmit={submit} className="p-5 space-y-3 text-xs max-h-[75vh] overflow-y-auto">
        {err && <p className="text-red-600">{err}</p>}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Academic Year Label *</label>
            <input required value={form.year_label} onChange={(e) => setForm({ ...form, year_label: e.target.value })} placeholder="2026-27" className={INPUT_CLS} />
          </div>
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Admission Year</label>
            <input value={form.admission_year} onChange={(e) => setForm({ ...form, admission_year: e.target.value })} placeholder="2024" className={INPUT_CLS} />
          </div>
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Graduation Batches (comma-separated)</label>
            <input value={form.graduation_batches_str} onChange={(e) => setForm({ ...form, graduation_batches_str: e.target.value })} placeholder="2026, 2027" className={INPUT_CLS} />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="font-semibold text-slate-700 block mb-1">Min Eligible CGPA</label>
              <input type="number" step="0.1" min="0" max="10" value={form.min_eligible_cgpa} onChange={(e) => setForm({ ...form, min_eligible_cgpa: e.target.value })} className={INPUT_CLS} />
            </div>
            <div>
              <label className="font-semibold text-slate-700 block mb-1">Max Backlogs</label>
              <input type="number" min="0" value={form.max_backlogs} onChange={(e) => setForm({ ...form, max_backlogs: e.target.value })} placeholder="Any" className={INPUT_CLS} />
            </div>
          </div>
        </div>

        <label className="inline-flex items-center gap-2 font-semibold text-slate-700 cursor-pointer">
          <input type="checkbox" checked={form.is_current} onChange={(e) => setForm({ ...form, is_current: e.target.checked })} className="accent-orange-600" />
          Set as Active Current Academic Year (updates global eligibility default)
        </label>

        {departments.length > 0 && (
          <div className="pt-2 border-t border-slate-100 space-y-2">
            <div className="font-bold text-slate-800">Department-wise Eligibility Overrides</div>
            <div className="space-y-1.5">
              {departments.map((d) => {
                const rule = form.department_eligibility.find((r) => r.department === d.name) || {};
                return (
                  <div key={d.id} className="grid grid-cols-3 gap-2 items-center bg-slate-50 p-2 rounded-xl border border-slate-200">
                    <span className="font-semibold text-slate-800">{d.name}</span>
                    <input
                      type="number"
                      step="0.1"
                      min="0"
                      max="10"
                      placeholder="Min CGPA"
                      value={rule.min_cgpa ?? ''}
                      onChange={(e) => setDeptRule(d.name, 'min_cgpa', e.target.value)}
                      className="px-2 py-1 rounded-lg border border-slate-300 bg-white"
                    />
                    <input
                      type="number"
                      min="0"
                      placeholder="Max Backlogs"
                      value={rule.max_backlogs ?? ''}
                      onChange={(e) => setDeptRule(d.name, 'max_backlogs', e.target.value)}
                      className="px-2 py-1 rounded-lg border border-slate-300 bg-white"
                    />
                  </div>
                );
              })}
            </div>
          </div>
        )}

        <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
          <button type="button" onClick={onClose} className="px-3.5 py-2 rounded-xl border border-slate-300 font-semibold cursor-pointer">Cancel</button>
          <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-orange-600 text-white font-semibold cursor-pointer">
            {busy ? 'Saving...' : 'Save Academic Year'}
          </button>
        </div>
      </form>
    </LightModal>
  );
}
