import React, { useEffect, useState } from 'react';
import { History, RefreshCw, Download } from 'lucide-react';
import api from '../services/api';
import { exportToCsv } from '../utils/exportCsv';

export default function ActivityLogsPage() {
  const [logs, setLogs] = useState([]);

  const load = async () => {
    const { data } = await api.get('/api/dashboard/activity?limit=60');
    setLogs(data.activities || []);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
            <History className="h-6 w-6 text-cyan-400" />
            Audit & Activity Logs
          </h1>
          <p className="text-sm text-slate-400 mt-1">Immutable record of agent actions, device events, and user operations.</p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() =>
              exportToCsv('officeops-activity-logs.csv', logs, [
                { key: 'created_at', label: 'Timestamp' },
                { key: 'actor_name', label: 'Actor' },
                { key: 'action_type', label: 'Action' },
                { key: 'entity_type', label: 'Entity Type' },
                { key: 'entity_id', label: 'Entity ID' },
                { key: 'description', label: 'Description' },
              ])
            }
            disabled={!logs.length}
            className="btn-secondary"
          >
            <Download className="h-4 w-4" /> Export CSV
          </button>
          <button onClick={load} className="btn-secondary"><RefreshCw className="h-4 w-4" /></button>
        </div>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px] text-left text-sm">
          <thead className="border-b border-slate-800 bg-[#0a0f1c] text-xs uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-5 py-3.5">Timestamp</th>
              <th className="px-5 py-3.5">Actor</th>
              <th className="px-5 py-3.5">Action</th>
              <th className="px-5 py-3.5">Description</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {logs.map((l) => (
              <tr key={l.id}>
                <td className="px-5 py-3 text-xs text-slate-400 whitespace-nowrap">{new Date(l.created_at).toLocaleString()}</td>
                <td className="px-5 py-3 text-xs font-medium text-slate-200">{l.actor_name}</td>
                <td className="px-5 py-3 font-mono text-[11px] text-cyan-300">{l.action_type}</td>
                <td className="px-5 py-3 text-xs text-slate-300">{l.description}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      </div>
    </div>
  );
}
