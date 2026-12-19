import React, { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Search,
  Eye,
  ChevronLeft,
  ChevronRight,
  Users,
  X,
  Mail,
  Building2,
  Calendar,
  Shield,
  AlertCircle,
} from 'lucide-react';

function formatDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

export default function RecentUsersTable({
  data,
  loading = false,
  error = '',
  search = '',
  onSearchChange,
  page = 1,
  onPageChange,
  onRetry,
}) {
  const [selectedUser, setSelectedUser] = useState(null);
  const items = data?.items || [];
  const total = data?.total ?? 0;
  const totalPages = data?.total_pages ?? 1;

  return (
    <section className="bg-white border border-slate-200 rounded-xl flex flex-col min-w-0 overflow-hidden">
      {/* Header */}
      <div className="px-4 sm:px-5 py-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Recent Registered Students</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {total.toLocaleString()} student account{total === 1 ? '' : 's'} matching current filter
          </p>
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={search}
            onChange={(e) => onSearchChange?.(e.target.value)}
            placeholder="Search name, email, dept..."
            aria-label="Search recent registered students"
            className="w-full h-9 pl-8 pr-3 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none focus:bg-white focus:border-orange-500 focus:ring-2 focus:ring-orange-500/15 transition"
          />
        </div>
      </div>

      {/* Body */}
      {loading ? (
        <div className="p-5 space-y-3 animate-pulse">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-11 bg-slate-100 rounded-lg" />
          ))}
        </div>
      ) : error ? (
        <div className="p-8 flex flex-col items-center justify-center text-center gap-2">
          <AlertCircle className="w-5 h-5 text-red-500" />
          <p className="text-xs text-red-700 max-w-sm">{error}</p>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="mt-1 px-3 py-1.5 rounded-lg border border-red-200 bg-white text-xs font-medium text-red-700 hover:bg-red-50 transition cursor-pointer"
            >
              Retry
            </button>
          )}
        </div>
      ) : items.length === 0 ? (
        <div className="p-10 flex flex-col items-center justify-center text-center gap-2">
          <div className="w-10 h-10 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center">
            <Users className="w-5 h-5" />
          </div>
          <p className="text-sm font-medium text-slate-700">No students found</p>
          <p className="text-xs text-slate-500">
            {search ? 'Try adjusting your search query.' : 'No registered student accounts yet.'}
          </p>
        </div>
      ) : (
        <>
          {/* Desktop / Tablet Table */}
          <div className="hidden md:block overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50/80 border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <th className="py-3 pl-5 pr-3">Student Name</th>
                  <th className="py-3 px-3">Email</th>
                  <th className="py-3 px-3">Department</th>
                  <th className="py-3 px-3">Registration Date</th>
                  <th className="py-3 px-3">Account Status</th>
                  <th className="py-3 pl-3 pr-5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-[13px]">
                {items.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3 pl-5 pr-3">
                      <div className="flex items-center gap-2.5 min-w-0">
                        <div className="w-8 h-8 rounded-full bg-orange-50 text-orange-700 text-xs font-semibold flex items-center justify-center shrink-0">
                          {(u.full_name || 'S').charAt(0).toUpperCase()}
                        </div>
                        <span className="font-medium text-slate-900 truncate max-w-[180px]">
                          {u.full_name}
                        </span>
                      </div>
                    </td>
                    <td className="py-3 px-3 text-slate-600 truncate max-w-[200px]">{u.email}</td>
                    <td className="py-3 px-3 text-slate-600">{u.department || '—'}</td>
                    <td className="py-3 px-3 text-slate-500 whitespace-nowrap">
                      {formatDate(u.created_at)}
                    </td>
                    <td className="py-3 px-3">
                      <span
                        className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${
                          u.is_active
                            ? 'bg-emerald-50 text-emerald-700'
                            : 'bg-slate-100 text-slate-600'
                        }`}
                      >
                        <span
                          className={`w-1.5 h-1.5 rounded-full ${
                            u.is_active ? 'bg-emerald-500' : 'bg-slate-400'
                          }`}
                        />
                        {u.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="py-3 pl-3 pr-5 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedUser(u)}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-700 bg-white border border-slate-200 hover:border-orange-300 hover:text-orange-700 transition cursor-pointer"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Mobile Card List */}
          <div className="md:hidden divide-y divide-slate-100">
            {items.map((u) => (
              <div key={u.id} className="p-4 space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <div className="w-8 h-8 rounded-full bg-orange-50 text-orange-700 text-xs font-semibold flex items-center justify-center shrink-0">
                      {(u.full_name || 'S').charAt(0).toUpperCase()}
                    </div>
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-slate-900 truncate">
                        {u.full_name}
                      </div>
                      <div className="text-xs text-slate-500 truncate">{u.email}</div>
                    </div>
                  </div>
                  <span
                    className={`shrink-0 inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                      u.is_active
                        ? 'bg-emerald-50 text-emerald-700'
                        : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {u.is_active ? 'Active' : 'Inactive'}
                  </span>
                </div>

                <div className="flex items-center justify-between gap-2 text-xs text-slate-500">
                  <span>{u.department || 'No department'}</span>
                  <span>{formatDate(u.created_at)}</span>
                </div>

                <button
                  type="button"
                  onClick={() => setSelectedUser(u)}
                  className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium text-slate-700 bg-slate-50 border border-slate-200 hover:bg-orange-50 hover:text-orange-700 hover:border-orange-200 transition cursor-pointer"
                >
                  <Eye className="w-3.5 h-3.5" />
                  View Profile
                </button>
              </div>
            ))}
          </div>
        </>
      )}

      {/* Pagination Footer */}
      {total > 0 && (
        <div className="px-4 sm:px-5 py-3 border-t border-slate-100 flex items-center justify-between gap-2 text-xs text-slate-500">
          <span>
            Page <span className="font-semibold text-slate-800">{page}</span> of{' '}
            <span className="font-semibold text-slate-800">{totalPages}</span>
          </span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={page <= 1 || loading}
              onClick={() => onPageChange?.(page - 1)}
              aria-label="Previous page"
              className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed transition cursor-pointer"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              type="button"
              disabled={page >= totalPages || loading}
              onClick={() => onPageChange?.(page + 1)}
              aria-label="Next page"
              className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed transition cursor-pointer"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* View Profile Modal */}
      <AnimatePresence>
        {selectedUser && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setSelectedUser(null)}
              className="fixed inset-0 bg-slate-900/40 backdrop-blur-[2px]"
            />
            <motion.div
              initial={{ opacity: 0, scale: 0.96, y: 8 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: 8 }}
              transition={{ duration: 0.18 }}
              role="dialog"
              aria-modal="true"
              aria-label="Student profile details"
              className="relative z-10 w-full max-w-md bg-white border border-slate-200 rounded-2xl shadow-xl overflow-hidden"
            >
              <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-900">Student Profile Summary</h3>
                <button
                  type="button"
                  onClick={() => setSelectedUser(null)}
                  aria-label="Close profile modal"
                  className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <div className="p-5 space-y-4">
                <div className="flex items-center gap-3">
                  <div className="w-12 h-12 rounded-full bg-orange-100 text-orange-700 text-lg font-bold flex items-center justify-center shrink-0">
                    {(selectedUser.full_name || 'S').charAt(0).toUpperCase()}
                  </div>
                  <div className="min-w-0">
                    <div className="text-base font-bold text-slate-900 truncate">
                      {selectedUser.full_name}
                    </div>
                    <span
                      className={`inline-flex items-center gap-1.5 mt-1 px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                        selectedUser.is_active
                          ? 'bg-emerald-50 text-emerald-700'
                          : 'bg-slate-100 text-slate-600'
                      }`}
                    >
                      {selectedUser.is_active ? 'Active Account' : 'Inactive Account'}
                    </span>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-2.5 text-xs bg-slate-50 border border-slate-200/80 rounded-xl p-3.5">
                  <div className="flex items-center gap-2.5 text-slate-700">
                    <Mail className="w-4 h-4 text-slate-400 shrink-0" />
                    <span className="truncate">{selectedUser.email}</span>
                  </div>
                  <div className="flex items-center gap-2.5 text-slate-700">
                    <Building2 className="w-4 h-4 text-slate-400 shrink-0" />
                    <span className="truncate">
                      {selectedUser.department || 'Department not specified'}
                      {selectedUser.college_name ? ` · ${selectedUser.college_name}` : ''}
                    </span>
                  </div>
                  <div className="flex items-center gap-2.5 text-slate-700">
                    <Calendar className="w-4 h-4 text-slate-400 shrink-0" />
                    <span>Registered {formatDate(selectedUser.created_at)}</span>
                  </div>
                  <div className="flex items-center gap-2.5 text-slate-700">
                    <Shield className="w-4 h-4 text-slate-400 shrink-0" />
                    <span className="capitalize">
                      Role: {String(selectedUser.role || 'student').replace('_', ' ')}
                    </span>
                  </div>
                </div>

                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => setSelectedUser(null)}
                    className="px-4 py-2 rounded-lg bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 transition cursor-pointer"
                  >
                    Close
                  </button>
                </div>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </section>
  );
}
