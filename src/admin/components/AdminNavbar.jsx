import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Menu,
  PanelLeft,
  Search,
  Bell,
  ChevronRight,
  ChevronDown,
  LogOut,
  Settings,
  LayoutDashboard,
  X,
  Activity,
} from 'lucide-react';
import { ADMIN_NAV_GROUPS } from './AdminSidebar';

const ROUTE_TITLES = {
  '/admin': 'Dashboard',
  '/admin/dashboard': 'Dashboard',
  '/admin/users': 'User Management',
  '/admin/placement': 'Placement Management',
  '/admin/placements': 'Placement Management',
  '/admin/resumes': 'Resume Management',
  '/admin/ai': 'AI Management',
  '/admin/ai-management': 'AI Management',
  '/admin/analytics': 'Reports & Analytics',
  '/admin/activity-logs': 'Activity Logs',
  '/admin/security': 'Authentication & Security',
  '/admin/settings': 'Settings & Configuration',
};

function formatRelativeTime(iso) {
  if (!iso) return '';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return '';
  const diffSec = Math.floor((Date.now() - dt.getTime()) / 1000);
  if (diffSec < 60) return 'Just now';
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return `${Math.floor(diffSec / 86400)}d ago`;
}

export default function AdminNavbar({
  user,
  onLogout,
  onToggleDesktopSidebar,
  onOpenMobileSidebar,
  notifications = [],
  globalSearch = '',
  onGlobalSearchChange,
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [searchFocused, setSearchFocused] = useState(false);

  const notifRef = useRef(null);
  const profileRef = useRef(null);
  const searchRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (notifRef.current && !notifRef.current.contains(e.target)) setNotifOpen(false);
      if (profileRef.current && !profileRef.current.contains(e.target)) setProfileOpen(false);
      if (searchRef.current && !searchRef.current.contains(e.target)) setSearchFocused(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const currentTitle = ROUTE_TITLES[location.pathname] || 'Dashboard';

  const quickNavMatches = useMemo(() => {
    const q = (globalSearch || '').trim().toLowerCase();
    if (!q) return [];
    const allItems = ADMIN_NAV_GROUPS.flatMap((g) =>
      g.items.map((item) => ({ ...item, group: g.heading }))
    );
    return allItems.filter(
      (i) => i.label.toLowerCase().includes(q) || i.group.toLowerCase().includes(q)
    );
  }, [globalSearch]);

  const adminName = user?.full_name || user?.name || 'Administrator';
  const adminRole =
    user?.rawRole === 'admin'
      ? 'Platform Admin'
      : user?.isPlatformAdmin
      ? 'Admin (Placement Lead)'
      : 'Administrator';
  const initials = adminName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join('');

  return (
    <header className="sticky top-0 z-20 h-16 bg-white/95 backdrop-blur-xs border-b border-slate-200 px-3 sm:px-6 flex items-center justify-between gap-2 sm:gap-4">
      {/* Left: Toggle + Breadcrumb */}
      <div className="flex items-center gap-2 sm:gap-3 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileSidebar}
          aria-label="Open navigation menu"
          className="lg:hidden p-2 rounded-lg text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition cursor-pointer shrink-0"
        >
          <Menu className="w-5 h-5" />
        </button>

        <button
          type="button"
          onClick={onToggleDesktopSidebar}
          aria-label="Toggle sidebar"
          className="hidden lg:inline-flex p-2 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition cursor-pointer shrink-0"
        >
          <PanelLeft className="w-[18px] h-[18px]" />
        </button>

        <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-sm min-w-0">
          <Link
            to="/admin/dashboard"
            className="hidden sm:inline text-slate-500 hover:text-slate-800 transition font-medium"
          >
            Admin
          </Link>
          <ChevronRight className="hidden sm:inline w-3.5 h-3.5 text-slate-400 shrink-0" />
          <span className="font-semibold text-slate-900 truncate">{currentTitle}</span>
        </nav>
      </div>

      {/* Center: Global Search */}
      <div ref={searchRef} className="relative flex-1 max-w-md hidden md:block">
        <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
        <input
          type="text"
          value={globalSearch}
          onChange={(e) => onGlobalSearchChange?.(e.target.value)}
          onFocus={() => setSearchFocused(true)}
          placeholder="Search pages, students, or metrics..."
          aria-label="Global admin search"
          className="w-full h-9 pl-9 pr-8 rounded-lg bg-slate-50 border border-slate-200 text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none focus:bg-white focus:border-orange-500 focus:ring-2 focus:ring-orange-500/15 transition"
        />
        {globalSearch && (
          <button
            type="button"
            onClick={() => onGlobalSearchChange?.('')}
            aria-label="Clear search"
            className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}

        {searchFocused && globalSearch.trim() && (
          <div className="absolute left-0 right-0 mt-1.5 bg-white border border-slate-200 rounded-xl shadow-lg overflow-hidden z-40">
            <div className="px-3 py-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400 border-b border-slate-100">
              Quick Navigation
            </div>
            {quickNavMatches.length > 0 ? (
              <div className="py-1">
                {quickNavMatches.map((item) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.to}
                      type="button"
                      onClick={() => {
                        navigate(item.to);
                        setSearchFocused(false);
                        onGlobalSearchChange?.('');
                      }}
                      className="w-full px-3 py-2 flex items-center gap-2.5 text-left text-sm text-slate-700 hover:bg-orange-50 hover:text-orange-700 transition cursor-pointer"
                    >
                      <Icon className="w-4 h-4 text-slate-400" />
                      <span className="font-medium">{item.label}</span>
                      <span className="ml-auto text-[10px] uppercase tracking-wider text-slate-400">
                        {item.group}
                      </span>
                    </button>
                  );
                })}
              </div>
            ) : (
              <div className="px-3 py-3 text-xs text-slate-500">
                No matching admin pages. On Dashboard, this query also filters recent students.
              </div>
            )}
          </div>
        )}
      </div>

      {/* Right: Notifications + Profile */}
      <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
        {/* Notification Dropdown */}
        <div ref={notifRef} className="relative">
          <button
            type="button"
            onClick={() => {
              setNotifOpen((prev) => !prev);
              setProfileOpen(false);
            }}
            aria-label="Notifications"
            className="relative p-2 rounded-lg text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition cursor-pointer"
          >
            <Bell className="w-[18px] h-[18px]" />
            {notifications.length > 0 && (
              <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-orange-600 ring-2 ring-white" />
            )}
          </button>

          {notifOpen && (
            <div className="absolute right-0 mt-2 w-80 max-w-[calc(100vw-24px)] bg-white border border-slate-200 rounded-xl shadow-lg overflow-hidden z-40">
              <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
                <span className="text-sm font-semibold text-slate-900">Recent Activity</span>
                <span className="text-[11px] font-medium text-slate-500">
                  {notifications.length} items
                </span>
              </div>
              <div className="max-h-72 overflow-y-auto divide-y divide-slate-100">
                {notifications.length === 0 ? (
                  <div className="px-4 py-8 text-center text-xs text-slate-500">
                    No recent platform notifications.
                  </div>
                ) : (
                  notifications.slice(0, 6).map((item) => (
                    <div key={item.id} className="px-4 py-3 hover:bg-slate-50 transition">
                      <div className="flex items-start gap-2.5">
                        <div className="w-7 h-7 rounded-lg bg-orange-50 text-orange-600 flex items-center justify-center shrink-0 mt-0.5">
                          <Activity className="w-3.5 h-3.5" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="text-xs font-semibold text-slate-800 truncate">
                            {item.title}
                          </div>
                          <div className="text-[11px] text-slate-500 line-clamp-2 mt-0.5">
                            {item.description}
                          </div>
                          <div className="text-[10px] text-slate-400 mt-1">
                            {formatRelativeTime(item.timestamp)}
                          </div>
                        </div>
                      </div>
                    </div>
                  ))
                )}
              </div>
              <Link
                to="/admin/activity-logs"
                onClick={() => setNotifOpen(false)}
                className="block px-4 py-2.5 text-center text-xs font-semibold text-orange-600 hover:bg-orange-50 border-t border-slate-100 transition"
              >
                View all activity logs
              </Link>
            </div>
          )}
        </div>

        {/* Profile Dropdown */}
        <div ref={profileRef} className="relative">
          <button
            type="button"
            onClick={() => {
              setProfileOpen((prev) => !prev);
              setNotifOpen(false);
            }}
            aria-label="Admin profile menu"
            className="flex items-center gap-2 pl-1.5 pr-2 py-1 rounded-lg hover:bg-slate-100 transition cursor-pointer"
          >
            <div className="w-8 h-8 rounded-full bg-orange-600 text-white text-xs font-bold flex items-center justify-center shrink-0">
              {initials || 'AD'}
            </div>
            <div className="hidden sm:block text-left min-w-0 max-w-[140px]">
              <div className="text-xs font-semibold text-slate-900 truncate leading-tight">
                {adminName}
              </div>
              <div className="text-[10px] text-slate-500 truncate leading-tight mt-0.5">
                {adminRole}
              </div>
            </div>
            <ChevronDown className="hidden sm:block w-3.5 h-3.5 text-slate-400" />
          </button>

          {profileOpen && (
            <div className="absolute right-0 mt-2 w-56 bg-white border border-slate-200 rounded-xl shadow-lg overflow-hidden z-40">
              <div className="px-4 py-3 border-b border-slate-100">
                <div className="text-sm font-semibold text-slate-900 truncate">{adminName}</div>
                <div className="text-xs text-slate-500 truncate">{user?.email || ''}</div>
                <span className="inline-flex mt-1.5 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-orange-50 text-orange-700 border border-orange-200/70">
                  {adminRole}
                </span>
              </div>
              <div className="py-1">
                <Link
                  to="/admin/dashboard"
                  onClick={() => setProfileOpen(false)}
                  className="flex items-center gap-2.5 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 transition"
                >
                  <LayoutDashboard className="w-3.5 h-3.5 text-slate-400" />
                  Dashboard Overview
                </Link>
                <Link
                  to="/admin/settings"
                  onClick={() => setProfileOpen(false)}
                  className="flex items-center gap-2.5 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 transition"
                >
                  <Settings className="w-3.5 h-3.5 text-slate-400" />
                  Admin Settings
                </Link>
              </div>
              <div className="border-t border-slate-100 py-1">
                <button
                  type="button"
                  onClick={() => {
                    setProfileOpen(false);
                    onLogout?.();
                  }}
                  className="w-full flex items-center gap-2.5 px-4 py-2 text-xs font-semibold text-red-600 hover:bg-red-50 transition cursor-pointer"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  Logout
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
