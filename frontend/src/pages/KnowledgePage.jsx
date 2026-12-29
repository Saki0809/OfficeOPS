import React, { useEffect, useState } from 'react';
import { BookOpen, Search, Plus } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';

export default function KnowledgePage() {
  const { user } = useAuth();
  const [entries, setEntries] = useState([]);
  const [query, setQuery] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ title: '', category: 'it_policy', content: '', tags: '' });

  const load = async () => {
    const { data } = query.trim()
      ? await api.post('/api/knowledge/search', { query })
      : await api.get('/api/knowledge');
    setEntries(data.entries || []);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const handleAdd = async (e) => {
    e.preventDefault();
    await api.post('/api/knowledge', {
      title: form.title,
      category: form.category,
      content: form.content,
      tags: form.tags.split(',').map((t) => t.trim()).filter(Boolean),
    });
    setShowAdd(false);
    setForm({ title: '', category: 'it_policy', content: '', tags: '' });
    load();
  };

  const canWrite = user?.role === 'admin' || user?.role === 'hr';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
            <BookOpen className="h-6 w-6 text-violet-400" />
            Company Knowledge Base
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Policies, SLAs, and troubleshooting procedures searched by the voice agent (distinct from live DB telemetry).
          </p>
        </div>
        {canWrite && (
          <button onClick={() => setShowAdd((v) => !v)} className="btn-primary">
            <Plus className="h-4 w-4" /> New Article
          </button>
        )}
      </div>

      {showAdd && (
        <form onSubmit={handleAdd} className="card p-5 space-y-3">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <input required placeholder="Article title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="input-dark md:col-span-2" />
            <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className="input-dark">
              <option value="it_policy">IT Policy</option>
              <option value="troubleshooting">Troubleshooting</option>
              <option value="asset_policy">Asset Policy</option>
              <option value="software_access">Software Access</option>
              <option value="hr_policy">HR Policy</option>
              <option value="onboarding">Onboarding</option>
              <option value="approval_rules">Approval Rules</option>
              <option value="faq">FAQ</option>
            </select>
          </div>
          <textarea required rows={3} placeholder="Policy or procedure content..." value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} className="input-dark" />
          <input placeholder="Tags (comma-separated)" value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} className="input-dark" />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Publish</button>
          </div>
        </form>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          load();
        }}
        className="flex gap-2 max-w-xl"
      >
        <div className="relative flex-1">
          <Search className="h-4 w-4 text-slate-500 absolute left-3 top-3" />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search policies, SLAs, onboarding..." className="input-dark pl-9" />
        </div>
        <button type="submit" className="btn-secondary">Search</button>
      </form>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {entries.map((entry) => (
          <div key={entry.id} className="card p-5 space-y-2.5">
            <div className="flex items-start justify-between gap-2">
              <h2 className="text-sm font-bold text-white">{entry.title}</h2>
              <span className="rounded-full bg-violet-500/15 border border-violet-500/30 px-2 py-0.5 text-[10px] uppercase text-violet-300 shrink-0">
                {entry.category.replace('_', ' ')}
              </span>
            </div>
            <p className="text-xs text-slate-300 leading-relaxed">{entry.content}</p>
            <div className="flex flex-wrap gap-1.5 pt-1">
              {(entry.tags || []).map((t) => (
                <span key={t} className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-400">#{t}</span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
