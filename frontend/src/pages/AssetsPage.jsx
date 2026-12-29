import React, { useEffect, useState } from 'react';
import { Laptop, Plus, RefreshCw, Download } from 'lucide-react';
import api from '../services/api';
import StatusBadge from '../components/StatusBadge';
import { useAuth } from '../context/AuthContext';
import { exportToCsv } from '../utils/exportCsv';

export default function AssetsPage() {
  const { user } = useAuth();
  const [assets, setAssets] = useState([]);
  const [category, setCategory] = useState('');
  const [status, setStatus] = useState('');
  const [msg, setMsg] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ asset_tag: '', name: '', category: 'laptop', brand: '', model: '', serial_number: '' });

  const load = async () => {
    const params = {};
    if (category) params.category = category;
    if (status) params.status = status;
    const { data } = await api.get('/api/assets', { params });
    setAssets(data.assets || []);
  };

  useEffect(() => {
    load().catch(() => {});
  }, [category, status]);

  const handleAllocate = async (assetId) => {
    setMsg('');
    try {
      const { data } = await api.post('/api/assets/allocate', { asset_id: assetId, notes: 'Allocated from Assets page' });
      setMsg(`Allocated ${data.asset_tag} successfully.`);
      load();
    } catch (err) {
      setMsg(err.response?.data?.detail || 'Allocation failed.');
    }
  };

  const handleReturn = async (assetId) => {
    setMsg('');
    await api.post('/api/assets/return', { asset_id: assetId });
    setMsg('Asset returned to available inventory.');
    load();
  };

  const handleAdd = async (e) => {
    e.preventDefault();
    await api.post('/api/assets', form);
    setShowAdd(false);
    setForm({ asset_tag: '', name: '', category: 'laptop', brand: '', model: '', serial_number: '' });
    load();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
            <Laptop className="h-6 w-6 text-violet-400" />
            Asset Management
          </h1>
          <p className="text-sm text-slate-400 mt-1">Track laptops, monitors, and peripherals with atomic allocation transactions.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() =>
              exportToCsv('officeops-assets.csv', assets, [
                { key: 'asset_tag', label: 'Asset Tag' },
                { key: 'name', label: 'Name' },
                { key: 'category', label: 'Category' },
                { key: 'brand', label: 'Brand' },
                { key: 'model', label: 'Model' },
                { key: 'serial_number', label: 'Serial #' },
                { key: 'status', label: 'Status' },
                { key: 'assigned_employee_name', label: 'Assigned To' },
              ])
            }
            disabled={!assets.length}
            className="btn-secondary"
          >
            <Download className="h-4 w-4" /> Export CSV
          </button>
          <button onClick={load} className="btn-secondary"><RefreshCw className="h-4 w-4" /></button>
          {(user?.role === 'admin' || user?.role === 'technician') && (
            <button onClick={() => setShowAdd((v) => !v)} className="btn-primary"><Plus className="h-4 w-4" /> Add Asset</button>
          )}
        </div>
      </div>

      {msg && <div className="rounded-xl border border-blue-500/30 bg-blue-500/10 px-4 py-2.5 text-xs text-blue-200">{msg}</div>}

      {showAdd && (
        <form onSubmit={handleAdd} className="card p-5 grid grid-cols-1 gap-3 md:grid-cols-3">
          <input required placeholder="Asset Tag (e.g. LAP-205)" value={form.asset_tag} onChange={(e) => setForm({ ...form, asset_tag: e.target.value })} className="input-dark" />
          <input required placeholder="Asset Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="input-dark" />
          <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className="input-dark">
            <option value="laptop">Laptop</option>
            <option value="monitor">Monitor</option>
            <option value="desktop">Desktop</option>
            <option value="keyboard">Keyboard</option>
            <option value="mouse">Mouse</option>
            <option value="headset">Headset</option>
            <option value="charger">Charger</option>
          </select>
          <input placeholder="Brand" value={form.brand} onChange={(e) => setForm({ ...form, brand: e.target.value })} className="input-dark" />
          <input placeholder="Model" value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} className="input-dark" />
          <input placeholder="Serial Number" value={form.serial_number} onChange={(e) => setForm({ ...form, serial_number: e.target.value })} className="input-dark" />
          <div className="md:col-span-3 flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Asset</button>
          </div>
        </form>
      )}

      <div className="flex flex-col sm:flex-row gap-3">
        <select value={category} onChange={(e) => setCategory(e.target.value)} className="input-dark w-full sm:w-44">
          <option value="">All Categories</option>
          <option value="laptop">Laptops</option>
          <option value="monitor">Monitors</option>
          <option value="headset">Headsets</option>
          <option value="keyboard">Keyboards</option>
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="input-dark w-full sm:w-44">
          <option value="">All Statuses</option>
          <option value="available">Available</option>
          <option value="assigned">Assigned</option>
          <option value="under_maintenance">Under Maintenance</option>
          <option value="damaged">Damaged</option>
        </select>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[620px] text-left text-sm">
            <thead className="border-b border-slate-800 bg-[#0a0f1c] text-xs uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-5 py-3.5">Tag</th>
                <th className="px-5 py-3.5">Asset</th>
                <th className="px-5 py-3.5">Category</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5">Assigned To</th>
                <th className="px-5 py-3.5">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {assets.map((a) => (
                <tr key={a.id} className="hover:bg-slate-800/30">
                  <td className="px-5 py-3.5 font-mono text-xs text-cyan-300">{a.asset_tag}</td>
                  <td className="px-5 py-3.5 font-medium text-slate-100">{a.name}</td>
                  <td className="px-5 py-3.5 text-xs text-slate-300 capitalize">{a.category}</td>
                  <td className="px-5 py-3.5"><StatusBadge value={a.status} /></td>
                  <td className="px-5 py-3.5 text-xs text-slate-300">{a.assigned_employee_name || '—'}</td>
                  <td className="px-5 py-3.5">
                    {a.status === 'available' ? (
                      <button onClick={() => handleAllocate(a.id)} className="text-xs font-medium text-blue-400 hover:underline">
                        Allocate to me
                      </button>
                    ) : a.status === 'assigned' && (user?.role === 'admin' || a.assigned_employee_id === user?.employee_id) ? (
                      <button onClick={() => handleReturn(a.id)} className="text-xs font-medium text-amber-400 hover:underline">
                        Return
                      </button>
                    ) : (
                      <span className="text-xs text-slate-600">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
