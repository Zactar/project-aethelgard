// Cohesive Milestone Plugin: v0.6.0
// Cohesive Milestone Plugin: v0.6.0 - Chado Tactics: Tatami Glides, Torii Mist & Kintsugi Restoration
window.StudioEngine.registerModule("Milestone_v0_6_0", {
  init: function(state, engine) {
    state.world = state.world || {};
    state.world.hazards = state.world.hazards || {};
    state.world.steamDrafts = state.world.steamDrafts || [];
    state.world.particles = state.world.particles || [];
    state.world.floatingTexts = state.world.floatingTexts || [];
    state.world.hearth = state.world.hearth || { heatRadius: 1.4 };
    
    // Initialize 2D mist density grid indexed [-4..4][-4..4]
    state.world.mistGrid = state.world.mistGrid || {};
    for (let q = -4; q <= 4; q++) {
      state.world.mistGrid[q] = state.world.mistGrid[q] || {};
      for (let r = -4; r <= 4; r++) {
        if (state.world.mistGrid[q][r] === undefined) {
          const isPerimeter = Math.max(Math.abs(q), Math.abs(r), Math.abs(-q - r)) >= 3;
          state.world.mistGrid[q][r] = isPerimeter ? 0.95 : 0.05;
        }
      }
    }

    // Seed initial cracked chawan bowl hazards near rivals or lanterns
    if (!state.world.hazards["1,0"]) state.world.hazards["1,0"] = { type: "cracked_chawan", durability: 1 };
    if (!state.world.hazards["-1,1"]) state.world.hazards["-1,1"] = { type: "cracked_chawan", durability: 1 };

    // Initialize initial steam drafts if empty
    if (state.world.steamDrafts.length === 0) {
      (state.world.steamDrafts || (state.world.steamDrafts = [])).push(
        { x: 380, y: 290, vx: 18, vy: -12, life: 12 },
        { x: 420, y: 320, vx: -14, vy: 16, life: 10 }
      );
    }

    this.glideAnim = null; // { student, startX, startY, targetX, targetY, targetQ, targetR, progress, normX, normY }
    this.prevKeyMap = false;
    this.prevKeyAction = false;
    this.prevTurn = state.stats ? state.stats.turn : 1;
    this.audioCtx = null;
  },

  axialToPixel: function(q, r, s) {
    const sz = s.world.hexSize || 34, ox = s.world.originX || 400, oy = s.world.originY || 310;
    return { x: sz * Math.sqrt(3) * (q + r / 2) + ox, y: sz * 1.5 * r + oy };
  },

  playHarmonic: function(f, dur, gVal) {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!this.audioCtx && AC) this.audioCtx = new AC();
      if (!this.audioCtx) return;
      const osc = this.audioCtx.createOscillator(), g = this.audioCtx.createGain();
      osc.type = "sine"; osc.frequency.setValueAtTime(f, this.audioCtx.currentTime);
      g.gain.setValueAtTime(Math.min(0.06, gVal || 0.04), this.audioCtx.currentTime);
      g.gain.exponentialRampToValueAtTime(0.0001, this.audioCtx.currentTime + dur);
      osc.connect(g); g.connect(this.audioCtx.destination);
      osc.start(); osc.stop(this.audioCtx.currentTime + dur);
    } catch (_) {}
  },

  isOccupiedOrBlocked: function(q, r, state) {
    if (Math.max(Math.abs(q), Math.abs(r), Math.abs(-q - r)) > 3) return true;
    if (q === 0 && r === 0) return true; // Central Hearth
    const squad = (state.player && state.player.squad) || [];
    for (let i = 0; i < squad.length; i++) {
      if (squad[i].q === q && squad[i].r === r) return true;
    }
    const rivals = (state.world && state.world.rivals) || [];
    for (let i = 0; i < rivals.length; i++) {
      if (rivals[i].q === q && rivals[i].r === r) return true;
    }
    return false;
  },

  update: function(dt, state, engine) {
    if (state.paused) return;
    const world = state.world, player = state.player;
    const squad = player.squad || [];
    const activeStudent = squad[player.selectedStudentId || 0];

    // --- Turn Roll Handling: Decrement Kintsugi & Spawn Mist ---
    if (state.stats && state.stats.turn !== this.prevTurn) {
      this.prevTurn = state.stats.turn;
      for (const k in world.hazards) {
        const haz = world.hazards[k];
        if (haz && haz.type === "kintsugi_vein") {
          haz.resonanceTurns--;
          if (haz.resonanceTurns <= 0) delete world.hazards[k];
        }
      }
      // Re-creep perimeter mist
      for (let q = -4; q <= 4; q++) {
        for (let r = -4; r <= 4; r++) {
          if (Math.max(Math.abs(q), Math.abs(r), Math.abs(-q - r)) >= 3 && world.mistGrid[q]) {
            world.mistGrid[q][r] = Math.min(1.0, (world.mistGrid[q][r] || 0) + 0.35);
          }
        }
      }
    }

    // --- Tatami Glide Raycast Trigger: [SHIFT/E] Action in direction ---
    const keyAction = state.keys && (state.keys.action || state.keys.shift);
    if (keyAction && !this.prevKeyAction && activeStudent && activeStudent.ap >= 2 && !this.glideAnim) {
      let dq = 0, dr = 0;
      if (state.keys.left) { dq = -1; dr = 0; }
      else if (state.keys.right) { dq = 1; dr = 0; }
      else if (state.keys.up) { dq = 0; dr = -1; }
      else if (state.keys.down) { dq = 0; dr = 1; }
      else {
        // Default forward glide towards top-right
        dq = 1; dr = -1;
      }

      let curQ = activeStudent.q, curR = activeStudent.r, step = 0;
      while (step < 3) {
        const nextQ = curQ + dq, nextR = curR + dr;
        if (this.isOccupiedOrBlocked(nextQ, nextR, state)) break;
        curQ = nextQ; curR = nextR; step++;
      }

      if (step > 0) {
        activeStudent.ap -= 2;
        const startPos = this.axialToPixel(activeStudent.q, activeStudent.r, state);
        const destPos = this.axialToPixel(curQ, curR, state);
        const dx = destPos.x - startPos.x, dy = destPos.y - startPos.y;
        const len = Math.hypot(dx, dy) || 1;
        this.glideAnim = {
          student: activeStudent,
          startX: activeStudent.x || startPos.x, startY: activeStudent.y || startPos.y,
          targetX: destPos.x, targetY: destPos.y,
          targetQ: curQ, targetR: curR,
          progress: 0,
          normX: -dy / len, normY: dx / len,
          speed: 480 / Math.max(1, len)
        };
        activeStudent.state = 'GLIDE';
        this.playHarmonic(523.25, 0.22, 0.05); // Pentatonic C5 whoosh
      }
    }
    this.prevKeyAction = !!keyAction;

    // --- Tatami Glide Interpolation & Steam Deflection ---
    if (this.glideAnim) {
      const g = this.glideAnim;
      g.progress += dt * g.speed;
      const ease = 1 - Math.pow(1 - Math.min(1, g.progress), 3);
      g.student.x = g.startX + (g.targetX - g.startX) * ease;
      g.student.y = g.startY + (g.targetY - g.startY) * ease;

      // Spawn tatami bamboo chaff motes
      for (let i = 0; i < 2; i++) {
        (world.particles || (world.particles = [])).push({
          x: g.student.x + (Math.random() - 0.5) * 16,
          y: g.student.y + 10 + (Math.random() - 0.5) * 8,
          vx: -g.normX * (Math.random() * 40 - 20) + (Math.random() - 0.5) * 20,
          vy: -g.normY * (Math.random() * 40 - 20) - Math.random() * 25,
          alpha: 0.9, l: 0.45, c: "#c7bc8a"
        });
      }

      // Sweep 60px radius for steam deflection
      for (let i = 0; i < world.steamDrafts.length; i++) {
        const sd = world.steamDrafts[i];
        const dist = Math.hypot(sd.x - g.student.x, sd.y - g.student.y);
        if (dist <= 60) {
          const dot = sd.vx * g.normX + sd.vy * g.normY;
          sd.vx = sd.vx - 2 * dot * g.normX;
          sd.vy = sd.vy - 2 * dot * g.normY;
          world.cameraShake = Math.max(world.cameraShake, 2.5);

          // Redirect toward VIP judges on perimeter
          if (world.judges && world.judges.length > 0) {
            world.judges.forEach(j => {
              const jp = this.axialToPixel(j.q, j.r, state);
              if (Math.hypot(sd.x - jp.x, sd.y - jp.y) < 70) {
                j.anticipation = Math.min(100, (j.anticipation || 70) + 8);
                state.score = Math.floor(state.score + 150);
                (world.floatingTexts || (world.floatingTexts = [])).push({ x: jp.x, y: jp.y - 18, t: "JUDGE SERENITY +8", c: "#e07a3d", l: 0.9 });
              }
            });
          }
        }
      }

      if (g.progress >= 1) {
        g.student.q = g.targetQ;
        g.student.r = g.targetR;
        g.student.x = g.targetX;
        g.student.y = g.targetY;
        g.student.state = 'IDLE';

        // Check if landing on Kintsugi vein to refund 1 AP
        const key = `${g.student.q},${g.student.r}`;
        if (world.hazards[key] && world.hazards[key].type === "kintsugi_vein") {
          g.student.ap = Math.min(g.student.maxAp, g.student.ap + 1);
          (world.floatingTexts || (world.floatingTexts = [])).push({ x: g.student.x, y: g.student.y - 14, t: "+1 AP RESIDUAL", c: "#ffd700", l: 0.8 });
          this.playHarmonic(783.99, 0.3, 0.05); // G5 resonance chime
        }

        this.glideAnim = null;
      }
    }

    // --- Diegetic Kintsugi Chawan Restoration: [M] Map Key ---
    const keyMap = state.keys && (state.keys.map || state.keys.digit4);
    if (keyMap && !this.prevKeyMap && activeStudent && activeStudent.ap >= 1) {
      const neighbors = [
        { q: 1, r: 0 }, { q: -1, r: 0 }, { q: 0, r: 1 },
        { q: 0, r: -1 }, { q: 1, r: -1 }, { q: -1, r: 1 }
      ];
      for (let n of neighbors) {
        const nq = activeStudent.q + n.q, nr = activeStudent.r + n.r;
        const hazKey = `${nq},${nr}`;
        if (world.hazards[hazKey] && world.hazards[hazKey].type === "cracked_chawan") {
          activeStudent.ap -= 1;
          world.hazards[hazKey] = { type: "kintsugi_vein", resonanceTurns: 3 };
          engine.emit("HEX_RESTORED", { q: nq, r: nr });
          const hp = this.axialToPixel(nq, nr, state);
          (world.floatingTexts || (world.floatingTexts = [])).push({ x: hp.x, y: hp.y - 20, t: "KINTSUGI MENDED", c: "#e5a93b", l: 1.1 });
          this.playHarmonic(659.25, 0.35, 0.05); // E5 gold ping
          for (let p = 0; p < 14; p++) {
            (world.particles || (world.particles = [])).push({
              x: hp.x + (Math.random() - 0.5) * 20,
              y: hp.y + (Math.random() - 0.5) * 20,
              vx: (Math.random() - 0.5) * 45,
              vy: (Math.random() - 0.5) * 45 - 20,
              alpha: 1, l: 0.6, c: "#ffd700"
            });
          }
          break;
        }
      }
    }
    this.prevKeyMap = !!keyMap;

    // --- Garden Torii Mist Dissipation & Diffusion ---
    for (let q = -4; q <= 4; q++) {
      if (!world.mistGrid[q]) continue;
      for (let r = -4; r <= 4; r++) {
        let dens = world.mistGrid[q][r] || 0;
        // Dissipate through student proximity
        for (let i = 0; i < squad.length; i++) {
          const s = squad[i];
          if (Math.abs(s.q - q) <= 1 && Math.abs(s.r - r) <= 1) {
            dens = Math.max(0, dens - dt * 1.8);
          }
        }
        // Dissipate through kettle heat radius
        const hearthDist = Math.hypot(q, r);
        if (hearthDist <= (world.hearth.heatRadius || 1.4)) {
          dens = Math.max(0, dens - dt * 1.2);
        }
        // Diffuse into adjacent hexes
        world.mistGrid[q][r] = Math.max(0, dens - dt * 0.04);
      }
    }

    // --- Update Steam Drafts ---
    for (let i = world.steamDrafts.length - 1; i >= 0; i--) {
      const d = world.steamDrafts[i];
      d.x += d.vx * dt;
      d.y += d.vy * dt;
      d.life -= dt;
      if (d.life <= 0 || d.x < 50 || d.x > 750 || d.y < 50 || d.y > 550) {
        world.steamDrafts.splice(i, 1);
      }
    }
    if (world.steamDrafts.length < 3 && Math.random() < dt * 0.8) {
      const hp = this.axialToPixel(0, 0, state);
      (world.steamDrafts || (world.steamDrafts = [])).push({
        x: hp.x + (Math.random() - 0.5) * 20,
        y: hp.y + (Math.random() - 0.5) * 20,
        vx: (Math.random() - 0.5) * 30,
        vy: -20 - Math.random() * 20,
        life: 8 + Math.random() * 4
      });
    }
  },

  renderWorldFloor: function(ctx, state, engine) {
    const world = state.world;
    if (!world.hazards) return;

    // Render Kintsugi veins & cracked chawans on hexes
    for (const key in world.hazards) {
      const coords = key.split(",");
      const q = parseInt(coords[0], 10), r = parseInt(coords[1], 10);
      const pos = this.axialToPixel(q, r, state);
      const haz = world.hazards[key];

      ctx.save();
      ctx.translate(pos.x, pos.y);

      // Dark sumi-e ink drop-shadow disc for figure-ground contrast
      ctx.beginPath();
      ctx.arc(0, 4, 18, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(30, 27, 24, 0.4)";
      ctx.fill();

      if (haz.type === "cracked_chawan") {
        // Fractured ceramic bowl
        ctx.beginPath();
        ctx.arc(0, 0, 14, 0, Math.PI * 2);
        ctx.fillStyle = "#faf4e4";
        ctx.fill();
        ctx.lineWidth = 1.8;
        ctx.strokeStyle = "#1e1b18";
        ctx.stroke();

        // Jagged crack lines
        ctx.beginPath();
        ctx.moveTo(-6, -8); ctx.lineTo(-1, 0); ctx.lineTo(6, -2); ctx.lineTo(10, 6);
        ctx.moveTo(-1, 0); ctx.lineTo(2, 8);
        ctx.strokeStyle = "#c84b31";
        ctx.lineWidth = 1.5;
        ctx.stroke();
      } else if (haz.type === "kintsugi_vein") {
        // Radiant golden lacquer mended vein
        ctx.beginPath();
        ctx.arc(0, 0, 16, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(250, 244, 228, 0.85)";
        ctx.fill();
        ctx.lineWidth = 2.2;
        ctx.strokeStyle = "#8c7a56";
        ctx.stroke();

        // Glowing gold tree
        ctx.beginPath();
        ctx.moveTo(-8, -6); ctx.lineTo(-2, 1); ctx.lineTo(7, -3); ctx.lineTo(11, 7);
        ctx.moveTo(-2, 1); ctx.lineTo(3, 9);
        ctx.strokeStyle = "#ffd700";
        ctx.lineWidth = 3;
        ctx.shadowColor = "#e5a93b";
        ctx.shadowBlur = 8;
        ctx.stroke();
      }
      ctx.restore();
    }
  },

  renderLighting: function(ctx, state, engine) {
    const world = state.world;
    if (!world.mistGrid) return;

    // Garden Torii Mist soft-bloom alpha overlay
    ctx.save();
    for (let q = -4; q <= 4; q++) {
      if (!world.mistGrid[q]) continue;
      for (let r = -4; r <= 4; r++) {
        const dens = world.mistGrid[q][r];
        if (dens > 0.05) {
          const p = this.axialToPixel(q, r, state);
          const grad = ctx.createRadialGradient(p.x, p.y, 6, p.x, p.y, 42);
          grad.addColorStop(0, `rgba(250, 244, 228, ${dens * 0.38})`);
          grad.addColorStop(0.7, `rgba(216, 206, 158, ${dens * 0.22})`);
          grad.addColorStop(1, "rgba(216, 206, 158, 0)");
          ctx.beginPath();
          ctx.arc(p.x, p.y, 44, 0, Math.PI * 2);
          ctx.fillStyle = grad;
          ctx.fill();
        }
      }
    }

    // Render active steam drafts
    for (let i = 0; i < world.steamDrafts.length; i++) {
      const sd = world.steamDrafts[i];
      const g = ctx.createRadialGradient(sd.x, sd.y, 4, sd.x, sd.y, 22);
      g.addColorStop(0, "rgba(255, 255, 255, 0.35)");
      g.addColorStop(0.8, "rgba(240, 240, 240, 0.1)");
      g.addColorStop(1, "rgba(255, 255, 255, 0)");
      ctx.beginPath();
      ctx.arc(sd.x, sd.y, 22, 0, Math.PI * 2);
      ctx.fillStyle = g;
      ctx.fill();
    }
    ctx.restore();
  },

  renderHUD: function(ctx, state, engine) {
    // Top Status Ribbon: Non-overlapping strict slots [0..200], [200..500], [500..800]
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);

    // Slot 1 [0..200]: Academy Emblem & Name
    ctx.fillStyle = "#1e1b18";
    ctx.font = "bold 13px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("CHADO CLUB", 16, 23);
    ctx.fillStyle = "#8c7a56";
    ctx.font = "11px sans-serif";
    ctx.fillText("SENSHIN ACADEMY", 108, 23);

    // Slot 2 [200..500]: Match Telemetry
    const turn = (state.stats && state.stats.turn) || 1;
    const maxT = (state.stats && state.stats.maxTurns) || 12;
    const harm = (state.stats && state.stats.harmony) || 0;
    const score = Math.floor(state.score || 0);
    ctx.textAlign = "center";
    ctx.fillStyle = "#1e1b18";
    ctx.font = "bold 12px sans-serif";
    ctx.fillText(`TURN ${turn}/${maxT}   •   HARMONY ${harm}   •   PTS ${score}`, 350, 23);

    // Slot 3 [500..800]: Contextual Hotkey Pills
    const squad = (state.player && state.player.squad) || [];
    const active = squad[state.player.selectedStudentId || 0];
    const ap = active ? active.ap : 0;
    
    ctx.textAlign = "right";
    ctx.fillStyle = "#e5a93b";
    ctx.font = "bold 11px sans-serif";
    ctx.fillText(`[M] MEND BOWL (1AP)   [SHIFT] GLIDE (2AP)   AP:${ap}`, 784, 23);

    ctx.restore();
  }
});
