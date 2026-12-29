import React, { useEffect, useRef, useState } from 'react';
import {
  BrainCircuit,
  Send,
  Sparkles,
  CheckCircle2,
  AlertTriangle,
  BookMarked,
  Ticket,
  Users,
  BookmarkPlus,
  RotateCcw,
  Laptop,
  ShieldAlert,
} from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import StatusBadge from '../components/StatusBadge';

const STARTER_PROMPTS = [
  'My Docker builds are making my laptop really slow',
  'The office VPN keeps disconnecting on Floor 4',
  'How do I replace a slow laptop according to policy?',
];

export default function HandoverPage() {
  const { user } = useAuth();
  const isStaff = user?.role === 'admin' || user?.role === 'hr';

  const [tab, setTab] = useState('mentor');
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [quickReplies, setQuickReplies] = useState(STARTER_PROMPTS);
  const [matchedTickets, setMatchedTickets] = useState([]);
  const [matchedKb, setMatchedKb] = useState([]);
  const [providerMode, setProviderMode] = useState('');
  const [resolvedInfo, setResolvedInfo] = useState(null);
  const [savedBanner, setSavedBanner] = useState('');

  // Skill-Gap & Offboarding Risk state (Admin & HR)
  const [insights, setInsights] = useState(null);
  const [selectedEmpId, setSelectedEmpId] = useState('');
  const [empImpact, setEmpImpact] = useState(null);

  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, sending]);

  useEffect(() => {
    if (!isStaff) return;
    api
      .get('/api/handover/insights')
      .then(({ data }) => {
        setInsights(data);
        if (data.employees?.length) {
          const ravi = data.employees.find((e) => e.full_name.includes('Ravi')) || data.employees[0];
          setSelectedEmpId(ravi.id);
        }
      })
      .catch(() => {});
  }, [isStaff]);

  useEffect(() => {
    if (!isStaff || !selectedEmpId) return;
    api
      .get(`/api/handover/employee/${selectedEmpId}`)
      .then(({ data }) => setEmpImpact(data))
      .catch(() => setEmpImpact(null));
  }, [isStaff, selectedEmpId]);

  const sendMessage = async (text) => {
    const clean = (text || '').trim();
    if (!clean || sending) return;
    setSavedBanner('');
    const historyPayload = messages.map((m) => ({ role: m.role, content: m.content }));
    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: 'user', content: clean }]);
    setInput('');
    setSending(true);

    try {
      const { data } = await api.post('/api/handover/guide', {
        message: clean,
        history: historyPayload,
        language: user?.preferred_language || 'en-IN',
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: data.reply,
          resolved: data.resolved,
        },
      ]);
      setQuickReplies(data.quick_replies || []);
      setMatchedTickets(data.matched_tickets || []);
      setMatchedKb(data.matched_knowledge || []);
      setProviderMode(data.provider_mode || '');
      if (data.resolved) {
        setResolvedInfo({
          title: data.suggested_fix_title || clean.slice(0, 80),
          content: data.matched_tickets?.[0]?.resolution_notes || data.reply,
        });
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: 'assistant',
          content: err.response?.data?.detail || 'Could not reach the guided troubleshooter right now.',
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const handleSaveFix = async () => {
    if (!resolvedInfo) return;
    try {
      await api.post('/api/handover/save-knowledge', {
        title: `Fix: ${resolvedInfo.title}`,
        content: `${resolvedInfo.content} (Confirmed & captured via Guided Troubleshooter by ${user?.full_name}.)`,
        category: 'troubleshooting',
        tags: ['handover', 'institutional-memory'],
      });
      setSavedBanner('Saved to Company Knowledge Base! Future teammates will get guided with this fix automatically.');
      setResolvedInfo(null);
    } catch {
      setSavedBanner('Could not save right now.');
    }
  };

  const resetChat = () => {
    setMessages([]);
    setMatchedTickets([]);
    setMatchedKb([]);
    setQuickReplies(STARTER_PROMPTS);
    setResolvedInfo(null);
    setSavedBanner('');
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
            <BrainCircuit className="h-6 w-6 text-violet-400" />
            Institutional Memory &amp; Handover
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Learn from how previous teammates solved the exact same issue — and catch skill gaps before someone leaves.
          </p>
        </div>

        <div className="flex items-center gap-2 rounded-xl border border-slate-800 bg-[#090d16] p-1">
          <button
            type="button"
            onClick={() => setTab('mentor')}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
              tab === 'mentor'
                ? 'bg-gradient-to-r from-blue-600 to-violet-600 text-white shadow'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Guided Troubleshooter
          </button>
          {isStaff && (
            <button
              type="button"
              onClick={() => setTab('skillgap')}
              className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                tab === 'skillgap'
                  ? 'bg-gradient-to-r from-blue-600 to-violet-600 text-white shadow'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              Skill-Gap &amp; Handover Risk
            </button>
          )}
        </div>
      </div>

      {/* TAB 1: Interactive Guided Troubleshooter */}
      {tab === 'mentor' && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-12 items-start">
          {/* Chat Panel */}
          <section className="card xl:col-span-8 flex flex-col min-h-[480px] max-h-[680px] overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3.5 bg-[#0a0f1c]/70">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-violet-400" />
                <span className="text-sm font-semibold text-white">Guided Mentor (Clarifying Q&amp;A)</span>
                {providerMode && (
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                      providerMode === 'gemini_live'
                        ? 'border-blue-500/35 bg-blue-500/15 text-blue-300'
                        : 'border-amber-500/30 bg-amber-500/10 text-amber-300'
                    }`}
                  >
                    {providerMode === 'gemini_live' ? 'Gemini Live' : 'Local Fallback'}
                  </span>
                )}
              </div>
              <button onClick={resetChat} className="btn-secondary py-1.5 px-2.5 text-xs">
                <RotateCcw className="h-3.5 w-3.5" /> New Issue
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4">
              {messages.length === 0 ? (
                <div className="py-10 text-center space-y-3">
                  <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-500/15 border border-violet-500/25">
                    <BrainCircuit className="h-6 w-6 text-violet-400" />
                  </div>
                  <h2 className="text-base font-semibold text-white">Stuck where someone else was stuck before?</h2>
                  <p className="text-xs text-slate-400 max-w-md mx-auto">
                    Describe your issue. I&apos;ll ask clarifying questions and walk you through the exact steps previous employees used to solve it — grounded in real resolved tickets &amp; runbooks.
                  </p>
                </div>
              ) : (
                messages.map((m) => (
                  <div
                    key={m.id}
                    className={`animate-msg-in flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}
                  >
                    <div
                      className={`max-w-[88%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                        m.role === 'user'
                          ? 'bg-gradient-to-br from-blue-600 to-violet-600 text-white rounded-br-sm'
                          : 'bg-[#121a2d] border border-slate-700/70 text-slate-100 rounded-bl-sm'
                      }`}
                    >
                      {m.content}
                      {m.resolved && (
                        <div className="mt-2 inline-flex items-center gap-1 rounded-full bg-emerald-500/15 border border-emerald-500/35 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Clarified &amp; Resolved
                        </div>
                      )}
                    </div>
                  </div>
                ))
              )}
              {sending && (
                <div className="text-xs text-slate-400 animate-pulse">
                  Checking past resolved tickets &amp; runbooks…
                </div>
              )}
              <div ref={endRef} />
            </div>

            {savedBanner && (
              <div className="mx-4 mb-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2 text-xs text-emerald-300 flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                {savedBanner}
              </div>
            )}

            {resolvedInfo && (
              <div className="mx-4 mb-2 rounded-xl border border-violet-500/30 bg-violet-500/10 px-4 py-3 flex flex-wrap items-center justify-between gap-3">
                <div className="text-xs text-violet-200">
                  Capture this fix so future new hires solve it even faster.
                </div>
                <button onClick={handleSaveFix} className="btn-primary py-1.5 px-3 text-xs">
                  <BookmarkPlus className="h-3.5 w-3.5" /> Save to Knowledge Base
                </button>
              </div>
            )}

            {/* Quick reply chips */}
            {quickReplies.length > 0 && (
              <div className="flex flex-wrap gap-2 px-4 pb-3">
                {quickReplies.map((qr) => (
                  <button
                    key={qr}
                    type="button"
                    disabled={sending}
                    onClick={() => sendMessage(qr)}
                    className="rounded-full border border-slate-700/80 bg-[#090d16] px-3 py-1.5 text-xs text-slate-200 transition hover:border-blue-500/50 hover:bg-blue-500/10"
                  >
                    {qr}
                  </button>
                ))}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage(input);
              }}
              className="flex gap-2 border-t border-slate-800 p-3 bg-[#0a0f1c]/70"
            >
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Describe what you're stuck on or answer the mentor's question…"
                className="input-dark flex-1"
              />
              <button type="submit" disabled={!input.trim() || sending} className="btn-primary px-4">
                <Send className="h-4 w-4" />
              </button>
            </form>
          </section>

          {/* Right Evidence Panel: Matched Past Fixes & Runbooks */}
          <aside className="xl:col-span-4 space-y-5">
            <div className="card p-5 space-y-3">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Ticket className="h-4 w-4 text-amber-400" />
                Matched Past Fixes
              </h3>
              {matchedTickets.length === 0 ? (
                <p className="text-xs text-slate-400">
                  Real resolved tickets from previous teammates will appear here as we diagnose your issue.
                </p>
              ) : (
                <div className="space-y-3">
                  {matchedTickets.map((t) => (
                    <div key={t.ticket_number} className="rounded-xl border border-slate-800 bg-[#090d16] p-3.5 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs font-semibold text-blue-400">{t.ticket_number}</span>
                        <span className="text-[10px] text-slate-400">by {t.resolved_by}</span>
                      </div>
                      <div className="text-xs font-semibold text-slate-100">{t.title}</div>
                      <p className="text-[11px] text-slate-400 leading-relaxed">{t.resolution_notes}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="card p-5 space-y-3">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <BookMarked className="h-4 w-4 text-cyan-400" />
                Matched Runbooks
              </h3>
              {matchedKb.length === 0 ? (
                <p className="text-xs text-slate-400">
                  Related company knowledge entries appear here automatically.
                </p>
              ) : (
                <div className="space-y-3">
                  {matchedKb.map((k) => (
                    <div key={k.id} className="rounded-xl border border-slate-800 bg-[#090d16] p-3.5 space-y-1">
                      <div className="text-xs font-semibold text-slate-100">{k.title}</div>
                      <p className="text-[11px] text-slate-400 leading-relaxed line-clamp-4">{k.content}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </aside>
        </div>
      )}

      {/* TAB 2: Skill-Gap & Offboarding Risk (Admin & HR Only) */}
      {tab === 'skillgap' && isStaff && insights && (
        <div className="space-y-6">
          {/* Summary Stats */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="card p-5">
              <div className="text-xs text-slate-400">Bus-Factor-1 Skills</div>
              <div className="text-3xl font-bold text-rose-400 mt-1 tabular-nums">
                {insights.single_points_of_failure.length}
              </div>
            </div>
            <div className="card p-5">
              <div className="text-xs text-slate-400">Resolved Tickets</div>
              <div className="text-3xl font-bold text-white mt-1 tabular-nums">
                {insights.memory_stats.resolved_tickets}
              </div>
            </div>
            <div className="card p-5">
              <div className="text-xs text-slate-400">Knowledge Articles</div>
              <div className="text-3xl font-bold text-cyan-400 mt-1 tabular-nums">
                {insights.memory_stats.knowledge_articles}
              </div>
            </div>
            <div className="card p-5">
              <div className="text-xs text-slate-400">Fix Capture Rate</div>
              <div className="text-3xl font-bold text-emerald-400 mt-1 tabular-nums">
                {insights.memory_stats.capture_rate_percent}%
              </div>
            </div>
          </div>

          {/* Skill Coverage Matrix */}
          <div className="card p-6 space-y-4">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-rose-400" />
              Team Skill Coverage &amp; Single-Point-of-Failure Alerts
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {insights.skills.map((s) => (
                <div
                  key={s.skill}
                  className={`rounded-xl border p-4 space-y-2 ${
                    s.risk_level === 'critical'
                      ? 'border-rose-500/35 bg-rose-500/10'
                      : 'border-slate-800 bg-[#090d16]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-white">{s.label}</span>
                    <StatusBadge value={s.risk_level} />
                  </div>
                  <div className="text-[11px] text-slate-300">
                    {s.owner_count === 1 ? 'Only covered by: ' : `Covered by (${s.owner_count}): `}
                    <strong>{s.owners.map((o) => o.name).join(', ')}</strong>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Employee Departure Impact Inspector */}
          <div className="card p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <Users className="h-4 w-4 text-blue-400" />
                Departure / Role-Change Impact Analyzer
              </h2>
              <select
                value={selectedEmpId}
                onChange={(e) => setSelectedEmpId(e.target.value)}
                className="input-dark w-full sm:w-72"
              >
                {insights.employees.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.full_name} — {e.designation}
                  </option>
                ))}
              </select>
            </div>

            {empImpact && (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 pt-2">
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <span className="text-base font-bold text-white">{empImpact.employee.full_name}</span>
                    <StatusBadge value={empImpact.risk_level} />
                  </div>
                  <div className="grid grid-cols-3 gap-3 text-center">
                    <div className="rounded-xl border border-slate-800 bg-[#090d16] p-3">
                      <div className="text-xl font-bold text-rose-400">{empImpact.unique_skills_at_risk.length}</div>
                      <div className="text-[10px] text-slate-400">Skills at Risk</div>
                    </div>
                    <div className="rounded-xl border border-slate-800 bg-[#090d16] p-3">
                      <div className="text-xl font-bold text-amber-400">{empImpact.active_tickets.length}</div>
                      <div className="text-[10px] text-slate-400">Active Tickets</div>
                    </div>
                    <div className="rounded-xl border border-slate-800 bg-[#090d16] p-3">
                      <div className="text-xl font-bold text-cyan-400 flex items-center justify-center gap-1">
                        <Laptop className="h-4 w-4" />{empImpact.assigned_assets.length}
                      </div>
                      <div className="text-[10px] text-slate-400">Assets</div>
                    </div>
                  </div>
                  {empImpact.unique_skills_at_risk.length > 0 && (
                    <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200 flex items-start gap-2">
                      <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                      <span>
                        If {empImpact.employee.full_name} leaves, nobody else covers:{' '}
                        <strong>{empImpact.unique_skills_at_risk.map((s) => s.label).join(', ')}</strong>.
                      </span>
                    </div>
                  )}
                </div>

                <div className="space-y-2">
                  <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Recommended Handover Checklist
                  </div>
                  {empImpact.handover_checklist.map((step, i) => (
                    <div key={i} className="flex items-start gap-2.5 rounded-xl border border-slate-800 bg-[#090d16] px-3.5 py-2.5 text-xs text-slate-200">
                      <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-blue-500/20 text-[10px] font-bold text-blue-300">
                        {i + 1}
                      </span>
                      <span>{step}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
