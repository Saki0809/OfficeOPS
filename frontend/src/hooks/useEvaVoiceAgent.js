/**
 * Reusable React hook managing the full lifecycle of the EVA-OfficeOps
 * Sarvam managed voice agent (@sarvam/voice-agents-sdk/browser).
 *
 * Key guarantees:
 * - Uses only documented methods/events verified from @sarvam/voice-agents-sdk v0.0.42.
 * - Never embeds or accepts a production API key in the browser.
 * - Prevents duplicate concurrent sessions.
 * - Creates a fresh ConversationAgent + BrowserAudioInterface per session
 *   (signed WebSocket URLs are single-use).
 * - Cleans up microphone tracks & WebSocket on end or unmount.
 * - Never mocks a successful connection when backend proxy auth is pending.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AgentState,
  BrowserAudioInterface,
  ConversationAgent,
} from '@sarvam/voice-agents-sdk/browser';
import {
  EVA_PROXY_BASE_URL,
  EVA_PUBLIC_CONFIG,
  buildEvaAgentVariables,
  isEvaAuthConfigured,
} from '../config/evaConfig';

function friendlyErrorMessage(err) {
  const name = err?.name || '';
  const msg = String(err?.message || err || '');

  if (name === 'NotAllowedError' || /permission denied|not allowed/i.test(msg)) {
    return 'Microphone permission was denied. Please allow microphone access in your browser settings and try again.';
  }
  if (name === 'NotFoundError' || /no audio|device not found/i.test(msg)) {
    return 'No microphone was detected on this device. Please connect a microphone or use the text chat fallback.';
  }
  if (/network|websocket|failed to fetch|timeout|connect/i.test(msg)) {
    return 'Unable to establish a secure voice connection to EVA. Check your network and backend Sarvam proxy configuration.';
  }
  return msg || 'Voice session encountered an unexpected error. Please try again.';
}

export function useEvaVoiceAgent({ user, employeeMeta } = {}) {
  const [agentState, setAgentState] = useState(AgentState.IDLE);
  const [isMuted, setIsMuted] = useState(false);
  const [interactionId, setInteractionId] = useState(null);
  const [durationSeconds, setDurationSeconds] = useState(0);
  const [transcripts, setTranscripts] = useState([]);
  const [error, setError] = useState('');
  const [outputLevel, setOutputLevel] = useState(0);

  const agentRef = useRef(null);
  const audioRef = useRef(null);
  const startingRef = useRef(false);
  const timerRef = useRef(null);
  const mountedRef = useRef(true);

  const clearTimer = useCallback(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const startTimer = useCallback(() => {
    clearTimer();
    setDurationSeconds(0);
    timerRef.current = setInterval(() => {
      setDurationSeconds((prev) => prev + 1);
    }, 1000);
  }, [clearTimer]);

  const stopConversation = useCallback(async () => {
    clearTimer();
    startingRef.current = false;

    const activeAgent = agentRef.current;
    agentRef.current = null;

    const activeAudio = audioRef.current;
    audioRef.current = null;

    if (activeAgent) {
      try {
        await activeAgent.stop();
      } catch {
        // Ignore teardown errors during cleanup
      }
    }
    if (activeAudio) {
      try {
        activeAudio.interrupt();
        await activeAudio.stop();
      } catch {
        // Ignore audio interface teardown errors
      }
    }

    if (mountedRef.current) {
      setIsMuted(false);
      setOutputLevel(0);
      setInteractionId(null);
      setAgentState(AgentState.IDLE);
    }
  }, [clearTimer]);

  // Cleanup when navigating away from the Voice Assistant page
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      clearTimer();
      const activeAgent = agentRef.current;
      const activeAudio = audioRef.current;
      agentRef.current = null;
      audioRef.current = null;
      if (activeAgent) {
        activeAgent.stop().catch(() => {});
      }
      if (activeAudio) {
        try {
          activeAudio.interrupt();
        } catch {
          // ignore
        }
        activeAudio.stop().catch(() => {});
      }
    };
  }, [clearTimer]);

  const startConversation = useCallback(async () => {
    // Prevent duplicate sessions
    if (startingRef.current || agentRef.current) {
      return false;
    }

    setError('');

    if (!isEvaAuthConfigured) {
      setError(
        'Secure Sarvam authentication is pending. Configure the backend proxy endpoint (VITE_EVA_PROXY_BASE_URL) to enable live EVA voice conversations. You can use the text chat fallback below in the meantime.'
      );
      setAgentState(AgentState.IDLE);
      return false;
    }

    if (!navigator.mediaDevices?.getUserMedia) {
      setError('This browser does not support microphone capture. Please use a modern browser or the text chat fallback.');
      setAgentState(AgentState.ERROR);
      return false;
    }

    startingRef.current = true;
    setAgentState(AgentState.CONNECTING);
    setTranscripts([]);
    setInteractionId(null);
    setDurationSeconds(0);

    // Pre-check microphone permission explicitly so errors are crisp and immediate
    let testStream = null;
    try {
      testStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      testStream.getTracks().forEach((t) => t.stop());
      testStream = null;
    } catch (micErr) {
      startingRef.current = false;
      setError(friendlyErrorMessage(micErr));
      setAgentState(AgentState.ERROR);
      return false;
    }

    const { user_identifier, agent_variables } = buildEvaAgentVariables(user, employeeMeta);

    const audioInterface = new BrowserAudioInterface(EVA_PUBLIC_CONFIG.input_sample_rate, {
      outputLevelCallback: (level) => {
        if (mountedRef.current) {
          setOutputLevel(Math.max(0, Math.min(1, level?.rms || 0)));
        }
      },
    });
    audioRef.current = audioInterface;

    const agent = new ConversationAgent({
      // Intentionally empty: server-side proxy injects the Sarvam API key securely.
      apiKey: '',
      baseUrl: EVA_PROXY_BASE_URL,
      config: {
        org_id: EVA_PUBLIC_CONFIG.org_id,
        workspace_id: EVA_PUBLIC_CONFIG.workspace_id,
        app_id: EVA_PUBLIC_CONFIG.app_id,
        user_identifier_type: EVA_PUBLIC_CONFIG.user_identifier_type,
        user_identifier,
        interaction_type: EVA_PUBLIC_CONFIG.interaction_type,
        input_sample_rate: EVA_PUBLIC_CONFIG.input_sample_rate,
        output_sample_rate: EVA_PUBLIC_CONFIG.output_sample_rate,
        agent_variables,
      },
      audioInterface,
      stateCallback: (newState) => {
        if (!mountedRef.current) return;
        setAgentState(newState);
        if (newState === AgentState.CONNECTED || newState === AgentState.LISTENING) {
          if (!timerRef.current) startTimer();
        }
        if (newState === AgentState.IDLE || newState === AgentState.ERROR) {
          clearTimer();
        }
      },
      transcriptCallback: async (msg) => {
        if (!mountedRef.current || !msg?.content) return;
        setTranscripts((prev) => [
          ...prev,
          {
            id: `${Date.now()}-${prev.length}`,
            role: msg.role === 'bot' ? 'assistant' : 'user',
            content: msg.content,
            timestamp: new Date().toISOString(),
          },
        ]);
      },
      startCallback: async () => {
        if (!mountedRef.current) return;
        startTimer();
      },
      endCallback: async () => {
        if (!mountedRef.current) return;
        clearTimer();
        agentRef.current = null;
        audioRef.current = null;
        startingRef.current = false;
        setIsMuted(false);
        setOutputLevel(0);
        setAgentState(AgentState.IDLE);
      },
    });

    agentRef.current = agent;

    try {
      await agent.start();
      const connected = await agent.waitForConnect(EVA_PUBLIC_CONFIG.connect_timeout_seconds);
      if (!connected) {
        throw new Error('Connection timed out waiting for EVA.');
      }
      if (mountedRef.current) {
        setInteractionId(agent.getInteractionId() || null);
        if (!timerRef.current) startTimer();
      }
      return true;
    } catch (err) {
      await stopConversation();
      if (mountedRef.current) {
        setError(friendlyErrorMessage(err));
        setAgentState(AgentState.ERROR);
      }
      return false;
    } finally {
      startingRef.current = false;
    }
  }, [user, employeeMeta, startTimer, clearTimer, stopConversation]);

  const toggleMute = useCallback(() => {
    const activeAgent = agentRef.current;
    if (!activeAgent || !activeAgent.isConnected()) return;
    if (activeAgent.isMuted()) {
      activeAgent.unmute();
      setIsMuted(false);
    } else {
      activeAgent.mute();
      setIsMuted(true);
    }
  }, []);

  const isSessionActive =
    agentState === AgentState.CONNECTING ||
    agentState === AgentState.CONNECTED ||
    agentState === AgentState.LISTENING ||
    agentState === AgentState.SPEAKING;

  return {
    agentState,
    isSessionActive,
    isAuthConfigured: isEvaAuthConfigured,
    isMuted,
    interactionId,
    durationSeconds,
    transcripts,
    outputLevel,
    error,
    clearError: () => setError(''),
    startConversation,
    stopConversation,
    toggleMute,
  };
}
