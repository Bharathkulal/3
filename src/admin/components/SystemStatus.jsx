import React from 'react';
import { Server, Database, Cloud, Cpu, AlertCircle, RotateCw } from 'lucide-react';

const SERVICE_ICONS = {
  fastapi: Server,
  mongodb: Database,
  cloudinary: Cloud,
  ai_gateway: Cpu,
};

const STATUS_STYLES = {
  operational: {
    label: 'Operational',
    badge: 'bg-emerald-50 text-emerald-700 border-emerald-200/70',
    dot: 'bg-emerald-500',
  },
  degraded: {
    label: 'Degraded',
    badge: 'bg-amber-50 text-amber-700 border-amber-200/70',
    dot: 'bg-amber-500',
  },
  unavailable: {
    label: 'Unavailable',
    badge: 'bg-red-50 text-red-700 border-red-200/70',
    dot: 'bg-red-500',
  },
  unknown: {
    label: 'Unknown',
    badge: 'bg-slate-100 text-slate-600 border-slate-200',
    dot: 'bg-slate-400',
  },
};

export default function SystemStatus({ health, loading = false, error = '', onRetry }) {
  const services = health?.services || [];
  const overallStyle = STATUS_STYLES[health?.overall_status] || STATUS_STYLES.unknown;

  return (
    <section className="bg-white border border-slate-200 rounded-xl p-4 sm:p-5 flex flex-col min-w-0">
      <div className="flex items-center justify-between gap-2 mb-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">System Status</h2>
          <p className="text-xs text-slate-500 mt-0.5">Live verified service health checks</p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {!loading && health && (
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold border ${overallStyle.badge}`}
            >
              <span className={`w-1.5 h-1.5 rounded-full ${overallStyle.dot}`} />
              {overallStyle.label}
            </span>
          )}
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              aria-label="Re-check system status"
              title="Re-check system status"
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition cursor-pointer"
            >
              <RotateCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            </button>
          )}
        </div>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 animate-pulse">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-24 rounded-xl bg-slate-100" />
          ))}
        </div>
      ) : error ? (
        <div className="py-8 flex flex-col items-center justify-center text-center gap-2">
          <AlertCircle className="w-5 h-5 text-red-500" />
          <p className="text-xs text-red-700">{error}</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {services.map((svc) => {
            const Icon = SERVICE_ICONS[svc.key] || Server;
            const style = STATUS_STYLES[svc.status] || STATUS_STYLES.unknown;
            return (
              <div
                key={svc.key}
                className="rounded-xl border border-slate-200 bg-slate-50/50 p-3.5 flex flex-col justify-between gap-2 min-w-0"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <div className="w-7 h-7 rounded-lg bg-white border border-slate-200 text-slate-600 flex items-center justify-center shrink-0">
                      <Icon className="w-3.5 h-3.5" />
                    </div>
                    <span className="text-xs font-semibold text-slate-900 truncate">
                      {svc.name}
                    </span>
                  </div>
                  <span
                    className={`shrink-0 inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold border ${style.badge}`}
                  >
                    <span className={`w-1.5 h-1.5 rounded-full ${style.dot}`} />
                    {style.label}
                  </span>
                </div>

                <p className="text-[11px] text-slate-600 leading-relaxed">{svc.message}</p>

                <div className="flex items-center justify-between gap-2 text-[10px] text-slate-400">
                  <span className="truncate">
                    {svc.meta?.source && svc.meta.source !== 'unknown'
                      ? `Source: ${svc.meta.source}`
                      : svc.meta?.version
                      ? `v${svc.meta.version}`
                      : svc.meta?.fallback_chain || 'Verified probe'}
                  </span>
                  {typeof svc.latency_ms === 'number' && (
                    <span className="font-mono text-slate-500 shrink-0">{svc.latency_ms}ms</span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
