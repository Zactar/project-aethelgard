// Cohesive Milestone Plugin: v0.8.0
window.StudioEngine.registerModule("Milestone_v0_8_0", {
  init: function(state) {
    const w = state.world, p = state.player;
    p.thermalOvercharge = p.thermalOvercharge || 0;
    p.isRailGrinding = false;
    w.shardRails = w.shardRails || [];
    w.updrafts = w.updrafts || [];
    w.embers = w.embers || [];
    w.shockwaves = w.shockwaves || [];

    if (!w.shardRails.length) {
      for (let i = 0; i < 6; i++) {
        const sx = 1400 + i * 1800, sy = 330, ex = sx + 420, ey = 420;
        (w.shardRails || (w.shardRails = [])).push({ x1: sx, y1: sy, x2: ex, y2: ey, angle: Math.atan2(ey - sy, ex - sx) });
      }
    }
    if (!w.updrafts.length) {
      for (let i = 0; i < 5; i++) {
        (w.updrafts || (w.updrafts = [])).push({ x: 2100 + i * 1900, width: 140, topY: 100, bottomY: 480, liftForce: 820, active: true });
      }
    }
  },

  update: function(dt, state, engine) {
    if (state.paused) return;
    const p = state.player, w = state.world;
    const keys = state.keys || {};
    const rollHeld = keys.down || keys.action || p.rollTimer > 0;
    p.isRailGrinding = false;

    // 1. Crystalline Shard-Rail Grinding
    for (let i = 0; i < w.shardRails.length; i++) {
      const r = w.shardRails[i];
      if (p.x >= r.x1 && p.x <= r.x2) {
        const expectedY = r.y1 + (p.x - r.x1) * Math.tan(r.angle);
        if (rollHeld && Math.abs((p.y + 32) - expectedY) <= 24 && p.vy >= -40) {
          p.y = expectedY - 32;
          p.vy = 0;
          p.grounded = true;
          p.state = "RAIL_GRIND";
          p.pose = "ROLL";
          p.isRailGrinding = true;
          p.vx = Math.min(680, p.vx + 280 * dt);
          if (Math.random() < 0.6) {
            (w.polyParticles || (w.polyParticles = [])).push({
              x: p.x + 12, y: p.y + 32,
              vx: -p.vx * 0.4 + (Math.random() - 0.5) * 120, vy: -60 - Math.random() * 120,
              rot: Math.random() * 6.28, vrot: 12, size: 3 + Math.random() * 3,
              life: 0.25, maxLife: 0.25, color: "#61e2ff"
            });
          }
          if (p.jumpBuffer > 0 || keys.jump) {
            p.jumpBuffer = 0;
            p.vy = -540;
            p.vx = Math.min(780, p.vx * 1.15);
            p.grounded = false;
            p.pose = "LEAP";
            p.state = "JUMP";
            w.cameraShake = Math.max(w.cameraShake || 0, 7.0);
            (w.shockwaves || (w.shockwaves = [])).push({ x: p.x, y: p.y + 16, radius: 10, maxRadius: 260, life: 1.0, decay: 1.8 });
            engine.emit("APEX_LEAP", { x: p.x, y: p.y, speed: p.vx });
          }
          break;
        }
      }
    }

    // 2. Geothermal Atmospheric Updrafts & Gliding
    for (let i = 0; i < w.updrafts.length; i++) {
      const u = w.updrafts[i];
      if (u.active && p.x + 24 >= u.x && p.x <= u.x + u.width) {
        if (p.y >= u.topY && p.y <= u.bottomY && !p.grounded && !p.isRailGrinding) {
          p.vy = Math.max(-420, p.vy - u.liftForce * dt);
          p.state = "GLIDE";
          p.pose = "LEAP";
          p.thermalOvercharge = Math.max(0, p.thermalOvercharge - 45 * dt);
        }
        if (Math.random() < 0.35) {
          (w.embers || (w.embers = [])).push({
            x: u.x + Math.random() * u.width, y: u.bottomY - Math.random() * 40,
            vy: -180 - Math.random() * 80, vx: (Math.random() - 0.5) * 30,
            size: 2 + Math.random() * 3, life: 1.1, maxLife: 1.1
          });
        }
      }
    }

    // Updraft Embers Lifecycle
    for (let i = w.embers.length - 1; i >= 0; i--) {
      const e = w.embers[i];
      e.x += e.vx * dt; e.y += e.vy * dt; e.life -= dt;
      if (e.life <= 0) w.embers.splice(i, 1);
    }

    // 3. Prismatic Refraction Shockwaves Decay
    for (let i = w.shockwaves.length - 1; i >= 0; i--) {
      const s = w.shockwaves[i];
      s.radius += 520 * dt;
      s.life -= (s.decay || 1.8) * dt;
      if (s.life <= 0 || s.radius >= s.maxRadius) w.shockwaves.splice(i, 1);
    }
  },

  renderWorldFloor: function(ctx, state, engine) {
    const w = state.world, camX = w.cameraX || 0, camY = w.cameraY || 0;
    ctx.save();
    ctx.translate(-camX, -camY);

    // Render Shard-Rails (Slanted faceted vector geometry)
    for (let i = 0; i < w.shardRails.length; i++) {
      const r = w.shardRails[i];
      const pts = [
        { x: r.x1, y: r.y1 }, { x: r.x2, y: r.y2 },
        { x: r.x2, y: r.y2 + 10 }, { x: r.x1, y: r.y1 + 10 }
      ];
      if (engine.Assets && engine.Assets.drawChahiPolygon) {
        engine.Assets.drawChahiPolygon(ctx, pts, "#182230", "#61e2ff", 2);
      } else {
        ctx.fillStyle = "#182230"; ctx.strokeStyle = "#61e2ff"; ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(r.x1, r.y1); ctx.lineTo(r.x2, r.y2);
        ctx.lineTo(r.x2, r.y2 + 10); ctx.lineTo(r.x1, r.y1 + 10); ctx.closePath();
        ctx.fill(); ctx.stroke();
      }
    }

    // Render Geothermal Updraft Columns
    for (let i = 0; i < w.updrafts.length; i++) {
      const u = w.updrafts[i];
      const grad = ctx.createLinearGradient(u.x, u.bottomY, u.x, u.topY);
      grad.addColorStop(0, "rgba(255, 110, 40, 0.22)");
      grad.addColorStop(1, "rgba(255, 200, 80, 0.0)");
      ctx.fillStyle = grad;
      ctx.fillRect(u.x, u.topY, u.width, u.bottomY - u.topY);
    }
    ctx.restore();
  },

  renderLighting: function(ctx, state, engine) {
    const w = state.world, camX = w.cameraX || 0, camY = w.cameraY || 0;
    ctx.save();
    ctx.translate(-camX, -camY);
    ctx.globalCompositeOperation = "lighter";

    // Polygonal Embers
    for (let i = 0; i < w.embers.length; i++) {
      const e = w.embers[i], a = Math.max(0, e.life / e.maxLife);
      ctx.fillStyle = `rgba(255, 150, 50, ${a * 0.8})`;
      ctx.beginPath();
      ctx.arc(e.x, e.y, e.size, 0, 6.28);
      ctx.fill();
    }

    // Prismatic Refraction Shockwaves (12-sided concentric Chahi polygons)
    for (let i = 0; i < w.shockwaves.length; i++) {
      const s = w.shockwaves[i], a = Math.max(0, s.life);
      const ptsInner = [], ptsOuter = [];
      const segs = 12, rOut = s.radius, rIn = Math.max(0, s.radius - 16);
      for (let k = 0; k < segs; k++) {
        const theta = (k / segs) * 6.283;
        ptsOuter.push({ x: s.x + Math.cos(theta) * rOut, y: s.y + Math.sin(theta) * rOut });
        ptsInner.push({ x: s.x + Math.cos(theta) * rIn, y: s.y + Math.sin(theta) * rIn });
      }
      if (engine.Assets && engine.Assets.drawChahiPolygon) {
        engine.Assets.drawChahiPolygon(ctx, ptsOuter, `rgba(97, 226, 255, ${a * 0.25})`, `rgba(255, 255, 255, ${a * 0.7})`, 1.5);
      } else {
        ctx.strokeStyle = `rgba(97, 226, 255, ${a * 0.7})`;
        ctx.lineWidth = 2;
        ctx.beginPath();
        for (let k = 0; k < segs; k++) {
          const pt = ptsOuter[k];
          k === 0 ? ctx.moveTo(pt.x, pt.y) : ctx.lineTo(pt.x, pt.y);
        }
        ctx.closePath();
        ctx.stroke();
      }
    }
    ctx.restore();
  },

  renderHUD: function(ctx, state) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#000000";
    ctx.fillRect(0, 0, 800, 48); // Top Cinema Bar Strict Safe Zone
    ctx.fillRect(0, 552, 800, 48); // Bottom Cinema Bar Safe Zone

    // Discrete Slot Columns across top letterbox (Fixes HUD String Overlap Bug)
    ctx.font = "bold 13px monospace";
    ctx.textAlign = "left";
    ctx.fillStyle = "#61e2ff";
    ctx.fillText("VELOCITY: " + Math.floor(state.player.vx) + " PX/S", 32, 28);

    ctx.textAlign = "center";
    ctx.fillStyle = "#ffb03a";
    const streak = state.player.flowStreak || 1;
    ctx.fillText("FLOW STREAK: x" + streak.toFixed(1), 400, 28);

    ctx.textAlign = "right";
    ctx.fillStyle = "#ffffff";
    const nextRift = Math.max(0, 1600 - (Math.floor(state.world.distanceMeters || 0) % 1600));
    ctx.fillText("NEXT RIFT: " + nextRift + "M", 768, 28);

    // Bottom Bar Prompts
    ctx.textAlign = "left";
    ctx.fillStyle = "#708090";
    ctx.font = "11px monospace";
    ctx.fillText("[SPACE/W] APEX LEAP   [SHIFT/S] RAIL GRIND / ROLL", 32, 578);
  }
});
