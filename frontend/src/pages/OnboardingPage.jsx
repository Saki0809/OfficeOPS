import React, { useEffect, useState } from 'react';
import { UserPlus, Plus, CheckCircle2, Circle, AlertTriangle } from 'lucide-react';
import api from '../services/api';
import StatusBadge from '../components/StatusBadge';
import { useAuth } from '../context/AuthContext';

export default function OnboardingPage() {
  const { user } = useAuth();
  const [records, setRecords] = useState([]);
  const [swRequests, setSwRequests] = useState([]);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ count: 5, role_title: 'Software Developer', department_name: 'Engineering' });
  const [banner, setBanner] = useState('');

  const load = async () => {
    const { data } = await api.get('/api/onboarding');
    setRecords(data.onboarding || []);
    setSwRequests(data.software_requests || []);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const handleCreate = async (e) => {
    e.preventDefault();
    setBanner('');
    try {
      const { data } = await api.post('/api/onboarding', form);
      setBanner(
        `Prepared ${data.count_created} checklists. Laptops available: ${data.laptops_available}, shortage: ${data.laptop_shortage}.`
      );
      setShowCreate(false);
      load();
    } catch (err) {
      setBanner(err.response?.data?.detail || 'Permission denied.');
    }
  };

  const toggleTask = async (task) => {
    const nextStatus = task.status === 'completed' ? 'pending' : 'completed';
    await api.patch(`/api/onboarding/tasks/${task.id}`, { status: nextStatus });
    load();
  };

  const canCreate = user?.role === 'hr' || user?.role === 'admin';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
            <UserPlus className="h-6 w-6 text-emerald-400" />
            HR & Employee Onboarding
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Automated 8-step checklists, inventory shortage checks, and tracked software access requests.
          </p>
        </div>
        {canCreate && (
          <button onClick={() => setShowCreate((v) => !v)} className="btn-primary">
            <Plus className="h-4 w-4" /> Prepare Onboarding
          </button>
        )}
      </div>

      {banner && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200 flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          {banner}
        </div>
      )}

      {showCreate && (
        <form onSubmit={handleCreate} className="card p-5 grid grid-cols-1 gap-4 md:grid-cols-4 items-end">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Number of hires</label>
            <input type="number" min={1} max={25} value={form.count} onChange={(e) => setForm({ ...form, count: Number(e.target.value) })} className="input-dark" />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Role</label>
            <input value={form.role_title} onChange={(e) => setForm({ ...form, role_title: e.target.value })} className="input-dark" />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Department</label>
            <input value={form.department_name} onChange={(e) => setForm({ ...form, department_name: e.target.value })} className="input-dark" />
          </div>
          <button type="submit" className="btn-primary">Generate Checklists</button>
        </form>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {records.map((ob) => (
          <div key={ob.id} className="card p-5 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="font-mono text-xs text-blue-400">{ob.onboarding_code} · Joins {ob.joining_date}</div>
                <h2 className="text-base font-bold text-white mt-0.5">{ob.candidate_name}</h2>
                <div className="text-xs text-slate-400">{ob.designation} · {ob.department_name}</div>
              </div>
              <StatusBadge value={ob.status} />
            </div>

            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-slate-400">Progress</span>
                <span className="font-semibold text-white">{ob.tasks_completed}/{ob.tasks_total} ({ob.progress_percent}%)</span>
              </div>
              <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                <div className="h-full rounded-full bg-gradient-to-r from-blue-500 to-emerald-500 transition-all" style={{ width: `${ob.progress_percent}%` }} />
              </div>
            </div>

            <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
              {(ob.tasks || []).map((tk) => (
                <button
                  key={tk.id}
                  onClick={() => toggleTask(tk)}
                  className="w-full flex items-center gap-2.5 rounded-lg border border-slate-800/80 bg-[#090d16] px-3 py-2 text-left text-xs hover:border-slate-700"
                >
                  {tk.status === 'completed' ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />
                  ) : tk.status === 'blocked' ? (
                    <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0" />
                  ) : (
                    <Circle className="h-4 w-4 text-slate-600 shrink-0" />
                  )}
                  <span className={`flex-1 ${tk.status === 'completed' ? 'line-through text-slate-500' : 'text-slate-200'}`}>
                    {tk.title}
                  </span>
                  <span className="text-[10px] text-slate-500">{tk.owner_department}</span>
                </button>
              ))}
            </div>
          </div>
        ))}
        {records.length === 0 && (
          <div className="card p-10 text-center text-sm text-slate-400 lg:col-span-2">
            No onboarding records yet. Sign in as HR (<code className="text-blue-300">priya.hr@officeops.ai</code>) and say:
            <div className="mt-2 italic text-slate-200">&ldquo;Five developers are joining next Monday. Prepare their onboarding.&rdquo;</div>
          </div>
        )}
      </div>

      {swRequests.length > 0 && (
        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Tracked Software Access Requests</h2>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {swRequests.slice(0, 12).map((sw) => (
              <div key={sw.id} className="rounded-xl border border-slate-800 bg-[#090d16] p-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-100">{sw.software_name}</span>
                  <StatusBadge value={sw.status} />
                </div>
                <div className="text-[10px] text-slate-500 mt-1 truncate">{sw.justification}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
