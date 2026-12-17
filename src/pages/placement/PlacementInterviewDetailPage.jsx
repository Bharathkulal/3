import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  Award,
  Bell,
  Calendar,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Download,
  Edit3,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  Layers,
  Loader2,
  Mail,
  MapPin,
  Phone,
  Plus,
  RefreshCw,
  Search,
  Send,
  SlidersHorizontal,
  Star,
  Trash2,
  UserCheck,
  UserPlus,
  Users,
  Video,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';
import {
  ATTENDANCE_OPTIONS,
  ATTENDANCE_STYLES,
  DeleteInterviewModal,
  EvaluationModal,
  INTERVIEW_STATUS_OPTIONS,
  INTERVIEW_STATUS_STYLES,
  RescheduleInterviewModal,
  RESULT_OPTIONS,
  RESULT_STYLES,
  ScheduleInterviewModal,
} from '../../components/placement/InterviewModals';
import { safeCompanyImageSrc } from '../../components/placement/CompanyModals';
import { safeExternalUrl } from '../../utils/safeUrl';

function InfoTile({ label, value }) {
  return (
    <div className="bg-slate-50 border border-slate-200 rounded-xl p-3">
      <div className="text-[11px] font-medium text-slate-500">{label}</div>
      <div className="text-xs font-bold text-slate-900 mt-0.5 break-words">{value || 'Not specified'}</div>
    </div>
  );
}

export default function PlacementInterviewDetailPage() {
  const { interviewId } = useParams();
  const navigate = useNavigate();

  const [detail, setDetail] = useState(null);
  const [metaLists, setMetaLists] = useState({ companies: [], drives: [], existingInterviewers: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  const [activeTab, setActiveTab] = useState('overview');
  const [editOpen, setEditOpen] = useState(false);
  const [rescheduleOpen, setRescheduleOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [statusOverrideOpen, setStatusOverrideOpen] = useState(false);
  const [overrideStatus, setOverrideStatus] = useState('Scheduled');
  const [overrideReason, setOverrideReason] = useState('');
  const [busyAction, setBusyAction] = useState('');

  // Participants Tab
  const [addPartOpen, setAddPartOpen] = useState(false);
  const [poolSearch, setPoolSearch] = useState('');
  const [selectedPoolIds, setSelectedPoolIds] = useState([]);
  const [partSearch, setPartSearch] = useState('');

  // Panel Tab
  const [panelForm, setPanelForm] = useState({
    name: '',
    designation: '',
    company: '',
    email: '',
    phone: '',
  });
  const [panelBusy, setPanelBusy] = useState(false);

  // Attendance Tab
  const [attSelectedIds, setAttSelectedIds] = useState([]);
  const [bulkAttStatus, setBulkAttStatus] = useState('Present');
  const [bulkAttRemarks, setBulkAttRemarks] = useState('');
  const [attDrafts, setAttDrafts] = useState({});
  const [attBusySid, setAttBusySid] = useState('');

  // Evaluation Tab
  const [evalTargetStudent, setEvalTargetStudent] = useState(null);

  // Results Tab
  const [resDrafts, setResDrafts] = useState({});
  const [publishFeedback, setPublishFeedback] = useState(false);
  const [notifyPublish, setNotifyPublish] = useState(true);
  const [resBusy, setResBusy] = useState(false);

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 3500);
  };

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await placementApi.getInterviewDetail(interviewId);
      setDetail(res);
      setOverrideStatus(res.status || 'Scheduled');
      setPublishFeedback(Boolean(res.feedback_published_to_students));

      const attMap = {};
      const resMap = {};
      (res.participants || []).forEach((p) => {
        attMap[p.student_id] = {
          status: p.attendance_status || 'Pending',
          remarks: p.attendance_remarks || '',
        };
        resMap[p.student_id] = {
          result_status: p.result_status || 'Pending Evaluation',
          remarks: p.result_remarks || '',
        };
      });
      setAttDrafts(attMap);
      setResDrafts(resMap);
    } catch (err) {
      setError(err.message || 'Unable to load interview workspace');
    } finally {
      setLoading(false);
    }
  }, [interviewId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  useEffect(() => {
    placementApi
      .getInterviews({ page: 1, page_size: 1 })
      .then((res) => {
        setMetaLists({
          companies: res?.companies || [],
          drives: res?.drives || [],
          existingInterviewers: res?.existing_interviewers || [],
        });
      })
      .catch(() => {});
  }, []);

  const filteredParticipants = useMemo(() => {
    const list = detail?.participants || [];
    const q = partSearch.trim().toLowerCase();
    if (!q) return list;
    return list.filter((p) =>
      `${p.full_name} ${p.usn} ${p.department} ${p.email}`.toLowerCase().includes(q)
    );
  }, [detail, partSearch]);

  const availablePool = useMemo(() => {
    const list = (detail?.candidate_pool || []).filter((c) => !c.already_assigned);
    const q = poolSearch.trim().toLowerCase();
    if (!q) return list;
    return list.filter((c) =>
      `${c.full_name} ${c.usn} ${c.department} ${c.email}`.toLowerCase().includes(q)
    );
  }, [detail, poolSearch]);

  const evalsByStudent = useMemo(() => {
    const map = {};
    (detail?.evaluations || []).forEach((e) => {
      if (!map[e.student_id]) map[e.student_id] = [];
      map[e.student_id].push(e);
    });
    return map;
  }, [detail]);

  const handleSendReminder = async () => {
    setBusyAction('notify');
    try {
      await placementApi.sendInterviewReminders(interviewId);
      showToast('Reminder notifications dispatched to participants.');
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Failed to send reminders');
    } finally {
      setBusyAction('');
    }
  };

  const handleOverrideStatus = async (e) => {
    e.preventDefault();
    setBusyAction('status');
    try {
      await placementApi.overrideInterviewStatus(interviewId, overrideStatus, overrideReason, true);
      setStatusOverrideOpen(false);
      setOverrideReason('');
      showToast(`Interview status updated to ${overrideStatus}.`);
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Status update failed');
    } finally {
      setBusyAction('');
    }
  };

  const handleAddParticipants = async () => {
    if (selectedPoolIds.length === 0) return;
    setBusyAction('addPart');
    try {
      await placementApi.addInterviewParticipants(interviewId, selectedPoolIds, true);
      setSelectedPoolIds([]);
      setAddPartOpen(false);
      showToast('Selected students assigned to interview.');
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Failed to assign students (check schedule overlap)');
    } finally {
      setBusyAction('');
    }
  };

  const handleRemoveParticipant = async (sid, name) => {
    if (!window.confirm(`Remove ${name} from this interview?`)) return;
    try {
      await placementApi.removeInterviewParticipant(interviewId, sid);
      showToast(`${name} removed from interview.`);
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Remove failed');
    }
  };

  const handleAddPanelMember = async (e) => {
    e.preventDefault();
    if (!panelForm.name.trim()) return;
    setPanelBusy(true);
    try {
      await placementApi.addInterviewPanelMember(interviewId, panelForm);
      setPanelForm({ name: '', designation: '', company: detail?.company_name || '', email: '', phone: '' });
      showToast('Interviewer added to panel.');
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Failed to add panel member (check conflict)');
    } finally {
      setPanelBusy(false);
    }
  };

  const handleRemovePanelMember = async (memberId, name) => {
    if (!window.confirm(`Remove ${name} from the interview panel?`)) return;
    try {
      await placementApi.removeInterviewPanelMember(interviewId, memberId);
      showToast('Interviewer removed from panel.');
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Failed to remove interviewer');
    }
  };

  const handleSaveSingleAttendance = async (sid) => {
    const draft = attDrafts[sid];
    if (!draft) return;
    setAttBusySid(sid);
    try {
      await placementApi.markSingleAttendance(interviewId, sid, draft.status, draft.remarks);
      showToast('Attendance updated.');
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Attendance update failed');
    } finally {
      setAttBusySid('');
    }
  };

  const handleBulkAttendance = async () => {
    if (attSelectedIds.length === 0) return;
    setBusyAction('bulkAtt');
    try {
      await placementApi.markBulkAttendance(interviewId, attSelectedIds, bulkAttStatus, bulkAttRemarks);
      setAttSelectedIds([]);
      setBulkAttRemarks('');
      showToast(`Attendance updated for ${attSelectedIds.length} candidates.`);
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Bulk attendance update failed');
    } finally {
      setBusyAction('');
    }
  };

  const handleSaveSingleResult = async (sid) => {
    const draft = resDrafts[sid];
    if (!draft) return;
    setResBusy(true);
    try {
      await placementApi.updateSingleInterviewResult(interviewId, sid, draft.result_status, draft.remarks);
      showToast('Candidate result saved.');
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Failed to save result');
    } finally {
      setResBusy(false);
    }
  };

  const handleSaveAllResults = async () => {
    const entries = Object.entries(resDrafts).map(([student_id, val]) => ({
      student_id,
      result_status: val.result_status,
      remarks: val.remarks || '',
    }));
    if (entries.length === 0) return;
    setResBusy(true);
    try {
      await placementApi.saveInterviewResultsBatch(interviewId, entries);
      showToast('All candidate interview results saved.');
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Batch save failed');
    } finally {
      setResBusy(false);
    }
  };

  const handlePublishResults = async () => {
    setResBusy(true);
    try {
      await placementApi.publishInterviewResults(interviewId, publishFeedback, notifyPublish);
      showToast('Interview results published cleanly.');
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Publish failed');
    } finally {
      setResBusy(false);
    }
  };

  if (loading && !detail) {
    return (
      <div className="space-y-4">
        <div className="h-28 rounded-2xl bg-white border border-slate-200 animate-pulse" />
        <div className="h-80 rounded-2xl bg-white border border-slate-200 animate-pulse" />
      </div>
    );
  }

  if (error && !detail) {
    return (
      <div className="bg-white border border-red-200 rounded-2xl p-8 text-center space-y-3">
        <AlertCircle className="w-8 h-8 text-red-600 mx-auto" />
        <p className="text-sm font-bold text-slate-900">{error}</p>
        <div className="flex justify-center gap-2">
          <button
            type="button"
            onClick={() => navigate('/placement/interviews')}
            className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-semibold cursor-pointer"
          >
            Back to Interviews
          </button>
          <button
            type="button"
            onClick={loadDetail}
            className="px-4 py-2 rounded-xl bg-orange-600 text-white text-xs font-semibold cursor-pointer"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  if (!detail) return null;

  const logoSrc = safeCompanyImageSrc(detail.company_logo);
  const meetingHref = safeExternalUrl(detail.meeting_link);

  return (
    <div className="space-y-6">
      {toast && (
        <div className="fixed bottom-5 right-5 z-50 bg-slate-900 text-white px-4 py-2.5 rounded-xl text-xs font-semibold shadow-lg flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-orange-400" /> {toast}
        </div>
      )}

      {/* Top Back + Header Card */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => navigate('/placement/interviews')}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900 cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Interview Management
          </button>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={loadDetail}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
            </button>
            <button
              type="button"
              onClick={() => setEditOpen(true)}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <Edit3 className="w-3.5 h-3.5" /> Edit
            </button>
            <button
              type="button"
              onClick={() => setRescheduleOpen(true)}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-amber-300 bg-amber-50 text-xs font-semibold text-amber-800 hover:bg-amber-100 cursor-pointer"
            >
              <CalendarClock className="w-3.5 h-3.5" /> Reschedule
            </button>
            <button
              type="button"
              disabled={busyAction === 'notify'}
              onClick={handleSendReminder}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <Bell className="w-3.5 h-3.5" /> Send Reminder
            </button>
            <button
              type="button"
              onClick={() => setStatusOverrideOpen(true)}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <SlidersHorizontal className="w-3.5 h-3.5" /> Override Status
            </button>
            <button
              type="button"
              onClick={() => setDeleteOpen(true)}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-red-200 bg-red-50 text-xs font-semibold text-red-700 hover:bg-red-100 cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" /> Delete
            </button>
          </div>
        </div>

        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pt-2 border-t border-slate-100">
          <div className="flex items-start gap-3.5">
            {logoSrc ? (
              <img src={logoSrc} alt="" className="w-12 h-12 rounded-2xl object-cover border border-slate-200 shrink-0" />
            ) : (
              <div className="w-12 h-12 rounded-2xl bg-orange-50 border border-orange-200 flex items-center justify-center text-orange-600 font-bold text-lg shrink-0">
                {(detail.company_name || 'C').charAt(0).toUpperCase()}
              </div>
            )}
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-bold text-slate-900">{detail.interview_title}</h1>
                <span
                  className={`text-[11px] px-2.5 py-0.5 rounded-full border ${
                    INTERVIEW_STATUS_STYLES[detail.status] || INTERVIEW_STATUS_STYLES.Draft
                  }`}
                >
                  {detail.status}
                </span>
                {detail.results_published && (
                  <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                    Results Published
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-600 mt-1">
                <strong>{detail.company_name}</strong> • {detail.job_role} • {detail.interview_round} ({detail.interview_type})
              </p>
              <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500 mt-2">
                <span className="inline-flex items-center gap-1">
                  <Calendar className="w-3.5 h-3.5 text-orange-600" /> {detail.interview_date}
                </span>
                <span className="inline-flex items-center gap-1">
                  <Clock className="w-3.5 h-3.5 text-orange-600" /> {detail.start_time} – {detail.end_time}
                </span>
                <span className="inline-flex items-center gap-1">
                  {detail.interview_mode === 'Online' ? (
                    <Video className="w-3.5 h-3.5 text-sky-600" />
                  ) : (
                    <MapPin className="w-3.5 h-3.5 text-emerald-600" />
                  )}
                  {detail.interview_mode}
                  {detail.interview_venue ? ` — ${detail.interview_venue}` : ''}
                </span>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-4 gap-2 shrink-0 text-center">
            <div className="px-3 py-2 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-lg font-bold text-slate-900">{detail.students_count}</div>
              <div className="text-[10px] text-slate-500">Assigned</div>
            </div>
            <div className="px-3 py-2 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-lg font-bold text-emerald-700">{detail.attendance_percentage}%</div>
              <div className="text-[10px] text-slate-500">Attendance</div>
            </div>
            <div className="px-3 py-2 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-lg font-bold text-orange-600">{detail.evaluated_count}</div>
              <div className="text-[10px] text-slate-500">Evaluated</div>
            </div>
            <div className="px-3 py-2 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-lg font-bold text-sky-700">{detail.selected_count + detail.next_round_count}</div>
              <div className="text-[10px] text-slate-500">Qualified</div>
            </div>
          </div>
        </div>
      </div>

      {/* 7 Workspace Tabs */}
      <div className="flex items-center gap-1.5 overflow-x-auto bg-white border border-slate-200 rounded-2xl p-1.5">
        {[
          { id: 'overview', label: '1. Overview', icon: Layers },
          { id: 'participants', label: `2. Participants (${detail.participants?.length || 0})`, icon: Users },
          { id: 'panel', label: `3. Panel (${detail.panel_members?.length || 0})`, icon: UserCheck },
          { id: 'attendance', label: '4. Attendance', icon: ClipboardCheck },
          { id: 'evaluation', label: `5. Evaluation (${detail.evaluations?.length || 0})`, icon: Star },
          { id: 'results', label: '6. Results & Publish', icon: Award },
          { id: 'activity', label: '7. Activity History', icon: Activity },
        ].map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition cursor-pointer ${
                active ? 'bg-orange-600 text-white shadow-sm' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <Icon className="w-3.5 h-3.5" /> {t.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: OVERVIEW */}
      {activeTab === 'overview' && (
        <motion.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
            <h2 className="text-sm font-bold text-slate-900">Interview Overview & Logistics</h2>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              <InfoTile label="Company" value={detail.company_name} />
              <InfoTile label="Job Role" value={detail.job_role} />
              <InfoTile label="Interview Type" value={detail.interview_type} />
              <InfoTile label="Round" value={detail.interview_round} />
              <InfoTile label="Date & Time" value={`${detail.interview_date} (${detail.start_time} - ${detail.end_time})`} />
              <InfoTile label="Mode & Venue" value={`${detail.interview_mode}${detail.interview_venue ? ` • ${detail.interview_venue}` : ''}`} />
            </div>

            {detail.drive_id && (
              <div className="p-3.5 rounded-xl bg-orange-50 border border-orange-200 flex items-center justify-between">
                <div>
                  <p className="text-[11px] font-semibold text-orange-800">Linked Placement Drive</p>
                  <p className="text-xs font-bold text-slate-900">{detail.drive_title || detail.drive_id}</p>
                </div>
                <button
                  type="button"
                  onClick={() => navigate(`/placement/drives/${detail.drive_id}`)}
                  className="px-3 py-1.5 rounded-lg bg-white border border-orange-300 text-xs font-semibold text-orange-700 cursor-pointer"
                >
                  Open Drive
                </button>
              </div>
            )}

            {meetingHref && (
              <div className="p-3.5 rounded-xl bg-sky-50 border border-sky-200 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-[11px] font-semibold text-sky-800">Online Interview Meeting Link</p>
                  <p className="text-xs text-slate-800 truncate">{meetingHref}</p>
                </div>
                <a
                  href={meetingHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-sky-600 text-white text-xs font-semibold shrink-0"
                >
                  Join <ExternalLink className="w-3 h-3" />
                </a>
              </div>
            )}

            <div>
              <h3 className="text-xs font-bold text-slate-800 mb-1">Description</h3>
              <p className="text-xs text-slate-600 whitespace-pre-line bg-slate-50 border border-slate-200 rounded-xl p-3">
                {detail.interview_description || 'No description provided.'}
              </p>
            </div>

            <div>
              <h3 className="text-xs font-bold text-slate-800 mb-1">Instructions for Students</h3>
              <p className="text-xs text-slate-600 whitespace-pre-line bg-slate-50 border border-slate-200 rounded-xl p-3">
                {detail.instructions || 'No special instructions specified.'}
              </p>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
            <h2 className="text-sm font-bold text-slate-900">Quick Progress Summary</h2>
            <div className="space-y-3 text-xs">
              <div>
                <div className="flex justify-between mb-1">
                  <span className="text-slate-600">Attendance Rate</span>
                  <span className="font-bold text-slate-900">{detail.attendance_percentage}%</span>
                </div>
                <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                  <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${Math.min(100, detail.attendance_percentage)}%` }} />
                </div>
              </div>
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1.5">
                <div className="flex justify-between">
                  <span className="text-slate-600">Panel Size</span>
                  <span className="font-bold text-slate-900">{detail.panel_count} Interviewers</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-600">Pending Evaluations</span>
                  <span className="font-bold text-amber-700">{detail.pending_evaluations_count}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-600">Next Round Qualified</span>
                  <span className="font-bold text-sky-700">{detail.next_round_count}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-600">Selected</span>
                  <span className="font-bold text-emerald-700">{detail.selected_count}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-600">Student Feedback Access</span>
                  <span className="font-bold text-slate-900">
                    {detail.feedback_published_to_students ? 'Shared' : 'Private to Officers'}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </motion.div>
      )}

      {/* TAB 2: PARTICIPANTS */}
      {activeTab === 'participants' && (
        <motion.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="relative flex-1 max-w-md">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={partSearch}
                onChange={(e) => setPartSearch(e.target.value)}
                placeholder="Search assigned candidates..."
                className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-xl outline-none focus:border-orange-500"
              />
            </div>
            <button
              type="button"
              onClick={() => setAddPartOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer"
            >
              <UserPlus className="w-3.5 h-3.5" /> {addPartOpen ? 'Hide Candidate Picker' : 'Assign Students'}
            </button>
          </div>

          {addPartOpen && (
            <div className="bg-white border border-orange-200 rounded-2xl p-4 space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Add Students from Candidate Pool</h3>
                  <p className="text-xs text-slate-500">
                    Shortlisted drive applicants appear first. Overlapping interview schedules are blocked automatically.
                  </p>
                </div>
                <button
                  type="button"
                  disabled={selectedPoolIds.length === 0 || busyAction === 'addPart'}
                  onClick={handleAddParticipants}
                  className="px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 disabled:opacity-50 text-white text-xs font-semibold cursor-pointer"
                >
                  Assign Selected ({selectedPoolIds.length})
                </button>
              </div>
              <input
                value={poolSearch}
                onChange={(e) => setPoolSearch(e.target.value)}
                placeholder="Filter available students by name, USN, department..."
                className="w-full px-3 py-2 text-xs border border-slate-300 rounded-xl outline-none"
              />
              <div className="max-h-56 overflow-y-auto divide-y divide-slate-100 border border-slate-200 rounded-xl">
                {availablePool.length === 0 ? (
                  <p className="p-4 text-xs text-slate-500 text-center">No unassigned candidates match your search.</p>
                ) : (
                  availablePool.map((c) => {
                    const checked = selectedPoolIds.includes(c.student_id);
                    return (
                      <label
                        key={c.student_id}
                        className={`flex items-center justify-between px-3 py-2 text-xs cursor-pointer ${
                          checked ? 'bg-orange-50' : 'hover:bg-slate-50'
                        }`}
                      >
                        <div className="flex items-center gap-2.5">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              setSelectedPoolIds((prev) =>
                                prev.includes(c.student_id)
                                  ? prev.filter((id) => id !== c.student_id)
                                  : [...prev, c.student_id]
                              )
                            }
                            className="accent-orange-600"
                          />
                          <div>
                            <span className="font-bold text-slate-900">{c.full_name}</span>{' '}
                            <span className="text-slate-500">
                              ({c.usn || 'No USN'} • {c.department} • CGPA {c.cgpa ?? '—'})
                            </span>
                          </div>
                        </div>
                        {c.is_shortlisted && (
                          <span className="text-[10px] px-2 py-0.5 rounded-full bg-orange-100 text-orange-700 font-semibold">
                            Shortlisted
                          </span>
                        )}
                      </label>
                    );
                  })
                )}
              </div>
            </div>
          )}

          <div className="bg-white border border-slate-200 rounded-2xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                <tr>
                  <th className="px-4 py-3">Student</th>
                  <th className="px-4 py-3">Dept & CGPA</th>
                  <th className="px-4 py-3">Eligibility</th>
                  <th className="px-4 py-3">Resume</th>
                  <th className="px-4 py-3">Attendance</th>
                  <th className="px-4 py-3">Result</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredParticipants.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                      No participants assigned to this interview yet.
                    </td>
                  </tr>
                ) : (
                  filteredParticipants.map((p) => {
                    const rUrl = safeExternalUrl(p.resume_url);
                    return (
                      <tr key={p.id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3">
                          <div className="font-bold text-slate-900">{p.full_name}</div>
                          <div className="text-slate-500">{p.usn || p.email}</div>
                        </td>
                        <td className="px-4 py-3">
                          {p.department || 'General'} • <strong>{p.cgpa ?? '—'}</strong>
                        </td>
                        <td className="px-4 py-3">{p.eligibility_status || 'Verified'}</td>
                        <td className="px-4 py-3">
                          {rUrl ? (
                            <a
                              href={rUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 text-orange-600 font-semibold hover:underline"
                            >
                              {p.resume_title || 'View Resume'} <ExternalLink className="w-3 h-3" />
                            </a>
                          ) : (
                            <span className="text-slate-400">No resume</span>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`text-[10px] px-2.5 py-0.5 rounded-full border ${
                              ATTENDANCE_STYLES[p.attendance_status] || ATTENDANCE_STYLES.Pending
                            }`}
                          >
                            {p.attendance_status}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`text-[10px] px-2.5 py-0.5 rounded-full border ${
                              RESULT_STYLES[p.result_status] || RESULT_STYLES['Pending Evaluation']
                            }`}
                          >
                            {p.result_status}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap space-x-2">
                          <button
                            type="button"
                            onClick={() => navigate(`/placement/students/${p.student_id}`)}
                            className="text-slate-700 font-semibold hover:underline cursor-pointer"
                          >
                            Profile
                          </button>
                          <button
                            type="button"
                            onClick={() => handleRemoveParticipant(p.student_id, p.full_name)}
                            className="text-red-600 font-semibold hover:underline cursor-pointer"
                          >
                            Remove
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </motion.div>
      )}

      {/* TAB 3: INTERVIEW PANEL */}
      {activeTab === 'panel' && (
        <motion.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
            <h2 className="text-sm font-bold text-slate-900">Assigned Interview Panel</h2>
            {(detail.panel_members || []).length === 0 ? (
              <p className="text-xs text-slate-500 py-8 text-center">No interviewers added to this panel yet.</p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {detail.panel_members.map((m) => (
                  <div key={m.id} className="p-4 rounded-xl bg-slate-50 border border-slate-200 flex items-start justify-between gap-2">
                    <div className="space-y-1 min-w-0">
                      <p className="text-sm font-bold text-slate-900 truncate">{m.name}</p>
                      <p className="text-xs text-slate-600 truncate">
                        {m.designation || 'Interviewer'} {m.company ? `• ${m.company}` : ''}
                      </p>
                      {m.email && (
                        <p className="text-[11px] text-slate-500 flex items-center gap-1 truncate">
                          <Mail className="w-3 h-3" /> {m.email}
                        </p>
                      )}
                      {m.phone && (
                        <p className="text-[11px] text-slate-500 flex items-center gap-1">
                          <Phone className="w-3 h-3" /> {m.phone}
                        </p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => handleRemovePanelMember(m.id, m.name)}
                      className="p-1.5 rounded-lg hover:bg-red-50 text-red-600 cursor-pointer"
                      title="Remove Interviewer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <form onSubmit={handleAddPanelMember} className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
            <h2 className="text-sm font-bold text-slate-900">Add Interviewer</h2>
            <input
              required
              value={panelForm.name}
              onChange={(e) => setPanelForm({ ...panelForm, name: e.target.value })}
              placeholder="Interviewer Full Name *"
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-xl outline-none focus:border-orange-500"
            />
            <input
              value={panelForm.designation}
              onChange={(e) => setPanelForm({ ...panelForm, designation: e.target.value })}
              placeholder="Designation (e.g. Senior Engineering Manager)"
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-xl outline-none focus:border-orange-500"
            />
            <input
              value={panelForm.company}
              onChange={(e) => setPanelForm({ ...panelForm, company: e.target.value })}
              placeholder="Company"
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-xl outline-none focus:border-orange-500"
            />
            <input
              type="email"
              value={panelForm.email}
              onChange={(e) => setPanelForm({ ...panelForm, email: e.target.value })}
              placeholder="Email Address"
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-xl outline-none focus:border-orange-500"
            />
            <input
              value={panelForm.phone}
              onChange={(e) => setPanelForm({ ...panelForm, phone: e.target.value })}
              placeholder="Contact Number"
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-xl outline-none focus:border-orange-500"
            />
            <button
              type="submit"
              disabled={panelBusy}
              className="w-full inline-flex items-center justify-center gap-1.5 py-2.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer"
            >
              {panelBusy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />} Add to Panel
            </button>
          </form>
        </motion.div>
      )}

      {/* TAB 4: ATTENDANCE */}
      {activeTab === 'attendance' && (
        <motion.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-bold text-slate-700">
                Selected ({attSelectedIds.length}):
              </span>
              <select
                value={bulkAttStatus}
                onChange={(e) => setBulkAttStatus(e.target.value)}
                className="px-3 py-1.5 text-xs bg-white border border-slate-300 rounded-xl outline-none"
              >
                {ATTENDANCE_OPTIONS.filter((o) => o !== 'Pending').map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
              </select>
              <input
                value={bulkAttRemarks}
                onChange={(e) => setBulkAttRemarks(e.target.value)}
                placeholder="Bulk remarks (optional)"
                className="px-3 py-1.5 text-xs border border-slate-300 rounded-xl outline-none"
              />
              <button
                type="button"
                disabled={attSelectedIds.length === 0 || busyAction === 'bulkAtt'}
                onClick={handleBulkAttendance}
                className="px-3.5 py-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 disabled:opacity-40 text-white text-xs font-semibold cursor-pointer"
              >
                Apply Bulk Attendance
              </button>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => placementApi.exportInterviewAttendance(interviewId, 'csv')}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" /> CSV
              </button>
              <button
                type="button"
                onClick={() => placementApi.exportInterviewAttendance(interviewId, 'xlsx')}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer"
              >
                <FileSpreadsheet className="w-3.5 h-3.5" /> Excel
              </button>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-2xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                <tr>
                  <th className="px-4 py-3 w-10">
                    <input
                      type="checkbox"
                      checked={
                        (detail.participants?.length || 0) > 0 &&
                        attSelectedIds.length === detail.participants.length
                      }
                      onChange={(e) =>
                        setAttSelectedIds(
                          e.target.checked ? detail.participants.map((p) => p.student_id) : []
                        )
                      }
                      className="accent-orange-600"
                    />
                  </th>
                  <th className="px-4 py-3">Student</th>
                  <th className="px-4 py-3">Department</th>
                  <th className="px-4 py-3">Attendance Status</th>
                  <th className="px-4 py-3">Remarks</th>
                  <th className="px-4 py-3 text-right">Save</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(detail.participants || []).map((p) => {
                  const d = attDrafts[p.student_id] || {
                    status: p.attendance_status || 'Pending',
                    remarks: p.attendance_remarks || '',
                  };
                  return (
                    <tr key={p.id}>
                      <td className="px-4 py-3">
                        <input
                          type="checkbox"
                          checked={attSelectedIds.includes(p.student_id)}
                          onChange={() =>
                            setAttSelectedIds((prev) =>
                              prev.includes(p.student_id)
                                ? prev.filter((x) => x !== p.student_id)
                                : [...prev, p.student_id]
                            )
                          }
                          className="accent-orange-600"
                        />
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-bold text-slate-900">{p.full_name}</div>
                        <div className="text-slate-500">{p.usn}</div>
                      </td>
                      <td className="px-4 py-3">{p.department}</td>
                      <td className="px-4 py-3">
                        <select
                          value={d.status}
                          onChange={(e) =>
                            setAttDrafts((prev) => ({
                              ...prev,
                              [p.student_id]: { ...d, status: e.target.value },
                            }))
                          }
                          className="px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-lg outline-none"
                        >
                          {ATTENDANCE_OPTIONS.map((opt) => (
                            <option key={opt} value={opt}>
                              {opt}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-4 py-3">
                        <input
                          value={d.remarks}
                          onChange={(e) =>
                            setAttDrafts((prev) => ({
                              ...prev,
                              [p.student_id]: { ...d, remarks: e.target.value },
                            }))
                          }
                          placeholder="Attendance note..."
                          className="w-full px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg outline-none"
                        />
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          disabled={attBusySid === p.student_id}
                          onClick={() => handleSaveSingleAttendance(p.student_id)}
                          className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-orange-600 text-white text-[11px] font-semibold cursor-pointer"
                        >
                          {attBusySid === p.student_id ? 'Saving...' : 'Save'}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {(detail.attendance_history || []).length > 0 && (
            <div className="bg-white border border-slate-200 rounded-2xl p-4">
              <h3 className="text-xs font-bold text-slate-900 mb-2">Attendance Audit History</h3>
              <div className="space-y-1.5 max-h-48 overflow-y-auto text-xs">
                {detail.attendance_history.map((h, i) => (
                  <div key={i} className="flex justify-between text-slate-600 border-b border-slate-100 pb-1">
                    <span>
                      <strong>{h.student_name}</strong> marked <strong>{h.status}</strong>
                      {h.remarks ? ` — ${h.remarks}` : ''}
                    </span>
                    <span className="text-[11px] text-slate-400">
                      {h.actor} • {h.timestamp?.slice(0, 16).replace('T', ' ')}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </motion.div>
      )}

      {/* TAB 5: EVALUATION */}
      {activeTab === 'evaluation' && (
        <motion.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          {(detail.participants || []).length === 0 ? (
            <div className="bg-white border border-slate-200 rounded-2xl p-8 text-center text-sm text-slate-500">
              Assign candidates to begin submitting interviewer evaluations.
            </div>
          ) : (
            detail.participants.map((p) => {
              const evals = evalsByStudent[p.student_id] || [];
              return (
                <div key={p.id} className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-slate-100">
                    <div>
                      <h3 className="text-sm font-bold text-slate-900">
                        {p.full_name}{' '}
                        <span className="text-xs font-normal text-slate-500">
                          ({p.usn || 'No USN'} • {p.department})
                        </span>
                      </h3>
                      <p className="text-xs text-slate-600 mt-0.5">
                        Evaluations submitted: <strong>{evals.length}</strong> • Average Score:{' '}
                        <strong className="text-orange-600">
                          {p.average_score != null ? `${p.average_score} / 5` : 'Pending'}
                        </strong>
                        {p.final_recommendation ? ` • Consensus: ${p.final_recommendation}` : ''}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setEvalTargetStudent(p)}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer"
                    >
                      <Star className="w-3.5 h-3.5" /> Add Interviewer Evaluation
                    </button>
                  </div>

                  {evals.length === 0 ? (
                    <p className="text-xs text-slate-500">No interviewer feedback recorded yet for this student.</p>
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {evals.map((ev) => (
                        <div key={ev.id} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs">
                          <div className="flex items-center justify-between">
                            <div>
                              <p className="font-bold text-slate-900">{ev.interviewer_name}</p>
                              <p className="text-[11px] text-slate-500">{ev.interviewer_email}</p>
                            </div>
                            <div className="text-right">
                              <span className="text-sm font-bold text-orange-600">{ev.average_score} / 5</span>
                              <p className="text-[10px] font-semibold text-slate-700">{ev.final_recommendation}</p>
                            </div>
                          </div>
                          <div className="grid grid-cols-4 gap-1.5 text-[10px] bg-white p-2 rounded-lg border border-slate-200">
                            <span>Tech: <strong>{ev.technical_knowledge}</strong></span>
                            <span>Comm: <strong>{ev.communication_skills}</strong></span>
                            <span>Prob: <strong>{ev.problem_solving_skills}</strong></span>
                            <span>Code: <strong>{ev.programming_skills}</strong></span>
                            <span>Conf: <strong>{ev.confidence}</strong></span>
                            <span>Subj: <strong>{ev.subject_knowledge}</strong></span>
                            <span>Overall: <strong>{ev.overall_performance}</strong></span>
                          </div>
                          {ev.strengths && <p className="text-slate-700"><strong>Strengths:</strong> {ev.strengths}</p>}
                          {ev.weaknesses && <p className="text-slate-700"><strong>Weaknesses:</strong> {ev.weaknesses}</p>}
                          {ev.improvement_suggestions && (
                            <p className="text-slate-700"><strong>Suggestions:</strong> {ev.improvement_suggestions}</p>
                          )}
                          {ev.interviewer_comments && (
                            <p className="text-slate-700"><strong>Comments:</strong> {ev.interviewer_comments}</p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </motion.div>
      )}

      {/* TAB 6: RESULTS & PUBLISH */}
      {activeTab === 'results' && (
        <motion.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-col xl:flex-row xl:items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-4">
              <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={publishFeedback}
                  onChange={(e) => setPublishFeedback(e.target.checked)}
                  className="accent-orange-600"
                />
                Share interviewer feedback publicly with students
              </label>
              <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={notifyPublish}
                  onChange={(e) => setNotifyPublish(e.target.checked)}
                  className="accent-orange-600"
                />
                Send notifications upon publishing
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => placementApi.exportInterviewResults(interviewId, 'csv')}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" /> CSV
              </button>
              <button
                type="button"
                onClick={() => placementApi.exportInterviewResults(interviewId, 'xlsx')}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer"
              >
                <FileSpreadsheet className="w-3.5 h-3.5" /> Excel
              </button>
              <button
                type="button"
                disabled={resBusy}
                onClick={handleSaveAllResults}
                className="px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-800 cursor-pointer"
              >
                Save All Outcomes
              </button>
              <button
                type="button"
                disabled={resBusy}
                onClick={handlePublishResults}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold cursor-pointer"
              >
                <Send className="w-3.5 h-3.5" /> Publish Results
              </button>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-2xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                <tr>
                  <th className="px-4 py-3">Student</th>
                  <th className="px-4 py-3">Attendance</th>
                  <th className="px-4 py-3">Avg Eval</th>
                  <th className="px-4 py-3">Recommendation</th>
                  <th className="px-4 py-3">Result Status</th>
                  <th className="px-4 py-3">Remarks</th>
                  <th className="px-4 py-3 text-right">Save</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(detail.participants || []).map((p) => {
                  const d = resDrafts[p.student_id] || {
                    result_status: p.result_status || 'Pending Evaluation',
                    remarks: p.result_remarks || '',
                  };
                  return (
                    <tr key={p.id}>
                      <td className="px-4 py-3">
                        <div className="font-bold text-slate-900">{p.full_name}</div>
                        <div className="text-slate-500">{p.usn}</div>
                      </td>
                      <td className="px-4 py-3">{p.attendance_status}</td>
                      <td className="px-4 py-3 font-bold text-orange-600">
                        {p.average_score != null ? `${p.average_score} / 5` : '—'}
                      </td>
                      <td className="px-4 py-3">{p.final_recommendation || '—'}</td>
                      <td className="px-4 py-3">
                        <select
                          value={d.result_status}
                          onChange={(e) =>
                            setResDrafts((prev) => ({
                              ...prev,
                              [p.student_id]: { ...d, result_status: e.target.value },
                            }))
                          }
                          className="px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-lg outline-none"
                        >
                          {RESULT_OPTIONS.map((opt) => (
                            <option key={opt} value={opt}>
                              {opt}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-4 py-3">
                        <input
                          value={d.remarks}
                          onChange={(e) =>
                            setResDrafts((prev) => ({
                              ...prev,
                              [p.student_id]: { ...d, remarks: e.target.value },
                            }))
                          }
                          placeholder="Round remarks..."
                          className="w-full px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg outline-none"
                        />
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          disabled={resBusy}
                          onClick={() => handleSaveSingleResult(p.student_id)}
                          className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-orange-600 text-white text-[11px] font-semibold cursor-pointer"
                        >
                          Save
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </motion.div>
      )}

      {/* TAB 7: ACTIVITY HISTORY */}
      {activeTab === 'activity' && (
        <motion.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="bg-white border border-slate-200 rounded-2xl p-5">
          <h2 className="text-sm font-bold text-slate-900 mb-3">Interview Activity Audit Log</h2>
          {(detail.activity_history || []).length === 0 ? (
            <p className="text-xs text-slate-500 py-8 text-center">No activity logged yet.</p>
          ) : (
            <div className="space-y-3">
              {detail.activity_history.map((a) => (
                <div key={a.id} className="flex items-start gap-3 text-xs border-b border-slate-100 pb-3 last:border-0">
                  <span className="w-2.5 h-2.5 rounded-full bg-orange-600 mt-1 shrink-0" />
                  <div>
                    <p className="font-bold text-slate-900">{a.action}</p>
                    {a.detail && <p className="text-slate-600 mt-0.5">{a.detail}</p>}
                    <p className="text-[11px] text-slate-400 mt-1">
                      {a.actor} • {a.timestamp?.slice(0, 19).replace('T', ' ')}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </motion.div>
      )}

      {/* Status Override Inline Modal */}
      {statusOverrideOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50">
          <form onSubmit={handleOverrideStatus} className="bg-white border border-slate-200 rounded-2xl p-5 max-w-md w-full space-y-3 shadow-xl">
            <h3 className="text-sm font-bold text-slate-900">Override Interview Status</h3>
            <select
              value={overrideStatus}
              onChange={(e) => setOverrideStatus(e.target.value)}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl outline-none"
            >
              {INTERVIEW_STATUS_OPTIONS.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
            <textarea
              rows={2}
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              placeholder="Reason for manual status change..."
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-xl outline-none"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setStatusOverrideOpen(false)}
                className="px-3.5 py-2 rounded-xl border border-slate-200 text-xs font-semibold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busyAction === 'status'}
                className="px-4 py-2 rounded-xl bg-orange-600 text-white text-xs font-semibold cursor-pointer"
              >
                Update Status
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Existing Modals */}
      <ScheduleInterviewModal
        open={editOpen}
        onClose={() => setEditOpen(false)}
        interview={detail}
        companies={metaLists.companies}
        drives={metaLists.drives}
        existingInterviewers={metaLists.existingInterviewers}
        onSaved={() => {
          showToast('Interview updated.');
          loadDetail();
        }}
      />

      <RescheduleInterviewModal
        open={rescheduleOpen}
        onClose={() => setRescheduleOpen(false)}
        interview={detail}
        onUpdated={() => {
          showToast('Interview rescheduled and students notified.');
          loadDetail();
        }}
      />

      <EvaluationModal
        open={Boolean(evalTargetStudent)}
        onClose={() => setEvalTargetStudent(null)}
        interviewId={interviewId}
        student={evalTargetStudent}
        panelMembers={detail.panel_members || []}
        onSubmitted={() => {
          showToast('Candidate evaluation saved.');
          loadDetail();
        }}
      />

      <DeleteInterviewModal
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        interview={detail}
        onDeleted={() => navigate('/placement/interviews')}
      />
    </div>
  );
}
