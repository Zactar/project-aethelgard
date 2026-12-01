// Cohesive Milestone Plugin: v0.6.0
// Cohesive Milestone Plugin: v0.6.0 (Aethelian Phase-Shift Conduits, Temporal Ghost Decoys & Chromatic Polygon Disruption)
window.StudioEngine.registerModule("Milestone_v0_6_0", {
  init: function(state, engine) {
    const w = state.world;
    const p = state.player;

    p.gravityDir = p.gravityDir || 1;
    state.stats = state.stats || {};
    state.stats.kineticEnergy = state.stats.kineticEnergy || 0;

    w.conduits = w.conduits || [];
    w.ghosts = w.ghosts || [];
    w.pressurePlates = w.pressurePlates || [];
    w.crystalGates = w.crystalGates || [];
    w.shockwaves = w.shockwaves || [];

    // Pre-populate initial environmental conduit arcs, crystal gates, and pressure monoliths
    if (w.conduits.length === 0) {
      for (let i = 1; i <= 6; i++) {
        const cx = 950 * i + 400;
        const cy = 240 + ((i % 3) * 45);
        (w.conduits || (w.conduits = [])).push({
          x: cx,
          y: cy,
          r: 40,
          nx: -0.2,
          ny: -0.98,
          active: true,
          pulse: 0
        });
        (w.crystalGates || (w.crystalGates = [])).push({
          x: cx + 160,
          y: cy - 70,
          w: 22,
          h: 110,
          shattered: false,
          tint: "#4DEEEA"
        });
        (w.pressurePlates || (w.pressurePlates = [])).push({
          x: cx - 220,
          y: 388,
          w: 52,
          h: 8,
          active: false
        });
      }
    }

    // Spawn Temporal Ghost Decoy upon initiating high-speed roll
    engine.on("RUNNER_ROLL", (ev) => {
      const vMagnitude = Math.abs(p.vx);
      if (vMagnitude > 7.0) {
        const scarfCopy = Array.isArray(p.scarf) ? p.scarf.map(n => ({ x: n.x, y: n.y })) : [];
        (w.ghosts || (w.ghosts = [])).push({
          x: ev.x || p.x,
          y: ev.y || p.y,
          vx: p.vx * 0.85,
          life: 1.4,
          maxLife: 1.4,
          pose: "ROLL",
          animPhase: p.animPhase || 0,
          scarfNodes: scarfCopy
        });
      }
    });

    // Explosive glass cascade and radial chromatic shockwave upon crystalline obstacle breach
    engine.on("CRYSTAL_BREACH", (ev) => {
      w.cameraShake = Math.max(w.cameraShake || 0, 14);
      (w.shockwaves || (w.shockwaves = [])).push({
        x: ev.x,
        y: ev.y,
        radius: 8,
        maxRadius: 110,
        life: 0.45,
        maxLife: 0.45
      });

      // Scatter 18 sharp polygonal shards
      for (let k = 0; k < 18; k++) {
        const ang = (Math.PI * 2 * k) / 18 + (Math.random() - 0.5);
        const spd = 160 + Math.random() * 320;
        const size = 6 + Math.random() * 12;
        (w.shards || (w.shards = [])).push({
          x: ev.x + (Math.random() - 0.5) * 16,
          y: ev.y + (Math.random() - 0.5) * 40,
          vx: Math.cos(ang) * spd,
          vy: Math.sin(ang) * spd - 60,
          rot: Math.random() * Math.PI * 2,
          vRot: (Math.random() - 0.5) * 18,
          pts: [
            { x: -size * 0.5, y: -size * 0.8 },
            { x: size * 0.7, y: -size * 0.3 },
            { x: size * 0.4, y: size * 0.9 },
            { x: -size * 0.6, y: size * 0.4 }
          ],
          alpha: 1.0,
          color: k % 2 === 0 ? "#7DF9FF" : "#E0FFFF"
        });
      }
    });

    engine.on("RESET_RUN", () => {
      p.gravityDir = 1;
      w.ghosts.length = 0;
      w.shockwaves.length = 0;
      w.crystalGates.forEach(g => { g.shattered = false; });
      w.pressurePlates.forEach(pp => { pp.active = false; });
    });
  },

  update: function(dt, state, engine) {
    if (state.paused || state.gameOver) return;

    const p = state.player;
    const w = state.world;

    // Reset inverted gravity upon stable landing on brutalist rooftops
    if (p.grounded && p.gravityDir !== 1) {
      p.gravityDir = 1;
    }

    // 1. Aethelian Conduit Arc collision & Phase-Shift wall-run kinematics
    for (let i = 0; i < w.conduits.length; i++) {
      const c = w.conduits[i];
      c.pulse = (c.pulse + dt * 4.5) % (Math.PI * 2);

      const dx = p.x - c.x;
      const dy = p.y - c.y;
      const dist = Math.hypot(dx, dy);

      // Mid-leap / falling conduit traversal
      if (dist <= 42 && (p.pose === "LEAP" || p.pose === "FALL" || !p.grounded)) {
        p.gravityDir *= -1;
        p.vy = -Math.abs(p.vx) * 0.9 * Math.sign(p.gravityDir || 1);
        p.pose = "WALL_RUN";

        // Rotational dampening & stabilization
        p.vx = Math.sign(p.vx || 1) * Math.max(Math.abs(p.vx), 8.5);

        (w.shockwaves || (w.shockwaves = [])).push({
          x: c.x,
          y: c.y,
          radius: 12,
          maxRadius: 85,
          life: 0.38,
          maxLife: 0.38
        });

        // High-velocity exit crystal breach check
        if (Math.abs(p.vx) > 9.0) {
          for (let g = 0; g < w.crystalGates.length; g++) {
            const gate = w.crystalGates[g];
            if (!gate.shattered && Math.abs(p.x - gate.x) <= 60 && Math.abs(p.y - gate.y) <= 80) {
              gate.shattered = true;
              p.coyoteTimer = 0.14;
              p.flowStreak = (p.flowStreak || 0) + 1;
              p.shatteredCount = (p.shatteredCount || 0) + 1;
              engine.emit("CRYSTAL_BREACH", { x: gate.x, y: gate.y });
            }
          }
        }
      }

      // Recycle conduits infinitely forward
      if (c.x < w.cameraX - 300) {
        c.x += 5700;
        c.y = 230 + ((i * 47) % 120);
        if (w.crystalGates[i]) {
          w.crystalGates[i].x = c.x + 160;
          w.crystalGates[i].y = c.y - 70;
          w.crystalGates[i].shattered = false;
        }
        if (w.pressurePlates[i]) {
          w.pressurePlates[i].x = c.x - 220;
          w.pressurePlates[i].active = false;
        }
      }
    }

    // 2. Temporal Ghost Decoy kinematic advance, lifetime decay & tactical decoy intercepts
    for (let i = w.ghosts.length - 1; i >= 0; i--) {
      const g = w.ghosts[i];
      g.x += g.vx * dt;
      g.life -= dt;

      // Intercept hazard arrays (lasers, projectiles, orbital reticles)
      const hazards = w.lasers || w.bullets || w.projectiles || [];
      for (let h = hazards.length - 1; h >= 0; h--) {
        const haz = hazards[h];
        if (Math.abs(g.x - haz.x) < 32 && Math.abs(g.y - (haz.y || g.y)) < 40) {
          hazards.splice(h, 1);
          state.stats.kineticEnergy = (state.stats.kineticEnergy || 0) + 15;
          engine.emit("DECOY_INTERCEPT", { x: g.x, y: g.y });
          w.cameraShake = Math.max(w.cameraShake || 0, 7);
        }
      }

      // Activate weighted environmental pressure plates while decoy traverses them
      for (let pIdx = 0; pIdx < w.pressurePlates.length; pIdx++) {
        const plate = w.pressurePlates[pIdx];
        if (g.x >= plate.x - 12 && g.x <= plate.x + plate.w + 12 && Math.abs(g.y - plate.y) < 28) {
          plate.active = true;
        }
      }

      // Purge without garbage collection churn
      if (g.life <= 0) {
        w.ghosts.splice(i, 1);
      }
    }

    // Decay active radial shockwaves
    for (let s = w.shockwaves.length - 1; s >= 0; s--) {
      const sw = w.shockwaves[s];
      sw.life -= dt;
      sw.radius += ((sw.maxRadius - sw.radius) * dt * 9);
      if (sw.life <= 0) {
        w.shockwaves.splice(s, 1);
      }
    }
  },

  renderSky: function(ctx, state, engine) {
    const vxVal = Math.abs(state.player.vx || 0);
    // Velocity-driven horizon sky-tint shifts between twilight cyan (#0A192F) and violent mauve (#3D0C2E)
    const skyLerp = Math.min(1.0, vxVal / 14.0 > 1.0 ? Math.min(1.0, (vxVal - 200) / 340) : vxVal / 14.0);

    const r1 = Math.round(10 + (61 - 10) * skyLerp);
    const g1 = Math.round(25 + (12 - 25) * skyLerp);
    const b1 = Math.round(47 + (46 - 47) * skyLerp);

    const r2 = Math.round(2 + (30 - 2) * skyLerp);
    const g2 = Math.round(6 + (4 - 6) * skyLerp);
    const b2 = Math.round(14 + (18 - 14) * skyLerp);

    const grad = ctx.createLinearGradient(0, 48, 0, 552);
    grad.addColorStop(0, `rgb(${r2},${g2},${b2})`);
    grad.addColorStop(1, `rgb(${r1},${g1},${b1})`);

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 48, 800, 504); // Strictly inside 2.35:1 viewport
    ctx.clip();
    ctx.fillStyle = grad;
    /* [SelfHealer v7.0: stripped full-viewport fillRect wipe to preserve v0.1.0 world & player] */
    ctx.restore();
  },

  renderWorldFloor: function(ctx, state, engine) {
    const w = state.world;
    ctx.save();
    ctx.translate(-w.cameraX, -w.cameraY);

    // Render weighted pressure monoliths
    for (let i = 0; i < w.pressurePlates.length; i++) {
      const pl = w.pressurePlates[i];
      ctx.fillStyle = pl.active ? "#00FFFF" : "#1B2A4A";
      ctx.fillRect(pl.x, pl.y + (pl.active ? 3 : 0), pl.w, pl.h - (pl.active ? 3 : 0));
      ctx.strokeStyle = pl.active ? "#FFFFFF" : "#4A7C9B";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(pl.x, pl.y + (pl.active ? 3 : 0), pl.w, pl.h - (pl.active ? 3 : 0));
    }

    // Render crystalline obstacle gates with flat-shaded Chahi polygon aesthetics
    for (let j = 0; j < w.crystalGates.length; j++) {
      const cg = w.crystalGates[j];
      if (!cg.shattered) {
        const poly = [
          { x: cg.x, y: cg.y },
          { x: cg.x + cg.w, y: cg.y + 12 },
          { x: cg.x + cg.w, y: cg.y + cg.h },
          { x: cg.x, y: cg.y + cg.h - 14 }
        ];
        if (engine.Assets && typeof engine.Assets.drawChahiPolygon === "function") {
          engine.Assets.drawChahiPolygon(ctx, poly, "rgba(77, 238, 234, 0.45)", "#FFFFFF", 2);
        } else {
          ctx.fillStyle = "rgba(77, 238, 234, 0.45)";
          ctx.beginPath();
          ctx.moveTo(poly[0].x, poly[0].y);
          for (let k = 1; k < poly.length; k++) ctx.lineTo(poly[k].x, poly[k].y);
          ctx.closePath();
          ctx.fill();
          ctx.strokeStyle = "#FFFFFF";
          ctx.lineWidth = 2;
          ctx.stroke();
        }
      }
    }
    ctx.restore();
  },

  renderEntities: function(ctx, state, engine) {
    const w = state.world;
    ctx.save();
    ctx.translate(-w.cameraX, -w.cameraY);

    // 1. Render shimmering Aethelian Phase-Shift Conduit Rifts
    for (let i = 0; i < w.conduits.length; i++) {
      const c = w.conduits[i];
      const r = c.r + Math.sin(c.pulse) * 4;
      ctx.save();
      ctx.beginPath();
      ctx.ellipse(c.x, c.y, r * 0.4, r, Math.PI / 4, 0, Math.PI * 2);
      ctx.strokeStyle = "#4DEEEA";
      ctx.lineWidth = 3;
      ctx.shadowColor = "#00FFFF";
      ctx.shadowBlur = 12;
      ctx.stroke();

      ctx.beginPath();
      ctx.ellipse(c.x, c.y, r * 0.2, r * 0.8, -Math.PI / 4, 0, Math.PI * 2);
      ctx.strokeStyle = "#FF3366";
      ctx.lineWidth = 1.5;
      ctx.stroke();
      ctx.restore();
    }

    // 2. Render Temporal Ghost Decoy afterimages
    for (let k = 0; k < w.ghosts.length; k++) {
      const gh = w.ghosts[k];
      const alpha = Math.max(0, gh.life / gh.maxLife);
      ctx.save();
      ctx.globalAlpha = alpha * 0.8;
      ctx.globalCompositeOperation = "screen";
      if (engine.Assets && typeof engine.Assets.drawArticulatedRunner === "function") {
        engine.Assets.drawArticulatedRunner(ctx, gh.x, gh.y, gh.pose, gh.animPhase, gh.vx, 0, {
          isAfterimage: true,
          silhouetteColor: "#33F3FF"
        });
      }
      ctx.restore();
    }

    ctx.restore();
  },

  renderLighting: function(ctx, state, engine) {
    const w = state.world;
    if (w.shockwaves.length === 0) return;

    ctx.save();
    ctx.translate(-w.cameraX, -w.cameraY);

    // Radial shockwave distortion at conduit rifts with chromatic aberration offset
    for (let i = 0; i < w.shockwaves.length; i++) {
      const sw = w.shockwaves[i];
      const swAlpha = Math.max(0, sw.life / sw.maxLife);

      // Red shift (x: -3px)
      ctx.beginPath();
      ctx.arc(sw.x - 3, sw.y, sw.radius, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(255, 30, 80, ${swAlpha * 0.7})`;
      ctx.lineWidth = 4;
      ctx.stroke();

      // Blue shift (x: +3px)
      ctx.beginPath();
      ctx.arc(sw.x + 3, sw.y, sw.radius, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(0, 240, 255, ${swAlpha * 0.7})`;
      ctx.lineWidth = 3;
      ctx.stroke();
    }
    ctx.restore();
  }
});
