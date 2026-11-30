// Cohesive Milestone Plugin: v0.5.0
// Cohesive Milestone Plugin: v0.5.0 (Cinematic Narrative, Sparkline Telemetry & Dynamic Rim-Light Slow-Mo Finale)
window.StudioEngine.registerModule("Milestone_v0_5_0", {
  init: function(state, engine) {
    state.stats = state.stats || {};
    state.stats.telemetry = [];
    state.stats.sampleCounter = 0;
    state.stats.peakSpeed = 0;

    let saved = [];
    try {
      saved = JSON.parse(localStorage.getItem("AETHEL_RECORDS") || "[]");
    } catch (e) {
      saved = [];
    }
    state.stats.records = Array.isArray(saved) ? saved : [];

    state.narrative = {
      introAlpha: 1.0,
      chronicleAlpha: 0.0,
      relaunchReady: false,
      relaunchTimer: 0,
      recordLogged: false
    };

    state.phase = "INTRO";
    state.world.killY = 620;

    state.renderFx = {
      timeDilation: 1.0,
      targetZoom: 1.0,
      currentZoom: 1.0,
      rimColor: [0, 240, 255]
    };

    engine.on("RESET_RUN", () => {
      const p = state.player;
      const w = state.world;
      p.x = 160;
      p.y = 340;
      p.vx = p.minSpeed || 290;
      p.vy = 0;
      p.grounded = false;
      p.pose = "RUN";
      p.coyoteTimer = 0;
      p.jumpBuffer = 0;
      p.flowStreak = 0;
      p.shatteredCount = 0;
      w.distanceMeters = 0;
      w.cameraX = 0;
      w.cameraY = 0;
      w.cameraShake = 0;
      w.slowMoTimer = 0;
      state.score = 0;
      state.gameOver = false;
      state.paused = false;
      state.phase = "RUNNING";
      state.stats.telemetry = [];
      state.stats.peakSpeed = p.vx;
      state.narrative.chronicleAlpha = 0;
      state.narrative.relaunchReady = false;
      state.narrative.relaunchTimer = 0;
      state.narrative.recordLogged = false;
      state.renderFx.timeDilation = 1.0;
      state.renderFx.targetZoom = 1.0;
      state.renderFx.currentZoom = 1.0;
      state.renderFx.rimColor = [0, 240, 255];
      const m01 = engine.modules && engine.modules["Milestone_v0_1_0"];
      if (m01 && typeof m01.generateInitialCourse === "function") {
        m01.generateInitialCourse(state);
      }
    });

    engine.on("KEYDOWN", (ev) => {
      if (ev.code === "Space" || ev.code === "ArrowUp" || ev.code === "KeyW") {
        if (state.phase === "INTRO") {
          state.phase = "RUNNING";
          state.narrative.introAlpha = 0;
        } else if (state.phase === "GAMEOVER" && state.narrative.relaunchReady) {
          engine.emit("RESET_RUN", {});
        }
      }
    });
  },

  update: function(dt, state, engine) {
    const p = state.player;
    const w = state.world;
    const fx = state.renderFx;
    const nar = state.narrative;
    const st = state.stats;

    if (p.vx > st.peakSpeed) st.peakSpeed = p.vx;

    // Intro state: runner waits for initial [SPACE] launch
    if (state.phase === "INTRO") {
      p.vx = 0;
      p.vy = 0;
      if (state.keys && (state.keys.jump || state.keys.up)) {
        state.phase = "RUNNING";
        nar.introAlpha = 0;
        p.vx = p.minSpeed || 290;
      }
      return;
    }

    // Death detection & cinematic camera dilation trigger
    const isFalling = p.y > (w.killY || 620);
    if ((isFalling || state.gameOver) && state.phase !== "GAMEOVER") {
      state.phase = "GAMEOVER";
      state.gameOver = true;
      fx.targetZoom = 1.35;
    }

    // Dynamic Time Dilation and Lethal Crimson Rim Shifting
    if (state.phase === "GAMEOVER") {
      fx.timeDilation = Math.max(0.25, fx.timeDilation - dt * 1.25);
      w.timeScale = fx.timeDilation;
      fx.rimColor[0] += (255 - fx.rimColor[0]) * Math.min(1, dt * 5);
      fx.rimColor[1] += (32 - fx.rimColor[1]) * Math.min(1, dt * 5);
      fx.rimColor[2] += (64 - fx.rimColor[2]) * Math.min(1, dt * 5);

      nar.chronicleAlpha = Math.min(1.0, nar.chronicleAlpha + dt * 1.5);
      nar.relaunchTimer += dt;
      if (nar.relaunchTimer > 0.8) nar.relaunchReady = true;

      // Persist Top-5 Outrunner Record
      if (!nar.recordLogged) {
        nar.recordLogged = true;
        const entry = {
          dist: Math.floor(w.distanceMeters || p.x / 10),
          speed: Math.floor(st.peakSpeed || p.vx),
          shards: p.shatteredCount || 0
        };
        (st.records || (st.records = [])).push(entry);
        st.records.sort((a, b) => b.dist - a.dist);
        if (st.records.length > 5) st.records.length = 5;
        try {
          localStorage.setItem("AETHEL_RECORDS", JSON.stringify(st.records));
        } catch (e) {}
      }
    } else {
      fx.currentZoom += (fx.targetZoom - fx.currentZoom) * Math.min(1, dt * 4);
      // Ring buffer sampling of altitude & velocity telemetry
      st.sampleCounter = (st.sampleCounter || 0) + 1;
      if (st.sampleCounter % 6 === 0) {
        (st.telemetry || (st.telemetry = [])).push({ y: p.y, speed: p.vx });
        if (st.telemetry.length > 400) st.telemetry.shift();
      }
    }
  },

  render: function(ctx, state, engine) {
    const p = state.player;
    const w = state.world;
    const fx = state.renderFx;
    const nar = state.narrative;
    const st = state.stats;

    // 1. Dynamic Centroid Rim-Light Grading Filter
    if (state.phase === "RUNNING" || state.phase === "GAMEOVER") {
      ctx.save();
      const sx = p.x - (w.cameraX || 0);
      const sy = p.y - (w.cameraY || 0);
      const grad = ctx.createRadialGradient(sx, sy, 20, sx, sy, 480);
      const r = Math.round(fx.rimColor[0]);
      const g = Math.round(fx.rimColor[1]);
      const b = Math.round(fx.rimColor[2]);
      grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, 0.28)`);
      grad.addColorStop(0.55, `rgba(${r}, ${g}, ${b}, 0.08)`);
      grad.addColorStop(1, "rgba(0, 0, 0, 0)");
      ctx.globalCompositeOperation = "screen";
      ctx.fillStyle = grad;
      /* [SelfHealer v7.0: stripped full-viewport fillRect wipe to preserve v0.1.0 world & player] */
      ctx.restore();
    }

    // 2. Steady Letterbox Chrome & Text Prompts
    ctx.setTransform(1, 0, 0, 1, 0, 0);

    // Intro Prompt (y: 0..48)
    if (state.phase === "INTRO") {
      ctx.save();
      ctx.fillStyle = "#00f0ff";
      ctx.font = "bold 13px 'Courier New', monospace";
      ctx.textAlign = "center";
      ctx.shadowColor = "#00f0ff";
      ctx.shadowBlur = 8;
      const pulse = 0.75 + Math.sin(Date.now() * 0.006) * 0.25;
      ctx.globalAlpha = pulse;
      ctx.fillText("CONTAINMENT BREACH // PRESS [SPACE] TO RUN", 400, 29);
      ctx.restore();
    }

    // Post-Run Echoes Chronicle & Sparkline Telemetry (y: 552..600)
    if (state.phase === "GAMEOVER" && nar.chronicleAlpha > 0.01) {
      ctx.save();
      ctx.globalAlpha = nar.chronicleAlpha;

      // Left Metrics Column
      const curDist = Math.floor(w.distanceMeters || p.x / 10);
      const topRec = (st.records && st.records[0]) ? st.records[0].dist : curDist;
      ctx.fillStyle = "#ffffff";
      ctx.font = "9px 'Courier New', monospace";
      ctx.textAlign = "left";
      ctx.fillText(`DIST: ${curDist}m  PEAK: ${Math.floor(st.peakSpeed)}px/s  BEST: ${topRec}m`, 14, 574);
      ctx.fillStyle = nar.relaunchReady ? "#00f0ff" : "#888888";
      ctx.font = "bold 10px 'Courier New', monospace";
      ctx.fillText(nar.relaunchReady ? "PRESS [SPACE] TO RELAUNCH" : "DECELERATING VESSEL...", 14, 588);

      // Center-Right Sparkline Elevation (cyan) & Velocity (amber) Graph (x: 320..640, y: 558..592)
      const data = st.telemetry;
      if (data && data.length > 2) {
        let minY = Infinity, maxY = -Infinity, maxS = 1;
        for (let i = 0; i < data.length; i++) {
          if (data[i].y < minY) minY = data[i].y;
          if (data[i].y > maxY) maxY = data[i].y;
          if (data[i].speed > maxS) maxS = data[i].speed;
        }
        if (maxY === minY) maxY += 1;

        const left = 320, right = 640, top = 558, bottom = 592, rangeH = bottom - top;
        const stepX = (right - left) / (data.length - 1);

        // Velocity Translucent Baseline Fill & Path
        ctx.beginPath();
        ctx.moveTo(left, bottom);
        for (let i = 0; i < data.length; i++) {
          const normS = Math.min(1, Math.max(0, data[i].speed / maxS));
          ctx.lineTo(left + i * stepX, bottom - normS * rangeH);
        }
        ctx.lineTo(right, bottom);
        ctx.closePath();
        ctx.fillStyle = "rgba(255, 170, 0, 0.15)";
        ctx.fill();

        ctx.beginPath();
        for (let i = 0; i < data.length; i++) {
          const normS = Math.min(1, Math.max(0, data[i].speed / maxS));
          const px = left + i * stepX;
          const py = bottom - normS * rangeH;
          if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
        ctx.strokeStyle = "#ffaa00";
        ctx.lineWidth = 1.0;
        ctx.stroke();

        // Altitude Trajectory Path (Inverted Y coordinate)
        ctx.beginPath();
        for (let i = 0; i < data.length; i++) {
          const normY = 1.0 - (data[i].y - minY) / (maxY - minY);
          const px = left + i * stepX;
          const py = top + normY * rangeH;
          if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
        ctx.strokeStyle = "#00f0ff";
        ctx.lineWidth = 1.5;
        ctx.stroke();

        // Sparkline Legend Labels
        ctx.fillStyle = "#00f0ff";
        ctx.font = "8px 'Courier New', monospace";
        ctx.textAlign = "left";
        ctx.fillText("ALT", left + 4, top + 9);
        ctx.fillStyle = "#ffaa00";
        ctx.fillText("VEL", left + 26, top + 9);
      }

      // Far-Right Top Records Feed
      ctx.fillStyle = "#9fb6cc";
      ctx.font = "8px 'Courier New', monospace";
      ctx.textAlign = "right";
      const rec = (st.records && st.records[0]) ? st.records[0] : null;
      ctx.fillText(rec ? `R1: ${rec.dist}m / ${rec.speed}v` : "R1: ---", 786, 574);
      ctx.fillStyle = "#5d7890";
      ctx.fillText("AETHEL // RECORD_V05", 786, 588);

      ctx.restore();
    }
  }
});
