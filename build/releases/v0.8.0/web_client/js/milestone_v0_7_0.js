// Cohesive Milestone Plugin: v0.7.0
// Cohesive Milestone Plugin: v0.7.0 - Tokonoma Scroll Alcove, Sōzu Fountain & Incense Ribbon Weaving
window.StudioEngine.registerModule("Milestone_v0_7_0", {
  init: function(state, engine) {
    state.world = state.world || {};
    state.world.particles = state.world.particles || [];
    state.world.floatingTexts = state.world.floatingTexts || [];
    state.world.tokonoma = state.world.tokonoma || { q: -3, r: 0, season: 0, auraLanes: [], cycleTimer: 0 };
    state.world.sozu = state.world.sozu || { q: 2, r: -2, fillLevel: 0, maxFill: 2, clackAngle: 0, splashFan: [] };
    state.world.incenseTrails = state.world.incenseTrails || [];
    state.world.hearthEmbers = state.world.hearthEmbers || [{ q: 0, r: 0, active: true }];

    this.prevSquadPositions = {};
    if (state.player && state.player.squad) {
      state.player.squad.forEach(function(s) {
        s.tempStats = s.tempStats || { steepBonus: 0, poiseBonus: 0 };
        s.ribbonAngle = 0;
      });
    }
    this.prevTurn = state.stats ? state.stats.turn : 1;
    this.audioCtx = null;
  },

  axialToPixel: function(q, r, s) {
    const sz = s.world.hexSize || 34, ox = s.world.originX || 400, oy = s.world.originY || 310;
    return { x: sz * Math.sqrt(3) * (q + r / 2) + ox, y: sz * 1.5 * r + oy };
  },

  playHarmonic: function(f, dur, gVal, type) {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!this.audioCtx && AC) this.audioCtx = new AC();
      if (!this.audioCtx) return;
      const osc = this.audioCtx.createOscillator(), g = this.audioCtx.createGain();
      osc.type = type || "sine";
      osc.frequency.setValueAtTime(f, this.audioCtx.currentTime);
      g.gain.setValueAtTime(Math.min(gVal || 0.04, 0.05), this.audioCtx.currentTime);
      g.gain.exponentialRampToValueAtTime(0.0001, this.audioCtx.currentTime + dur);
      osc.connect(g); g.connect(this.audioCtx.destination);
      osc.start(); osc.stop(this.audioCtx.currentTime + dur);
    } catch (_) {}
  },

  cycleTokonoma: function(state) {
    const t = state.world.tokonoma;
    t.season = (t.season + 1) % 4;
    t.cycleTimer = 1.0;
    const dirs = [{ dq: 1, dr: 0 }, { dq: 1, dr: -1 }, { dq: 0, dr: 1 }];
    t.auraLanes = dirs.map(function(d) {
      const lane = [];
      for (let step = 1; step <= 3; step++) lane.push({ q: t.q + d.dq * step, r: t.r + d.dr * step });
      return lane;
    });

    const isWarm = t.season < 2; // 0: Spring, 1: Summer
    const hues = [340, 110, 25, 200];
    const seasonHue = hues[t.season];

    if (state.player && state.player.squad) {
      state.player.squad.forEach(function(s) {
        s.tempStats = s.tempStats || { steepBonus: 0, poiseBonus: 0 };
        const inAura = t.auraLanes.some(function(lane) { return lane.some(function(h) { return h.q === s.q && h.r === s.r; }); });
        if (inAura) {
          s.tempStats.steepBonus = isWarm ? 2 : 0;
          s.tempStats.poiseBonus = !isWarm ? 2 : 0;
        } else {
          s.tempStats.steepBonus = 0;
          s.tempStats.poiseBonus = 0;
        }
      });
    }

    t.auraLanes.forEach(function(lane) {
      lane.forEach(function(h) {
        const p = this.axialToPixel(h.q, h.r, state);
        for (let i = 0; i < 8; i++) {
          const theta = Math.random() * Math.PI * 2;
          const spd = 20 + Math.random() * 30;
          (state.world.particles || (state.world.particles = [])).push({
            x: p.x, y: p.y,
            vx: Math.cos(theta) * spd, vy: Math.sin(theta) * spd,
            theta: theta, dTheta: 0.05,
            c: "hsl(" + seasonHue + ", 75%, 65%)",
            alpha: 0.9, l: 45, maxL: 45
          });
        }
      }, this);
    }, this);
    this.playHarmonic(isWarm ? 440 : 330, 0.45, 0.04, "triangle");
  },

  triggerSozuClack: function(state) {
    const s = state.world.sozu;
    s.clackAngle = 0.45;
    s.fillLevel = 0;
    const fanDirs = [{ dq: -1, dr: 0 }, { dq: -1, dr: 1 }, { dq: 0, dr: -1 }];
    s.splashFan = fanDirs.map(function(d) { return { q: s.q + d.dq, r: s.r + d.dr, dq: d.dq, dr: d.dr }; });

    const applyKnockback = function(entity) {
      s.splashFan.forEach(function(f) {
        if (entity.q === f.q && entity.r === f.r) {
          entity.q = Math.max(-3, Math.min(3, entity.q + f.dq));
          entity.r = Math.max(-3, Math.min(3, entity.r + f.dr));
          state.world.cameraShake = Math.max(state.world.cameraShake || 0, 4);
        }
      });
    };

    if (state.player && state.player.squad) state.player.squad.forEach(applyKnockback);
    if (state.world.rivals) state.world.rivals.forEach(applyKnockback);

    if (state.world.hearthEmbers) {
      state.world.hearthEmbers.forEach(function(ember) {
        if (!ember.active) return;
        const hit = s.splashFan.some(function(f) { return f.q === ember.q && f.r === ember.r; });
        if (hit) {
          ember.active = false;
          const pos = this.axialToPixel(ember.q, ember.r, state);
          for (let i = 0; i < 16; i++) {
            (state.world.particles || (state.world.particles = [])).push({
              x: pos.x + (Math.random() - 0.5) * 20,
              y: pos.y + (Math.random() - 0.5) * 20,
              vx: (Math.random() - 0.5) * 15,
              vy: -1.2 * 30 - Math.random() * 20,
              c: "rgba(220, 235, 230, 0.7)",
              alpha: 0.8, l: 50, maxL: 50
            });
          }
        }
      }, this);
    }
    this.playHarmonic(110, 0.5, 0.05, "sine");
  },

  update: function(dt, state, engine) {
    if (state.paused) return;
    const w = state.world, t = w.tokonoma, sozu = w.sozu;

    if (state.stats && state.stats.turn !== this.prevTurn) {
      this.prevTurn = state.stats.turn;
      sozu.fillLevel++;
      if (sozu.fillLevel >= sozu.maxFill) this.triggerSozuClack(state);
    }

    if (sozu.clackAngle > 0) sozu.clackAngle = Math.max(0, sozu.clackAngle - dt * 1.5);
    if (t.cycleTimer > 0) t.cycleTimer = Math.max(0, t.cycleTimer - dt);

    // Track student movements to weave incense trails
    if (state.player && state.player.squad) {
      state.player.squad.forEach(function(s) {
        const last = this.prevSquadPositions[s.id];
        if (last && (last.q !== s.q || last.r !== s.r)) {
          const fromPos = this.axialToPixel(last.q, last.r, state);
          const toPos = this.axialToPixel(s.q, s.r, state);
          (w.incenseTrails || (w.incenseTrails = [])).push({
            points: [fromPos, { x: (fromPos.x + toPos.x) / 2 + (Math.random() - 0.5) * 16, y: (fromPos.y + toPos.y) / 2 + (Math.random() - 0.5) * 16 }, toPos],
            lifetime: 120, maxLife: 120, scentType: s.ribbon || "#528c4e"
          });
          if (s.q === t.q && s.r === t.r) this.cycleTokonoma(state);
        }
        this.prevSquadPositions[s.id] = { q: s.q, r: s.r };

        // Cloth physics simulation for uniform ribbon flutter
        const gustX = (w.draftLanes && w.draftLanes[0]) ? w.draftLanes[0].direction.x * 20 : 0;
        s.ribbonAngle = Math.sin((state.stats ? state.stats.tick || 0 : 0) * 0.1 + s.id) * 0.35 + gustX * 0.02;
      }, this);
    }

    // Incense trails update & draft deflection
    for (let i = w.incenseTrails.length - 1; i >= 0; i--) {
      const tr = w.incenseTrails[i];
      tr.lifetime -= dt * 60;
      if (tr.lifetime <= 0) { w.incenseTrails.splice(i, 1); continue; }

      if (w.draftLanes) {
        w.draftLanes.forEach(function(draft) {
          tr.points[1].x += draft.direction.x * dt * 8;
          tr.points[1].y += draft.direction.y * dt * 8;
          draft.direction.x *= 0.98;
          draft.direction.y *= 0.98;
        });
      }
    }

    // Particle vortex & buoyancy updates
    for (let j = w.particles.length - 1; j >= 0; j--) {
      const p = w.particles[j];
      if (p.dTheta) {
        p.theta += p.dTheta;
        p.x += Math.cos(p.theta) * 0.8 + p.vx * dt;
        p.y += Math.sin(p.theta) * 0.8 + p.vy * dt;
        p.alpha -= dt * 0.6;
      }
    }
  },

  renderWorldFloor: function(ctx, state, engine) {
    const t = state.world.tokonoma, sozu = state.world.sozu;
    const tPos = this.axialToPixel(t.q, t.r, state);
    const seasonColors = ["rgba(240,163,181,0.22)", "rgba(82,140,78,0.22)", "rgba(224,122,61,0.22)", "rgba(160,195,210,0.22)"];

    // 1. Tokonoma Alcove Wall & Radiant Aura Lanes
    ctx.save();
    t.auraLanes.forEach(function(lane) {
      lane.forEach(function(h) {
        const lp = this.axialToPixel(h.q, h.r, state);
        ctx.beginPath();
        ctx.arc(lp.x, lp.y, (state.world.hexSize || 34) * 0.75, 0, Math.PI * 2);
        ctx.fillStyle = seasonColors[t.season];
        ctx.fill();
      }, this);
    }, this);

    // Render Tokonoma Parchment Hanging Scroll
    ctx.translate(tPos.x, tPos.y);
    ctx.fillStyle = "#1e1b18";
    ctx.fillRect(-18, -26, 36, 52);
    ctx.fillStyle = "#faf4e4";
    ctx.fillRect(-14, -22, 28, 44);
    ctx.fillStyle = ["#f0a3b5", "#528c4e", "#c84b31", "#5a7d9a"][t.season];
    ctx.beginPath();
    ctx.arc(0, -6, 8, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#8c7a56";
    ctx.lineWidth = 2;
    ctx.strokeRect(-18, -26, 36, 52);
    ctx.restore();

    // 2. Sōzu Kinetic Water Fountain
    const sPos = this.axialToPixel(sozu.q, sozu.r, state);
    ctx.save();
    ctx.translate(sPos.x, sPos.y);
    ctx.fillStyle = "#4a5340";
    ctx.beginPath(); ctx.arc(0, 4, 16, 0, Math.PI * 2); ctx.fill();
    ctx.rotate(sozu.clackAngle);
    ctx.fillStyle = "#7c8c5c";
    ctx.fillRect(-6, -20, 12, 38);
    ctx.fillStyle = "#2d3822";
    ctx.fillRect(-4, -20, 8, 6);
    if (sozu.fillLevel > 0) {
      ctx.fillStyle = "rgba(130, 200, 229, 0.8)";
      ctx.fillRect(-3, -18, 6, 8);
    }
    ctx.restore();
  },

  renderEntities: function(ctx, state, engine) {
    const w = state.world;

    // 1. Incense Smoke Ribbon Bezier Trails
    if (w.incenseTrails && w.incenseTrails.length > 0) {
      ctx.save();
      w.incenseTrails.forEach(function(tr) {
        const alpha = Math.max(0, tr.lifetime / tr.maxLife);
        ctx.beginPath();
        ctx.moveTo(tr.points[0].x, tr.points[0].y);
        ctx.quadraticCurveTo(tr.points[1].x, tr.points[1].y, tr.points[2].x, tr.points[2].y);
        ctx.strokeStyle = tr.scentType;
        ctx.globalAlpha = alpha * 0.45;
        ctx.lineWidth = 7;
        ctx.lineCap = "round";
        ctx.stroke();
      });
      ctx.restore();
    }

    // 2. Student fluttering uniform ribbon flourishes
    if (state.player && state.player.squad) {
      ctx.save();
      state.player.squad.forEach(function(s) {
        const pos = this.axialToPixel(s.q, s.r, state);
        ctx.save();
        ctx.translate(pos.x, pos.y);
        ctx.rotate(s.ribbonAngle || 0);
        ctx.fillStyle = s.ribbon || "#c84b31";
        ctx.beginPath();
        ctx.moveTo(4, 2);
        ctx.quadraticCurveTo(14, 8, 16, 18);
        ctx.lineTo(10, 16);
        ctx.closePath();
        ctx.fill();
        ctx.restore();
      }, this);
      ctx.restore();
    }
  }
});
