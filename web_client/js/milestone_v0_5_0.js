// Cohesive Milestone Plugin: v0.5.0
// Cohesive Milestone Plugin: v0.5.0 - Chado Tactics: Kintsugi Anticipation, Steam Convection & Shishi-Odoshi Water Shockwaves
window.StudioEngine.registerModule("Milestone_v0_5_0", {
  init: function(state, engine) {
    state.world = state.world || {};
    state.world.aromaHexes = state.world.aromaHexes || {};
    state.world.steamPaths = state.world.steamPaths || [];
    state.world.draftChills = state.world.draftChills || {};
    state.world.dampTatami = state.world.dampTatami || {};
    state.world.activeIncense = state.world.activeIncense || "matcha";
    state.world.fixtures = state.world.fixtures || [
      { id: 201, q: -2, r: 2, facingDir: { q: 1, dr: -1 }, ready: true, fillTimer: 2 },
      { id: 202, q: 2, r: -2, facingDir: { q: -1, dr: 1 }, ready: true, fillTimer: 2 }
    ];
    state.world.judges = state.world.judges || [
      { q: 0, r: -3, anticipation: 75, tea: "MATCHA" },
      { q: 3, r: 0, anticipation: 82, tea: "SENCHA" },
      { q: -3, r: 3, anticipation: 68, tea: "GYOKURO" }
    ];

    if (state.player && Array.isArray(state.player.squad)) {
      state.player.squad.forEach((s, idx) => {
        if (s.thermalDecay === undefined) s.thermalDecay = 0.28 + idx * 0.25;
        if (s.chilled === undefined) s.chilled = false;
      });
    }

    this.prevTurn = state.stats ? state.stats.turn : 1;
    this.prevKeyJump = false;
    this.audioCtx = null;
    this.computeSteamConvection(state);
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
      osc.type = "sine";
      osc.frequency.setValueAtTime(f, this.audioCtx.currentTime);
      g.gain.setValueAtTime(Math.min(0.06, gVal || 0.04), this.audioCtx.currentTime);
      g.gain.exponentialRampToValueAtTime(0.0001, this.audioCtx.currentTime + dur);
      osc.connect(g); g.connect(this.audioCtx.destination);
      osc.start(); osc.stop(this.audioCtx.currentTime + dur);
    } catch (_) {}
  },

  computeSteamConvection: function(state) {
    const aroma = {};
    const queue = [{ q: 0, r: 0, depth: 0 }];
    const visited = { "0,0": true };
    const dirs = [{ q: 1, r: 0 }, { q: 1, r: -1 }, { q: 0, r: -1 }, { q: -1, r: 0 }, { q: -1, r: 1 }, { q: 0, r: 1 }];
    state.world.steamPaths = [];

    while (queue.length > 0) {
      const curr = queue.shift();
      const k = curr.q + "," + curr.r;
      aroma[k] = { intensity: Math.max(0, 1 - curr.depth * 0.28), aromaType: state.world.activeIncense || "matcha" };
      if (state.world.draftChills[k]) state.world.draftChills[k] = 0;

      if (curr.depth < 3) {
        for (let i = 0; i < dirs.length; i++) {
          const nq = curr.q + dirs[i].q, nr = curr.r + dirs[i].r, nk = nq + "," + nr;
          if (Math.max(Math.abs(nq), Math.abs(nr), Math.abs(-nq - nr)) <= 3 && !visited[nk]) {
            visited[nk] = true;
            queue.push({ q: nq, r: nr, depth: curr.depth + 1 });
            (state.world.steamPaths || (state.world.steamPaths = [])).push({ from: { q: curr.q, r: curr.r }, to: { q: nq, r: nr } });
          }
        }
      }
    }
    state.world.aromaHexes = aroma;

    if (state.player && Array.isArray(state.player.squad)) {
      state.player.squad.forEach(stu => {
        const sk = stu.q + "," + stu.r;
        if (aroma[sk]) {
          stu.ap = Math.min(stu.maxAp || 3, (stu.ap || 0) + 1);
          stu.chilled = false;
        }
      });
    }
  },

  strikeShishiOdoshi: function(fixture, state) {
    if (!fixture.ready) return;
    fixture.ready = false;
    fixture.fillTimer = 0;
    this.playHarmonic(140, 0.35, 0.05);

    const dq = fixture.facingDir.q, dr = fixture.facingDir.dr;
    for (let step = 1; step <= 3; step++) {
      const tq = fixture.q + dq * step, tr = fixture.r + dr * step, tk = tq + "," + tr;
      state.world.dampTatami[tk] = 3;

      if (Array.isArray(state.world.rivals)) {
        state.world.rivals.forEach(riv => {
          if (riv.q === tq && riv.r === tr) {
            const nq = riv.q + dq, nr = riv.r + dr;
            if (Math.max(Math.abs(nq), Math.abs(nr), Math.abs(-nq - nr)) <= 3) {
              riv.q = nq; riv.r = nr;
            } else {
              riv.stagger = (riv.stagger || 0) + 2;
              riv.stunnedTurns = 1;
            }
          }
        });
      }
    }
    state.world.cameraShake = Math.max(state.world.cameraShake || 0, 4);
    if (state.world.floatingTexts) {
      const pos = this.axialToPixel(fixture.q, fixture.r, state);
      (state.world.floatingTexts || (state.world.floatingTexts = [])).push({ x: pos.x, y: pos.y - 12, t: "CLACK! WATER SHOCKWAVE", c: "#528c4e", l: 45 });
    }
  },

  update: function(dt, state, engine) {
    if (state.paused) return;
    const curTurn = state.stats ? state.stats.turn : 1;
    if (curTurn !== this.prevTurn) {
      this.prevTurn = curTurn;
      this.computeSteamConvection(state);
      (state.world.fixtures || []).forEach(f => {
        f.fillTimer = (f.fillTimer || 0) + 1;
        if (f.fillTimer >= 2) f.ready = true;
      });
      for (const k in state.world.dampTatami) {
        state.world.dampTatami[k] = Math.max(0, state.world.dampTatami[k] - 1);
        if (state.world.dampTatami[k] <= 0) delete state.world.dampTatami[k];
      }
      (state.world.judges || []).forEach(j => {
        j.anticipation = Math.min(100, Math.max(40, j.anticipation + (Math.sin(curTurn * 1.5 + j.q) > 0 ? 8 : -4)));
      });
    }

    const keyJump = state.keys && (state.keys.jump || state.keys.action);
    if (keyJump && !this.prevKeyJump && state.player && Array.isArray(state.player.squad)) {
      const activeStu = state.player.squad[state.player.selectedStudentId || 0];
      if (activeStu) {
        (state.world.fixtures || []).forEach(f => {
          const dist = Math.max(Math.abs(f.q - activeStu.q), Math.abs(f.r - activeStu.r), Math.abs(-f.q - f.r - (-activeStu.q - activeStu.r)));
          if (dist === 1 && f.ready) this.strikeShishiOdoshi(f, state);
        });
      }
    }
    this.prevKeyJump = !!keyJump;
  },

  renderWorldFloor: function(ctx, state, engine) {
    const t = (state.world.time || 0) * 0.001;
    const aroma = state.world.aromaHexes || {};

    for (const k in aroma) {
      const parts = k.split(",");
      const q = parseInt(parts[0], 10), r = parseInt(parts[1], 10);
      const pos = this.axialToPixel(q, r, state);
      const intensity = aroma[k].intensity;
      const alpha = intensity * (0.35 + 0.18 * Math.sin(t * 3 + q * 0.5 + r * 0.3));

      ctx.save();
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, 22 * intensity + 4 * Math.sin(t * 2 + q), 0, Math.PI * 2);
      ctx.strokeStyle = "#528c4e";
      ctx.lineWidth = 2.2;
      ctx.globalAlpha = Math.min(0.85, Math.max(0, alpha));
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(pos.x, pos.y, 14 * intensity + 2 * Math.cos(t * 2.5), 0, Math.PI * 1.5);
      ctx.strokeStyle = "#c7bc8a";
      ctx.lineWidth = 1.2;
      ctx.stroke();
      ctx.restore();
    }

    const damp = state.world.dampTatami || {};
    for (const dk in damp) {
      const dpts = dk.split(",");
      const dq = parseInt(dpts[0], 10), dr = parseInt(dpts[1], 10);
      const dpos = this.axialToPixel(dq, dr, state);
      ctx.save();
      ctx.fillStyle = "rgba(82, 140, 78, 0.18)";
      ctx.beginPath();
      ctx.arc(dpos.x, dpos.y, 18, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    (state.world.judges || []).forEach(j => {
      if (j.anticipation > 70) {
        const jpos = this.axialToPixel(j.q, j.r, state);
        ctx.save();
        ctx.translate(jpos.x, jpos.y);
        ctx.strokeStyle = "#d4af37";
        ctx.lineWidth = 1.6;
        ctx.globalAlpha = 0.5 + 0.35 * Math.sin(t * 4);
        for (let i = 0; i < 12; i++) {
          const ang = (i * Math.PI) / 6 + t * 0.4;
          ctx.beginPath();
          ctx.moveTo(Math.cos(ang) * 18, Math.sin(ang) * 18);
          ctx.lineTo(Math.cos(ang) * 27, Math.sin(ang) * 27);
          ctx.stroke();
        }
        ctx.restore();
      }
    });

    (state.world.fixtures || []).forEach(f => {
      const fpos = this.axialToPixel(f.q, f.r, state);
      ctx.save();
      ctx.translate(fpos.x, fpos.y);
      ctx.fillStyle = "#6e4e37";
      ctx.fillRect(-6, -14, 12, 28);
      ctx.strokeStyle = f.ready ? "#528c4e" : "#8c7a56";
      ctx.lineWidth = 2.5;
      ctx.strokeRect(-6, -14, 12, 28);
      ctx.fillStyle = f.ready ? "#528c4e" : "#c84b31";
      ctx.beginPath();
      ctx.arc(0, 0, 4, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    });
  },

  renderEntities: function(ctx, state, engine) {
    if (!state.player || !Array.isArray(state.player.squad)) return;
    const t = (state.world.time || 0) * 0.001;

    state.player.squad.forEach((stu, sidx) => {
      if ((stu.thermalDecay || 1) < 0.35) {
        const spos = this.axialToPixel(stu.q, stu.r, state);
        ctx.save();
        ctx.translate(spos.x, spos.y);
        ctx.strokeStyle = "#d4af37";
        ctx.lineWidth = 1.4;
        ctx.globalAlpha = 0.8 + 0.2 * Math.sin(t * 5 + sidx);

        const seed = sidx * 1.7;
        ctx.beginPath();
        ctx.moveTo(-8 + Math.cos(seed) * 2, -10);
        ctx.lineTo(-2 + Math.sin(seed) * 3, -2);
        ctx.lineTo(6, 4 + Math.cos(seed) * 3);
        ctx.stroke();

        ctx.strokeStyle = "#e07a3d";
        ctx.beginPath();
        ctx.moveTo(0, -6);
        ctx.lineTo(5 + Math.sin(seed), -10);
        ctx.stroke();
        ctx.restore();
      }
    });
  }
});
