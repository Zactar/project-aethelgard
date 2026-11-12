// Cohesive Milestone Plugin: v0.2.0 (Seismic Collapsing Viaducts, Security Laser Bulkheads & Camera Director)
window.StudioEngine.registerModule("Milestone_v0_2_0", {
  init: function(state, engine) {
    const w = state.world;
    w.viaductSegments = [];
    w.laserGates = [];
    w.debris = [];
    this.lastProcessedPlatX = 0;
  },

   attachSetPiecesToPlatforms: function(state) {
    const w = state.world;
    const plats = w.platforms || [];
    for (let i = 0; i < plats.length; i++) {
      const pl = plats[i];
      if (pl.x <= this.lastProcessedPlatX || pl.x < 500) continue;
      this.lastProcessedPlatX = pl.x;

      // 1. Add a Security Laser Bulkhead on rooftops with Atriums (Requires [DOWN/SHIFT] Tuck-Roll or precision jump!)
      if (pl.hasAtrium) {
        w.laserGates.push({
          x: pl.x + pl.w * 0.52,
          yTop: pl.y - 78,
          yBeam: pl.y - 26, // High enough to Tuck-Roll underneath!
          yBot: pl.y,
          passed: false,
          tripped: false
        });
      } else if (pl.w > 380) {
        // 2. Add a Seismic Collapsing Bridge Viaduct across the chasm after this rooftop!
        const segCount = 4;
        const segW = 28;
        for (let s = 0; s < segCount; s++) {
          w.viaductSegments.push({
            x: pl.x + pl.w + 8 + s * (segW + 4),
            y: pl.y,
            w: segW,
            h: 12,
            vy: 0,
            triggered: false,
            fallDelay: 0.08 + s * 0.05
          });
        }
      }
    }
  },

  update: function(dt, state, engine) {
    if (!state.running || state.paused) return;
    const p = state.player, w = state.world;
    this.attachSetPiecesToPlatforms(state);

    // 1. Update Seismic Collapsing Bridge Segments (Support player weight briefly, then fracture and drop!)
    for (let i = w.viaductSegments.length - 1; i >= 0; i--) {
      const seg = w.viaductSegments[i];
      if (!seg.triggered && p.x + 10 >= seg.x && p.x - 10 <= seg.x + seg.w && Math.abs(p.y - seg.y) < 18 && p.vy >= 0) {
        p.y = seg.y;
        p.vy = 0;
        p.grounded = true;
        p.coyoteTimer = 0.14;
        seg.triggered = true;
        w.cameraShake = Math.max(w.cameraShake || 0, 2.5);
        // Spawn concrete fracture debris
        for (let k = 0; k < 4; k++) {
          w.debris.push({
            x: seg.x + seg.w * 0.5, y: seg.y + 6,
            vx: (Math.random() - 0.5) * 90, vy: -40 + Math.random() * 60,
            size: 4 + Math.random() * 5, rot: Math.random() * 3, life: 0.9
          });
        }
      }
      if (seg.triggered) {
        seg.fallDelay -= dt;
        if (seg.fallDelay <= 0) {
          seg.vy += 820 * dt;
          seg.y += seg.vy * dt;
        }
      }
      if (seg.x < w.cameraX - 200 || seg.y > 650) {
        w.viaductSegments.splice(i, 1);
      }
    }

    // 2. Update Security Laser Bulkheads (Tuck-Roll underneath boosts Flow Streak!)
    for (let i = w.laserGates.length - 1; i >= 0; i--) {
      const lg = w.laserGates[i];
      if (!lg.passed && Math.abs(p.x - lg.x) < 18) {
        if (p.y <= lg.yBot + 4 && p.y >= lg.yTop) {
          if (p.pose === "ROLL" || p.rollTimer > 0) {
            // Clean Acrobatic Tuck-Roll underneath the security laser!
            lg.passed = true;
            p.flowStreak = (p.flowStreak || 1) + 1;
            state.score = (state.score || 0) + 300;
            engine.emit("LASER_EVADED", { x: lg.x, y: lg.yBeam });
          } else if (!lg.tripped && p.y > lg.yBeam - 8) {
            // Clipped the laser beam -> reset streak & slow speed slightly
            lg.tripped = true;
            lg.passed = true;
            p.flowStreak = 1;
            p.vx = Math.max(p.minSpeed || 240, p.vx * 0.78);
            w.cameraShake = 7.5;
          }
        }
      }
      if (lg.x < w.cameraX - 200) w.laserGates.splice(i, 1);
    }

    // 3. Update Polygonal Concrete Debris
    for (let i = w.debris.length - 1; i >= 0; i--) {
      const d = w.debris[i];
      d.vy += 650 * dt;
      d.x += d.vx * dt;
      d.y += d.vy * dt;
      d.rot += 5 * dt;
      d.life -= dt;
      if (d.life <= 0) w.debris.splice(i, 1);
    }
  },

  render: function(ctx, state, engine) {
    const w = state.world;
    const Assets = engine.Assets;
    if (!w) return;

    ctx.save();
    ctx.translate(0, -(w.cameraY || 0));

    // 1. Render Cantilevered Steel-Truss Collapsing Viaduct Segments
    for (let i = 0; i < (w.viaductSegments || []).length; i++) {
      const seg = w.viaductSegments[i];
      const sx = seg.x - w.cameraX;
      if (sx < -50 || sx > 850) continue;
      if (Assets && Assets.drawTrussViaduct) {
        Assets.drawTrussViaduct(ctx, sx, seg.y, seg.w, seg.h, seg.triggered);
      }
    }

    // 2. Render Security Laser Bulkheads (Crimson emitter pylon + horizontal laser beam)
    const pulse = 0.65 + Math.sin(performance.now() * 0.015) * 0.35;
    for (let i = 0; i < (w.laserGates || []).length; i++) {
      const lg = w.laserGates[i];
      const lx = lg.x - w.cameraX;
      if (lx < -50 || lx > 850) continue;

      // Beveled Chahi Security Pylon & Glowing Emitter Nodes
      if (Assets && Assets.drawChahiPolygon) {
        Assets.drawChahiPolygon(
          ctx,
          [[lx - 7, lg.yTop], [lx + 7, lg.yTop], [lx + 4, lg.yBeam], [lx - 4, lg.yBeam]],
          "#0f172a", "#f43f5e", 1.5
        );
      }
      ctx.fillStyle = lg.passed ? "#10b981" : "#f43f5e";
      ctx.beginPath();
      ctx.arc(lx - 22, lg.yBeam, 3, 0, Math.PI * 2);
      ctx.arc(lx + 22, lg.yBeam, 3, 0, Math.PI * 2);
      ctx.fill();

      // Glowing Horizontal Security Laser (Duck/Roll underneath!)
      if (!lg.tripped) {
        ctx.save();
        ctx.strokeStyle = lg.passed ? "#10b981" : "#f43f5e";
        ctx.shadowBlur = 12;
        ctx.shadowColor = ctx.strokeStyle;
        ctx.globalAlpha = pulse;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(lx - 22, lg.yBeam);
        ctx.lineTo(lx + 22, lg.yBeam);
        ctx.stroke();
        ctx.restore();
      }
    }

    // 3. Render Falling Concrete Debris Polygons
    for (let i = 0; i < (w.debris || []).length; i++) {
      const d = w.debris[i];
      ctx.save();
      ctx.translate(d.x - w.cameraX, d.y);
      ctx.rotate(d.rot);
      ctx.fillStyle = "#64748b";
      ctx.fillRect(-d.size * 0.5, -d.size * 0.5, d.size, d.size);
      ctx.restore();
    }

    ctx.restore();
  }
});
