// Cohesive Milestone Plugin: v0.8.0
window.StudioEngine.registerModule("Milestone_v0_8_0", {
  init: function(state, engine) {
    state.world = state.world || {};
    state.world.faultlines = state.world.faultlines || {
      "-1,0": { stepCount: 2, goldLevel: 0.6, active: false },
      "0,0": { stepCount: 3, goldLevel: 1.0, active: true },
      "1,-1": { stepCount: 1, goldLevel: 0.2, active: false },
      "0,1": { stepCount: 0, goldLevel: 0.0, active: false }
    };
    state.world.shojiScreens = [
      { id: 101, q: -2, r: -1, hexSide: 0, offset: 0.0, targetOffset: 0.0, state: "OPEN", slipstreamVector: { dq: 1, dr: 0 } },
      { id: 102, q: 2, r: -1, hexSide: 1, offset: 1.0, targetOffset: 1.0, state: "CLOSED", slipstreamVector: { dq: 0, dr: 1 } },
      { id: 103, q: -1, r: 2, hexSide: 2, offset: 0.0, targetOffset: 0.0, state: "OPEN", slipstreamVector: { dq: -1, dr: 1 } }
    ];
    state.world.brewingNodes = state.world.brewingNodes || [
      { q: 0, r: 0, frothDensity: 0.85, kettleTemp: 0.95, phase: 0 },
      { q: -1, r: 1, frothDensity: 0.45, kettleTemp: 0.3, phase: 1.2 }
    ];
    this.prevSquadPos = {};
    if (state.player && state.player.squad) {
      state.player.squad.forEach(function(s) {
        this.prevSquadPos[s.id] = { q: s.q, r: s.r };
      }, this);
    }
    this.prevKeyAction = false;
    this.audioCtx = null;
  },

  playTone: function(freq, dur, type, gainVal) {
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
    const self = this;
    const fts = state.world.floatingTexts = state.world.floatingTexts || [];
    const pts = state.world.particles = state.world.particles || [];

    // 1. Faultline Step Tracking & Activation
    if (state.player && state.player.squad) {
      state.player.squad.forEach(function(s) {
        const last = self.prevSquadPos[s.id];
        if (last && (last.q !== s.q || last.r !== s.r)) {
          const key = s.q + "," + s.r;
          let fl = state.world.faultlines[key];
          if (!fl) fl = state.world.faultlines[key] = { stepCount: 0, goldLevel: 0.0, active: false };
          fl.stepCount++;
          if (fl.stepCount >= 3 && !fl.active) {
            fl.active = true;
            self.playTone(523.25, 0.35, "triangle", 0.05);
            fts.push({ x: s.x, y: s.y - 18, t: "KINTSUGI MEND", c: "#e07a3d", l: 1.0 });
          }
          self.prevSquadPos[s.id] = { q: s.q, r: s.r };
        }
      });
    }

    // Update gold glow lerp
    Object.keys(state.world.faultlines).forEach(function(k) {
      const fl = state.world.faultlines[k];
      if (fl.active && fl.goldLevel < 1.0) fl.goldLevel = Math.min(1.0, fl.goldLevel + dt * 1.2);
    });

    // 2. Kinetic Shōji Windbreak Interaction & Slipstreams
    const justAction = state.keys && (state.keys.action || state.keys.shift) && !this.prevKeyAction;
    this.prevKeyAction = !!(state.keys && (state.keys.action || state.keys.shift));

    const curStudent = state.player && state.player.squad && state.player.squad[state.player.selectedStudentId || 0];
    state.world.shojiScreens.forEach(function(sc) {
      sc.offset += (sc.targetOffset - sc.offset) * Math.min(1.0, dt * 7);
      if (justAction && curStudent && curStudent.ap > 0) {
        const dist = Math.max(Math.abs(curStudent.q - sc.q), Math.abs(curStudent.r - sc.r), Math.abs((-curStudent.q - curStudent.r) - (-sc.q - sc.r)));
        if (dist <= 1) {
          curStudent.ap--;
          sc.targetOffset = sc.targetOffset === 0.0 ? 1.0 : 0.0;
          sc.state = sc.targetOffset > 0.5 ? "CLOSED" : "OPEN";
          self.playTone(180, 0.25, "square", 0.04);
          fts.push({ x: curStudent.x, y: curStudent.y - 20, t: "SHOJI " + sc.state, c: "#faf4e4", l: 0.8 });
        }
      }
      // Push rival steam/smoke clouds 2 hexes out if in closed slipstream corridor
      if (sc.state === "CLOSED" && state.world.rivals) {
        state.world.rivals.forEach(function(rv) {
          if (rv.q === sc.q && rv.r === sc.r) {
            rv.q += sc.slipstreamVector.dq;
            rv.r += sc.slipstreamVector.dr;
            fts.push({ x: rv.q * 20 + 400, y: rv.r * 20 + 300, t: "GUST DEFLECT", c: "#528c4e", l: 0.6 });
          }
        });
      }
    });

    // 3. Dynamic Whisking Churn & Steam Eddies phase
    state.world.brewingNodes.forEach(function(bn) {
      bn.phase = (bn.phase + dt * (2.5 + bn.frothDensity * 4.0)) % (Math.PI * 2);
      if (Math.random() < bn.kettleTemp * 0.3) {
        const p = self.axialToPix(bn.q, bn.r, state);
        pts.push({
          x: p.x + (Math.random() - 0.5) * 16,
          y: p.y - 10,
          vx: (Math.random() - 0.5) * 8,
          vy: -22 - Math.random() * 18,
          l: 1.0,
          maxL: 1.0,
          alpha: 0.8,
          c: "#faf4e4"
        });
      }
    });
  },

  renderWorldFloor: function(ctx, state) {
    const self = this;
    // Draw Kintsugi Faultlines
    Object.keys(state.world.faultlines).forEach(function(k) {
      const fl = state.world.faultlines[k];
      const coords = k.split(",").map(Number);
      const pos = self.axialToPix(coords[0], coords[1], state);
      ctx.save();
      ctx.translate(pos.x, pos.y);
      ctx.strokeStyle = fl.active ? "rgba(235, 175, 45, " + (0.7 + Math.sin(state.world.time * 4) * 0.25) + ")" : "rgba(110, 78, 55, 0.4)";
      ctx.lineWidth = fl.active ? 3.0 : 1.5;
      ctx.beginPath();
      ctx.moveTo(-16, -10); ctx.lineTo(-4, 0); ctx.lineTo(6, -6); ctx.lineTo(16, 8);
      ctx.moveTo(0, -14); ctx.lineTo(2, 2); ctx.lineTo(-8, 12);
      ctx.stroke();
      if (fl.active) {
        ctx.strokeStyle = "rgba(255, 238, 160, 0.9)";
        ctx.lineWidth = 1.0;
        ctx.stroke();
      }
      ctx.restore();
    });

    // Draw Kinetic Shōji Windbreaks
    state.world.shojiScreens.forEach(function(sc) {
      const pos = self.axialToPix(sc.q, sc.r, state);
      ctx.save();
      ctx.translate(pos.x, pos.y);
      const slideX = sc.offset * 12;
      ctx.fillStyle = "rgba(250, 244, 228, 0.92)";
      ctx.strokeStyle = "#1e1b18";
      ctx.lineWidth = 2.0;
      ctx.fillRect(-18 + slideX, -22, 36, 10);
      ctx.strokeRect(-18 + slideX, -22, 36, 10);
      ctx.strokeStyle = "#8c7a56";
      ctx.lineWidth = 1.0;
      ctx.beginPath();
      for (let i = -12; i <= 12; i += 6) {
        ctx.moveTo(i + slideX, -22); ctx.lineTo(i + slideX, -12);
      }
      ctx.stroke();
      if (sc.state === "CLOSED") {
        ctx.strokeStyle = "rgba(140, 205, 220, 0.6)";
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(slideX, -12); ctx.lineTo(slideX + sc.slipstreamVector.dq * 24, -12 + sc.slipstreamVector.dr * 24);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      ctx.restore();
    });
  },

  renderEntities: function(ctx, state) {
    const self = this;
    state.world.brewingNodes.forEach(function(bn) {
      const pos = self.axialToPix(bn.q, bn.r, state);
      // Whisking Churn: 3 concentric Archimedean spiral arcs
      if (bn.frothDensity > 0) {
        ctx.save();
        ctx.translate(pos.x, pos.y - 4);
        ctx.rotate(bn.phase);
        const w = 1.5 + 2.5 * bn.frothDensity;
        ctx.lineWidth = w;
        for (let a = 0; a < 3; a++) {
          ctx.beginPath();
          ctx.strokeStyle = a % 2 === 0 ? "#528c4e" : "#faf4e4";
          for (let th = 0; th < Math.PI * 1.8; th += 0.25) {
            const rad = (3 + th * 2.8) * (0.5 + bn.frothDensity * 0.5);
            const px = Math.cos(th + (a * Math.PI * 2) / 3) * rad;
            const py = Math.sin(th + (a * Math.PI * 2) / 3) * rad;
            if (th === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
          }
          ctx.stroke();
        }
        ctx.restore();
      }

      // Kettle Steam Eddies: 4 Bezier curves with rising sine wave displacement
      if (bn.kettleTemp > 0) {
        ctx.save();
        ctx.translate(pos.x, pos.y);
        for (let c = 0; c < 4; c++) {
          const shift = c * 0.6;
          const yOff = ((state.world.time * 26 + c * 14) % 48);
          const alpha = Math.max(0, 1 - yOff / 48) * bn.kettleTemp * 0.7;
          ctx.strokeStyle = "rgba(250, 244, 228, " + alpha + ")";
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          const startX = -8 + c * 5;
          const waveX = Math.sin(state.world.time * 4 + shift) * 6;
          ctx.moveTo(startX, -10 - yOff);
          ctx.bezierCurveTo(startX + waveX, -16 - yOff, startX - waveX, -22 - yOff, startX + waveX * 0.5, -28 - yOff);
          ctx.stroke();
        }
        ctx.restore();
      }
    });
  },

  renderHUD: function(ctx, state) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "rgba(30, 27, 24, 0.94)";
    ctx.fillRect(0, 0, 800, 34);
    ctx.fillStyle = "#faf4e4";
    ctx.font = "bold 13px 'Trebuchet MS', sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("CHADO CUP", 16, 22);

    ctx.font = "12px sans-serif";
    ctx.fillStyle = "#d8ce9e";
    const tStr = "TURN " + (state.stats.turn || 1) + "/" + (state.stats.maxTurns || 12);
    ctx.fillText(tStr, 130, 22);

    ctx.fillStyle = "#e07a3d";
    ctx.fillText("SERENITY: " + Math.floor(state.stats.serenity || 0), 235, 22);

    ctx.fillStyle = "#528c4e";
    ctx.fillText("HARMONY: " + Math.floor(state.stats.harmony || 0), 365, 22);

    ctx.fillStyle = "#faf4e4";
    ctx.fillText("SCORE: " + Math.floor(state.score || 0), 500, 22);

    ctx.fillStyle = "#f0a3b5";
    ctx.textAlign = "right";
    ctx.fillText("[SHIFT/E] TUG SHOJI", 784, 22);
  }
});
