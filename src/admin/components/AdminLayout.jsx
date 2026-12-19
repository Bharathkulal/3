import React, { useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';
import AdminSidebar from './AdminSidebar';
import AdminNavbar from './AdminNavbar';

export default function AdminLayout({ user, onLogout }) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [globalSearch, setGlobalSearch] = useState('');
  const location = useLocation();

  return (
    <div className="min-h-screen w-full bg-slate-50 text-slate-900 flex overflow-x-clip">
      <AdminSidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex-1 flex flex-col min-w-0 max-w-full">
        <AdminNavbar
          user={user}
          onLogout={onLogout}
          onToggleDesktopSidebar={() => setSidebarCollapsed((c) => !c)}
          onOpenMobileSidebar={() => setMobileMenuOpen(true)}
          notifications={notifications}
          globalSearch={globalSearch}
          onGlobalSearchChange={setGlobalSearch}
        />

        <main className="flex-1 min-w-0 w-full px-3 sm:px-6 lg:px-8 py-5 sm:py-6">
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
            className="max-w-[1440px] mx-auto min-w-0"
          >
            <Outlet
              context={{
                user,
                notifications,
                setNotifications,
                globalSearch,
                setGlobalSearch,
              }}
            />
          </motion.div>
        </main>
      </div>
    </div>
  );
}
