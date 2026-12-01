// Cohesive Milestone Plugin: v0.9.0
window.StudioEngine.registerModule("Milestone_v0_9_0", {
  init: function(state) {
    const p = state.player, w = state.world;
    p.actionState = "NONE";
    p.prevVx = p.vx || 290;
    p.impactImpulse = 0;
    w.shake = 0;
    w.lightningTimer = 3.5;
    w.ambientFlash = 0;
    w.lightningSegments = [];
    w.chronoMonoliths = w.chronoMonoliths || [];
    w.ionDust = w.ionDust || [];
    w.hardlightWalls = w.hardlightWalls || [];

    if (!w.chronoMonoliths.length) {
      for (let i = 0; i < 5; i++) {
        (w.chronoMonoliths || (w.chronoMonoliths = [])).push({ x: 1800 + i * 2200, y: 260, r: 160, phaseTimer: i * 0.8, waveR: 0, discharged: false });
      }
    }
    if (!w.hardlightWalls.length) {
      for (let i = 0; i < 6; i++) {
        (w.hardlightWalls || (w.hardlightWalls = [])).push({ x: 2300 + i * 2100, y: 160, h: 220, facing: (i % 2 === 0 ? 1 : -1) });
      }
    }
    for (let i = 0; i < 50; i++) {
      (w.ionDust || (w.ionDust = [])).push({ x: Math.random() * 800, y: 48 + Math.random() * 504, len: 4 + Math.random() * 12, speed: 20 + Math.random() * 60 });
    }
    // Tag initial platforms if present
    if (w.platforms) {
      w.platforms.forEach((plat, idx) => { if (idx % 3 === 2) plat.fragile = true; });
    }
  },

  update: function(dt, state, engine) {
    if (state.paused || state.gameOver) return;
    const p = state.player, w = state.world, keys = state.keys || {};
    if (p.grounded && p.actionState === "DIVE_SLAM") p.actionState = "NONE";

    // Acrobatic Aerial Dive-Slam Input
    if (!p.grounded && (keys.down || keys.action) && p.actionState !== "DIVE_SLAM") {
      p.prevVx = Math.max(p.prevVx, p.vx);
      p.actionState = "DIVE_SLAM";
      p.vx = 0;
      p.vy = 1250;
      p.pose = "ROLL";
    }

    // Hardlight Wall-Vault
    for (let i = 0; i < w.hardlightWalls.length; i++) {
      const hw = w.hardlightWalls[i];
      if (Math.abs(p.x - hw.x) < 22 && p.y >= hw.y && p.y <= hw.y + hw.h) {
        if (p.jumpBuffer > 0 || keys.jump) {
          p.jumpBuffer = 0;
          p.actionState = "WALL_VAULT";
          p.vy = -720;
          p.vx = (hw.facing > 0 ? 1 : -1) * Math.max(340, Math.abs(p.prevVx || 300) * 1.1);
          p.grounded = false;
          p.pose = "LEAP";
          w.cameraShake = Math.max(w.cameraShake || 0, 8.0);
          w.shake = 8.0;
          engine.emit("WALL_VAULT", { x: hw.x, y: p.y });
          break;
        }
      }
    }

    // Platform Fragility Collision for Dive-Slam
    if (p.actionState === "DIVE_SLAM" && w.platforms) {
      for (let i = 0; i < w.platforms.length; i++) {
        const plat = w.platforms[i];
        if (plat.fragile && !plat.shattered && p.x >= plat.x && p.x <= plat.x + plat.w && Math.abs((p.y + 32) - plat.y) < 26) {
          plat.shattered = true;
          plat.y += 300; // Drop fractured floor
          p.vx = Math.max(360, p.prevVx * 1.15);
          p.impactImpulse = 850;
          p.actionState = "NONE";
          w.cameraShake = 9.0;
          engine.emit("TECTONIC_SHATTER", { x: p.x, y: plat.y });
          (w.shockwaves || (w.shockwaves = [])).push({ x: p.x, y: p.y + 32, radius: 10, maxRadius: 180, life: 0.4, maxLife: 0.4, alpha: 0.9 });
        }
      }
    }

    // Chrono-Phase Displacement Hazards
    const rollActive = p.rollTimer > 0 || keys.down || keys.action;
    for (let i = 0; i < w.chronoMonoliths.length; i++) {
      const m = w.chronoMonoliths[i];
      const prevTimer = m.phaseTimer;
      m.phaseTimer = (m.phaseTimer + dt) % 4.0;
      const dist = Math.hypot(p.x - m.x, p.y - m.y);
      if (m.phaseTimer < 2.0) {
        if (dist < m.r) {
          p.vy -= 1800 * dt;
          p.gravitationalBias = -1;
        }
        m.discharged = false;
        m.waveR = 0;
      } else {
        if (prevTimer < 2.0 && !m.discharged) {
          m.discharged = true;
          m.waveR = 10;
        }
        if (m.discharged) {
          m.waveR += 380 * dt;
          if (Math.abs(dist - m.waveR) < 32 && !rollActive) {
            p.vx *= 0.72;
            p.impactImpulse = 600;
            w.cameraShake = Math.max(w.cameraShake || 0, 6.0);
            engine.emit("CHRONO_DISPLACEMENT", { x: m.x, y: m.y });
          }
        }
      }
    }

    // Ion-Storm Lightning & Vector Dust
    w.lightningTimer -= dt;
    w.ambientFlash = Math.max(0, w.ambientFlash - dt * 2.2);
    p.impactImpulse = Math.max(0, p.impactImpulse - dt * 1800);
    if (w.lightningTimer <= 0) {
      w.lightningTimer = 3.0 + Math.random() * 3.5;
      w.ambientFlash = 1.0;
      const lx = (w.cameraX || 0) + 200 + Math.random() * 500;
      w.lightningSegments = [
        { x1: lx, y1: 50, x2: lx - 30 + Math.random() * 60, y2: 160 },
        { x1: lx - 30 + Math.random() * 60, y1: 160, x2: lx - 50 + Math.random() * 100, y2: 280 },
        { x1: lx - 50 + Math.random() * 100, y1: 280, x2: lx - 20 + Math.random() * 40, y2: 420 },
        { x1: lx - 20 + Math.random() * 40, y1: 420, x2: lx + (Math.random() - 0.5) * 80, y2: 540 }
      ];
    }
    for (let i = 0; i < w.ionDust.length; i++) {
      const d = w.ionDust[i];
      d.x -= (d.speed + (p.vx || 0) * 0.15) * dt;
      if (d.x < 0) { d.x = 800; d.y = 48 + Math.random() * 504; }
    }
  },

  renderLighting: function(ctx, state) {
    const w = state.world, camX = w.cameraX || 0, camY = Math.max(-45, Math.min(45, w.cameraY || 0));
    ctx.save();
    ctx.translate(-camX, -camY);

    // Lightning Vector Render
    if (w.ambientFlash > 0.05 && w.lightningSegments) {
      ctx.strokeStyle = `rgba(180, 230, 255, ${w.ambientFlash * 0.8})`;
      ctx.lineWidth = 3;
      ctx.beginPath();
      w.lightningSegments.forEach(seg => {
        ctx.moveTo(seg.x1, seg.y1);
        ctx.lineTo(seg.x2, seg.y2);
      });
      ctx.stroke();
    }

    // Chrono-Phase Monolith Forcefields
    for (let i = 0; i < (w.chronoMonoliths || []).length; i++) {
      const m = w.chronoMonoliths[i];
      ctx.save();
      ctx.translate(m.x, m.y);
      if (m.phaseTimer < 2.0) {
        ctx.strokeStyle = "rgba(75, 235, 255, 0.4)";
        ctx.fillStyle = "rgba(75, 235, 255, 0.06)";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(0, 0, m.r, 0, 6.28);
        ctx.fill();
        ctx.stroke();
      } else if (m.waveR > 0) {
        ctx.strokeStyle = `rgba(255, 80, 120, ${Math.max(0, 1 - m.waveR / 320)})`;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(0, 0, m.waveR, 0, 6.28);
        ctx.stroke();
      }
      ctx.restore();
    }

    // Hardlight Monolith Walls
    for (let i = 0; i < (w.hardlightWalls || []).length; i++) {
      const hw = w.hardlightWalls[i];
      ctx.fillStyle = "rgba(0, 240, 255, 0.25)";
      ctx.strokeStyle = "#8effff";
      ctx.lineWidth = 2;
      ctx.fillRect(hw.x - 4, hw.y, 8, hw.h);
      ctx.strokeRect(hw.x - 4, hw.y, 8, hw.h);
    }
    ctx.restore();
  },

  renderForeground: function(ctx, state) {
    const w = state.world, p = state.player;
    ctx.save();
    // Ion Dust Cascades
    ctx.strokeStyle = "rgba(140, 220, 255, 0.35)";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    for (let i = 0; i < (w.ionDust || []).length; i++) {
      const d = w.ionDust[i];
      ctx.moveTo(d.x, d.y);
      ctx.lineTo(d.x - d.len, d.y + d.len * 0.4);
    }
    ctx.stroke();

    // High-Velocity Impact Chromatic Aberration
    if (p.impactImpulse > 500) {
      const split = p.impactImpulse * 0.015;
      ctx.globalCompositeOperation = "screen";
      ctx.fillStyle = "rgba(255, 0, 80, 0.15)";
      ctx.fillRect(-split, 48, 800, 504);
      ctx.fillStyle = "rgba(0, 220, 255, 0.15)";
      ctx.fillRect(split, 48, 800, 504);
      ctx.globalCompositeOperation = "source-over";
    }
    ctx.restore();
  },

  renderHUD: function(ctx, state) {
    const p = state.player, w = state.world;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#020408";
    ctx.fillRect(0, 0, 800, 48);
    ctx.fillRect(0, 552, 800, 48);

    ctx.font = "10px monospace";
    ctx.textAlign = "left";
    ctx.fillStyle = "#6de3ff";
    ctx.fillText(`DIST: ${Math.floor(w.distanceMeters || 0)}m`, 40, 28);
    ctx.fillText(`VELOCITY: ${Math.floor(p.vx || 0)} px/s`, 220, 28);
    ctx.fillText(`FLOW: x${(p.flowStreak || 1).toFixed(1)}`, 420, 28);
    ctx.fillStyle = p.actionState !== "NONE" ? "#ff5277" : "#8092a8";
    ctx.fillText(`ACROBAT: ${p.actionState || "FLOW"}`, 620, 28);

    ctx.fillStyle = "#5c6b7d";
    ctx.fillText("[SPACE/W] JUMP / WALL-VAULT   [S/SHIFT] DIVE-SLAM / TECTONIC SHATTER", 160, 580);
  }
});
