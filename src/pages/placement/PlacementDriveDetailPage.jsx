import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  Award,
  Bell,
  Building2,
  Calendar,
  CalendarRange,
  CheckCircle2,
  Copy,
  Download,
  Edit3,
  ExternalLink,
  FileText,
  Globe,
  GraduationCap,
  Layers,
  Loader2,
  MapPin,
  Plus,
  RefreshCw,
  Search,
  Send,
  SlidersHorizontal,
  Trash2,
  UserCheck,
  Users,
} from 'lucide-react';
import { placementApi } from '../../services/placementApi';
import DriveWizardModal from '../../components/placement/DriveWizardModal';
import {
  DeleteDriveModal,
  DRIVE_APPLICANT_STYLES,
  DRIVE_ELIGIBILITY_STYLES,
  DRIVE_STATUS_STYLES,
  DriveStatusModal,
  RoundFormModal,
  SingleResultModal,
} from '../../components/placement/DriveModals';
import { safeCompanyImageSrc } from '../../components/placement/CompanyModals';
import { safeExternalUrl } from '../../utils/safeUrl';

function InfoCard({ label, value }) {
  return (
    <div className="bg-slate-50 border border-slate-200 rounded-xl p-3">
      <div className="text-[11px] text-slate-500 font-medium">{label}</div>
      <div className="text-xs font-bold text-slate-900 mt-0.5 break-words">{value || 'Not specified'}</div>
    </div>
  );
}

export default function PlacementDriveDetailPage() {
  const { driveId } = useParams();
  const navigate = useNavigate();

  const [drive, setDrive] = useState(null);
  const [companies, setCompanies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  const [activeTab, setActiveTab] = useState('overview');
  const [wizardOpen, setWizardOpen] = useState(false);
  const [statusModalOpen, setStatusModalOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);

  // Applicants tab state
  const [appSearch, setAppSearch] = useState('');
  const [appEligFilter, setAppEligFilter] = useState('all');
  const [appStatusFilter, setAppStatusFilter] = useState('all');
  const [selectedIds, setSelectedIds] = useState([]);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [timelineStudent, setTimelineStudent] = useState(null);

  // Eligibility tab state
  const [eligSearch, setEligSearch] = useState('');
  const [eligFilter, setEligFilter] = useState('all');
  const [regBusySid, setRegBusySid] = useState('');

  // Rounds tab state
  const [selectedRoundId, setSelectedRoundId] = useState('');
  const [roundModalOpen, setRoundModalOpen] = useState(false);
  const [editingRound, setEditingRound] = useState(null);
  const [roundBusy, setRoundBusy] = useState(false);

  // Results tab state
  const [resultCatFilter, setResultCatFilter] = useState('all');
  const [editingResultApp, setEditingResultApp] = useState(null);
  const [publishingResults, setPublishingResults] = useState(false);

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 4000);
  };

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await placementApi.getDriveDetail(driveId);
      setDrive(res);
      if (res.rounds?.length && !selectedRoundId) {
        setSelectedRoundId(res.rounds[0].id);
      }
    } catch (err) {
      setError(err.message || 'Unable to load placement drive details.');
    } finally {
      setLoading(false);
    }
  }, [driveId, selectedRoundId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const openEditWizard = async () => {
    if (companies.length === 0) {
      try {
        const res = await placementApi.getDrives({ page_size: 1 });
        setCompanies(res.companies || []);
      } catch {
        setCompanies([]);
      }
    }
    setWizardOpen(true);
  };

  const handlePublishToggle = async () => {
    if (!drive) return;
    const willPub = !drive.is_published;
    const updated = await placementApi.publishDrive(drive.id, willPub, willPub);
    setDrive(updated);
    showToast(willPub ? 'Drive published and eligible students notified.' : 'Drive moved to Draft.');
  };

  const handleDuplicate = async () => {
    const copy = await placementApi.duplicateDrive(drive.id);
    showToast('Drive duplicated as Draft.');
    navigate(`/placement/drives/${copy.id}`);
  };

  const handleNotifyClosing = async () => {
    const res = await placementApi.notifyDriveClosingSoon(drive.id);
    showToast(`Notified ${res.notified_count || 0} student(s) about upcoming deadline.`);
  };

  const handleApplicantAction = async (studentId, nextStatus, remarks = '') => {
    try {
      await placementApi.updateDriveApplicantStatus(drive.id, studentId, nextStatus, remarks);
      showToast(`Updated candidate status to "${nextStatus}".`);
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Failed to update applicant.');
    }
  };

  const handleBulkAction = async (nextStatus) => {
    if (selectedIds.length === 0) return;
    setBulkBusy(true);
    try {
      const res = await placementApi.bulkUpdateDriveApplicants(drive.id, selectedIds, nextStatus, '');
      setSelectedIds([]);
      showToast(`Updated ${res.updated_count || 0} candidate(s) to "${nextStatus}".`);
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Bulk update failed.');
    } finally {
      setBulkBusy(false);
    }
  };

  const handleOfficerRegister = async (studentId) => {
    setRegBusySid(studentId);
    try {
      await placementApi.registerDriveApplicant(drive.id, studentId, 'Registered by Placement Officer');
      showToast('Student registered into placement drive.');
      loadDetail();
    } catch (err) {
      showToast(err.message || 'Registration failed.');
    } finally {
      setRegBusySid('');
    }
  };

  const handleRoundCandidateOutcome = async (roundId, studentId, outcome, advance = true) => {
    setRoundBusy(true);
    try {
      const updated = await placementApi.updateDriveRoundResults(drive.id, roundId, [
        { student_id: studentId, outcome, advance_to_next: advance, remarks: '' },
      ]);
      setDrive(updated);
      showToast(`Recorded "${outcome}" result and notified candidate if applicable.`);
    } catch (err) {
      showToast(err.message || 'Failed to record round outcome.');
    } finally {
      setRoundBusy(false);
    }
  };

  const handleDeleteRound = async (roundId) => {
    try {
      const updated = await placementApi.deleteDriveRound(drive.id, roundId);
      setDrive(updated);
      if (selectedRoundId === roundId) {
        setSelectedRoundId(updated.rounds?.[0]?.id || '');
      }
      showToast('Recruitment round removed.');
    } catch (err) {
      showToast(err.message || 'Unable to delete round.');
    }
  };

  const handlePublishFinalResults = async () => {
    setPublishingResults(true);
    try {
      const updated = await placementApi.publishDriveFinalResults(drive.id);
      setDrive(updated);
      showToast('Final selection results published and placement offers recorded!');
    } catch (err) {
      showToast(err.message || 'Failed to publish final results.');
    } finally {
      setPublishingResults(false);
    }
  };

  const filteredApplicants = useMemo(() => {
    const q = appSearch.trim().toLowerCase();
    return (drive?.applicants || []).filter((a) => {
      if (appEligFilter !== 'all' && a.eligibility_status !== appEligFilter) return false;
      if (appStatusFilter !== 'all' && a.application_status !== appStatusFilter) return false;
      if (q) {
        const hay = `${a.full_name} ${a.usn} ${a.department} ${a.email}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [drive, appSearch, appEligFilter, appStatusFilter]);

  const filteredEligStudents = useMemo(() => {
    const q = eligSearch.trim().toLowerCase();
    return (drive?.eligibility_students || []).filter((s) => {
      if (eligFilter !== 'all' && s.eligibility_status !== eligFilter) return false;
      if (q) {
        const hay = `${s.full_name} ${s.usn} ${s.department} ${s.email}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [drive, eligSearch, eligFilter]);

  const filteredResultApplicants = useMemo(() => {
    return (drive?.applicants || []).filter((a) =>
      resultCatFilter === 'all' ? true : a.result_category === resultCatFilter
    );
  }, [drive, resultCatFilter]);

  if (loading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-36 bg-white border border-slate-200 rounded-2xl" />
        <div className="h-72 bg-white border border-slate-200 rounded-2xl" />
      </div>
    );
  }

  if (error || !drive) {
    return (
      <div className="bg-white border border-slate-200 rounded-2xl p-8 text-center space-y-3">
        <AlertCircle className="w-10 h-10 text-red-500 mx-auto" />
        <h2 className="text-lg font-bold text-slate-900">Placement Drive Not Found</h2>
        <p className="text-xs text-slate-500">{error}</p>
        <button
          type="button"
          onClick={() => navigate('/placement/drives')}
          className="px-4 py-2 rounded-xl bg-orange-600 text-white text-xs font-bold cursor-pointer"
        >
          Back to Drives
        </button>
      </div>
    );
  }

  const logoSrc = safeCompanyImageSrc(drive.company_logo);
  const stBadge = DRIVE_STATUS_STYLES[drive.status] || DRIVE_STATUS_STYLES.Draft;
  const activeRound = (drive.rounds || []).find((r) => r.id === selectedRoundId) || drive.rounds?.[0];

  const tabs = [
    { id: 'overview', label: 'Overview', icon: Building2 },
    { id: 'applicants', label: `Registered Students (${(drive.applicants || []).length})`, icon: Users },
    { id: 'eligibility', label: `Eligibility (${drive.eligible_students_count}/${(drive.eligibility_students || []).length})`, icon: CheckCircle2 },
    { id: 'rounds', label: `Recruitment Rounds (${(drive.rounds || []).length})`, icon: Layers },
    { id: 'results', label: 'Results', icon: Award },
    { id: 'activity', label: 'Activity History', icon: Activity },
  ];

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      {toast && (
        <div className="px-4 py-3 rounded-xl bg-orange-50 border border-orange-200 text-orange-900 text-xs font-medium flex items-center justify-between">
          <span>{toast}</span>
          <button type="button" onClick={() => setToast('')} className="cursor-pointer">
            ×
          </button>
        </div>
      )}

      {/* Top Back & Quick Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => navigate('/placement/drives')}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-orange-600 cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Placement Drives</span>
        </button>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleNotifyClosing}
            className="px-3 py-2 rounded-xl bg-white border border-slate-200 hover:border-orange-300 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Bell className="w-3.5 h-3.5 text-orange-600" />
            <span>Notify Closing Soon</span>
          </button>

          <button
            type="button"
            onClick={() => setStatusModalOpen(true)}
            className="px-3 py-2 rounded-xl bg-white border border-slate-200 hover:border-orange-300 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5 cursor-pointer"
          >
            <SlidersHorizontal className="w-3.5 h-3.5 text-orange-600" />
            <span>Override Status</span>
          </button>

          <button
            type="button"
            onClick={handleDuplicate}
            className="px-3 py-2 rounded-xl bg-white border border-slate-200 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Copy className="w-3.5 h-3.5 text-slate-500" />
            <span>Duplicate</span>
          </button>

          <button
            type="button"
            onClick={openEditWizard}
            className="px-3 py-2 rounded-xl bg-white border border-slate-200 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Edit3 className="w-3.5 h-3.5 text-slate-600" />
            <span>Edit</span>
          </button>

          <button
            type="button"
            onClick={handlePublishToggle}
            className="px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Send className="w-3.5 h-3.5" />
            <span>{drive.is_published ? 'Unpublish' : 'Publish Drive'}</span>
          </button>

          <button
            type="button"
            onClick={() => setDeleteOpen(true)}
            aria-label="Delete drive"
            className="p-2 rounded-xl bg-red-50 hover:bg-red-100 border border-red-200 text-red-600 cursor-pointer"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Hero Banner */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
        <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
          <div className="flex items-start gap-4 min-w-0">
            <div className="w-14 h-14 rounded-2xl bg-slate-100 border border-slate-200 flex items-center justify-center shrink-0 overflow-hidden">
              {logoSrc ? (
                <img src={logoSrc} alt={drive.company_name} className="w-full h-full object-cover" />
              ) : (
                <Building2 className="w-6 h-6 text-orange-600" />
              )}
            </div>
            <div className="min-w-0 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className={`text-[11px] px-2.5 py-0.5 rounded-full border ${stBadge}`}>
                  {drive.status}
                </span>
                <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 font-semibold">
                  {drive.job_type} • {drive.work_mode}
                </span>
                {drive.results_published && (
                  <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                    Final Results Published
                  </span>
                )}
              </div>
              <h1 className="text-xl sm:text-2xl font-bold text-slate-900 break-words">{drive.drive_title}</h1>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
                <span className="font-semibold text-slate-900">{drive.company_name} — {drive.job_role}</span>
                {drive.work_location && (
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="w-3.5 h-3.5 text-orange-600" />
                    {drive.work_location}
                  </span>
                )}
                {drive.registration_deadline && (
                  <span className="inline-flex items-center gap-1">
                    <Calendar className="w-3.5 h-3.5 text-orange-600" />
                    Deadline: {drive.registration_deadline}
                  </span>
                )}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 shrink-0 text-center">
            <div className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2">
              <div className="text-sm font-bold text-slate-900">{drive.salary_package || 'TBD'}</div>
              <div className="text-[10px] text-slate-500">Package</div>
            </div>
            <div className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2">
              <div className="text-sm font-bold text-slate-900">{drive.registered_count}</div>
              <div className="text-[10px] text-slate-500">Registered</div>
            </div>
            <div className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2">
              <div className="text-sm font-bold text-orange-600">{drive.shortlisted_count}</div>
              <div className="text-[10px] text-slate-500">Shortlisted</div>
            </div>
            <div className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2">
              <div className="text-sm font-bold text-emerald-700">{drive.selected_count}</div>
              <div className="text-[10px] text-slate-500">Selected</div>
            </div>
          </div>
        </div>
      </div>

      {/* Tabs Strip */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {tabs.map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer transition ${
                active
                  ? 'bg-orange-600 text-white'
                  : 'bg-white border border-slate-200 text-slate-700 hover:border-orange-300'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{t.label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: OVERVIEW */}
      {activeTab === 'overview' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 space-y-5">
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-bold text-slate-900">Job Description &amp; Package</h2>
              <p className="text-xs text-slate-600 whitespace-pre-line leading-relaxed">
                {drive.job_description || 'No description provided yet.'}
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-2">
                <InfoCard label="CTC Package" value={drive.salary_package} />
                <InfoCard label="Vacancies" value={`${drive.vacancies}`} />
                <InfoCard label="Employment Type" value={drive.employment_type} />
                <InfoCard label="Bond / Agreement" value={drive.bond_details || 'None'} />
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-bold text-slate-900">Drive Schedule &amp; Venue</h2>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                <InfoCard label="Registration Start" value={drive.registration_start_date} />
                <InfoCard label="Registration Deadline" value={drive.registration_deadline} />
                <InfoCard label="Pre-Placement Talk" value={drive.pre_placement_talk_date} />
                <InfoCard label="Aptitude Test" value={drive.aptitude_test_date} />
                <InfoCard label="Technical Interview" value={drive.technical_interview_date} />
                <InfoCard label="HR Interview" value={drive.hr_interview_date} />
                <InfoCard label="Final Result Date" value={drive.final_result_date} />
                <InfoCard label="Venue / Link" value={drive.drive_venue_or_link} />
              </div>
              {(drive.custom_dates || []).length > 0 && (
                <div className="pt-2 space-y-1.5">
                  <div className="text-xs font-bold text-slate-700">Additional Milestones</div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {drive.custom_dates.map((cd, i) => (
                      <InfoCard key={cd.id || i} label={cd.label} value={`${cd.date} ${cd.time || ''}`.trim()} />
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          <div className="space-y-5">
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-bold text-slate-900">HR &amp; Company Contact</h2>
              <div className="space-y-2">
                <InfoCard label="HR Name" value={drive.hr_name} />
                <InfoCard label="HR Email" value={drive.hr_email} />
                <InfoCard label="HR Phone" value={drive.hr_phone} />
                {safeExternalUrl(drive.company_website) && (
                  <a
                    href={safeExternalUrl(drive.company_website)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-orange-600 hover:underline pt-1"
                  >
                    <Globe className="w-3.5 h-3.5" />
                    <span>Visit Company Website</span>
                  </a>
                )}
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-bold text-slate-900">Configured Eligibility Criteria</h2>
              <div className="space-y-2">
                <InfoCard label="Departments" value={(drive.eligible_departments || []).join(', ') || 'All Departments'} />
                <InfoCard label="Min CGPA / 10th / 12th" value={`CGPA ${drive.min_cgpa ?? 'Any'} | 10th ${drive.min_10th_percentage ?? 'Any'}% | 12th ${drive.min_12th_percentage ?? 'Any'}%`} />
                <InfoCard label="Max Backlogs" value={drive.max_backlogs !== null && drive.max_backlogs !== undefined ? `${drive.max_backlogs}` : 'Not restricted'} />
                <InfoCard label="Required Skills" value={(drive.required_technical_skills || []).join(', ') || 'General'} />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: REGISTERED STUDENTS (APPLICANTS) */}
      {activeTab === 'applicants' && (
        <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Student Registration &amp; Applicant Review</h2>
              <p className="text-xs text-slate-500">Approve, shortlist, reject individually or in bulk, inspect resumes, and export CSV.</p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {selectedIds.length > 0 && (
                <>
                  <button
                    type="button"
                    disabled={bulkBusy}
                    onClick={() => handleBulkAction('Approved')}
                    className="px-3 py-1.5 rounded-xl bg-sky-600 text-white text-xs font-bold cursor-pointer"
                  >
                    Bulk Approve ({selectedIds.length})
                  </button>
                  <button
                    type="button"
                    disabled={bulkBusy}
                    onClick={() => handleBulkAction('Shortlisted')}
                    className="px-3 py-1.5 rounded-xl bg-orange-600 text-white text-xs font-bold cursor-pointer"
                  >
                    Bulk Shortlist
                  </button>
                  <button
                    type="button"
                    disabled={bulkBusy}
                    onClick={() => handleBulkAction('Rejected')}
                    className="px-3 py-1.5 rounded-xl bg-red-600 text-white text-xs font-bold cursor-pointer"
                  >
                    Bulk Reject
                  </button>
                </>
              )}

              <button
                type="button"
                onClick={() => placementApi.exportDriveApplicantsCsv(drive.id)}
                className="px-3.5 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5 cursor-pointer"
              >
                <Download className="w-3.5 h-3.5 text-orange-600" />
                <span>Export CSV</span>
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={appSearch}
                onChange={(e) => setAppSearch(e.target.value)}
                placeholder="Search student, USN, dept..."
                className="w-full bg-slate-50 border border-slate-200 rounded-xl pl-8 pr-3 py-2 text-xs outline-none"
              />
            </div>
            <select
              value={appEligFilter}
              onChange={(e) => setAppEligFilter(e.target.value)}
              className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs outline-none"
            >
              <option value="all">All Eligibility</option>
              <option value="Eligible">Eligible</option>
              <option value="Pending Verification">Pending Verification</option>
              <option value="Not Eligible">Not Eligible</option>
            </select>
            <select
              value={appStatusFilter}
              onChange={(e) => setAppStatusFilter(e.target.value)}
              className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs outline-none"
            >
              <option value="all">All Application Statuses</option>
              {['Submitted', 'Approved', 'Shortlisted', 'In Progress', 'Selected', 'Waitlisted', 'Rejected'].map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>

          {filteredApplicants.length === 0 ? (
            <div className="text-center py-10 border border-dashed border-slate-200 rounded-xl text-xs text-slate-500">
              No student registrations match the current filters. Check the Eligibility tab to register eligible campus candidates.
            </div>
          ) : (
            <div className="space-y-2.5">
              {filteredApplicants.map((ap) => {
                const checked = selectedIds.includes(ap.student_id);
                const eligCls = DRIVE_ELIGIBILITY_STYLES[ap.eligibility_status] || DRIVE_ELIGIBILITY_STYLES['Pending Verification'];
                const appCls = DRIVE_APPLICANT_STYLES[ap.application_status] || DRIVE_APPLICANT_STYLES.Submitted;
                const resumeHref = safeExternalUrl(ap.resume_url);

                return (
                  <div
                    key={ap.student_id}
                    className="bg-slate-50 border border-slate-200 rounded-xl p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3"
                  >
                    <div className="flex items-start gap-3 min-w-0">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) =>
                          setSelectedIds((prev) =>
                            e.target.checked
                              ? [...prev, ap.student_id]
                              : prev.filter((id) => id !== ap.student_id)
                          )
                        }
                        className="mt-1 w-4 h-4 accent-orange-600 cursor-pointer"
                      />
                      <div className="space-y-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={() => navigate(`/placement/students/${ap.student_id}`)}
                            className="text-xs font-bold text-slate-900 hover:text-orange-600 cursor-pointer"
                          >
                            {ap.full_name}
                          </button>
                          {ap.usn && <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-orange-50 text-orange-700">{ap.usn}</span>}
                          <span className={`text-[10px] px-2 py-0.5 rounded-full border ${eligCls}`}>{ap.eligibility_status}</span>
                          <span className={`text-[10px] px-2 py-0.5 rounded-full border ${appCls}`}>{ap.application_status}</span>
                          <span className="text-[10px] px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-600">
                            Round: {ap.current_round_name}
                          </span>
                        </div>
                        <div className="flex flex-wrap gap-x-4 text-[11px] text-slate-500">
                          <span>{ap.department || 'Dept N/A'}</span>
                          <span>CGPA: {ap.cgpa ?? 'N/A'}</span>
                          <span>{ap.email}</span>
                          {ap.phone && <span>{ap.phone}</span>}
                        </div>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                      {resumeHref && (
                        <a
                          href={resumeHref}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-[11px] font-semibold text-slate-700 inline-flex items-center gap-1"
                        >
                          <FileText className="w-3 h-3 text-orange-600" />
                          <span>Resume</span>
                        </a>
                      )}
                      <button
                        type="button"
                        onClick={() => setTimelineStudent(timelineStudent?.student_id === ap.student_id ? null : ap)}
                        className="px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-[11px] font-semibold text-slate-700 cursor-pointer"
                      >
                        Timeline
                      </button>
                      <button
                        type="button"
                        onClick={() => handleApplicantAction(ap.student_id, 'Approved')}
                        className="px-2.5 py-1.5 rounded-lg bg-sky-50 border border-sky-200 text-[11px] font-bold text-sky-700 cursor-pointer"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => handleApplicantAction(ap.student_id, 'Shortlisted')}
                        className="px-2.5 py-1.5 rounded-lg bg-orange-600 text-[11px] font-bold text-white cursor-pointer"
                      >
                        Shortlist
                      </button>
                      <button
                        type="button"
                        onClick={() => handleApplicantAction(ap.student_id, 'Rejected')}
                        className="px-2.5 py-1.5 rounded-lg bg-red-50 border border-red-200 text-[11px] font-bold text-red-700 cursor-pointer"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* Individual Student Recruitment Timeline Drawer */}
          {timelineStudent && (
            <div className="bg-orange-50/50 border border-orange-200 rounded-2xl p-4 space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-bold text-slate-900">
                  Recruitment Timeline — {timelineStudent.full_name} ({timelineStudent.usn || timelineStudent.email})
                </h3>
                <button type="button" onClick={() => setTimelineStudent(null)} className="text-xs text-slate-500 cursor-pointer">
                  Close
                </button>
              </div>
              <div className="space-y-1.5">
                {(timelineStudent.round_timeline || []).map((t, i) => (
                  <div key={i} className="bg-white border border-slate-200 rounded-lg px-3 py-2 text-xs flex flex-wrap justify-between gap-2">
                    <div>
                      <span className="font-bold text-slate-900">{t.round_name}</span> —{' '}
                      <span className="uppercase font-semibold text-orange-700">{t.outcome}</span>
                      {t.remarks && <span className="text-slate-600"> ({t.remarks})</span>}
                    </div>
                    <span className="text-[11px] text-slate-400 font-mono">
                      {t.updated_at ? String(t.updated_at).slice(0, 16).replace('T', ' ') : ''}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: AUTOMATIC ELIGIBILITY VERIFICATION */}
      {activeTab === 'eligibility' && (
        <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900">College Student Eligibility Verification</h2>
              <p className="text-xs text-slate-500">
                Evaluates Department, CGPA, 10th/12th %, Backlogs, Graduation Year, and Skills against real student records.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {['all', 'Eligible', 'Pending Verification', 'Not Eligible'].map((f) => (
                <button
                  key={f}
                  type="button"
                  onClick={() => setEligFilter(f)}
                  className={`px-3 py-1.5 rounded-xl text-[11px] font-bold border cursor-pointer ${
                    eligFilter === f
                      ? 'bg-orange-600 text-white border-orange-600'
                      : 'bg-slate-50 text-slate-700 border-slate-200'
                  }`}
                >
                  {f === 'all' ? 'All Students' : f}
                </button>
              ))}
            </div>
          </div>

          <div className="relative max-w-md">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={eligSearch}
              onChange={(e) => setEligSearch(e.target.value)}
              placeholder="Search college students..."
              className="w-full bg-slate-50 border border-slate-200 rounded-xl pl-8 pr-3 py-2 text-xs outline-none"
            />
          </div>

          <div className="space-y-2.5">
            {filteredEligStudents.map((st) => {
              const cls = DRIVE_ELIGIBILITY_STYLES[st.eligibility_status] || DRIVE_ELIGIBILITY_STYLES['Pending Verification'];
              return (
                <div
                  key={st.student_id}
                  className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => navigate(`/placement/students/${st.student_id}`)}
                        className="text-xs font-bold text-slate-900 hover:text-orange-600 cursor-pointer"
                      >
                        {st.full_name}
                      </button>
                      {st.usn && <span className="text-[11px] font-mono text-orange-700 bg-orange-50 px-2 py-0.5 rounded">{st.usn}</span>}
                      <span className={`text-[10px] px-2 py-0.5 rounded-full border ${cls}`}>{st.eligibility_status}</span>
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {st.department || 'No Dept'} • CGPA: {st.cgpa ?? 'Missing'} • 10th: {st.tenth_percentage ?? 'N/A'}% • 12th: {st.twelve_percentage ?? 'N/A'}% • Backlogs: {st.backlogs ?? 'Missing'}
                    </div>
                    <div className="flex flex-wrap gap-1 pt-0.5">
                      {(st.eligibility_reasons || []).map((r, i) => (
                        <span key={i} className="text-[10px] px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-600">
                          {r}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="shrink-0">
                    {st.is_registered ? (
                      <span className="text-xs font-bold text-emerald-700 px-3 py-1.5 rounded-xl bg-emerald-50 border border-emerald-200">
                        Registered
                      </span>
                    ) : (
                      <button
                        type="button"
                        disabled={regBusySid === st.student_id}
                        onClick={() => handleOfficerRegister(st.student_id)}
                        className="px-3.5 py-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold cursor-pointer disabled:opacity-50"
                      >
                        {regBusySid === st.student_id ? 'Registering...' : 'Register Student'}
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 4: RECRUITMENT ROUND MANAGEMENT */}
      {activeTab === 'rounds' && (
        <div className="space-y-5">
          <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-bold text-slate-900">Recruitment Workflow Rounds</h2>
                <p className="text-xs text-slate-500">Click any round to schedule details or advance / reject candidates.</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setEditingRound(null);
                  setRoundModalOpen(true);
                }}
                className="px-3.5 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Add Custom Round</span>
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {(drive.rounds || []).map((rnd) => {
                const selected = activeRound?.id === rnd.id;
                return (
                  <div
                    key={rnd.id}
                    onClick={() => setSelectedRoundId(rnd.id)}
                    className={`rounded-xl p-3.5 border cursor-pointer transition ${
                      selected
                        ? 'bg-orange-50 border-orange-500 ring-2 ring-orange-500/15'
                        : 'bg-slate-50 border-slate-200 hover:border-orange-300'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-[10px] font-bold uppercase text-orange-600">
                          Round {rnd.order} {rnd.is_optional ? '(Optional)' : ''}
                        </div>
                        <div className="text-xs font-bold text-slate-900 mt-0.5">{rnd.name}</div>
                      </div>
                      <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingRound(rnd);
                            setRoundModalOpen(true);
                          }}
                          className="p-1 rounded bg-white border border-slate-200 text-slate-600 cursor-pointer"
                        >
                          <Edit3 className="w-3 h-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteRound(rnd.id)}
                          className="p-1 rounded bg-red-50 text-red-600 cursor-pointer"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </div>
                    </div>
                    <div className="text-[11px] text-slate-500 mt-2">
                      Passed: <strong>{rnd.passed_count}</strong> • Rejected: <strong>{rnd.rejected_count}</strong>
                    </div>
                    {rnd.round_date && (
                      <div className="text-[11px] text-slate-500 mt-0.5">
                        {rnd.round_date} {rnd.round_time || ''}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {activeRound && (
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">
                    Evaluate Candidates — Round {activeRound.order}: {activeRound.name}
                  </h3>
                  <p className="text-xs text-slate-500">
                    {activeRound.venue_or_link || 'No venue/link set'} • {activeRound.instructions || 'No custom instructions'}
                  </p>
                </div>
              </div>

              {(drive.applicants || []).length === 0 ? (
                <p className="text-xs text-slate-500 py-6 text-center">No registered candidates yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {drive.applicants.map((ap) => (
                    <div
                      key={ap.student_id}
                      className="bg-slate-50 border border-slate-200 rounded-xl p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                    >
                      <div>
                        <div className="text-xs font-bold text-slate-900">
                          {ap.full_name} {ap.usn ? `(${ap.usn})` : ''}
                        </div>
                        <div className="text-[11px] text-slate-500">
                          Current Stage: <strong>{ap.current_round_name}</strong> • Status: <strong>{ap.application_status}</strong>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        <button
                          type="button"
                          disabled={roundBusy}
                          onClick={() => handleRoundCandidateOutcome(activeRound.id, ap.student_id, 'passed', true)}
                          className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-bold cursor-pointer"
                        >
                          Pass &amp; Advance
                        </button>
                        <button
                          type="button"
                          disabled={roundBusy}
                          onClick={() => handleRoundCandidateOutcome(activeRound.id, ap.student_id, 'waitlisted', false)}
                          className="px-3 py-1.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-800 text-[11px] font-bold cursor-pointer"
                        >
                          Waitlist
                        </button>
                        <button
                          type="button"
                          disabled={roundBusy}
                          onClick={() => handleRoundCandidateOutcome(activeRound.id, ap.student_id, 'failed', false)}
                          className="px-3 py-1.5 rounded-lg bg-red-50 border border-red-200 text-red-700 text-[11px] font-bold cursor-pointer"
                        >
                          Reject
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 5: FINAL SELECTION & RESULTS */}
      {activeTab === 'results' && (
        <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Final Selection &amp; Offers</h2>
              <p className="text-xs text-slate-500">
                Record final CTC, offer date, and selection categories; publishing syncs campus offers to Student Profiles &amp; Dashboard.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => placementApi.exportDriveResults(drive.id, 'csv')}
                className="px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5 cursor-pointer"
              >
                <Download className="w-3.5 h-3.5 text-orange-600" />
                <span>CSV</span>
              </button>
              <button
                type="button"
                onClick={() => placementApi.exportDriveResults(drive.id, 'xlsx')}
                className="px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5 cursor-pointer"
              >
                <Download className="w-3.5 h-3.5 text-orange-600" />
                <span>Excel</span>
              </button>
              <button
                type="button"
                disabled={publishingResults}
                onClick={handlePublishFinalResults}
                className="px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
              >
                {publishingResults ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Award className="w-3.5 h-3.5" />}
                <span>{drive.results_published ? 'Re-Publish Results' : 'Publish Final Results'}</span>
              </button>
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {['all', 'Selected', 'Offer Accepted', 'Offer Declined', 'Waitlisted', 'Rejected', 'Pending Results'].map((cat) => (
              <button
                key={cat}
                type="button"
                onClick={() => setResultCatFilter(cat)}
                className={`px-3 py-1.5 rounded-xl text-[11px] font-bold border cursor-pointer ${
                  resultCatFilter === cat
                    ? 'bg-orange-600 text-white border-orange-600'
                    : 'bg-slate-50 text-slate-700 border-slate-200'
                }`}
              >
                {cat === 'all' ? 'All Candidates' : `${cat} (${drive.results_summary?.[cat] ?? 0})`}
              </button>
            ))}
          </div>

          {filteredResultApplicants.length === 0 ? (
            <p className="text-xs text-slate-500 py-8 text-center">No candidates in this category.</p>
          ) : (
            <div className="space-y-2.5">
              {filteredResultApplicants.map((ap) => (
                <div
                  key={ap.student_id}
                  className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-bold text-slate-900">{ap.full_name}</span>
                      {ap.usn && <span className="text-[11px] font-mono text-orange-700">{ap.usn}</span>}
                      <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-white border border-slate-300 text-slate-800">
                        {ap.result_category}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500 mt-0.5">
                      Final CTC: <strong>{ap.final_ctc || drive.salary_package || 'TBD'}</strong> • Offer Date:{' '}
                      {ap.offer_date || '—'} • Offer Status: {ap.offer_status || 'Pending'}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setEditingResultApp(ap)}
                    className="px-3 py-1.5 rounded-xl bg-orange-600 text-white text-xs font-bold cursor-pointer shrink-0"
                  >
                    Update Result
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 6: ACTIVITY HISTORY */}
      {activeTab === 'activity' && (
        <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-bold text-slate-900">Drive Audit &amp; Activity History</h2>
          {(drive.activity_history || []).length === 0 ? (
            <p className="text-xs text-slate-500 py-6 text-center">No activity logged yet.</p>
          ) : (
            <div className="space-y-2.5">
              {drive.activity_history.map((act) => (
                <div key={act.id} className="bg-slate-50 border border-slate-200 rounded-xl p-3 flex flex-wrap justify-between gap-2 text-xs">
                  <div>
                    <span className="font-bold text-slate-900">{act.action}</span>{' '}
                    <span className="text-slate-500">by {act.actor}</span>
                    {act.detail && <div className="text-[11px] text-slate-600 mt-0.5">{act.detail}</div>}
                  </div>
                  <span className="text-[11px] font-mono text-slate-400">
                    {act.timestamp ? String(act.timestamp).slice(0, 16).replace('T', ' ') : ''}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Modals */}
      <DriveWizardModal
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        drive={drive}
        companies={companies}
        onSaved={(updated) => {
          setDrive(updated);
          showToast('Placement drive updated.');
        }}
      />

      <DriveStatusModal
        open={statusModalOpen}
        onClose={() => setStatusModalOpen(false)}
        drive={drive}
        onUpdated={(updated) => {
          setDrive(updated);
          showToast(`Status updated to "${updated.status}".`);
        }}
      />

      <DeleteDriveModal
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        drive={drive}
        onDeleted={() => navigate('/placement/drives')}
      />

      <RoundFormModal
        open={roundModalOpen}
        onClose={() => setRoundModalOpen(false)}
        driveId={drive.id}
        round={editingRound}
        onSaved={(updated) => {
          setDrive(updated);
          showToast('Recruitment round saved.');
        }}
      />

      <SingleResultModal
        open={Boolean(editingResultApp)}
        onClose={() => setEditingResultApp(null)}
        driveId={drive.id}
        applicant={editingResultApp}
        onSaved={(updated) => {
          setDrive(updated);
          showToast('Student final result saved.');
        }}
      />
    </motion.div>
  );
}
