// Cohesive Milestone Plugin: v0.2.0
// Cohesive Milestone Plugin: v0.2.0 - Chado Tactics: Shoji Drafts, Ro Resonance & Silk Slide
window.StudioEngine.registerModule("Milestone_v0_2_0", {
  init: function(state, engine) {
    state.world = state.world || {};
    state.world.time = state.world.time || 0;
    state.world.draftLanes = state.world.draftLanes || [
      { direction: { dq: 1, dr: 0, x: 1, y: 0 }, row: 0, strength: 1.2, activeTurns: 3 }
    ];
    state.world.particles = state.world.particles || [];
    state.world.floatingTexts = state.world.floatingTexts || [];
    state.world.rivals = state.world.rivals || [
      { id: 10, q: 2, r: 0, ap: 2, stagger: 0, ribbon: "#4a3b6b", name: "Rival Chajin" }
    ];

    if (Array.isArray(state.world.grid)) {
      state.world.grid.forEach(h => {
        h.isHearth = (h.type === "HEARTH");
        h.isBorder = (Math.max(Math.abs(h.q), Math.abs(h.r), Math.abs(-h.q - h.r)) === 3);
        h.emberHeat = h.isHearth ? 0.9 : 0;
        h.kettleTemp = h.isHearth ? 88 : 0;
        h.hasLeaf = (!h.isHearth && Math.random() < 0.18);
        h.leafType = h.hasLeaf ? "GYOKURO" : null;
      });
    }

    if (state.player && state.player.squad) {
      state.player.squad.forEach(s => {
        s.moveState = s.moveState || "IDLE";
        s.vx = s.vx || 0;
        s.vy = s.vy || 0;
        s.slideDist = 0;
      });
    }

    this.lastProcessedTurn = state.stats ? state.stats.turn : 1;
    this.prevShift = false;
  },

  getHex: function(grid, q, r) {
    if (!grid) return null;
    return grid.find(h => h.q === q && h.r === r);
  },

  axialToPixel: function(q, r, s) {
    const sz = s.world.hexSize || 34;
    return {
      x: sz * Math.sqrt(3) * (q + r / 2) + (s.world.originX || 400),
      y: sz * 1.5 * r + (s.world.originY || 310)
    };
  },

  playTone: function(freq, dur, gainVal) {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!this.audioCtx && AC) this.audioCtx = new AC();
      if (!this.audioCtx) return;
      const osc = this.audioCtx.createOscillator();
      const g = this.audioCtx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, this.audioCtx.currentTime);
      g.gain.setValueAtTime(Math.min(0.06, gainVal || 0.04), this.audioCtx.currentTime);
      g.gain.exponentialRampToValueAtTime(0.0001, this.audioCtx.currentTime + dur);
      osc.connect(g);
      g.connect(this.audioCtx.destination);
      osc.start();
      osc.stop(this.audioCtx.currentTime + dur);
    } catch (e) {}
  },

  update: function(dt, state, engine) {
    if (state.paused) return;
    const w = state.world;
    w.time = (w.time || 0) + dt * 1000;

    // Shoji Draft Turn Progression & Leaf Sweeping
    if (state.stats && state.stats.turn !== this.lastProcessedTurn) {
      this.lastProcessedTurn = state.stats.turn;
      w.draftLanes.forEach(lane => {
        lane.row = (state.stats.turn % 5) - 2;
        lane.strength = 1.0 + Math.sin(state.stats.turn) * 0.4;
      });

      w.draftLanes.forEach(lane => {
        if (!w.grid) return;
        w.grid.forEach(hex => {
          if (hex.r === lane.row) {
            if (hex.isHearth) {
              hex.emberHeat = Math.max(0.1, hex.emberHeat - 0.25 * lane.strength);
              hex.kettleTemp = Math.max(20, hex.kettleTemp - 8 * lane.strength);
            }
            if (hex.hasLeaf) {
              const nQ = hex.q + lane.direction.dq;
              const nR = hex.r + lane.direction.dr;
              const target = this.getHex(w.grid, nQ, nR);
              if (target && !target.isHearth) {
                target.hasLeaf = true;
                target.leafType = hex.leafType;
                hex.hasLeaf = false;
                const p = this.axialToPixel(hex.q, hex.r, state);
                for (let i = 0; i < 6; i++) {
                  (w.particles || (w.particles = [])).push({
                    x: p.x + (Math.random() - 0.5) * 16,
                    y: p.y + (Math.random() - 0.5) * 16,
                    vx: lane.direction.x * (40 + Math.random() * 50),
                    vy: (Math.random() - 0.5) * 20,
                    l: 0.7,
                    c: "#528c4e"
                  });
                }
              }
            }
          }
        });
      });
    }

    // Diegetic Ro Hearth Embers & Simmering Steam Emission
    if (w.grid) {
      w.grid.forEach(h => {
        if (h.isHearth) {
          h.emberHeat = Math.min(1.0, h.emberHeat + dt * 0.05);
          h.kettleTemp = Math.min(100, h.kettleTemp + dt * 4.0);
          if (Math.random() < (h.kettleTemp / 100) * 0.35) {
            const p = this.axialToPixel(h.q, h.r, state);
            let windVx = 0;
            w.draftLanes.forEach(lane => {
              if (h.r === lane.row) windVx += lane.direction.x * 2.4 * lane.strength * 20;
            });
            (w.particles || (w.particles = [])).push({
              x: p.x + (Math.random() - 0.5) * 12,
              y: p.y - 4 + (Math.random() - 0.5) * 8,
              vx: windVx + (Math.random() - 0.5) * 10,
              vy: -25 - Math.random() * 25,
              l: 1.0,
              c: "rgba(240, 244, 235, 0.65)"
            });
          }
        }
      });
    }

    // Active Whispering Silk Slide Input ([SHIFT] + Direction)
    const selStudent = (state.player && state.player.squad) ? state.player.squad[state.player.selectedStudentId] : null;
    const isShiftDown = !!(state.keys && (state.keys.action || state.keys.shift));
    if (selStudent && selStudent.moveState !== "SLIDE" && isShiftDown && !this.prevShift && selStudent.ap >= 2) {
      const curHex = this.getHex(w.grid, selStudent.q, selStudent.r);
      if (curHex && curHex.isBorder) {
        let dirQ = 0, dirR = 0;
        if (state.keys.left) { dirQ = -1; dirR = 0; }
        else if (state.keys.right) { dirQ = 1; dirR = 0; }
        else if (state.keys.up) { dirQ = 0; dirR = -1; }
        else if (state.keys.down) { dirQ = 0; dirR = 1; }

        if (dirQ !== 0 || dirR !== 0) {
          let stepQ = selStudent.q;
          let stepR = selStudent.r;
          let validSteps = 0;
          for (let s = 1; s <= 3; s++) {
            const check = this.getHex(w.grid, stepQ + dirQ * s, stepR + dirR * s);
            if (check && check.isBorder) validSteps = s;
            else break;
          }

          if (validSteps > 0) {
            selStudent.ap -= 2;
            selStudent.moveState = "SLIDE";
            selStudent.slideDist = validSteps;
            selStudent.targetQ = selStudent.q + dirQ * validSteps;
            selStudent.targetR = selStudent.r + dirR * validSteps;
            const curP = this.axialToPixel(selStudent.q, selStudent.r, state);
            const tarP = this.axialToPixel(selStudent.targetQ, selStudent.targetR, state);
            const dx = tarP.x - curP.x;
            const dy = tarP.y - curP.y;
            const dist = Math.hypot(dx, dy) || 1;
            selStudent.vx = (dx / dist) * 6.5 * 60;
            selStudent.vy = (dy / dist) * 6.5 * 60;
            this.playTone(523.25, 0.2, 0.05); // High clear chime
            (w.floatingTexts || (w.floatingTexts = [])).push({ x: curP.x, y: curP.y - 20, t: "SILK SLIDE!", c: "#e0a83d", l: 0.8 });
          }
        }
      }
    }
    this.prevShift = isShiftDown;

    // Kinematic Slide Velocity Deceleration & Rival Deflection
    if (state.player && state.player.squad) {
      state.player.squad.forEach(student => {
        if (student.moveState === "SLIDE") {
          student.x += student.vx * dt;
          student.y += student.vy * dt;
          student.vx *= Math.pow(0.88, dt * 60);
          student.vy *= Math.pow(0.88, dt * 60);

          // 12 Gold tea dust particles along trail
          for (let i = 0; i < 2; i++) {
            (w.particles || (w.particles = [])).push({
              x: student.x + (Math.random() - 0.5) * 14,
              y: student.y + 12 + (Math.random() - 0.5) * 8,
              vx: -student.vx * 0.15 + (Math.random() - 0.5) * 15,
              vy: -student.vy * 0.15 - Math.random() * 15,
              l: 0.6,
              c: Math.random() < 0.5 ? "#e0a83d" : "#faf4e4"
            });
          }

          // Deflect rival interference
          if (w.rivals) {
            w.rivals.forEach(rival => {
              const rp = this.axialToPixel(rival.q, rival.r, state);
              if (Math.hypot(student.x - rp.x, student.y - rp.y) < 26) {
                rival.stagger = 1.0;
                rival.ap = Math.max(0, rival.ap - 1);
                w.cameraShake = Math.max(w.cameraShake, 6);
                this.playTone(130.81, 0.3, 0.06); // Warm sub-bass deflection lock
                (w.floatingTexts || (w.floatingTexts = [])).push({ x: rp.x, y: rp.y - 24, t: "DEFLECTED!", c: "#c84b31", l: 0.9 });
              }
            });
          }

          const tarP = this.axialToPixel(student.targetQ, student.targetR, state);
          if (Math.hypot(student.x - tarP.x, student.y - tarP.y) < 6 || Math.hypot(student.vx, student.vy) < 15) {
            student.q = student.targetQ;
            student.r = student.targetR;
            student.x = tarP.x;
            student.y = tarP.y;
            student.moveState = "IDLE";
            student.vx = 0;
            student.vy = 0;
          }
        }
      });
    }

    // Update Rivals Stagger Recovery
    if (w.rivals) {
      w.rivals.forEach(r => {
        if (r.stagger > 0) r.stagger = Math.max(0, r.stagger - dt);
      });
    }
  },

  renderWorldFloor: function(ctx, state, engine) {
    const w = state.world;
    if (!w || !w.grid) return;
    const t = (w.time || 0) * 0.004;

    // Shoji Draft Lanes Telegraphed Wind Streamers
    if (w.draftLanes) {
      ctx.save();
      w.draftLanes.forEach(lane => {
        const leftHex = this.axialToPixel(-3, lane.row, state);
        const rightHex = this.axialToPixel(3, lane.row, state);
        const grad = ctx.createLinearGradient(leftHex.x - 40, leftHex.y, rightHex.x + 40, rightHex.y);
        grad.addColorStop(0, "rgba(220, 240, 255, 0)");
        grad.addColorStop(0.5, `rgba(200, 230, 255, ${0.18 * lane.strength})`);
        grad.addColorStop(1, "rgba(220, 240, 255, 0)");
        ctx.fillStyle = grad;
        ctx.fillRect(leftHex.x - 50, leftHex.y - 22, (rightHex.x - leftHex.x) + 100, 44);

        // Subtle dynamic draft streamlines
        ctx.strokeStyle = `rgba(255, 255, 255, ${0.25 * lane.strength})`;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        const waveY = Math.sin(t + lane.row) * 6;
        ctx.moveTo(leftHex.x - 30, leftHex.y + waveY);
        ctx.bezierCurveTo(
          400, leftHex.y - waveY * 2,
          500, leftHex.y + waveY * 2,
          rightHex.x + 30, leftHex.y - waveY
        );
        ctx.stroke();
      });
      ctx.restore();
    }

    // Diegetic Ro Hearth Embers & Expanding Bezier Simmering Ripples
    w.grid.forEach(h => {
      const p = this.axialToPixel(h.q, h.r, state);
      if (h.isHearth) {
        ctx.save();
        const pulseR = Math.sin(t) * 4 + 18;
        const heatGrad = ctx.createRadialGradient(p.x, p.y, 2, p.x, p.y, Math.max(4, pulseR * (h.emberHeat || 0.8)));
        heatGrad.addColorStop(0, "#ffe8a3");
        heatGrad.addColorStop(0.4, "#e07a3d");
        heatGrad.addColorStop(0.85, "#6e4e37");
        heatGrad.addColorStop(1, "rgba(110, 78, 55, 0)");
        ctx.fillStyle = heatGrad;
        ctx.beginPath();
        ctx.arc(p.x, p.y, pulseR * 1.3, 0, Math.PI * 2);
        ctx.fill();

        // 3 Expanding Bezier Simmering Ripples
        const expansion = (h.kettleTemp || 75) / 100;
        for (let i = 0; i < 3; i++) {
          const ripPhase = ((t * 0.8 + i * 0.33) % 1.0);
          const r = ripPhase * 24 * expansion;
          const alpha = (1 - ripPhase) * 0.6 * (h.kettleTemp / 100);
          ctx.strokeStyle = `rgba(255, 240, 220, ${alpha})`;
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
          ctx.stroke();
        }
        ctx.restore();
      }

      // Dropped Tea Leaf Clusters
      if (h.hasLeaf) {
        ctx.save();
        ctx.translate(p.x, p.y);
        ctx.fillStyle = "#528c4e";
        ctx.strokeStyle = "#1e1b18";
        ctx.lineWidth = 1;
        for (let i = 0; i < 3; i++) {
          ctx.save();
          ctx.rotate((i * Math.PI * 2) / 3 + 0.4);
          ctx.beginPath();
          ctx.ellipse(6, 0, 5, 2.5, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
          ctx.restore();
        }
        ctx.restore();
      }
    });
  },

  renderEntities: function(ctx, state, engine) {
    const w = state.world;
    if (!w || !w.rivals) return;

    // Render Rival Chajin Units with Stagger Telegraph
    w.rivals.forEach(r => {
      const p = this.axialToPixel(r.q, r.r, state);
      ctx.save();
      ctx.translate(p.x, p.y);
      if (r.stagger > 0) ctx.translate((Math.random() - 0.5) * 4, (Math.random() - 0.5) * 4);

      // Shadow
      ctx.fillStyle = "rgba(30, 27, 24, 0.25)";
      ctx.beginPath();
      ctx.ellipse(0, 12, 14, 6, 0, 0, Math.PI * 2);
      ctx.fill();

      // Kimono / Robe
      ctx.fillStyle = r.ribbon || "#4a3b6b";
      ctx.strokeStyle = "#1e1b18";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(0, 0, 12, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Hakama Pattern Crest
      ctx.strokeStyle = "#faf4e4";
      ctx.lineWidth = 1.2;
      ctx.strokeRect(-5, -5, 10, 10);

      if (r.stagger > 0) {
        ctx.fillStyle = "#c84b31";
        ctx.font = "bold 10px monospace";
        ctx.textAlign = "center";
        ctx.fillText("STAGGER", 0, -18);
      }
      ctx.restore();
    });
  },

  renderLighting: function(ctx, state, engine) {
    const w = state.world;
    if (!w || !w.particles) return;

    // Steam Vapor Plumes via Canvas Screen Blend
    ctx.save();
    ctx.globalCompositeOperation = "screen";
    w.particles.forEach(p => {
      if (typeof p.c === "string" && p.c.indexOf("240, 244, 235") !== -1) {
        const rad = 10 * (1.2 - (p.l || 0.5));
        const steamGrad = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, rad);
        steamGrad.addColorStop(0, "rgba(255, 255, 255, 0.45)");
        steamGrad.addColorStop(0.6, "rgba(235, 245, 230, 0.2)");
        steamGrad.addColorStop(1, "rgba(235, 245, 230, 0)");
        ctx.fillStyle = steamGrad;
        ctx.beginPath();
        ctx.arc(p.x, p.y, rad, 0, Math.PI * 2);
        ctx.fill();
      }
    });
    ctx.restore();
  },

  renderForeground: function(ctx, state, engine) {
    // Floating Texts
    const w = state.world;
    if (!w || !w.floatingTexts) return;
    ctx.save();
    w.floatingTexts.forEach(ft => {
      ctx.font = "bold 12px monospace";
      ctx.textAlign = "center";
      ctx.fillStyle = ft.c || "#faf4e4";
      ctx.strokeStyle = "#1e1b18";
      ctx.lineWidth = 2;
      ctx.strokeText(ft.t, ft.x, ft.y);
      ctx.fillText(ft.t, ft.x, ft.y);
    });
    ctx.restore();
  },

  renderHUD: function(ctx, state, engine) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    const selStudent = (state.player && state.player.squad) ? state.player.squad[state.player.selectedStudentId] : null;
    const curHex = (selStudent && state.world && state.world.grid) ? this.getHex(state.world.grid, selStudent.q, selStudent.r) : null;
    const canSlide = selStudent && curHex && curHex.isBorder && selStudent.ap >= 2;

    if (canSlide) {
      ctx.save();
      ctx.fillStyle = "rgba(30, 27, 24, 0.75)";
      ctx.fillRect(250, 42, 300, 22);
      ctx.strokeStyle = "#e0a83d";
      ctx.lineWidth = 1;
      ctx.strokeRect(250, 42, 300, 22);
      ctx.fillStyle = "#faf4e4";
      ctx.font = "bold 11px monospace";
      ctx.textAlign = "center";
      ctx.fillText("BORDER HEX: HOLD [SHIFT] + WASD TO SILK SLIDE (2 AP)", 400, 57);
      ctx.restore();
    }
  }
});
