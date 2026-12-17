// 影院级 Web Audio 恐怖音效合成引擎（零外部音频文件依赖，打开即响，关闭即停）
let sharedCtx = null;
let activeStopFns = [];
let unlockBound = false;

function getAudioContext() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return null;
    if (!sharedCtx || sharedCtx.state === 'closed') {
      sharedCtx = new AudioCtx();
    }
    if (sharedCtx.state === 'suspended') {
      sharedCtx.resume().catch(() => {});
    }
    return sharedCtx;
  } catch {
    return null;
  }
}

export function initSpookyAudioUnlock() {
  if (unlockBound || typeof window === 'undefined') return;
  unlockBound = true;
  const unlock = () => {
    const ctx = getAudioContext();
    if (ctx && ctx.state === 'running') {
      window.removeEventListener('pointerdown', unlock, true);
      window.removeEventListener('keydown', unlock, true);
    }
  };
  window.addEventListener('pointerdown', unlock, true);
  window.addEventListener('keydown', unlock, true);
}

function makeDistortionCurve(amount = 40) {
  const n = 44100;
  const curve = new Float32Array(n);
  const deg = Math.PI / 180;
  for (let i = 0; i < n; i++) {
    const x = (i * 2) / n - 1;
    curve[i] = ((3 + amount) * x * 20 * deg) / (Math.PI + amount * Math.abs(x));
  }
  return curve;
}

function createNoiseBuffer(ctx, seconds = 2.5) {
  const length = Math.floor(ctx.sampleRate * seconds);
  const buffer = ctx.createBuffer(1, length, ctx.sampleRate);
  const data = buffer.getChannelData(0);
  for (let i = 0; i < length; i++) {
    data[i] = Math.random() * 2 - 1;
  }
  return buffer;
}

export function stopSpookyAudio() {
  const fns = activeStopFns.slice();
  activeStopFns = [];
  fns.forEach((fn) => {
    try { fn(); } catch {}
  });
}

/**
 * 播放多层次电影级恐怖音效：
 * 1. 低频重击心跳坠落 (Sub-Bass Slam)
 * 2. 经典恐怖片小二度/三全音尖锐弦乐惊叫 (Psycho Jumpscare Shriek)
 * 3. 模拟恐怖电流噪点/幽灵耳语嘶鸣 (CRT Static / Ghostly Breath)
 * 4. 持续压迫感低频心跳脉冲（点击 X 关闭后立刻停止）
 */
export function playSpookySound(imageKey = 'spooky-ghost') {
  stopSpookyAudio();
  const ctx = getAudioContext();
  if (!ctx) return;

  try {
    const now = ctx.currentTime;
    const master = ctx.createGain();
    master.gain.setValueAtTime(0.001, now);
    master.gain.linearRampToValueAtTime(0.75, now + 0.08);
    master.connect(ctx.destination);

    const nodesToStop = [];
    let heartbeatTimer = null;

    const cleanup = () => {
      if (heartbeatTimer) {
        clearInterval(heartbeatTimer);
        heartbeatTimer = null;
      }
      try {
        const t = ctx.currentTime;
        master.gain.cancelScheduledValues(t);
        master.gain.setTargetAtTime(0.0001, t, 0.04);
      } catch {}
      setTimeout(() => {
        nodesToStop.forEach((n) => {
          try { n.stop(); } catch {}
          try { n.disconnect(); } catch {}
        });
        try { master.disconnect(); } catch {}
      }, 180);
    };
    activeStopFns.push(cleanup);

    // 1. 瞬间低频重击（模拟心跳骤停的冲击波）
    const slamOsc = ctx.createOscillator();
    const slamGain = ctx.createGain();
    const shaper = ctx.createWaveShaper();
    shaper.curve = makeDistortionCurve(35);
    slamOsc.type = 'sawtooth';
    slamOsc.frequency.setValueAtTime(145, now);
    slamOsc.frequency.exponentialRampToValueAtTime(28, now + 0.9);
    slamGain.gain.setValueAtTime(0.001, now);
    slamGain.gain.linearRampToValueAtTime(0.65, now + 0.04);
    slamGain.gain.exponentialRampToValueAtTime(0.001, now + 1.3);
    slamOsc.connect(shaper);
    shaper.connect(slamGain);
    slamGain.connect(master);
    slamOsc.start(now);
    slamOsc.stop(now + 1.35);
    nodesToStop.push(slamOsc);

    // 2. 经典恐怖片尖锐不协和弦乐尖叫（在画面 0.55s 闪爆逼近瞬间拉到高潮）
    const shriekStart = now + 0.25;
    const baseFreqs =
      imageKey === 'spooky-smile'
        ? [622.25, 659.25, 1244.5, 1318.5] // 诡异小丑扭曲高频
        : imageKey === 'spooky-shadow'
        ? [523.25, 554.37, 1046.5, 1108.7] // 诡异人偶八音盒失真尖啸
        : [587.33, 622.25, 1174.6, 1244.5]; // 经典女鬼三全音尖叫

    const shriekFilter = ctx.createBiquadFilter();
    shriekFilter.type = 'bandpass';
    shriekFilter.frequency.setValueAtTime(1400, shriekStart);
    shriekFilter.frequency.exponentialRampToValueAtTime(3200, shriekStart + 0.85);
    shriekFilter.Q.value = 3.2;
    shriekFilter.connect(master);

    baseFreqs.forEach((f, idx) => {
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      const lfo = ctx.createOscillator();
      const lfoGain = ctx.createGain();

      osc.type = idx % 2 === 0 ? 'sawtooth' : 'triangle';
      osc.frequency.setValueAtTime(f, shriekStart);
      osc.frequency.linearRampToValueAtTime(f * (idx % 2 === 0 ? 1.09 : 0.94), shriekStart + 1.8);

      // 快速颤音增强毛骨悚然感
      lfo.frequency.value = 11 + idx * 3.5;
      lfoGain.gain.value = 18;
      lfo.connect(lfoGain);
      lfoGain.connect(osc.frequency);

      g.gain.setValueAtTime(0.001, shriekStart);
      g.gain.exponentialRampToValueAtTime(idx < 2 ? 0.22 : 0.14, shriekStart + 0.35);
      g.gain.exponentialRampToValueAtTime(0.001, shriekStart + 2.3);

      osc.connect(g);
      g.connect(shriekFilter);
      osc.start(shriekStart);
      lfo.start(shriekStart);
      osc.stop(shriekStart + 2.35);
      lfo.stop(shriekStart + 2.35);
      nodesToStop.push(osc, lfo);
    });

    // 3. 模拟恐怖电流杂音 / 幽灵贴耳嘶鸣
    const noiseSrc = ctx.createBufferSource();
    noiseSrc.buffer = createNoiseBuffer(ctx, 2.6);
    const noiseFilter = ctx.createBiquadFilter();
    noiseFilter.type = 'bandpass';
    noiseFilter.frequency.setValueAtTime(900, now);
    noiseFilter.frequency.exponentialRampToValueAtTime(4200, now + 0.7);
    noiseFilter.frequency.exponentialRampToValueAtTime(600, now + 2.4);
    noiseFilter.Q.value = 2.4;

    const noiseGain = ctx.createGain();
    noiseGain.gain.setValueAtTime(0.001, now);
    noiseGain.gain.linearRampToValueAtTime(0.38, now + 0.12);
    noiseGain.gain.exponentialRampToValueAtTime(0.001, now + 2.5);

    noiseSrc.connect(noiseFilter);
    noiseFilter.connect(noiseGain);
    noiseGain.connect(master);
    noiseSrc.start(now);
    noiseSrc.stop(now + 2.55);
    nodesToStop.push(noiseSrc);

    // 4. 持续压迫感心跳声（咚-咚... 咚-咚... 直到用户点击 X 关闭）
    const pulseBeat = () => {
      try {
        const t = ctx.currentTime;
        [0, 0.24].forEach((offset, idx) => {
          const osc = ctx.createOscillator();
          const g = ctx.createGain();
          osc.type = 'sine';
          osc.frequency.setValueAtTime(idx === 0 ? 78 : 62, t + offset);
          osc.frequency.exponentialRampToValueAtTime(32, t + offset + 0.18);
          g.gain.setValueAtTime(0.001, t + offset);
          g.gain.linearRampToValueAtTime(idx === 0 ? 0.55 : 0.36, t + offset + 0.02);
          g.gain.exponentialRampToValueAtTime(0.001, t + offset + 0.22);
          osc.connect(g);
          g.connect(master);
          osc.start(t + offset);
          osc.stop(t + offset + 0.24);
          nodesToStop.push(osc);
        });
      } catch {}
    };
    heartbeatTimer = setInterval(pulseBeat, 950);
  } catch {
    // 忽略浏览器静音策略异常
  }
}
