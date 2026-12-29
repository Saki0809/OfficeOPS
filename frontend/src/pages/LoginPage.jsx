import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Sparkles, Mic, ShieldCheck, ArrowRight, Cpu, Building2, Briefcase } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';

const ROLE_DESC = {
  employee: 'Demo 1: Report slow laptop, Telugu ticket & monitor request',
  technician: 'Manage IT tickets, assignments & live device monitoring',
  hr: 'Demo 2: Onboard 5 developers & detect laptop shortage',
  admin: 'Full analytics, approvals, inventory & company knowledge',
};

const DESIGNATION_SUGGESTIONS = [
  'Software Engineer',
  'Senior Software Engineer',
  'IT Support Engineer',
  'Systems & Network Specialist',
  'HR Operations Manager',
  'VP Operations & IT Admin',
  'Product Designer',
];

const DEFAULT_DEPARTMENTS = [
  { id: '10000000-0000-0000-0000-000000000001', name: 'Engineering', code: 'ENG' },
  { id: '10000000-0000-0000-0000-000000000002', name: 'IT Operations', code: 'IT' },
  { id: '10000000-0000-0000-0000-000000000003', name: 'Human Resources', code: 'HR' },
  { id: '10000000-0000-0000-0000-000000000004', name: 'Administration', code: 'ADM' },
  { id: '10000000-0000-0000-0000-000000000005', name: 'Design', code: 'DES' },
];

export default function LoginPage() {
  const [accounts, setAccounts] = useState([]);
  const [departments, setDepartments] = useState(DEFAULT_DEPARTMENTS);
  const [email, setEmail] = useState('saketh@officeops.ai');
  const [fullName, setFullName] = useState('');
  const [departmentId, setDepartmentId] = useState(DEFAULT_DEPARTMENTS[0].id);
  const [designation, setDesignation] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const { login, systemStatus } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    api
      .get('/api/auth/demo-accounts')
      .then((res) => {
        setAccounts(res.data.accounts || []);
        const depts = res.data.departments || [];
        if (depts.length > 0) {
          setDepartments(depts);
          setDepartmentId((prev) => prev || depts[0].id);
        }
      })
      .catch(() => {
        // Keep DEFAULT_DEPARTMENTS populated if backend is unreachable
      });
  }, []);

  const handleLogin = async (targetEmail, includeOrgFields = false) => {
    setError('');
    setSubmitting(true);
    try {
      if (includeOrgFields) {
        await login({
          email: targetEmail || email,
          full_name: fullName.trim() || undefined,
          department_id: departmentId || undefined,
          designation: designation.trim() || undefined,
        });
      } else {
        await login(targetEmail || email);
      }
      navigate('/voice');
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to sign in. Verify backend is running.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#07090f] flex items-center justify-center p-4 sm:p-6 relative overflow-hidden">
      <div className="pointer-events-none absolute -top-40 left-1/4 h-96 w-96 rounded-full bg-blue-600/15 blur-[120px]" />
      <div className="pointer-events-none absolute -bottom-40 right-1/4 h-96 w-96 rounded-full bg-violet-600/15 blur-[120px]" />

      <div className="relative z-10 grid w-full max-w-5xl grid-cols-1 gap-8 lg:grid-cols-2 items-center">
        {/* Left brand panel */}
        <div className="space-y-6 px-2">
          <div className="inline-flex items-center gap-2 rounded-full border border-blue-500/30 bg-blue-500/10 px-3 py-1 text-xs font-medium text-blue-300">
            <Sparkles className="h-3.5 w-3.5" />
            Voice-First Agentic AI Platform
          </div>
          <h1 className="text-4xl font-extrabold tracking-tight text-white sm:text-5xl leading-[1.1]">
            OfficeOps <span className="bg-gradient-to-r from-blue-400 to-violet-400 bg-clip-text text-transparent">AI</span>
          </h1>
          <p className="text-lg text-slate-300 leading-relaxed">
            One Voice. Every Department. One Intelligent Workplace.
          </p>
          <p className="text-sm text-slate-400 leading-relaxed max-w-md">
            Speak naturally in <span className="text-slate-200 font-medium">English, Telugu, or Tenglish</span>.
            Tell us your department and designation below so OfficeOps tailors your access and AI context automatically.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
            <div className="card p-3.5 flex items-start gap-3">
              <Mic className="h-5 w-5 text-blue-400 shrink-0 mt-0.5" />
              <div>
                <div className="text-xs font-semibold text-slate-100">Sarvam AI Voice Pipeline</div>
                <div className="text-[11px] text-slate-400">Saaras v4 · Bulbul TTS</div>
              </div>
            </div>
            <div className="card p-3.5 flex items-start gap-3">
              <Cpu className="h-5 w-5 text-violet-400 shrink-0 mt-0.5" />
              <div>
                <div className="text-xs font-semibold text-slate-100">Gemini Supervisor</div>
                <div className="text-[11px] text-slate-400">Live tool calling &amp; DB ops</div>
              </div>
            </div>
          </div>

          {systemStatus && (
            <div className="flex flex-wrap gap-2 text-[11px] text-slate-400">
              <span className="rounded-full border border-slate-800 bg-slate-900/70 px-2.5 py-1">
                DB: <strong className="text-slate-200">{systemStatus.data_mode}</strong>
              </span>
              <span className="rounded-full border border-slate-800 bg-slate-900/70 px-2.5 py-1">
                Supervisor: <strong className="text-slate-200">{systemStatus.llm_provider_mode || systemStatus.provider_mode}</strong>
              </span>
            </div>
          )}
        </div>

        {/* Right sign-in card */}
        <div className="card p-6 sm:p-8 shadow-2xl shadow-black/50">
          <div className="mb-5">
            <h2 className="text-xl font-bold text-white">Sign in to Workspace</h2>
            <p className="text-xs text-slate-400 mt-1">
              Enter your details, select your department &amp; designation, or choose a demo persona.
            </p>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleLogin(email, true);
            }}
            className="space-y-3.5 mb-6"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Work Email</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@officeops.ai"
                  className="input-dark"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Full Name <span className="text-slate-500">(optional)</span></label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Your name"
                  className="input-dark"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-300">
                  <Building2 className="h-3.5 w-3.5 text-blue-400" />
                  Department
                </label>
                <select
                  value={departmentId}
                  onChange={(e) => setDepartmentId(e.target.value)}
                  className="input-dark cursor-pointer"
                >
                  {departments.map((d) => (
                    <option key={d.id} value={d.id} className="bg-slate-900 text-slate-100">
                      {d.name} ({d.code})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-300">
                  <Briefcase className="h-3.5 w-3.5 text-violet-400" />
                  Designation
                </label>
                <input
                  type="text"
                  list="designation-options"
                  value={designation}
                  onChange={(e) => setDesignation(e.target.value)}
                  placeholder="e.g. Software Engineer"
                  className="input-dark"
                />
                <datalist id="designation-options">
                  {DESIGNATION_SUGGESTIONS.map((item) => (
                    <option key={item} value={item} />
                  ))}
                </datalist>
              </div>
            </div>

            {error && (
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {error}
              </div>
            )}
            <button type="submit" disabled={submitting} className="btn-primary w-full py-3">
              {submitting ? 'Signing in...' : 'Launch OfficeOps AI'}
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          <div className="border-t border-slate-800 pt-4">
            <div className="mb-2.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              Quick Demo Personas
            </div>
            <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
              {accounts.map((acc) => (
                <button
                  key={acc.email}
                  disabled={submitting}
                  onClick={() => handleLogin(acc.email, false)}
                  className="w-full flex items-center gap-3 rounded-xl border border-slate-800 bg-[#0a0e18] px-3 py-2 text-left transition hover:border-blue-500/50 hover:bg-slate-900"
                >
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-blue-600/80 to-violet-600/80 text-xs font-bold text-white">
                    {acc.avatar_initials}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-xs font-semibold text-slate-100">{acc.full_name}</span>
                      <span className="rounded-full bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase text-blue-300">
                        {acc.role}
                      </span>
                    </div>
                    <div className="truncate text-[11px] text-slate-400">
                      {ROLE_DESC[acc.role] || acc.email}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
