/**
 * src/services/careerApi.js
 * -------------------------
 * Authenticated API client for Dashboard, AI Career Assistant, Jobs & Internships, and Profile.
 */
import { API_BASE_URL, clearSession, getAuthToken } from '../config/authConfig';
import { ApiError } from './resumeApi';

async function careerRequest(path, options = {}) {
  const token = getAuthToken();
  if (!token) {
    throw new ApiError('Please sign in with a valid account to load your data.', 401);
  }

  const headers = new Headers(options.headers || {});
  headers.set('Authorization', `Bearer ${token}`);
  if (!(options.body instanceof FormData) && !headers.has('Content-Type') && options.body) {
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
      const data = rawText ? JSON.parse(rawText) : null;
      if (typeof data?.detail === 'string') msg = data.detail;
      else if (Array.isArray(data?.detail)) {
        msg = data.detail.map((d) => d.msg || JSON.stringify(d)).join('; ');
      }
    } catch {
      // ignore non-JSON body (e.g., Vite proxy ECONNREFUSED 500)
    }
    if (!msg) {
      if (res.status === 500 || res.status === 502 || res.status === 504) {
        msg = 'Backend API server is offline on port 8000. Start FastAPI (uvicorn app.main:app --port 8000) and click Retry.';
      } else {
        msg = `Request failed (${res.status})`;
      }
    }
    throw new ApiError(msg, res.status);
  }

  if (res.status === 204) return null;
  return res.json();
}

export const dashboardApi = {
  getSummary() {
    return careerRequest('/api/v1/dashboard/');
  },

  getNotifications() {
    return careerRequest('/api/v1/dashboard/notifications');
  },

  markNotificationRead(notificationId) {
    return careerRequest(`/api/v1/dashboard/notifications/${encodeURIComponent(notificationId)}/read`, {
      method: 'PATCH',
    });
  },
};

export const aiAssistantApi = {
  listConversations() {
    return careerRequest('/api/v1/ai-assistant/conversations');
  },

  getConversation(id) {
    return careerRequest(`/api/v1/ai-assistant/conversations/${id}`);
  },

  deleteConversation(id) {
    return careerRequest(`/api/v1/ai-assistant/conversations/${id}`, {
      method: 'DELETE',
    });
  },

  sendMessage({ message, conversationId = null, resumeId = null, regenerate = false, file = null }) {
    const form = new FormData();
    form.append('message', message);
    if (conversationId) form.append('conversation_id', conversationId);
    if (resumeId) form.append('resume_id', resumeId);
    form.append('regenerate', regenerate ? 'true' : 'false');
    if (file) form.append('file', file);

    return careerRequest('/api/v1/ai-assistant/chat', {
      method: 'POST',
      body: form,
    });
  },
};

export const jobsApi = {
  listJobs(params = {}) {
    const qs = new URLSearchParams();
    if (params.q) qs.set('q', params.q);
    if (params.jobType && params.jobType !== 'all') qs.set('job_type', params.jobType);
    if (params.workMode && params.workMode !== 'all') qs.set('work_mode', params.workMode);
    if (params.location) qs.set('location', params.location);
    if (params.experienceLevel && params.experienceLevel !== 'all') {
      qs.set('experience_level', params.experienceLevel);
    }
    if (typeof params.minMatch === 'number' && params.minMatch > 0) {
      qs.set('min_match', String(params.minMatch));
    }
    if (params.skill) qs.set('skill', params.skill);
    if (params.salaryOnly) qs.set('salary_only', 'true');
    if (params.publishedWithinDays) {
      qs.set('published_within_days', String(params.publishedWithinDays));
    }
    if (params.fresherOnly) qs.set('fresher_only', 'true');
    if (params.savedOnly) qs.set('saved_only', 'true');
    if (params.appliedOnly) qs.set('applied_only', 'true');
    if (params.sortBy) qs.set('sort_by', params.sortBy);
    if (params.resumeId) qs.set('resume_id', params.resumeId);
    if (params.autoSync) qs.set('auto_sync', 'true');
    const queryStr = qs.toString();
    return careerRequest(`/api/v1/jobs/${queryStr ? `?${queryStr}` : ''}`);
  },

  getJobDetail(jobId, resumeId = null) {
    const qs = resumeId ? `?resume_id=${encodeURIComponent(resumeId)}` : '';
    return careerRequest(`/api/v1/jobs/${jobId}${qs}`);
  },

  analyzeJobWithAI(jobId, resumeId = null) {
    const qs = resumeId ? `?resume_id=${encodeURIComponent(resumeId)}` : '';
    return careerRequest(`/api/v1/jobs/${jobId}/ai-analyze${qs}`, { method: 'POST' });
  },

  getSourcesStatus() {
    return careerRequest('/api/v1/jobs/sources');
  },

  getIntelligence(resumeId = null) {
    const qs = resumeId ? `?resume_id=${encodeURIComponent(resumeId)}` : '';
    return careerRequest(`/api/v1/jobs/intelligence${qs}`);
  },

  getPreferences() {
    return careerRequest('/api/v1/jobs/preferences');
  },

  updatePreferences(payload) {
    return careerRequest('/api/v1/jobs/preferences', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  getPreferenceOptions() {
    return careerRequest('/api/v1/jobs/preferences/options');
  },

  syncLiveJobs() {
    return careerRequest('/api/v1/jobs/sync', { method: 'POST' });
  },

  saveJob(jobId) {
    return careerRequest(`/api/v1/jobs/${jobId}/save`, { method: 'POST' });
  },

  unsaveJob(jobId) {
    return careerRequest(`/api/v1/jobs/${jobId}/save`, { method: 'DELETE' });
  },

  applyToJob(jobId, payload = {}) {
    return careerRequest(`/api/v1/jobs/${jobId}/apply`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateApplicationStatus(jobId, payload) {
    return careerRequest(`/api/v1/jobs/${jobId}/application`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  getCampusDrives() {
    return careerRequest('/api/v1/jobs/campus-drives');
  },

  registerCampusDrive(driveId, payload = {}) {
    return careerRequest(`/api/v1/jobs/campus-drives/${encodeURIComponent(driveId)}/register`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  getCampusInterviews() {
    return careerRequest('/api/v1/jobs/campus-interviews');
  },
};

export const profileApi = {
  getProfile() {
    return careerRequest('/api/v1/profile/');
  },

  updateProfile(payload) {
    return careerRequest('/api/v1/profile/', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },
};

export const companiesApi = {
  listCompanies(q = '') {
    const qs = q ? `?q=${encodeURIComponent(q)}` : '';
    return careerRequest(`/api/v1/companies/${qs}`);
  },
};

export const applicationsApi = {
  getAnalytics() {
    return careerRequest('/api/applications/analytics');
  },

  list(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        qs.set(k, String(v));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return careerRequest(`/api/applications${suffix}`);
  },

  getDetail(applicationId) {
    return careerRequest(`/api/applications/${encodeURIComponent(applicationId)}`);
  },

  create(payload) {
    return careerRequest('/api/applications', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  trackFromJob(jobId, payload = { status: 'Interested', notes: '' }) {
    return careerRequest(`/api/applications/from-job/${encodeURIComponent(jobId)}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  update(applicationId, payload) {
    return careerRequest(`/api/applications/${encodeURIComponent(applicationId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  remove(applicationId) {
    return careerRequest(`/api/applications/${encodeURIComponent(applicationId)}`, {
      method: 'DELETE',
    });
  },

  updateStatus(applicationId, payload) {
    return careerRequest(`/api/applications/${encodeURIComponent(applicationId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  addInterview(applicationId, payload) {
    return careerRequest(`/api/applications/${encodeURIComponent(applicationId)}/interviews`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateInterview(applicationId, interviewId, payload) {
    return careerRequest(
      `/api/applications/${encodeURIComponent(applicationId)}/interviews/${encodeURIComponent(interviewId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }
    );
  },

  deleteInterview(applicationId, interviewId) {
    return careerRequest(
      `/api/applications/${encodeURIComponent(applicationId)}/interviews/${encodeURIComponent(interviewId)}`,
      { method: 'DELETE' }
    );
  },

  addReminder(applicationId, payload) {
    return careerRequest(`/api/applications/${encodeURIComponent(applicationId)}/reminders`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateReminder(applicationId, reminderId, payload) {
    return careerRequest(
      `/api/applications/${encodeURIComponent(applicationId)}/reminders/${encodeURIComponent(reminderId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }
    );
  },

  deleteReminder(applicationId, reminderId) {
    return careerRequest(
      `/api/applications/${encodeURIComponent(applicationId)}/reminders/${encodeURIComponent(reminderId)}`,
      { method: 'DELETE' }
    );
  },
};

export const announcementsApi = {
  list(params = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') {
        qs.set(k, String(v));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return careerRequest(`/api/announcements${suffix}`);
  },

  getDetail(announcementId) {
    return careerRequest(`/api/announcements/${encodeURIComponent(announcementId)}`);
  },

  markRead(announcementId) {
    return careerRequest(`/api/announcements/${encodeURIComponent(announcementId)}/read`, {
      method: 'PATCH',
    });
  },

  acknowledge(announcementId) {
    return careerRequest(`/api/announcements/${encodeURIComponent(announcementId)}/acknowledge`, {
      method: 'POST',
    });
  },

  async downloadAttachment(announcementId, attachmentId, filename = 'attachment') {
    const token = getAuthToken();
    if (!token) throw new ApiError('Please sign in first.', 401);
    const res = await fetch(
      `${API_BASE_URL}/api/announcements/${encodeURIComponent(announcementId)}/attachments/${encodeURIComponent(attachmentId)}`,
      { headers: { Authorization: `Bearer ${token}` } }
    );
    if (!res.ok) throw new ApiError('Unable to download attachment.', res.status);
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  async getAttachmentBlobUrl(announcementId, attachmentId) {
    const token = getAuthToken();
    if (!token) throw new ApiError('Please sign in first.', 401);
    const res = await fetch(
      `${API_BASE_URL}/api/announcements/${encodeURIComponent(announcementId)}/attachments/${encodeURIComponent(attachmentId)}`,
      { headers: { Authorization: `Bearer ${token}` } }
    );
    if (!res.ok) throw new ApiError('Unable to preview attachment.', res.status);
    const blob = await res.blob();
    return window.URL.createObjectURL(blob);
  },
};
