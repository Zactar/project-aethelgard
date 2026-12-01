// Cohesive Milestone Plugin: v0.1.0
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  init: function(state, engine) {
    state.score = 0; state.stats = state.stats || {};
    state.stats.harmony = 0; state.stats.serenity = 80; state.stats.turn = 1; state.stats.maxTurns = 12;
    state.world = state.world || {}; state.world.cameraShake = 0; state.world.floatingTexts = [];
    state.world.particles = []; state.world.hexSize = 34; state.world.originX = 400; state.world.originY = 310;
    state.player = state.player || {}; state.player.selectedStudentId = 0; state.player.phase = "PLAYER_TURN";
    const hexes = [];
    for (let q = -3; q <= 3; q++) {
      for (let r = Math.max(-3, -q - 3); r <= Math.min(3, -q + 3); r++) {
        let type = "TATAMI";
        if (q === 0 && r === 0) type = "HEARTH";
        else if ((q === -2 && r === 1) || (q === 2 && r === -1)) type = "LANTERN";
        else if (Math.max(Math.abs(q), Math.abs(r), Math.abs(-q - r)) === 3) {
          if ((q === 0 && r === -3) || (q === 3 && r === 0) || (q === -3 && r === 3)) type = "JUDGE";
        }
        hexes.push({ q, r, type, craving: type === "JUDGE" ? (q === 0 ? "MATCHA" : r === 0 ? "SENCHA" : "GYOKURO") : null });
      }
    }
    state.world.grid = hexes;
    const classes = [
      { name: "1-A Senpai", steep: 4, charm: 3, swift: 3, ribbon: "#c84b31" },
      { name: "2-B Chasen", steep: 5, charm: 2, swift: 2, ribbon: "#528c4e" },
      { name: "3-C Wagashi", steep: 3, charm: 5, swift: 2, ribbon: "#f0a3b5" }
    ];
    state.player.squad = [
      { id: 0, ...classes[0], q: -1, r: 0, x: 0, y: 0, ap: 3, maxAp: 3, tea: "MATCHA" },
      { id: 1, ...classes[1], q: 0, r: 1, x: 0, y: 0, ap: 3, maxAp: 3, tea: "SENCHA" },
      { id: 2, ...classes[2], q: 1, r: -1, x: 0, y: 0, ap: 3, maxAp: 3, tea: "GYOKURO" }
    ];
    this.syncPixelPos(state);
    this.prevKeyJump = false; this.audioCtx = null;
  },
  axialToPixel: function(q, r, s) {
    return { x: s.world.hexSize * Math.sqrt(3) * (q + r / 2) + s.world.originX, y: s.world.hexSize * 1.5 * r + s.world.originY };
  },
  pixelToAxial: function(px, py, s) {
    const x = (px - s.world.originX) / s.world.hexSize, y = (py - s.world.originY) / s.world.hexSize;
    const fq = (Math.sqrt(3) / 3) * x - (1 / 3) * y, fr = (2 / 3) * y, fs = -fq - fr;
    let rq = Math.round(fq), rr = Math.round(fr), rs = Math.round(fs);
    const dq = Math.abs(rq - fq), dr = Math.abs(rr - fr), ds = Math.abs(rs - fs);
    if (dq > dr && dq > ds) rq = -rr - rs; else if (dr > ds) rr = -rq - rs;
    return { q: rq, r: rr };
  },
  hexDist: function(a, b) { return (Math.abs(a.q - b.q) + Math.abs(a.q + a.r - b.q - b.r) + Math.abs(a.r - b.r)) / 2; },
  syncPixelPos: function(state) {
    state.player.squad.forEach(st => { const p = this.axialToPixel(st.q, st.r, state); st.x = p.x; st.y = p.y; });
  },
  playTone: function(f, type = "sine", dur = 0.18, vol = 0.04) {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!this.audioCtx && AC) this.audioCtx = new AC();
      if (!this.audioCtx) return;
      const osc = this.audioCtx.createOscillator(), g = this.audioCtx.createGain();
      osc.type = type; osc.frequency.value = f;
      g.gain.setValueAtTime(vol, this.audioCtx.currentTime);
      g.gain.exponentialRampToValueAtTime(0.0001, this.audioCtx.currentTime + dur);
      osc.connect(g); g.connect(this.audioCtx.destination);
      osc.start(); osc.stop(this.audioCtx.currentTime + dur);
    } catch (_) {}
  },
  doActionServe: function(state, student) {
    if (student.ap < 2) return;
    student.ap -= 2;
    const adjJudges = state.world.grid.filter(h => h.type === "JUDGE" && this.hexDist(student, h) === 1);
    const adjHearth = state.world.grid.some(h => h.type === "HEARTH" && this.hexDist(student, h) === 1);
    let pts = Math.round(student.steep * 10 + student.charm * 5);
    if (adjJudges.length > 0) {
      const j = adjJudges[0];
      const match = j.craving === student.tea;
      pts += match ? 100 : 40;
      state.stats.serenity = Math.min(100, state.stats.serenity + (match ? 15 : 5));
      (state.world.floatingTexts || (state.world.floatingTexts = [])).push({ x: student.x, y: student.y - 20, t: match ? `+${pts} HARMONY! CRAVED TEA!` : `+${pts} HARMONY`, l: 1, c: "#528c4e" });
      this.playTone(match ? 523.25 : 392.0, "triangle", 0.35, 0.05);
    } else if (adjHearth) {
      student.steep += 1;
      (state.world.floatingTexts || (state.world.floatingTexts = [])).push({ x: student.x, y: student.y - 20, t: "TEA INFUSION +1 STEEP", l: 1, c: "#e07a3d" });
      this.playTone(261.63, "sine", 0.2, 0.04);
    } else {
      (state.world.floatingTexts || (state.world.floatingTexts = [])).push({ x: student.x, y: student.y - 20, t: `CHADO FORM +${pts}`, l: 1, c: "#c7bc8a" });
      this.playTone(329.63, "sine", 0.15, 0.03);
    }
    state.stats.harmony += pts; state.score = state.stats.harmony;
    for (let i = 0; i < 8; i++) (state.world.particles || (state.world.particles = [])).push({ x: student.x, y: student.y, vx: (Math.random() - 0.5) * 80, vy: (Math.random() - 0.5) * 80, l: 0.6, c: "#f0a3b5" });
  },
  endTurn: function(state) {
    state.stats.serenity -= 10; state.stats.turn += 1;
    state.player.squad.forEach(st => { st.ap = st.maxAp; });
    (state.world.floatingTexts || (state.world.floatingTexts = [])).push({ x: 400, y: 180, t: `TURN ${state.stats.turn} // SERENITY -10`, l: 1.2, c: "#c84b31" });
    this.playTone(130.81, "triangle", 0.3, 0.05);
  },
  update: function(dt, state, engine) {
    if (state.paused) return;
    const cur = state.player.squad.find(s => s.id === state.player.selectedStudentId) || state.player.squad[0];
    state.player.squad.forEach(st => {
      const tgt = this.axialToPixel(st.q, st.r, state);
      st.x += (tgt.x - st.x) * Math.min(1, dt * 10); st.y += (tgt.y - st.y) * Math.min(1, dt * 10);
    });
    if (state.pointer && state.pointer.clicked) {
      const ax = this.pixelToAxial(state.pointer.x, state.pointer.y, state);
      const clickedSt = state.player.squad.find(s => s.q === ax.q && s.r === ax.r);
      if (clickedSt) {
        state.player.selectedStudentId = clickedSt.id; this.playTone(440, "sine", 0.1, 0.03);
      } else {
        const hex = state.world.grid.find(h => h.q === ax.q && h.r === ax.r);
        const occ = state.player.squad.some(s => s.q === ax.q && s.r === ax.r);
        if (hex && !occ && hex.type !== "LANTERN" && hex.type !== "JUDGE") {
          const d = this.hexDist(cur, hex);
          if (d === 1 && cur.ap >= 1) {
            cur.q = hex.q; cur.r = hex.r; cur.ap -= 1;
            this.playTone(196, "sine", 0.12, 0.04);
            (state.world.particles || (state.world.particles = [])).push({ x: cur.x, y: cur.y, vx: 0, vy: -20, l: 0.3, c: "#8c7a56" });
          }
        }
      }
      state.pointer.clicked = false;
    }
    const jumpPressed = !!(state.keys && state.keys.jump);
    if (jumpPressed && !this.prevKeyJump) this.doActionServe(state, cur);
    this.prevKeyJump = jumpPressed;
    if (state.player.squad.every(s => s.ap === 0)) this.endTurn(state);
    if (state.stats.serenity <= 0) engine.emit("DEFEAT_TRIGGERED", state);
    if (state.stats.harmony >= 500) engine.emit("VICTORY_ACHIEVED", state);
    state.world.floatingTexts.forEach(f => { f.y -= 25 * dt; f.l -= dt; });
    state.world.floatingTexts = state.world.floatingTexts.filter(f => f.l > 0);
    state.world.particles.forEach(p => { p.x += p.vx * dt; p.y += p.vy * dt; p.l -= dt; });
    state.world.particles = state.world.particles.filter(p => p.l > 0);
  },
  renderWorldFloor: function(ctx, state) {
    const g = ctx.createRadialGradient(400, 310, 50, 400, 310, 360);
    g.addColorStop(0, "#faf4e4"); g.addColorStop(1, "#d8ce9e");
    ctx.fillStyle = g; ctx.fillRect(0, 0, 800, 600);
    const radGlow = ctx.createRadialGradient(400, 310, 6, 400, 310, 45);
    radGlow.addColorStop(0, "rgba(224,122,61,0.6)"); radGlow.addColorStop(1, "rgba(224,122,61,0)");
    ctx.fillStyle = radGlow; ctx.beginPath(); ctx.arc(400, 310, 45, 0, Math.PI * 2); ctx.fill();
    state.world.grid.forEach(h => {
      const p = this.axialToPixel(h.q, h.r, state);
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const ang = (Math.PI / 180) * (60 * i + 30);
        const x = p.x + state.world.hexSize * Math.cos(ang), y = p.y + state.world.hexSize * Math.sin(ang);
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.closePath();
      let fill = "#c7bc8a";
      if (h.type === "HEARTH") fill = "#6e4e37";
      else if (h.type === "LANTERN") fill = "#8c7a56";
      else if (h.type === "JUDGE") fill = "#faf4e4";
      ctx.fillStyle = fill; ctx.fill();
      ctx.strokeStyle = "#1e1b18"; ctx.lineWidth = 1.6; ctx.stroke();
      if (h.type === "HEARTH") {
        ctx.fillStyle = "#e07a3d"; ctx.fillRect(p.x - 7, p.y - 7, 14, 14);
      } else if (h.type === "JUDGE") {
        ctx.fillStyle = "#1e1b18"; ctx.font = "9px monospace"; ctx.textAlign = "center";
        ctx.fillText("JUDGE", p.x, p.y - 3); ctx.fillText(h.craving, p.x, p.y + 9);
      }
    });
  },
  renderEntities: function(ctx, state) {
    const cur = state.player.squad.find(s => s.id === state.player.selectedStudentId);
    if (cur) {
      state.world.grid.forEach(h => {
        if (this.hexDist(cur, h) === 1 && h.type !== "LANTERN" && h.type !== "JUDGE") {
          const p = this.axialToPixel(h.q, h.r, state);
          ctx.strokeStyle = "rgba(82,140,78,0.7)"; ctx.lineWidth = 2.5; ctx.strokeRect(p.x - 14, p.y - 14, 28, 28);
        }
      });
    }
    state.player.squad.forEach(st => {
      ctx.save(); ctx.translate(st.x, st.y);
      if (st.id === state.player.selectedStudentId) {
        ctx.strokeStyle = "#c84b31"; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.arc(0, 0, 18, 0, Math.PI * 2); ctx.stroke();
      }
      ctx.fillStyle = "#1e1b18"; ctx.beginPath(); ctx.arc(0, -2, 12, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = st.ribbon; ctx.beginPath(); ctx.arc(0, 6, 6, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#faf4e4"; ctx.font = "bold 9px monospace"; ctx.textAlign = "center";
      ctx.fillText(st.tea[0], 0, 1);
      ctx.fillStyle = "#1e1b18"; ctx.fillText(`AP ${st.ap}`, 0, 22);
      ctx.restore();
    });
    state.world.particles.forEach(p => {
      ctx.fillStyle = p.c; ctx.beginPath(); ctx.arc(p.x, p.y, 2.5, 0, Math.PI * 2); ctx.fill();
    });
    state.world.floatingTexts.forEach(f => {
      ctx.fillStyle = f.c; ctx.font = "bold 11px monospace"; ctx.textAlign = "center";
      ctx.fillText(f.t, f.x, f.y);
    });
  },
  renderHUD: function(ctx, state) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#1e1b18"; ctx.fillRect(0, 0, 800, 36);
    ctx.fillStyle = "#c84b31"; ctx.fillRect(0, 34, 800, 2);
    ctx.font = "bold 12px monospace"; ctx.textAlign = "left";
    ctx.fillStyle = "#faf4e4"; ctx.fillText("CHADO TACTICS", 18, 22);
    ctx.fillStyle = "#528c4e"; ctx.fillText(`HARMONY: ${state.stats.harmony}`, 160, 22);
    ctx.fillStyle = "#e07a3d"; ctx.fillText(`SERENITY: ${state.stats.serenity}%`, 300, 22);
    ctx.fillStyle = "#faf4e4"; ctx.fillText(`TURN: ${state.stats.turn}/${state.stats.maxTurns}`, 440, 22);
    const sel = state.player.squad.find(s => s.id === state.player.selectedStudentId);
    if (sel) {
      ctx.fillStyle = "#f0a3b5"; ctx.fillText(`ACTIVE: ${sel.name} [AP: ${sel.ap}/3] [SPACE: Brew/Serve]`, 560, 22);
    }
  }
});
