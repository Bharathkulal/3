import React from 'react';
import { Sparkles, ArrowRight, CheckCircle2, XCircle, AlertCircle, Layers } from 'lucide-react';

export default function AIOverviewCard({ stats, loading = false, error = '' }) {
  const providers = stats?.providers || [];
  const total = stats?.total_requests ?? 0;
  const successes = stats?.successful_requests ?? 0;
  const failures = stats?.failed_requests ?? 0;
  const fallbacks = stats?.fallback_count ?? 0;
  const currentProvider = stats?.current_provider || null;

  return (
    <section className="bg-white border border-slate-200 rounded-xl p-4 sm:p-5 flex flex-col min-w-0">
      <div className="flex items-start justify-between gap-2 mb-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">AI Service Overview</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Gemini → Groq → OpenRouter fallback chain
          </p>
        </div>
        <div className="w-8 h-8 rounded-lg bg-orange-50 text-orange-600 flex items-center justify-center shrink-0">
          <Sparkles className="w-4 h-4" />
        </div>
      </div>

      {loading ? (
        <div className="space-y-3 animate-pulse">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="h-16 rounded-lg bg-slate-100" />
            ))}
          </div>
          <div className="h-24 rounded-lg bg-slate-50" />
        </div>
      ) : error ? (
        <div className="py-8 flex flex-col items-center justify-center text-center gap-2">
          <AlertCircle className="w-5 h-5 text-red-500" />
          <p className="text-xs text-red-700">{error}</p>
        </div>
      ) : (
        <div className="space-y-4">
          {/* Summary metrics */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            <div className="rounded-lg bg-slate-50 border border-slate-200/80 p-3">
              <div className="text-[11px] font-medium text-slate-500">Total Requests</div>
              <div className="text-lg font-bold text-slate-900 tabular-nums mt-0.5">
                {total.toLocaleString()}
              </div>
            </div>
            <div className="rounded-lg bg-emerald-50/60 border border-emerald-200/60 p-3">
              <div className="text-[11px] font-medium text-emerald-700">Successful</div>
              <div className="text-lg font-bold text-emerald-800 tabular-nums mt-0.5">
                {successes.toLocaleString()}
              </div>
            </div>
            <div className="rounded-lg bg-red-50/60 border border-red-200/60 p-3">
              <div className="text-[11px] font-medium text-red-700">Failed</div>
              <div className="text-lg font-bold text-red-800 tabular-nums mt-0.5">
                {failures.toLocaleString()}
              </div>
            </div>
            <div className="rounded-lg bg-amber-50/60 border border-amber-200/60 p-3">
              <div className="text-[11px] font-medium text-amber-700">Fallbacks Used</div>
              <div className="text-lg font-bold text-amber-800 tabular-nums mt-0.5">
                {fallbacks.toLocaleString()}
              </div>
            </div>
          </div>

          {/* Fallback Chain */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-[11px] text-slate-500">
              <span className="font-semibold uppercase tracking-wider text-slate-400">
                Provider Chain Status
              </span>
              <span className="capitalize">
                Current: <strong className="text-slate-800">{currentProvider || 'None verified'}</strong>
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              {providers.map((p, idx) => {
                const isActive = currentProvider && p.id === currentProvider;
                return (
                  <div
                    key={p.id}
                    className={`relative rounded-xl border p-3 transition-colors min-w-0 ${
                      isActive
                        ? 'border-orange-300 bg-orange-50/40'
                        : 'border-slate-200 bg-white'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Priority #{p.priority}
                      </span>
                      {p.configured ? (
                        <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-emerald-700">
                          <CheckCircle2 className="w-3 h-3" /> Configured
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-slate-400">
                          <XCircle className="w-3 h-3" /> Missing
                        </span>
                      )}
                    </div>

                    <div className="mt-1.5 flex items-center gap-1.5">
                      <span className="text-xs font-bold text-slate-900 truncate">{p.name}</span>
                      {idx < providers.length - 1 && (
                        <ArrowRight className="hidden sm:inline w-3 h-3 text-slate-300 ml-auto shrink-0" />
                      )}
                    </div>
                    <div className="text-[10px] font-mono text-slate-500 truncate mt-0.5">
                      {p.model}
                    </div>

                    <div className="mt-2.5 pt-2 border-t border-slate-100 flex items-center justify-between text-[10px] text-slate-500 tabular-nums">
                      <span>{p.successes} ok · {p.failures} err</span>
                      <span>
                        {typeof p.avg_latency_ms === 'number' ? `${p.avg_latency_ms}ms` : '—'}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
            <Layers className="w-3.5 h-3.5 shrink-0" />
            <span>
              Source: <span className="font-mono text-slate-500">{stats?.data_source || 'ai_request_logs'}</span>
              {' · '}API keys are never exposed to the client.
            </span>
          </div>
        </div>
      )}
    </section>
  );
}
