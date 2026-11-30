// Cohesive Milestone Plugin: v0.7.0
// Cohesive Milestone Plugin: v0.7.0 (Prism Bloom, Leyline Conduction & Spatial Rift Translocation)
window.StudioEngine.registerModule("Milestone_v0_7_0", {
  init: function(state, engine) {
    const w = state.world;
    w.fractures = w.fractures || [];
    w.conduits = w.conduits || [];
    w.leylines = w.leylines || [];
    w.vortices = w.vortices || [];
    w.dividerOffsets = w.dividerOffsets || [0, 0, 0, 0]; // [V1, V2, H1, H2]

    this.cellCoords = [
      { x: 280, y: 190 }, { x: 400, y: 190 }, { x: 520, y: 190 },
      { x: 280, y: 310 }, { x: 400, y: 310 }, { x: 520, y: 310 },
      { x: 280, y: 430 }, { x: 400, y: 430 }, { x: 520, y: 430 }
    ];

    this.manhattanPairs = [
      [0, 1], [1, 2], [3, 4], [4, 5], [6, 7], [7, 8],
      [0, 3], [3, 6], [1, 4], [4, 7], [2, 5], [5, 8]
    ];

    engine.on("BOUT_CONCLUDED", (ev) => {
      if (ev && ev.winner && ev.winner !== "DRAW") {
        const c = ev.triad && ev.triad[1] !== undefined ? this.cellCoords[ev.triad[1]] : { x: 400, y: 310 };
        (w.fractures || (w.fractures = [])).push({ x: c.x, y: c.y, radius: 10, power: 1.0 });
        if (state.world.cameraShake !== undefined) state.world.cameraShake = Math.max(state.world.cameraShake, 14);
      }
    });

    engine.on("SECTOR_INSCRIBED", (ev) => {
      const idx = ev.index !== undefined ? ev.index : (ev.idx !== undefined ? ev.idx : -1);
      if (idx >= 0 && w.conduits.indexOf(idx) !== -1) {
        state.score = (state.score || 0) + 200;
        if (state.stats) state.stats.score = (state.stats.score || 0) + 200;
        (w.vortices || (w.vortices = [])).push({ x: ev.x, y: ev.y, strength: 1.0, radius: 120, life: 3.0 });
      }
      this.recalculateLeylines(state, engine);
    });
  },

  recalculateLeylines: function(state, engine) {
    const lat = state.world && state.world.lattice;
    if (!lat || !lat.board) return;
    const w = state.world;
    w.leylines = [];
    w.conduits = [];

    for (let i = 0; i < this.manhattanPairs.length; i++) {
      const p = this.manhattanPairs[i];
      const a = p[0], b = p[1];
      const oA = lat.board[a], oB = lat.board[b];
      if (oA && oA === oB) {
        (w.leylines || (w.leylines = [])).push({ from: a, to: b, owner: oA, pulse: 1.0 });
        const c1 = this.cellCoords[a], c2 = this.cellCoords[b];
        engine.emit("LEYLINE_RESONANCE_TRIGGERED", { from: a, to: b, owner: oA, x: (c1.x + c2.x) * 0.5, y: (c1.y + c2.y) * 0.5 });
      }
    }

    const triadDefs = [
      [0, 1, 2], [3, 4, 5], [6, 7, 8],
      [0, 3, 6], [1, 4, 7], [2, 5, 8],
      [0, 4, 8], [2, 4, 6]
    ];
    for (let i = 0; i < w.leylines.length; i++) {
      const ly = w.leylines[i];
      for (let t = 0; t < triadDefs.length; t++) {
        const tr = triadDefs[t];
        if (tr.indexOf(ly.from) !== -1 && tr.indexOf(ly.to) !== -1) {
          for (let k = 0; k < 3; k++) {
            const sec = tr[k];
            if (!lat.board[sec] && w.conduits.indexOf(sec) === -1) {
              (w.conduits || (w.conduits = [])).push(sec);
            }
          }
        }
      }
    }
  },

  update: function(dt, state) {
    if (!state.running || state.paused || state.modal) return;
    const w = state.world;

    for (let i = (w.fractures || []).length - 1; i >= 0; i--) {
      const f = w.fractures[i];
      f.radius += 300 * dt;
      f.power -= dt * 0.8;
      if (f.power <= 0) w.fractures.splice(i, 1);
    }

    for (let i = (w.leylines || []).length - 1; i >= 0; i--) {
      w.leylines[i].pulse = Math.max(0, w.leylines[i].pulse - dt * 0.5);
    }

    let dOff = [0, 0, 0, 0];
    for (let i = (w.vortices || []).length - 1; i >= 0; i--) {
      const v = w.vortices[i];
      v.life -= dt;
      v.strength = Math.max(0, v.life / 3.0);
      if (state.pointer && state.pointer.x !== undefined) {
        const dx = v.x - state.pointer.x, dy = v.y - state.pointer.y;
        const d = Math.hypot(dx, dy);
        if (d > 1 && d < v.radius) {
          const fx = (dx / d) * ((1 - d / v.radius) * 180 * dt) * v.strength;
          const fy = (dy / d) * ((1 - d / v.radius) * 180 * dt) * v.strength;
          state.pointer.x += fx;
          state.pointer.y += fy;
        }
      }
      dOff[0] += Math.sin(v.life * 10) * 4 * v.strength;
      dOff[1] -= Math.sin(v.life * 10) * 4 * v.strength;
      dOff[2] += Math.cos(v.life * 10) * 4 * v.strength;
      dOff[3] -= Math.cos(v.life * 10) * 4 * v.strength;
      if (v.life <= 0) w.vortices.splice(i, 1);
    }
    w.dividerOffsets = dOff;
  },

  render: function(ctx, state) {
    const w = state.world;
    if (!w || !w.lattice || state.paused || state.modal) return;
    const lat = w.lattice;
    const pal = lat.palettes[lat.paletteIdx] || lat.palettes[0];

    ctx.save();

    // 1. Conduits: Scorch neutral supercharged sectors with pulsating runes
    for (let i = 0; i < (w.conduits || []).length; i++) {
      const idx = w.conduits[i];
      if (lat.board && lat.board[idx]) continue;
      const c = this.cellCoords[idx];
      const p = (Math.sin(state.tick * 0.1) + 1) * 0.5;
      ctx.fillStyle = pal.gridCol;
      ctx.globalAlpha = 0.08 + p * 0.12;
      ctx.fillRect(c.x - 55, c.y - 55, 110, 110);
      ctx.strokeStyle = "#ffffff";
      ctx.globalAlpha = 0.3 + p * 0.4;
      ctx.lineWidth = 1;
      ctx.strokeRect(c.x - 48, c.y - 48, 96, 96);
    }

    // 2. Leylines: Pulsing optical resonance conduits between adjacent friendly sigils
    for (let i = 0; i < (w.leylines || []).length; i++) {
      const ly = w.leylines[i];
      const p1 = this.cellCoords[ly.from], p2 = this.cellCoords[ly.to];
      const col = ly.owner === "X" ? pal.xCol : pal.oCol;
      ctx.strokeStyle = col;
      ctx.lineWidth = 2 + ly.pulse * 4;
      ctx.globalAlpha = 0.4 + ly.pulse * 0.6;
      ctx.beginPath();
      ctx.moveTo(p1.x, p1.y);
      ctx.lineTo(p2.x, p2.y);
      ctx.stroke();
    }

    // 3. Vortices: Swirling spatial singularity rings pulling grid lanes
    for (let i = 0; i < (w.vortices || []).length; i++) {
      const v = w.vortices[i];
      ctx.save();
      ctx.translate(v.x, v.y);
      ctx.rotate(v.life * 5.0);
      ctx.strokeStyle = "#a855f7";
      ctx.lineWidth = 1.5;
      ctx.globalAlpha = v.strength * 0.7;
      ctx.beginPath();
      ctx.arc(0, 0, (1.0 - v.strength) * 60 + 10, 0, Math.PI * 1.5);
      ctx.stroke();
      ctx.restore();
    }

    // 4. Prism Bloom & Chromatic Fracturing: Refract dividers into R/G/B channels on win lock
    const fracs = w.fractures || [];
    if (fracs.length > 0) {
      let totalOffset = 0;
      for (let i = 0; i < fracs.length; i++) {
        const f = fracs[i];
        totalOffset += Math.sin(f.radius * 0.1) * f.power * 4.0;
      }
      ctx.globalCompositeOperation = "screen";
      const divOffsets = w.dividerOffsets || [0, 0, 0, 0];
      const lines = [
        { x1: 340 + divOffsets[0], y1: 130, x2: 340 + divOffsets[0], y2: 490 },
        { x1: 460 + divOffsets[1], y1: 130, x2: 460 + divOffsets[1], y2: 490 },
        { x1: 220, y1: 250 + divOffsets[2], x2: 580, y2: 250 + divOffsets[2] },
        { x1: 220, y1: 370 + divOffsets[3], x2: 580, y2: 370 + divOffsets[3] }
      ];
      const channels = [
        { col: "#ff0055", dx: -totalOffset },
        { col: "#00ff66", dx: 0 },
        { col: "#0066ff", dx: totalOffset }
      ];
      for (let c = 0; c < 3; c++) {
        const ch = channels[c];
        ctx.strokeStyle = ch.col;
        ctx.lineWidth = 2.5;
        ctx.globalAlpha = 0.5;
        ctx.beginPath();
        for (let l = 0; l < lines.length; l++) {
          const ln = lines[l];
          ctx.moveTo(ln.x1 + ch.dx, ln.y1);
          ctx.lineTo(ln.x2 + ch.dx, ln.y2);
        }
        ctx.stroke();
      }
    }

    ctx.restore();
  }
});
