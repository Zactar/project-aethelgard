// Cohesive Milestone Plugin: v0.9.0
window.StudioEngine.registerModule("Milestone_v0_9_0", {
  init: function(state, engine) {
    state.world = state.world || {};
    state.world.tobiIshiHexes = state.world.tobiIshiHexes || [
      { q: -1, r: -1, mossIntegrity: 100, ricochetActive: true },
      { q: 1, r: 1, mossIntegrity: 100, ricochetActive: true },
      { q: 2, r: 0, mossIntegrity: 80, ricochetActive: true }
    ];
    state.world.sootTiles = state.world.sootTiles || {};
    state.world.rivalMists = state.world.rivalMists || [
      { q: 0, r: -1, density: 1.0 }, { q: -1, r: 2, density: 0.8 }
    ];
    state.world.activeTeacups = state.world.activeTeacups || [
      { q: 0, r: -3, flavor: "MATCHA", steepOffset: 0.0, resonanceRatio: 0.9 },
      { q: 3, r: 0, flavor: "SENCHA", steepOffset: 1.8, resonanceRatio: 0.75 },
      { q: -3, r: 3, flavor: "GYOKURO", steepOffset: 3.4, resonanceRatio: 0.85 }
    ];
    this.prevPositions = {};
    if (state.player && state.player.squad) {
      state.player.squad.forEach(function(u) {
        u.leapVelocity = u.leapVelocity || 0;
        u.isSliding = false;
        u.slideT = 0;
        this.prevPositions[u.id] = { q: u.q, r: u.r };
      }, this);
    }
    this.prevPointerClicked = false;
    this.audioCtx = null;
  },

  playChime: function(freq, dur, type, gainVal) {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!this.audioCtx && AC) this.audioCtx = new AC();
      if (!this.audioCtx) return;
      const osc = this.audioCtx.createOscillator();
      const g = this.audioCtx.createGain();
      osc.type = type || "sine";
      osc.frequency.setValueAtTime(freq, this.audioCtx.currentTime);
      g.gain.setValueAtTime(Math.min(gainVal || 0.035, 0.05), this.audioCtx.currentTime);
      g.gain.exponentialRampToValueAtTime(0.0001, this.audioCtx.currentTime + dur);
      osc.connect(g);
      g.connect(this.audioCtx.destination);
      osc.start();
      osc.stop(this.audioCtx.currentTime + dur);
    } catch (_) {}
  },

  axialToPix: function(q, r, s) {
    const sz = s.world.hexSize || 34, ox = s.world.originX || 400, oy = s.world.originY || 310;
    return { x: sz * Math.sqrt(3) * (q + r / 2) + ox, y: sz * 1.5 * r + oy };
  },

  update: function(dt, state, engine) {
    if (state.paused) return;
    const w = state.world;
    const squad = (state.player && state.player.squad) || [];
    const selId = state.player ? state.player.selectedStudentId : 0;
    const self = this;

    squad.forEach(function(u) {
      const prev = self.prevPositions[u.id] || { q: u.q, r: u.r };
      if (prev.q !== u.q || prev.r !== u.r) {
        const tobi = w.tobiIshiHexes.find(function(t) { return t.q === u.q && t.r === u.r && t.ricochetActive; });
        if (tobi && tobi.mossIntegrity > 0) {
          u.leapVelocity = 1.8;
          u.ap = Math.min(u.maxAp || 3, (u.ap || 0) + 1);
          tobi.mossIntegrity = Math.max(0, tobi.mossIntegrity - 20);
          if (tobi.mossIntegrity <= 0) {
            tobi.ricochetActive = false;
            for (let i = 0; i < 6; i++) {
              const ppos = self.axialToPix(u.q, u.r, state);
              (w.particles || (w.particles = [])).push({
                x: ppos.x, y: ppos.y, vx: (Math.random() - 0.5) * 40, vy: (Math.random() - 0.5) * 40,
                l: 0.8, maxL: 0.8, c: "#528c4e", alpha: 0.8, theta: 0, dTheta: 0.05
              });
            }
          }
          (w.floatingTexts || (w.floatingTexts = [])).push({ x: u.x || 400, y: (u.y || 300) - 18, t: "MOSS RICOCHET +1", c: "#528c4e", l: 0.9 });
          self.playChime(587.33, 0.22, "sine", 0.04);
        }
        self.prevPositions[u.id] = { q: u.q, r: u.r };
      }

      if (u.isSliding) {
        u.slideT = Math.min(1, (u.slideT || 0) + dt * 4.5);
        if (u.slideT >= 1) {
          u.isSliding = false;
          u.slideT = 0;
        }
      }
    });

    const activeU = squad.find(function(s) { return s.id === selId; });
    const pointerClicked = state.pointer && state.pointer.clicked;
    if (activeU && pointerClicked && !this.prevPointerClicked && state.keys && (state.keys.action || state.keys.shift)) {
      if ((activeU.ap || 0) >= 1) {
        activeU.ap -= 1;
        activeU.isSliding = true;
        activeU.slideT = 0;
        const targetQ = state.pointer.hexTarget ? state.pointer.hexTarget.q : activeU.q + 1;
        const targetR = state.pointer.hexTarget ? state.pointer.hexTarget.r : activeU.r;
        const dq = Math.sign(targetQ - activeU.q), dr = Math.sign(targetR - activeU.r);
        const path = [{ q: activeU.q + dq, r: activeU.r + dr }, { q: activeU.q + dq * 2, r: activeU.r + dr * 2 }];
        
        path.forEach(function(cell) {
          w.rivalMists = (w.rivalMists || []).filter(function(m) { return !(m.q === cell.q && m.r === cell.r); });
          if (w.hexGrid && w.hexGrid[cell.q] && w.hexGrid[cell.q][cell.r]) {
            if (w.hexGrid[cell.q][cell.r].tatamiState === "overheated") {
              w.hexGrid[cell.q][cell.r].tatamiState = "tempered";
            }
          }
        });
        (w.judges || []).forEach(function(j) {
          if (Math.max(Math.abs(j.q), Math.abs(j.r), Math.abs(-j.q - j.r)) >= 3) {
            j.anticipation = Math.max(0, (j.anticipation || 100) - 5);
          }
        });
        activeU.q += dq * 2;
        activeU.r += dr * 2;
        (w.floatingTexts || (w.floatingTexts = [])).push({ x: activeU.x || 400, y: (activeU.y || 300) - 20, t: "CHAKIN VAPOR STRIDE", c: "#faf4e4", l: 0.8 });
        self.playChime(880, 0.18, "triangle", 0.04);
      }
    }
    this.prevPointerClicked = !!pointerClicked;
  },

  renderWorldFloor: function(ctx, state, engine) {
    const w = state.world;
    if (!w || !w.tobiIshiHexes) return;
    const sz = w.hexSize || 34;
    w.tobiIshiHexes.forEach(function(t) {
      const p = { x: sz * Math.sqrt(3) * (t.q + t.r / 2) + (w.originX || 400), y: sz * 1.5 * t.r + (w.originY || 310) };
      ctx.save();
      ctx.beginPath();
      ctx.arc(p.x, p.y, sz * 0.55, 0, Math.PI * 2);
      ctx.fillStyle = t.ricochetActive ? "#8c7a56" : "#6e4e37";
      ctx.fill();
      ctx.lineWidth = 2.5;
      ctx.strokeStyle = t.ricochetActive ? "#528c4e" : "#1e1b18";
      ctx.stroke();
      if (t.mossIntegrity > 0) {
        ctx.beginPath();
        ctx.arc(p.x - 4, p.y - 3, (sz * 0.3) * (t.mossIntegrity / 100), 0, Math.PI * 2);
        ctx.fillStyle = "#528c4e";
        ctx.globalAlpha = 0.75;
        ctx.fill();
      }
      ctx.restore();
    });
  },

  renderEntities: function(ctx, state, engine) {
    const squad = (state.player && state.player.squad) || [];
    squad.forEach(function(u) {
      if (u.isSliding) {
        ctx.save();
        ctx.strokeStyle = "#faf4e4";
        ctx.lineWidth = 3;
        ctx.globalAlpha = Math.max(0, 0.85 * (1 - (u.slideT || 0)));
        ctx.beginPath();
        ctx.arc(u.x || 400, u.y || 300, 26 + (u.slideT || 0) * 18, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
      }
    });
  },

  renderForeground: function(ctx, state, engine) {
    const w = state.world;
    if (!w || !w.activeTeacups) return;
    const time = state.world.time || 0;
    const sz = w.hexSize || 34;
    w.activeTeacups.forEach(function(cup) {
      const p = { x: sz * Math.sqrt(3) * (cup.q + cup.r / 2) + (w.originX || 400), y: sz * 1.5 * cup.r + (w.originY || 310) };
      const col = cup.flavor === "MATCHA" ? "#528c4e" : (cup.flavor === "SENCHA" ? "#e07a3d" : "#f0a3b5");
      const alpha = 0.55 * (cup.resonanceRatio || 1);
      ctx.save();
      ctx.strokeStyle = col;
      ctx.lineWidth = 3;
      ctx.globalAlpha = alpha;
      ctx.beginPath();
      const wave = Math.sin(time * 2 + (cup.steepOffset || 0));
      ctx.moveTo(p.x, p.y - 8);
      ctx.quadraticCurveTo(p.x + wave * 14, p.y - 24, p.x - wave * 10, p.y - 42);
      ctx.quadraticCurveTo(p.x + wave * 16, p.y - 58, p.x, p.y - 74);
      ctx.stroke();
      ctx.restore();
    });
  },

  renderHUD: function(ctx, state, engine) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.save();
    ctx.fillStyle = "#faf4e4";
    ctx.fillRect(0, 0, 800, 36);
    ctx.fillStyle = "#1e1b18";
    ctx.font = "bold 13px monospace";
    ctx.textAlign = "left";
    const turnStr = "TURN: " + ((state.stats && state.stats.turn) || 1) + "/" + ((state.stats && state.stats.maxTurns) || 12);
    const scoreStr = "HARMONY: " + Math.floor((state.stats && state.stats.harmony) || 0);
    const serenStr = "SERENITY: " + Math.floor((state.stats && state.stats.serenity) || 0);
    const actStr = "ACTION: CHAKIN";
    ctx.fillText(turnStr, 12, 23, 110);
    ctx.fillText(scoreStr, 180, 23, 120);
    ctx.fillText(serenStr, 370, 23, 120);
    ctx.fillText(actStr, 560, 23, 110);
    ctx.fillStyle = "#528c4e";
    ctx.fillRect(710, 8, 76, 20);
    ctx.fillStyle = "#faf4e4";
    ctx.font = "bold 10px monospace";
    ctx.fillText("CHADO v0.9", 716, 22, 64);
    ctx.restore();
  }
});
