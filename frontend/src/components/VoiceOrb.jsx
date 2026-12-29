import React from 'react';
import { Mic, MicOff, Sparkles, Volume2, Loader2 } from 'lucide-react';

const SIZE_MAP = {
  sm: { wrap: 'h-16 w-16', orb: 'h-12 w-12', icon: 'h-5 w-5' },
  md: { wrap: 'h-28 w-28', orb: 'h-22 w-22', icon: 'h-8 w-8' },
  lg: { wrap: 'h-44 w-44 sm:h-48 sm:w-48', orb: 'h-32 w-32 sm:h-36 sm:w-36', icon: 'h-11 w-11 sm:h-12 sm:w-12' },
};

export default function VoiceOrb({ state = 'idle', size = 'lg', onClick, title }) {
  const s = SIZE_MAP[size] || SIZE_MAP.lg;

  const haloClass =
    state === 'listening'
      ? 'orb-halo-listening animate-orb-spin-fast opacity-90'
      : state === 'speaking'
      ? 'orb-halo-speaking animate-orb-spin-fast opacity-85'
      : state === 'executing'
      ? 'orb-halo-executing animate-orb-spin-fast opacity-90'
      : state === 'processing'
      ? 'orb-halo animate-orb-spin-fast opacity-80'
      : 'orb-halo animate-orb-spin opacity-60 group-hover:opacity-90';

  const coreGradient =
    state === 'listening'
      ? 'from-rose-500 via-fuchsia-600 to-indigo-600 shadow-[0_0_55px_rgba(244,63,94,0.45)] ring-rose-300/40'
      : state === 'speaking'
      ? 'from-cyan-400 via-blue-500 to-indigo-600 shadow-[0_0_55px_rgba(34,211,238,0.45)] ring-cyan-200/40'
      : state === 'executing'
      ? 'from-amber-400 via-violet-600 to-fuchsia-600 shadow-[0_0_55px_rgba(245,158,11,0.4)] ring-amber-200/40'
      : state === 'processing'
      ? 'from-indigo-500 via-violet-600 to-cyan-500 shadow-[0_0_48px_rgba(124,58,237,0.45)] ring-violet-200/35'
      : 'from-blue-500 via-indigo-600 to-violet-600 shadow-[0_0_45px_rgba(59,130,246,0.4)] ring-blue-300/25';

  const animClass =
    state === 'speaking'
      ? 'animate-orb-speak'
      : state === 'listening'
      ? 'scale-105'
      : 'animate-orb-breathe';

  const renderIcon = () => {
    if (state === 'listening') return <MicOff className={`${s.icon} drop-shadow-md`} />;
    if (state === 'speaking') return <Volume2 className={`${s.icon} drop-shadow-md`} />;
    if (state === 'processing') return <Loader2 className={`${s.icon} animate-spin drop-shadow-md`} />;
    if (state === 'executing') return <Sparkles className={`${s.icon} animate-pulse drop-shadow-md`} />;
    return <Mic className={`${s.icon} drop-shadow-md`} />;
  };

  return (
    <div className={`group relative mx-auto flex ${s.wrap} items-center justify-center select-none`}>
      {/* Ambient concentric acoustic rings */}
      {state === 'idle' && (
        <span className="pointer-events-none absolute inset-2 rounded-full border border-blue-400/20 animate-ripple-slow" />
      )}
      {state === 'listening' && (
        <>
          <span className="pointer-events-none absolute inset-0 rounded-full border-2 border-rose-400/60 animate-ripple" />
          <span className="pointer-events-none absolute inset-0 rounded-full border border-violet-400/50 animate-ripple-delayed" />
        </>
      )}
      {state === 'speaking' && (
        <>
          <span className="pointer-events-none absolute inset-1 rounded-full border-2 border-cyan-400/60 animate-ripple" />
          <span className="pointer-events-none absolute inset-2 rounded-full border border-blue-400/45 animate-ripple-delayed" />
        </>
      )}
      {(state === 'processing' || state === 'executing') && (
        <span className="pointer-events-none absolute inset-2 rounded-full border border-violet-400/50 animate-ping" />
      )}

      {/* Rotating conic gradient glow halo */}
      <div
        className={`pointer-events-none absolute inset-3 rounded-full transition-opacity duration-500 ${haloClass}`}
      />

      {/* Core glassmorphic interactive orb */}
      <button
        type="button"
        onClick={onClick}
        title={title || 'Talk to OfficeOps AI'}
        aria-label={title || 'Talk to OfficeOps AI'}
        className={`relative z-10 flex ${s.orb} items-center justify-center overflow-hidden rounded-full bg-gradient-to-br text-white ring-2 transition-all duration-300 ease-out hover:scale-105 active:scale-95 focus:outline-none focus-visible:ring-4 focus-visible:ring-blue-400/60 ${coreGradient} ${animClass}`}
      >
        {/* Specular glass reflection */}
        <span className="pointer-events-none absolute inset-x-3 top-2 h-1/3 rounded-full bg-gradient-to-b from-white/35 to-transparent blur-[2px]" />
        <span className="relative z-10">{renderIcon()}</span>
      </button>
    </div>
  );
}
