import React from 'react';

const STYLES = {
  open: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
  assigned: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
  in_progress: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  waiting_for_employee: 'bg-orange-500/15 text-orange-300 border-orange-500/30',
  resolved: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  closed: 'bg-slate-500/15 text-slate-300 border-slate-500/30',

  low: 'bg-slate-500/15 text-slate-300 border-slate-600/40',
  medium: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
  high: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  critical: 'bg-rose-500/15 text-rose-300 border-rose-500/30',

  healthy: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  warning: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  offline: 'bg-slate-600/20 text-slate-400 border-slate-600/40',

  available: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  under_maintenance: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  damaged: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  retired: 'bg-slate-600/20 text-slate-400 border-slate-600/40',

  pending: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  pending_approval: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  approved: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  rejected: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  blocked: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  blocked_inventory: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  completed: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  planned: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
};

export default function StatusBadge({ value, className = '' }) {
  const key = String(value || '').toLowerCase();
  const style = STYLES[key] || 'bg-slate-500/15 text-slate-300 border-slate-600/40';
  const label = key.replace(/_/g, ' ');
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium capitalize tracking-wide ${style} ${className}`}
    >
      {label || 'unknown'}
    </span>
  );
}
