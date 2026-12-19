/**
 * BIMBA AI 2.0 — Real JWT Authentication Configuration
 * -----------------------------------------------------
 * Connects exclusively to FastAPI + MongoDB authentication endpoints:
 *   POST /api/v1/auth/register
 *   POST /api/v1/auth/login
 *   GET  /api/v1/auth/me
 */

const SESSION_KEY = 'bimba_auth_session';
export const API_BASE_URL = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');

async function parseErrorResponse(res, fallbackMsg) {
  try {
    const data = await res.json();
    if (typeof data?.detail === 'string') return data.detail;
    if (Array.isArray(data?.detail)) {
      return data.detail.map((d) => d.msg || JSON.stringify(d)).join('; ');
    }
    return data?.message || fallbackMsg;
  } catch {
    return fallbackMsg;
  }
}

export async function fetchCurrentUser(accessToken) {
  const res = await fetch(`${API_BASE_URL}/api/v1/auth/me`, {
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
  });
  if (!res.ok) {
    const msg = await parseErrorResponse(res, 'Failed to verify user session.');
    throw new Error(msg);
  }
  const profile = await res.json();
  return {
    id: profile.id,
    name: profile.full_name,
    full_name: profile.full_name,
    email: profile.email,
    username: profile.username || '',
    rawRole: profile.role || 'student',
    role: profile.role === 'student' ? 'Student Candidate' : profile.role,
    isPlatformAdmin: Boolean(profile.is_platform_admin),
    collegeId: profile.college_id || '',
    collegeName: profile.college_name || '',
    avatar: (profile.full_name || profile.username || profile.email || 'U').charAt(0).toUpperCase(),
  };
}

export async function loginWithBackend(identifier, password) {
  const cleanIdent = (identifier || '').trim().toLowerCase();
  const cleanPass = password || '';

  if (!cleanIdent || !cleanPass) {
    throw new Error('Please enter both username/email and password.');
  }

  const payload = cleanIdent.includes('@')
    ? { email: cleanIdent, password: cleanPass }
    : { username: cleanIdent, password: cleanPass };

  let res;
  try {
    res = await fetch(`${API_BASE_URL}/api/v1/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new Error('Cannot reach Bimba AI backend server. Ensure FastAPI is running on port 8000.');
  }

  if (!res.ok) {
    if (res.status >= 500) {
      throw new Error('Backend server or MongoDB connection error. Verify FastAPI and Atlas connection.');
    }
    const msg = await parseErrorResponse(res, 'Incorrect email or password.');
    throw new Error(msg);
  }

  const tokenData = await res.json();
  const user = await fetchCurrentUser(tokenData.access_token);

  return {
    authenticated: true,
    user,
    token: tokenData.access_token,
    expiresIn: tokenData.expires_in,
    timestamp: new Date().toISOString(),
  };
}

export async function registerWithBackend(fullName, email, password) {
  const cleanName = (fullName || '').trim();
  const cleanEmail = (email || '').trim().toLowerCase();
  const cleanPass = password || '';

  if (cleanName.length < 2) {
    throw new Error('Full name must be at least 2 characters.');
  }
  if (!cleanEmail.includes('@')) {
    throw new Error('Please enter a valid email address.');
  }
  if (cleanPass.length < 8) {
    throw new Error('Password must be at least 8 characters long.');
  }

  let res;
  try {
    res = await fetch(`${API_BASE_URL}/api/v1/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        full_name: cleanName,
        email: cleanEmail,
        password: cleanPass,
      }),
    });
  } catch {
    throw new Error('Cannot reach Bimba AI backend server. Ensure FastAPI is running on port 8000.');
  }

  if (!res.ok) {
    if (res.status >= 500) {
      throw new Error('Backend server or MongoDB connection error. Verify FastAPI and Atlas connection.');
    }
    const msg = await parseErrorResponse(res, 'Registration failed. Please verify your details.');
    throw new Error(msg);
  }

  const tokenData = await res.json();
  const user = await fetchCurrentUser(tokenData.access_token);

  return {
    authenticated: true,
    user,
    token: tokenData.access_token,
    expiresIn: tokenData.expires_in,
    timestamp: new Date().toISOString(),
  };
}

export function saveSession(authData, rememberMe = true) {
  try {
    clearSession();
    const dataStr = JSON.stringify(authData);
    if (rememberMe) {
      localStorage.setItem(SESSION_KEY, dataStr);
    } else {
      sessionStorage.setItem(SESSION_KEY, dataStr);
    }
  } catch (err) {
    console.warn('Session storage error:', err);
  }
}

export function getSession() {
  try {
    const raw = localStorage.getItem(SESSION_KEY) || sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed?.authenticated || !parsed?.token || parsed.token === 'demo-jwt-token-bimba-2026') {
      clearSession();
      return null;
    }
    return parsed;
  } catch (err) {
    console.warn('Session retrieval error:', err);
    return null;
  }
}

export function getAuthToken() {
  const session = getSession();
  return session?.token || null;
}

export function clearSession() {
  try {
    localStorage.removeItem(SESSION_KEY);
    sessionStorage.removeItem(SESSION_KEY);
  } catch (err) {
    console.warn('Session clearing error:', err);
  }
}
