import React, { useEffect, useState } from 'react';
import { Users, Plus, Search } from 'lucide-react';
import api from '../services/api';
import StatusBadge from '../components/StatusBadge';
import { useAuth } from '../context/AuthContext';

export default function EmployeesPage() {
  const { user } = useAuth();
  const [employees, setEmployees] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [search, setSearch] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ full_name: '', email: '', designation: '', department_id: '' });

  const load = async () => {
    const { data } = await api.get('/api/employees', { params: search ? { search } : {} });
    setEmployees(data.employees || []);
    setDepartments(data.departments || []);
    if (!form.department_id && data.departments?.length) {
      setForm((f) => ({ ...f, department_id: data.departments[0].id }));
    }
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const handleAdd = async (e) => {
    e.preventDefault();
    await api.post('/api/employees', form);
    setShowAdd(false);
    setForm({ full_name: '', email: '', designation: '', department_id: departments[0]?.id || '' });
    load();
  };

  const canAdd = user?.role === 'hr' || user?.role === 'admin';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
            <Users className="h-6 w-6 text-blue-400" />
            Employee Directory
          </h1>
          <p className="text-sm text-slate-400 mt-1">Scoped automatically by role-based access control.</p>
        </div>
        {canAdd && (
          <button onClick={() => setShowAdd((v) => !v)} className="btn-primary">
            <Plus className="h-4 w-4" /> Add Employee
          </button>
        )}
      </div>

      {showAdd && (
        <form onSubmit={handleAdd} className="card p-5 grid grid-cols-1 gap-3 md:grid-cols-4">
          <input required placeholder="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="input-dark" />
          <input required type="email" placeholder="Work Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="input-dark" />
          <input required placeholder="Designation" value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })} className="input-dark" />
          <select value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })} className="input-dark">
            {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <div className="md:col-span-4 flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Create Employee</button>
          </div>
        </form>
      )}

      <div className="relative max-w-md">
        <Search className="h-4 w-4 text-slate-500 absolute left-3 top-3" />
        <input value={search} onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && load()} placeholder="Search employees..." className="input-dark pl-9" />
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
          <thead className="border-b border-slate-800 bg-[#0a0f1c] text-xs uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-5 py-3.5">Code</th>
              <th className="px-5 py-3.5">Employee</th>
              <th className="px-5 py-3.5">Department</th>
              <th className="px-5 py-3.5">Designation</th>
              <th className="px-5 py-3.5">Location</th>
              <th className="px-5 py-3.5">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {employees.map((e) => (
              <tr key={e.id}>
                <td className="px-5 py-3.5 font-mono text-xs text-slate-400">{e.employee_code}</td>
                <td className="px-5 py-3.5">
                  <div className="font-medium text-slate-100">{e.full_name}</div>
                  <div className="text-[11px] text-slate-400">{e.email}</div>
                </td>
                <td className="px-5 py-3.5 text-xs text-slate-300">{e.department_name}</td>
                <td className="px-5 py-3.5 text-xs text-slate-300">{e.designation}</td>
                <td className="px-5 py-3.5 text-xs text-slate-400">{e.location}</td>
                <td className="px-5 py-3.5"><StatusBadge value={e.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      </div>
    </div>
  );
}
