import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Search, RefreshCw, LifeBuoy, Download } from 'lucide-react';
import api from '../services/api';
import StatusBadge from '../components/StatusBadge';
import { exportToCsv } from '../utils/exportCsv';

export default function TicketsPage() {
  const [tickets, setTickets] = useState([]);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ title: '', description: '', category: 'slow_performance', priority: 'medium' });
  const [error, setError] = useState('');
  const navigate = useNavigate();

  const load = async () => {
    try {
      const params = {};
      if (search) params.search = search;
      if (statusFilter) params.status = statusFilter;
      const { data } = await api.get('/api/tickets', { params });
      setTickets(data.tickets || []);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    load();
  }, [statusFilter]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setError('');
    try {
      await api.post('/api/tickets', form);
      setForm({ title: '', description: '', category: 'slow_performance', priority: 'medium' });
      setShowCreate(false);
      load();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create ticket.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
            <LifeBuoy className="h-6 w-6 text-blue-400" />
            IT Support Tickets
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Voice-created and portal IT tickets with skill-based technician auto-assignment.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() =>
              exportToCsv('officeops-tickets.csv', tickets, [
                { key: 'ticket_number', label: 'Ticket #' },
                { key: 'title', label: 'Title' },
                { key: 'employee_name', label: 'Employee' },
                { key: 'category', label: 'Category' },
                { key: 'priority', label: 'Priority' },
                { key: 'status', label: 'Status' },
                { key: 'technician_name', label: 'Technician' },
                { key: 'source', label: 'Source' },
                { key: 'created_at', label: 'Created At' },
              ])
            }
            disabled={!tickets.length}
            className="btn-secondary"
          >
            <Download className="h-4 w-4" />
            Export CSV
          </button>
          <button onClick={load} className="btn-secondary">
            <RefreshCw className="h-4 w-4" />
          </button>
          <button onClick={() => setShowCreate((v) => !v)} className="btn-primary">
            <Plus className="h-4 w-4" />
            New Ticket
          </button>
        </div>
      </div>

      {showCreate && (
        <form onSubmit={handleCreate} className="card p-5 space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <input
              required
              placeholder="Issue title"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              className="input-dark md:col-span-2"
            />
            <select
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
              className="input-dark"
            >
              <option value="slow_performance">Slow Performance</option>
              <option value="laptop_boot">Laptop Not Starting</option>
              <option value="network">Network / VPN</option>
              <option value="monitor">Monitor Issue</option>
              <option value="peripherals">Keyboard / Mouse</option>
              <option value="software_install">Software Installation</option>
              <option value="app_crash">Application Crash</option>
              <option value="hardware_replacement">Hardware Replacement</option>
              <option value="other">Other</option>
            </select>
          </div>
          <textarea
            required
            rows={2}
            placeholder="Describe the issue..."
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            className="input-dark"
          />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <select
              value={form.priority}
              onChange={(e) => setForm({ ...form, priority: e.target.value })}
              className="input-dark w-full sm:w-40"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
            <div className="flex gap-2">
              <button type="button" onClick={() => setShowCreate(false)} className="btn-secondary">Cancel</button>
              <button type="submit" className="btn-primary">Create & Auto-Assign</button>
            </div>
          </div>
          {error && <div className="text-xs text-rose-400">{error}</div>}
        </form>
      )}

      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1 min-w-0">
          <Search className="h-4 w-4 text-slate-500 absolute left-3 top-3" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && load()}
            placeholder="Search tickets..."
            className="input-dark pl-9"
          />
        </div>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="input-dark w-full sm:w-48">
          <option value="">All Statuses</option>
          <option value="open">Open</option>
          <option value="assigned">Assigned</option>
          <option value="in_progress">In Progress</option>
          <option value="waiting_for_employee">Waiting for Employee</option>
          <option value="resolved">Resolved</option>
          <option value="closed">Closed</option>
        </select>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[680px] text-left text-sm">
            <thead className="border-b border-slate-800 bg-[#0a0f1c] text-xs uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-5 py-3.5">Ticket</th>
                <th className="px-5 py-3.5">Title</th>
                <th className="px-5 py-3.5">Employee</th>
                <th className="px-5 py-3.5">Priority</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5">Technician</th>
                <th className="px-5 py-3.5">Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {tickets.map((t) => (
                <tr
                  key={t.id}
                  onClick={() => navigate(`/tickets/${t.id}`)}
                  className="cursor-pointer transition hover:bg-slate-800/40"
                >
                  <td className="px-5 py-3.5 font-mono text-xs text-blue-400 font-semibold">{t.ticket_number}</td>
                  <td className="px-5 py-3.5 font-medium text-slate-100">{t.title}</td>
                  <td className="px-5 py-3.5 text-xs text-slate-300">{t.employee_name}</td>
                  <td className="px-5 py-3.5"><StatusBadge value={t.priority} /></td>
                  <td className="px-5 py-3.5"><StatusBadge value={t.status} /></td>
                  <td className="px-5 py-3.5 text-xs text-slate-300">{t.technician_name || 'Unassigned'}</td>
                  <td className="px-5 py-3.5 text-xs text-slate-400 capitalize">{String(t.source || '').replace('_', ' ')}</td>
                </tr>
              ))}
              {tickets.length === 0 && (
                <tr><td colSpan={7} className="px-5 py-10 text-center text-slate-500">No tickets found.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
