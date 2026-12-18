import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Activity,
  AlertCircle,
  Archive,
  ArrowLeft,
  CalendarClock,
  CheckCircle2,
  Clock,
  Download,
  Edit3,
  Eye,
  Paperclip,
  Pin,
  RefreshCw,
  Search,
  Send,
  Trash2,
  Users,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';
import {
  ANN_STATUS_STYLES,
  AnnouncementFormModal,
  DeleteAnnouncementModal,
  ExtendExpiryModal,
  PRIORITY_STYLES,
} from '../../components/placement/AnnouncementModals';

export default function PlacementAnnouncementDetailPage() {
  const { announcementId } = useParams();
  const navigate = useNavigate();

  const [detail, setDetail] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [meta, setMeta] = useState({ categories: [], departments: [], academic_years: [], graduation_batches: [], drives: [], students_picker: [] });
  const [recSearch, setRecSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  const [editOpen, setEditOpen] = useState(false);
  const [expiryOpen, setExpiryOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 3500);
  };

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [det, eng] = await Promise.all([
        placementApi.getAnnouncementDetail(announcementId),
        placementApi.getAnnouncementAnalytics(announcementId, recSearch),
      ]);
      setDetail(det);
      setAnalytics(eng);
    } catch (err) {
      setError(err.message || 'Unable to load announcement details');
    } finally {
      setLoading(false);
    }
  }, [announcementId, recSearch]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    placementApi
      .getAnnouncements({ page: 1, page_size: 1 })
      .then((res) => {
        setMeta({
          categories: res?.categories || [],
          departments: res?.departments || [],
          academic_years: res?.academic_years || [],
          graduation_batches: res?.graduation_batches || [],
          drives: res?.drives || [],
          students_picker: res?.students_picker || [],
        });
      })
      .catch(() => {});
  }, []);

  const handleLifecycle = async (action, label) => {
    try {
      await placementApi.publishAnnouncementAction(announcementId, action);
      showToast(`${label} updated.`);
      loadAll();
    } catch (err) {
      showToast(err.message || 'Update failed');
    }
  };

  const handlePin = async () => {
    if (!detail) return;
    try {
      await placementApi.pinAnnouncement(announcementId, !detail.is_pinned);
      showToast(!detail.is_pinned ? 'Pinned.' : 'Unpinned.');
      loadAll();
    } catch (err) {
      showToast(err.message || 'Pin update failed');
    }
  };

  if (loading && !detail) {
    return (
      <div className="space-y-4">
        <div className="h-32 rounded-2xl bg-white border border-slate-200 animate-pulse" />
        <div className="h-72 rounded-2xl bg-white border border-slate-200 animate-pulse" />
      </div>
    );
  }

  if (error && !detail) {
    return (
      <div className="bg-white border border-red-200 rounded-2xl p-8 text-center space-y-3">
        <AlertCircle className="w-8 h-8 text-red-600 mx-auto" />
        <p className="text-sm font-bold text-slate-900">{error}</p>
        <button type="button" onClick={() => navigate('/placement/announcements')} className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-semibold cursor-pointer">
          Back to Announcements
        </button>
      </div>
    );
  }

  if (!detail) return null;

  return (
    <div className="space-y-6">
      {toast && (
        <div className="fixed bottom-5 right-5 z-50 bg-slate-900 text-white px-4 py-2.5 rounded-xl text-xs font-semibold shadow-lg flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-orange-400" /> {toast}
        </div>
      )}

      {/* Top Controls */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => navigate('/placement/announcements')}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900 cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Announcements
          </button>

          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={loadAll} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer">
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
            </button>
            {detail.status !== 'Published' && (
              <button type="button" onClick={() => handleLifecycle('publish_now', 'Published')} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold cursor-pointer">
                <Send className="w-3.5 h-3.5" /> Publish Now
              </button>
            )}
            {detail.status === 'Scheduled' && (
              <button type="button" onClick={() => handleLifecycle('cancel_schedule', 'Schedule cancelled')} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-amber-300 bg-amber-50 text-amber-800 text-xs font-semibold cursor-pointer">
                <Clock className="w-3.5 h-3.5" /> Cancel Schedule
              </button>
            )}
            <button type="button" onClick={() => setExpiryOpen(true)} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer">
              <CalendarClock className="w-3.5 h-3.5" /> Extend Expiry
            </button>
            <button type="button" onClick={handlePin} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer">
              <Pin className="w-3.5 h-3.5" /> {detail.is_pinned ? 'Unpin' : 'Pin'}
            </button>
            <button type="button" onClick={() => setEditOpen(true)} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer">
              <Edit3 className="w-3.5 h-3.5" /> Edit
            </button>
            {detail.status !== 'Archived' && (
              <button type="button" onClick={() => handleLifecycle('archive', 'Archived')} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer">
                <Archive className="w-3.5 h-3.5" /> Archive
              </button>
            )}
            <button type="button" onClick={() => setDeleteOpen(true)} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-red-200 bg-red-50 text-red-700 text-xs font-semibold cursor-pointer">
              <Trash2 className="w-3.5 h-3.5" /> Delete
            </button>
          </div>
        </div>

        <div className="pt-2 border-t border-slate-100 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`text-[11px] px-2.5 py-0.5 rounded-full border ${PRIORITY_STYLES[detail.priority] || PRIORITY_STYLES.Normal}`}>
              {detail.priority} Priority
            </span>
            <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-orange-50 text-orange-700 border border-orange-200 font-semibold">
              {detail.category}
            </span>
            <span className={`text-[11px] px-2.5 py-0.5 rounded-full border ${ANN_STATUS_STYLES[detail.status] || ANN_STATUS_STYLES.Draft}`}>
              {detail.status}
            </span>
            {detail.is_pinned && (
              <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-slate-900 text-white font-semibold">Pinned</span>
            )}
            {detail.acknowledgement_required && (
              <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-sky-50 text-sky-700 border border-sky-200 font-semibold">
                Acknowledgement Required
              </span>
            )}
          </div>
          <h1 className="text-xl font-bold text-slate-900">{detail.title}</h1>
          {detail.short_description && <p className="text-xs text-slate-600">{detail.short_description}</p>}
        </div>
      </div>

      {/* Engagement KPI Cards */}
      {analytics && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {[
            { label: 'Total Targeted', val: analytics.total_targeted },
            { label: 'Viewed', val: analytics.viewed_count },
            { label: 'Not Viewed', val: analytics.unviewed_count },
            { label: 'Read Percentage', val: `${analytics.read_percentage}%` },
            { label: 'Acknowledged', val: analytics.acknowledged_count },
            { label: 'Pending Ack.', val: analytics.pending_acknowledgement_count },
          ].map((k) => (
            <div key={k.label} className="bg-white border border-slate-200 rounded-2xl p-4">
              <div className="text-[11px] font-medium text-slate-500">{k.label}</div>
              <div className="text-xl font-bold text-slate-900 mt-1">{k.val}</div>
            </div>
          ))}
        </div>
      )}

      {/* Content + Attachments */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-bold text-slate-900">Announcement Content</h2>
          <div
            className="prose prose-sm max-w-none text-slate-800 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5"
            dangerouslySetInnerHTML={{ __html: detail.content_html }}
          />
          {detail.attachments?.length > 0 && (
            <div className="pt-3 border-t border-slate-100 space-y-2">
              <h3 className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
                <Paperclip className="w-3.5 h-3.5 text-orange-600" /> Attachments ({detail.attachments.length})
              </h3>
              <div className="flex flex-wrap gap-2">
                {detail.attachments.map((att) => (
                  <button
                    key={att.id}
                    type="button"
                    onClick={() => placementApi.downloadOfficerAttachment(announcementId, att.id, att.filename)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-50 border border-slate-200 hover:border-orange-300 text-xs font-semibold text-slate-800 cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5 text-orange-600" /> {att.filename}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Audit History */}
        <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
            <Activity className="w-4 h-4 text-orange-600" /> Audit History
          </h2>
          <div className="space-y-2.5 max-h-80 overflow-y-auto text-xs">
            {(detail.history || []).map((h) => (
              <div key={h.id} className="border-b border-slate-100 pb-2 last:border-0">
                <div className="font-bold text-slate-900">{h.action}</div>
                {h.detail && <div className="text-slate-600">{h.detail}</div>}
                <div className="text-[10px] text-slate-400 mt-0.5">
                  {h.actor} • {h.timestamp?.slice(0, 19).replace('T', ' ')}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Student Engagement Table */}
      <motion.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
              <Users className="w-4 h-4 text-orange-600" /> Student-Wise Read Receipts & Acknowledgements
            </h2>
            <p className="text-xs text-slate-500">Shows all targeted students and their live engagement status.</p>
          </div>
          <div className="relative w-full sm:w-72">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={recSearch}
              onChange={(e) => setRecSearch(e.target.value)}
              placeholder="Search student, USN, department..."
              className="w-full pl-8 pr-3 py-2 text-xs border border-slate-300 rounded-xl outline-none focus:border-orange-500"
            />
          </div>
        </div>

        <div className="overflow-x-auto border border-slate-200 rounded-xl">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
              <tr>
                <th className="px-4 py-3">Student</th>
                <th className="px-4 py-3">Department & Year</th>
                <th className="px-4 py-3">Read Receipt</th>
                <th className="px-4 py-3">Views</th>
                <th className="px-4 py-3">Acknowledgement</th>
                <th className="px-4 py-3">Acknowledged At</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(analytics?.recipients || []).length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">No targeted students match your search.</td>
                </tr>
              ) : (
                analytics.recipients.map((r) => (
                  <tr key={r.student_id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <div className="font-bold text-slate-900">{r.full_name}</div>
                      <div className="text-slate-500">{r.usn || r.student_id}</div>
                    </td>
                    <td className="px-4 py-3">{r.department} • {r.academic_year}</td>
                    <td className="px-4 py-3">
                      {r.is_read ? (
                        <span className="inline-flex items-center gap-1 text-emerald-700 font-semibold">
                          <Eye className="w-3.5 h-3.5" /> Read ({r.read_at?.slice(0, 16).replace('T', ' ')})
                        </span>
                      ) : (
                        <span className="text-slate-400">Unread</span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-semibold">{r.view_count}</td>
                    <td className="px-4 py-3">
                      {detail.acknowledgement_required ? (
                        r.is_acknowledged ? (
                          <span className="text-[10px] px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-bold">
                            Acknowledged
                          </span>
                        ) : (
                          <span className="text-[10px] px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-semibold">
                            Pending
                          </span>
                        )
                      ) : (
                        <span className="text-slate-400">Not required</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-500">
                      {r.acknowledged_at ? r.acknowledged_at.slice(0, 16).replace('T', ' ') : '—'}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </motion.div>

      <AnnouncementFormModal
        open={editOpen}
        onClose={() => setEditOpen(false)}
        announcement={detail}
        categories={meta.categories}
        departments={meta.departments}
        academicYears={meta.academic_years}
        graduationBatches={meta.graduation_batches}
        drives={meta.drives}
        studentsPicker={meta.students_picker}
        onSaved={() => {
          showToast('Announcement updated.');
          loadAll();
        }}
      />

      <ExtendExpiryModal
        open={expiryOpen}
        onClose={() => setExpiryOpen(false)}
        announcement={detail}
        onUpdated={() => {
          showToast('Expiry updated.');
          loadAll();
        }}
      />

      <DeleteAnnouncementModal
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        announcement={detail}
        onDeleted={() => navigate('/placement/announcements')}
      />
    </div>
  );
}
