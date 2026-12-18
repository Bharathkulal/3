import React, { useCallback, useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { placementApi } from '../services/placementApi';
import {
  LayoutDashboard,
  Users,
  CheckSquare,
  Building2,
  CalendarRange,
  FileSpreadsheet,
  ListChecks,
  Award,
  BarChart3,
  Download,
  UserCircle2,
  Settings,
  Bell,
  Menu,
  X,
  LogOut,
  ChevronDown,
  Sparkles,
  GraduationCap,
  Briefcase,
  CalendarCheck,
  Megaphone,
} from 'lucide-react';

const NAV_SECTIONS = [
  {
    heading: 'MAIN',
    items: [{ label: 'Dashboard', to: '/placement/dashboard', icon: LayoutDashboard, live: true, mod: 'dashboard' }],
  },
  {
    heading: 'STUDENTS',
    items: [
      { label: 'All Students', to: '/placement/students', icon: Users, live: true, mod: 'student_management' },
      { label: 'Eligibility', to: '/placement/eligibility', icon: CheckSquare, live: false, mod: 'student_management' },
    ],
  },
  {
    heading: 'RECRUITMENT',
    items: [
      { label: 'Companies', to: '/placement/companies', icon: Building2, live: true, mod: 'company_management' },
      { label: 'Jobs & Internships', to: '/placement/opportunities', icon: Briefcase, live: true, mod: 'job_internship_management' },
      { label: 'Placement Drives', to: '/placement/drives', icon: CalendarRange, live: true, mod: 'placement_drives' },
      { label: 'Interviews', to: '/placement/interviews', icon: CalendarCheck, live: true, mod: 'interview_management' },
      { label: 'Applications', to: '/placement/applications', icon: FileSpreadsheet, live: false, mod: 'application_tracking' },
      { label: 'Shortlisting', to: '/placement/shortlisting', icon: ListChecks, live: false, mod: 'placement_drives' },
      { label: 'Results', to: '/placement/results', icon: Award, live: false, mod: 'placement_drives' },
    ],
  },
  {
    heading: 'REPORTS',
    items: [
      { label: 'Analytics', to: '/placement/analytics', icon: BarChart3, live: true, mod: 'placement_analytics' },
      { label: 'Export Reports', to: '/placement/reports', icon: Download, live: true, mod: 'reports_export' },
    ],
  },
  {
    heading: 'COMMUNICATION',
    items: [
      { label: 'Announcements', to: '/placement/announcements', icon: Megaphone, live: true, mod: 'announcements' },
    ],
  },
  {
    heading: 'SETTINGS',
    items: [
      { label: 'Profile', to: '/placement/profile', icon: UserCircle2, live: true },
      { label: 'Settings', to: '/placement/settings', icon: Settings, live: true, mod: 'settings' },
    ],
  },
];

export default function PlacementLayout({ user, onLogout }) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [recentNotifications, setRecentNotifications] = useState([]);
  const [academicYear, setAcademicYear] = useState('');
  const [adminRole, setAdminRole] = useState('Super Admin');
  const [permissions, setPermissions] = useState(null);
  const navigate = useNavigate();

  const refreshPermissions = useCallback(() => {
    placementApi
      .getMyPermissions()
      .then((res) => {
        if (res?.admin_role) setAdminRole(res.admin_role);
        if (res?.permissions) setPermissions(res.permissions);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    refreshPermissions();
  }, [refreshPermissions]);

  const hasPermission = useCallback(
    (mod, act = 'view') => {
      if (!mod) return true;
      if (adminRole === 'Super Admin' || !permissions) return true;
      return Boolean(permissions?.[mod]?.[act]);
    },
    [adminRole, permissions]
  );

  const officerName = user?.full_name || user?.name || 'Placement Officer';
  const collegeName = user?.collegeName || 'Authorized College Portal';

  const SidebarBody = ({ onItemClick }) => (
    <div className="flex flex-col h-full bg-white text-slate-900">
      {/* Brand Block */}
      <div className="px-5 py-5 border-b border-slate-200 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-orange-600 text-white flex items-center justify-center shadow-xs">
            <Sparkles className="w-4 h-4" />
          </div>
          <div>
            <div className="text-sm font-extrabold tracking-tight text-slate-900 leading-none">
              BIMBA AI
            </div>
            <div className="text-[10px] font-semibold uppercase tracking-widest text-orange-600 mt-1">
              PLACEMENT PORTAL
            </div>
          </div>
        </div>
        {onItemClick && (
          <button
            type="button"
            onClick={onItemClick}
            aria-label="Close navigation drawer"
            className="lg:hidden p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      {/* Navigation Sections */}
      <nav aria-label="Placement Portal Navigation" className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {NAV_SECTIONS.map((group) => {
          const visibleItems = group.items.filter((item) => hasPermission(item.mod, 'view'));
          if (visibleItems.length === 0) return null;
          return (
          <div key={group.heading} className="space-y-1">
            <div className="px-3 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              {group.heading}
            </div>
            {visibleItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={() => onItemClick && onItemClick()}
                  className={({ isActive }) =>
                    `flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs transition-colors ${
                      isActive
                        ? 'bg-orange-50 text-orange-700 font-semibold border border-orange-200'
                        : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100 border border-transparent'
                    }`
                  }
                >
                  <span className="flex items-center gap-2.5 min-w-0">
                    <Icon className="w-4 h-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </span>
                  {!item.live && (
                    <span className="text-[9px] font-medium uppercase px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 shrink-0">
                      Soon
                    </span>
                  )}
                </NavLink>
              );
            })}
          </div>
          );
        })}
      </nav>

      {/* College Identity Footer */}
      <div className="p-4 border-t border-slate-200 bg-slate-50/70">
        <div className="flex items-start gap-2.5 text-xs">
          <GraduationCap className="w-4 h-4 text-orange-600 shrink-0 mt-0.5" />
          <div className="min-w-0">
            <div className="font-semibold text-slate-800 truncate">{collegeName}</div>
            <div className="text-[11px] text-slate-500 truncate">{officerName} • {adminRole}</div>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-[#111827] flex font-['Inter',sans-serif] overflow-x-hidden">
      {/* Desktop Fixed Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 border-r border-slate-200 bg-white sticky top-0 h-screen">
        <SidebarBody />
      </aside>

      {/* Mobile Drawer Sidebar */}
      <AnimatePresence>
        {mobileMenuOpen && (
          <div className="lg:hidden fixed inset-0 z-50 flex">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileMenuOpen(false)}
              className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs"
            />
            <motion.aside
              initial={{ x: -280 }}
              animate={{ x: 0 }}
              exit={{ x: -280 }}
              transition={{ duration: 0.2 }}
              className="relative z-10 w-72 max-w-[85vw] h-full bg-white border-r border-slate-200 shadow-xl"
            >
              <SidebarBody onItemClick={() => setMobileMenuOpen(false)} />
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top SaaS Header */}
        <header className="sticky top-0 z-30 bg-white/95 backdrop-blur-xs border-b border-slate-200 px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open menu"
              className="lg:hidden p-2 rounded-xl border border-slate-200 text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="min-w-0">
              <div className="text-xs font-semibold text-slate-900 truncate">{collegeName}</div>
              <div className="text-[11px] text-slate-500 hidden sm:block">
                Placement Officer Workspace {academicYear ? `• AY ${academicYear}` : ''}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            {/* Notification Bell */}
            <div className="relative">
              <button
                type="button"
                aria-label="Notifications"
                onClick={() => {
                  setNotifOpen((v) => !v);
                  setProfileMenuOpen(false);
                }}
                className="relative p-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 cursor-pointer"
              >
                <Bell className="w-4 h-4" />
                {recentNotifications.length > 0 && (
                  <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-orange-600 text-white text-[10px] font-bold flex items-center justify-center">
                    {Math.min(9, recentNotifications.length)}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-72 sm:w-80 bg-white rounded-2xl border border-slate-200 shadow-lg p-3 z-40">
                  <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                    <span className="text-xs font-bold text-slate-900">Placement Notifications</span>
                    <button
                      type="button"
                      onClick={() => setNotifOpen(false)}
                      className="text-slate-400 hover:text-slate-600 cursor-pointer"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  {recentNotifications.length === 0 ? (
                    <p className="py-5 text-center text-xs text-slate-500">
                      No recent placement notifications.
                    </p>
                  ) : (
                    <ul className="divide-y divide-slate-100 max-h-60 overflow-y-auto">
                      {recentNotifications.slice(0, 5).map((item) => (
                        <li key={item.id} className="py-2.5 text-xs">
                          <div className="font-medium text-slate-800">{item.title}</div>
                          {item.description && (
                            <div className="text-[11px] text-slate-500 mt-0.5 line-clamp-2">
                              {item.description}
                            </div>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>

            {/* Officer Profile Menu */}
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setProfileMenuOpen((v) => !v);
                  setNotifOpen(false);
                }}
                className="flex items-center gap-2 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 cursor-pointer"
              >
                <div className="w-7 h-7 rounded-lg bg-orange-600 text-white font-bold text-xs flex items-center justify-center">
                  {officerName.charAt(0).toUpperCase()}
                </div>
                <div className="hidden sm:block text-left">
                  <div className="text-xs font-semibold text-slate-900 leading-tight">
                    {officerName}
                  </div>
                  <div className="text-[10px] text-slate-500">Placement Officer</div>
                </div>
                <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
              </button>

              {profileMenuOpen && (
                <div className="absolute right-0 mt-2 w-48 bg-white rounded-2xl border border-slate-200 shadow-lg py-1.5 z-40 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      navigate('/placement/profile');
                    }}
                    className="w-full px-3.5 py-2 text-left text-slate-700 hover:bg-slate-50 flex items-center gap-2 cursor-pointer"
                  >
                    <UserCircle2 className="w-4 h-4 text-slate-500" />
                    <span>Officer Profile</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      navigate('/placement/settings');
                    }}
                    className="w-full px-3.5 py-2 text-left text-slate-700 hover:bg-slate-50 flex items-center gap-2 cursor-pointer"
                  >
                    <Settings className="w-4 h-4 text-slate-500" />
                    <span>Portal Settings</span>
                  </button>
                  <div className="my-1 border-t border-slate-100" />
                  <button
                    type="button"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      onLogout && onLogout();
                    }}
                    className="w-full px-3.5 py-2 text-left text-red-600 hover:bg-red-50 flex items-center gap-2 cursor-pointer"
                  >
                    <LogOut className="w-4 h-4" />
                    <span>Sign Out</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Page Body */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1400px] w-full mx-auto">
          <Outlet
            context={{
              user,
              setRecentNotifications,
              academicYear,
              setAcademicYear,
              adminRole,
              permissions,
              hasPermission,
              refreshPermissions,
            }}
          />
        </main>
      </div>
    </div>
  );
}
