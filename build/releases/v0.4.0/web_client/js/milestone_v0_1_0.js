// Cohesive Milestone Plugin: v0.1.0 (Rotoscoped Skeletal Runner, Coyote-Time Single-Button Flow & Chahi Parallax Polygons)
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  init: function(state, engine) {
    const p = state.player;
    const w = state.world;

    state.paused = false;
    state.gameOver = false;
    state.score = 0;

    // Runner Kinematic State (Canabalt + Prince of Persia fluidity)
    p.x = 160;
    p.y = 340;
    p.vx = 290;
    p.vy = 0;
    p.minSpeed = 240;
    p.maxSpeed = 540;
    p.accel = 26;
    p.gravity = 1380;
    p.jumpForce = -540;
    p.grounded = false;
    p.coyoteTimer = 0;
    p.jumpBuffer = 0;
    p.JumpHeld = false;
    p.pose = "RUN";        // 'RUN' | 'LEAP' | 'FALL' | 'LEDGE_MANTLE' | 'ROLL'
    p.animPhase = 0;
    p.mantleTimer = 0;
    p.rollTimer = 0;
    p.flowStreak = 0;
    p.shatteredCount = 0;

    // World & Camera State
    w.cameraX = 0;
    w.cameraY = 0;
    w.distanceMeters = 0;
    w.cameraShake = 0;
    w.hitStop = 0;
    w.timeScale = 1.0;
    w.slowMoTimer = 0;
    w.platforms = [];
    w.glassPanes = [];
    w.shards = [];
    w.birds = [];
    w.dust = [];
    w.bgMountains = [];
    w.bgMonoliths = [];
    w.nextSpawnX = 0;

    // Seed 4-Layer Chahi Polygonal Parallax Backdrop
    for (let i = 0; i < 14; i++) {
      w.bgMountains.push({
        x: i * 180,
        w: 220 + (i % 3) * 70,
        h: 150 + ((i * 37) % 110)
      });
      w.bgMonoliths.push({
        x: i * 150 + 40,
        w: 48 + (i % 4) * 22,
        h: 180 + ((i * 53) % 140),
        spire: (i % 2 === 0)
      });
    }

    this.generateInitialCourse(state);

    // Responsive Single-Button Jump Buffer + Acrobatic Roll Input Hooks
    engine.on("KEYDOWN", (ev) => {
      if (ev.code === "Space" || ev.code === "ArrowUp" || ev.code === "KeyW") {
        p.jumpBuffer = 0.14; // 140ms Jump Input Buffer
        p.JumpHeld = true;
      } else if (ev.code === "ArrowDown" || ev.code === "KeyS" || ev.code === "ShiftLeft" || ev.code === "ShiftRight" || ev.code === "KeyE") {
        if (p.rollTimer <= 0 && p.mantleTimer <= 0) {
          p.rollTimer = 0.42;
          p.pose = "ROLL";
          if (!p.grounded && p.vy < 220) p.vy = 320; // Fast-fall into tuck roll
          engine.emit("RUNNER_ROLL", { x: p.x, y: p.y });
        }
      }
    });

    engine.on("KEYUP", (ev) => {
      if (ev.code === "Space" || ev.code === "ArrowUp" || ev.code === "KeyW") {
        p.JumpHeld = false;
        // Variable Jump Height Cut (Release early for precision short hop)
        if (p.vy < -180) {
          p.vy *= 0.56;
        }
      }
    });

    engine.on("POINTER_DOWN", () => {
      p.jumpBuffer = 0.14;
      p.JumpHeld = true;
    });
  },

  generateInitialCourse: function(state) {
    const w = state.world;
    w.platforms = [];
    w.glassPanes = [];
    w.birds = [];
    w.nextSpawnX = 0;

    // Opening Launch Citadel Rooftop
    this.appendRooftop(state, 0, 740, 390, false);
    for (let i = 0; i < 6; i++) {
      this.spawnNextRooftop(state);
    }
  },

  appendRooftop: function(state, x, width, topY, hasAtrium) {
    const w = state.world;
    const plat = {
      x: x,
      w: width,
      y: topY,
      h: 560 - topY,
      hasAtrium: hasAtrium,
      roofH: hasAtrium ? 86 : 0,
      pillars: []
    };

    if (hasAtrium) {
      // Entry and Exit Shattering Cyan Glass Atrium Windows!
      w.glassPanes.push(
        { x: x + 18, y: topY - 82, w: 10, h: 82, shattered: false },
        { x: x + width - 28, y: topY - 82, w: 10, h: 82, shattered: false }
      );
    } else if (width > 340) {
      // Spawn a flock of perched geometric birds on open rooftops
      const flockX = x + width * 0.55;
      for (let b = 0; b < 5; b++) {
        w.birds.push({
          x: flockX + b * 14,
          y: topY - 2,
          vx: 0, vy: 0,
          scared: false,
          wingPhase: b * 1.1
        });
      }
    }

    w.platforms.push(plat);
    w.nextSpawnX = x + width;
  },

  spawnNextRooftop: function(state) {
    const w = state.world, p = state.player;
    const speedRatio = Math.min(1, (p.vx || 300) / 500);
    const gap = 85 + Math.random() * (75 + speedRatio * 65);
    const width = 340 + Math.random() * 380;
    const prevY = w.platforms.length > 0 ? w.platforms[w.platforms.length - 1].y : 390;
    const deltaY = (Math.random() - 0.48) * 90;
    const topY = Math.max(265, Math.min(455, prevY + deltaY));
    const hasAtrium = Math.random() < 0.55;

    this.appendRooftop(state, w.nextSpawnX + gap, width, topY, hasAtrium);
  },

  shatterGlass: function(state, engine, pane, runnerVx) {
    const w = state.world, p = state.player;
    pane.shattered = true;
    p.shatteredCount = (p.shatteredCount || 0) + 1;
    p.flowStreak = (p.flowStreak || 0) + 1;
    state.score = Math.floor((state.score || 0) + 250 * p.flowStreak);
    w.cameraShake = 6.5;
    w.slowMoTimer = 0.08; // Brief cinematic impact frame

    // Spawn 18 spinning polygonal Chahi glass shards
    for (let i = 0; i < 18; i++) {
      const spreadY = pane.y + (i / 18) * pane.h;
      w.shards.push({
        x: pane.x + 4,
        y: spreadY,
        vx: runnerVx * (0.65 + Math.random() * 0.55) + (Math.random() - 0.2) * 120,
        vy: -140 + (Math.random() - 0.5) * 260,
        rot: Math.random() * Math.PI * 2,
        vRot: (Math.random() - 0.5) * 14,
        size: 4 + Math.random() * 6,
        life: 1.2
      });
    }
    engine.emit("GLASS_SHATTERED", { x: pane.x, y: pane.y + pane.h * 0.5, streak: p.flowStreak });
  },

  update: function(dt, state, engine) {
    if (!state.running || state.paused) return;
    const p = state.player, w = state.world;

    // Cinematic Slow-Motion Impact Scaling
    if (w.slowMoTimer > 0) {
      w.slowMoTimer = Math.max(0, w.slowMoTimer - dt);
      dt *= 0.45;
    }

    // 1. Update Coyote Time, Jump Buffer & Roll/Mantle Timers
    if (p.coyoteTimer > 0) p.coyoteTimer = Math.max(0, p.coyoteTimer - dt);
    if (p.jumpBuffer > 0) p.jumpBuffer = Math.max(0, p.jumpBuffer - dt);
    if (p.rollTimer > 0) p.rollTimer = Math.max(0, p.rollTimer - dt);

    // Handle Ledge-Mantle Climb Animation
    if (p.mantleTimer > 0) {
      p.mantleTimer -= dt;
      p.pose = "LEDGE_MANTLE";
      p.y -= 115 * dt;
      p.x += 120 * dt;
      if (p.mantleTimer <= 0) {
        p.grounded = true;
        p.vy = 0;
        p.pose = "RUN";
      }
    } else {
      // Auto-accelerate horizontal sprint velocity (Canabalt momentum)
      const targetMax = p.maxSpeed + Math.min(120, (p.flowStreak || 0) * 15);
      p.vx = Math.min(targetMax, p.vx + p.accel * dt);
      const prevY = p.y;

      // Execute Buffered Jump if Grounded or within 120ms Coyote Time!
      if (p.jumpBuffer > 0 && (p.grounded || p.coyoteTimer > 0)) {
        p.vy = p.jumpForce - Math.min(60, (p.vx - 260) * 0.18);
        p.grounded = false;
        p.coyoteTimer = 0;
        p.jumpBuffer = 0;
        p.rollTimer = 0;
        p.pose = "LEAP";
        // Emit launch foot-sparks
        for (let i = 0; i < 8; i++) {
          w.dust.push({
            x: p.x - i * 3, y: p.y,
            vx: -p.vx * 0.3 + (Math.random() - 0.5) * 60,
            vy: -30 - Math.random() * 50,
            color: "#38bdf8", life: 0.32
          });
        }
        engine.emit("RUNNER_LEAP", { x: p.x, y: p.y, vx: p.vx });
      }

      // Apply Gravity
      p.vy += p.gravity * dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;

      // 2. Resolve Rooftop Landing & Contextual Prince-of-Persia Ledge-Mantle!
      p.grounded = false;
      for (let i = 0; i < w.platforms.length; i++) {
        const pl = w.platforms[i];
        if (p.x + 10 >= pl.x && p.x - 10 <= pl.x + pl.w) {
          // Standard Top Surface Landing
          if (prevY <= pl.y + 8 && p.y >= pl.y && p.vy >= 0) {
            const impactVy = p.vy;
            p.y = pl.y;
            p.vy = 0;
            p.grounded = true;
            p.coyoteTimer = 0.12; // Refresh 120ms Coyote Time
            if (impactVy > 460) {
              // High-altitude drop automatically transitions into a smooth Prince-of-Persia landing Tuck-Roll!
              p.rollTimer = 0.34;
              p.pose = "ROLL";
              w.cameraShake = 4.0;
            }
            break;
          }
          // Automatic Contextual Ledge-Mantle (Catching front upper 30px lip of a building!)
          if (!p.grounded && Math.abs(p.x - pl.x) < 18 && p.y > pl.y && p.y <= pl.y + 32 && p.vy > -120) {
            p.x = pl.x + 4;
            p.y = pl.y + 16;
            p.vy = 0;
            p.vx = Math.max(p.minSpeed, p.vx * 0.82);
            p.mantleTimer = 0.15;
            p.pose = "LEDGE_MANTLE";
            p.flowStreak = (p.flowStreak || 0) + 1;
            engine.emit("RUNNER_MANTLE", { x: p.x, y: pl.y });
            break;
          }
        }
      }

      // 3. Update Runner Pose & Rotoscoped Stride Phase
      if (p.rollTimer > 0) {
        p.pose = "ROLL";
        p.animPhase += dt * 14;
      } else if (p.grounded) {
        p.pose = "RUN";
        p.animPhase += dt * (p.vx * 0.042);
        if (Math.random() < 0.35) {
          w.dust.push({
            x: p.x - 6, y: p.y - 1,
            vx: -p.vx * 0.25, vy: -12 - Math.random() * 18,
            color: "#94a3b8", life: 0.25
          });
        }
      } else {
        p.pose = p.vy < 40 ? "LEAP" : "FALL";
        p.animPhase += dt * 6;
      }
    }

    // 4. Shatter Glass Atrium Windows on Contact & Startle Perched Birds
    for (let i = 0; i < w.glassPanes.length; i++) {
      const g = w.glassPanes[i];
      if (!g.shattered && Math.abs(p.x - g.x) < 22 && p.y > g.y && p.y <= g.y + g.h + 12) {
        this.shatterGlass(state, engine, g, p.vx);
      }
    }

    for (let i = w.birds.length - 1; i >= 0; i--) {
      const b = w.birds[i];
      if (!b.scared && Math.hypot(p.x - b.x, p.y - b.y) < 155) {
        b.scared = true;
        b.vx = p.vx * 0.55 + 90 + Math.random() * 80;
        b.vy = -130 - Math.random() * 90;
      }
      if (b.scared) {
        b.x += b.vx * dt;
        b.y += b.vy * dt;
        b.wingPhase += dt * 22;
      }
      if (b.x < w.cameraX - 100 || b.y < -50) w.birds.splice(i, 1);
    }

    // 5. Update Spinning Polygonal Glass Shards & Footstep Dust
    for (let i = w.shards.length - 1; i >= 0; i--) {
      const s = w.shards[i];
      s.vy += 680 * dt;
      s.x += s.vx * dt;
      s.y += s.vy * dt;
      s.rot += s.vRot * dt;
      s.life -= dt;
      if (s.life <= 0) w.shards.splice(i, 1);
    }
    for (let i = w.dust.length - 1; i >= 0; i--) {
      const d = w.dust[i];
      d.x += d.vx * dt;
      d.y += d.vy * dt;
      d.life -= dt;
      if (d.life <= 0) w.dust.splice(i, 1);
    }

    // 6. Chasm Fall Recovery (Seamless Cinematic Respawn with Streak Reset)
    if (p.y > 610) {
      const safePlat = w.platforms.find(pl => pl.x + pl.w > p.x + 40) || w.platforms[w.platforms.length - 1];
      if (safePlat) {
        p.x = safePlat.x + 48;
        p.y = safePlat.y - 10;
        p.vy = 0;
        p.vx = p.minSpeed + 30;
        p.flowStreak = 0;
        p.grounded = true;
        w.cameraShake = 9;
        engine.emit("RUNNER_RESPAWN", { x: p.x, y: p.y });
      }
    }

    // 7. Advance Camera & Stream Procedural Brutalist Skyline Ahead
    const lookahead = 175 + Math.min(70, (p.vx - 250) * 0.22);
    w.cameraX = p.x - lookahead;
    const targetCamY = Math.max(-35, Math.min(35, (p.y - 360) * 0.25));
    w.cameraY += (targetCamY - w.cameraY) * Math.min(1, dt * 6);

    w.distanceMeters = Math.floor(p.x / 18);
    state.score = Math.max(state.score || 0, w.distanceMeters * 10 + (p.shatteredCount || 0) * 250);

    while (w.nextSpawnX < w.cameraX + 1200) {
      this.spawnNextRooftop(state);
    }
    if (w.platforms.length > 10 && w.platforms[0].x + w.platforms[0].w < w.cameraX - 400) {
      w.platforms.shift();
    }
  },

  render: function(ctx, state, engine) {
    const p = state.player, w = state.world;
    const Assets = engine.Assets;

    ctx.save();
    // 1. Another-World Twilight Sky Gradient (Shifts with Flow Streak)
    const skyGrad = ctx.createLinearGradient(0, 48, 0, 552);
    const highFlow = (p.flowStreak || 0) >= 3;
    skyGrad.addColorStop(0, highFlow ? "#1a0b2e" : "#070b19");
    skyGrad.addColorStop(0.62, highFlow ? "#3b1239" : "#111a30");
    skyGrad.addColorStop(1, highFlow ? "#9d174d" : "#1e293b");
    ctx.fillStyle = skyGrad;
    ctx.fillRect(0, 48, 800, 504);

    // Low Alien Crescent Moon / Sun Disc
    ctx.fillStyle = "rgba(251, 146, 60, 0.16)";
    ctx.beginPath(); ctx.arc(620, 185, 78, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "rgba(254, 215, 170, 0.28)";
    ctx.beginPath(); ctx.arc(620, 185, 52, 0, Math.PI * 2); ctx.fill();

    // Apply World Camera Shake inside the 2.35:1 Viewport
    ctx.save();
    if (w.cameraShake > 0.2 && !state.paused) {
      ctx.translate((Math.random() - 0.5) * w.cameraShake, (Math.random() - 0.5) * w.cameraShake - w.cameraY);
    } else {
      ctx.translate(0, -w.cameraY);
    }

    // 2. Parallax Layer 1 (0.15x): Chahi Flat-Shaded Polygonal Mountain Ridges
    const cam1 = w.cameraX * 0.15;
    for (let i = 0; i < w.bgMountains.length; i++) {
      const m = w.bgMountains[i];
      const sx = ((m.x - cam1) % 2400 + 2400) % 2400 - 200;
      const base = 555;
      if (Assets && Assets.drawChahiPolygon) {
        Assets.drawChahiPolygon(
          ctx,
          [[sx, base], [sx + m.w * 0.44, base - m.h], [sx + m.w, base]],
          "#0b1122", "rgba(56, 189, 248, 0.18)", 1
        );
        // Faceted shadow half of mountain
        Assets.drawChahiPolygon(
          ctx,
          [[sx + m.w * 0.44, base - m.h], [sx + m.w * 0.58, base], [sx + m.w, base]],
          "#070b17", null, 0
        );
      }
    }

    // 3. Parallax Layer 2 (0.38x): Brutalist Alien Monolith Towers
    const cam2 = w.cameraX * 0.38;
    for (let i = 0; i < w.bgMonoliths.length; i++) {
      const b = w.bgMonoliths[i];
      const sx = ((b.x - cam2) % 2100 + 2100) % 2100 - 150;
      const topY = 555 - b.h;
      if (Assets && Assets.drawChahiPolygon) {
        Assets.drawChahiPolygon(
          ctx,
          [[sx, 555], [sx, topY + 14], [sx + b.w * 0.65, topY], [sx + b.w, topY + 18], [sx + b.w, 555]],
          "#0f172a", "rgba(251, 146, 60, 0.25)", 1.2
        );
      }
    }

    // 3.5 Atmospheric Horizon Haze Layer (Separates distant monoliths from active playfield!)
    const hazeGrad = ctx.createLinearGradient(0, 320, 0, 555);
    hazeGrad.addColorStop(0, "rgba(15, 23, 42, 0.0)");
    hazeGrad.addColorStop(1, highFlow ? "rgba(157, 23, 77, 0.28)" : "rgba(56, 189, 248, 0.16)");
    ctx.fillStyle = hazeGrad;
    ctx.fillRect(0, 320, 800, 235);

    // 4. Foreground Playfield (1.0x): High-Fidelity Chahi Brutalist Architecture
    for (let i = 0; i < w.platforms.length; i++) {
      const pl = w.platforms[i];
      const sx = pl.x - w.cameraX;
      if (sx + pl.w < -80 || sx > 880) continue;
      if (Assets && Assets.drawBrutalistStructure) {
        Assets.drawBrutalistStructure(ctx, sx, pl.y, pl.w, pl.h, pl.hasAtrium, pl.roofH, "#38bdf8");
      }
    }

    // 5. Render Intact Cyan Glass Atrium Panes & Shattered Spinning Polygonal Shards
    for (let i = 0; i < w.glassPanes.length; i++) {
      const g = w.glassPanes[i];
      const gx = g.x - w.cameraX;
      if (gx < -40 || gx > 840 || g.shattered) continue;
      ctx.fillStyle = "rgba(56, 189, 248, 0.32)";
      ctx.fillRect(gx, g.y, g.w, g.h);
      ctx.strokeStyle = "#7dd3fc";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(gx, g.y, g.w, g.h);
    }

    for (let i = 0; i < w.shards.length; i++) {
      const s = w.shards[i];
      const sx = s.x - w.cameraX;
      ctx.save();
      ctx.translate(sx, s.y);
      ctx.rotate(s.rot);
      ctx.fillStyle = i % 2 === 0 ? "#7dd3fc" : "#f8fafc";
      ctx.beginPath();
      ctx.moveTo(0, -s.size);
      ctx.lineTo(s.size * 0.85, s.size * 0.6);
      ctx.lineTo(-s.size * 0.7, s.size * 0.4);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    }

    // 6. Render Startled Geometric Birds & Footstep Dust
    ctx.strokeStyle = "#f1f5f9";
    ctx.lineWidth = 1.6;
    for (let i = 0; i < w.birds.length; i++) {
      const b = w.birds[i];
      const bx = b.x - w.cameraX;
      const flap = b.scared ? Math.sin(b.wingPhase) * 5 : 2;
      ctx.beginPath();
      ctx.moveTo(bx - 5, b.y - flap);
      ctx.lineTo(bx, b.y);
      ctx.lineTo(bx + 5, b.y - flap);
      ctx.stroke();
    }

    for (let i = 0; i < w.dust.length; i++) {
      const d = w.dust[i];
      ctx.fillStyle = d.color;
      ctx.globalAlpha = Math.max(0, d.life * 2.5);
      ctx.fillRect(d.x - w.cameraX, d.y - 2, 3, 3);
    }
    ctx.globalAlpha = 1.0;

    ctx.restore(); // End Base Camera Space
    ctx.restore();
  },

  renderPostWorldPass: function(ctx, state, engine) {
    const p = state.player, w = state.world;
    const Assets = engine.Assets;
    ctx.save();
    ctx.save();
    if (w.cameraShake > 0.2 && !state.paused) {
      ctx.translate((Math.random() - 0.5) * w.cameraShake, (Math.random() - 0.5) * w.cameraShake - w.cameraY);
    } else {
      ctx.translate(0, -w.cameraY);
    }

    // 7. Render the 12-Joint Rotoscoped Runner + 7-Node Verlet Flowing Scarf!
    const screenX = p.x - w.cameraX;
    if (Assets && typeof Assets.drawArticulatedRunner === "function") {
      Assets.drawArticulatedRunner(ctx, screenX, p.y, p.pose, p.animPhase, p.vx, p.vy, {
        suitColor: "#f8fafc",
        shadowColor: "#64748b",
        scarfColor: (p.flowStreak || 0) >= 3 ? "#38bdf8" : "#f43f5e",
        rimColor: "#38bdf8",
        scale: 1.15
      });
    }

    // Diegetic Coyote-Time / Edge Spark Indicator at Runner's Feet
    if (p.coyoteTimer > 0 && !p.grounded) {
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(screenX, p.y + 2, 10, 0, Math.PI * 2);
      ctx.stroke();
    }

    ctx.restore(); // End Camera Space

    // 7.5 Plane 5 (1.38x Foreground Silhouette Girders sweeping past camera lens)
    if (Assets && Assets.drawForegroundSilhouettePass) {
      Assets.drawForegroundSilhouettePass(ctx, w.cameraX);
    }

    // 8. Render 2.35:1 Widescreen Cinema Letterbox Bars (y: 0..48 & y: 552..600)
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#03050c";
    ctx.fillRect(0, 0, 800, 48);
    ctx.fillRect(0, 552, 800, 48);

    ctx.strokeStyle = "#1e293b";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(0, 48); ctx.lineTo(800, 48);
    ctx.moveTo(0, 552); ctx.lineTo(800, 552);
    ctx.stroke();

    // Top Letterbox Telemetry
    ctx.font = "bold 12px monospace";
    ctx.textAlign = "left";
    ctx.fillStyle = "#38bdf8";
    ctx.fillText("OUTRUNNER // ECHOES OF AETHEL", 22, 29);
    ctx.fillStyle = "#f1f5f9";
    ctx.fillText(`DISTANCE: ${w.distanceMeters}m`, 275, 29);
    ctx.fillStyle = "#fb923c";
    ctx.fillText(`VELOCITY: ${Math.floor(p.vx / 10)} m/s`, 430, 29);
    ctx.fillStyle = "#f43f5e";
    ctx.textAlign = "right";
    ctx.fillText(`FLOW STREAK: x${Math.max(1, p.flowStreak || 1)}  |  SCORE: ${state.score || 0}`, 778, 29);

    // Bottom Letterbox Controls & Cinematic Prompt
    ctx.textAlign = "center";
    ctx.fillStyle = "#94a3b8";
    ctx.font = "11px monospace";
    ctx.fillText("[SPACE / CLICK / W] VARIABLE LEAP & LEDGE-MANTLE     |     [S / DOWN / SHIFT] ACROBATIC TUCK-ROLL", 400, 580);

    ctx.restore();
  }
});
