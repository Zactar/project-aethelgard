// Cohesive Milestone Plugin: v0.3.0 (Vangelis/Chahi CS-80 Synth Score, Titan Striders & Volumetric Searchlights)
window.StudioEngine.registerModule("Milestone_v0_3_0", {
  init: function(state, engine) {
    this.audioCtx = null;
    this.noiseBuf = null;
    this.stepTimer = 0;
    this.stepIdx = 0;
    this.padTimer = 0;

    // D-Minor Cinematic Chahi / Vangelis CS-80 Arpeggio & Bass Notes (Hz)
    this.arpNotes = [146.83, 174.61, 220.00, 293.66, 261.63, 220.00, 174.61, 164.81];
    this.padChords = [
      [146.83, 220.00, 349.23], // Dm9
      [116.54, 174.61, 293.66], // Bbmaj7
      [130.81, 196.00, 329.63], // Cadd9
      [110.00, 164.81, 261.63]  // Am7
    ];
    this.chordIdx = 0;

    // Background Titan Striders & Sweeping Searchlights
    this.striders = [
      { xOffset: 240, phase: 0, beamAngle: 0.4 },
      { xOffset: 580, phase: 2.1, beamAngle: -0.3 }
    ];

    const unlock = () => {
      if (!this.audioCtx) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (AC) {
          this.audioCtx = new AC();
          const sr = this.audioCtx.sampleRate;
          this.noiseBuf = this.audioCtx.createBuffer(1, sr * 0.25, sr);
          const data = this.noiseBuf.getChannelData(0);
          for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
        }
      } else if (this.audioCtx.state === "suspended") {
        this.audioCtx.resume();
      }
    };
    window.addEventListener("keydown", unlock);
    window.addEventListener("mousedown", unlock);

    // Crystalline Glass-Shatter Acoustic Burst
    engine.on("GLASS_SHATTERED", () => {
      this.playGlassShatter();
    });
    engine.on("RUNNER_LEAP", () => {
      this.playTone(220, 330, 0.12, "triangle", 0.045);
    });
  },

  playTone: function(fStart, fEnd, dur, type, vol) {
    if (!this.audioCtx || this.audioCtx.state !== "running") return;
    const now = this.audioCtx.currentTime;
    const osc = this.audioCtx.createOscillator();
    const flt = this.audioCtx.createBiquadFilter();
    const g = this.audioCtx.createGain();
    osc.type = type || "sawtooth";
    osc.frequency.setValueAtTime(fStart, now);
    if (fEnd && fEnd !== fStart) osc.frequency.exponentialRampToValueAtTime(fEnd, now + dur);

    flt.type = "lowpass";
    flt.frequency.setValueAtTime(520, now);
    flt.frequency.exponentialRampToValueAtTime(180, now + dur);

    g.gain.setValueAtTime(0.001, now);
    g.gain.linearRampToValueAtTime(vol || 0.04, now + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0008, now + dur);

    osc.connect(flt); flt.connect(g); g.connect(this.audioCtx.destination);
    osc.start(now); osc.stop(now + dur + 0.02);
  },

  playCS80PadChord: function(freqs, dur) {
    if (!this.audioCtx || this.audioCtx.state !== "running") return;
    const now = this.audioCtx.currentTime;
    const flt = this.audioCtx.createBiquadFilter();
    const g = this.audioCtx.createGain();

    // Warm CS-80 Brass Lowpass Swell
    flt.type = "lowpass";
    flt.frequency.setValueAtTime(220, now);
    flt.frequency.linearRampToValueAtTime(640, now + dur * 0.45);
    flt.frequency.exponentialRampToValueAtTime(240, now + dur);

    g.gain.setValueAtTime(0.001, now);
    g.gain.linearRampToValueAtTime(0.032, now + dur * 0.3);
    g.gain.exponentialRampToValueAtTime(0.001, now + dur);

    for (let i = 0; i < freqs.length; i++) {
      const osc = this.audioCtx.createOscillator();
      osc.type = i === 0 ? "sawtooth" : "triangle";
      osc.frequency.setValueAtTime(freqs[i] * (1 + (i - 1) * 0.003), now); // Lush analog chorus detune
      osc.connect(flt);
      osc.start(now);
      osc.stop(now + dur + 0.05);
    }
    flt.connect(g);
    g.connect(this.audioCtx.destination);
  },

  playGlassShatter: function() {
    if (!this.audioCtx || this.audioCtx.state !== "running" || !this.noiseBuf) return;
    const now = this.audioCtx.currentTime;
    const src = this.audioCtx.createBufferSource();
    src.buffer = this.noiseBuf;
    const flt = this.audioCtx.createBiquadFilter();
    flt.type = "bandpass";
    flt.frequency.setValueAtTime(1400, now);
    const g = this.audioCtx.createGain();
    g.gain.setValueAtTime(0.07, now);
    g.gain.exponentialRampToValueAtTime(0.001, now + 0.22);
    src.connect(flt); flt.connect(g); g.connect(this.audioCtx.destination);
    src.start(now);
    // Add 2 crystalline bell overtones
    this.playTone(880, 880, 0.18, "sine", 0.035);
    this.playTone(1318.5, 1318.5, 0.22, "sine", 0.025);
  },

  update: function(dt, state) {
    if (!state.running || state.paused) return;
    const p = state.player;

    // 1. Clocked Step Sequencer (0.22s per 16th note — ZERO 60Hz helicopter buzzing!)
    this.stepTimer += dt;
    const stepDur = Math.max(0.18, 0.26 - Math.min(0.06, (p.vx - 260) * 0.0002));
    if (this.stepTimer >= stepDur) {
      this.stepTimer -= stepDur;
      const note = this.arpNotes[this.stepIdx % this.arpNotes.length];
      this.playTone(note * 0.5, note * 0.5, stepDur * 0.85, "sawtooth", 0.038);
      if (this.stepIdx % 2 === 0) {
        this.playTone(note, note, stepDur * 0.9, "triangle", 0.028);
      }
      this.stepIdx++;
    }

    // 2. Lush CS-80 Brass Pad Swell every 2.8 seconds
    this.padTimer -= dt;
    if (this.padTimer <= 0) {
      this.padTimer = 2.8;
      const chord = this.padChords[this.chordIdx % this.padChords.length];
      this.chordIdx++;
      this.playCS80PadChord(chord, 2.75);
    }

    // 3. Update Background Alien Titan Striders & Sweeping Searchlights
    for (let i = 0; i < this.striders.length; i++) {
      const st = this.striders[i];
      st.phase += dt * 1.4;
      st.beamAngle = Math.sin(st.phase) * 0.42;
    }
  },

  render: function(ctx, state) {
    const w = state.world, p = state.player;
    if (!w || !p) return;

    ctx.save();
    ctx.translate(0, -(w.cameraY || 0));

    // Render Articulated Biomechanical Titan Striders & Volumetric Searchlights
    const Assets = window.StudioEngine && window.StudioEngine.Assets;
    for (let i = 0; i < this.striders.length; i++) {
      const st = this.striders[i];
      const sx = ((st.xOffset - w.cameraX * 0.25) % 900 + 900) % 900 - 50;
      const headY = 175 + Math.sin(st.phase * 2) * 6;
      if (Assets && Assets.drawBiomechanicalStrider) {
        Assets.drawBiomechanicalStrider(ctx, sx, headY, st.phase, st.beamAngle);
      }
    }

    ctx.restore();
  }
});
