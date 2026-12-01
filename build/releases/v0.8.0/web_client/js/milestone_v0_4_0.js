// Cohesive Milestone Plugin: v0.4.0
window.StudioEngine.registerModule("Milestone_v0_4_0", {
  init: function(state, engine) {
    const p = state.player;
    const w = state.world;
    w.grappleNodes = w.grappleNodes || [];
    w.shockwaves = w.shockwaves || [];
    w.rifts = w.rifts || [];
    w.activeBiome = w.activeBiome || 'CITADEL';
    w.palette = w.palette || { sky1: '#0A1118', sky2: '#162838', accent: '#3A6073', light: '#00E5FF' };
    w.lastRiftDist = w.lastRiftDist || 0;
    p.isGrappling = false;
    p.grappleAnchor = null;
    p.grappleAngle = 0;
    p.grappleAngularVel = 0;
    p.grappleLength = 0;
    p.afterimages = [];
    this.biomes = ['CITADEL', 'BADLANDS', 'REACTOR'];
    this.biomePalettes = {
      CITADEL: { sky1: '#0A1118', sky2: '#1a2e3b', accent: '#3A6073', light: '#00E5FF' },
      BADLANDS: { sky1: '#1A0808', sky2: '#381010', accent: '#A83232', light: '#FF5E36' },
      REACTOR: { sky1: '#050811', sky2: '#0B162C', accent: '#005577', light: '#00E5FF' }
    };

    engine.on("PORTAL_ENTER", (data) => {
      (w.shockwaves || (w.shockwaves = [])).push({ x: data.x, y: data.y, radius: 10, maxRadius: 480, alpha: 1.0 });
      w.cameraShake = Math.max(w.cameraShake || 0, 18);
    });
  },

  update: function(dt, state, engine) {
    if (state.paused) return;
    const p = state.player;
    const w = state.world;
    const curDist = w.distanceMeters || Math.floor((p.x - 160) / 10);
    const isAirborne = !p.grounded;
    const jumpHeld = !!(state.keys && (state.keys.jump || state.keys.up)) || (state.pointer && state.pointer.down) || p.JumpHeld;

    // 1. Dynamic Spawning of Grapple Nodes across chasms
    if (w.platforms && w.platforms.length > 0) {
      for (let i = 0; i < w.platforms.length - 1; i++) {
        const p1 = w.platforms[i];
        const p2 = w.platforms[i + 1];
        const gap = p2.x - (p1.x + p1.w);
        const nodeX = p1.x + p1.w + gap * 0.5;
        if (gap > 130 && !w.grappleNodes.some(n => Math.abs(n.x - nodeX) < 60)) {
          (w.grappleNodes || (w.grappleNodes = [])).push({ x: nodeX, y: Math.min(p1.y, p2.y) - 130, active: true });
        }
      }
    }
    w.grappleNodes = w.grappleNodes.filter(n => n.x > w.cameraX - 100);

    // 2. Overhead Hardlight Grapple Mechanic
    if (isAirborne && jumpHeld) {
      if (!p.isGrappling) {
        let nearest = null, minDist = 180;
        for (let i = 0; i < w.grappleNodes.length; i++) {
          const n = w.grappleNodes[i];
          const dist = Math.hypot(p.x - n.x, p.y - n.y);
          if (dist <= minDist) { minDist = dist; nearest = n; }
        }
        if (nearest) {
          p.isGrappling = true;
          p.grappleAnchor = nearest;
          p.grappleLength = minDist;
          p.grappleAngle = Math.atan2(p.x - nearest.x, p.y - nearest.y);
          const tangentialSpeed = (p.vx * Math.cos(p.grappleAngle) - p.vy * Math.sin(p.grappleAngle));
          p.grappleAngularVel = tangentialSpeed / Math.max(minDist, 40);
        }
      }
    } else if (p.isGrappling && !jumpHeld) {
      p.isGrappling = false;
      const speed = p.grappleAngularVel * p.grappleLength;
      p.vx = Math.max(speed * Math.cos(p.grappleAngle), p.minSpeed || 240);
      p.vy = -speed * Math.sin(p.grappleAngle);
      p.grappleAnchor = null;
    }

    if (p.isGrappling && p.grappleAnchor) {
      const g = 1100;
      const alpha = (-g / p.grappleLength) * Math.sin(p.grappleAngle);
      p.grappleAngularVel += alpha * dt;
      p.grappleAngularVel = Math.max(-6.5, Math.min(6.5, p.grappleAngularVel));
      p.grappleAngle += p.grappleAngularVel * dt;
      p.x = p.grappleAnchor.x + p.grappleLength * Math.sin(p.grappleAngle);
      p.y = p.grappleAnchor.y + p.grappleLength * Math.cos(p.grappleAngle);
      p.vx = p.grappleAngularVel * p.grappleLength * Math.cos(p.grappleAngle);
      p.vy = -p.grappleAngularVel * p.grappleLength * Math.sin(p.grappleAngle);
      p.pose = 'LEAP';
    }

    // 3. Trailing Afterimages
    const speedMagnitude = Math.hypot(p.vx, p.vy);
    if ((p.isGrappling || speedMagnitude > 480) && (state.tick % 2 === 0)) {
      (p.afterimages || (p.afterimages = [])).push({ x: p.x, y: p.y, pose: p.pose, phase: p.animPhase || 0, alpha: 0.65 });
    }
    for (let i = p.afterimages.length - 1; i >= 0; i--) {
      p.afterimages[i].alpha -= 0.08;
      if (p.afterimages[i].alpha <= 0) p.afterimages.splice(i, 1);
    }

    // 4. Shimmering Vertical Portal Rifts (Every 400m)
    if (curDist - w.lastRiftDist >= 400 && !w.rifts.some(r => r.x > p.x)) {
      const nextBiomeIdx = (this.biomes.indexOf(w.activeBiome) + 1) % this.biomes.length;
      (w.rifts || (w.rifts = [])).push({ x: p.x + 650, y: 160, h: 220, targetBiome: this.biomes[nextBiomeIdx], passed: false });
      w.lastRiftDist = curDist;
    }
    for (let i = 0; i < w.rifts.length; i++) {
      const rift = w.rifts[i];
      if (!rift.passed && Math.abs(p.x - rift.x) < 28 && p.y >= rift.y - 20 && p.y <= rift.y + rift.h + 20) {
        rift.passed = true;
        w.activeBiome = rift.targetBiome;
        w.palette = this.biomePalettes[w.activeBiome];
        engine.emit("PORTAL_ENTER", { x: rift.x, y: p.y, biome: rift.targetBiome });
      }
    }
    w.rifts = w.rifts.filter(r => r.x > w.cameraX - 120);

    // 5. Dimensional Shockwaves
    for (let i = w.shockwaves.length - 1; i >= 0; i--) {
      const sw = w.shockwaves[i];
      sw.radius += (sw.maxRadius - sw.radius) * 7.5 * dt;
      sw.alpha -= 1.4 * dt;
      if (sw.alpha <= 0 || sw.radius >= sw.maxRadius - 5) w.shockwaves.splice(i, 1);
    }
  },

  render: function(ctx, state, engine) {
    const p = state.player;
    const w = state.world;
    const camX = w.cameraX || 0;
    const camY = w.cameraY || 0;

    ctx.save();
    ctx.translate(-camX, -camY);

    // Grapple Nodes and Hardlight Energy Tether
    for (let i = 0; i < w.grappleNodes.length; i++) {
      const node = w.grappleNodes[i];
      ctx.save();
      ctx.beginPath();
      ctx.arc(node.x, node.y, 8, 0, Math.PI * 2);
      ctx.fillStyle = w.palette ? w.palette.light : "#00E5FF";
      ctx.shadowColor = ctx.fillStyle;
      ctx.shadowBlur = 12;
      ctx.fill();
      ctx.strokeStyle = "#FFFFFF";
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.restore();
    }
    if (p.isGrappling && p.grappleAnchor) {
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(p.grappleAnchor.x, p.grappleAnchor.y);
      ctx.lineTo(p.x, p.y - 14);
      ctx.strokeStyle = w.palette ? w.palette.light : "#00E5FF";
      ctx.lineWidth = 3;
      ctx.shadowColor = ctx.strokeStyle;
      ctx.shadowBlur = 14;
      ctx.stroke();
      ctx.restore();
    }

    // Portal Rifts
    for (let i = 0; i < w.rifts.length; i++) {
      const r = w.rifts[i];
      ctx.save();
      ctx.shadowColor = "#FFFFFF";
      ctx.shadowBlur = 18;
      const grad = ctx.createLinearGradient(r.x, r.y, r.x, r.y + r.h);
      grad.addColorStop(0, "rgba(255,255,255,0)");
      grad.addColorStop(0.5, r.targetBiome === 'BADLANDS' ? "#FF5E36" : (r.targetBiome === 'REACTOR' ? "#00E5FF" : "#89D8FF"));
      grad.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = grad;
      ctx.fillRect(r.x - 7, r.y, 14, r.h);
      ctx.strokeStyle = "#FFFFFF";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(r.x, r.y);
      ctx.lineTo(r.x, r.y + r.h);
      ctx.stroke();
      ctx.restore();
    }

    // Trailing Cyan Afterimages
    if (p.afterimages && p.afterimages.length > 0 && engine.Assets && engine.Assets.drawArticulatedRunner) {
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      for (let i = 0; i < p.afterimages.length; i++) {
        const gh = p.afterimages[i];
        ctx.globalAlpha = Math.max(0, gh.alpha);
        engine.Assets.drawArticulatedRunner(ctx, gh.x, gh.y, gh.pose, gh.phase, p.vx, p.vy, { rimColor: w.palette ? w.palette.light : "#00E5FF" });
      }
      ctx.restore();
    }

    // Reactor Sector Ground Reflections
    if (w.activeBiome === 'REACTOR' && p.grounded && engine.Assets && engine.Assets.drawArticulatedRunner) {
      ctx.save();
      ctx.globalAlpha = 0.22;
      ctx.transform(1, 0, 0.15, -1, 0, p.y * 2);
      engine.Assets.drawArticulatedRunner(ctx, p.x, p.y, p.pose, p.animPhase, p.vx, p.vy, { rimColor: "#00E5FF" });
      ctx.restore();
    }

    // Dimensional Shockwaves
    for (let i = 0; i < w.shockwaves.length; i++) {
      const sw = w.shockwaves[i];
      ctx.save();
      ctx.beginPath();
      ctx.arc(sw.x, sw.y, sw.radius, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(255, 255, 255, ${Math.max(0, sw.alpha)})`;
      ctx.lineWidth = 6;
      ctx.stroke();
      ctx.restore();
    }

    ctx.restore();

    // Top-Right Dock Sub-Ribbon (Reserved x: 580..788, y: 46..106)
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.textAlign = 'right';
    ctx.fillStyle = w.palette ? w.palette.light : "#00E5FF";
    ctx.font = "bold 11px monospace";
    ctx.fillText("BIOME // " + (w.activeBiome || 'CITADEL'), 784, 576);
    ctx.fillStyle = "rgba(255,255,255,0.7)";
    ctx.font = "10px monospace";
    const nextRiftIn = Math.max(0, 400 - ((w.distanceMeters || Math.floor((p.x - 160) / 10)) - (w.lastRiftDist || 0)));
    ctx.fillText("NEXT RIFT: " + nextRiftIn + "m", 784, 76);
    ctx.restore();
  }
});
