import React from 'react';
import {
  UserPlus,
  FileUp,
  FileText,
  FileCheck2,
  Briefcase,
  CalendarRange,
  Megaphone,
  Activity,
  AlertCircle,
} from 'lucide-react';

const ACTIVITY_META = {
  student_registered: { icon: UserPlus, bg: 'bg-orange-50', color: 'text-orange-600' },
  user_registered: { icon: UserPlus, bg: 'bg-slate-100', color: 'text-slate-600' },
  resume_uploaded: { icon: FileUp, bg: 'bg-sky-50', color: 'text-sky-600' },
  resume_created: { icon: FileText, bg: 'bg-amber-50', color: 'text-amber-600' },
  resume_generated: { icon: FileCheck2, bg: 'bg-emerald-50', color: 'text-emerald-600' },
  application_created: { icon: Briefcase, bg: 'bg-slate-100', color: 'text-slate-700' },
  drive_created: { icon: CalendarRange, bg: 'bg-orange-50', color: 'text-orange-700' },
  announcement_published: { icon: Megaphone, bg: 'bg-teal-50', color: 'text-teal-600' },
};

function formatTimestamp(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const diffSec = Math.floor((Date.now() - d.getTime()) / 1000);
  if (diffSec < 60) return 'Just now';
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

export default function RecentActivities({ items = [], loading = false, error = '', onRetry }) {
  return (
    <section className="bg-white border border-slate-200 rounded-xl flex flex-col min-w-0 h-full">
      <div className="px-4 sm:px-5 py-4 border-b border-slate-100 flex items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Recent Activities</h2>
          <p className="text-xs text-slate-500 mt-0.5">Live events from platform records</p>
        </div>
        <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-600">
          {items.length}
        </span>
      </div>

      <div className="flex-1 p-4 sm:p-5 overflow-y-auto max-h-[420px]">
        {loading ? (
          <div className="space-y-4 animate-pulse">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="flex items-start gap-3">
                <div className="w-8 h-8 rounded-lg bg-slate-100 shrink-0" />
                <div className="flex-1 space-y-2">
                  <div className="h-3 w-32 bg-slate-100 rounded" />
                  <div className="h-2.5 w-full bg-slate-50 rounded" />
                </div>
              </div>
            ))}
          </div>
        ) : error ? (
          <div className="py-10 flex flex-col items-center justify-center text-center gap-2">
            <AlertCircle className="w-5 h-5 text-red-500" />
            <p className="text-xs text-red-700">{error}</p>
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                className="px-3 py-1 rounded-lg border border-red-200 text-xs font-medium text-red-700 hover:bg-red-50 cursor-pointer"
              >
                Retry
              </button>
            )}
          </div>
        ) : items.length === 0 ? (
          <div className="py-12 flex flex-col items-center justify-center text-center gap-2">
            <div className="w-10 h-10 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center">
              <Activity className="w-5 h-5" />
            </div>
            <p className="text-sm font-medium text-slate-700">No recent activity</p>
            <p className="text-xs text-slate-500 max-w-xs">
              Events appear here automatically as users register, upload resumes, apply, or create drives.
            </p>
          </div>
        ) : (
          <ul className="space-y-4">
            {items.map((item) => {
              const meta = ACTIVITY_META[item.type] || {
                icon: Activity,
                bg: 'bg-slate-100',
                color: 'text-slate-600',
              };
              const Icon = meta.icon;
              return (
                <li key={item.id} className="flex items-start gap-3">
                  <div
                    className={`w-8 h-8 rounded-lg ${meta.bg} ${meta.color} flex items-center justify-center shrink-0 mt-0.5`}
                  >
                    <Icon className="w-4 h-4" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-900 truncate">
                        {item.title}
                      </span>
                      <span
                        className="text-[10px] text-slate-400 shrink-0 whitespace-nowrap"
                        title={item.timestamp}
                      >
                        {formatTimestamp(item.timestamp)}
                      </span>
                    </div>
                    <p className="text-xs text-slate-600 mt-0.5 break-words">{item.description}</p>
                    {item.user && (
                      <p className="text-[11px] text-slate-400 mt-0.5 truncate">By {item.user}</p>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
