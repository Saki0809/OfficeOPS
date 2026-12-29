import React, { useEffect, useState } from 'react';
import { Bell, Check } from 'lucide-react';
import api from '../services/api';

const SEV_STYLES = {
  critical: 'border-rose-500/30 bg-rose-500/10',
  warning: 'border-amber-500/30 bg-amber-500/10',
  success: 'border-emerald-500/30 bg-emerald-500/10',
  info: 'border-slate-800 bg-[#090d16]',
};

export default function NotificationsPage() {
  const [items, setItems] = useState([]);

  const load = async () => {
    const { data } = await api.get('/api/notifications');
    setItems(data.notifications || []);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const markRead = async (id) => {
    await api.post(`/api/notifications/${id}/read`);
    load();
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
          <Bell className="h-6 w-6 text-blue-400" />
          Notifications
        </h1>
        <p className="text-sm text-slate-400 mt-1">Real-time device alerts, ticket updates, and low-stock warnings.</p>
      </div>

      <div className="space-y-3">
        {items.map((n) => (
          <div key={n.id} className={`rounded-2xl border p-4 flex items-start justify-between gap-4 ${SEV_STYLES[n.severity] || SEV_STYLES.info}`}>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-sm font-semibold text-white">{n.title}</span>
                {!n.is_read && <span className="h-2 w-2 rounded-full bg-blue-400" />}
              </div>
              <p className="text-xs text-slate-300 mt-1">{n.message}</p>
              <div className="text-[10px] text-slate-500 mt-1.5">{new Date(n.created_at).toLocaleString()} · {n.category}</div>
            </div>
            {!n.is_read && (
              <button onClick={() => markRead(n.id)} className="btn-secondary py-1 px-2.5 text-xs">
                <Check className="h-3.5 w-3.5" /> Read
              </button>
            )}
          </div>
        ))}
        {items.length === 0 && <div className="card p-8 text-center text-sm text-slate-500">All caught up.</div>}
      </div>
    </div>
  );
}
