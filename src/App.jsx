import React, { Suspense, lazy, useState } from 'react';
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import LoadingScreen from './components/LoadingScreen';
import StudentLayout from './components/StudentLayout';
import { API_BASE_URL, getAuthToken, getSession, clearSession } from './config/authConfig';
import { isAdminUser, renderAdminRoutes } from './admin/routes/AdminRoutes';

const LandingPage = lazy(() => import('./LandingPage'));
const LoginPage = lazy(() => import('./components/LoginPage'));
const HomePage = lazy(() => import('./pages/HomePage'));
const ResumePage = lazy(() => import('./pages/ResumePage'));
const JobsPage = lazy(() => import('./pages/JobsPage'));
const ApplicationsPage = lazy(() => import('./pages/ApplicationsPage'));
const ApplicationDetailPage = lazy(() => import('./pages/ApplicationDetailPage'));
const AnnouncementsPage = lazy(() => import('./pages/AnnouncementsPage'));
const CompaniesPage = lazy(() => import('./pages/CompaniesPage'));
const AIAssistantPage = lazy(() => import('./pages/AIAssistantPage'));
const ProfilePage = lazy(() => import('./pages/ProfilePage'));

const PlacementLayout = lazy(() => import('./layouts/PlacementLayout'));
const PlacementDashboardPage = lazy(() => import('./pages/placement/PlacementDashboardPage'));
const PlacementStudentsPage = lazy(() => import('./pages/placement/PlacementStudentsPage'));
const PlacementStudentDetailPage = lazy(() => import('./pages/placement/PlacementStudentDetailPage'));
const PlacementCompaniesPage = lazy(() => import('./pages/placement/PlacementCompaniesPage'));
const PlacementCompanyDetailPage = lazy(() => import('./pages/placement/PlacementCompanyDetailPage'));
const PlacementOpportunitiesPage = lazy(() => import('./pages/placement/PlacementOpportunitiesPage'));
const PlacementOpportunityDetailPage = lazy(() => import('./pages/placement/PlacementOpportunityDetailPage'));
const PlacementDrivesPage = lazy(() => import('./pages/placement/PlacementDrivesPage'));
const PlacementDriveDetailPage = lazy(() => import('./pages/placement/PlacementDriveDetailPage'));
const PlacementInterviewsPage = lazy(() => import('./pages/placement/PlacementInterviewsPage'));
const PlacementInterviewDetailPage = lazy(() => import('./pages/placement/PlacementInterviewDetailPage'));
const PlacementAnalyticsPage = lazy(() => import('./pages/placement/PlacementAnalyticsPage'));
const PlacementAnnouncementsPage = lazy(() => import('./pages/placement/PlacementAnnouncementsPage'));
const PlacementAnnouncementDetailPage = lazy(() => import('./pages/placement/PlacementAnnouncementDetailPage'));
const PlacementProfilePage = lazy(() => import('./pages/placement/PlacementProfilePage'));
const PlacementSettingsPage = lazy(() => import('./pages/placement/PlacementSettingsPage'));
const PlacementComingSoonPage = lazy(() => import('./pages/placement/PlacementComingSoonPage'));

export function isPlacementOfficerUser(user) {
  return Boolean(
    user && (user.rawRole === 'placement_officer' || user.role === 'placement_officer')
  );
}

function RouteSuspenseFallback() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="min-h-[45vh] flex flex-col items-center justify-center gap-3 text-xs font-mono text-[#A0A0A0]"
    >
      <div className="w-7 h-7 rounded-full border-2 border-[#D6B46A] border-t-transparent animate-spin" />
      <span>Loading workspace...</span>
    </div>
  );
}

function StudentProtectedShell({ currentUser, onNavigate, onLogout, children }) {
  const location = useLocation();
  if (!currentUser) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (isAdminUser(currentUser)) {
    return <Navigate to="/admin/dashboard" replace />;
  }
  if (isPlacementOfficerUser(currentUser)) {
    return <Navigate to="/placement/dashboard" replace />;
  }
  return (
    <StudentLayout
      user={currentUser}
      activeRoute={location.pathname}
      onNavigate={onNavigate}
      onLogout={onLogout}
    >
      {children}
    </StudentLayout>
  );
}

function PlacementProtectedOutlet({ currentUser, onLogout }) {
  const location = useLocation();
  if (!currentUser) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (!isPlacementOfficerUser(currentUser)) {
    return <Navigate to="/home" replace />;
  }
  return <PlacementLayout user={currentUser} onLogout={onLogout} />;
}

function AppRoutesShell() {
  const [loading, setLoading] = useState(true);
  const [session, setSession] = useState(() => getSession());
  const currentUser = session?.user || null;
  const navigate = useNavigate();

  const navigateTo = (newRoute) => {
    navigate(newRoute);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleLoginSuccess = (loggedInUser) => {
    const freshSession = getSession();
    setSession(freshSession);
    const activeUser = freshSession?.user || loggedInUser;
    if (isAdminUser(activeUser)) {
      navigateTo('/admin/dashboard');
    } else if (isPlacementOfficerUser(activeUser)) {
      navigateTo('/placement/dashboard');
    } else {
      navigateTo('/home');
    }
  };

  const handleLogout = () => {
    const token = getAuthToken();
    if (token) {
      fetch(`${API_BASE_URL}/api/v1/auth/logout`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      }).catch(() => {});
    }
    clearSession();
    setSession(null);
    navigateTo('/');
  };

  return (
    <div className="relative min-h-screen bg-[#080808]">
      {/* Cinematic Intro Loading Screen */}
      <AnimatePresence mode="wait">
        {loading && (
          <motion.div
            key="loading-screen"
            className="fixed inset-0 z-50 bg-black overflow-hidden"
            initial={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1] }}
          >
            <LoadingScreen onAnimationComplete={() => setLoading(false)} />

            <button
              onClick={() => setLoading(false)}
              className="absolute bottom-6 right-6 z-50 text-xs font-semibold text-neutral-400 hover:text-white px-3.5 py-1.5 rounded-full bg-neutral-900/80 hover:bg-neutral-800 border border-neutral-700/60 transition backdrop-blur-xs cursor-pointer shadow-lg"
              title="Skip intro to landing page"
            >
              Skip Intro →
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Main Route Tree */}
      <Suspense fallback={<RouteSuspenseFallback />}>
        <Routes>
          <Route
            path="/"
            element={
              <LandingPage
                user={currentUser}
                onReplayIntro={() => setLoading(true)}
                onNavigateToLogin={() =>
                  navigateTo(
                    currentUser
                      ? isAdminUser(currentUser)
                        ? '/admin/dashboard'
                        : isPlacementOfficerUser(currentUser)
                        ? '/placement/dashboard'
                        : '/home'
                      : '/login'
                  )
                }
                onNavigateToDashboard={() =>
                  navigateTo(
                    isAdminUser(currentUser)
                      ? '/admin/dashboard'
                      : isPlacementOfficerUser(currentUser)
                      ? '/placement/dashboard'
                      : '/home'
                  )
                }
              />
            }
          />

          <Route
            path="/login"
            element={
              <LoginPage
                onBackToHome={() => navigateTo('/')}
                onLoginSuccess={handleLoginSuccess}
              />
            }
          />

          {/* Existing Student Portal Routes (Strictly Preserved) */}
          <Route
            path="/home"
            element={
              <StudentProtectedShell
                currentUser={currentUser}
                onNavigate={navigateTo}
                onLogout={handleLogout}
              >
                <HomePage user={currentUser} onNavigate={navigateTo} />
              </StudentProtectedShell>
            }
          />
          <Route
            path="/resume"
            element={
              <StudentProtectedShell
                currentUser={currentUser}
                onNavigate={navigateTo}
                onLogout={handleLogout}
              >
                <ResumePage user={currentUser} onNavigate={navigateTo} />
              </StudentProtectedShell>
            }
          />
          <Route
            path="/jobs"
            element={
              <StudentProtectedShell
                currentUser={currentUser}
                onNavigate={navigateTo}
                onLogout={handleLogout}
              >
                <JobsPage user={currentUser} onNavigate={navigateTo} />
              </StudentProtectedShell>
            }
          />
          <Route
            path="/applications"
            element={
              <StudentProtectedShell
                currentUser={currentUser}
                onNavigate={navigateTo}
                onLogout={handleLogout}
              >
                <ApplicationsPage user={currentUser} onNavigate={navigateTo} />
              </StudentProtectedShell>
            }
          />
          <Route
            path="/applications/:applicationId"
            element={
              <StudentProtectedShell
                currentUser={currentUser}
                onNavigate={navigateTo}
                onLogout={handleLogout}
              >
                <ApplicationDetailPage user={currentUser} onNavigate={navigateTo} />
              </StudentProtectedShell>
            }
          />
          <Route
            path="/ai-assistant"
            element={
              <StudentProtectedShell
                currentUser={currentUser}
                onNavigate={navigateTo}
                onLogout={handleLogout}
              >
                <AIAssistantPage user={currentUser} onNavigate={navigateTo} />
              </StudentProtectedShell>
            }
          />
          <Route
            path="/announcements"
            element={
              <StudentProtectedShell
                currentUser={currentUser}
                onNavigate={navigateTo}
                onLogout={handleLogout}
              >
                <AnnouncementsPage user={currentUser} onNavigate={navigateTo} />
              </StudentProtectedShell>
            }
          />
          <Route
            path="/companies"
            element={
              <StudentProtectedShell
                currentUser={currentUser}
                onNavigate={navigateTo}
                onLogout={handleLogout}
              >
                <CompaniesPage user={currentUser} onNavigate={navigateTo} />
              </StudentProtectedShell>
            }
          />
          <Route
            path="/profile"
            element={
              <StudentProtectedShell
                currentUser={currentUser}
                onNavigate={navigateTo}
                onLogout={handleLogout}
              >
                <ProfilePage
                  user={currentUser}
                  onLogout={handleLogout}
                  onNavigate={navigateTo}
                />
              </StudentProtectedShell>
            }
          />

          {/* Placement Officer Portal (Nested React Router Routes under /placement) */}
          <Route
            path="/placement"
            element={
              <PlacementProtectedOutlet currentUser={currentUser} onLogout={handleLogout} />
            }
          >
            <Route index element={<Navigate to="/placement/dashboard" replace />} />
            <Route path="dashboard" element={<PlacementDashboardPage />} />
            <Route path="profile" element={<PlacementProfilePage />} />
            <Route path="settings" element={<PlacementSettingsPage />} />

            <Route path="students" element={<PlacementStudentsPage />} />
            <Route path="students/:studentId" element={<PlacementStudentDetailPage />} />
            <Route path="eligibility" element={<PlacementComingSoonPage title="Eligibility" />} />
            <Route path="companies" element={<PlacementCompaniesPage />} />
            <Route path="companies/:companyId" element={<PlacementCompanyDetailPage />} />
            <Route path="opportunities" element={<PlacementOpportunitiesPage />} />
            <Route path="opportunities/:opportunityId" element={<PlacementOpportunityDetailPage />} />
            <Route path="drives" element={<PlacementDrivesPage />} />
            <Route path="drives/:driveId" element={<PlacementDriveDetailPage />} />
            <Route path="interviews" element={<PlacementInterviewsPage />} />
            <Route path="interviews/:interviewId" element={<PlacementInterviewDetailPage />} />
            <Route path="applications" element={<PlacementComingSoonPage title="Applications" />} />
            <Route path="shortlisting" element={<PlacementComingSoonPage title="Shortlisting" />} />
            <Route path="results" element={<PlacementComingSoonPage title="Results" />} />
            <Route path="analytics" element={<PlacementAnalyticsPage defaultTab="overview" />} />
            <Route path="reports" element={<PlacementAnalyticsPage defaultTab="reports" />} />
            <Route path="announcements" element={<PlacementAnnouncementsPage />} />
            <Route path="announcements/:announcementId" element={<PlacementAnnouncementDetailPage />} />
          </Route>

          {/* Admin Portal (Nested React Router Routes under /admin) */}
          {renderAdminRoutes(currentUser, handleLogout)}

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutesShell />
    </BrowserRouter>
  );
}
