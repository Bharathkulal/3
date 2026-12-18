import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { useEditor, EditorContent } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import Underline from '@tiptap/extension-underline';
import Link from '@tiptap/extension-link';
import Placeholder from '@tiptap/extension-placeholder';
import {
  AlertCircle,
  Bold,
  CalendarClock,
  Check,
  Eye,
  FileText,
  Heading2,
  Heading3,
  Italic,
  Link2,
  List,
  ListOrdered,
  Loader2,
  Megaphone,
  Paperclip,
  Pin,
  Plus,
  Send,
  Trash2,
  Underline as UnderlineIcon,
  Unlink,
  Upload,
  Users,
  X,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';

export const PRIORITY_STYLES = {
  Normal: 'bg-slate-100 text-slate-700 border-slate-200',
  Important: 'bg-amber-50 text-amber-800 border-amber-300 font-semibold',
  Urgent: 'bg-red-50 text-red-700 border-red-300 font-bold',
};

export const ANN_STATUS_STYLES = {
  Draft: 'bg-slate-100 text-slate-700 border-slate-200',
  Scheduled: 'bg-sky-50 text-sky-700 border-sky-200 font-semibold',
  Published: 'bg-emerald-50 text-emerald-700 border-emerald-200 font-bold',
  Expired: 'bg-amber-50 text-amber-800 border-amber-200',
  Archived: 'bg-slate-200 text-slate-600 border-slate-300',
};

export const AUDIENCE_OPTIONS = [
  { id: 'all_students', label: 'All Registered Students' },
  { id: 'departments', label: 'Specific Departments' },
  { id: 'academic_years', label: 'Specific Academic Years' },
  { id: 'graduation_batches', label: 'Specific Graduation Batches' },
  { id: 'eligible_students', label: 'Placement-Eligible Students Only' },
  { id: 'drive_registered', label: 'Students Registered for Specific Drive' },
  { id: 'selected_students', label: 'Individually Selected Students' },
];

const INPUT_CLS =
  'w-full bg-white border border-slate-300 focus:border-orange-500 focus:ring-2 focus:ring-orange-500/15 rounded-xl px-3.5 py-2 text-sm text-slate-900 placeholder-slate-400 outline-none transition';

function LightModal({ open, onClose, title, subtitle, maxWidth = 'max-w-4xl', children }) {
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
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-xl bg-orange-50 border border-orange-200 flex items-center justify-center text-orange-600 shrink-0">
                  <Megaphone className="w-4 h-4" />
                </div>
                <div>
                  <h2 className="text-base font-bold text-slate-900">{title}</h2>
                  {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
                </div>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 cursor-pointer"
              >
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

export function AnnouncementRichEditor({ value = '', onChange, placeholder = 'Write the full placement announcement with headings, lists, and links...' }) {
  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: { levels: [2, 3] },
      }),
      Underline,
      Link.configure({
        openOnClick: false,
        HTMLAttributes: {
          class: 'text-orange-600 underline font-medium',
          rel: 'noopener noreferrer',
          target: '_blank',
        },
      }),
      Placeholder.configure({ placeholder }),
    ],
    content: value || '',
    editorProps: {
      attributes: {
        class:
          'focus:outline-none px-3.5 py-3 text-sm text-slate-900 min-h-[170px] leading-relaxed [&_h2]:text-base [&_h2]:font-bold [&_h2]:my-1.5 [&_h3]:text-sm [&_h3]:font-bold [&_h3]:my-1 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_p]:my-1',
      },
    },
    onUpdate: ({ editor: ed }) => {
      const html = ed.getHTML();
      onChange?.(html === '<p></p>' ? '' : html);
    },
  });

  useEffect(() => {
    if (!editor) return;
    const current = editor.getHTML();
    const norm = value || '';
    if (norm !== current && !(norm === '' && current === '<p></p>')) {
      editor.commands.setContent(norm, false);
    }
  }, [value, editor]);

  if (!editor) return null;

  const setLink = () => {
    const prev = editor.getAttributes('link').href || '';
    const url = window.prompt('Enter URL (https://...)', prev);
    if (url === null) return;
    if (url.trim() === '') {
      editor.chain().focus().extendMarkRange('link').unsetLink().run();
      return;
    }
    editor.chain().focus().extendMarkRange('link').setLink({ href: url.trim() }).run();
  };

  const btnCls = (active) =>
    `p-1.5 rounded-lg text-xs cursor-pointer transition ${
      active ? 'bg-orange-600 text-white' : 'text-slate-600 hover:bg-slate-200/70'
    }`;

  return (
    <div className="border border-slate-300 rounded-xl overflow-hidden bg-white focus-within:border-orange-500 focus-within:ring-2 focus-within:ring-orange-500/15">
      <div className="flex flex-wrap items-center gap-1 px-2.5 py-2 border-b border-slate-200 bg-slate-50">
        <button type="button" title="Heading 2" onClick={() => editor.chain().focus().toggleHeading({ level: 2 }).run()} className={btnCls(editor.isActive('heading', { level: 2 }))}>
          <Heading2 className="w-3.5 h-3.5" />
        </button>
        <button type="button" title="Heading 3" onClick={() => editor.chain().focus().toggleHeading({ level: 3 }).run()} className={btnCls(editor.isActive('heading', { level: 3 }))}>
          <Heading3 className="w-3.5 h-3.5" />
        </button>
        <span className="w-px h-4 bg-slate-300 mx-1" />
        <button type="button" title="Bold" onClick={() => editor.chain().focus().toggleBold().run()} className={btnCls(editor.isActive('bold'))}>
          <Bold className="w-3.5 h-3.5" />
        </button>
        <button type="button" title="Italic" onClick={() => editor.chain().focus().toggleItalic().run()} className={btnCls(editor.isActive('italic'))}>
          <Italic className="w-3.5 h-3.5" />
        </button>
        <button type="button" title="Underline" onClick={() => editor.chain().focus().toggleUnderline().run()} className={btnCls(editor.isActive('underline'))}>
          <UnderlineIcon className="w-3.5 h-3.5" />
        </button>
        <span className="w-px h-4 bg-slate-300 mx-1" />
        <button type="button" title="Bullet List" onClick={() => editor.chain().focus().toggleBulletList().run()} className={btnCls(editor.isActive('bulletList'))}>
          <List className="w-3.5 h-3.5" />
        </button>
        <button type="button" title="Numbered List" onClick={() => editor.chain().focus().toggleOrderedList().run()} className={btnCls(editor.isActive('orderedList'))}>
          <ListOrdered className="w-3.5 h-3.5" />
        </button>
        <span className="w-px h-4 bg-slate-300 mx-1" />
        <button type="button" title="Insert Link" onClick={setLink} className={btnCls(editor.isActive('link'))}>
          <Link2 className="w-3.5 h-3.5" />
        </button>
        {editor.isActive('link') && (
          <button type="button" title="Remove Link" onClick={() => editor.chain().focus().unsetLink().run()} className={btnCls(false)}>
            <Unlink className="w-3.5 h-3.5" />
          </button>
        )}
      </div>
      <EditorContent editor={editor} />
    </div>
  );
}

export function AnnouncementFormModal({
  open,
  onClose,
  announcement = null,
  categories = [],
  departments = [],
  academicYears = [],
  graduationBatches = [],
  drives = [],
  studentsPicker = [],
  onSaved,
}) {
  const isEdit = Boolean(announcement);

  const [form, setForm] = useState({
    title: '',
    short_description: '',
    content_html: '',
    category: 'General Announcement',
    priority: 'Normal',
    target_audience_type: 'all_students',
    target_departments: [],
    target_academic_years: [],
    target_graduation_batches: [],
    target_drive_id: '',
    target_student_ids: [],
    publish_at: '',
    expiry_at: '',
    is_pinned: false,
    acknowledgement_required: false,
    allow_expired_view: true,
    send_email_notification: false,
  });

  const [queuedFiles, setQueuedFiles] = useState([]);
  const [existingAtts, setExistingAtts] = useState([]);
  const [previewMode, setPreviewMode] = useState(false);
  const [estCount, setEstCount] = useState(null);
  const [estLoading, setEstLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (!open) return;
    setErr('');
    setPreviewMode(false);
    setQueuedFiles([]);
    if (announcement) {
      setForm({
        title: announcement.title || '',
        short_description: announcement.short_description || '',
        content_html: announcement.content_html || '',
        category: announcement.category || 'General Announcement',
        priority: announcement.priority || 'Normal',
        target_audience_type: announcement.target_audience_type || 'all_students',
        target_departments: announcement.target_departments || [],
        target_academic_years: announcement.target_academic_years || [],
        target_graduation_batches: announcement.target_graduation_batches || [],
        target_drive_id: announcement.target_drive_id || '',
        target_student_ids: announcement.target_student_ids || [],
        publish_at: announcement.publish_at ? announcement.publish_at.slice(0, 16) : '',
        expiry_at: announcement.expiry_at ? announcement.expiry_at.slice(0, 16) : '',
        is_pinned: Boolean(announcement.is_pinned),
        acknowledgement_required: Boolean(announcement.acknowledgement_required),
        allow_expired_view: announcement.allow_expired_view !== false,
        send_email_notification: Boolean(announcement.send_email_notification),
      });
      setExistingAtts(announcement.attachments || []);
    } else {
      setForm({
        title: '',
        short_description: '',
        content_html: '',
        category: categories[0] || 'General Announcement',
        priority: 'Normal',
        target_audience_type: 'all_students',
        target_departments: [],
        target_academic_years: [],
        target_graduation_batches: [],
        target_drive_id: '',
        target_student_ids: [],
        publish_at: '',
        expiry_at: '',
        is_pinned: false,
        acknowledgement_required: false,
        allow_expired_view: true,
        send_email_notification: false,
      });
      setExistingAtts([]);
    }
  }, [open, announcement, categories]);

  // Estimate recipient count live whenever target audience settings change
  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setEstLoading(true);
    placementApi
      .estimateAnnouncementAudience({
        target_audience_type: form.target_audience_type,
        target_departments: form.target_departments,
        target_academic_years: form.target_academic_years,
        target_graduation_batches: form.target_graduation_batches,
        target_drive_id: form.target_drive_id,
        target_student_ids: form.target_student_ids,
      })
      .then((res) => {
        if (!cancelled) setEstCount(res?.targeted_count ?? 0);
      })
      .catch(() => {
        if (!cancelled) setEstCount(null);
      })
      .finally(() => {
        if (!cancelled) setEstLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [
    open,
    form.target_audience_type,
    form.target_departments,
    form.target_academic_years,
    form.target_graduation_batches,
    form.target_drive_id,
    form.target_student_ids,
  ]);

  const toggleMulti = (field, val) => {
    setForm((prev) => {
      const list = prev[field] || [];
      return {
        ...prev,
        [field]: list.includes(val) ? list.filter((x) => x !== val) : [...list, val],
      };
    });
  };

  const handleFilePick = (e) => {
    const picked = Array.from(e.target.files || []);
    setQueuedFiles((prev) => [...prev, ...picked]);
    e.target.value = '';
  };

  const handleSubmit = async (publishMode) => {
    setErr('');
    if (!form.title.trim()) return setErr('Announcement Title is required.');
    if (!form.content_html.trim()) return setErr('Full announcement content is required.');
    if (publishMode === 'schedule' && !form.publish_at) {
      return setErr('Select a Publish Date & Time when scheduling.');
    }

    setSaving(true);
    try {
      let saved;
      if (isEdit) {
        saved = await placementApi.updateAnnouncement(announcement.id, {
          ...form,
          publish_at: form.publish_at || null,
          expiry_at: form.expiry_at || null,
        });
        if (publishMode === 'publish_now') {
          saved = await placementApi.publishAnnouncementAction(announcement.id, 'publish_now');
        } else if (publishMode === 'schedule') {
          saved = await placementApi.publishAnnouncementAction(announcement.id, 'schedule', {
            publish_at: form.publish_at,
          });
        }
      } else {
        saved = await placementApi.createAnnouncement({
          ...form,
          publish_mode: publishMode,
          publish_at: form.publish_at || null,
          expiry_at: form.expiry_at || null,
        });
      }

      // Upload queued attachments safely
      for (const file of queuedFiles) {
        saved = await placementApi.uploadAnnouncementAttachment(saved.id, file);
      }

      onSaved?.(saved);
      onClose();
    } catch (ex) {
      setErr(ex.message || 'Unable to save announcement.');
    } finally {
      setSaving(false);
    }
  };

  const handleRemoveExistingAtt = async (attId) => {
    if (!announcement) return;
    try {
      const updated = await placementApi.removeAnnouncementAttachment(announcement.id, attId);
      setExistingAtts(updated.attachments || []);
    } catch (ex) {
      setErr(ex.message || 'Failed to remove attachment.');
    }
  };

  return (
    <LightModal
      open={open}
      onClose={onClose}
      title={isEdit ? 'Edit Announcement' : 'Create New Announcement'}
      subtitle="Compose rich-text placement notices, target eligible student cohorts, and attach supporting files."
    >
      <div className="max-h-[75vh] overflow-y-auto p-5 space-y-5">
        {err && (
          <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" /> {err}
          </div>
        )}

        <div className="flex items-center justify-between gap-3 bg-slate-50 border border-slate-200 rounded-xl px-4 py-2.5">
          <div className="flex items-center gap-2 text-xs text-slate-700">
            <Users className="w-4 h-4 text-orange-600" />
            <span>Estimated Target Audience:</span>
            <strong className="text-slate-900">
              {estLoading ? 'Calculating...' : estCount !== null ? `${estCount} student(s)` : '—'}
            </strong>
          </div>
          <button
            type="button"
            onClick={() => setPreviewMode((p) => !p)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-100 cursor-pointer"
          >
            <Eye className="w-3.5 h-3.5" /> {previewMode ? 'Back to Editor' : 'Preview Announcement'}
          </button>
        </div>

        {previewMode ? (
          <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className={`text-[11px] px-2.5 py-0.5 rounded-full border ${PRIORITY_STYLES[form.priority]}`}>
                {form.priority} Priority
              </span>
              <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-orange-50 text-orange-700 border border-orange-200 font-semibold">
                {form.category}
              </span>
              {form.is_pinned && (
                <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-900 text-white font-semibold inline-flex items-center gap-1">
                  <Pin className="w-3 h-3" /> Pinned
                </span>
              )}
              {form.acknowledgement_required && (
                <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-sky-50 text-sky-700 border border-sky-200 font-semibold">
                  Acknowledgement Required
                </span>
              )}
            </div>
            <h3 className="text-lg font-bold text-slate-900">{form.title || 'Untitled Announcement'}</h3>
            {form.short_description && <p className="text-xs text-slate-600">{form.short_description}</p>}
            <div
              className="prose prose-sm max-w-none border-t border-slate-100 pt-3 text-slate-800 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5"
              dangerouslySetInnerHTML={{ __html: form.content_html || '<p>No content entered yet.</p>' }}
            />
          </div>
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="md:col-span-2">
                <label className="text-xs font-semibold text-slate-700 block mb-1">Announcement Title *</label>
                <input
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  placeholder="e.g., Infosys Campus Drive Pre-Placement Talk & Shortlist"
                  className={INPUT_CLS}
                />
              </div>

              <div className="md:col-span-2">
                <label className="text-xs font-semibold text-slate-700 block mb-1">Short Description</label>
                <input
                  value={form.short_description}
                  onChange={(e) => setForm({ ...form, short_description: e.target.value })}
                  placeholder="Concise summary shown in announcement cards & student notifications..."
                  className={INPUT_CLS}
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-700 block mb-1">Category *</label>
                <select
                  value={form.category}
                  onChange={(e) => setForm({ ...form, category: e.target.value })}
                  className={INPUT_CLS}
                >
                  {categories.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-700 block mb-1">Priority Level *</label>
                <select
                  value={form.priority}
                  onChange={(e) => setForm({ ...form, priority: e.target.value })}
                  className={INPUT_CLS}
                >
                  <option value="Normal">Normal — General Information</option>
                  <option value="Important">Important — Key Placement Update</option>
                  <option value="Urgent">Urgent — Immediate Attention Required</option>
                </select>
              </div>
            </div>

            <div>
              <label className="text-xs font-semibold text-slate-700 block mb-1">Full Announcement Content *</label>
              <AnnouncementRichEditor
                value={form.content_html}
                onChange={(htmlVal) => setForm((prev) => ({ ...prev, content_html: htmlVal }))}
              />
            </div>

            {/* Target Audience Management */}
            <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-slate-700 block mb-1">Target Audience</label>
                  <select
                    value={form.target_audience_type}
                    onChange={(e) => setForm({ ...form, target_audience_type: e.target.value })}
                    className={INPUT_CLS}
                  >
                    {AUDIENCE_OPTIONS.map((o) => (
                      <option key={o.id} value={o.id}>{o.label}</option>
                    ))}
                  </select>
                </div>

                {form.target_audience_type === 'drive_registered' && (
                  <div>
                    <label className="text-xs font-semibold text-slate-700 block mb-1">Select Placement Drive</label>
                    <select
                      value={form.target_drive_id}
                      onChange={(e) => setForm({ ...form, target_drive_id: e.target.value })}
                      className={INPUT_CLS}
                    >
                      <option value="">Choose a Placement Drive...</option>
                      {drives.map((d) => (
                        <option key={d.id} value={d.id}>{d.title}</option>
                      ))}
                    </select>
                  </div>
                )}
              </div>

              {form.target_audience_type === 'departments' && (
                <div>
                  <label className="text-xs font-semibold text-slate-700 block mb-1.5">Select Departments</label>
                  <div className="flex flex-wrap gap-1.5">
                    {departments.map((d) => {
                      const active = form.target_departments.includes(d);
                      return (
                        <button
                          key={d}
                          type="button"
                          onClick={() => toggleMulti('target_departments', d)}
                          className={`px-3 py-1 rounded-full text-xs font-semibold border cursor-pointer ${
                            active ? 'bg-orange-600 text-white border-orange-600' : 'bg-white text-slate-700 border-slate-300'
                          }`}
                        >
                          {d}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {form.target_audience_type === 'academic_years' && (
                <div>
                  <label className="text-xs font-semibold text-slate-700 block mb-1.5">Select Academic Years</label>
                  <div className="flex flex-wrap gap-1.5">
                    {academicYears.map((y) => {
                      const active = form.target_academic_years.includes(y);
                      return (
                        <button
                          key={y}
                          type="button"
                          onClick={() => toggleMulti('target_academic_years', y)}
                          className={`px-3 py-1 rounded-full text-xs font-semibold border cursor-pointer ${
                            active ? 'bg-orange-600 text-white border-orange-600' : 'bg-white text-slate-700 border-slate-300'
                          }`}
                        >
                          {y}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {form.target_audience_type === 'graduation_batches' && (
                <div>
                  <label className="text-xs font-semibold text-slate-700 block mb-1.5">Select Graduation Batches</label>
                  <div className="flex flex-wrap gap-1.5">
                    {graduationBatches.map((b) => {
                      const active = form.target_graduation_batches.includes(b);
                      return (
                        <button
                          key={b}
                          type="button"
                          onClick={() => toggleMulti('target_graduation_batches', b)}
                          className={`px-3 py-1 rounded-full text-xs font-semibold border cursor-pointer ${
                            active ? 'bg-orange-600 text-white border-orange-600' : 'bg-white text-slate-700 border-slate-300'
                          }`}
                        >
                          Batch {b}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {form.target_audience_type === 'selected_students' && (
                <div>
                  <label className="text-xs font-semibold text-slate-700 block mb-1.5">Select Students</label>
                  <div className="max-h-36 overflow-y-auto bg-white border border-slate-300 rounded-xl divide-y divide-slate-100">
                    {studentsPicker.map((s) => {
                      const active = form.target_student_ids.includes(s.student_id);
                      return (
                        <label key={s.student_id} className="flex items-center gap-2 px-3 py-1.5 text-xs cursor-pointer hover:bg-slate-50">
                          <input
                            type="checkbox"
                            checked={active}
                            onChange={() => toggleMulti('target_student_ids', s.student_id)}
                            className="accent-orange-600"
                          />
                          <span>{s.label}</span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            {/* Schedule & Options */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-slate-700 block mb-1">Publish Date & Time (UTC, for Scheduling)</label>
                <input
                  type="datetime-local"
                  value={form.publish_at}
                  onChange={(e) => setForm({ ...form, publish_at: e.target.value })}
                  className={INPUT_CLS}
                />
              </div>
              <div>
                <label className="text-xs font-semibold text-slate-700 block mb-1">Expiry Date & Time (Optional)</label>
                <input
                  type="datetime-local"
                  value={form.expiry_at}
                  onChange={(e) => setForm({ ...form, expiry_at: e.target.value })}
                  className={INPUT_CLS}
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs text-slate-700">
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.acknowledgement_required}
                  onChange={(e) => setForm({ ...form, acknowledgement_required: e.target.checked })}
                  className="accent-orange-600"
                />
                <strong>Acknowledgement Required</strong> (&ldquo;I Acknowledge&rdquo; button)
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.is_pinned}
                  onChange={(e) => setForm({ ...form, is_pinned: e.target.checked })}
                  className="accent-orange-600"
                />
                Pin Announcement to Top
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.allow_expired_view}
                  onChange={(e) => setForm({ ...form, allow_expired_view: e.target.checked })}
                  className="accent-orange-600"
                />
                Allow Students to View After Expiry
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.send_email_notification}
                  onChange={(e) => setForm({ ...form, send_email_notification: e.target.checked })}
                  className="accent-orange-600"
                />
                Send Optional Email Notification (if SMTP configured)
              </label>
            </div>

            {/* Attachments */}
            <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                    <Paperclip className="w-3.5 h-3.5 text-orange-600" /> Supporting Attachments (PDF, DOCX, JPG, PNG • Max 10 MB)
                  </div>
                </div>
                <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white border border-slate-300 text-xs font-semibold text-slate-800 hover:bg-slate-100 cursor-pointer">
                  <Upload className="w-3.5 h-3.5" /> Add Files
                  <input
                    type="file"
                    multiple
                    accept=".pdf,.docx,.jpg,.jpeg,.png"
                    onChange={handleFilePick}
                    className="hidden"
                  />
                </label>
              </div>

              {existingAtts.map((a) => (
                <div key={a.id} className="flex items-center justify-between px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs">
                  <span className="truncate font-medium text-slate-800">{a.filename}</span>
                  <button
                    type="button"
                    onClick={() => handleRemoveExistingAtt(a.id)}
                    className="text-red-600 hover:underline cursor-pointer"
                  >
                    Remove
                  </button>
                </div>
              ))}

              {queuedFiles.map((f, idx) => (
                <div key={`${f.name}-${idx}`} className="flex items-center justify-between px-3 py-1.5 rounded-lg bg-orange-50 border border-orange-200 text-xs">
                  <span className="truncate font-medium text-orange-900">Ready to upload: {f.name}</span>
                  <button
                    type="button"
                    onClick={() => setQueuedFiles((prev) => prev.filter((_, i) => i !== idx))}
                    className="text-red-600 hover:underline cursor-pointer"
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="px-5 py-3.5 border-t border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          onClick={onClose}
          className="px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-xs font-semibold text-slate-700 cursor-pointer"
        >
          Cancel
        </button>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={saving}
            onClick={() => handleSubmit('draft')}
            className="px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-100 text-xs font-semibold text-slate-800 cursor-pointer"
          >
            {isEdit ? 'Save Changes' : 'Save as Draft'}
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => handleSubmit('schedule')}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold cursor-pointer"
          >
            <CalendarClock className="w-3.5 h-3.5" /> Schedule
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => handleSubmit('publish_now')}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer"
          >
            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />} Publish Now
          </button>
        </div>
      </div>
    </LightModal>
  );
}

export function CategoryManagerModal({ open, onClose, categories = [], onUpdated }) {
  const [list, setList] = useState([]);
  const [newCat, setNewCat] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (open) setList(categories);
  }, [open, categories]);

  const addCat = () => {
    const val = newCat.trim();
    if (!val || list.includes(val)) return;
    setList([...list, val]);
    setNewCat('');
  };

  const save = async () => {
    setSaving(true);
    try {
      const res = await placementApi.updateAnnouncementCategories(list);
      onUpdated?.(res.categories || list);
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <LightModal open={open} onClose={onClose} title="Manage Announcement Categories" maxWidth="max-w-lg">
      <div className="p-5 space-y-3">
        <div className="flex gap-2">
          <input
            value={newCat}
            onChange={(e) => setNewCat(e.target.value)}
            placeholder="New category name..."
            className={INPUT_CLS}
          />
          <button
            type="button"
            onClick={addCat}
            className="px-3.5 py-2 rounded-xl bg-orange-600 text-white text-xs font-semibold cursor-pointer shrink-0"
          >
            Add
          </button>
        </div>
        <div className="max-h-60 overflow-y-auto divide-y divide-slate-100 border border-slate-200 rounded-xl">
          {list.map((c) => (
            <div key={c} className="flex items-center justify-between px-3 py-2 text-xs">
              <span className="font-medium text-slate-800">{c}</span>
              <button
                type="button"
                disabled={list.length <= 1}
                onClick={() => setList(list.filter((x) => x !== c))}
                className="text-red-600 hover:underline disabled:opacity-40 cursor-pointer"
              >
                Remove
              </button>
            </div>
          ))}
        </div>
      </div>
      <div className="px-5 py-3 border-t border-slate-200 bg-slate-50 flex justify-end gap-2">
        <button type="button" onClick={onClose} className="px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-xs font-semibold cursor-pointer">Cancel</button>
        <button type="button" disabled={saving} onClick={save} className="px-4 py-2 rounded-xl bg-orange-600 text-white text-xs font-semibold cursor-pointer">
          {saving ? 'Saving...' : 'Save Categories'}
        </button>
      </div>
    </LightModal>
  );
}

export function ExtendExpiryModal({ open, onClose, announcement, onUpdated }) {
  const [expiryAt, setExpiryAt] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (open) {
      setErr('');
      setExpiryAt(announcement?.expiry_at ? announcement.expiry_at.slice(0, 16) : '');
    }
  }, [open, announcement]);

  const submit = async (e) => {
    e.preventDefault();
    if (!expiryAt) return setErr('Select a future expiry date & time.');
    setBusy(true);
    setErr('');
    try {
      const res = await placementApi.publishAnnouncementAction(announcement.id, 'extend_expiry', {
        expiry_at: expiryAt,
      });
      onUpdated?.(res);
      onClose();
    } catch (ex) {
      setErr(ex.message || 'Failed to extend expiry.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <LightModal open={open} onClose={onClose} title="Extend Expiry Date" maxWidth="max-w-md">
      <form onSubmit={submit} className="p-5 space-y-3">
        {err && <p className="text-xs text-red-600">{err}</p>}
        <input
          type="datetime-local"
          value={expiryAt}
          onChange={(e) => setExpiryAt(e.target.value)}
          className={INPUT_CLS}
        />
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-xs font-semibold cursor-pointer">Cancel</button>
          <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-orange-600 text-white text-xs font-semibold cursor-pointer">
            {busy ? 'Saving...' : 'Update Expiry'}
          </button>
        </div>
      </form>
    </LightModal>
  );
}

export function DeleteAnnouncementModal({ open, onClose, announcement, onDeleted }) {
  const [busy, setBusy] = useState(false);

  const handleDelete = async () => {
    if (!announcement) return;
    setBusy(true);
    try {
      await placementApi.deleteAnnouncement(announcement.id);
      onDeleted?.();
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <LightModal open={open} onClose={onClose} title="Delete Announcement" maxWidth="max-w-md">
      <div className="p-5 space-y-3 text-xs text-slate-600">
        <p>
          Permanently delete <strong>{announcement?.title}</strong> along with its read receipts and acknowledgements?
        </p>
      </div>
      <div className="px-5 py-3 border-t border-slate-200 bg-slate-50 flex justify-end gap-2">
        <button type="button" onClick={onClose} className="px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-xs font-semibold cursor-pointer">Cancel</button>
        <button
          type="button"
          disabled={busy}
          onClick={handleDelete}
          className="px-4 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-semibold cursor-pointer"
        >
          {busy ? 'Deleting...' : 'Delete Permanently'}
        </button>
      </div>
    </LightModal>
  );
}
