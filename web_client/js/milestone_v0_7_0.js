// Cohesive Milestone Plugin: v0.7.0
window.StudioEngine.registerModule("Milestone_v0_7_0", {
  init: function(state) {
    const p = state.player, w = state.world;
    p.resonanceActive = false; p.resonanceTimer = 0; p.gravitationalBias = 1;
    p.trailHistory = p.trailHistory || [];
    w.bulkheads = w.bulkheads || [];
    w.inversionMonoliths = w.inversionMonoliths || [];
    w.polyParticles = w.polyParticles || [];
    if (!w.bulkheads.length) {
      for (let i = 1; i <= 6; i++) {
        (w.bulkheads || (w.bulkheads = [])).push({ id: "bh_" + i, x: i * 1600 + 720, y: 220, w: 26, h: 120, shattered: false });
        (w.inversionMonoliths || (w.inversionMonoliths = [])).push({
          id: "m_" + i, cx: i * 1600 + 1180, cy: 300, radius: 130,
          rotAngle: i * 0.7, rotSpeed: (i % 2 === 0 ? 1 : -1) * 1.8, fluxStrength: 420, polarity: i % 2 === 0 ? -1 : 1
        });
      }
    }
  },

  update: function(dt, state, engine) {
    if (state.paused) return;
    const p = state.player, w = state.world;
    if (p.resonanceActive) {
      p.resonanceTimer -= dt;
      if (p.resonanceTimer <= 0) p.resonanceActive = false;
    }
    const isMantling = (p.pose === "LEDGE_MANTLE" || p.state === "LEDGE_MANTLE");
    if (isMantling) {
      if (p.jumpBuffer > 0 && p.mantleTimer >= 0.10 && p.mantleTimer <= 0.18) {
        p.vx = Math.max(p.vx * 1.5, 480); p.vy = -260;
        p.resonanceActive = true; p.resonanceTimer = 0.45;
        p.pose = "LEAP"; p.jumpBuffer = 0;
        engine.emit("CHRONO_MANTLE_TRIGGERED", { x: p.x, y: p.y });
      }
    }
    w.bulkheads.forEach(b => {
      if (!b.shattered && p.x + 24 >= b.x && p.x <= b.x + b.w && p.y + 32 >= b.y && p.y <= b.y + b.h) {
        if (p.resonanceActive) {
          b.shattered = true; w.cameraShake = Math.max(w.cameraShake || 0, 8.0);
          for (let k = 0; k < 18; k++) {
            (w.polyParticles || (w.polyParticles = [])).push({
              x: b.x + b.w / 2, y: b.y + (k / 18) * b.h,
              vx: p.vx * 0.6 + (Math.random() - 0.5) * 240, vy: (Math.random() - 0.5) * 360,
              rot: Math.random() * 6.28, vrot: (Math.random() - 0.5) * 8, size: 4 + Math.random() * 6,
              life: 0.65, maxLife: 0.65, color: "#61e2ff"
            });
          }
        }
      }
    });
    w.inversionMonoliths.forEach(m => {
      m.rotAngle += m.rotSpeed * dt;
      const dx = p.x - m.cx, dy = p.y - m.cy, dist = Math.hypot(dx, dy);
      if (dist < m.radius && dist > 0.001) {
        const nx = dx / dist, ny = dy / dist;
        p.vx += nx * m.fluxStrength * dt; p.vy += ny * m.fluxStrength * dt;
        if (dist <= m.radius * 0.4) {
          const spd = Math.hypot(p.vx, p.vy);
          p.vx = Math.cos(m.rotAngle + Math.PI / 2) * spd * 1.25;
          p.vy = Math.sin(m.rotAngle + Math.PI / 2) * spd * 1.25;
          p.gravitationalBias = m.polarity;
          w.cameraShake = Math.max(w.cameraShake || 0, 6.0);
          engine.emit("MONOLITH_FLUX_DISRUPTION", { id: m.id, polarity: m.polarity });
        }
      }
    });
    if ((p.pose === "ROLL" || p.state === "ROLL") && p.vy > 320 && p.grounded) {
      for (let i = 0; i < 20; i++) {
        (w.polyParticles || (w.polyParticles = [])).push({
          x: p.x, y: p.y + 28, vx: p.vx * 0.4 + (Math.random() - 0.5) * 240, vy: -40 - Math.random() * 140,
          rot: Math.random() * 6.28, vrot: (Math.random() - 0.5) * 10, size: 3 + Math.random() * 5,
          life: 0.6, maxLife: 0.6, color: "#d97736"
        });
      }
    }
    p.trailHistory.unshift({ x: p.x, y: p.y, pose: p.pose, animPhase: p.animPhase || 0, vx: p.vx, vy: p.vy });
    if (p.trailHistory.length > 14) p.trailHistory.pop();
    for (let i = w.polyParticles.length - 1; i >= 0; i--) {
      const part = w.polyParticles[i];
      part.x += part.vx * dt; part.y += part.vy * dt; part.vy += 800 * dt;
      part.rot += part.vrot * dt; part.life -= dt;
      if (part.life <= 0) w.polyParticles.splice(i, 1);
    }
  },

  renderEntities: function(ctx, state, engine) {
    const p = state.player, w = state.world, camX = w.cameraX || 0, camY = w.cameraY || 0;
    const shift = Math.min(1.0, Math.abs(p.vx) / 500) * 7.0;
    for (let i = 2; i < p.trailHistory.length; i += 3) {
      const h = p.trailHistory[i], alpha = (1 - i / p.trailHistory.length) * 0.35;
      ctx.save();
      ctx.globalCompositeOperation = "screen";
      ctx.globalAlpha = alpha;
      if (engine.Assets && engine.Assets.drawArticulatedRunner) {
        ctx.fillStyle = "#ff2a55";
        engine.Assets.drawArticulatedRunner(ctx, h.x - camX - shift, h.y - camY, h.pose, h.animPhase, h.vx, h.vy, { isAfterimage: true });
        ctx.fillStyle = "#00f0ff";
        engine.Assets.drawArticulatedRunner(ctx, h.x - camX + shift, h.y - camY, h.pose, h.animPhase, h.vx, h.vy, { isAfterimage: true });
      }
      ctx.restore();
    }
    w.bulkheads.forEach(b => {
      if (b.shattered) return;
      const sx = b.x - camX, sy = b.y - camY;
      ctx.fillStyle = "#1e293b"; ctx.fillRect(sx, sy, b.w, b.h);
      ctx.strokeStyle = p.resonanceActive ? "#ff0055" : "#38bdf8"; ctx.lineWidth = 2;
      ctx.strokeRect(sx, sy, b.w, b.h);
      ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(sx + b.w, sy + b.h);
      ctx.moveTo(sx + b.w, sy); ctx.lineTo(sx, sy + b.h); ctx.stroke();
    });
    w.inversionMonoliths.forEach(m => {
      const sx = m.cx - camX, sy = m.cy - camY;
      ctx.save(); ctx.translate(sx, sy); ctx.rotate(m.rotAngle);
      const pts = [[-24, -48], [24, -48], [40, 0], [20, 48], [-20, 48], [-40, 0]];
      ctx.fillStyle = m.polarity === 1 ? "#0f172a" : "#1a0b2e";
      ctx.beginPath(); pts.forEach((pt, idx) => idx === 0 ? ctx.moveTo(pt[0], pt[1]) : ctx.lineTo(pt[0], pt[1]));
      ctx.closePath(); ctx.fill();
      ctx.strokeStyle = m.polarity === 1 ? "#38bdf8" : "#ec4899"; ctx.lineWidth = 2.5; ctx.stroke();
      ctx.restore();
    });
    w.polyParticles.forEach(part => {
      const sx = part.x - camX, sy = part.y - camY;
      ctx.save(); ctx.translate(sx, sy); ctx.rotate(part.rot);
      ctx.fillStyle = part.color; ctx.globalAlpha = Math.max(0, part.life / part.maxLife);
      ctx.beginPath();
      ctx.moveTo(-part.size, -part.size / 2); ctx.lineTo(part.size, -part.size);
      ctx.lineTo(part.size / 2, part.size); ctx.closePath(); ctx.fill();
      ctx.restore();
    });
  },

  renderHUD: function(ctx, state) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.textAlign = "left"; ctx.fillStyle = "#0284c7"; ctx.font = "bold 11px monospace";
    const nextGate = (state.world.bulkheads || []).find(b => !b.shattered);
    const riftDist = nextGate ? Math.max(0, Math.floor(nextGate.x - state.player.x)) : 0;
    ctx.fillText("NEXT RIFT: " + riftDist + "m", 540, 29);
    if (state.player.resonanceActive) {
      ctx.fillStyle = "#f43f5e";
      ctx.fillText("CHRONO RESONANCE ACTIVE", 330, 29);
    }
  }
});
