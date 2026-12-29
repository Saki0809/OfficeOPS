import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Users,
  LifeBuoy,
  CheckCircle2,
  Laptop,
  AlertTriangle,
  Wifi,
  WifiOff,
  Clock,
  ArrowUpRight,
  Sparkles,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
} from 'recharts';
import api from '../services/api';
import { subscribeToTables } from '../services/supabase';
import VoiceOrb from '../components/VoiceOrb';

const HEALTH_COLORS = {
  healthy: '#10b981',
  warning: '#f59e0b',
  critical: '#f43f5e',
  offline: '#64748b',
};

const FALLBACK_COLORS = ['#3b82f6', '#8b5cf6', '#10b981', '#f59e0b', '#f43f5e', '#64748b'];

const QUICK_PROMPTS = [
  { label: 'My laptop is slow again', lang: 'en-IN' },
  { label: 'Naaku extra monitor kavali', lang: 'tenglish' },
  { label: 'Are any devices offline?', lang: 'en-IN' },
];

function formatLabel(raw) {
  return String(raw || '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function GlassTooltip({ active, payload, label, unit = 'items', accent = '#38bdf8' }) {
  if (!active || !payload || !payload.length) return null;
  const item = payload[0];
  const title = formatLabel(label || item.name);
  const val = item.value;
  const dotColor = item.payload?.color || item.color || accent;
  const singular = unit.endsWith('s') ? unit.slice(0, -1) : unit;

  return (
    <div className="animate-msg-in pointer-events-none rounded-2xl border border-slate-700/80 bg-[#0b1120]/95 px-4 py-2.5 shadow-[0_18px_40px_-10px_rgba(0,0,0,0.8)] backdrop-blur-xl">
      <div className="flex items-center gap-2">
        <span
          className="h-2.5 w-2.5 rounded-full shadow-sm"
          style={{ backgroundColor: dotColor, boxShadow: `0 0 10px ${dotColor}` }}
        />
        <span className="text-xs font-semibold text-slate-200">{title}</span>
      </div>
      <div className="mt-1 pl-4 text-sm font-bold text-white tabular-nums">
        {val}{' '}
        <span className="text-xs font-medium text-slate-400">
          {val === 1 ? singular : unit}
        </span>
      </div>
    </div>
  );
}

export default function OverviewPage() {
  const [overview, setOverview] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [activity, setActivity] = useState([]);
  const [hoveredDept, setHoveredDept] = useState(null);
  const [hoveredAsset, setHoveredAsset] = useState(null);
  const [hoveredHealth, setHoveredHealth] = useState(null);
  const navigate = useNavigate();

  const loadAll = async () => {
    try {
      const [ov, an, ac] = await Promise.all([
        api.get('/api/dashboard/overview'),
        api.get('/api/dashboard/analytics'),
        api.get('/api/dashboard/activity?limit=10'),
      ]);
      setOverview(ov.data);
      setAnalytics(an.data);
      setActivity(ac.data.activities || []);
    } catch {
      // handled gracefully
    }
  };

  useEffect(() => {
    loadAll();
    const unsub = subscribeToTables(
      ['tickets', 'devices', 'assets', 'inventory', 'onboarding', 'activity_logs'],
      () => loadAll()
    );
    const poll = setInterval(loadAll, 12000);
    return () => {
      unsub();
      clearInterval(poll);
    };
  }, []);

  const kpis = overview
    ? [
        { label: 'Employees', value: overview.total_employees, icon: Users, color: 'text-blue-400', to: '/employees' },
        { label: 'Active Tickets', value: overview.active_tickets, icon: LifeBuoy, color: 'text-amber-400', to: '/tickets' },
        { label: 'Resolved Tickets', value: overview.resolved_tickets, icon: CheckCircle2, color: 'text-emerald-400', to: '/tickets' },
        { label: 'Available Assets', value: overview.available_assets, icon: Laptop, color: 'text-cyan-400', to: '/assets' },
        { label: 'Low-Stock Items', value: overview.low_stock_items, icon: AlertTriangle, color: 'text-rose-400', to: '/inventory' },
        { label: 'Online Devices', value: overview.online_devices, icon: Wifi, color: 'text-emerald-400', to: '/devices' },
        { label: 'Offline Devices', value: overview.offline_devices, icon: WifiOff, color: 'text-slate-400', to: '/devices' },
        { label: 'Pending Approvals', value: overview.pending_approvals, icon: Clock, color: 'text-violet-400', to: '/inventory' },
      ]
    : [];

  const deptData = (analytics?.tickets_by_department || []).map((d) => ({
    ...d,
    shortName:
      d.name === 'Human Resources'
        ? 'HR'
        : d.name === 'IT Operations'
        ? 'IT Ops'
        : d.name === 'Administration'
        ? 'Admin'
        : d.name,
  }));

  const assetData = (analytics?.assets_by_status || []).map((a) => ({
    ...a,
    label: formatLabel(a.name),
  }));

  const healthData = (analytics?.device_health_distribution || []).map((h, i) => ({
    ...h,
    label: formatLabel(h.name),
    color: HEALTH_COLORS[String(h.name).toLowerCase()] || FALLBACK_COLORS[i % FALLBACK_COLORS.length],
  }));

  const totalDevices = healthData.reduce((acc, h) => acc + h.value, 0);
  const focusedHealth = hoveredHealth !== null ? healthData[hoveredHealth] : null;

  return (
    <div className="space-y-6">
      {/* Voice Agent Spotlight Hero — The Focal Point of the Entire Platform */}
      <section className="voice-glass-stage relative overflow-hidden rounded-3xl border border-blue-500/25 p-6 sm:p-8">
        <div className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-violet-600/20 blur-[100px] animate-aurora" />
        <div className="pointer-events-none absolute -left-20 -bottom-24 h-64 w-64 rounded-full bg-blue-600/20 blur-[100px] animate-aurora" />

        <div className="relative z-10 flex flex-col-reverse md:flex-row items-center justify-between gap-8">
          <div className="flex-1 text-center md:text-left space-y-4">
            <div className="inline-flex items-center gap-1.5 rounded-full border border-blue-400/30 bg-blue-500/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-blue-300">
              <Sparkles className="h-3.5 w-3.5 text-cyan-300" />
              Voice-First Supervisor Agent
            </div>
            <h1 className="text-2xl sm:text-3xl lg:text-4xl font-extrabold tracking-tight text-white leading-tight">
              Run Every Office Operation With{' '}
              <span className="bg-gradient-to-r from-blue-400 via-cyan-300 to-violet-400 bg-clip-text text-transparent">
                One Voice.
              </span>
            </h1>
            <p className="text-sm text-slate-300 max-w-xl mx-auto md:mx-0">
              Speak naturally in English, Telugu, or Tenglish. OfficeOps AI diagnoses live devices, files IT tickets, allocates monitors, and prepares onboarding autonomously.
            </p>

            <div className="flex flex-wrap justify-center md:justify-start gap-2 pt-1">
              {QUICK_PROMPTS.map((qp) => (
                <button
                  key={qp.label}
                  onClick={() =>
                    navigate('/voice', { state: { autoPrompt: qp.label, autoLang: qp.lang } })
                  }
                  className="rounded-full border border-slate-700/80 bg-[#080c15]/80 px-3.5 py-1.5 text-xs text-slate-200 transition-all duration-200 hover:-translate-y-0.5 hover:border-blue-400/50 hover:bg-blue-500/15 hover:text-white active:scale-95"
                >
                  &ldquo;{qp.label}&rdquo;
                </button>
              ))}
            </div>
          </div>

          <div className="shrink-0 flex flex-col items-center gap-2">
            <VoiceOrb
              state="idle"
              size="lg"
              onClick={() => navigate('/voice')}
              title="Launch Voice Assistant"
            />
            <span className="text-[11px] font-medium text-blue-300 tracking-wide">
              Tap to launch Voice Core
            </span>
          </div>
        </div>
      </section>

      {/* Staggered KPI Grid */}
      <div className="grid grid-cols-2 gap-3.5 sm:gap-4 md:grid-cols-4">
        {kpis.map(({ label, value, icon: Icon, color, to }, idx) => (
          <button
            key={label}
            onClick={() => navigate(to)}
            className={`card-hover animate-page-in stagger-${idx + 1} p-4 sm:p-5 text-left group active:scale-[0.98]`}
          >
            <div className="flex items-center justify-between">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900/90 border border-slate-800/80 transition-transform duration-300 group-hover:scale-110">
                <Icon className={`h-5 w-5 ${color}`} />
              </div>
              <ArrowUpRight className="h-4 w-4 text-slate-600 transition-all duration-200 group-hover:text-blue-400 group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
            </div>
            <div className="mt-3 text-2xl sm:text-3xl font-bold tracking-tight text-white tabular-nums">{value}</div>
            <div className="mt-0.5 text-xs font-medium text-slate-400">{label}</div>
          </button>
        ))}
      </div>

      {/* Charts Row 1 */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Tickets by Department */}
        <div className="card p-5 sm:p-6">
          <div className="flex items-center justify-between mb-5">
            <div>
              <h2 className="text-sm font-semibold text-white">Tickets by Department</h2>
              <p className="text-[11px] text-slate-500 mt-0.5">Live support volume breakdown</p>
            </div>
            <span className="rounded-full border border-blue-500/25 bg-blue-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-blue-300">
              {overview?.total_tickets ?? 0} total
            </span>
          </div>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={deptData}
                margin={{ top: 10, right: 8, left: -20, bottom: 0 }}
                onMouseLeave={() => setHoveredDept(null)}
              >
                <defs>
                  <linearGradient id="deptBarGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#38bdf8" stopOpacity={1} />
                    <stop offset="55%" stopColor="#3b82f6" stopOpacity={0.95} />
                    <stop offset="100%" stopColor="#6366f1" stopOpacity={0.75} />
                  </linearGradient>
                  <linearGradient id="deptBarGradGlow" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#67e8f9" stopOpacity={1} />
                    <stop offset="100%" stopColor="#6366f1" stopOpacity={1} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 4" stroke="rgba(148,163,184,0.08)" vertical={false} />
                <XAxis
                  dataKey="shortName"
                  interval={0}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#94a3b8', fontSize: 12 }}
                />
                <YAxis
                  allowDecimals={false}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#64748b', fontSize: 11 }}
                />
                <Tooltip
                  cursor={{ fill: 'rgba(56, 189, 248, 0.06)', radius: 12 }}
                  content={<GlassTooltip unit="tickets" accent="#38bdf8" />}
                  isAnimationActive={true}
                  animationDuration={180}
                />
                <Bar
                  dataKey="value"
                  radius={[10, 10, 4, 4]}
                  maxBarSize={68}
                  animationDuration={850}
                  animationEasing="ease-out"
                  onMouseEnter={(_, idx) => setHoveredDept(idx)}
                >
                  {deptData.map((_, idx) => (
                    <Cell
                      key={idx}
                      fill={hoveredDept === idx ? 'url(#deptBarGradGlow)' : 'url(#deptBarGrad)'}
                      fillOpacity={hoveredDept === null || hoveredDept === idx ? 1 : 0.42}
                      style={{
                        transition: 'fill-opacity 240ms cubic-bezier(0.22,1,0.36,1), filter 240ms ease',
                        filter: hoveredDept === idx ? 'drop-shadow(0 0 14px rgba(56,189,248,0.45))' : 'none',
                        cursor: 'pointer',
                      }}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Device Health Donut with live center readout + interactive legend */}
        <div className="card p-5 sm:p-6">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-white">Device Health Distribution</h2>
              <p className="text-[11px] text-slate-500 mt-0.5">Real psutil &amp; seeded endpoints</p>
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/25 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-300">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
              {overview?.online_devices ?? 0} online
            </span>
          </div>

          <div className="flex flex-col sm:flex-row items-center gap-4">
            <div className="relative h-52 w-52 sm:h-56 sm:w-56 shrink-0">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart onMouseLeave={() => setHoveredHealth(null)}>
                  <Pie
                    data={healthData}
                    dataKey="value"
                    nameKey="label"
                    innerRadius={62}
                    outerRadius={88}
                    paddingAngle={5}
                    cornerRadius={8}
                    stroke="none"
                    animationDuration={900}
                    animationEasing="ease-out"
                    onMouseEnter={(_, idx) => setHoveredHealth(idx)}
                  >
                    {healthData.map((entry, idx) => (
                      <Cell
                        key={idx}
                        fill={entry.color}
                        fillOpacity={hoveredHealth === null || hoveredHealth === idx ? 1 : 0.35}
                        style={{
                          transition: 'fill-opacity 240ms cubic-bezier(0.22,1,0.36,1), filter 240ms ease',
                          filter: hoveredHealth === idx ? `drop-shadow(0 0 12px ${entry.color}88)` : 'none',
                          cursor: 'pointer',
                        }}
                      />
                    ))}
                  </Pie>
                  <Tooltip
                    content={<GlassTooltip unit="devices" />}
                    isAnimationActive={true}
                    animationDuration={180}
                  />
                </PieChart>
              </ResponsiveContainer>
              {/* Smooth center live counter */}
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
                <span className="text-3xl font-bold text-white tabular-nums transition-all duration-200">
                  {focusedHealth ? focusedHealth.value : totalDevices}
                </span>
                <span className="text-[11px] font-medium text-slate-400 transition-all duration-200">
                  {focusedHealth ? focusedHealth.label : 'Total Devices'}
                </span>
              </div>
            </div>

            <div className="flex-1 w-full space-y-2">
              {healthData.map((item, idx) => (
                <button
                  key={item.name}
                  type="button"
                  onMouseEnter={() => setHoveredHealth(idx)}
                  onMouseLeave={() => setHoveredHealth(null)}
                  onClick={() => navigate('/devices')}
                  className={`w-full flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-left transition-all duration-200 ${
                    hoveredHealth === idx
                      ? 'border-slate-600 bg-slate-800/80 scale-[1.015]'
                      : 'border-slate-800/70 bg-[#090d16]/75 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: item.color, boxShadow: `0 0 8px ${item.color}99` }}
                    />
                    <span className="text-xs font-medium text-slate-200">{item.label}</span>
                  </div>
                  <span className="text-xs font-bold text-white tabular-nums">{item.value}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Charts Row 2 */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Asset Allocation by Status */}
        <div className="card p-5 sm:p-6">
          <div className="flex items-center justify-between mb-5">
            <div>
              <h2 className="text-sm font-semibold text-white">Asset Allocation by Status</h2>
              <p className="text-[11px] text-slate-500 mt-0.5">Hardware pool availability</p>
            </div>
            <span className="rounded-full border border-violet-500/25 bg-violet-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-violet-300">
              {overview?.total_assets ?? 0} assets
            </span>
          </div>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={assetData}
                margin={{ top: 10, right: 8, left: -20, bottom: 0 }}
                onMouseLeave={() => setHoveredAsset(null)}
              >
                <defs>
                  <linearGradient id="assetBarGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#a78bfa" stopOpacity={1} />
                    <stop offset="55%" stopColor="#7c3aed" stopOpacity={0.95} />
                    <stop offset="100%" stopColor="#4f46e5" stopOpacity={0.78} />
                  </linearGradient>
                  <linearGradient id="assetBarGradGlow" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#d8b4fe" stopOpacity={1} />
                    <stop offset="100%" stopColor="#7c3aed" stopOpacity={1} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 4" stroke="rgba(148,163,184,0.08)" vertical={false} />
                <XAxis
                  dataKey="label"
                  interval={0}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#94a3b8', fontSize: 11 }}
                />
                <YAxis
                  allowDecimals={false}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#64748b', fontSize: 11 }}
                />
                <Tooltip
                  cursor={{ fill: 'rgba(139, 92, 246, 0.06)', radius: 12 }}
                  content={<GlassTooltip unit="assets" accent="#a78bfa" />}
                  isAnimationActive={true}
                  animationDuration={180}
                />
                <Bar
                  dataKey="value"
                  radius={[10, 10, 4, 4]}
                  maxBarSize={68}
                  animationDuration={850}
                  animationEasing="ease-out"
                  onMouseEnter={(_, idx) => setHoveredAsset(idx)}
                >
                  {assetData.map((_, idx) => (
                    <Cell
                      key={idx}
                      fill={hoveredAsset === idx ? 'url(#assetBarGradGlow)' : 'url(#assetBarGrad)'}
                      fillOpacity={hoveredAsset === null || hoveredAsset === idx ? 1 : 0.42}
                      style={{
                        transition: 'fill-opacity 240ms cubic-bezier(0.22,1,0.36,1), filter 240ms ease',
                        filter: hoveredAsset === idx ? 'drop-shadow(0 0 14px rgba(139,92,246,0.5))' : 'none',
                        cursor: 'pointer',
                      }}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Live Activity Feed */}
        <div className="card p-5 sm:p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
              Live Activity Feed
            </h2>
            <button onClick={() => navigate('/activity')} className="text-xs text-blue-400 hover:text-cyan-300 transition">
              View all →
            </button>
          </div>
          <div className="space-y-2.5 max-h-56 overflow-y-auto pr-1">
            {activity.map((item) => (
              <div
                key={item.id}
                className="flex items-start gap-3 rounded-xl border border-slate-800/80 bg-[#090d16]/85 p-3 transition-all duration-200 hover:border-blue-500/30 hover:bg-[#0e1526]"
              >
                <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-blue-400" />
                <div className="min-w-0 flex-1">
                  <div className="text-xs text-slate-200">{item.description}</div>
                  <div className="mt-1 text-[10px] text-slate-500">
                    {item.actor_name} · {new Date(item.created_at).toLocaleString()}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
