import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  User,
  Mail,
  Phone,
  MapPin,
  ShieldCheck,
  Briefcase,
  Calendar,
  Save,
  CheckCircle2,
  Sun,
  Moon,
  Volume2,
  LogOut,
  LifeBuoy,
  Laptop,
  Globe,
  ArrowLeftRight,
} from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';

const AVATAR_THEMES = [
  { id: 'from-blue-600 to-violet-600', label: 'Electric Indigo' },
  { id: 'from-cyan-500 to-blue-600', label: 'Ocean Cyan' },
  { id: 'from-emerald-500 to-teal-600', label: 'Emerald Mint' },
  { id: 'from-violet-600 to-fuchsia-600', label: 'Royal Violet' },
  { id: 'from-amber-500 to-rose-500', label: 'Sunset Coral' },
];

export default function AccountPage() {
  const { user, login, logout, updatePreferences, getAvatarGradient, setAvatarGradient, systemStatus } = useAuth();
  const { theme, setTheme } = useTheme();
  const navigate = useNavigate();
  const [accounts, setAccounts] = useState([]);
  const [switchingEmail, setSwitchingEmail] = useState('');

  const [form, setForm] = useState({
    full_name: user?.full_name || '',
    avatar_initials: user?.avatar_initials || '',
    phone: '',
    location: '',
    preferred_language: user?.preferred_language || 'auto',
  });
  const [meta, setMeta] = useState({});
  const [stats, setStats] = useState({ total_tickets: 0, active_tickets: 0, assigned_assets: 0 });
  const [autoPlayVoice, setAutoPlayVoice] = useState(() => {
    try {
      return localStorage.getItem('officeops_autoplay_voice') !== 'false';
    } catch {
      return true;
    }
  });
  const [selectedGrad, setSelectedGrad] = useState(getAvatarGradient());
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    api
      .get('/api/auth/me')
      .then(({ data }) => {
        setForm({
          full_name: data.user.full_name || '',
          avatar_initials: data.user.avatar_initials || '',
          phone: data.employee?.phone || '',
          location: data.employee?.location || '',
          preferred_language: data.user.preferred_language || 'auto',
        });
        setMeta(data.employee || {});
        setStats(data.stats || { total_tickets: 0, active_tickets: 0, assigned_assets: 0 });
      })
      .catch(() => {});
    api
      .get('/api/auth/demo-accounts')
      .then(({ data }) => setAccounts(data.accounts || []))
      .catch(() => {});
  }, [user?.email]);

  const handleSwitchAccount = async (targetEmail) => {
    if (!targetEmail || targetEmail === user?.email) return;
    setSwitchingEmail(targetEmail);
    try {
      await login(targetEmail);
      navigate('/account');
    } finally {
      setSwitchingEmail('');
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg('');
    setErrorMsg('');
    try {
      await updatePreferences({
        full_name: form.full_name,
        avatar_initials: form.avatar_initials,
        phone: form.phone,
        location: form.location,
        preferred_language: form.preferred_language,
      });
      setAvatarGradient(selectedGrad);
      try {
        localStorage.setItem('officeops_autoplay_voice', String(autoPlayVoice));
      } catch {
        // ignore
      }
      setSavedMsg('Your account changes have been saved.');
      setTimeout(() => setSavedMsg(''), 3000);
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || 'Could not save account settings.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Profile Hero Card */}
      <section className="voice-glass-stage relative overflow-hidden rounded-3xl border border-slate-800/80 p-6 sm:p-8">
        <div className="flex flex-col sm:flex-row items-center sm:items-start gap-6">
          <div
            className={`flex h-24 w-24 shrink-0 items-center justify-center rounded-3xl bg-gradient-to-br ${selectedGrad} text-3xl font-extrabold text-white shadow-xl transition-all duration-300`}
          >
            {(form.avatar_initials || user?.avatar_initials || 'OP').toUpperCase().slice(0, 3)}
          </div>
          <div className="flex-1 text-center sm:text-left min-w-0">
            <div className="flex flex-wrap items-center justify-center sm:justify-start gap-2">
              <h1 className="text-2xl sm:text-3xl font-bold text-white tracking-tight truncate">
                {form.full_name || user?.full_name}
              </h1>
              <span className="rounded-full border border-blue-500/35 bg-blue-500/15 px-3 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-blue-300">
                {user?.role}
              </span>
            </div>
            <p className="text-sm text-slate-400 mt-1">
              {meta.designation || user?.department_name} · {user?.email}
            </p>

            {/* Quick personal stats */}
            <div className="mt-4 flex flex-wrap justify-center sm:justify-start gap-3 text-xs">
              <button
                type="button"
                onClick={() => navigate('/tickets')}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700/80 bg-[#090d16]/75 px-3 py-1.5 text-slate-200 hover:border-blue-500/40 transition"
              >
                <LifeBuoy className="h-3.5 w-3.5 text-amber-400" />
                <strong>{stats.active_tickets}</strong> active tickets
              </button>
              <button
                type="button"
                onClick={() => navigate('/assets')}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700/80 bg-[#090d16]/75 px-3 py-1.5 text-slate-200 hover:border-blue-500/40 transition"
              >
                <Laptop className="h-3.5 w-3.5 text-cyan-400" />
                <strong>{stats.assigned_assets}</strong> assigned assets
              </button>
              {meta.joining_date && (
                <span className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700/80 bg-[#090d16]/75 px-3 py-1.5 text-slate-300">
                  <Calendar className="h-3.5 w-3.5 text-violet-400" />
                  Joined {meta.joining_date}
                </span>
              )}
            </div>
          </div>
        </div>
      </section>

      <form onSubmit={handleSave} className="space-y-6">
        {/* Editable Personal Profile */}
        <section className="card p-6 space-y-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-white flex items-center gap-2">
                <User className="h-4 w-4 text-blue-400" />
                Personal Profile
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Customize how your name, badge, and contact info appear across OfficeOps AI.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Display Name</label>
              <input
                required
                minLength={2}
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                className="input-dark"
                placeholder="Your full name"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Avatar Initials (1–3 chars)</label>
              <input
                maxLength={3}
                value={form.avatar_initials}
                onChange={(e) => setForm({ ...form, avatar_initials: e.target.value.toUpperCase() })}
                className="input-dark font-mono uppercase"
                placeholder="AR"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300 flex items-center gap-1.5">
                <Phone className="h-3.5 w-3.5 text-slate-400" /> Phone Number
              </label>
              <input
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                className="input-dark"
                placeholder="+91-9876543210"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300 flex items-center gap-1.5">
                <MapPin className="h-3.5 w-3.5 text-slate-400" /> Office Location
              </label>
              <input
                value={form.location}
                onChange={(e) => setForm({ ...form, location: e.target.value })}
                className="input-dark"
                placeholder="Hyderabad HQ - Floor 4"
              />
            </div>
          </div>

          {/* Avatar Color Theme Picker */}
          <div>
            <label className="mb-2 block text-xs font-medium text-slate-300">Avatar Accent Color</label>
            <div className="flex flex-wrap gap-2.5">
              {AVATAR_THEMES.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setSelectedGrad(t.id)}
                  title={t.label}
                  className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs font-medium transition-all ${
                    selectedGrad === t.id
                      ? 'border-blue-500 bg-blue-500/15 text-blue-300 scale-[1.03]'
                      : 'border-slate-800 bg-[#090d16] text-slate-400 hover:border-slate-600'
                  }`}
                >
                  <span className={`h-4 w-4 rounded-full bg-gradient-to-br ${t.id}`} />
                  {t.label}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Voice & Theme Preferences */}
        <section className="card p-6 space-y-5">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Globe className="h-4 w-4 text-violet-400" />
            Voice &amp; Workspace Preferences
          </h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Preferred Voice Language</label>
              <select
                value={form.preferred_language}
                onChange={(e) => setForm({ ...form, preferred_language: e.target.value })}
                className="input-dark"
              >
                <option value="auto">Auto Detect (English / Telugu / Tenglish)</option>
                <option value="en-IN">English (India)</option>
                <option value="te-IN">Telugu (తెలుగు)</option>
                <option value="tenglish">Tenglish (Code-mixed)</option>
              </select>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Theme</label>
              <div className="grid grid-cols-2 gap-2.5">
                <button
                  type="button"
                  onClick={() => setTheme('dark')}
                  className={`flex items-center justify-center gap-2 rounded-xl border py-2.5 text-xs font-medium transition ${
                    theme === 'dark'
                      ? 'border-blue-500/60 bg-blue-500/15 text-blue-300'
                      : 'border-slate-800 bg-[#090d16] text-slate-400 hover:border-slate-700'
                  }`}
                >
                  <Moon className="h-3.5 w-3.5" /> Dark
                </button>
                <button
                  type="button"
                  onClick={() => setTheme('light')}
                  className={`flex items-center justify-center gap-2 rounded-xl border py-2.5 text-xs font-medium transition ${
                    theme === 'light'
                      ? 'border-blue-500/60 bg-blue-500/15 text-blue-600'
                      : 'border-slate-800 bg-[#090d16] text-slate-400 hover:border-slate-700'
                  }`}
                >
                  <Sun className="h-3.5 w-3.5" /> Light
                </button>
              </div>
            </div>
          </div>

          <label className="flex items-center justify-between gap-4 rounded-xl border border-slate-800 bg-[#090d16] px-4 py-3 cursor-pointer">
            <div className="flex items-center gap-3">
              <Volume2 className="h-4 w-4 text-cyan-400" />
              <div>
                <div className="text-xs font-semibold text-slate-100">Auto-play voice responses</div>
                <div className="text-[11px] text-slate-400">Speak AI replies automatically in the Voice Studio.</div>
              </div>
            </div>
            <input
              type="checkbox"
              checked={autoPlayVoice}
              onChange={(e) => setAutoPlayVoice(e.target.checked)}
              className="h-4 w-4 accent-blue-600"
            />
          </label>
        </section>

        {/* Save Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs">
            {savedMsg && (
              <span className="inline-flex items-center gap-1.5 text-emerald-400 font-medium">
                <CheckCircle2 className="h-4 w-4" />
                {savedMsg}
              </span>
            )}
            {errorMsg && <span className="text-rose-400 font-medium">{errorMsg}</span>}
          </div>
          <button type="submit" disabled={saving} className="btn-primary w-full sm:w-auto px-6">
            <Save className="h-4 w-4" />
            {saving ? 'Saving…' : 'Save Account Changes'}
          </button>
        </div>
      </form>

      {/* Switch Account (centralized here instead of cluttering the sidebar) */}
      {accounts.length > 0 && (
        <section className="card p-6 space-y-4">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <ArrowLeftRight className="h-4 w-4 text-blue-400" />
              Switch Account
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Jump between Admin, HR, IT Technician, and Employee accounts right from here.
            </p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {accounts.map((acc) => {
              const isCurrent = acc.email === user?.email;
              return (
                <button
                  key={acc.email}
                  type="button"
                  disabled={isCurrent || Boolean(switchingEmail)}
                  onClick={() => handleSwitchAccount(acc.email)}
                  className={`flex items-center gap-3 rounded-xl border px-3.5 py-2.5 text-left transition-all ${
                    isCurrent
                      ? 'border-blue-500/50 bg-blue-500/10 cursor-default'
                      : 'border-slate-800 bg-[#090d16] hover:border-blue-500/40 hover:bg-slate-900/70'
                  }`}
                >
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-blue-600/85 to-violet-600/85 text-xs font-bold text-white">
                    {acc.avatar_initials || 'OP'}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-xs font-semibold text-slate-100">{acc.full_name}</span>
                      <span className="rounded-full bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase text-blue-300">
                        {acc.role}
                      </span>
                    </div>
                    <div className="truncate text-[11px] text-slate-400">{acc.email}</div>
                  </div>
                  {isCurrent && (
                    <span className="text-[10px] font-semibold text-emerald-400 shrink-0">Active</span>
                  )}
                  {switchingEmail === acc.email && (
                    <span className="text-[10px] text-blue-300 shrink-0">Switching…</span>
                  )}
                </button>
              );
            })}
          </div>
        </section>
      )}

      {/* Read-only Organization & Security Details */}
      <section className="card p-6 space-y-4">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
          Workspace Identity (Read-Only)
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div className="rounded-xl border border-slate-800 bg-[#090d16] p-3.5">
            <div className="text-slate-400 flex items-center gap-1"><Mail className="h-3 w-3" /> Email</div>
            <div className="text-slate-100 font-medium mt-1 truncate">{user?.email}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-[#090d16] p-3.5">
            <div className="text-slate-400 flex items-center gap-1"><Briefcase className="h-3 w-3" /> Department</div>
            <div className="text-slate-100 font-medium mt-1">{user?.department_name || 'N/A'} · {meta.employee_code || '—'}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-[#090d16] p-3.5">
            <div className="text-slate-400">Auth / DB Mode</div>
            <div className="text-slate-100 font-medium mt-1">{systemStatus?.data_mode || 'local_dev'}</div>
          </div>
        </div>
        <div className="flex justify-end pt-1">
          <button
            type="button"
            onClick={() => {
              logout();
              navigate('/login');
            }}
            className="btn-secondary text-xs hover:border-rose-500/40 hover:text-rose-400"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out of Workspace
          </button>
        </div>
      </section>
    </div>
  );
}
