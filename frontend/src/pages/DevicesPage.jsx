import React, { useEffect, useState } from 'react';
import { Activity, RefreshCw, Terminal, Wifi, WifiOff, TrendingUp } from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts';
import api from '../services/api';
import StatusBadge from '../components/StatusBadge';

function MeterBar({ label, value, warn, crit }) {
  const pct = Math.min(100, Math.max(0, Number(value) || 0));
  const color = pct >= crit ? 'bg-rose-500' : pct >= warn ? 'bg-amber-500' : 'bg-emerald-500';
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-[11px]">
        <span className="text-slate-400">{label}</span>
        <span className="font-semibold text-slate-200 tabular-nums">{pct.toFixed(1)}%</span>
      </div>
      <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
        <div className={`h-full rounded-full transition-all duration-500 ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function TelemetryTooltip({ active, payload, label }) {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="rounded-xl border border-slate-700/80 bg-[#0b1120]/95 px-3 py-2 text-xs shadow-xl backdrop-blur-xl">
      <div className="text-[10px] text-slate-400 mb-1">{label}</div>
      {payload.map((entry) => (
        <div key={entry.dataKey} className="flex items-center justify-between gap-4">
          <span className="flex items-center gap-1.5 text-slate-200">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
            {entry.name}
          </span>
          <span className="font-bold text-white tabular-nums">{Number(entry.value).toFixed(1)}%</span>
        </div>
      ))}
    </div>
  );
}

export default function DevicesPage() {
  const [devices, setDevices] = useState([]);
  const [thresholds, setThresholds] = useState({});
  const [selectedId, setSelectedId] = useState(null);
  const [heartbeats, setHeartbeats] = useState([]);

  const load = async () => {
    try {
      const { data } = await api.get('/api/devices');
      const list = data.devices || [];
      setDevices(list);
      setThresholds(data.thresholds || {});
      if (!selectedId && list.length) {
        setSelectedId(list[0].id);
      }
    } catch {
      // ignore
    }
  };

  const loadHistory = async (devId) => {
    if (!devId) return;
    try {
      const { data } = await api.get(`/api/devices/${devId}/health`);
      const rows = (data.heartbeats || [])
        .slice()
        .reverse()
        .map((hb) => ({
          time: new Date(hb.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
          cpu: Number(hb.cpu_percent),
          ram: Number(hb.ram_percent),
          disk: Number(hb.disk_percent),
        }));
      setHeartbeats(rows);
    } catch {
      setHeartbeats([]);
    }
  };

  useEffect(() => {
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    loadHistory(selectedId);
    const id = setInterval(() => loadHistory(selectedId), 5000);
    return () => clearInterval(id);
  }, [selectedId]);

  const selectedDevice = devices.find((d) => d.id === selectedId) || null;

  // Provide a single-point snapshot if no historical heartbeats have arrived yet
  const chartData =
    heartbeats.length > 0
      ? heartbeats
      : selectedDevice
      ? [
          {
            time: 'Latest',
            cpu: Number(selectedDevice.cpu_percent || 0),
            ram: Number(selectedDevice.ram_percent || 0),
            disk: Number(selectedDevice.disk_percent || 0),
          },
        ]
      : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
            <Activity className="h-6 w-6 text-cyan-400" />
            Live Device Monitoring
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Real psutil heartbeats auto-refresh every 5s. Offline timeout: {thresholds.offline_seconds || 60}s.
          </p>
        </div>
        <button onClick={() => { load(); loadHistory(selectedId); }} className="btn-secondary">
          <RefreshCw className="h-4 w-4" /> Refresh
        </button>
      </div>

      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        {devices.map((d) => {
          const isSelected = d.id === selectedId;
          return (
            <button
              key={d.id}
              type="button"
              onClick={() => setSelectedId(d.id)}
              className={`card-hover p-5 space-y-4 text-left ${
                isSelected ? 'ring-2 ring-cyan-500/40 border-cyan-500/45' : ''
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-base font-bold text-white">{d.hostname}</h2>
                    {d.is_real_agent ? (
                      <span className="rounded-full bg-cyan-500/15 border border-cyan-500/30 px-2 py-0.5 text-[10px] font-semibold text-cyan-300">
                        LIVE PSUTIL
                      </span>
                    ) : (
                      <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[10px] text-slate-400">
                        DEMO SEED
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-slate-400 mt-0.5 font-mono">
                    {d.device_identifier} · {d.employee_name}
                  </div>
                </div>
                <StatusBadge value={d.health_status} />
              </div>

              <div className="space-y-3">
                <MeterBar label="CPU Usage" value={d.cpu_percent} warn={thresholds.cpu_warning || 75} crit={thresholds.cpu_critical || 90} />
                <MeterBar label="RAM Usage" value={d.ram_percent} warn={thresholds.ram_warning || 80} crit={thresholds.ram_critical || 90} />
                <MeterBar label="Disk Usage" value={d.disk_percent} warn={thresholds.disk_warning || 85} crit={thresholds.disk_critical || 95} />
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3 text-xs text-slate-400">
                <span className="flex items-center gap-1.5">
                  {d.network_connected ? <Wifi className="h-3.5 w-3.5 text-emerald-400" /> : <WifiOff className="h-3.5 w-3.5 text-rose-400" />}
                  {d.network_connected ? 'Connected' : 'Disconnected'} · Free RAM {d.available_memory_gb} GB
                </span>
                <span>
                  Last HB: {d.last_heartbeat ? new Date(d.last_heartbeat).toLocaleTimeString() : 'Never'}
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {/* Live Telemetry Trend Chart */}
      {selectedDevice && (
        <div className="card p-5 sm:p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-cyan-400" />
                Live Telemetry Trend — {selectedDevice.hostname}
              </h2>
              <p className="text-[11px] text-slate-500 mt-0.5">
                {heartbeats.length > 0
                  ? `Showing last ${heartbeats.length} real heartbeat sample(s)`
                  : 'Waiting for psutil heartbeats — showing latest snapshot'}
              </p>
            </div>
            <div className="flex items-center gap-3 text-[11px] text-slate-400">
              <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-cyan-400" /> CPU</span>
              <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-rose-400" /> RAM</span>
              <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-violet-400" /> Disk</span>
            </div>
          </div>

          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="cpuGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#22d3ee" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#22d3ee" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="ramGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#fb7185" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#fb7185" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="diskGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#a78bfa" stopOpacity={0.25} />
                    <stop offset="100%" stopColor="#a78bfa" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 4" stroke="rgba(148,163,184,0.08)" vertical={false} />
                <XAxis dataKey="time" axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 10 }} />
                <YAxis domain={[0, 100]} axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 10 }} />
                <Tooltip content={<TelemetryTooltip />} />
                <Area type="monotone" dataKey="cpu" name="CPU" stroke="#22d3ee" strokeWidth={2} fill="url(#cpuGrad)" isAnimationActive animationDuration={500} />
                <Area type="monotone" dataKey="ram" name="RAM" stroke="#fb7185" strokeWidth={2} fill="url(#ramGrad)" isAnimationActive animationDuration={500} />
                <Area type="monotone" dataKey="disk" name="Disk" stroke="#a78bfa" strokeWidth={2} fill="url(#diskGrad)" isAnimationActive animationDuration={500} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Live agent startup hint */}
      <div className="card p-5 space-y-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Terminal className="h-4 w-4 text-blue-400" />
          Connect Your Real Laptop (Demo 3)
        </div>
        <pre className="rounded-xl bg-[#090d16] border border-slate-800 p-3.5 text-xs font-mono text-cyan-300 overflow-x-auto">
{`cd monitoring
pip install -r requirements.txt
python device_monitor.py --api-url http://localhost:8000 --device-id DEV-SAKETH-LAP101 --interval 10`}
        </pre>
      </div>
    </div>
  );
}
