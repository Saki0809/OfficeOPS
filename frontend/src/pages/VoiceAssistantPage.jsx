import React, { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import {
  Send,
  Mic,
  MicOff,
  Phone,
  PhoneOff,
  Sparkles,
  CheckCircle2,
  AlertCircle,
  ShieldAlert,
  Wrench,
  Clock,
  RefreshCw,
  MessageSquare,
  ChevronDown,
  ChevronUp,
  Cpu,
  History,
  X,
  User,
  Building2,
  Globe,
} from 'lucide-react';
import { AgentState } from '@sarvam/voice-agents-sdk/browser';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useEvaVoiceAgent } from '../hooks/useEvaVoiceAgent';
import {
  EVA_EXAMPLE_REQUESTS,
  EVA_SUPPORTED_LANGUAGES,
  EVA_PUBLIC_CONFIG,
  buildEvaAgentVariables,
} from '../config/evaConfig';
import VoiceWaveform from '../components/VoiceWaveform';
import VoiceOrb from '../components/VoiceOrb';

const EVA_STATE_UI = {
  [AgentState.IDLE]: {
    text: 'Disconnected · Ready',
    orb: 'idle',
    color: 'text-blue-200 bg-blue-500/10 border-blue-400/30',
    dot: 'bg-blue-400',
  },
  [AgentState.CONNECTING]: {
    text: 'Connecting to EVA…',
    orb: 'processing',
    color: 'text-violet-200 bg-violet-500/15 border-violet-400/45',
    dot: 'bg-violet-400 animate-pulse',
  },
  [AgentState.CONNECTED]: {
    text: 'Connected',
    orb: 'idle',
    color: 'text-emerald-200 bg-emerald-500/15 border-emerald-400/45',
    dot: 'bg-emerald-400',
  },
  [AgentState.LISTENING]: {
    text: 'Listening…',
    orb: 'listening',
    color: 'text-rose-200 bg-rose-500/15 border-rose-400/45',
    dot: 'bg-rose-400 animate-ping',
  },
  [AgentState.SPEAKING]: {
    text: 'EVA is Speaking…',
    orb: 'speaking',
    color: 'text-cyan-200 bg-cyan-500/15 border-cyan-400/45',
    dot: 'bg-cyan-400 animate-pulse',
  },
  [AgentState.ERROR]: {
    text: 'Connection Error',
    orb: 'idle',
    color: 'text-rose-200 bg-rose-500/15 border-rose-400/45',
    dot: 'bg-rose-500',
  },
};

function formatDuration(totalSeconds) {
  const mins = Math.floor(totalSeconds / 60);
  const secs = totalSeconds % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

export default function VoiceAssistantPage() {
  const { user, systemStatus } = useAuth();
  const location = useLocation();
  const [employeeMeta, setEmployeeMeta] = useState(null);

  // Live voice conversation managed strictly by Sarvam's Web SDK (EVA-OfficeOps v1).
  // Live voice requests are NOT sent to /api/agent/chat.
  const eva = useEvaVoiceAgent({ user, employeeMeta });

  // Preserved Text Chat Fallback state (uses existing FastAPI /api/agent/chat endpoint)
  const [textMessages, setTextMessages] = useState([]);
  const [textInput, setTextInput] = useState('');
  const [textSending, setTextSending] = useState(false);
  const [textError, setTextError] = useState('');
  const [conversationId, setConversationId] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [lastToolCalls, setLastToolCalls] = useState([]);
  const [lastContext, setLastContext] = useState(null);
  const [activeIntent, setActiveIntent] = useState(null);
  const [lastProviderMode, setLastProviderMode] = useState(
    systemStatus?.llm_provider_mode || systemStatus?.provider_mode || 'dev_fallback'
  );
  const [expandedToolIdx, setExpandedToolIdx] = useState(0);
  const [mobileInspectorOpen, setMobileInspectorOpen] = useState(false);

  const evaTranscriptEndRef = useRef(null);
  const textScrollEndRef = useRef(null);
  const autoSentRef = useRef(false);

  useEffect(() => {
    api
      .get('/api/auth/me')
      .then(({ data }) => setEmployeeMeta(data.employee || null))
      .catch(() => {});
    loadConversations();
  }, [user?.email]);

  useEffect(() => {
    if (autoSentRef.current) return;
    const autoPrompt = location.state?.autoPrompt;
    if (autoPrompt) {
      autoSentRef.current = true;
      sendTextMessage(autoPrompt);
    }
  }, [location.state]);

  useEffect(() => {
    evaTranscriptEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [eva.transcripts]);

  useEffect(() => {
    textScrollEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [textMessages, textSending]);

  const loadConversations = async () => {
    try {
      const { data } = await api.get('/api/agent/conversations');
      setConversations(data.conversations || []);
    } catch {
      // ignore
    }
  };

  const openConversation = async (convId) => {
    try {
      const { data } = await api.get(`/api/agent/conversations/${convId}/messages`);
      setConversationId(convId);
      setTextMessages(
        (data.messages || []).map((m) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          intent: m.intent,
          language: m.language,
          tool_calls: m.tool_calls || [],
          pending_confirmation: m.metadata?.pending_confirmation || null,
          provider_mode: m.metadata?.provider_mode,
        }))
      );
      setMobileInspectorOpen(false);
    } catch {
      setTextError('Failed to load conversation history.');
    }
  };

  // Text Chat Fallback handler (completely independent from live EVA voice SDK)
  const sendTextMessage = async (text, opts = {}) => {
    const clean = (text || '').trim();
    if (!clean || textSending) return;
    setTextError('');
    setTextSending(true);

    if (!opts.hideUserBubble) {
      setTextMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: 'user', content: clean }]);
    }

    try {
      const { data } = await api.post('/api/agent/chat', {
        message: clean,
        conversation_id: conversationId,
        language: user?.preferred_language || 'auto',
        confirm_action: Boolean(opts.confirmAction),
        pending_action_id: opts.pendingActionId || null,
        include_tts: false,
      });

      setConversationId(data.conversation_id);
      setActiveIntent(data.intent);
      setLastToolCalls(data.tool_calls || []);
      setExpandedToolIdx(0);
      setLastContext(data.context_used || null);
      setLastProviderMode(data.provider_mode);

      setTextMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: data.reply,
          intent: data.intent,
          language: data.language,
          tool_calls: data.tool_calls || [],
          pending_confirmation: data.pending_confirmation || null,
          provider_mode: data.provider_mode,
        },
      ]);
      loadConversations();
    } catch (err) {
      setTextError(err.response?.data?.detail || 'Failed to reach text chat fallback backend.');
    } finally {
      setTextSending(false);
    }
  };

  const handleEndTextSession = async () => {
    if (conversationId) {
      await api.post(`/api/agent/conversations/${conversationId}/end`).catch(() => {});
    }
    setConversationId(null);
    setTextMessages([]);
    setLastToolCalls([]);
    setLastContext(null);
    setActiveIntent(null);
    loadConversations();
  };

  const stateUi = EVA_STATE_UI[eva.agentState] || EVA_STATE_UI[AgentState.IDLE];
  const { agent_variables: evaVars } = buildEvaAgentVariables(user, employeeMeta);

  const inspectorContent = (
    <div className="flex flex-col gap-5 h-full">
      {/* EVA Context Summary */}
      <div className="card p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <User className="h-4 w-4 text-blue-400" />
            EVA Session Context
          </h3>
          <span
            className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
              eva.isAuthConfigured
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                : 'border-amber-500/30 bg-amber-500/10 text-amber-300'
            }`}
          >
            {eva.isAuthConfigured ? 'Proxy Ready' : 'Auth Pending'}
          </span>
        </div>
        <div className="space-y-1.5 text-xs">
          <div className="flex justify-between gap-2">
            <span className="text-slate-400">Employee</span>
            <span className="text-slate-100 font-medium truncate">{evaVars.employee_name}</span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-slate-400">ID (hint only)</span>
            <span className="font-mono text-slate-200">{evaVars.employee_id}</span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-slate-400">Department</span>
            <span className="text-slate-100 font-medium">{evaVars.department}</span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-slate-400">Location</span>
            <span className="text-slate-100">{evaVars.office_location}</span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-slate-400">App ID</span>
            <span className="font-mono text-[10px] text-cyan-300 truncate">{EVA_PUBLIC_CONFIG.app_id}</span>
          </div>
          {eva.interactionId && (
            <div className="flex justify-between gap-2">
              <span className="text-slate-400">Call ID</span>
              <span className="font-mono text-[10px] text-emerald-300 truncate">{eva.interactionId}</span>
            </div>
          )}
        </div>
      </div>

      {/* Text Fallback Tool Trace */}
      <div className="card p-5">
        <div className="flex items-center justify-between mb-3.5">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Wrench className="h-4 w-4 text-violet-400" />
            Text Fallback Tool Trace
          </h3>
          <span className="inline-flex items-center gap-1 rounded-full bg-cyan-500/10 border border-cyan-500/25 px-2 py-0.5 text-[10px] font-medium text-cyan-300">
            Real DB
          </span>
        </div>

        {lastToolCalls.length === 0 ? (
          <p className="text-xs text-slate-400">
            Tool calls executed through the text chat fallback appear here. Live voice tool calls are handled directly by EVA&apos;s Sarvam API tool.
          </p>
        ) : (
          <div className="space-y-2.5 max-h-64 overflow-y-auto pr-1">
            {lastToolCalls.map((tc, idx) => {
              const isOpen = expandedToolIdx === idx;
              return (
                <div
                  key={idx}
                  className="animate-msg-in rounded-xl border border-slate-800 bg-[#090d16]/90 overflow-hidden"
                >
                  <button
                    onClick={() => setExpandedToolIdx(isOpen ? -1 : idx)}
                    className="w-full flex items-center justify-between px-3 py-2 text-left"
                  >
                    <span className="text-xs font-mono font-semibold text-cyan-300 truncate pr-2">
                      {tc.tool}()
                    </span>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <span
                        className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${
                          tc.result?.ok
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : 'bg-amber-500/15 text-amber-300'
                        }`}
                      >
                        {tc.result?.ok ? 'OK' : 'GATE'}
                      </span>
                      {isOpen ? (
                        <ChevronUp className="h-3.5 w-3.5 text-slate-500" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5 text-slate-500" />
                      )}
                    </div>
                  </button>
                  {isOpen && (
                    <pre className="border-t border-slate-800/80 px-3 py-2 max-h-36 overflow-auto text-[10px] font-mono text-slate-400 whitespace-pre-wrap">
                      {JSON.stringify(tc.result, null, 2)}
                    </pre>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {lastContext?.assigned_device && (
          <div className="mt-4 rounded-xl border border-blue-500/25 bg-blue-500/5 p-3">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-blue-300 mb-2">
              <Cpu className="h-3.5 w-3.5" />
              Live Device Context
            </div>
            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded-lg bg-[#080c15]/70 py-1.5">
                <div className="text-[10px] text-slate-400">CPU</div>
                <div className="text-xs font-bold text-white">{lastContext.assigned_device.cpu_percent}%</div>
              </div>
              <div className="rounded-lg bg-[#080c15]/70 py-1.5">
                <div className="text-[10px] text-slate-400">RAM</div>
                <div className={`text-xs font-bold ${lastContext.assigned_device.ram_percent >= 90 ? 'text-rose-400' : 'text-white'}`}>
                  {lastContext.assigned_device.ram_percent}%
                </div>
              </div>
              <div className="rounded-lg bg-[#080c15]/70 py-1.5">
                <div className="text-[10px] text-slate-400">Disk</div>
                <div className="text-xs font-bold text-white">{lastContext.assigned_device.disk_percent}%</div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Text Chat Session History */}
      <div className="card p-5 flex-1 flex flex-col min-h-[200px]">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Clock className="h-4 w-4 text-blue-400" />
            Text Chat History
          </h3>
          <button
            onClick={loadConversations}
            className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800 hover:text-white"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
        <div className="space-y-2 max-h-56 overflow-y-auto pr-1 flex-1">
          {conversations.length === 0 ? (
            <p className="text-xs text-slate-500">No text chat sessions yet.</p>
          ) : (
            conversations.map((c) => (
              <button
                key={c.id}
                onClick={() => openConversation(c.id)}
                className={`w-full rounded-xl border px-3 py-2 text-left transition ${
                  c.id === conversationId
                    ? 'border-blue-500/50 bg-blue-500/10'
                    : 'border-slate-800/80 bg-[#090d16] hover:border-slate-700'
                }`}
              >
                <div className="truncate text-xs font-medium text-slate-200">{c.title}</div>
                <div className="mt-0.5 flex items-center justify-between text-[10px] text-slate-500">
                  <span>{c.language}</span>
                  <span className="capitalize">{c.status}</span>
                </div>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-12 items-start">
      {/* Main Column */}
      <div className="xl:col-span-8 flex flex-col gap-5">
        {/* EVA Managed Voice Agent Stage */}
        <section className="voice-glass-stage relative overflow-hidden rounded-3xl border border-slate-800/90 p-5 sm:p-8 text-center">
          <div className="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2 h-64 w-[420px] rounded-full bg-blue-500/20 blur-[90px] animate-aurora" />

          {/* Top Status & Meta Bar */}
          <div className="relative z-10 flex flex-wrap items-center justify-between gap-2.5 mb-5">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-xs font-semibold backdrop-blur-md transition-all duration-300 ${stateUi.color}`}
              >
                <span className={`h-2 w-2 rounded-full ${stateUi.dot}`} />
                {stateUi.text}
                {eva.agentState === AgentState.SPEAKING && (
                  <span className="ml-0.5 flex h-2.5 items-end gap-[2px]">
                    <span className="eq-bar w-[2px] h-full rounded-full bg-cyan-300" />
                    <span className="eq-bar w-[2px] h-full rounded-full bg-blue-200" />
                    <span className="eq-bar w-[2px] h-full rounded-full bg-indigo-200" />
                  </span>
                )}
              </span>

              <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-700/80 bg-[#080c15]/80 px-3 py-1.5 text-xs font-mono text-slate-200 tabular-nums">
                <Clock className="h-3.5 w-3.5 text-cyan-400" />
                {formatDuration(eva.durationSeconds)}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <span className="hidden sm:inline-flex items-center gap-1.5 rounded-full border border-slate-700/80 bg-[#080c15]/80 px-3 py-1.5 text-[11px] text-slate-300">
                <Globe className="h-3.5 w-3.5 text-blue-400" />
                {EVA_SUPPORTED_LANGUAGES.join(' · ')}
              </span>
              <button
                onClick={() => setMobileInspectorOpen(true)}
                title="Open Context & History"
                className="xl:hidden rounded-xl border border-slate-700/80 bg-[#080c15]/80 p-2 text-slate-300 hover:text-white"
              >
                <History className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* EVA Header & Employee Identity */}
          <div className="relative z-10 space-y-2 mb-3">
            <h1 className="text-xl sm:text-3xl font-bold tracking-tight text-white">
              EVA — <span className="bg-gradient-to-r from-blue-400 via-cyan-300 to-violet-400 bg-clip-text text-transparent">Your Intelligent Workplace Assistant</span>
            </h1>
            <div className="flex flex-wrap items-center justify-center gap-3 text-xs text-slate-300">
              <span className="inline-flex items-center gap-1.5">
                <User className="h-3.5 w-3.5 text-blue-400" />
                {evaVars.employee_name}
              </span>
              <span className="text-slate-600">•</span>
              <span className="inline-flex items-center gap-1.5">
                <Building2 className="h-3.5 w-3.5 text-violet-400" />
                {evaVars.department}
              </span>
              <span className="sm:hidden inline-flex items-center gap-1.5 text-slate-400">
                • {EVA_SUPPORTED_LANGUAGES.join(', ')}
              </span>
            </div>
          </div>

          {/* Auth-Pending Notice (Honest — never pretends connected!) */}
          {!eva.isAuthConfigured && (
            <div className="relative z-10 mx-auto mb-4 max-w-xl rounded-2xl border border-amber-500/35 bg-amber-500/10 px-4 py-3 text-left flex items-start gap-3">
              <ShieldAlert className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
              <div className="text-xs leading-relaxed text-amber-100/90">
                <div className="font-semibold text-amber-200 mb-0.5">
                  Secure Server Authentication Pending
                </div>
                Sarvam&apos;s <code className="font-mono text-[11px]">@sarvam/voice-agents-sdk</code> is integrated cleanly with no API key exposed in the browser. Once the backend Sarvam proxy URL is configured in <code className="font-mono text-[11px]">VITE_EVA_PROXY_BASE_URL</code>, live two-way voice calls with <strong>EVA-OfficeOps v1</strong> will activate automatically. Use the <strong>Text Chat Fallback</strong> below in the meantime.
              </div>
            </div>
          )}

          {/* Central Animated Voice Orb */}
          <div className="relative z-10 my-2">
            <VoiceOrb
              state={stateUi.orb}
              size="lg"
              onClick={eva.isSessionActive ? eva.stopConversation : eva.startConversation}
              title={eva.isSessionActive ? 'End Conversation with EVA' : 'Start Conversation with EVA'}
            />
          </div>

          {/* Audio Waveform */}
          <div className="relative z-10 mt-1 px-2">
            <VoiceWaveform state={stateUi.orb} />
          </div>

          {/* Primary Call Controls */}
          <div className="relative z-10 mt-4 flex flex-wrap items-center justify-center gap-3">
            {!eva.isSessionActive ? (
              <button
                type="button"
                onClick={eva.startConversation}
                className="btn-primary px-6 py-3 text-sm"
              >
                <Phone className="h-4 w-4" />
                Start Conversation
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={eva.toggleMute}
                  disabled={eva.agentState === AgentState.CONNECTING}
                  className="btn-secondary px-5 py-3 text-sm"
                >
                  {eva.isMuted ? (
                    <>
                      <MicOff className="h-4 w-4 text-rose-400" />
                      Unmute Mic
                    </>
                  ) : (
                    <>
                      <Mic className="h-4 w-4 text-emerald-400" />
                      Mute Mic
                    </>
                  )}
                </button>
                <button
                  type="button"
                  onClick={eva.stopConversation}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-rose-600 px-6 py-3 text-sm font-medium text-white shadow-lg shadow-rose-950/50 transition hover:bg-rose-500 active:scale-95"
                >
                  <PhoneOff className="h-4 w-4" />
                  End Conversation
                </button>
              </>
            )}
          </div>

          {/* EVA Error Alert */}
          {eva.error && (
            <div className="animate-msg-in relative z-10 mx-auto mt-4 max-w-xl flex items-start justify-between gap-2 rounded-xl border border-rose-500/35 bg-rose-500/10 px-4 py-2.5 text-left text-xs text-rose-200">
              <span className="flex items-start gap-2">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{eva.error}</span>
              </span>
              <button onClick={eva.clearError} className="underline text-[11px] shrink-0">
                Dismiss
              </button>
            </div>
          )}

          {/* Live EVA Voice Transcript (shown once transcripts arrive) */}
          {eva.transcripts.length > 0 && (
            <div className="relative z-10 mt-5 max-h-48 overflow-y-auto rounded-2xl border border-slate-800/80 bg-[#080c15]/80 p-4 text-left space-y-2.5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                Live EVA Call Transcript
              </div>
              {eva.transcripts.map((item) => (
                <div key={item.id} className="text-xs leading-relaxed">
                  <span className={`font-semibold ${item.role === 'assistant' ? 'text-blue-400' : 'text-emerald-400'}`}>
                    {item.role === 'assistant' ? 'EVA: ' : `${evaVars.employee_name}: `}
                  </span>
                  <span className="text-slate-200">{item.content}</span>
                </div>
              ))}
              <div ref={evaTranscriptEndRef} />
            </div>
          )}

          {/* Example Workplace Requests */}
          <div className="relative z-10 mt-6">
            <div className="mb-2.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Example Workplace Requests
            </div>
            <div className="flex flex-wrap justify-center gap-2">
              {EVA_EXAMPLE_REQUESTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => sendTextMessage(prompt)}
                  className="rounded-full border border-slate-700/80 bg-[#080c15]/80 px-3.5 py-1.5 text-xs text-slate-200 transition-all duration-200 hover:-translate-y-0.5 hover:border-blue-400/50 hover:bg-blue-500/15 hover:text-white active:scale-95"
                >
                  &ldquo;{prompt}&rdquo;
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Preserved Text Chat Fallback (independent of live EVA voice SDK) */}
        <section className="card flex flex-col min-h-[300px] max-h-[480px] overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 px-5 py-3.5 bg-[#0a0f1c]/60">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <MessageSquare className="h-4 w-4 text-blue-400" />
              Text Chat Fallback
              <span
                className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                  lastProviderMode === 'gemini_live'
                    ? 'border-blue-500/35 bg-blue-500/15 text-blue-300'
                    : lastProviderMode === 'sarvam_live'
                    ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                    : 'border-amber-500/30 bg-amber-500/10 text-amber-300'
                }`}
              >
                {lastProviderMode === 'gemini_live'
                  ? 'Gemini Supervisor'
                  : lastProviderMode === 'sarvam_live'
                  ? 'Sarvam LLM'
                  : 'Dev Fallback'}
              </span>
            </div>
            <div className="flex items-center gap-2">
              {activeIntent && (
                <span className="rounded-full bg-violet-500/15 border border-violet-500/35 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-violet-200">
                  {activeIntent}
                </span>
              )}
              {textMessages.length > 0 && (
                <button onClick={handleEndTextSession} className="btn-secondary py-1 px-2.5 text-[11px]">
                  Clear
                </button>
              )}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4">
            {textMessages.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-8 text-center text-slate-400">
                <Sparkles className="h-6 w-6 text-blue-400/70 mb-2" />
                <p className="text-xs max-w-md">
                  Type a message or click any example request above to use the text chat fallback backed by your FastAPI server &amp; Gemini Supervisor.
                </p>
              </div>
            ) : (
              textMessages.map((m) => (
                <div
                  key={m.id}
                  className={`animate-msg-in flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}
                >
                  <div
                    className={`max-w-[90%] sm:max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-md ${
                      m.role === 'user'
                        ? 'bg-gradient-to-br from-blue-600 via-indigo-600 to-violet-600 text-white rounded-br-sm'
                        : 'bg-[#121a2d] border border-slate-700/70 text-slate-100 rounded-bl-sm'
                    }`}
                  >
                    <div>{m.content}</div>
                    {m.tool_calls?.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {m.tool_calls.map((tc, i) => (
                          <span
                            key={i}
                            className="inline-flex items-center gap-1 rounded-md bg-slate-950/75 border border-cyan-500/25 px-2 py-0.5 text-[10px] font-mono text-cyan-300"
                          >
                            <Wrench className="h-2.5 w-2.5" />
                            {tc.tool}
                          </span>
                        ))}
                      </div>
                    )}
                    {m.pending_confirmation && (
                      <div className="mt-3 rounded-xl border border-amber-400/35 bg-amber-500/10 p-3">
                        <div className="text-xs font-semibold text-amber-200 mb-1">
                          Confirmation Required
                        </div>
                        <div className="text-[11px] text-amber-100/85 mb-2">
                          {m.pending_confirmation.summary}
                        </div>
                        <button
                          onClick={() =>
                            sendTextMessage(`Yes, confirm: ${m.pending_confirmation.label}`, {
                              confirmAction: true,
                              pendingActionId: m.pending_confirmation.id,
                            })
                          }
                          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          {m.pending_confirmation.label}
                        </button>
                      </div>
                    )}
                  </div>
                  <div className="mt-1 px-1 text-[10px] text-slate-500">
                    {m.role === 'user' ? user?.full_name : 'OfficeOps AI (Text)'}
                  </div>
                </div>
              ))
            )}
            {textSending && (
              <div className="text-xs text-slate-400 animate-pulse">Processing request…</div>
            )}
            <div ref={textScrollEndRef} />
          </div>

          {textError && (
            <div className="mx-4 mb-2 rounded-xl border border-rose-500/35 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-200">
              {textError}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!textInput.trim()) return;
              const txt = textInput;
              setTextInput('');
              sendTextMessage(txt);
            }}
            className="flex items-center gap-2 border-t border-slate-800/80 p-3 bg-[#0a0f1c]/70"
          >
            <input
              type="text"
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              placeholder="Text chat fallback — type in English, Telugu, or Hindi…"
              className="input-dark flex-1"
            />
            <button
              type="submit"
              disabled={!textInput.trim() || textSending}
              className="btn-primary py-2.5 px-4 shrink-0"
              aria-label="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </section>
      </div>

      {/* Desktop Right Inspector */}
      <div className="hidden xl:block xl:col-span-4 xl:sticky xl:top-24">
        {inspectorContent}
      </div>

      {/* Mobile / Tablet Slide-Over Inspector */}
      <div
        className={`fixed inset-0 z-50 xl:hidden transition-opacity duration-300 ${
          mobileInspectorOpen ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'
        }`}
      >
        <div
          className="absolute inset-0 bg-black/70 backdrop-blur-sm"
          onClick={() => setMobileInspectorOpen(false)}
        />
        <div
          className={`absolute inset-y-0 right-0 w-full max-w-sm bg-[#0a0f1c] border-l border-slate-800 p-5 overflow-y-auto transition-transform duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] ${
            mobileInspectorOpen ? 'translate-x-0' : 'translate-x-full'
          }`}
        >
          <div className="flex items-center justify-between mb-4">
            <span className="text-sm font-bold text-white">EVA Context &amp; History</span>
            <button
              onClick={() => setMobileInspectorOpen(false)}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
          {inspectorContent}
        </div>
      </div>
    </div>
  );
}
