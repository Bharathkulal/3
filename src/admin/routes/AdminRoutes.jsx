import React, { lazy } from 'react';
import { Navigate, Route, useLocation } from 'react-router-dom';

const AdminLayout = lazy(() => import('../components/AdminLayout'));
const AdminDashboard = lazy(() => import('../pages/Dashboard'));
const UserManagement = lazy(() => import('../pages/UserManagement'));
const PlacementManagement = lazy(() => import('../pages/PlacementManagement'));
const ResumeManagement = lazy(() => import('../pages/ResumeManagement'));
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
      <Route path="users" element={<UserManagement />} />
      <Route path="placement" element={<PlacementManagement />} />
      <Route path="placements" element={<Navigate to="/admin/placement" replace />} />
      <Route path="resumes" element={<ResumeManagement />} />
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
