import React, { useEffect, useState } from 'react';
import { Sparkles, LogOut, Bell, X, Check, Briefcase } from 'lucide-react';
import collegeLogo from '../assets/college-logo.jpg';
import { dashboardApi } from '../services/careerApi';

export default function StudentNavbar({
  user,
  activeRoute = '/home',
  onNavigate,
  onLogout,
}) {
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifState, setNotifState] = useState({ unread_count: 0, items: [] });

  useEffect(() => {
    let active = true;
    dashboardApi
      .getNotifications()
      .then((res) => {
        if (active && res) {
          setNotifState({
            unread_count: res.unread_count || 0,
            items: Array.isArray(res.items) ? res.items : [],
          });
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [activeRoute]);

  const handleMarkRead = async (item) => {
    if (!item.is_read) {
      try {
        await dashboardApi.markNotificationRead(item.id);
        setNotifState((prev) => ({
          unread_count: Math.max(0, prev.unread_count - 1),
          items: prev.items.map((n) => (n.id === item.id ? { ...n, is_read: true } : n)),
        }));
      } catch {
        // ignore read error cleanly
      }
    }
    setNotifOpen(false);
    if (onNavigate) {
      if (item.announcement_id) {
        onNavigate('/announcements');
      } else if (item.application_id) {
        onNavigate(`/applications/${item.application_id}`);
      } else {
        onNavigate('/jobs');
      }
    }
  };
  const studentName = user?.name || 'Admin Student';
  const studentRole = user?.program || 'BCA AI-ML (2026 Batch)';

  const navLinks = [
    { label: 'Home', route: '/home' },
    { label: 'Resume', route: '/resume' },
    { label: 'Jobs', route: '/jobs' },
    { label: 'Applications', route: '/applications' },
    { label: 'Announcements', route: '/announcements' },
    { label: 'Companies', route: '/companies' },
    { label: 'Profile', route: '/profile' },
  ];

  return (
    <header className="sticky top-0 z-30 bg-[#080808]/95 backdrop-blur-md border-b border-[#292929] px-4 sm:px-6 lg:px-8">
      <div className="max-w-7xl mx-auto flex items-center justify-between h-16 sm:h-20">
        {/* Brand & Context */}
        <div className="flex items-center gap-3 sm:gap-6">
          <a
            href="/home"
            onClick={(e) => {
              e.preventDefault();
              onNavigate && onNavigate('/home');
            }}
            className="flex items-center gap-2.5 group cursor-pointer"
          >
            <div className="w-9 h-9 sm:w-10 sm:h-10 rounded-xl bg-gradient-to-br from-[#1C1C1C] to-[#121212] border border-[#E5C34B]/40 flex items-center justify-center text-[#E5C34B] shadow-sm">
              <Sparkles className="w-5 h-5 text-[#E5C34B]" />
            </div>
            <div className="flex flex-col">
              <div className="flex items-center gap-1.5">
                <span className="font-extrabold text-xl tracking-tight text-white font-['Inter',sans-serif]">
                  BIMBA
                </span>
                <span className="text-[11px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded-md bg-[#121212] text-[#E5C34B] border border-[#E5C34B]/30">
                  AI
                </span>
              </div>
              <span className="text-[10px] text-[#A1A1A1] font-mono tracking-wide hidden sm:inline">
                STUDENT PORTAL
              </span>
            </div>
          </a>

          <div className="hidden md:block h-6 w-[1px] bg-[#292929]" />

          {/* Desktop Navigation Links */}
          <nav className="hidden md:flex items-center gap-1 text-xs font-semibold text-[#A1A1A1]">
            {navLinks.map((tab) => {
              const isActive =
                activeRoute === tab.route ||
                (tab.route !== '/home' && activeRoute.startsWith(`${tab.route}/`));
              return (
                <button
                  key={tab.route}
                  onClick={() => onNavigate && onNavigate(tab.route)}
                  className={`capitalize px-3.5 py-2 rounded-lg transition-colors cursor-pointer ${
                    isActive
                      ? 'bg-[#181818] text-[#E5C34B] border border-[#292929]'
                      : 'hover:text-white hover:bg-[#121212]'
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </nav>
        </div>

        {/* User Profile & Actions */}
        <div className="flex items-center gap-3 sm:gap-4">
          {/* College Identity Badge (Compact) */}
          <div className="hidden lg:flex items-center gap-2 px-3 py-1.5 rounded-xl bg-[#121212] border border-[#292929]">
            <img
              src={collegeLogo}
              alt="Dr. B. B. Hegde College"
              className="w-5 h-5 object-contain rounded-full bg-white p-0.5"
            />
            <span className="text-[11px] font-mono text-[#A1A1A1] truncate max-w-[170px]">
              Dr. B. B. Hegde Placement
            </span>
          </div>

          {/* Mobile Quick Link to Application Tracker */}
          <button
            type="button"
            onClick={() => onNavigate && onNavigate('/applications')}
            aria-label="My Applications"
            title="My Applications Tracker"
            className={`md:hidden p-2 rounded-xl border transition-colors cursor-pointer ${
              activeRoute.startsWith('/applications')
                ? 'bg-[#F97316] border-[#EA580C] text-white'
                : 'bg-[#121212] border-[#292929] text-[#E5C34B] hover:border-[#E5C34B]/40'
            }`}
          >
            <Briefcase className="w-4 h-4" />
          </button>

          {/* Campus Notifications Bell */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setNotifOpen((v) => !v)}
              aria-label="Campus notifications"
              className="relative p-2 rounded-xl bg-[#121212] border border-[#292929] hover:border-[#E5C34B]/40 text-[#E5C34B] transition-colors cursor-pointer"
            >
              <Bell className="w-4 h-4" />
              {notifState.unread_count > 0 && (
                <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-[#E5C34B] text-black text-[10px] font-bold flex items-center justify-center">
                  {Math.min(9, notifState.unread_count)}
                </span>
              )}
            </button>

            {notifOpen && (
              <div className="absolute right-0 mt-2 w-72 sm:w-80 bg-[#141414] border border-[#2C2C2C] rounded-2xl shadow-2xl p-3 z-40">
                <div className="flex items-center justify-between pb-2 border-b border-[#242424]">
                  <span className="text-xs font-bold text-white">Campus Alerts</span>
                  <button
                    type="button"
                    onClick={() => setNotifOpen(false)}
                    className="text-[#A0A0A0] hover:text-white cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
                {notifState.items.length === 0 ? (
                  <p className="py-5 text-center text-xs text-[#888888]">
                    No placement notifications yet.
                  </p>
                ) : (
                  <ul className="divide-y divide-[#222222] max-h-64 overflow-y-auto">
                    {notifState.items.slice(0, 8).map((n) => (
                      <li key={n.id}>
                        <button
                          type="button"
                          onClick={() => handleMarkRead(n)}
                          className={`w-full text-left py-2.5 px-1.5 rounded-lg hover:bg-[#1B1B1B] transition cursor-pointer ${
                            n.is_read ? 'opacity-65' : ''
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <span className="text-xs font-semibold text-white">{n.title}</span>
                            {!n.is_read ? (
                              <span className="w-2 h-2 rounded-full bg-[#E5C34B] mt-1 shrink-0" />
                            ) : (
                              <Check className="w-3 h-3 text-emerald-400 mt-0.5 shrink-0" />
                            )}
                          </div>
                          {n.message && (
                            <p className="text-[11px] text-[#A0A0A0] mt-0.5 line-clamp-2">
                              {n.message}
                            </p>
                          )}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>

          {/* User Profile Chip */}
          <button
            onClick={() => onNavigate && onNavigate('/profile')}
            className="flex items-center gap-2.5 px-3 py-1.5 rounded-xl bg-[#121212] border border-[#292929] hover:border-[#E5C34B]/40 transition-colors cursor-pointer"
          >
            <div className="w-7 h-7 rounded-lg bg-gradient-to-tr from-[#D9B43F] to-[#F0D77A] text-black font-extrabold text-xs flex items-center justify-center">
              {studentName.charAt(0)}
            </div>
            <div className="hidden sm:flex flex-col text-left">
              <span className="text-xs font-bold text-white leading-tight">
                {studentName}
              </span>
              <span className="text-[10px] text-[#E5C34B] font-mono">
                {studentRole}
              </span>
            </div>
          </button>

          {/* Logout Button */}
          <button
            onClick={onLogout}
            className="p-2 sm:px-3 sm:py-2 text-xs font-semibold text-[#A1A1A1] hover:text-red-400 hover:bg-[#1C1212] rounded-xl border border-transparent hover:border-red-500/30 transition-all flex items-center gap-1.5 cursor-pointer"
            title="Sign out of Bimba AI"
          >
            <LogOut className="w-4 h-4" />
            <span className="hidden sm:inline">Logout</span>
          </button>
        </div>
      </div>
    </header>
  );
}
