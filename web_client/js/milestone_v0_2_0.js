// Cohesive Milestone Plugin: v0.2.0
// web_client/js/milestone_v0_2_0.js
// Milestone v0.2.0: Cinematic Camera Director, Set-Piece Choreographer, & Kinetic Adrenaline Flow
window.StudioEngine.registerModule("Milestone_v0_2_0", {
  init: function(state, engine) {
    const w = state.world;
    const s = state.stats;

    w.setPieces = w.setPieces || [];
    w.lastSetPieceX = w.lastSetPieceX || 800;
    w.skyHue = 0; // 0: Indigo (#120c24) -> 1: Crimson (#941830)

    s.flowStreak = 0;
    s.flowTier = 0;
    s.flowDecayTimer = 3.5;

    // Harmonious Flow State Listeners
    engine.on("HAZARD_GLASS_SHATTERED", (payload) => {
      w.timeScale = 0.45;
      w.cameraShake = 14;
      s.flowStreak += 1;
      s.flowDecayTimer = 3.5;
      // Synthesize 16 ballistic polygonal shards
      for (let i = 0; i < 16; i++) {
        const ang = Math.random() * Math.PI * 2;
        const spd = 120 + Math.random() * 260;
        (w.shards || (w.shards = [])).push({
          x: payload.x || state.player.x,
          y: (payload.y || state.player.y) - 20 + Math.random() * 40,
          vx: Math.cos(ang) * spd + state.player.vx * 0.4,
          vy: Math.sin(ang) * spd - 60,
          rot: Math.random() * Math.PI,
          vRot: (Math.random() - 0.5) * 24,
          size: 4 + Math.random() * 9,
          alpha: 1.0
        });
      }
    });

    engine.on("LEDGE_MANTLE_SUCCESS", () => {
      s.flowStreak += 1;
      s.flowDecayTimer = 3.5;
      w.cameraShake = Math.max(w.cameraShake, 4);
    });

    engine.on("HAZARD_LASER_PASSED", () => {
      s.flowStreak += 1;
      s.flowDecayTimer = 3.5;
    });
  },

  update: function(dt, state, engine) {
    if (state.paused || state.gameOver) return;

    const p = state.player;
    const w = state.world;
    const s = state.stats;

    // 1. Dynamic Cinematic Camera Director (Velocity Lookahead & Elevation Lerp)
    const targetCamX = p.x + (p.vx * 0.38) - 240;
    const targetCamY = Math.max(180, Math.min(360, p.y - 40));
    w.cameraX += (targetCamX - w.cameraX) * (1 - Math.exp(-8 * dt));
    w.cameraY += (targetCamY - w.cameraY) * (1 - Math.exp(-6 * dt));

    // Dramatic Slow-Mo Recovery & Camera Shake Dampening
    if (w.timeScale < 1.0) {
      w.timeScale = Math.min(1.0, w.timeScale + dt * 2.5);
    }
    if (w.cameraShake > 0) {
      w.cameraShake = Math.max(0, w.cameraShake - dt * 28);
    }

    // 2. Kinetic Flow & Adrenaline Multiplier Decay
    if (s.flowDecayTimer > 0) {
      s.flowDecayTimer -= dt;
    } else if (s.flowStreak > 0) {
      s.flowStreak = Math.max(0, s.flowStreak - 2 * dt);
    }
    s.flowTier = Math.max(0, Math.min(4, Math.floor(s.flowStreak / 3)));
    p.maxSpeed = 420 + (s.flowTier * 55);
    p.flowStreak = Math.floor(s.flowStreak);

    // Dynamic Sky Gradient Lerp (0: Indigo to 1: Crimson)
    const targetHue = s.flowTier / 4.0;
    w.skyHue += (targetHue - w.skyHue) * (1 - Math.exp(-4 * dt));

    // 3. Shard Ballistics Update
    for (let i = w.shards.length - 1; i >= 0; i--) {
      const sh = w.shards[i];
      sh.x += sh.vx * dt;
      sh.y += sh.vy * dt;
      sh.vy += 980 * dt;
      sh.rot += sh.vRot * dt;
      sh.alpha -= dt * 0.8;
      if (sh.alpha <= 0 || sh.y > 620) w.shards.splice(i, 1);
    }

    // 4. Procedural Set-Piece Choreographer Spawner
    while (w.lastSetPieceX < p.x + 1000) {
      w.lastSetPieceX += 340 + Math.random() * 260;
      // Match current platform elevation
      const plat = w.platforms.find(pl => w.lastSetPieceX >= pl.x && w.lastSetPieceX <= pl.x + pl.w);
      if (plat && plat.w > 200 && w.lastSetPieceX < plat.x + plat.w - 120) {
        const types = ['GLASS', 'COLLAPSE', 'LASER'];
        const chosen = types[Math.floor(Math.random() * types.length)];
        if (chosen === 'GLASS') {
          (w.setPieces || (w.setPieces = [])).push({ type: 'GLASS', x: w.lastSetPieceX, y: plat.y - 74, w: 16, h: 74, shattered: false });
        } else if (chosen === 'COLLAPSE') {
          (w.setPieces || (w.setPieces = [])).push({ type: 'COLLAPSE', x: w.lastSetPieceX, y: plat.y, w: 88, h: 28, weightTimer: 0, dropped: false, origY: plat.y });
        } else if (chosen === 'LASER') {
          (w.setPieces || (w.setPieces = [])).push({ type: 'LASER', x: w.lastSetPieceX, y: plat.y - 34, w: 12, h: 34, beamY: plat.y - 20, passed: false });
        }
      }
    }

    // 5. Set-Piece Collision & Physics Simulation
    const pBox = { l: p.x - 12, r: p.x + 12, t: p.y - 40, b: p.y };
    for (let i = w.setPieces.length - 1; i >= 0; i--) {
      const sp = w.setPieces[i];

      if (sp.type === 'GLASS') {
        if (!sp.shattered && pBox.r > sp.x && pBox.l < sp.x + sp.w && pBox.b > sp.y && pBox.t < sp.y + sp.h) {
          sp.shattered = true;
          p.shatteredCount = (p.shatteredCount || 0) + 1;
          engine.emit("HAZARD_GLASS_SHATTERED", { x: sp.x, y: sp.y + sp.h * 0.5 });
        }
      } else if (sp.type === 'COLLAPSE') {
        if (p.grounded && pBox.r > sp.x && pBox.l < sp.x + sp.w && Math.abs(p.y - sp.y) < 8) {
          sp.weightTimer += dt;
          if (sp.weightTimer > 0.18) {
            sp.dropped = true;
            sp.y += 380 * dt;
            if (p.y < sp.y + 12) p.y = sp.y; // Sinks with bridge
            if (Math.random() < 0.4) {
              (w.dust || (w.dust = [])).push({ x: sp.x + Math.random() * sp.w, y: sp.y + 4, vx: (Math.random() - 0.5) * 60, vy: -30, alpha: 0.8 });
            }
          }
        }
      } else if (sp.type === 'LASER') {
        if (!sp.passed) {
          if (pBox.r > sp.x && pBox.l < sp.x + sp.w) {
            if (p.pose === 'ROLL') {
              sp.passed = true;
              engine.emit("HAZARD_LASER_PASSED", { x: sp.x });
            } else if (pBox.t < sp.beamY + 4 && pBox.b > sp.beamY - 4) {
              // Laser sweep strike
              p.health = Math.max(0, (p.health || 3) - 1);
              p.vx = Math.max(p.minSpeed, p.vx * 0.6);
              w.cameraShake = 16;
              sp.passed = true;
              if (p.health <= 0) state.gameOver = true;
            }
          }
        }
      }

      // Cleanup trailing offscreen set-pieces
      if (sp.x < w.cameraX - 400) {
        w.setPieces.splice(i, 1);
      }
    }
  },

  render: function(ctx, state, engine) {
    const w = state.world;
    const s = state.stats;

    // Render Sky Gradient Shift (Diegetic Adrenaline Flow)
    ctx.save();
    const r = Math.floor(18 + w.skyHue * (148 - 18));
    const g = Math.floor(12 + w.skyHue * (24 - 12));
    const b = Math.floor(36 + w.skyHue * (48 - 36));
    const grad = ctx.createLinearGradient(0, 48, 0, 552);
    grad.addColorStop(0, `rgb(${r}, ${g}, ${b})`);
    grad.addColorStop(1, '#080511');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 48, 800, 504);
    ctx.restore();

    // World Space Render with Screen Shake Context Isolation
    ctx.save();
    const shakeX = (Math.random() - 0.5) * w.cameraShake;
    const shakeY = (Math.random() - 0.5) * w.cameraShake;
    ctx.translate(-w.cameraX + shakeX, -w.cameraY + 280 + shakeY);

    // 1. Render Collapsing Bridges
    for (const sp of w.setPieces) {
      if (sp.type === 'COLLAPSE') {
        ctx.fillStyle = sp.dropped ? '#1a1926' : '#2d2c3f';
        ctx.strokeStyle = '#48455e';
        ctx.lineWidth = 2;
        ctx.fillRect(sp.x, sp.y, sp.w, sp.h);
        ctx.strokeRect(sp.x, sp.y, sp.w, sp.h);
        // Stress fractures
        if (sp.weightTimer > 0) {
          ctx.strokeStyle = '#e65c40';
          ctx.beginPath();
          ctx.moveTo(sp.x + sp.w * 0.3, sp.y);
          ctx.lineTo(sp.x + sp.w * 0.45, sp.y + sp.h * 0.7);
          ctx.stroke();
        }
      }
    }

    // 2. Render Glass Atriums
    for (const sp of w.setPieces) {
      if (sp.type === 'GLASS' && !sp.shattered) {
        ctx.fillStyle = 'rgba(74, 230, 242, 0.28)';
        ctx.strokeStyle = '#6ef6ff';
        ctx.lineWidth = 2;
        ctx.fillRect(sp.x, sp.y, sp.w, sp.h);
        ctx.strokeRect(sp.x, sp.y, sp.w, sp.h);
        // Architectural Muntin Bevels
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.45)';
        ctx.beginPath();
        ctx.moveTo(sp.x, sp.y + sp.h * 0.33); ctx.lineTo(sp.x + sp.w, sp.y + sp.h * 0.33);
        ctx.moveTo(sp.x, sp.y + sp.h * 0.66); ctx.lineTo(sp.x + sp.w, sp.y + sp.h * 0.66);
        ctx.stroke();
      }
    }

    // 3. Render Polygonal Glass Debris Shards
    for (const sh of w.shards) {
      ctx.save();
      ctx.translate(sh.x, sh.y);
      ctx.rotate(sh.rot);
      ctx.fillStyle = `rgba(110, 246, 255, ${sh.alpha})`;
      ctx.strokeStyle = `rgba(255, 255, 255, ${sh.alpha * 0.8})`;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(-sh.size, -sh.size * 0.5);
      ctx.lineTo(sh.size * 0.8, -sh.size * 0.2);
      ctx.lineTo(sh.size * 0.2, sh.size * 0.9);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    }

    // 4. Render Laser Bulkheads
    for (const sp of w.setPieces) {
      if (sp.type === 'LASER') {
        // Emitter Pillars
        ctx.fillStyle = '#1c1b26';
        ctx.fillRect(sp.x, sp.y, sp.w, sp.h);
        ctx.strokeStyle = '#e63946';
        ctx.strokeRect(sp.x, sp.y, sp.w, sp.h);
        // Oscillating Crimson Laser Beam
        const pulse = 1.5 + Math.sin(state.tick * 0.3) * 0.8;
        ctx.strokeStyle = 'rgba(255, 45, 85, 0.85)';
        ctx.lineWidth = pulse;
        ctx.beginPath();
        ctx.moveTo(sp.x - 30, sp.beamY);
        ctx.lineTo(sp.x + sp.w + 30, sp.beamY);
        ctx.stroke();
        // Inner Core Glow
        ctx.strokeStyle = '#ffffff';
        ctx.lineWidth = 1;
        ctx.stroke();
      }
    }
    ctx.restore();

    // 5. Steady HUD Ribbon (Sub-Top Left Reserved Zone: x: 16..320, y: 48..84)
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.save();
    ctx.textAlign = 'left';
    ctx.font = '700 11px monospace';
    ctx.fillStyle = '#85819c';
    ctx.fillText("ADRENALINE FLOW", 16, 62);

    // Flow Pip Multiplier Meter
    for (let pIdx = 0; pIdx < 4; pIdx++) {
      ctx.fillStyle = pIdx < s.flowTier ? '#ff2d55' : '#221f33';
      ctx.strokeStyle = '#443f5e';
      ctx.lineWidth = 1;
      ctx.fillRect(124 + pIdx * 18, 52, 14, 12);
      ctx.strokeRect(124 + pIdx * 18, 52, 14, 12);
    }
    ctx.fillStyle = s.flowTier > 0 ? '#ff4d6d' : '#85819c';
    ctx.fillText(`x${(1.0 + s.flowTier * 0.3).toFixed(1)}`, 204, 62);

    // Decay Indicator Line
    if (s.flowDecayTimer > 0) {
      ctx.fillStyle = '#ff2d55';
      const decayRatio = Math.max(0, s.flowDecayTimer / 3.5);
      ctx.fillRect(16, 69, 78 * decayRatio, 3);
    }
    ctx.restore();
  }
});
