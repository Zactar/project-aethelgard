// Cohesive Milestone Plugin: v0.3.0
// web_client/js/milestone_v0_3_0.js
// Milestone v0.3.0: Titan Striders, Volumetric Orbital Searchlights, Fracturing Rooftops & CS-80 Synth DSP
window.StudioEngine.registerModule("Milestone_v0_3_0", {
  init: function(state, engine) {
    const w = state.world;
    w.time = w.time || 0;
    w.striders = w.striders || [];
    w.hazards = w.hazards || {};
    w.hazards.strikes = w.hazards.strikes || [];
    w.debris = w.debris || [];
    w.chargeParticles = w.chargeParticles || [];

    // Synthesizer DSP Graph Setup
    if (!state.audio) {
      try {
        const AC = window.AudioContext || window.webkitAudioContext;
        const ctx = new AC();
        const master = ctx.createGain();
        master.gain.setValueAtTime(0.28, ctx.currentTime);
        master.connect(ctx.destination);

        const padGain = ctx.createGain();
        padGain.gain.setValueAtTime(0.14, ctx.currentTime);
        padGain.connect(master);

        const bassGain = ctx.createGain();
        bassGain.gain.setValueAtTime(0.18, ctx.currentTime);
        bassGain.connect(master);

        const sfxGain = ctx.createGain();
        sfxGain.gain.setValueAtTime(0.35, ctx.currentTime);
        sfxGain.connect(master);

        // Detuned Sawtooth/Triangle CS-80 Brass Pad (detuned +/- 7 cents)
        const oscA = ctx.createOscillator();
        const oscB = ctx.createOscillator();
        oscA.type = "sawtooth";
        oscB.type = "triangle";
        oscA.frequency.setValueAtTime(110, ctx.currentTime); // A2
        oscB.frequency.setValueAtTime(164.81, ctx.currentTime); // E3
        oscA.detune.setValueAtTime(-7, ctx.currentTime);
        oscB.detune.setValueAtTime(+7, ctx.currentTime);

        const padFilter = ctx.createBiquadFilter();
        padFilter.type = "lowpass";
        padFilter.frequency.setValueAtTime(480, ctx.currentTime);
        oscA.connect(padFilter);
        oscB.connect(padFilter);
        padFilter.connect(padGain);

        oscA.start();
        oscB.start();

        state.audio = {
          ctx, master, padGain, bassGain, sfxGain, padFilter,
          lastFootstepPhase: 0,
          bassTimer: 0,
          synthReady: true
        };
      } catch (e) {
        state.audio = { synthReady: false };
      }
    }

    // Audio Event Hooks (Warm punchy impacts & crystal bursts)
    engine.on("HAZARD_GLASS_SHATTERED", () => this.playGlassShatter(state));
    engine.on("WINDOW_SHATTER", () => this.playGlassShatter(state));
    engine.on("ORBITAL_LANCE_FIRED", (ev) => this.playOrbitalImpact(state, ev));
  },

  playGlassShatter: function(state) {
    const a = state.audio;
    if (!a || !a.synthReady || a.ctx.state === "suspended") return;
    const now = a.ctx.currentTime;
    const bufSize = Math.floor(a.ctx.sampleRate * 0.35);
    const noiseBuf = a.ctx.createBuffer(1, bufSize, a.ctx.sampleRate);
    const data = noiseBuf.getChannelData(0);
    for (let i = 0; i < bufSize; i++) data[i] = Math.random() * 2 - 1;
    const noise = a.ctx.createBufferSource();
    noise.buffer = noiseBuf;

    const hp = a.ctx.createBiquadFilter();
    hp.type = "highpass";
    hp.frequency.setValueAtTime(11000, now);
    hp.frequency.exponentialRampToValueAtTime(800, now + 0.35);

    const g = a.ctx.createGain();
    g.gain.setValueAtTime(0.06, now);
    g.gain.exponentialRampToValueAtTime(0.001, now + 0.35);

    noise.connect(hp);
    hp.connect(g);
    g.connect(a.sfxGain);
    noise.start();
  },

  playOrbitalImpact: function(state, ev) {
    const a = state.audio;
    if (!a || !a.synthReady || a.ctx.state === "suspended") return;
    const now = a.ctx.currentTime;
    // Dual pitch-swept impact boom: 140Hz down to 32Hz
    [140, 96].forEach(startFreq => {
      const osc = a.ctx.createOscillator();
      const g = a.ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(startFreq, now);
      osc.frequency.exponentialRampToValueAtTime(32, now + 1.2);
      g.gain.setValueAtTime(0.25, now);
      g.gain.exponentialRampToValueAtTime(0.001, now + 1.2);
      osc.connect(g);
      g.connect(a.sfxGain);
      osc.start();
      osc.stop(now + 1.2);
    });
  },

  update: function(dt, state, engine) {
    if (state.paused || state.gameOver) return;

    // Resume suspended audio on first interaction
    if (state.audio && state.audio.ctx && state.audio.ctx.state === "suspended") {
      state.audio.ctx.resume();
    }

    const p = state.player;
    const w = state.world;
    w.time = (w.time || 0) + dt;

    // 1. Maintain Titan Striders patrolling background sky
    if (!w.striders.length || w.striders[w.striders.length - 1].x < p.x + 900) {
      const sx = (w.striders.length ? w.striders[w.striders.length - 1].x : p.x) + 700 + Math.random() * 300;
      (w.striders || (w.striders = [])).push({
        x: sx,
        y: 80 + Math.random() * 60,
        scale: 0.85 + Math.random() * 0.4,
        coneAngle: Math.PI * 0.45,
        targetLockTimer: 0,
        isLocked: false,
        cooldown: 1.5 + Math.random() * 2
      });
    }

    // 2. Titan Strider Searchlight Kinematics & Target Lock
    w.striders.forEach(s => {
      s.cooldown = Math.max(0, s.cooldown - dt);
      const dx = p.x - s.x;
      const dy = p.y - s.y;
      const desiredAngle = Math.atan2(dy, dx);
      s.coneAngle += (desiredAngle - s.coneAngle) * Math.min(1, dt * 1.8);

      const angleDiff = Math.abs(Math.atan2(Math.sin(desiredAngle - s.coneAngle), Math.cos(desiredAngle - s.coneAngle)));
      const inCone = angleDiff < 0.18 && Math.hypot(dx, dy) < 780;

      if (inCone && s.cooldown <= 0 && !s.isLocked) {
        s.targetLockTimer += dt;
        if (s.targetLockTimer >= 0.9) {
          s.isLocked = true;
          s.targetLockTimer = 0;
          s.cooldown = 4.2;
          const xTarget = p.x + Math.max(0, p.vx) * 0.75;
          (w.hazards.strikes || (w.hazards.strikes = [])).push({
            x: xTarget,
            timer: 1.4,
            maxTimer: 1.4,
            strider: s
          });
        }
      } else if (!s.isLocked) {
        s.targetLockTimer = Math.max(0, s.targetLockTimer - dt * 0.6);
      }
    });

    // Clean up far-behind striders
    w.striders = w.striders.filter(s => s.x > w.cameraX - 500);

    // 3. Update Orbital Lance Telegraphs, Surface Fracturing & radial blast
    for (let i = w.hazards.strikes.length - 1; i >= 0; i--) {
      const strike = w.hazards.strikes[i];
      strike.timer -= dt;

      // Spawn rising floor charge particles
      if (Math.random() < 0.7) {
        (w.chargeParticles || (w.chargeParticles = [])).push({
          x: strike.x + (Math.random() - 0.5) * 44,
          y: p.y + (Math.random() * 20 - 10),
          vy: -60 - Math.random() * 60,
          life: 0.5,
          maxLife: 0.5
        });
      }

      if (strike.timer <= 0) {
        strike.strider.isLocked = false;
        engine.emit("ORBITAL_LANCE_FIRED", { x: strike.x, y: p.y });
        w.cameraShake = Math.max(w.cameraShake || 0, 18);
        w.timeScale = 0.38;

        // Radial blast impulse & damage check
        const distToLance = Math.abs(p.x - strike.x);
        if (distToLance < 68) {
          const sign = p.x < strike.x ? -1 : 1;
          p.vx += sign * 180;
          p.vy = -340;
          p.grounded = false;
          if (distToLance < 28) {
            p.health = Math.max(0, (p.health || 1) - 1);
            if (p.health <= 0) state.gameOver = true;
          }
        }

        // Rooftop Fracturing: split intersecting platforms in state.world.platforms
        if (w.platforms && w.platforms.length) {
          const newPlatforms = [];
          w.platforms.forEach(plat => {
            const beamW = 56;
            const leftPlat = plat.x;
            const rightPlat = plat.x + plat.w;
            const beamLeft = strike.x - beamW * 0.5;
            const beamRight = strike.x + beamW * 0.5;

            // Platform intersects orbital lance cut
            if (beamRight > leftPlat && beamLeft < rightPlat && plat.w > 80) {
              // Left fragment
              if (beamLeft - leftPlat > 36) {
                newPlatforms.push({ x: leftPlat, y: plat.y, w: beamLeft - leftPlat, h: plat.h });
              }
              // Right fragment
              if (rightPlat - beamRight > 36) {
                newPlatforms.push({ x: beamRight, y: plat.y, w: rightPlat - beamRight, h: plat.h });
              }
              // Falling debris chunks
              for (let k = 0; k < 6; k++) {
                (w.debris || (w.debris = [])).push({
                  x: beamLeft + Math.random() * beamW,
                  y: plat.y + Math.random() * 14,
                  vx: (Math.random() - 0.5) * 160 + (p.vx * 0.2),
                  vy: -80 - Math.random() * 120,
                  size: 6 + Math.random() * 12,
                  rot: Math.random() * Math.PI,
                  vRot: (Math.random() - 0.5) * 8,
                  life: 1.6
                });
              }
            } else {
              newPlatforms.push(plat);
            }
          });
          w.platforms = newPlatforms;
        }

        w.hazards.strikes.splice(i, 1);
      }
    }

    // 4. Update falling debris & charge particles
    w.debris.forEach(d => {
      d.x += d.vx * dt;
      d.y += d.vy * dt;
      d.vy += 980 * dt;
      d.rot += d.vRot * dt;
      d.life -= dt;
    });
    w.debris = w.debris.filter(d => d.life > 0 && d.y < 700);

    w.chargeParticles.forEach(cp => {
      cp.y += cp.vy * dt;
      cp.life -= dt;
    });
    w.chargeParticles = w.chargeParticles.filter(cp => cp.life > 0);

    // 5. Audio DSP Continuous Velocity Modulation & Footsteps
    const a = state.audio;
    if (a && a.synthReady && a.ctx.state !== "suspended") {
      const speedNorm = Math.min(1, Math.max(0, (p.vx - p.minSpeed) / (p.maxSpeed - p.minSpeed)));
      a.padFilter.frequency.setTargetAtTime(320 + speedNorm * 540, a.ctx.currentTime, 0.08);

      // Footstep concrete foley bursts on stride cycle switch
      const strideFreq = 8 + speedNorm * 6;
      const currentPhase = Math.sin(w.time * strideFreq);
      if (p.grounded && a.lastFootstepPhase <= 0 && currentPhase > 0) {
        const osc = a.ctx.createOscillator();
        const g = a.ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(64, a.ctx.currentTime);
        osc.frequency.exponentialRampToValueAtTime(26, a.ctx.currentTime + 0.05);
        g.gain.setValueAtTime(0.045, a.ctx.currentTime);
        g.gain.exponentialRampToValueAtTime(0.001, a.ctx.currentTime + 0.05);
        osc.connect(g);
        g.connect(a.bassGain);
        osc.start();
        osc.stop(a.ctx.currentTime + 0.06);
      }
      a.lastFootstepPhase = currentPhase;
    }
  },

  render: function(ctx, state, engine) {
    if (state.paused) return;
    const w = state.world;
    const p = state.player;

    ctx.save();
    // Context-Aware Camera Translate (Strictly within letterbox playfield)
    const camShakeX = w.cameraShake ? (Math.random() - 0.5) * w.cameraShake : 0;
    const camShakeY = w.cameraShake ? (Math.random() - 0.5) * w.cameraShake : 0;
    ctx.translate(-w.cameraX + camShakeX, -w.cameraY + camShakeY);

    // 1. Draw Background Titan Striders (Dark fantasy brutalist silhouettes)
    w.striders.forEach(s => {
      ctx.save();
      ctx.translate(s.x, s.y);
      ctx.scale(s.scale, s.scale);

      // Titan Body Silhouette (Another World vector monolith style)
      ctx.fillStyle = "#0c0818";
      ctx.beginPath();
      ctx.moveTo(-24, 0);
      ctx.lineTo(24, 0);
      ctx.lineTo(36, -34);
      ctx.lineTo(12, -72);
      ctx.lineTo(-12, -72);
      ctx.lineTo(-36, -34);
      ctx.closePath();
      ctx.fill();

      // Slender brutalist tripodal legs
      ctx.strokeStyle = "#100c22";
      ctx.lineWidth = 4;
      [-16, 0, 16].forEach((lx, idx) => {
        const jointY = 80 + Math.sin(w.time * 2 + idx) * 8;
        ctx.beginPath();
        ctx.moveTo(lx, -10);
        ctx.lineTo(lx * 1.8, jointY);
        ctx.lineTo(lx * 2.4, jointY + 160);
        ctx.stroke();
      });

      // Searchlight Emitter Eye
      const eyeGlow = s.isLocked ? "#ff3366" : "#4df2ff";
      ctx.fillStyle = eyeGlow;
      ctx.beginPath();
      ctx.arc(0, -20, 6, 0, Math.PI * 2);
      ctx.fill();

      // Volumetric Searchlight Cone (Additive Radial Gradient Projection)
      ctx.save();
      ctx.rotate(s.coneAngle);
      const coneLen = 780;
      const coneSpread = Math.tan(0.18) * coneLen;
      const grad = ctx.createRadialGradient(0, 0, 10, coneLen * 0.7, 0, coneLen);
      const pulseAlpha = 0.28 + 0.12 * Math.sin(w.time * 8);
      const beamColor = s.isLocked ? `rgba(255, 60, 90, ${pulseAlpha * 1.4})` : `rgba(50, 220, 255, ${pulseAlpha})`;

      grad.addColorStop(0, beamColor);
      grad.addColorStop(0.85, s.isLocked ? "rgba(255, 30, 80, 0.08)" : "rgba(30, 180, 240, 0.06)");
      grad.addColorStop(1, "rgba(0, 0, 0, 0)");

      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(coneLen, -coneSpread);
      ctx.lineTo(coneLen, coneSpread);
      ctx.closePath();
      ctx.fill();
      ctx.restore();

      ctx.restore();
    });

    // 2. Render Floor-Planar Warning Lasers & Charge Telemetry in World Space
    w.hazards.strikes.forEach(strike => {
      const progress = 1 - (strike.timer / strike.maxTimer);
      const lineWidth = Math.max(3, progress * 48);
      const floorY = p.y + 14;

      // Converging Floor-Planar Warning Target Line
      ctx.save();
      const isCritical = strike.timer < 0.2;
      ctx.strokeStyle = isCritical ? "#E0FFFF" : "rgba(77, 242, 255, 0.9)";
      ctx.lineWidth = isCritical ? lineWidth * 1.3 : lineWidth;
      ctx.shadowColor = isCritical ? "#ffffff" : "#00f0ff";
      ctx.shadowBlur = 18;

      ctx.beginPath();
      ctx.moveTo(strike.x - 40, floorY);
      ctx.lineTo(strike.x + 40, floorY);
      ctx.stroke();

      // Vertical Target Guide Beams
      ctx.strokeStyle = `rgba(255, 60, 90, ${0.3 + progress * 0.7})`;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(strike.x, floorY - 320);
      ctx.lineTo(strike.x, floorY);
      ctx.stroke();
      ctx.restore();
    });

    // Rising Charge Motes
    w.chargeParticles.forEach(cp => {
      ctx.fillStyle = "#E0FFFF";
      const rad = (cp.life / cp.maxLife) * 2.5;
      ctx.beginPath();
      ctx.arc(cp.x, cp.y, rad, 0, Math.PI * 2);
      ctx.fill();
    });

    // Fractured Rooftop Falling Debris Chunks
    w.debris.forEach(d => {
      ctx.save();
      ctx.translate(d.x, d.y);
      ctx.rotate(d.rot);
      ctx.fillStyle = "#1e1432";
      ctx.strokeStyle = "#4df2ff";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.rect(-d.size * 0.5, -d.size * 0.5, d.size, d.size);
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    });

    ctx.restore();
  }
});
