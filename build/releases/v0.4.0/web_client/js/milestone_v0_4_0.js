// Cohesive Milestone Plugin: v0.4.0
// Cohesive Milestone Plugin: v0.4.0 - Chado Tactics: Bamboo Intrusion, Ceramic Glaze Auras & Garden Breeze
window.StudioEngine.registerModule("Milestone_v0_4_0", {
  init: function(state, engine) {
    state.world = state.world || {};
    state.world.particles = state.world.particles || [];
    state.world.floatingTexts = state.world.floatingTexts || [];
    state.world.bambooScreens = state.world.bambooScreens || [
      { id: 101, q: 0, r: -1, hp: 1, toppled: false },
      { id: 102, q: -1, r: 2, hp: 1, toppled: false },
      { id: 103, q: 2, r: 0, hp: 1, toppled: false }
    ];
    state.world.breezeVectors = state.world.breezeVectors || [
      { q: -2, r: 0, dq: 1, dr: 0, lifetime: 8, strength: 1.2 },
      { q: -1, r: -1, dq: 1, dr: 0, lifetime: 8, strength: 1.2 },
      { q: 0, r: -2, dq: 0, dr: 1, lifetime: 6, strength: 1.0 }
    ];
    state.world.wagashiPlatters = state.world.wagashiPlatters || [
      { id: 1, q: -2, r: 0, type: "sakura_mochi", aroma: 3 }
    ];
    state.stats = state.stats || {};
    state.stats.wa = state.stats.wa || 20;

    if (state.player && Array.isArray(state.player.squad)) {
      state.player.squad.forEach((stu, idx) => {
        if (stu.steepHeat === undefined) {
          stu.steepHeat = idx === 0 ? 0.85 : idx === 1 ? 0.55 : 0.25;
        }
        stu.prevQ = stu.q;
        stu.prevR = stu.r;
      });
    }

    this.prevKeyAction = false;
    this.prevTurn = state.stats.turn || 1;
    this.audioCtx = null;
  },

  axialToPixel: function(q, r, s) {
    const sz = s.world.hexSize || 34;
    const ox = s.world.originX || 400;
    const oy = s.world.originY || 310;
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

  update: function(dt, state, engine) {
    if (state.paused) return;
    const w = state.world;
    w.time = (w.time || 0) + dt;

    // Turn upkeep: Garden Breeze movement for platters & decay
    if (state.stats && state.stats.turn !== this.prevTurn) {
      this.prevTurn = state.stats.turn;
      w.breezeVectors.forEach(bv => {
        (w.wagashiPlatters || []).forEach(platter => {
          if (platter.q === bv.q && platter.r === bv.r) {
            platter.q += bv.dq;
            platter.r += bv.dr;
            (w.floatingTexts || (w.floatingTexts = [])).push({ x: platter.q, y: platter.r, t: "🍃 Gust Slide", c: "#f0a3b5", l: 1.0 });
          }
        });
        bv.lifetime = Math.max(0, bv.lifetime - 1);
      });
      w.breezeVectors = w.breezeVectors.filter(b => b.lifetime > 0);
    }

    // Squad breeze acceleration: Entering aligned breeze refunds 1 AP
    const squad = (state.player && state.player.squad) || [];
    squad.forEach(stu => {
      if (stu.prevQ !== undefined && (stu.prevQ !== stu.q || stu.prevR !== stu.r)) {
        const dq = stu.q - stu.prevQ, dr = stu.r - stu.prevR;
        const bMatch = (w.breezeVectors || []).find(b => b.q === stu.q && b.r === stu.r && b.dq === dq && b.dr === dr);
        if (bMatch && stu.ap < stu.maxAp) {
          stu.ap = Math.min(stu.maxAp, stu.ap + 1);
          (w.floatingTexts || (w.floatingTexts = [])).push({ x: stu.x, y: stu.y - 18, t: "🌸 Wind Glide +1 AP", c: "#528c4e", l: 0.9 });
          this.playHarmonic(659.25, 0.28, 0.04);
        }
        stu.prevQ = stu.q;
        stu.prevR = stu.r;
      }
    });

    // Chashaku whisk topple on bamboo screens (SPACE / ENTER / Action key)
    const actPressed = !!(state.keys && (state.keys.action || state.keys.jump));
    if (actPressed && !this.prevKeyAction && squad.length > 0) {
      const activeStu = squad[state.player.selectedStudentId || 0] || squad[0];
      if (activeStu && activeStu.ap >= 1) {
        const targetScreen = (w.bambooScreens || []).find(bs => {
          if (bs.toppled) return false;
          const dist = (Math.abs(activeStu.q - bs.q) + Math.abs(activeStu.q + activeStu.r - (bs.q + bs.r)) + Math.abs(activeStu.r - bs.r)) / 2;
          return dist <= 1;
        });

        if (targetScreen) {
          activeStu.ap -= 1;
          targetScreen.toppled = true;
          state.stats.wa = (state.stats.wa || 0) + 5;
          w.cameraShake = Math.min(1.0, (w.cameraShake || 0) + 0.15);
          const p = this.axialToPixel(targetScreen.q, targetScreen.r, state);
          for (let i = 0; i < 12; i++) {
            const ang = Math.random() * Math.PI * 2, spd = 40 + Math.random() * 80;
            (w.particles || (w.particles = [])).push({
              x: p.x, y: p.y, vx: Math.cos(ang) * spd, vy: Math.sin(ang) * spd - 20,
              c: i % 2 === 0 ? "#8c7a56" : "#c7bc8a", l: 0.75
            });
          }
          (w.floatingTexts || (w.floatingTexts = [])).push({ x: p.x, y: p.y - 12, t: "🎋 Tatami Bridge (+5 Wa)", c: "#e07a3d", l: 1.1 });
          this.playHarmonic(146.83, 0.35, 0.05); // Warm sub-bass thud
        }
      }
    }
    this.prevKeyAction = actPressed;

    // Ambient blossom petal drift along breeze vectors
    if (Math.random() < 0.22 && (w.breezeVectors || []).length > 0) {
      const bv = w.breezeVectors[Math.floor(Math.random() * w.breezeVectors.length)];
      const bp = this.axialToPixel(bv.q, bv.r, state);
      (w.particles || (w.particles = [])).push({
        x: bp.x + (Math.random() - 0.5) * 24, y: bp.y + (Math.random() - 0.5) * 24,
        vx: bv.dq * 45 + (Math.random() - 0.5) * 12, vy: bv.dr * 45 - 10 + Math.random() * 8,
        c: "#f0a3b5", l: 0.95, alpha: 0.85
      });
    }
  },

  renderWorldFloor: function(ctx, state, engine) {
    const w = state.world;
    if (!w) return;

    // Render Garden Breeze pathways on hex floor
    (w.breezeVectors || []).forEach(bv => {
      const p = this.axialToPixel(bv.q, bv.r, state);
      ctx.save();
      ctx.translate(p.x, p.y);
      const angle = Math.atan2(bv.dr * 1.5, bv.dq * Math.sqrt(3));
      ctx.rotate(angle);
      ctx.strokeStyle = "rgba(240, 163, 181, 0.45)";
      ctx.lineWidth = 2.5;
      ctx.setLineDash([6, 4]);
      ctx.beginPath();
      ctx.moveTo(-16, 0);
      ctx.lineTo(16, 0);
      ctx.stroke();
      ctx.fillStyle = "#f0a3b5";
      ctx.beginPath();
      ctx.moveTo(18, 0);
      ctx.lineTo(12, -4);
      ctx.lineTo(12, 4);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    });

    // Render Wagashi platters
    (w.wagashiPlatters || []).forEach(wp => {
      const p = this.axialToPixel(wp.q, wp.r, state);
      ctx.fillStyle = "#8c7a56";
      ctx.beginPath();
      ctx.arc(p.x, p.y + 4, 10, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#faf4e4";
      ctx.beginPath();
      ctx.arc(p.x, p.y + 2, 8, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#f0a3b5";
      ctx.beginPath();
      ctx.arc(p.x, p.y + 2, 4.5, 0, Math.PI * 2);
      ctx.fill();
    });

    // Render Bamboo Screens (Standing upright or toppled bridge)
    (w.bambooScreens || []).forEach(bs => {
      const p = this.axialToPixel(bs.q, bs.r, state);
      ctx.save();
      if (bs.toppled) {
        // Flat woven bamboo bridge
        ctx.fillStyle = "rgba(140, 122, 86, 0.85)";
        ctx.strokeStyle = "#1e1b18";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.rect(p.x - 18, p.y - 10, 36, 20);
        ctx.fill();
        ctx.stroke();
        ctx.strokeStyle = "#c7bc8a";
        for (let lx = -14; lx <= 14; lx += 6) {
          ctx.beginPath();
          ctx.moveTo(p.x + lx, p.y - 10);
          ctx.lineTo(p.x + lx, p.y + 10);
          ctx.stroke();
        }
      } else {
        // Standing bamboo screen barrier
        ctx.fillStyle = "#8c7a56";
        ctx.strokeStyle = "#1e1b18";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.rect(p.x - 14, p.y - 24, 28, 26);
        ctx.fill();
        ctx.stroke();
        ctx.strokeStyle = "#528c4e";
        ctx.lineWidth = 2;
        for (let bx = -10; bx <= 10; bx += 5) {
          ctx.beginPath();
          ctx.moveTo(p.x + bx, p.y - 24);
          ctx.lineTo(p.x + bx, p.y + 2);
          ctx.stroke();
        }
        // Small warning glyph
        ctx.fillStyle = "#c84b31";
        ctx.beginPath();
        ctx.arc(p.x, p.y - 11, 2.5, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    });
  },

  renderEntities: function(ctx, state, engine) {
    const squad = (state.player && state.player.squad) || [];
    const t = (state.world && state.world.time) || 0;

    squad.forEach((stu, idx) => {
      const p = { x: stu.x, y: stu.y };
      const heat = stu.steepHeat !== undefined ? stu.steepHeat : 0.6;
      ctx.save();

      // Diegetic Glaze Rings: Frosty Grey (<0.3), Kintsugi Crackle (0.4-0.7), Rising Steam (>0.7)
      if (heat < 0.3) {
        ctx.strokeStyle = "#c7bc8a";
        ctx.lineWidth = 2.2;
        ctx.beginPath();
        ctx.arc(p.x, p.y + 14, 11, 0, Math.PI * 2);
        ctx.stroke();
      } else if (heat > 0.7) {
        // High steep: Upward sine-modulated steam splines using Asset helper or procedural arcs
        const steamPts = [];
        for (let sy = 0; sy <= 20; sy += 4) {
          const sx = p.x + Math.sin(t * 3.5 + sy * 0.4 + idx) * 4.5;
          steamPts.push({ x: sx, y: p.y - 12 - sy });
        }
        ctx.strokeStyle = "rgba(250, 244, 228, 0.75)";
        ctx.lineWidth = 2.0;
        ctx.beginPath();
        steamPts.forEach((pt, i) => (i === 0 ? ctx.moveTo(pt.x, pt.y) : ctx.lineTo(pt.x, pt.y)));
        ctx.stroke();

        ctx.strokeStyle = "#e07a3d";
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        ctx.arc(p.x, p.y + 14, 11, 0, Math.PI * 2);
        ctx.stroke();
      } else {
        // Optimal steep: Golden Kintsugi crackle seams radiating along rim
        ctx.strokeStyle = "#e07a3d";
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.arc(p.x, p.y + 14, 11, 0, Math.PI * 2);
        ctx.stroke();

        ctx.strokeStyle = "#c84b31";
        ctx.lineWidth = 1.3;
        for (let k = 0; k < 3; k++) {
          const ang = (k * Math.PI * 2) / 3 + t * 0.5;
          ctx.beginPath();
          ctx.moveTo(p.x + Math.cos(ang) * 6, p.y + 14 + Math.sin(ang) * 6);
          ctx.lineTo(p.x + Math.cos(ang + 0.3) * 11, p.y + 14 + Math.sin(ang + 0.3) * 11);
          ctx.stroke();
        }
      }

      // Concentric Hex Selection Ring if active
      if (idx === (state.player.selectedStudentId || 0)) {
        ctx.strokeStyle = "#528c4e";
        ctx.lineWidth = 1.8;
        ctx.beginPath();
        for (let a = 0; a < 6; a++) {
          const hAngle = (Math.PI / 3) * a;
          const hx = p.x + 22 * Math.cos(hAngle);
          const hy = p.y + 22 * Math.sin(hAngle);
          if (a === 0) ctx.moveTo(hx, hy);
          else ctx.lineTo(hx, hy);
        }
        ctx.closePath();
        ctx.stroke();
      }
      ctx.restore();
    });
  },

  renderHUD: function(ctx, state, engine) {
    // Single consolidated top status ribbon clamped strictly inside x: 0..792
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.textAlign = "right";
    ctx.font = "bold 11px sans-serif";
    ctx.fillStyle = "#faf4e4";
    const wa = state.stats ? state.stats.wa || 20 : 20;
    const screensLeft = ((state.world && state.world.bambooScreens) || []).filter(s => !s.toppled).length;
    // Render status without overflowing right frame (anchored at x=788)
    ctx.fillText(`Wa: ${Math.floor(wa)} | Screens: ${screensLeft} | [SPACE] Topple`, 788, 23);
  }
});
