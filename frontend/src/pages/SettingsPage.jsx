import React, { useState } from 'react';
import { Settings, CheckCircle2, Sun, Moon, RotateCcw, Shield } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import api from '../services/api';

export default function SettingsPage() {
  const { user, systemStatus, updatePreferences } = useAuth();
  const { theme, setTheme } = useTheme();
  const [lang, setLang] = useState(user?.preferred_language || 'auto');
  const [saved, setSaved] = useState(false);
  const [resetMsg, setResetMsg] = useState('');
  const [resetting, setResetting] = useState(false);

  const handleSave = async () => {
    await updatePreferences(lang);
    setSaved(true);
    setTimeout(() => setSaved(false), 2500);
  };

  const handleResetDemo = async () => {
    if (!window.confirm('Reset all local demo tickets, assets, inventory, onboarding, and logs back to fresh seed data?')) {
      return;
    }
    setResetting(true);
    setResetMsg('');
    try {
      const { data } = await api.post('/api/system/reset-demo');
      setResetMsg(data.message || 'Demo data reset.');
    } catch (err) {
      setResetMsg(err.response?.data?.detail || 'Reset failed.');
    } finally {
      setResetting(false);
    }
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
          <Settings className="h-6 w-6 text-slate-300" />
          Settings & Runtime Status
        </h1>
        <p className="text-sm text-slate-400 mt-1">Manage appearance, voice preferences, and inspect backend provider modes.</p>
      </div>

      <div className="card p-6 space-y-4">
        <h2 className="text-sm font-semibold text-white">Appearance</h2>
        <div className="grid grid-cols-2 gap-3 max-w-sm">
          <button
            type="button"
            onClick={() => setTheme('dark')}
            className={`flex items-center justify-center gap-2 rounded-xl border px-4 py-3 text-sm font-medium transition-all ${
              theme === 'dark'
                ? 'border-blue-500/60 bg-blue-500/15 text-blue-300 shadow-sm'
                : 'border-slate-800 bg-[#090d16] text-slate-400 hover:border-slate-700'
            }`}
          >
            <Moon className="h-4 w-4" />
            Dark
          </button>
          <button
            type="button"
            onClick={() => setTheme('light')}
            className={`flex items-center justify-center gap-2 rounded-xl border px-4 py-3 text-sm font-medium transition-all ${
              theme === 'light'
                ? 'border-blue-500/60 bg-blue-500/15 text-blue-600 shadow-sm'
                : 'border-slate-800 bg-[#090d16] text-slate-400 hover:border-slate-700'
            }`}
          >
            <Sun className="h-4 w-4" />
            Light
          </button>
        </div>
      </div>

      <div className="card p-6 space-y-4">
        <h2 className="text-sm font-semibold text-white">Voice Language Preference</h2>
        <div className="flex flex-col sm:flex-row gap-3 sm:items-center">
          <select value={lang} onChange={(e) => setLang(e.target.value)} className="input-dark w-full sm:w-64">
            <option value="auto">Auto Detect (English / Telugu / Tenglish)</option>
            <option value="en-IN">English (India)</option>
            <option value="te-IN">Telugu (తెలుగు)</option>
            <option value="tenglish">Tenglish (Code-mixed)</option>
          </select>
          <button onClick={handleSave} className="btn-primary">Save Preference</button>
          {saved && (
            <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
              <CheckCircle2 className="h-4 w-4" /> Saved
            </span>
          )}
        </div>
      </div>

      <div className="card p-6 space-y-3">
        <h2 className="text-sm font-semibold text-white">Connected Services</h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div className="rounded-xl border border-slate-800 bg-[#090d16] p-4">
            <div className="text-slate-400">Supervisor Brain</div>
            <div className="text-base font-bold text-white mt-1">{systemStatus?.llm_provider_mode || systemStatus?.provider_mode || 'unknown'}</div>
            <div className="text-[11px] text-slate-500 mt-1">
              Model: {systemStatus?.supervisor_model || systemStatus?.gemini_model}. Set GEMINI_API_KEY in backend/.env to enable Gemini Supervisor.
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-[#090d16] p-4">
            <div className="text-slate-400">Voice &amp; Audio Engine</div>
            <div className="text-base font-bold text-white mt-1">{systemStatus?.voice_provider_mode || 'unknown'}</div>
            <div className="text-[11px] text-slate-500 mt-1">
              Sarvam models: {systemStatus?.sarvam_models?.stt} · {systemStatus?.sarvam_models?.tts}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-[#090d16] p-4">
            <div className="text-slate-400">Database Mode</div>
            <div className="text-base font-bold text-white mt-1">{systemStatus?.data_mode || 'unknown'}</div>
            <div className="text-[11px] text-slate-500 mt-1">
              Heartbeat auth key:{' '}
              <strong className={systemStatus?.device_key_required ? 'text-emerald-400' : 'text-amber-400'}>
                {systemStatus?.device_key_required ? 'Required' : 'Open (Dev)'}
              </strong>
            </div>
          </div>
        </div>
      </div>

      {user?.role === 'admin' && systemStatus?.data_mode === 'local_dev' && (
        <div className="card p-6 space-y-3 border-amber-500/25">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Shield className="h-4 w-4 text-amber-400" />
            Admin Demo Tools
          </h2>
          <p className="text-xs text-slate-400">
            Quickly restore all local SQLite tables (tickets, assets, inventory, onboarding, devices, logs) to fresh seed state between demo rounds.
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={handleResetDemo}
              disabled={resetting}
              className="btn-secondary border-amber-500/40 text-amber-300 hover:bg-amber-500/10"
            >
              <RotateCcw className={`h-4 w-4 ${resetting ? 'animate-spin' : ''}`} />
              {resetting ? 'Resetting…' : 'Reset Demo Data'}
            </button>
            {resetMsg && <span className="text-xs text-emerald-400 font-medium">{resetMsg}</span>}
          </div>
        </div>
      )}
    </div>
  );
}
