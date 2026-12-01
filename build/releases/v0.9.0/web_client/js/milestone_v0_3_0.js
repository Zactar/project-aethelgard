// Cohesive Milestone Plugin: v0.3.0
// Cohesive Milestone Plugin: v0.3.0 - Chado Tactics: Shoji Dynamics, Foam Wisps & Sacred Tsukubai
window.StudioEngine.registerModule("Milestone_v0_3_0", {
  init: function(state, engine) {
    state.world = state.world || {};
    state.world.particles = state.world.particles || [];
    state.world.floatingTexts = state.world.floatingTexts || [];
    state.world.aromaWisps = state.world.aromaWisps || [];
    state.world.shojiScreens = state.world.shojiScreens || {};
    state.world.fieldNodes = state.world.fieldNodes || [];
    state.world.servingHexes = state.world.servingHexes || [];
    state.world.hearthHex = state.world.hearthHex || { q: 0, r: 0 };

    const shojiEdges = [
      { q1: 0, r1: -1, q2: 0, r2: 0 }, { q1: 1, r1: -1, q2: 0, r2: 0 },
      { q1: 1, r1: 0, q2: 0, r2: 0 },   { q1: 0, r1: 1, q2: 0, r2: 0 },
      { q1: -1, r1: 1, q2: 0, r2: 0 },  { q1: -1, r1: 0, q2: 0, r2: 0 },
      { q1: -2, r1: 0, q2: -1, r2: 0 }, { q1: 2, r1: -1, q2: 1, r2: -1 }
    ];
    shojiEdges.forEach(e => {
      const key = `${Math.min(e.q1, e.q2)},${Math.min(e.r1, e.r2)}_${Math.max(e.q1, e.q2)},${Math.max(e.r1, e.r2)}`;
      state.world.shojiScreens[key] = { ...e, isOpen: false, slideProgress: 0 };
    });

    state.world.fieldNodes = [
      { q: -1, r: -1, type: "tsukubai", charges: 3, cooldown: 0 },
      { q: 1, r: 1, type: "moss_lantern", charges: 2, cooldown: 0 }
    ];

    state.world.servingHexes = [
      { q: 0, r: -2, potency: 2.2, tea: "MATCHA", seed: 1.1 },
      { q: 2, r: -1, potency: 1.4, tea: "GYOKURO", seed: 3.4 },
      { q: -2, r: 2, potency: 1.8, tea: "SENCHA", seed: 5.7 }
    ];

    if (Array.isArray(state.world.grid)) {
      state.world.grid.forEach(h => {
        h.condition = h.condition || (h.type === "HEARTH" ? "scorched" : "normal");
        h.steamBonus = 0;
      });
    }

    this.prevKeyAction = false;
    this.prevTurn = state.stats ? state.stats.turn : 1;
    this.audioCtx = null;
  },

  playTone: function(f, dur, gVal) {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!this.audioCtx && AC) this.audioCtx = new AC();
      if (!this.audioCtx) return;
      const osc = this.audioCtx.createOscillator(), g = this.audioCtx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(f, this.audioCtx.currentTime);
      g.gain.setValueAtTime(Math.min(0.06, gVal || 0.04), this.audioCtx.currentTime);
      g.gain.exponentialRampToValueAtTime(0.0001, this.audioCtx.currentTime + dur);
      osc.connect(g); g.connect(this.audioCtx.destination);
      osc.start(); osc.stop(this.audioCtx.currentTime + dur);
    } catch (_) {}
  },

  axialToPx: function(q, r, s) {
    const sz = s.world.hexSize || 34, ox = s.world.originX || 400, oy = s.world.originY || 310;
    return { x: sz * Math.sqrt(3) * (q + r / 2) + ox, y: sz * 1.5 * r + oy };
  },

  update: function(dt, state, engine) {
    if (state.paused) return;
    const w = state.world;
    const squad = state.player ? state.player.squad : [];
    const activeStudent = squad ? squad.find(s => s.id === state.player.selectedStudentId) || squad[0] : null;

    // Shoji Shove & Tsukubai Cleanse/Splash on Action Key Edge
    const keyAction = !!(state.keys && state.keys.action);
    if (keyAction && !this.prevKeyAction && activeStudent && activeStudent.ap > 0) {
      let acted = false;
      // 1. Check adjacent Tsukubai / Lantern Field Node
      const node = w.fieldNodes.find(fn => Math.max(Math.abs(fn.q - activeStudent.q), Math.abs(fn.r - activeStudent.r), Math.abs(-fn.q - fn.r + activeStudent.q + activeStudent.r)) <= 1);
      if (node && node.charges > 0 && node.cooldown <= 0) {
        node.charges--;
        node.cooldown = 2;
        activeStudent.ap--;
        activeStudent.debuffs = (activeStudent.debuffs || []).filter(d => d !== "soiled_apron" && d !== "burnt_whisk");
        acted = true;
        engine.emit("TSUKUBAI_SPLASHED", { q: node.q, r: node.r });
        this.playTone(392.0, 0.35, 0.05); // Sol note water splash
        w.cameraShake = Math.max(w.cameraShake || 0, 3);
        (w.floatingTexts || (w.floatingTexts = [])).push({ t: "Tsukubai Cleansed!", x: activeStudent.x, y: activeStudent.y - 24, c: "#faf4e4", l: 1.2 });
        if (Array.isArray(w.grid)) {
          w.grid.forEach(h => {
            if (Math.max(Math.abs(h.q - node.q), Math.abs(h.r - node.r), Math.abs(-h.q - h.r + node.q + node.r)) <= 1) {
              h.condition = "tempered";
              h.emberHeat = 0;
            }
          });
        }
      }

      // 2. If no node interacted, Shove nearest Shoji Screen
      if (!acted) {
        for (const k in w.shojiScreens) {
          const s = w.shojiScreens[k];
          const dist1 = Math.max(Math.abs(s.q1 - activeStudent.q), Math.abs(s.r1 - activeStudent.r));
          const dist2 = Math.max(Math.abs(s.q2 - activeStudent.q), Math.abs(s.r2 - activeStudent.r));
          if (dist1 <= 1 || dist2 <= 1) {
            s.isOpen = !s.isOpen;
            activeStudent.ap--;
            acted = true;
            engine.emit("SHOJI_TOGGLED", { key: k, isOpen: s.isOpen });
            this.playTone(s.isOpen ? 261.6 : 196.0, 0.25, 0.06); // Wooden slide resonance
            (w.floatingTexts || (w.floatingTexts = [])).push({ t: s.isOpen ? "Shoji Opened" : "Shoji Shut", x: activeStudent.x, y: activeStudent.y - 24, c: "#d8ce9e", l: 1.0 });
            break;
          }
        }
      }
    }
    this.prevKeyAction = keyAction;

    // Shoji physical slide interpolation
    for (const k in w.shojiScreens) {
      const s = w.shojiScreens[k];
      const target = s.isOpen ? 1 : 0;
      s.slideProgress += (target - s.slideProgress) * Math.min(1, dt * 9);
    }

    // Turn change resolve: Wind Draft Shoji Blocking & Hearth Insulation
    if (state.stats && state.stats.turn !== this.prevTurn) {
      this.prevTurn = state.stats.turn;
      w.fieldNodes.forEach(fn => { if (fn.cooldown > 0) fn.cooldown--; });

      // Hearth enclosing insulation check
      let enclosed = true;
      const hq = w.hearthHex.q, hr = w.hearthHex.r;
      for (const k in w.shojiScreens) {
        const s = w.shojiScreens[k];
        if ((s.q1 === hq && s.r1 === hr) || (s.q2 === hq && s.r2 === hr)) {
          if (s.isOpen) { enclosed = false; break; }
        }
      }
      if (Array.isArray(w.grid)) {
        w.grid.forEach(h => {
          const adj = Math.max(Math.abs(h.q - hq), Math.abs(h.r - hr), Math.abs(-h.q - h.r + hq + hr)) <= 1;
          if (adj) {
            h.steamBonus = enclosed ? 2 : 0;
            if (enclosed) h.emberHeat = (h.emberHeat || 0) * 1.35;
          }
        });
      }
      if (squad) {
        squad.forEach(st => {
          const adj = Math.max(Math.abs(st.q - hq), Math.abs(st.r - hr), Math.abs(-st.q - st.r + hq + hr)) <= 1;
          st.steepBonus = (adj && enclosed) ? 2 : 0;
        });
      }

      // Wind draft raycast interruption by shut Shoji screens
      if (Array.isArray(w.draftLanes)) {
        w.draftLanes.forEach(lane => {
          for (const k in w.shojiScreens) {
            const s = w.shojiScreens[k];
            if (!s.isOpen && (s.r1 === lane.row || s.r2 === lane.row)) {
              lane.strength = Math.max(0, lane.strength * 0.3); // Attenuate draft penetration
            }
          }
        });
      }
    }

    // Diegetic Aroma Wisp physics toward judges
    const judges = Array.isArray(w.grid) ? w.grid.filter(h => h.type === "JUDGE") : [];
    w.servingHexes.forEach(sh => {
      if (Math.random() < 0.28) {
        const pos = this.axialToPx(sh.q, sh.r, state);
        let targetJ = judges[0] || { q: 0, r: -3 };
        let minD = 999;
        judges.forEach(j => {
          const d = Math.hypot(j.q - sh.q, j.r - sh.r);
          if (d < minD) { minD = d; targetJ = j; }
        });
        const jPos = this.axialToPx(targetJ.q, targetJ.r, state);
        const ang = Math.atan2(jPos.y - pos.y, jPos.x - pos.x);
        (w.aromaWisps || (w.aromaWisps = [])).push({
          x: pos.x + (Math.random() - 0.5) * 10,
          y: pos.y + (Math.random() - 0.5) * 6,
          vx: Math.cos(ang) * 0.45,
          vy: -0.4 - sh.potency * 0.2,
          life: 1.2,
          maxLife: 1.2,
          seed: sh.seed + (w.time || 0)
        });
      }
    });

    for (let i = w.aromaWisps.length - 1; i >= 0; i--) {
      const aw = w.aromaWisps[i];
      aw.life -= dt;
      aw.y += aw.vy;
      aw.x += aw.vx + Math.sin((w.time || 0) * 2 + aw.seed) * 0.5;
      if (aw.life <= 0) w.aromaWisps.splice(i, 1);
    }
  },

  renderWorldFloor: function(ctx, state, engine) {
    const w = state.world;
    if (!w) return;
    const sz = w.hexSize || 34;

    // Field Nodes: Tsukubai (Stone Basin) & Moss Lanterns
    w.fieldNodes.forEach(fn => {
      const p = this.axialToPx(fn.q, fn.r, state);
      ctx.save();
      ctx.translate(p.x, p.y);
      if (fn.type === "tsukubai") {
        ctx.fillStyle = "#8c7a56";
        ctx.beginPath(); ctx.arc(0, 0, 14, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "#4a7c82";
        ctx.beginPath(); ctx.arc(0, 0, 9, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = "#1e1b18"; ctx.lineWidth = 2; ctx.stroke();
        // Bamboo Ladle representation
        ctx.strokeStyle = "#d8ce9e"; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.moveTo(-10, -7); ctx.lineTo(8, 7); ctx.stroke();
      } else {
        ctx.fillStyle = "#528c4e";
        ctx.beginPath(); ctx.arc(0, 0, 12, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "#e07a3d"; ctx.shadowColor = "#e07a3d"; ctx.shadowBlur = 6;
        ctx.beginPath(); ctx.arc(0, 0, 5, 0, Math.PI * 2); ctx.fill();
      }
      ctx.restore();
    });

    // Diegetic Serving Hex Matcha Froth & Beziers
    w.servingHexes.forEach(sh => {
      const p = this.axialToPx(sh.q, sh.r, state);
      ctx.save();
      ctx.translate(p.x, p.y);
      // Chawan Bowl rim & Matcha base
      ctx.fillStyle = "#1e1b18";
      ctx.beginPath(); ctx.arc(0, 0, 15, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#528c4e";
      ctx.beginPath(); ctx.arc(0, 0, 13, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = "#faf4e4"; ctx.lineWidth = 1.4; ctx.stroke();
      // Foam Swirl quadratic arcs
      const N = Math.floor(sh.potency * 6);
      ctx.strokeStyle = "#faf4e4";
      ctx.lineWidth = 1.1;
      for (let i = 0; i < N; i++) {
        const ang = (i / N) * Math.PI * 2 + ((w.time || 0) * 0.6);
        const r1 = 3 + (i % 3) * 2.5;
        const cx = Math.cos(ang) * r1, cy = Math.sin(ang) * r1;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.quadraticCurveTo(cx * 1.5, cy * 1.5 - 2, cx * 0.7, cy * 0.7);
        ctx.stroke();
      }
      ctx.restore();
    });

    // Dynamic Sliding Shoji Screens between Hex Edges
    for (const k in w.shojiScreens) {
      const s = w.shojiScreens[k];
      const p1 = this.axialToPx(s.q1, s.r1, state);
      const p2 = this.axialToPx(s.q2, s.r2, state);
      const mx = (p1.x + p2.x) * 0.5, my = (p1.y + p2.y) * 0.5;
      const dx = p2.x - p1.x, dy = p2.y - p1.y;
      const angle = Math.atan2(dy, dx) + Math.PI / 2;
      const length = sz * 0.9;
      const offset = s.slideProgress * (length * 0.75);

      ctx.save();
      ctx.translate(mx, my);
      ctx.rotate(angle);
      // Shoji Track
      ctx.fillStyle = "#6e4e37";
      ctx.fillRect(-length / 2, -2.5, length, 5);
      // Sliding Lattice Panel
      ctx.fillStyle = "#faf4e4";
      ctx.fillRect(-length / 2 + offset, -2, length * (1 - s.slideProgress * 0.7), 4);
      ctx.strokeStyle = "#8c7a56"; ctx.lineWidth = 1;
      ctx.strokeRect(-length / 2 + offset, -2, length * (1 - s.slideProgress * 0.7), 4);
      ctx.restore();
    }
  },

  renderForeground: function(ctx, state, engine) {
    const w = state.world;
    if (!w || !w.aromaWisps) return;
    // Rising Aroma Wisps Diegetic Rendering
    ctx.save();
    w.aromaWisps.forEach(aw => {
      const alpha = Math.max(0, aw.life / aw.maxLife);
      ctx.strokeStyle = `rgba(250, 244, 228, ${alpha * 0.6})`;
      ctx.lineWidth = 2.2 * alpha;
      ctx.beginPath();
      ctx.moveTo(aw.x, aw.y);
      ctx.quadraticCurveTo(aw.x + Math.sin(aw.y * 0.08) * 6, aw.y - 7, aw.x, aw.y - 14);
      ctx.stroke();
    });
    ctx.restore();
  }
});
