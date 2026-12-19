import React from 'react';
import { motion } from 'framer-motion';
import { TrendingUp, TrendingDown, Minus } from 'lucide-react';

export default function StatCard({
  label,
  value = 0,
  icon: Icon,
  growthPct = null,
  comparisonLabel = '',
  index = 0,
}) {
  const hasGrowth = typeof growthPct === 'number' && Number.isFinite(growthPct);
  const isPositive = hasGrowth && growthPct > 0;
  const isNegative = hasGrowth && growthPct < 0;

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.24, delay: Math.min(index * 0.04, 0.2), ease: [0.16, 1, 0.3, 1] }}
      whileHover={{ y: -2 }}
      className="bg-white border border-slate-200 hover:border-orange-200 rounded-xl p-4 sm:p-5 transition-colors duration-200 flex flex-col justify-between min-w-0"
    >
      <div className="flex items-start justify-between gap-3">
        <span className="text-xs font-medium text-slate-500 leading-snug">{label}</span>
        <div className="w-9 h-9 rounded-lg bg-orange-50 text-orange-600 flex items-center justify-center shrink-0">
          {Icon && <Icon className="w-[18px] h-[18px]" />}
        </div>
      </div>

      <div className="mt-3 flex items-baseline justify-between gap-2 flex-wrap">
        <span className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900 tabular-nums">
          {Number(value || 0).toLocaleString()}
        </span>

        {hasGrowth ? (
          <span
            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold tabular-nums ${
              isPositive
                ? 'bg-emerald-50 text-emerald-700'
                : isNegative
                ? 'bg-red-50 text-red-700'
                : 'bg-slate-100 text-slate-600'
            }`}
          >
            {isPositive ? (
              <TrendingUp className="w-3 h-3" />
            ) : isNegative ? (
              <TrendingDown className="w-3 h-3" />
            ) : (
              <Minus className="w-3 h-3" />
            )}
            {isPositive ? `+${growthPct}%` : `${growthPct}%`}
          </span>
        ) : (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-medium bg-slate-100 text-slate-500">
            No prior data
          </span>
        )}
      </div>

      {comparisonLabel && (
        <p className="mt-2 text-[11px] text-slate-400 truncate" title={comparisonLabel}>
          {comparisonLabel}
        </p>
      )}
    </motion.div>
  );
}
