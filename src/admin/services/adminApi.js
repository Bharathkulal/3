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
};
