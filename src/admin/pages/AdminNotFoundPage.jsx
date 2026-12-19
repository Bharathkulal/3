import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Compass, ArrowLeft, LayoutDashboard } from 'lucide-react';

export default function AdminNotFoundPage() {
  const location = useLocation();
  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-8 sm:p-12 text-center max-w-xl mx-auto mt-8">
      <div className="w-12 h-12 rounded-xl bg-orange-50 text-orange-600 flex items-center justify-center mx-auto mb-4">
        <Compass className="w-6 h-6" />
      </div>
      <div className="text-xs font-semibold uppercase tracking-widest text-orange-600">
        Error 404
      </div>
      <h1 className="text-xl sm:text-2xl font-bold text-slate-900 mt-1.5 tracking-tight">
        Admin Page Not Found
      </h1>
      <p className="text-sm text-slate-500 mt-2 leading-relaxed">
        The route{' '}
        <code className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 text-xs font-mono break-all">
          {location.pathname}
        </code>{' '}
        does not exist in the Bimba AI Admin Portal.
      </p>
      <div className="mt-6 flex flex-col sm:flex-row items-center justify-center gap-2.5">
        <Link
          to="/admin/dashboard"
          className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-orange-600 text-white text-xs font-semibold hover:bg-orange-700 transition"
        >
          <LayoutDashboard className="w-4 h-4" />
          Go to Dashboard
        </Link>
        <button
          type="button"
          onClick={() => window.history.back()}
          className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-700 text-xs font-semibold hover:bg-slate-50 transition cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          Go Back
        </button>
      </div>
    </div>
  );
}
