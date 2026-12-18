/**
 * src/services/placementApi.js
 * ----------------------------
 * Authenticated API client for the Placement Officer Portal (`/api/placement/*`).
 */
import { API_BASE_URL, clearSession, getAuthToken } from '../config/authConfig';
import { ApiError } from './resumeApi';

async function placementRequest(path, options = {}) {
  const token = getAuthToken();
  if (!token) {
    throw new ApiError('Please sign in to access the Placement Officer Portal.', 401);
  }

  const headers = new Headers(options.headers || {});
  headers.set('Authorization', `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  let res;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiError(
      'Cannot reach Bimba AI backend server. Ensure FastAPI is running on port 8000.',
      0
    );
  }

  if (res.status === 401) {
    clearSession();
    throw new ApiError('Your session has expired. Please sign in again.', 401);
  }

  if (!res.ok) {
    let msg = '';
    const rawText = await res.text().catch(() => '');
    try {
      const parsed = rawText ? JSON.parse(rawText) : null;
      if (typeof parsed?.detail === 'string') msg = parsed.detail;
      else if (Array.isArray(parsed?.detail)) {
        msg = parsed.detail.map((d) => d.msg || JSON.stringify(d)).join('; ');
      }
    } catch {
      // ignore non-JSON proxy error
    }
    if (!msg) {
      msg =
        res.status === 403
          ? 'Access denied. Placement Officer role required.'
          : `Request failed (${res.status})`;
    }
    throw new ApiError(msg, res.status);
  }

  return res.json();
}

export const placementApi = {
  getDashboard(academicYear = '') {
    const qs = academicYear ? `?academic_year=${encodeURIComponent(academicYear)}` : '';
    return placementRequest(`/api/placement/dashboard${qs}`);
  },

  getProfile() {
    return placementRequest('/api/placement/profile');
  },

  getSettings() {
    return placementRequest('/api/placement/settings');
  },

  updateSettings(payload) {
    return placementRequest('/api/placement/settings', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  getStudents(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '' && value !== false) {
        qs.set(key, String(value));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return placementRequest(`/api/placement/students${suffix}`);
  },

  getStudentProfile(studentId) {
    return placementRequest(`/api/placement/students/${encodeURIComponent(studentId)}`);
  },

  createStudent(payload) {
    return placementRequest('/api/placement/students', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateStudent(studentId, payload) {
    return placementRequest(`/api/placement/students/${encodeURIComponent(studentId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  toggleStudentStatus(studentId, isActive) {
    return placementRequest(`/api/placement/students/${encodeURIComponent(studentId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active: Boolean(isActive) }),
    });
  },

  updateStudentPlacementStatus(studentId, payload) {
    return placementRequest(
      `/api/placement/students/${encodeURIComponent(studentId)}/placement-status`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }
    );
  },

  updateEligibilityConfig(payload) {
    return placementRequest('/api/placement/students/eligibility-config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  async importStudents(file) {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('Please sign in to access the Placement Officer Portal.', 401);
    }
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(`${API_BASE_URL}/api/placement/students/import`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: formData,
    });
    if (res.status === 401) {
      clearSession();
      throw new ApiError('Your session has expired. Please sign in again.', 401);
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new ApiError(data?.detail || `Import failed (${res.status})`, res.status);
    }
    return data;
  },

  async exportStudents(params = {}, format = 'csv', template = false) {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('Please sign in to access the Placement Officer Portal.', 401);
    }
    const qs = new URLSearchParams();
    qs.set('format', format);
    if (template) {
      qs.set('template', 'true');
    } else {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined && value !== null && value !== '' && value !== false) {
          qs.set(key, String(value));
        }
      });
    }
    const res = await fetch(`${API_BASE_URL}/api/placement/students/export?${qs.toString()}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.status === 401) {
      clearSession();
      throw new ApiError('Your session has expired. Please sign in again.', 401);
    }
    if (!res.ok) {
      throw new ApiError(`Export failed (${res.status})`, res.status);
    }
    const blob = await res.blob();
    const disposition = res.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename =
      match?.[1] ||
      (template ? `student_import_template.${format}` : `bimba_college_students.${format}`);
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  // ── Company Management APIs ────────────────────────────────────────────────

  getCompanies(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '' && value !== false) {
        qs.set(key, String(value));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return placementRequest(`/api/placement/companies${suffix}`);
  },

  getCompanyProfile(companyId) {
    return placementRequest(`/api/placement/companies/${encodeURIComponent(companyId)}`);
  },

  createCompany(payload) {
    return placementRequest('/api/placement/companies', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateCompany(companyId, payload) {
    return placementRequest(`/api/placement/companies/${encodeURIComponent(companyId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  updateCompanyStatus(companyId, payload) {
    return placementRequest(`/api/placement/companies/${encodeURIComponent(companyId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  archiveCompany(companyId, isArchived) {
    return placementRequest(`/api/placement/companies/${encodeURIComponent(companyId)}/archive`, {
      method: 'PATCH',
      body: JSON.stringify({ is_archived: Boolean(isArchived) }),
    });
  },

  addCompanyCommunication(companyId, payload) {
    return placementRequest(
      `/api/placement/companies/${encodeURIComponent(companyId)}/communications`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  },

  createCompanyDrive(companyId, payload) {
    return placementRequest(`/api/placement/companies/${encodeURIComponent(companyId)}/drives`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  createCompanyJob(companyId, payload) {
    return placementRequest(`/api/placement/companies/${encodeURIComponent(companyId)}/jobs`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  async uploadCompanyLogo(file) {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('Please sign in to access the Placement Officer Portal.', 401);
    }
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(`${API_BASE_URL}/api/placement/companies/upload-logo`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: formData,
    });
    if (res.status === 401) {
      clearSession();
      throw new ApiError('Your session has expired. Please sign in again.', 401);
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new ApiError(data?.detail || `Logo upload failed (${res.status})`, res.status);
    }
    return data;
  },

  async exportCompanies(params = {}, format = 'csv') {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('Please sign in to access the Placement Officer Portal.', 401);
    }
    const qs = new URLSearchParams();
    qs.set('format', format);
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '' && value !== false) {
        qs.set(key, String(value));
      }
    });
    const res = await fetch(`${API_BASE_URL}/api/placement/companies/export?${qs.toString()}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.status === 401) {
      clearSession();
      throw new ApiError('Your session has expired. Please sign in again.', 401);
    }
    if (!res.ok) {
      throw new ApiError(`Export failed (${res.status})`, res.status);
    }
    const blob = await res.blob();
    const disposition = res.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || `bimba_college_companies.${format}`;
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  // ── Job & Internship Opportunity Management APIs ─────────────────────────────

  getOpportunities(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '' && value !== false) {
        qs.set(key, String(value));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return placementRequest(`/api/placement/opportunities${suffix}`);
  },

  getOpportunityDetail(oppId) {
    return placementRequest(`/api/placement/opportunities/${encodeURIComponent(oppId)}`);
  },

  createOpportunity(payload) {
    return placementRequest('/api/placement/opportunities', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateOpportunity(oppId, payload) {
    return placementRequest(`/api/placement/opportunities/${encodeURIComponent(oppId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  updateOpportunityStatus(oppId, status) {
    return placementRequest(`/api/placement/opportunities/${encodeURIComponent(oppId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    });
  },

  duplicateOpportunity(oppId) {
    return placementRequest(`/api/placement/opportunities/${encodeURIComponent(oppId)}/duplicate`, {
      method: 'POST',
    });
  },

  archiveExpiredOpportunities() {
    return placementRequest('/api/placement/opportunities/archive-expired', {
      method: 'POST',
    });
  },

  runOpportunityAIMatch(oppId) {
    return placementRequest(`/api/placement/opportunities/${encodeURIComponent(oppId)}/ai-match`, {
      method: 'POST',
    });
  },

  notifyOpportunityDeadline(oppId) {
    return placementRequest(
      `/api/placement/opportunities/${encodeURIComponent(oppId)}/notify-deadline`,
      {
        method: 'POST',
      }
    );
  },

  updateOpportunityApplication(oppId, appId, payload) {
    return placementRequest(
      `/api/placement/opportunities/${encodeURIComponent(oppId)}/applications/${encodeURIComponent(appId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }
    );
  },

  async exportOpportunityApplications(oppId, format = 'csv') {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('Please sign in to access the Placement Officer Portal.', 401);
    }
    const res = await fetch(
      `${API_BASE_URL}/api/placement/opportunities/${encodeURIComponent(oppId)}/applications/export?format=${encodeURIComponent(format)}`,
      {
        headers: { Authorization: `Bearer ${token}` },
      }
    );
    if (res.status === 401) {
      clearSession();
      throw new ApiError('Your session has expired. Please sign in again.', 401);
    }
    if (!res.ok) {
      throw new ApiError(`Export failed (${res.status})`, res.status);
    }
    const blob = await res.blob();
    const disposition = res.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || `opportunity_applicants.${format}`;
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  // ── Placement Drives Management (`/placement/drives`) ───────────────────────

  async _downloadAuthFile(path, fallbackFilename) {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('Please sign in to access the Placement Officer Portal.', 401);
    }
    const res = await fetch(`${API_BASE_URL}${path}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.status === 401) {
      clearSession();
      throw new ApiError('Your session has expired. Please sign in again.', 401);
    }
    if (!res.ok) {
      throw new ApiError(`Export failed (${res.status})`, res.status);
    }
    const blob = await res.blob();
    const disposition = res.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || fallbackFilename;
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  getDrives(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([key, val]) => {
      if (val !== undefined && val !== null && val !== '' && val !== 'all') {
        qs.set(key, String(val));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return placementRequest(`/api/placement/drives${suffix}`);
  },

  getDriveDetail(driveId) {
    return placementRequest(`/api/placement/drives/${encodeURIComponent(driveId)}`);
  },

  createDrive(payload) {
    return placementRequest('/api/placement/drives', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateDrive(driveId, payload) {
    return placementRequest(`/api/placement/drives/${encodeURIComponent(driveId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  deleteDrive(driveId) {
    return placementRequest(`/api/placement/drives/${encodeURIComponent(driveId)}`, {
      method: 'DELETE',
    });
  },

  publishDrive(driveId, publish = true, notifyEligibleStudents = true) {
    return placementRequest(`/api/placement/drives/${encodeURIComponent(driveId)}/publish`, {
      method: 'PATCH',
      body: JSON.stringify({
        publish,
        notify_eligible_students: notifyEligibleStudents,
      }),
    });
  },

  overrideDriveStatus(driveId, status, reason = '', manualOverride = true) {
    return placementRequest(`/api/placement/drives/${encodeURIComponent(driveId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status, reason, manual_override: manualOverride }),
    });
  },

  duplicateDrive(driveId) {
    return placementRequest(`/api/placement/drives/${encodeURIComponent(driveId)}/duplicate`, {
      method: 'POST',
    });
  },

  notifyDriveClosingSoon(driveId) {
    return placementRequest(`/api/placement/drives/${encodeURIComponent(driveId)}/notify-closing-soon`, {
      method: 'POST',
    });
  },

  registerDriveApplicant(driveId, studentId, notes = '') {
    return placementRequest(`/api/placement/drives/${encodeURIComponent(driveId)}/applicants`, {
      method: 'POST',
      body: JSON.stringify({ student_id: studentId, notes }),
    });
  },

  updateDriveApplicantStatus(driveId, studentId, applicationStatus, remarks = '') {
    return placementRequest(
      `/api/placement/drives/${encodeURIComponent(driveId)}/applicants/${encodeURIComponent(studentId)}/status`,
      {
        method: 'PATCH',
        body: JSON.stringify({ application_status: applicationStatus, remarks }),
      }
    );
  },

  bulkUpdateDriveApplicants(driveId, studentIds, applicationStatus, remarks = '') {
    return placementRequest(
      `/api/placement/drives/${encodeURIComponent(driveId)}/applicants/bulk-update`,
      {
        method: 'POST',
        body: JSON.stringify({
          student_ids: studentIds,
          application_status: applicationStatus,
          remarks,
        }),
      }
    );
  },

  addDriveRound(driveId, payload) {
    return placementRequest(`/api/placement/drives/${encodeURIComponent(driveId)}/rounds`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateDriveRound(driveId, roundId, payload) {
    return placementRequest(
      `/api/placement/drives/${encodeURIComponent(driveId)}/rounds/${encodeURIComponent(roundId)}`,
      {
        method: 'PUT',
        body: JSON.stringify(payload),
      }
    );
  },

  deleteDriveRound(driveId, roundId) {
    return placementRequest(
      `/api/placement/drives/${encodeURIComponent(driveId)}/rounds/${encodeURIComponent(roundId)}`,
      { method: 'DELETE' }
    );
  },

  updateDriveRoundResults(driveId, roundId, entries) {
    return placementRequest(
      `/api/placement/drives/${encodeURIComponent(driveId)}/rounds/${encodeURIComponent(roundId)}/results`,
      {
        method: 'PATCH',
        body: JSON.stringify({ entries }),
      }
    );
  },

  saveDriveResultsBatch(driveId, results) {
    return placementRequest(`/api/placement/drives/${encodeURIComponent(driveId)}/results`, {
      method: 'POST',
      body: JSON.stringify({ results }),
    });
  },

  updateSingleDriveResult(driveId, studentId, payload) {
    return placementRequest(
      `/api/placement/drives/${encodeURIComponent(driveId)}/results/${encodeURIComponent(studentId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }
    );
  },

  publishDriveFinalResults(driveId) {
    return placementRequest(`/api/placement/drives/${encodeURIComponent(driveId)}/results/publish`, {
      method: 'POST',
    });
  },

  getDrivesCompanyWiseAnalytics() {
    return placementRequest('/api/placement/drives/analytics/company-wise');
  },

  getDrivesSelectionStatistics() {
    return placementRequest('/api/placement/drives/analytics/selection-statistics');
  },

  exportDriveApplicantsCsv(driveId) {
    return this._downloadAuthFile(
      `/api/placement/drives/${encodeURIComponent(driveId)}/applicants/export`,
      'drive_applicants.csv'
    );
  },

  exportDriveResults(driveId, format = 'csv') {
    return this._downloadAuthFile(
      `/api/placement/drives/${encodeURIComponent(driveId)}/results/export?format=${encodeURIComponent(format)}`,
      `drive_results.${format}`
    );
  },

  exportCompanyWiseDriveReport() {
    return this._downloadAuthFile(
      '/api/placement/drives/company-wise-report/export',
      'Company_Wise_Drive_Selection_Report.csv'
    );
  },

  // ── Interview Management (`/placement/interviews`) ──────────────────────────

  getInterviews(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([key, val]) => {
      if (val !== undefined && val !== null && val !== '' && val !== 'all') {
        qs.set(key, String(val));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return placementRequest(`/api/placement/interviews${suffix}`);
  },

  getInterviewDetail(interviewId) {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}`);
  },

  createInterview(payload) {
    return placementRequest('/api/placement/interviews', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateInterview(interviewId, payload) {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  deleteInterview(interviewId) {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}`, {
      method: 'DELETE',
    });
  },

  overrideInterviewStatus(interviewId, status, reason = '', manualOverride = true) {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status, reason, manual_override: manualOverride }),
    });
  },

  rescheduleInterview(interviewId, payload) {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}/reschedule`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  sendInterviewReminders(interviewId) {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}/notify`, {
      method: 'POST',
    });
  },

  addInterviewParticipants(interviewId, studentIds, notifyStudents = true) {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}/participants`, {
      method: 'POST',
      body: JSON.stringify({ student_ids: studentIds, notify_students: notifyStudents }),
    });
  },

  removeInterviewParticipant(interviewId, studentId) {
    return placementRequest(
      `/api/placement/interviews/${encodeURIComponent(interviewId)}/participants/${encodeURIComponent(studentId)}`,
      { method: 'DELETE' }
    );
  },

  addInterviewPanelMember(interviewId, payload) {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}/panel`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  removeInterviewPanelMember(interviewId, interviewerId) {
    return placementRequest(
      `/api/placement/interviews/${encodeURIComponent(interviewId)}/panel/${encodeURIComponent(interviewerId)}`,
      { method: 'DELETE' }
    );
  },

  markSingleAttendance(interviewId, studentId, attendanceStatus, remarks = '') {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}/attendance`, {
      method: 'POST',
      body: JSON.stringify({
        student_id: studentId,
        attendance_status: attendanceStatus,
        remarks,
      }),
    });
  },

  markBulkAttendance(interviewId, studentIds, attendanceStatus, remarks = '') {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}/attendance/bulk`, {
      method: 'PATCH',
      body: JSON.stringify({
        student_ids: studentIds,
        attendance_status: attendanceStatus,
        remarks,
      }),
    });
  },

  submitInterviewEvaluation(interviewId, payload) {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}/evaluations`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateInterviewEvaluation(interviewId, evaluationId, payload) {
    return placementRequest(
      `/api/placement/interviews/${encodeURIComponent(interviewId)}/evaluations/${encodeURIComponent(evaluationId)}`,
      {
        method: 'PUT',
        body: JSON.stringify(payload),
      }
    );
  },

  saveInterviewResultsBatch(interviewId, entries) {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}/results`, {
      method: 'POST',
      body: JSON.stringify({ entries }),
    });
  },

  updateSingleInterviewResult(interviewId, studentId, resultStatus, remarks = '') {
    return placementRequest(
      `/api/placement/interviews/${encodeURIComponent(interviewId)}/results/${encodeURIComponent(studentId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify({ result_status: resultStatus, remarks }),
      }
    );
  },

  publishInterviewResults(interviewId, publishFeedbackToStudents = false, notifyStudents = true) {
    return placementRequest(`/api/placement/interviews/${encodeURIComponent(interviewId)}/results/publish`, {
      method: 'POST',
      body: JSON.stringify({
        publish_feedback_to_students: publishFeedbackToStudents,
        notify_students: notifyStudents,
      }),
    });
  },

  getInterviewsPerformanceAnalytics() {
    return placementRequest('/api/placement/interviews/analytics/performance');
  },

  getStudentInterviewsDirectory(search = '') {
    const qs = search ? `?search=${encodeURIComponent(search)}` : '';
    return placementRequest(`/api/placement/interviews/participants/directory${qs}`);
  },

  exportInterviewAttendance(interviewId, format = 'csv') {
    return this._downloadAuthFile(
      `/api/placement/interviews/${encodeURIComponent(interviewId)}/attendance/export?format=${encodeURIComponent(format)}`,
      `interview_attendance.${format}`
    );
  },

  exportInterviewResults(interviewId, format = 'csv') {
    return this._downloadAuthFile(
      `/api/placement/interviews/${encodeURIComponent(interviewId)}/results/export?format=${encodeURIComponent(format)}`,
      `interview_results.${format}`
    );
  },

  exportCollegeInterviewReports(format = 'csv') {
    return this._downloadAuthFile(
      `/api/placement/interviews/reports/export?format=${encodeURIComponent(format)}`,
      `Campus_Interview_Report.${format}`
    );
  },

  // ── Placement Analytics & Reports ───────────────────────────────────────────

  _analyticsQs(filters = {}, extra = {}) {
    const qs = new URLSearchParams();
    Object.entries({ ...filters, ...extra }).forEach(([key, val]) => {
      if (val !== undefined && val !== null && val !== '' && val !== 'all') {
        qs.set(key, String(val));
      }
    });
    const out = qs.toString();
    return out ? `?${out}` : '';
  },

  getAnalyticsOverview(filters = {}) {
    return placementRequest(`/api/placement/analytics/overview${this._analyticsQs(filters)}`);
  },

  getPlacementStatistics(filters = {}) {
    return placementRequest(`/api/placement/analytics/placement-statistics${this._analyticsQs(filters)}`);
  },

  getDepartmentStatistics(filters = {}) {
    return placementRequest(`/api/placement/analytics/department-statistics${this._analyticsQs(filters)}`);
  },

  getSalaryStatistics(filters = {}) {
    return placementRequest(`/api/placement/analytics/salary-statistics${this._analyticsQs(filters)}`);
  },

  getCompanyStatistics(filters = {}) {
    return placementRequest(`/api/placement/analytics/company-statistics${this._analyticsQs(filters)}`);
  },

  getRecruitmentStatistics(filters = {}) {
    return placementRequest(`/api/placement/analytics/recruitment-statistics${this._analyticsQs(filters)}`);
  },

  getStudentStatistics(filters = {}, page = 1, pageSize = 20) {
    return placementRequest(
      `/api/placement/analytics/student-statistics${this._analyticsQs(filters, { page, page_size: pageSize })}`
    );
  },

  getPlacementTrends(filters = {}) {
    return placementRequest(`/api/placement/analytics/placement-trends${this._analyticsQs(filters)}`);
  },

  getYearComparison(filters = {}, yearA = '', yearB = '') {
    return placementRequest(
      `/api/placement/analytics/year-comparison${this._analyticsQs(filters, { year_a: yearA || undefined, year_b: yearB || undefined })}`
    );
  },

  getAnalyticsReportPreview(reportType = 'overall', filters = {}, extra = {}) {
    return placementRequest(
      `/api/placement/analytics/reports${this._analyticsQs(filters, { report_type: reportType, format: 'json', ...extra })}`
    );
  },

  downloadAnalyticsReport(reportType = 'overall', format = 'pdf', filters = {}, extra = {}) {
    const ext = String(format || 'csv').toLowerCase();
    return this._downloadAuthFile(
      `/api/placement/analytics/reports${this._analyticsQs(filters, { report_type: reportType, format: ext, ...extra })}`,
      `Placement_${reportType}_Report.${ext}`
    );
  },

  // ── Announcements Management ────────────────────────────────────────────────

  getAnnouncements(params = {}) {
    return placementRequest(`/api/placement/announcements${this._analyticsQs(params)}`);
  },

  getAnnouncementDetail(announcementId) {
    return placementRequest(`/api/placement/announcements/${encodeURIComponent(announcementId)}`);
  },

  createAnnouncement(payload) {
    return placementRequest('/api/placement/announcements', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateAnnouncement(announcementId, payload) {
    return placementRequest(`/api/placement/announcements/${encodeURIComponent(announcementId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  deleteAnnouncement(announcementId) {
    return placementRequest(`/api/placement/announcements/${encodeURIComponent(announcementId)}`, {
      method: 'DELETE',
    });
  },

  publishAnnouncementAction(announcementId, action, extra = {}) {
    return placementRequest(`/api/placement/announcements/${encodeURIComponent(announcementId)}/publish`, {
      method: 'PATCH',
      body: JSON.stringify({ action, ...extra }),
    });
  },

  pinAnnouncement(announcementId, isPinned = true) {
    return placementRequest(`/api/placement/announcements/${encodeURIComponent(announcementId)}/pin`, {
      method: 'PATCH',
      body: JSON.stringify({ is_pinned: isPinned }),
    });
  },

  getAnnouncementAnalytics(announcementId, search = '') {
    const qs = search ? `?search=${encodeURIComponent(search)}` : '';
    return placementRequest(`/api/placement/announcements/${encodeURIComponent(announcementId)}/analytics${qs}`);
  },

  getAnnouncementRecipients(announcementId, search = '') {
    const qs = search ? `?search=${encodeURIComponent(search)}` : '';
    return placementRequest(`/api/placement/announcements/${encodeURIComponent(announcementId)}/recipients${qs}`);
  },

  estimateAnnouncementAudience(payload) {
    return placementRequest('/api/placement/announcements/estimate-audience', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  uploadAnnouncementAttachment(announcementId, file) {
    const fd = new FormData();
    fd.append('file', file);
    return placementRequest(`/api/placement/announcements/${encodeURIComponent(announcementId)}/attachments`, {
      method: 'POST',
      body: fd,
    });
  },

  removeAnnouncementAttachment(announcementId, attachmentId) {
    return placementRequest(
      `/api/placement/announcements/${encodeURIComponent(announcementId)}/attachments/${encodeURIComponent(attachmentId)}`,
      { method: 'DELETE' }
    );
  },

  downloadOfficerAttachment(announcementId, attachmentId, filename = 'attachment') {
    return this._downloadAuthFile(
      `/api/placement/announcements/${encodeURIComponent(announcementId)}/attachments/${encodeURIComponent(attachmentId)}`,
      filename
    );
  },

  getAnnouncementCategories() {
    return placementRequest('/api/placement/announcements/categories');
  },

  updateAnnouncementCategories(categories) {
    return placementRequest('/api/placement/announcements/categories', {
      method: 'PUT',
      body: JSON.stringify({ categories }),
    });
  },

  // ── Settings, RBAC, Users, Departments, Academic Years & Audit Logs ────────

  getMyPermissions() {
    return placementRequest('/api/placement/settings/me/permissions');
  },

  resetGeneralSettings() {
    return placementRequest('/api/placement/settings/general/reset', {
      method: 'POST',
    });
  },

  uploadCollegeLogo(file) {
    const fd = new FormData();
    fd.append('file', file);
    return placementRequest('/api/placement/settings/logo', {
      method: 'POST',
      body: fd,
    });
  },

  updateNotificationSettings(payload) {
    return placementRequest('/api/placement/settings/notifications', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  updateSecuritySettings(payload) {
    return placementRequest('/api/placement/settings/security', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  getLoginActivity(limit = 30) {
    return placementRequest(`/api/placement/settings/security/login-activity?limit=${limit}`);
  },

  getDataManagement() {
    return placementRequest('/api/placement/settings/data-management');
  },

  updateDataManagement(payload) {
    return placementRequest('/api/placement/settings/data-management', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  exportSettingsStudents(format = 'csv') {
    return this._downloadAuthFile(
      `/api/placement/settings/data-management/export-students?format=${encodeURIComponent(format)}`,
      `College_Students_Export.${format}`
    );
  },

  getSettingsUsers() {
    return placementRequest('/api/placement/settings/users');
  },

  createSettingsUser(payload) {
    return placementRequest('/api/placement/settings/users', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateSettingsUser(userId, payload) {
    return placementRequest(`/api/placement/settings/users/${encodeURIComponent(userId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  toggleSettingsUserActive(userId, isActive) {
    return placementRequest(
      `/api/placement/settings/users/${encodeURIComponent(userId)}/toggle-active?is_active=${Boolean(isActive)}`,
      { method: 'PATCH' }
    );
  },

  resetSettingsUserPassword(userId, newPassword) {
    return placementRequest(`/api/placement/settings/users/${encodeURIComponent(userId)}/reset-password`, {
      method: 'POST',
      body: JSON.stringify({ new_password: newPassword }),
    });
  },

  getSettingsRoles() {
    return placementRequest('/api/placement/settings/roles');
  },

  createSettingsRole(payload) {
    return placementRequest('/api/placement/settings/roles', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  getPermissionsMatrix() {
    return placementRequest('/api/placement/settings/permissions');
  },

  updateRolePermissions(roleName, permissions) {
    return placementRequest('/api/placement/settings/permissions', {
      method: 'PUT',
      body: JSON.stringify({ role_name: roleName, permissions }),
    });
  },

  getSettingsDepartments() {
    return placementRequest('/api/placement/settings/departments');
  },

  createSettingsDepartment(payload) {
    return placementRequest('/api/placement/settings/departments', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateSettingsDepartment(deptId, payload) {
    return placementRequest(`/api/placement/settings/departments/${encodeURIComponent(deptId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  toggleSettingsDepartmentActive(deptId, isActive) {
    return placementRequest(
      `/api/placement/settings/departments/${encodeURIComponent(deptId)}/toggle-active?is_active=${Boolean(isActive)}`,
      { method: 'PATCH' }
    );
  },

  getAcademicYears() {
    return placementRequest('/api/placement/settings/academic-years');
  },

  createAcademicYear(payload) {
    return placementRequest('/api/placement/settings/academic-years', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateAcademicYear(yearId, payload) {
    return placementRequest(`/api/placement/settings/academic-years/${encodeURIComponent(yearId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  deleteAcademicYear(yearId) {
    return placementRequest(`/api/placement/settings/academic-years/${encodeURIComponent(yearId)}`, {
      method: 'DELETE',
    });
  },

  getAuditLogs(params = {}) {
    return placementRequest(`/api/placement/settings/audit-logs${this._analyticsQs(params)}`);
  },

  exportAuditLogsCsv(params = {}) {
    return this._downloadAuthFile(
      `/api/placement/settings/audit-logs/export${this._analyticsQs(params)}`,
      'Placement_Audit_Logs.csv'
    );
  },
};
