import React, { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, Send, Cpu } from 'lucide-react';
import api from '../services/api';
import StatusBadge from '../components/StatusBadge';
import { useAuth } from '../context/AuthContext';

export default function TicketDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [comment, setComment] = useState('');
  const [status, setStatus] = useState('');
  const [resolutionNotes, setResolutionNotes] = useState('');

  const load = async () => {
    const res = await api.get(`/api/tickets/${id}`);
    setData(res.data);
    setStatus(res.data.ticket.status);
    setResolutionNotes(res.data.ticket.resolution_notes || '');
  };

  useEffect(() => {
    load().catch(() => {});
  }, [id]);

  if (!data) {
    return <div className="p-8 text-sm text-slate-400">Loading ticket details…</div>;
  }

  const { ticket, comments, device } = data;
  const canEdit = user?.role === 'admin' || user?.role === 'technician';

  const handleStatusSave = async () => {
    await api.patch(`/api/tickets/${ticket.id}`, { status, resolution_notes: resolutionNotes });
    load();
  };

  const handleAddComment = async (e) => {
    e.preventDefault();
    if (!comment.trim()) return;
    await api.patch(`/api/tickets/${ticket.id}`, { comment });
    setComment('');
    load();
  };

  return (
    <div className="space-y-6 max-w-5xl">
      <button onClick={() => navigate('/tickets')} className="btn-secondary py-1.5 text-xs">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Tickets
      </button>

      <div className="card p-6 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="font-mono text-xs text-blue-400 font-semibold">{ticket.ticket_number}</div>
            <h1 className="text-xl font-bold text-white mt-1">{ticket.title}</h1>
            <p className="text-sm text-slate-300 mt-2">{ticket.description}</p>
          </div>
          <div className="flex items-center gap-2">
            <StatusBadge value={ticket.priority} />
            <StatusBadge value={ticket.status} />
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 border-t border-slate-800 pt-4 text-xs">
          <div><div className="text-slate-500">Employee</div><div className="text-slate-200 mt-0.5">{ticket.employee_name}</div></div>
          <div><div className="text-slate-500">Technician</div><div className="text-slate-200 mt-0.5">{ticket.technician_name || 'Unassigned'}</div></div>
          <div><div className="text-slate-500">Category</div><div className="text-slate-200 mt-0.5 capitalize">{ticket.category.replace('_', ' ')}</div></div>
          <div><div className="text-slate-500">Created</div><div className="text-slate-200 mt-0.5">{new Date(ticket.created_at).toLocaleString()}</div></div>
        </div>
      </div>

      {device && (
        <div className="card p-5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Cpu className="h-5 w-5 text-cyan-400" />
            <div>
              <div className="text-sm font-semibold text-white">Linked Device: {device.hostname}</div>
              <div className="text-xs text-slate-400">CPU {device.cpu_percent}% · RAM {device.ram_percent}% · Disk {device.disk_percent}%</div>
            </div>
          </div>
          <StatusBadge value={device.health_status} />
        </div>
      )}

      {canEdit && (
        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Update Ticket Status</h2>
          <div className="flex flex-col sm:flex-row gap-3">
            <select value={status} onChange={(e) => setStatus(e.target.value)} className="input-dark w-full sm:w-52">
              <option value="open">Open</option>
              <option value="assigned">Assigned</option>
              <option value="in_progress">In Progress</option>
              <option value="waiting_for_employee">Waiting for Employee</option>
              <option value="resolved">Resolved</option>
              <option value="closed">Closed</option>
            </select>
            <input
              value={resolutionNotes}
              onChange={(e) => setResolutionNotes(e.target.value)}
              placeholder="Troubleshooting / resolution notes..."
              className="input-dark w-full sm:flex-1"
            />
            <button onClick={handleStatusSave} className="btn-primary w-full sm:w-auto">Save Update</button>
          </div>
        </div>
      )}

      <div className="card p-5 space-y-4">
        <h2 className="text-sm font-semibold text-white">Troubleshooting Notes & Updates</h2>
        <div className="space-y-3">
          {comments.map((c) => (
            <div key={c.id} className="rounded-xl border border-slate-800 bg-[#090d16] p-3.5">
              <div className="flex items-center justify-between text-xs mb-1">
                <span className="font-semibold text-slate-200">{c.author_name}</span>
                <span className="text-slate-500">{new Date(c.created_at).toLocaleString()}</span>
              </div>
              <p className="text-sm text-slate-300">{c.body}</p>
            </div>
          ))}
          {comments.length === 0 && <p className="text-xs text-slate-500">No comments yet.</p>}
        </div>
        <form onSubmit={handleAddComment} className="flex gap-2">
          <input value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Add a note..." className="input-dark flex-1" />
          <button type="submit" className="btn-primary"><Send className="h-4 w-4" /></button>
        </form>
      </div>
    </div>
  );
}
