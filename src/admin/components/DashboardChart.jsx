import React from 'react';
import { AlertCircle, BarChart3, RotateCw } from 'lucide-react';

export default function DashboardChart({
  title,
  subtitle = '',
  filterValue,
  filterOptions = [],
  onFilterChange,
  loading = false,
  error = '',
  empty = false,
  emptyMessage = 'No data available for the selected period.',
  onRetry,
  heightClass = 'h-[260px] sm:h-[280px]',
  footer = null,
  children,
}) {
  return (
    <section className="bg-white border border-slate-200 rounded-xl p-4 sm:p-5 flex flex-col min-w-0">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 mb-4 min-w-0">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-slate-900 truncate">{title}</h2>
          {subtitle && (
            <p className="text-xs text-slate-500 mt-0.5 truncate">{subtitle}</p>
          )}
        </div>

        {filterOptions.length > 0 && onFilterChange && (
          <div className="inline-flex items-center bg-slate-100 rounded-lg p-0.5 self-start sm:self-auto shrink-0">
            {filterOptions.map((opt) => {
              const active = opt.value === filterValue;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => onFilterChange(opt.value)}
                  className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition cursor-pointer ${
                    active
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        )}
      </div>

      {loading ? (
        <div className={`${heightClass} rounded-lg bg-slate-50 animate-pulse flex items-center justify-center`}>
          <div className="text-xs text-slate-400">Loading chart data...</div>
        </div>
      ) : error ? (
        <div className={`${heightClass} rounded-lg bg-red-50/50 border border-red-100 flex flex-col items-center justify-center gap-2 px-4 text-center`}>
          <AlertCircle className="w-5 h-5 text-red-500" />
          <p className="text-xs text-red-700 max-w-xs">{error}</p>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="mt-1 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-red-200 text-xs font-medium text-red-700 hover:bg-red-50 transition cursor-pointer"
            >
              <RotateCw className="w-3 h-3" /> Retry
            </button>
          )}
        </div>
      ) : empty ? (
        <div className={`${heightClass} rounded-lg bg-slate-50 border border-dashed border-slate-200 flex flex-col items-center justify-center gap-2 px-4 text-center`}>
          <BarChart3 className="w-6 h-6 text-slate-300" />
          <p className="text-xs text-slate-500">{emptyMessage}</p>
        </div>
      ) : (
        <div className={`w-full min-w-0 ${heightClass}`}>{children}</div>
      )}

      {footer && <div className="mt-4 pt-3 border-t border-slate-100">{footer}</div>}
    </section>
  );
}
