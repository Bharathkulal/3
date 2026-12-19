import React, { lazy } from 'react';
import { Navigate, Route, useLocation } from 'react-router-dom';

const AdminLayout = lazy(() => import('../components/AdminLayout'));
const AdminDashboard = lazy(() => import('../pages/Dashboard'));
const StagePlaceholderPage = lazy(() => import('../pages/StagePlaceholderPage'));

export function isAdminUser(user) {
  if (!user) return false;
  const role = String(user.rawRole || user.role || '').toLowerCase();
  if (role === 'admin' || role === 'super_admin') return true;
  if (role === 'placement_officer' && Boolean(user.isPlatformAdmin)) return true;
  return false;
}

export function AdminProtectedOutlet({ currentUser, onLogout }) {
  const location = useLocation();
  if (!currentUser) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (!isAdminUser(currentUser)) {
    const role = String(currentUser.rawRole || currentUser.role || '').toLowerCase();
    if (role === 'placement_officer') {
      return <Navigate to="/placement/dashboard" replace />;
    }
    return <Navigate to="/home" replace />;
  }
  return <AdminLayout user={currentUser} onLogout={onLogout} />;
}

export function renderAdminRoutes(currentUser, onLogout) {
  return (
    <Route
      path="/admin"
      element={<AdminProtectedOutlet currentUser={currentUser} onLogout={onLogout} />}
    >
      <Route index element={<Navigate to="/admin/dashboard" replace />} />
      <Route path="dashboard" element={<AdminDashboard />} />
      <Route
        path="users"
        element={
          <StagePlaceholderPage
            title="User Management"
            description="Full user lifecycle administration, role management, and account controls will be delivered in the next stage."
          />
        }
      />
      <Route
        path="placements"
        element={
          <StagePlaceholderPage
            title="Placement Management"
            description="Cross-college placement drive oversight, company moderation, and campus placement workflows will be added in the next stage."
          />
        }
      />
      <Route
        path="resumes"
        element={
          <StagePlaceholderPage
            title="Resume Management"
            description="Resume processing queues, template governance, and parsing diagnostics will be delivered in the next stage."
          />
        }
      />
      <Route
        path="ai"
        element={
          <StagePlaceholderPage
            title="AI Management"
            description="AI provider configuration, fallback rules, rate limits, and detailed prompt latency analytics will be added in the next stage."
          />
        }
      />
      <Route
        path="analytics"
        element={
          <StagePlaceholderPage
            title="Reports & Analytics"
            description="Deep platform analytics, scheduled reports, and CSV/PDF export tools will be delivered in the next stage."
          />
        }
      />
      <Route
        path="activity-logs"
        element={
          <StagePlaceholderPage
            title="Activity Logs"
            description="Searchable platform-wide audit trails, security events, and login histories will be added in the next stage."
          />
        }
      />
      <Route
        path="settings"
        element={
          <StagePlaceholderPage
            title="Settings"
            description="Global platform settings, feature flags, security policies, and notification preferences will be delivered in the next stage."
          />
        }
      />
    </Route>
  );
}
