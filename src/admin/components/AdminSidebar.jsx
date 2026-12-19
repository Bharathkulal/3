import React, { useEffect } from 'react';
import { NavLink } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import {
  LayoutDashboard,
  Users,
  Briefcase,
  FileText,
  Sparkles,
  BarChart3,
  ScrollText,
  Settings,
  Lock,
  X,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
} from 'lucide-react';

export const ADMIN_NAV_GROUPS = [
  {
    heading: 'OVERVIEW',
    items: [
      { label: 'Dashboard', to: '/admin/dashboard', icon: LayoutDashboard },
    ],
  },
  {
    heading: 'MANAGEMENT',
    items: [
      { label: 'User Management', to: '/admin/users', icon: Users },
      { label: 'Placement Management', to: '/admin/placement', icon: Briefcase },
      { label: 'Resume Management', to: '/admin/resumes', icon: FileText },
    ],
  },
  {
    heading: 'AI SERVICES',
    items: [
      { label: 'AI Management', to: '/admin/ai', icon: Sparkles },
    ],
  },
  {
    heading: 'ANALYTICS',
    items: [
      { label: 'Reports & Analytics', to: '/admin/analytics', icon: BarChart3 },
    ],
  },
  {
    heading: 'SYSTEM',
    items: [
      { label: 'Activity Logs', to: '/admin/activity-logs', icon: ScrollText },
      { label: 'Security', to: '/admin/security', icon: Lock },
      { label: 'Settings', to: '/admin/settings', icon: Settings },
    ],
  },
];

function SidebarContent({ collapsed, onToggleCollapse, onCloseMobile, isMobile = false }) {
  const showLabels = isMobile || !collapsed;

  return (
    <div className="flex flex-col h-full bg-white text-slate-900 select-none">
      {/* Branding */}
      <div
        className={`h-16 border-b border-slate-200 flex items-center shrink-0 ${
          showLabels ? 'px-4 justify-between' : 'px-0 justify-center'
        }`}
      >
        <NavLink
          to="/admin/dashboard"
          onClick={isMobile ? onCloseMobile : undefined}
          className="flex items-center gap-2.5 min-w-0"
          title="Bimba AI Admin Panel"
        >
          <div className="w-9 h-9 rounded-xl bg-orange-600 text-white flex items-center justify-center shrink-0 shadow-xs">
            <Sparkles className="w-4 h-4" />
          </div>
          {showLabels && (
            <div className="min-w-0 overflow-hidden">
              <div className="text-sm font-bold tracking-tight text-slate-900 leading-none truncate">
                Bimba AI
              </div>
              <div className="text-[10px] font-semibold uppercase tracking-widest text-orange-600 mt-1 truncate">
                Admin Panel
              </div>
            </div>
          )}
        </NavLink>

        {isMobile ? (
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="p-1.5 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        ) : showLabels ? (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Collapse sidebar"
            title="Collapse sidebar"
            className="hidden lg:inline-flex p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition cursor-pointer"
          >
            <PanelLeftClose className="w-4 h-4" />
          </button>
        ) : null}
      </div>

      {/* Navigation Links */}
      <nav
        aria-label="Admin Portal Navigation"
        className="flex-1 overflow-y-auto overflow-x-hidden py-4 px-3 space-y-5"
      >
        {ADMIN_NAV_GROUPS.map((group) => (
          <div key={group.heading} className="space-y-1">
            {showLabels ? (
              <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                {group.heading}
              </div>
            ) : (
              <div className="h-px bg-slate-100 mx-2 my-2" />
            )}

            {group.items.map((item) => {
              const Icon = item.icon;
              return (
                <div key={item.to} className="relative group/nav">
                  <NavLink
                    to={item.to}
                    onClick={isMobile ? onCloseMobile : undefined}
                    className={({ isActive }) =>
                      `flex items-center rounded-lg text-[13px] font-medium transition-colors duration-150 ${
                        showLabels ? 'gap-2.5 px-2.5 py-2' : 'justify-center p-2.5'
                      } ${
                        isActive
                          ? 'bg-orange-50 text-orange-700 font-semibold'
                          : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <Icon
                          className={`w-[18px] h-[18px] shrink-0 transition-colors ${
                            isActive
                              ? 'text-orange-600'
                              : 'text-slate-400 group-hover/nav:text-slate-600'
                          }`}
                        />
                        {showLabels && <span className="truncate">{item.label}</span>}
                        {isActive && showLabels && (
                          <span className="ml-auto w-1.5 h-1.5 rounded-full bg-orange-600 shrink-0" />
                        )}
                      </>
                    )}
                  </NavLink>

                  {/* Tooltip when collapsed (desktop only) */}
                  {!showLabels && !isMobile && (
                    <div
                      role="tooltip"
                      className="pointer-events-none absolute left-full top-1/2 -translate-y-1/2 ml-2.5 z-50 px-2.5 py-1.5 rounded-md bg-slate-900 text-white text-xs font-medium whitespace-nowrap opacity-0 group-hover/nav:opacity-100 transition-opacity duration-150 shadow-md"
                    >
                      {item.label}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        ))}
      </nav>

      {/* Bottom Footer */}
      <div className="border-t border-slate-200 p-3 shrink-0">
        {!showLabels && !isMobile ? (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Expand sidebar"
            title="Expand sidebar"
            className="w-full flex items-center justify-center p-2 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition cursor-pointer"
          >
            <PanelLeftOpen className="w-4 h-4" />
          </button>
        ) : (
          <div className="flex items-center gap-2.5 px-2 py-1.5 rounded-lg bg-slate-50 border border-slate-200/80">
            <div className="w-7 h-7 rounded-md bg-orange-100 text-orange-600 flex items-center justify-center shrink-0">
              <ShieldCheck className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <div className="text-[11px] font-semibold text-slate-800 truncate">
                Admin Access Active
              </div>
              <div className="text-[10px] text-slate-500 truncate">Bimba AI v2.0</div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function AdminSidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}) {
  // Lock background scrolling and support Escape key while mobile drawer is open
  useEffect(() => {
    if (!mobileOpen) return undefined;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onCloseMobile?.();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [mobileOpen, onCloseMobile]);

  return (
    <>
      {/* Desktop Collapsible Sidebar */}
      <motion.aside
        initial={false}
        animate={{ width: collapsed ? 76 : 256 }}
        transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
        className="hidden lg:block shrink-0 border-r border-slate-200 bg-white sticky top-0 h-screen z-30"
      >
        <SidebarContent
          collapsed={collapsed}
          onToggleCollapse={onToggleCollapse}
          isMobile={false}
        />
      </motion.aside>

      {/* Mobile Slide-Out Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <div className="lg:hidden fixed inset-0 z-50 flex">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              onClick={onCloseMobile}
              className="fixed inset-0 bg-slate-900/40 backdrop-blur-[2px]"
              aria-hidden="true"
            />
            <motion.aside
              initial={{ x: -280 }}
              animate={{ x: 0 }}
              exit={{ x: -280 }}
              transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
              className="relative w-72 max-w-[82vw] h-full bg-white border-r border-slate-200 shadow-xl z-10"
            >
              <SidebarContent
                collapsed={false}
                onCloseMobile={onCloseMobile}
                isMobile={true}
              />
            </motion.aside>
          </div>
        )}
      </AnimatePresence>
    </>
  );
}
