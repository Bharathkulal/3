import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  AlertCircle,
  Archive,
  Bell,
  CalendarClock,
  CheckCircle2,
  Clock,
  Edit3,
  Eye,
  FileText,
  Megaphone,
  Paperclip,
  Pin,
  Plus,
  RefreshCw,
  Search,
  Send,
  Settings,
  Trash2,
  Users,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';
import {
  ANN_STATUS_STYLES,
  AnnouncementFormModal,
  CategoryManagerModal,
  DeleteAnnouncementModal,
  ExtendExpiryModal,
  PRIORITY_STYLES,
} from '../../components/placement/AnnouncementModals';

function StatCard({ label, value, icon: Icon, highlight = false, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`text-left rounded-2xl p-4 border transition cursor-pointer ${
        highlight
          ? 'bg-gradient-to-br from-orange-50 to-white border-orange-200 hover:border-orange-400'
          : 'bg-white border-slate-200 hover:border-slate-300'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-slate-600 truncate">{label}</span>
        <div
          className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${
            highlight ? 'bg-orange-600 text-white' : 'bg-orange-50 border border-orange-200 text-orange-600'
          }`}
        >
          <Icon className="w-3.5 h-3.5" />
        </div>
      </div>
      <div className="text-2xl font-bold text-slate-900 mt-2">{value}</div>
    </button>
  );
}

export default function PlacementAnnouncementsPage() {
  const navigate = useNavigate();

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [priorityFilter, setPriorityFilter] = useState('all');
  const [page, setPage] = useState(1);

  const [formOpen, setFormOpen] = useState(false);
  const [editingAnn, setEditingAnn] = useState(null);
  const [catModalOpen, setCatModalOpen] = useState(false);
  const [expiryTarget, setExpiryTarget] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 3500);
  };

  const fetchAnnouncements = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await placementApi.getAnnouncements({
        search,
        status: statusFilter,
        category: categoryFilter,
        priority: priorityFilter,
        page,
        page_size: 12,
      });
      setData(res);
    } catch (err) {
      setError(err.message || 'Unable to load announcements');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, categoryFilter, priorityFilter, page]);

  useEffect(() => {
    fetchAnnouncements();
  }, [fetchAnnouncements]);

  const handleTogglePin = async (ann) => {
    try {
      await placementApi.pinAnnouncement(ann.id, !ann.is_pinned);
      showToast(!ann.is_pinned ? 'Announcement pinned.' : 'Announcement unpinned.');
      fetchAnnouncements();
    } catch (err) {
      showToast(err.message || 'Pin update failed');
    }
  };

  const handleAction = async (ann, action, label) => {
    try {
      await placementApi.publishAnnouncementAction(ann.id, action);
      showToast(`${label} completed.`);
      fetchAnnouncements();
    } catch (err) {
      showToast(err.message || 'Action failed');
    }
  };

  const analytics = data?.analytics || {};
  const items = data?.items || [];
  const categories = data?.categories || [];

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
            <Megaphone className="w-3 h-3" /> Campus Communication
          </span>
          <h1 className="text-2xl font-bold text-slate-900 mt-1.5">Announcements Management</h1>
          <p className="text-sm text-slate-600">
            Publish targeted notices, schedule updates, attach documents, and track student read & acknowledgement receipts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => setCatModalOpen(true)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer"
          >
            <Settings className="w-3.5 h-3.5" /> Categories
          </button>
          <button
            type="button"
            onClick={fetchAnnouncements}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
          </button>
          <button
            type="button"
            onClick={() => {
              setEditingAnn(null);
              setFormOpen(true);
            }}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-sm font-semibold shadow-sm cursor-pointer"
          >
            <Plus className="w-4 h-4" /> Create Announcement
          </button>
        </div>
      </div>

      {/* 6 KPI Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-3">
        <StatCard label="Total Announcements" value={analytics.total_announcements ?? 0} icon={Megaphone} onClick={() => setStatusFilter('all')} />
        <StatCard label="Published" value={analytics.published_announcements ?? 0} icon={Send} highlight onClick={() => setStatusFilter('Published')} />
        <StatCard label="Scheduled" value={analytics.scheduled_announcements ?? 0} icon={CalendarClock} onClick={() => setStatusFilter('Scheduled')} />
        <StatCard label="Drafts" value={analytics.draft_announcements ?? 0} icon={FileText} onClick={() => setStatusFilter('Draft')} />
        <StatCard label="Expired" value={analytics.expired_announcements ?? 0} icon={Clock} onClick={() => setStatusFilter('Expired')} />
        <StatCard label="Total Student Views" value={analytics.total_student_views ?? 0} icon={Eye} highlight onClick={() => setStatusFilter('all')} />
      </div>

      {/* Dashboard Insight Strips */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Urgent Announcements */}
        <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-2.5">
          <h2 className="text-xs font-bold uppercase tracking-wider text-red-700 flex items-center gap-1.5">
            <Bell className="w-3.5 h-3.5" /> Urgent Announcements
          </h2>
          {(analytics.urgent_announcements || []).length === 0 ? (
            <p className="text-xs text-slate-500 py-4 text-center">No active urgent announcements.</p>
          ) : (
            analytics.urgent_announcements.map((a) => (
              <div
                key={a.id}
                onClick={() => navigate(`/placement/announcements/${a.id}`)}
                className="p-2.5 rounded-xl bg-red-50/50 border border-red-200 hover:border-red-300 cursor-pointer"
              >
                <div className="text-xs font-bold text-slate-900 truncate">{a.title}</div>
                <div className="text-[11px] text-slate-600 mt-0.5">
                  {a.viewed_count}/{a.targeted_count} viewed ({a.read_percentage}%)
                </div>
              </div>
            ))
          )}
        </div>

        {/* Upcoming Scheduled & Most Viewed */}
        <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-2.5">
          <h2 className="text-xs font-bold uppercase tracking-wider text-sky-700 flex items-center gap-1.5">
            <CalendarClock className="w-3.5 h-3.5" /> Upcoming Scheduled
          </h2>
          {(analytics.upcoming_scheduled || []).length === 0 ? (
            <p className="text-xs text-slate-500 py-4 text-center">No scheduled announcements queued.</p>
          ) : (
            analytics.upcoming_scheduled.map((a) => (
              <div
                key={a.id}
                onClick={() => navigate(`/placement/announcements/${a.id}`)}
                className="p-2.5 rounded-xl bg-sky-50/50 border border-sky-200 hover:border-sky-300 cursor-pointer"
              >
                <div className="text-xs font-bold text-slate-900 truncate">{a.title}</div>
                <div className="text-[11px] text-slate-600 mt-0.5">
                  Publishes: {a.publish_at?.slice(0, 16).replace('T', ' ')} UTC
                </div>
              </div>
            ))
          )}
        </div>

        {/* Acknowledgement Stats */}
        <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-2.5">
          <h2 className="text-xs font-bold uppercase tracking-wider text-orange-700 flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5" /> Acknowledgement Tracking
          </h2>
          {(analytics.acknowledgement_summary || []).length === 0 ? (
            <p className="text-xs text-slate-500 py-4 text-center">No published announcements currently require acknowledgement.</p>
          ) : (
            analytics.acknowledgement_summary.map((s) => (
              <div
                key={s.announcement_id}
                onClick={() => navigate(`/placement/announcements/${s.announcement_id}`)}
                className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 hover:border-orange-300 cursor-pointer"
              >
                <div className="flex items-center justify-between text-xs font-bold text-slate-900">
                  <span className="truncate">{s.title}</span>
                  <span className="text-orange-600 shrink-0 ml-2">{s.percentage}%</span>
                </div>
                <div className="text-[11px] text-slate-500 mt-0.5">
                  {s.acknowledged} acknowledged • {s.pending} pending
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-col lg:flex-row gap-3 items-stretch lg:items-center justify-between">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search announcement title, summary, or category..."
            className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-xl outline-none focus:border-orange-500"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 text-xs font-medium bg-white border border-slate-300 rounded-xl outline-none"
          >
            <option value="all">All Statuses</option>
            {['Published', 'Scheduled', 'Draft', 'Expired', 'Archived'].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>

          <select
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 text-xs font-medium bg-white border border-slate-300 rounded-xl outline-none"
          >
            <option value="all">All Categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>

          <select
            value={priorityFilter}
            onChange={(e) => {
              setPriorityFilter(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 text-xs font-medium bg-white border border-slate-300 rounded-xl outline-none"
          >
            <option value="all">All Priorities</option>
            {['Normal', 'Important', 'Urgent'].map((p) => (
              <option key={p} value={p}>{p}</option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-center justify-between">
          <span className="flex items-center gap-2"><AlertCircle className="w-4 h-4 shrink-0" /> {error}</span>
          <button type="button" onClick={fetchAnnouncements} className="px-3 py-1 rounded-lg bg-white border border-red-200 font-semibold cursor-pointer">Retry</button>
        </div>
      )}

      {/* List */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="h-44 rounded-2xl bg-white border border-slate-200 animate-pulse" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-2xl p-10 text-center">
          <Megaphone className="w-10 h-10 text-slate-300 mx-auto mb-3" />
          <p className="text-sm font-bold text-slate-900">No announcements match these filters</p>
          <p className="text-xs text-slate-500 mt-1">Create a new placement announcement or clear filters.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {items.map((ann) => (
            <motion.div
              key={ann.id}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              className="bg-white border border-slate-200 rounded-2xl p-5 flex flex-col justify-between gap-4 hover:border-orange-300 transition"
            >
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className={`text-[10px] px-2.5 py-0.5 rounded-full border ${PRIORITY_STYLES[ann.priority] || PRIORITY_STYLES.Normal}`}>
                      {ann.priority}
                    </span>
                    <span className="text-[10px] px-2.5 py-0.5 rounded-full bg-orange-50 text-orange-700 border border-orange-200 font-semibold">
                      {ann.category}
                    </span>
                    {ann.is_pinned && (
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-900 text-white font-semibold inline-flex items-center gap-1">
                        <Pin className="w-2.5 h-2.5" /> Pinned
                      </span>
                    )}
                  </div>
                  <span className={`text-[10px] px-2.5 py-0.5 rounded-full border ${ANN_STATUS_STYLES[ann.status] || ANN_STATUS_STYLES.Draft}`}>
                    {ann.status}
                  </span>
                </div>

                <div>
                  <h3
                    onClick={() => navigate(`/placement/announcements/${ann.id}`)}
                    className="text-sm font-bold text-slate-900 hover:text-orange-600 cursor-pointer line-clamp-2"
                  >
                    {ann.title}
                  </h3>
                  {ann.short_description && (
                    <p className="text-xs text-slate-600 mt-1 line-clamp-2">{ann.short_description}</p>
                  )}
                </div>

                <div className="grid grid-cols-3 gap-2 bg-slate-50 border border-slate-200 rounded-xl p-2.5 text-[11px]">
                  <div>
                    <span className="text-slate-500 block">Targeted</span>
                    <strong className="text-slate-900">{ann.targeted_count}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Viewed</span>
                    <strong className="text-slate-900">{ann.viewed_count} ({ann.read_percentage}%)</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Acknowledgements</span>
                    <strong className="text-orange-700">
                      {ann.acknowledgement_required ? `${ann.acknowledged_count}/${ann.targeted_count}` : 'Optional'}
                    </strong>
                  </div>
                </div>

                {ann.attachments?.length > 0 && (
                  <div className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                    <Paperclip className="w-3 h-3" /> {ann.attachments.length} attachment(s)
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => navigate(`/placement/announcements/${ann.id}`)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer"
                >
                  <Users className="w-3.5 h-3.5" /> Engagement & View
                </button>

                <div className="flex flex-wrap items-center gap-1">
                  {ann.status === 'Draft' && (
                    <button
                      type="button"
                      onClick={() => handleAction(ann, 'publish_now', 'Publish')}
                      title="Publish Immediately"
                      className="p-1.5 rounded-lg hover:bg-emerald-50 text-emerald-700 cursor-pointer"
                    >
                      <Send className="w-3.5 h-3.5" />
                    </button>
                  )}
                  {ann.status === 'Scheduled' && (
                    <button
                      type="button"
                      onClick={() => handleAction(ann, 'cancel_schedule', 'Cancel schedule')}
                      title="Cancel Scheduled Publishing"
                      className="p-1.5 rounded-lg hover:bg-amber-50 text-amber-700 cursor-pointer"
                    >
                      <Clock className="w-3.5 h-3.5" />
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleTogglePin(ann)}
                    title={ann.is_pinned ? 'Unpin' : 'Pin'}
                    className={`p-1.5 rounded-lg cursor-pointer ${ann.is_pinned ? 'bg-slate-900 text-white' : 'hover:bg-slate-100 text-slate-600'}`}
                  >
                    <Pin className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setExpiryTarget(ann)}
                    title="Extend Expiry"
                    className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-600 cursor-pointer"
                  >
                    <CalendarClock className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setEditingAnn(ann);
                      setFormOpen(true);
                    }}
                    title="Edit"
                    className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-600 cursor-pointer"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                  </button>
                  {ann.status !== 'Archived' && (
                    <button
                      type="button"
                      onClick={() => handleAction(ann, 'archive', 'Archive')}
                      title="Archive"
                      className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-600 cursor-pointer"
                    >
                      <Archive className="w-3.5 h-3.5" />
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setDeleteTarget(ann)}
                    title="Delete"
                    className="p-1.5 rounded-lg hover:bg-red-50 text-red-600 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      )}

      {/* Pagination */}
      {(data?.total_pages || 1) > 1 && (
        <div className="flex items-center justify-between pt-2 text-xs text-slate-500">
          <span>Page {data.page} of {data.total_pages} ({data.total} total)</span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white font-semibold disabled:opacity-40 cursor-pointer"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= data.total_pages}
              onClick={() => setPage((p) => p + 1)}
              className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white font-semibold disabled:opacity-40 cursor-pointer"
            >
              Next
            </button>
          </div>
        </div>
      )}

      <AnnouncementFormModal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        announcement={editingAnn}
        categories={categories}
        departments={data?.departments || []}
        academicYears={data?.academic_years || []}
        graduationBatches={data?.graduation_batches || []}
        drives={data?.drives || []}
        studentsPicker={data?.students_picker || []}
        onSaved={() => {
          showToast(editingAnn ? 'Announcement updated.' : 'Announcement saved.');
          fetchAnnouncements();
        }}
      />

      <CategoryManagerModal
        open={catModalOpen}
        onClose={() => setCatModalOpen(false)}
        categories={categories}
        onUpdated={() => {
          showToast('Announcement categories updated.');
          fetchAnnouncements();
        }}
      />

      <ExtendExpiryModal
        open={Boolean(expiryTarget)}
        onClose={() => setExpiryTarget(null)}
        announcement={expiryTarget}
        onUpdated={() => {
          showToast('Expiry date extended.');
          fetchAnnouncements();
        }}
      />

      <DeleteAnnouncementModal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        announcement={deleteTarget}
        onDeleted={() => {
          showToast('Announcement deleted.');
          fetchAnnouncements();
        }}
      />
    </div>
  );
}
