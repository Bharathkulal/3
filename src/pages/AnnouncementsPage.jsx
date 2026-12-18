import React, { useCallback, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import {
  AlertCircle,
  Bell,
  Calendar,
  CheckCircle2,
  Clock,
  Download,
  Eye,
  FileText,
  Megaphone,
  Paperclip,
  Pin,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react';
import { announcementsApi } from '../services/careerApi';

const PRIORITY_BADGE = {
  Normal: 'bg-slate-100 text-slate-700 border-slate-200',
  Important: 'bg-amber-50 text-amber-800 border-amber-300 font-semibold',
  Urgent: 'bg-red-50 text-red-700 border-red-300 font-bold',
};

export default function AnnouncementsPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [priority, setPriority] = useState('all');
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [includeExpired, setIncludeExpired] = useState(false);

  const [activeAnn, setActiveAnn] = useState(null);
  const [busyAck, setBusyAck] = useState(false);
  const [previewAtt, setPreviewAtt] = useState(null); // { filename, url, type }

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 3200);
  };

  const loadList = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await announcementsApi.list({
        search,
        category,
        priority,
        unread_only: unreadOnly ? 'true' : undefined,
        include_expired: includeExpired ? 'true' : undefined,
      });
      setData(res);
    } catch (err) {
      setError(err.message || 'Unable to load announcements.');
    } finally {
      setLoading(false);
    }
  }, [search, category, priority, unreadOnly, includeExpired]);

  useEffect(() => {
    loadList();
  }, [loadList]);

  useEffect(() => {
    return () => {
      if (previewAtt?.url) window.URL.revokeObjectURL(previewAtt.url);
    };
  }, [previewAtt]);

  const handleOpenAnnouncement = async (ann) => {
    setActiveAnn(ann);
    try {
      const updated = await announcementsApi.markRead(ann.id);
      setActiveAnn(updated);
      setData((prev) => {
        if (!prev) return prev;
        const wasUnread = !ann.is_read;
        return {
          ...prev,
          unread_count: wasUnread ? Math.max(0, (prev.unread_count || 0) - 1) : prev.unread_count,
          items: (prev.items || []).map((item) => (item.id === updated.id ? updated : item)),
        };
      });
    } catch {
      // keep reading view cleanly
    }
  };

  const handleAcknowledge = async (ann) => {
    setBusyAck(true);
    try {
      const updated = await announcementsApi.acknowledge(ann.id);
      setActiveAnn(updated);
      showToast('Acknowledgement recorded successfully.');
      loadList();
    } catch (err) {
      showToast(err.message || 'Unable to acknowledge announcement.');
    } finally {
      setBusyAck(false);
    }
  };

  const handlePreviewAttachment = async (annId, att) => {
    try {
      if (previewAtt?.url) window.URL.revokeObjectURL(previewAtt.url);
      const url = await announcementsApi.getAttachmentBlobUrl(annId, att.id);
      setPreviewAtt({
        filename: att.filename,
        url,
        contentType: att.content_type || '',
      });
    } catch (err) {
      showToast(err.message || 'Preview unavailable');
    }
  };

  const items = data?.items || [];
  const urgentItems = items.filter((i) => i.priority === 'Urgent' && i.status === 'Published');
  const categories = data?.categories || [];

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="bg-white text-[#111827] rounded-3xl border border-neutral-200 shadow-sm p-4 sm:p-6 lg:p-8 space-y-6 overflow-x-hidden"
    >
      {toast && (
        <div className="px-4 py-3 rounded-xl bg-orange-50 border border-orange-200 text-[#9A3412] text-xs font-semibold flex items-center justify-between gap-2">
          <span className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-[#EA580C]" /> {toast}</span>
          <button type="button" onClick={() => setToast('')} className="cursor-pointer">×</button>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-neutral-200 pb-5">
        <div>
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-orange-50 border border-orange-200 text-[#EA580C] text-[11px] font-semibold mb-2">
            <Megaphone className="w-3.5 h-3.5" /> CAMPUS PLACEMENT COMMUNICATIONS
          </span>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#111827]">
            Placement Announcements
          </h1>
          <p className="text-xs sm:text-sm text-[#4B5563] mt-1">
            Official college placement notices, drive schedules, aptitude updates, and important reminders targeted to you.
          </p>
        </div>

        <button
          type="button"
          onClick={loadList}
          className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-[#F8F9FA] hover:bg-neutral-100 border border-neutral-200 text-xs font-semibold text-[#111827] cursor-pointer self-start lg:self-auto"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="rounded-2xl border border-neutral-200 p-4 bg-white">
          <div className="text-xs font-medium text-neutral-500">Announcements</div>
          <div className="text-2xl font-bold text-[#111827] mt-1">{data?.total ?? 0}</div>
        </div>
        <div className="rounded-2xl border border-orange-200 p-4 bg-orange-50/50">
          <div className="text-xs font-medium text-[#9A3412]">Unread</div>
          <div className="text-2xl font-bold text-[#EA580C] mt-1">{data?.unread_count ?? 0}</div>
        </div>
        <div className="rounded-2xl border border-red-200 p-4 bg-red-50/50">
          <div className="text-xs font-medium text-red-700">Urgent Notices</div>
          <div className="text-2xl font-bold text-red-700 mt-1">{data?.urgent_count ?? 0}</div>
        </div>
        <div className="rounded-2xl border border-sky-200 p-4 bg-sky-50/40">
          <div className="text-xs font-medium text-sky-800">Pending Acknowledgements</div>
          <div className="text-2xl font-bold text-sky-700 mt-1">{data?.pending_ack_count ?? 0}</div>
        </div>
      </div>

      {/* Prominent Urgent Banner */}
      {urgentItems.length > 0 && (
        <div className="rounded-2xl bg-red-50 border border-red-200 p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-red-700">
            <Bell className="w-4 h-4" /> Urgent Attention Required ({urgentItems.length})
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {urgentItems.slice(0, 4).map((u) => (
              <button
                key={u.id}
                type="button"
                onClick={() => handleOpenAnnouncement(u)}
                className="text-left p-3 rounded-xl bg-white border border-red-200 hover:border-red-400 transition cursor-pointer flex items-center justify-between gap-2"
              >
                <div className="min-w-0">
                  <div className="text-xs font-bold text-[#111827] truncate">{u.title}</div>
                  <div className="text-[11px] text-neutral-600 truncate">{u.short_description || u.category}</div>
                </div>
                <span className="px-2.5 py-1 rounded-lg bg-[#EA580C] text-white text-[10px] font-bold shrink-0">
                  Read
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-col lg:flex-row gap-3 items-stretch lg:items-center justify-between bg-[#F8F9FA] border border-neutral-200 rounded-2xl p-3.5">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-neutral-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search announcements by title, keyword, category..."
            className="w-full pl-9 pr-3 py-2 text-sm bg-white border border-neutral-300 rounded-xl outline-none focus:border-[#F97316]"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="px-3 py-2 text-xs font-medium bg-white border border-neutral-300 rounded-xl outline-none"
          >
            <option value="all">All Categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>

          <select
            value={priority}
            onChange={(e) => setPriority(e.target.value)}
            className="px-3 py-2 text-xs font-medium bg-white border border-neutral-300 rounded-xl outline-none"
          >
            <option value="all">All Priorities</option>
            <option value="Urgent">Urgent</option>
            <option value="Important">Important</option>
            <option value="Normal">Normal</option>
          </select>

          <label className="inline-flex items-center gap-1.5 text-xs font-medium text-neutral-700 px-2.5 py-2 bg-white border border-neutral-300 rounded-xl cursor-pointer">
            <input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} className="accent-[#EA580C]" />
            Unread Only
          </label>

          <label className="inline-flex items-center gap-1.5 text-xs font-medium text-neutral-700 px-2.5 py-2 bg-white border border-neutral-300 rounded-xl cursor-pointer">
            <input type="checkbox" checked={includeExpired} onChange={(e) => setIncludeExpired(e.target.checked)} className="accent-[#EA580C]" />
            Include Expired
          </label>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-center justify-between">
          <span className="flex items-center gap-2"><AlertCircle className="w-4 h-4 shrink-0" /> {error}</span>
          <button type="button" onClick={loadList} className="px-3 py-1 rounded-lg bg-white border border-red-200 font-semibold cursor-pointer">Retry</button>
        </div>
      )}

      {/* Main Split: Cards + Reader */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="h-40 rounded-2xl bg-neutral-100 animate-pulse" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-neutral-200 p-10 text-center">
          <Megaphone className="w-10 h-10 text-neutral-300 mx-auto mb-3" />
          <p className="text-sm font-bold text-[#111827]">No announcements right now</p>
          <p className="text-xs text-neutral-500 mt-1">You are all caught up on campus placement updates.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-5 space-y-3">
            {items.map((ann) => {
              const selected = activeAnn?.id === ann.id;
              return (
                <div
                  key={ann.id}
                  onClick={() => handleOpenAnnouncement(ann)}
                  className={`p-4 rounded-2xl border transition cursor-pointer space-y-2 ${
                    selected
                      ? 'bg-orange-50/70 border-[#EA580C] ring-2 ring-[#EA580C]/15'
                      : !ann.is_read
                      ? 'bg-white border-orange-300 hover:border-[#EA580C]'
                      : 'bg-white border-neutral-200 hover:border-neutral-300'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className={`text-[10px] px-2 py-0.5 rounded-full border ${PRIORITY_BADGE[ann.priority] || PRIORITY_BADGE.Normal}`}>
                        {ann.priority}
                      </span>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-orange-50 text-[#EA580C] border border-orange-200 font-semibold">
                        {ann.category}
                      </span>
                      {ann.is_pinned && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-neutral-900 text-white font-semibold inline-flex items-center gap-1">
                          <Pin className="w-2.5 h-2.5" /> Pinned
                        </span>
                      )}
                    </div>
                    {!ann.is_read && (
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#EA580C] text-white font-bold">New</span>
                    )}
                  </div>

                  <h3 className="text-sm font-bold text-[#111827] leading-snug">{ann.title}</h3>
                  {ann.short_description && (
                    <p className="text-xs text-neutral-600 line-clamp-2">{ann.short_description}</p>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-neutral-500 pt-1">
                    <span className="inline-flex items-center gap-1">
                      <Calendar className="w-3 h-3" /> {ann.publish_at?.slice(0, 10) || 'Recent'}
                    </span>
                    <div className="flex items-center gap-2">
                      {ann.attachments?.length > 0 && (
                        <span className="inline-flex items-center gap-1"><Paperclip className="w-3 h-3" /> {ann.attachments.length}</span>
                      )}
                      {ann.acknowledgement_required && (
                        <span className={ann.is_acknowledged ? 'text-emerald-700 font-semibold' : 'text-[#EA580C] font-bold'}>
                          {ann.is_acknowledged ? 'Acknowledged' : 'Ack Required'}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Detail Reader Pane */}
          <div className="lg:col-span-7">
            {!activeAnn ? (
              <div className="h-full min-h-[260px] rounded-2xl border border-dashed border-neutral-300 bg-[#F8F9FA] p-8 flex flex-col items-center justify-center text-center">
                <Sparkles className="w-8 h-8 text-[#EA580C] mb-2" />
                <p className="text-sm font-bold text-[#111827]">Select an announcement to read full details</p>
                <p className="text-xs text-neutral-500 mt-1">Attachments, acknowledgement prompts, and full instructions appear here.</p>
              </div>
            ) : (
              <div className="rounded-2xl border border-neutral-200 bg-white p-5 sm:p-6 space-y-4 sticky top-24">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-neutral-100 pb-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className={`text-[11px] px-2.5 py-0.5 rounded-full border ${PRIORITY_BADGE[activeAnn.priority] || PRIORITY_BADGE.Normal}`}>
                      {activeAnn.priority}
                    </span>
                    <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-orange-50 text-[#EA580C] border border-orange-200 font-semibold">
                      {activeAnn.category}
                    </span>
                    {activeAnn.status === 'Expired' && (
                      <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-semibold">
                        Expired
                      </span>
                    )}
                  </div>
                  <span className="text-[11px] text-neutral-500">
                    Posted by {activeAnn.created_by_name} • {activeAnn.publish_at?.slice(0, 16).replace('T', ' ')}
                  </span>
                </div>

                <div>
                  <h2 className="text-lg sm:text-xl font-bold text-[#111827]">{activeAnn.title}</h2>
                  {activeAnn.short_description && (
                    <p className="text-xs text-neutral-600 mt-1">{activeAnn.short_description}</p>
                  )}
                </div>

                <div
                  className="prose prose-sm max-w-none text-neutral-800 leading-relaxed [&_h2]:text-base [&_h2]:font-bold [&_h3]:text-sm [&_h3]:font-bold [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_a]:text-[#EA580C] [&_a]:underline"
                  dangerouslySetInnerHTML={{ __html: activeAnn.content_html }}
                />

                {activeAnn.attachments?.length > 0 && (
                  <div className="pt-3 border-t border-neutral-100 space-y-2">
                    <h3 className="text-xs font-bold text-neutral-700 flex items-center gap-1.5">
                      <Paperclip className="w-3.5 h-3.5 text-[#EA580C]" /> Attachments
                    </h3>
                    <div className="flex flex-wrap gap-2">
                      {activeAnn.attachments.map((att) => {
                        const canPreview = ['.pdf', '.jpg', '.jpeg', '.png'].includes((att.file_ext || '').toLowerCase());
                        return (
                          <div key={att.id} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#F8F9FA] border border-neutral-200 text-xs">
                            <FileText className="w-3.5 h-3.5 text-[#EA580C]" />
                            <span className="font-semibold text-[#111827]">{att.filename}</span>
                            {canPreview && (
                              <button
                                type="button"
                                onClick={() => handlePreviewAttachment(activeAnn.id, att)}
                                className="text-[#EA580C] font-semibold hover:underline ml-1 cursor-pointer"
                              >
                                Preview
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => announcementsApi.downloadAttachment(activeAnn.id, att.id, att.filename)}
                              className="inline-flex items-center gap-1 text-neutral-700 font-semibold hover:underline ml-1 cursor-pointer"
                            >
                              <Download className="w-3 h-3" /> Download
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Read & Acknowledgement Bar */}
                <div className="pt-4 border-t border-neutral-200 flex flex-wrap items-center justify-between gap-3">
                  <div className="text-xs text-neutral-500 flex items-center gap-2">
                    <Eye className="w-3.5 h-3.5 text-emerald-600" />
                    <span>{activeAnn.is_read ? `Read (${activeAnn.read_at?.slice(0, 16).replace('T', ' ')})` : 'Marked Read'}</span>
                  </div>

                  {activeAnn.acknowledgement_required && (
                    activeAnn.is_acknowledged ? (
                      <div className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-bold">
                        <ShieldCheck className="w-4 h-4" /> Acknowledged ({activeAnn.acknowledged_at?.slice(0, 16).replace('T', ' ')})
                      </div>
                    ) : (
                      <button
                        type="button"
                        disabled={busyAck}
                        onClick={() => handleAcknowledge(activeAnn)}
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-xs font-bold shadow-xs cursor-pointer"
                      >
                        <CheckCircle2 className="w-4 h-4" /> {busyAck ? 'Recording...' : 'I Acknowledge'}
                      </button>
                    )
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Attachment Preview Modal */}
      {previewAtt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/65">
          <div className="bg-white rounded-2xl border border-neutral-200 max-w-4xl w-full overflow-hidden shadow-2xl">
            <div className="flex items-center justify-between px-4 py-3 border-b border-neutral-200">
              <span className="text-sm font-bold text-[#111827]">{previewAtt.filename}</span>
              <button
                type="button"
                onClick={() => {
                  window.URL.revokeObjectURL(previewAtt.url);
                  setPreviewAtt(null);
                }}
                className="p-1.5 rounded-lg hover:bg-neutral-100 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-4 max-h-[75vh] overflow-auto flex justify-center bg-neutral-50">
              {previewAtt.contentType.includes('pdf') ? (
                <iframe title={previewAtt.filename} src={previewAtt.url} className="w-full h-[65vh] rounded-xl border border-neutral-200" />
              ) : (
                <img src={previewAtt.url} alt={previewAtt.filename} className="max-h-[65vh] rounded-xl object-contain" />
              )}
            </div>
          </div>
        </div>
      )}
    </motion.div>
  );
}
