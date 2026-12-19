/**
 * src/admin/services/adminApi.js
 * ------------------------------
 * Authenticated API client for the Bimba AI Admin Portal (`/api/admin/dashboard/*`).
 */
import { API_BASE_URL, clearSession, getAuthToken } from '../../config/authConfig';

export class AdminApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'AdminApiError';
    this.status = status;
  }
}

async function adminRequest(path, options = {}) {
  const token = getAuthToken();
  if (!token) {
    throw new AdminApiError('Please sign in to access the Admin Portal.', 401);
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
    throw new AdminApiError(
      'Cannot reach Bimba AI backend server. Ensure FastAPI is running on port 8000.',
      0
    );
  }

  if (res.status === 401) {
    clearSession();
    throw new AdminApiError('Your session has expired. Please sign in again.', 401);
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
          ? 'Access denied. Administrator authorization required.'
          : `Request failed (${res.status})`;
    }
    throw new AdminApiError(msg, res.status);
  }

  return res.json();
}

export const adminApi = {
  getOverview() {
    return adminRequest('/api/admin/dashboard/overview');
  },

  getUserStatistics(range = '6m') {
    return adminRequest(`/api/admin/dashboard/user-statistics?range=${encodeURIComponent(range)}`);
  },

  getResumeStatistics(range = '6m') {
    return adminRequest(`/api/admin/dashboard/resume-statistics?range=${encodeURIComponent(range)}`);
  },

  getApplicationStatistics(range = '6m') {
    return adminRequest(
      `/api/admin/dashboard/application-statistics?range=${encodeURIComponent(range)}`
    );
  },

  getPlatformActivity(range = '30d') {
    return adminRequest(`/api/admin/dashboard/platform-activity?range=${encodeURIComponent(range)}`);
  },

  getRecentUsers({ search = '', role = 'student', page = 1, pageSize = 5 } = {}) {
    const qs = new URLSearchParams();
    if (search) qs.set('search', search);
    if (role) qs.set('role', role);
    qs.set('page', String(page));
    qs.set('page_size', String(pageSize));
    return adminRequest(`/api/admin/dashboard/recent-users?${qs.toString()}`);
  },

  getRecentActivities(limit = 12) {
    return adminRequest(`/api/admin/dashboard/recent-activities?limit=${encodeURIComponent(limit)}`);
  },

  getSystemHealth() {
    return adminRequest('/api/admin/dashboard/system-health');
  },

  getAIStatistics() {
    return adminRequest('/api/admin/dashboard/ai-statistics');
  },

  // ── Stage 2: User Management ───────────────────────────────────────────────

  getUserManagementStats() {
    return adminRequest('/api/admin/users/statistics');
  },

  getUsers(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return adminRequest(`/api/admin/users${suffix}`);
  },

  getUserDetail(userId) {
    return adminRequest(`/api/admin/users/${encodeURIComponent(userId)}`);
  },

  updateUser(userId, payload) {
    return adminRequest(`/api/admin/users/${encodeURIComponent(userId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  updateUserStatus(userId, action, reason = '') {
    return adminRequest(`/api/admin/users/${encodeURIComponent(userId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ action, reason }),
    });
  },

  // ── Stage 2: Placement Management ──────────────────────────────────────────

  getPlacementOverview() {
    return adminRequest('/api/admin/placement/overview');
  },

  getPlacementColleges(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return adminRequest(`/api/admin/placement/colleges${suffix}`);
  },

  getPlacementCollegeDetail(collegeId) {
    return adminRequest(`/api/admin/placement/colleges/${encodeURIComponent(collegeId)}`);
  },

  updatePlacementCollegeStatus(collegeId, payload) {
    return adminRequest(`/api/admin/placement/colleges/${encodeURIComponent(collegeId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  getPlacementOfficers(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return adminRequest(`/api/admin/placement/officers${suffix}`);
  },

  updatePlacementOfficerStatus(officerId, isActive, reason = '') {
    return adminRequest(`/api/admin/placement/officers/${encodeURIComponent(officerId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active: Boolean(isActive), reason }),
    });
  },

  getPlacementDrives(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return adminRequest(`/api/admin/placement/drives${suffix}`);
  },

  getPlacementActivities(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return adminRequest(`/api/admin/placement/activities${suffix}`);
  },

  getPlacementStatistics() {
    return adminRequest('/api/admin/placement/statistics');
  },

  // ── Stage 2: Resume Management ─────────────────────────────────────────────

  getResumeAnalytics() {
    return adminRequest('/api/admin/resumes/statistics');
  },

  getResumes(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return adminRequest(`/api/admin/resumes${suffix}`);
  },

  getResumeDetail(resumeId) {
    return adminRequest(`/api/admin/resumes/${encodeURIComponent(resumeId)}`);
  },

  getResumeHistory(resumeId) {
    return adminRequest(`/api/admin/resumes/${encodeURIComponent(resumeId)}/history`);
  },

  getResumeAccess(resumeId) {
    return adminRequest(`/api/admin/resumes/${encodeURIComponent(resumeId)}/access`);
  },

  retryResume(resumeId) {
    return adminRequest(`/api/admin/resumes/${encodeURIComponent(resumeId)}/retry`, {
      method: 'POST',
    });
  },

  // ── Stage 3: AI Management ─────────────────────────────────────────────────

  getAIManagementOverview() {
    return adminRequest('/api/admin/ai/overview');
  },

  getAIProviders() {
    return adminRequest('/api/admin/ai/providers');
  },

  getAIConfig() {
    return adminRequest('/api/admin/ai/config');
  },

  updateAIConfig(payload) {
    return adminRequest('/api/admin/ai/config', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  testAIProvider(providerId) {
    return adminRequest(`/api/admin/ai/providers/${encodeURIComponent(providerId)}/test`, {
      method: 'POST',
    });
  },

  getAIRequests(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all' && v !== false) {
        qs.set(k, String(v));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return adminRequest(`/api/admin/ai/requests${suffix}`);
  },

  getAIAnalytics(range = '6m') {
    return adminRequest(`/api/admin/ai/analytics?range=${encodeURIComponent(range)}`);
  },

  // ── Stage 3: Reports & Analytics ───────────────────────────────────────────

  getAnalyticsOverview(range = '6m') {
    return adminRequest(`/api/admin/analytics/overview?range=${encodeURIComponent(range)}`);
  },

  getAnalyticsTrends(range = '6m') {
    return adminRequest(`/api/admin/analytics/trends?range=${encodeURIComponent(range)}`);
  },

  getAnalyticsDepartments() {
    return adminRequest('/api/admin/analytics/departments');
  },

  getAnalyticsFunnel() {
    return adminRequest('/api/admin/analytics/funnel');
  },

  getReportPreview(reportType = 'users') {
    return adminRequest(`/api/admin/analytics/reports/preview?report_type=${encodeURIComponent(reportType)}`);
  },

  async exportReport(reportType = 'users', format = 'csv') {
    const token = getAuthToken();
    if (!token) throw new AdminApiError('Please sign in to access the Admin Portal.', 401);
    const qs = new URLSearchParams({ report_type: reportType, format });
    const res = await fetch(`${API_BASE_URL}/api/admin/analytics/reports/export?${qs.toString()}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.status === 401) {
      clearSession();
      throw new AdminApiError('Your session has expired. Please sign in again.', 401);
    }
    if (!res.ok) {
      throw new AdminApiError(`Export failed (${res.status})`, res.status);
    }
    const blob = await res.blob();
    const disp = res.headers.get('Content-Disposition') || '';
    const match = disp.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || `bimba_${reportType}_report.${format}`;
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  // ── Stage 4: Activity Logs ─────────────────────────────────────────────────

  getActivityLogStats() {
    return adminRequest('/api/admin/activity-logs/statistics');
  },

  getActivityLogs(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return adminRequest(`/api/admin/activity-logs${suffix}`);
  },

  getActivityLogDetail(activityId) {
    return adminRequest(`/api/admin/activity-logs/${encodeURIComponent(activityId)}`);
  },

  // ── Stage 4: Settings & Configuration ──────────────────────────────────────

  getSettings() {
    return adminRequest('/api/admin/settings');
  },

  updateSettings(payload) {
    return adminRequest('/api/admin/settings', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  getSettingsHistory(limit = 30) {
    return adminRequest(`/api/admin/settings/history?limit=${encodeURIComponent(limit)}`);
  },

  // ── Stage 4: Authentication & Security ─────────────────────────────────────

  getSecurityOverview() {
    return adminRequest('/api/admin/security/overview');
  },

  getLoginActivity(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return adminRequest(`/api/admin/security/login-activity${suffix}`);
  },

  getSecurityEvents(limit = 40) {
    return adminRequest(`/api/admin/security/events?limit=${encodeURIComponent(limit)}`);
  },

  getSecurityAccounts(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return adminRequest(`/api/admin/security/accounts${suffix}`);
  },

  getActiveSessions() {
    return adminRequest('/api/admin/security/sessions');
  },

  revokeSession(sessionId) {
    return adminRequest(`/api/admin/security/sessions/${encodeURIComponent(sessionId)}`, {
      method: 'DELETE',
    });
  },

  revokeAllUserSessions(userId) {
    return adminRequest(`/api/admin/security/accounts/${encodeURIComponent(userId)}/sessions`, {
      method: 'DELETE',
    });
  },
};
