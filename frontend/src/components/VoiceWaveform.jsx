import React, { useEffect, useRef } from 'react';

export default function VoiceWaveform({ stream, state = 'idle', className = '' }) {
  const canvasRef = useRef(null);
  const rafRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const logicalWidth = 380;
    const logicalHeight = 64;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);

    canvas.width = logicalWidth * dpr;
    canvas.height = logicalHeight * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    let audioCtx;
    let analyser;
    let source;
    let dataArray;

    if (stream && state === 'listening') {
      try {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        audioCtx = new AudioCtx();
        analyser = audioCtx.createAnalyser();
        analyser.fftSize = 128;
        analyser.smoothingTimeConstant = 0.82;
        source = audioCtx.createMediaStreamSource(stream);
        source.connect(analyser);
        dataArray = new Uint8Array(analyser.frequencyBinCount);
      } catch {
        // Fallback to synthesized smooth wave
      }
    }

    const bars = 36;
    const barWidth = 4;
    const gap = (logicalWidth - bars * barWidth) / (bars - 1);
    const heights = new Float32Array(bars).fill(6);
    let phase = 0;

    const draw = () => {
      ctx.clearRect(0, 0, logicalWidth, logicalHeight);
      if (analyser && dataArray) analyser.getByteFrequencyData(dataArray);

      const center = (bars - 1) / 2;

      for (let i = 0; i < bars; i++) {
        // Bell-curve envelope so edges taper organically
        const dist = Math.abs(i - center) / center;
        const envelope = Math.max(0.22, 1 - dist * dist * 0.78);

        let targetRatio;
        if (analyser && dataArray && state === 'listening') {
          const bin = Math.floor((i / bars) * (dataArray.length * 0.65));
          targetRatio = Math.max(0.12, (dataArray[bin] || 0) / 225) * envelope;
        } else if (state === 'listening') {
          targetRatio = (0.28 + 0.62 * Math.abs(Math.sin(phase * 1.9 + i * 0.38))) * envelope;
        } else if (state === 'processing' || state === 'executing') {
          const wave = Math.sin(phase * 2.8 - i * 0.35) * 0.5 + 0.5;
          targetRatio = (0.14 + 0.55 * wave) * envelope;
        } else if (state === 'speaking') {
          const amp =
            Math.sin(phase * 3.4 + i * 0.42) * 0.5 +
            Math.cos(phase * 2.1 - i * 0.25) * 0.5;
          targetRatio = (0.16 + 0.78 * Math.abs(amp)) * envelope;
        } else {
          targetRatio = (0.09 + 0.09 * Math.abs(Math.sin(phase * 0.75 + i * 0.3))) * envelope;
        }

        const targetH = Math.max(4, targetRatio * (logicalHeight - 10));
        // Smooth spring-like interpolation (lerp)
        heights[i] += (targetH - heights[i]) * 0.22;

        const x = i * (barWidth + gap);
        const y = (logicalHeight - heights[i]) / 2;

        const grad = ctx.createLinearGradient(0, y, 0, y + heights[i]);
        if (state === 'listening') {
          grad.addColorStop(0, '#fb7185');
          grad.addColorStop(0.5, '#a855f7');
          grad.addColorStop(1, '#60a5fa');
        } else if (state === 'speaking') {
          grad.addColorStop(0, '#22d3ee');
          grad.addColorStop(0.5, '#3b82f6');
          grad.addColorStop(1, '#818cf8');
        } else if (state === 'executing') {
          grad.addColorStop(0, '#fbbf24');
          grad.addColorStop(0.5, '#a78bfa');
          grad.addColorStop(1, '#f472b6');
        } else if (state === 'processing') {
          grad.addColorStop(0, '#818cf8');
          grad.addColorStop(1, '#38bdf8');
        } else {
          grad.addColorStop(0, 'rgba(96, 165, 250, 0.75)');
          grad.addColorStop(1, 'rgba(124, 58, 237, 0.65)');
        }

        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.roundRect(x, y, barWidth, heights[i], 999);
        ctx.fill();
      }

      phase += state === 'idle' ? 0.032 : 0.055;
      rafRef.current = requestAnimationFrame(draw);
    };

    draw();
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      if (audioCtx && audioCtx.state !== 'closed') audioCtx.close().catch(() => {});
    };
  }, [stream, state]);

  return (
    <canvas
      ref={canvasRef}
      style={{ width: '100%', maxWidth: '380px', height: '64px' }}
      className={`mx-auto block opacity-95 ${className}`}
    />
  );
}
