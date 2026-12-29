import React, { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  Mic,
  LifeBuoy,
  Activity,
  Laptop,
  Boxes,
  UserPlus,
  Users,
  BookOpen,
  History,
  Settings,
  Bell,
  LogOut,
  Menu,
  X,
  Sparkles,
  Sun,
  Moon,
  ChevronRight,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import api from '../services/api';

const NAV_ITEMS = [
  { to: '/voice', label: 'Voice Assistant', icon: Mic, highlight: true },
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/tickets', label: 'IT Support', icon: LifeBuoy },
  { to: '/devices', label: 'Device Monitoring', icon: Activity },
  { to: '/assets', label: 'Assets', icon: Laptop },
  { to: '/inventory', label: 'Inventory', icon: Boxes },
  { to: '/onboarding', label: 'HR & Onboarding', icon: UserPlus, roles: ['admin', 'hr'] },
  { to: '/employees', label: 'Employees', icon: Users },
  { to: '/knowledge', label: 'Knowledge Base', icon: BookOpen },
  { to: '/activity', label: 'Activity Logs', icon: History },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export default function AppLayout() {
  const { user, logout, systemStatus, getAvatarGradient } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);

  const onVoicePage = location.pathname === '/voice';

  useEffect(() => {
    const loadNotifications = async () => {
      try {
        const { data } = await api.get('/api/notifications');
        setUnreadCount(data.unread_count || 0);
      } catch {
        // ignore transient error
      }
    };
    loadNotifications();
    const id = setInterval(loadNotifications, 15000);
    return () => clearInterval(id);
  }, []);

  const statusLoaded = Boolean(systemStatus);
  const isSarvamVoiceLive = (systemStatus?.voice_provider_mode || systemStatus?.provider_mode) === 'sarvam_live';
  const llmMode = systemStatus?.llm_provider_mode || systemStatus?.provider_mode || 'dev_fallback';
  const isSupabaseLive = systemStatus?.data_mode === 'supabase';

  return (
    <div className="relative flex min-h-screen overflow-x-clip bg-[#06080e] text-slate-100">
      {/* Subtle breathing ambient aurora behind the whole workspace */}
      <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        <div className="absolute -top-32 left-[18%] h-[420px] w-[520px] rounded-full bg-blue-600/10 blur-[130px] animate-aurora" />
        <div
          className="absolute -bottom-40 right-[10%] h-[380px] w-[480px] rounded-full bg-violet-600/10 blur-[130px] animate-aurora"
          style={{ animationDelay: '3s' }}
        />
      </div>

      {/* Mobile backdrop with smooth fade */}
      <div
        className={`fixed inset-0 z-30 bg-black/65 backdrop-blur-sm transition-opacity duration-300 lg:hidden ${
          sidebarOpen ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'
        }`}
        onClick={() => setSidebarOpen(false)}
      />

      {/* Sidebar — permanently pinned to viewport height on desktop */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex h-[100dvh] w-64 shrink-0 flex-col border-r border-slate-800/75 bg-[#0a0f1c]/95 backdrop-blur-xl transition-transform duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0 shadow-2xl shadow-black/70' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 shrink-0 items-center justify-between border-b border-slate-800/70 px-5">
          <button
            onClick={() => navigate('/voice')}
            className="flex items-center gap-2.5 text-left group"
          >
            <div className="relative flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 via-indigo-600 to-violet-600 shadow-lg shadow-blue-900/50 transition-transform duration-300 group-hover:scale-105">
              <Sparkles className="h-5 w-5 text-white" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-white">OfficeOps AI</div>
              <div className="text-[10px] font-medium uppercase tracking-widest text-blue-400">
                Voice Enterprise OS
              </div>
            </div>
          </button>
          <button
            className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800 hover:text-white lg:hidden"
            onClick={() => setSidebarOpen(false)}
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.filter((item) => !item.roles || item.roles.includes(user?.role)).map(
            ({ to, label, icon: Icon, highlight, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all duration-200 ease-out ${
                  isActive
                    ? highlight
                      ? 'bg-gradient-to-r from-blue-600/30 via-indigo-600/25 to-violet-600/30 text-white border border-blue-400/45 shadow-lg shadow-blue-950/40'
                      : 'bg-slate-800/85 text-white border border-slate-700/80 shadow-sm'
                    : highlight
                    ? 'text-blue-200 bg-blue-500/[0.06] hover:bg-blue-500/15 border border-blue-500/25 mb-2.5'
                    : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-100 border border-transparent'
                }`
              }
            >
              <Icon
                className={`h-4 w-4 transition-transform duration-200 group-hover:scale-110 ${
                  highlight ? 'text-blue-400' : ''
                }`}
              />
              <span>{label}</span>
              {highlight && (
                <span className="ml-auto flex items-center gap-1 rounded-full bg-blue-500/20 px-2 py-0.5 text-[10px] font-semibold text-blue-300">
                  <span className="h-1.5 w-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  LIVE
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        {/* Runtime mode pills */}
        <div className="shrink-0 border-t border-slate-800/70 px-4 py-3 space-y-1.5 text-[11px]">
          <div className="flex items-center justify-between text-slate-400">
            <span>Supervisor</span>
            <span
              className={
                !statusLoaded
                  ? 'text-slate-500 font-medium'
                  : llmMode === 'gemini_live'
                  ? 'text-blue-400 font-medium'
                  : llmMode === 'sarvam_live'
                  ? 'text-emerald-400 font-medium'
                  : 'text-amber-400 font-medium'
              }
            >
              {!statusLoaded
                ? 'Connecting…'
                : llmMode === 'gemini_live'
                ? 'Gemini Live'
                : llmMode === 'sarvam_live'
                ? 'Sarvam LLM'
                : 'Dev Fallback'}
            </span>
          </div>
          <div className="flex items-center justify-between text-slate-400">
            <span>Voice Audio</span>
            <span
              className={
                !statusLoaded
                  ? 'text-slate-500 font-medium'
                  : isSarvamVoiceLive
                  ? 'text-emerald-400 font-medium'
                  : 'text-amber-400 font-medium'
              }
            >
              {!statusLoaded ? 'Connecting…' : isSarvamVoiceLive ? 'Sarvam Live' : 'Browser Fallback'}
            </span>
          </div>
          <div className="flex items-center justify-between text-slate-400">
            <span>Database</span>
            <span
              className={
                !statusLoaded
                  ? 'text-slate-500 font-medium'
                  : isSupabaseLive
                  ? 'text-emerald-400 font-medium'
                  : 'text-cyan-400 font-medium'
              }
            >
              {!statusLoaded ? 'Connecting…' : isSupabaseLive ? 'Supabase PG' : 'Local SQLite'}
            </span>
          </div>
        </div>

        {/* User footer (click profile card to manage account & switch accounts) */}
        <div className="shrink-0 border-t border-slate-800/70 p-3">
          <div className="flex items-center gap-2 rounded-xl bg-slate-900/75 px-2.5 py-2 border border-slate-800/60 transition hover:border-blue-500/40">
            <button
              type="button"
              onClick={() => {
                setSidebarOpen(false);
                navigate('/account');
              }}
              title="Open My Account"
              className="flex min-w-0 flex-1 items-center gap-2.5 text-left group"
            >
              <div
                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br ${getAvatarGradient()} text-xs font-bold text-white shadow-sm transition-transform group-hover:scale-105`}
              >
                {user?.avatar_initials || 'OP'}
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-xs font-semibold text-slate-100 group-hover:text-blue-400 transition">
                  {user?.full_name}
                </div>
                <div className="truncate text-[11px] capitalize text-slate-400">
                  {user?.role} · {user?.department_name || 'Ops'}
                </div>
              </div>
              <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-blue-400" />
            </button>
            <button
              onClick={() => {
                logout();
                navigate('/login');
              }}
              title="Sign out"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-rose-300"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content (offset by fixed sidebar width on desktop) */}
      <div className="relative z-10 flex min-w-0 flex-1 flex-col lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-slate-800/70 bg-[#06080e]/75 px-4 backdrop-blur-xl lg:px-8">
          <div className="flex items-center gap-3">
            <button
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-2 text-slate-300 transition hover:border-slate-700 hover:text-white lg:hidden"
              onClick={() => setSidebarOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden text-xs text-slate-400 sm:block">
              One Voice. Every Department.{' '}
              <span className="text-slate-200 font-medium">One Intelligent Workplace.</span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={toggleTheme}
              title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
              aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-2 text-slate-300 transition-all duration-200 hover:-translate-y-0.5 hover:border-blue-500/40 hover:text-amber-300 active:scale-95"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4 text-indigo-600" />}
            </button>
            <button
              onClick={() => navigate('/notifications')}
              className="relative rounded-xl border border-slate-800 bg-slate-900/70 p-2 text-slate-300 transition duration-200 hover:-translate-y-0.5 hover:border-slate-700 hover:text-white"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white shadow-sm animate-pulse">
                  {unreadCount}
                </span>
              )}
            </button>
            {!onVoicePage && (
              <button
                onClick={() => navigate('/voice')}
                className="btn-primary py-2 text-xs"
              >
                <Mic className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Talk to</span> Voice AI
              </button>
            )}
          </div>
        </header>

        {/* Keyed wrapper triggers buttery fade/slide entry on every route transition */}
        <main
          key={location.pathname}
          className={`animate-page-in flex-1 p-3.5 sm:p-6 lg:p-8 max-w-[1600px] w-full mx-auto ${
            onVoicePage ? 'pb-6' : 'pb-24 lg:pb-12'
          }`}
        >
          <Outlet />
        </main>
      </div>

      {/* Persistent Living Voice Agent Orb Dock (visible across ALL pages except /voice) */}
      {!onVoicePage && (
        <button
          onClick={() => navigate('/voice')}
          title="Open OfficeOps Voice Agent"
          aria-label="Open OfficeOps Voice Agent"
          className="group fixed bottom-5 right-5 z-30 flex items-center gap-2.5 rounded-full border border-blue-400/35 bg-gradient-to-r from-blue-600 via-indigo-600 to-violet-600 p-3.5 sm:pr-5 text-white shadow-[0_12px_40px_-6px_rgba(59,130,246,0.65)] transition-all duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] hover:scale-105 hover:-translate-y-0.5 hover:shadow-[0_18px_48px_-4px_rgba(124,58,237,0.75)] active:scale-95"
        >
          <span className="pointer-events-none absolute inset-0 rounded-full border border-cyan-300/40 animate-ripple-slow" />
          <span className="relative flex h-6 w-6 items-center justify-center">
            <Mic className="h-5 w-5" />
          </span>
          <span className="hidden sm:inline text-xs font-semibold tracking-wide">
            Ask Voice AI
          </span>
          <span className="hidden sm:flex h-3 items-end gap-[2px]">
            <span className="eq-bar w-[2px] h-full rounded-full bg-cyan-200" />
            <span className="eq-bar w-[2px] h-full rounded-full bg-white" />
            <span className="eq-bar w-[2px] h-full rounded-full bg-blue-200" />
          </span>
        </button>
      )}
    </div>
  );
}
