"""
tests/test_core_gameplay_qa_archetypes.py
Pure-Python unit tests verifying Studio v10.0 multi-pass & Studio v10.5 archetype-aware
Core Gameplay QA, SandboxGuard candidate staging, tactical_grid GDD resolution, and
turn-based headless telemetry motion expectations.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from services.agent_runtime.src.archetypes import (
    format_archetype_contract,
    infer_archetype,
    load_archetype,
    resolve_workspace_archetype,
)
from services.agent_runtime.src.codebase_engineer import CodebaseEngineerAgent
from services.agent_runtime.src.studio_self_healer import StudioSelfHealer
from tools import headless_telemetry_runner as htr
from tools import validate_webapp

REPO_ROOT = Path(__file__).resolve().parents[1]
INDEX_TEMPLATE_HTML = (REPO_ROOT / "web_client" / "index_template.html").read_text(encoding="utf-8")

CHADO_TACTICS_GDD = """# CHADO TACTICS // CEREMONIAL HEX DUEL

**Genre:** Turn-Based Hex-Grid Tactical Roguelite
**Engine Type:** CANVAS_2D

## 1. Core Loop
Command a tea-house squad of ceremonial units across a centered hex-grid board.
Take discrete alternating turns spending action points to reposition units, cast tea-steam wards,
and outmaneuver rival factions across procedural hex tiles.
"""

PLATFORMER_GDD = """# SKYLINE RUNNER

**Genre:** Cinematic Action Platformer & Side-Scrolling Runner
**Engine Type:** CANVAS_2D

## 1. Core Loop
Sprint across rooftops with Coyote Time, Jump Buffer, and Ledge-Mantle mechanics.
"""

TACTICAL_GRID_V1_MULTIPASS_JS = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  init: function(state) {
    const w = state.world;
    w.hexes = [
      { q: 0, r: 0, x: 400, y: 300, terrain: "TATAMI" },
      { q: 1, r: 0, x: 454, y: 300, terrain: "STONE" }
    ];
    w.units = [
      { id: "tea_master", q: 0, r: 0, x: 400, y: 300, hp: 10, faction: "ALLY" },
      { id: "rival_monk", q: 1, r: 0, x: 454, y: 300, hp: 8, faction: "ENEMY" }
    ];
    w.hoveredHex = 0;
    w.selectedHex = 0;
    w.turnPhase = "PLAYER_TURN";
    w.pulsePhase = 0;
  },
  update: function(dt, state) {
    state.world.pulsePhase = (state.world.pulsePhase || 0) + dt * 2.5;
  },
  renderWorldFloor: function(ctx, state) {
    const w = state.world;
    ctx.fillStyle = "#12161f";
    ctx.fillRect(0, 0, 800, 600);
    for (let i = 0; i < w.hexes.length; i++) {
      const hex = w.hexes[i];
      ctx.beginPath();
      for (let s = 0; s < 6; s++) {
        const ang = (Math.PI / 3) * s;
        const px = hex.x + Math.cos(ang) * 28;
        const py = hex.y + Math.sin(ang) * 28;
        if (s === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.fillStyle = i === w.selectedHex ? "#2b4c3f" : "#1e2736";
      ctx.fill();
      ctx.strokeStyle = i === w.hoveredHex ? "#e2c07d" : "#4b5d73";
      ctx.stroke();
    }
  },
  renderEntities: function(ctx, state) {
    const w = state.world;
    const bob = Math.sin(w.pulsePhase || 0) * 2;
    for (let i = 0; i < w.units.length; i++) {
      const unit = w.units[i];
      ctx.fillStyle = unit.faction === "ALLY" ? "#7dd3fc" : "#fb7185";
      ctx.beginPath();
      ctx.arc(unit.x, unit.y + bob, 12, 0, Math.PI * 2);
      ctx.fill();
    }
  },
  renderHUD: function(ctx, state) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#f8fafc";
    ctx.fillText("TURN: " + (state.world.turnPhase || "PLAYER_TURN"), 20, 24);
  }
});
"""

PLATFORMER_V1_MISSING_PLAYER_RENDER_JS = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  init: function(state) {
    state.player.x = 160;
    state.player.y = 340;
    state.world.platforms = [{ x: 0, y: 400, w: 800, h: 120 }];
  },
  update: function(dt, state) {
    state.player.x += 120 * dt;
  },
  renderSky: function(ctx) {
    ctx.fillStyle = "#0b1220";
    ctx.fillRect(0, 48, 800, 504);
  },
  renderWorldFloor: function(ctx, state) {
    for (let i = 0; i < state.world.platforms.length; i++) {
      const pl = state.world.platforms[i];
      ctx.fillStyle = "#334155";
      ctx.fillRect(pl.x, pl.y, pl.w, pl.h);
    }
  }
});
"""

PLATFORMER_V1_VALID_MULTIPASS_JS = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  init(state) {
    state.player.x = 160;
    state.player.y = 340;
  },
  update(dt, state) {
    state.player.x += 120 * dt;
  },
  drawHero(ctx, state, engine) {
    const p = state.player;
    engine.Assets.drawArticulatedRunner(ctx, p.x, p.y, "RUN", 0, p.vx, p.vy, { scale: 1.0 });
  },
  renderEntities(ctx, state, engine) {
    this.drawHero(ctx, state, engine);
  }
});
"""


def _init_temp_workspace(tmp_dir: str, gdd_text: str, archetype_in_active: str | None = None) -> Path:
    ws = Path(tmp_dir)
    (ws / "projects" / "inbox").mkdir(parents=True, exist_ok=True)
    (ws / "web_client" / "js").mkdir(parents=True, exist_ok=True)
    (ws / "web_client" / "index.html").write_text(INDEX_TEMPLATE_HTML, encoding="utf-8")
    (ws / "projects" / "inbox" / "GDD.md").write_text(gdd_text, encoding="utf-8")
    if archetype_in_active is not None:
        (ws / "projects" / "active_project.json").write_text(
            json.dumps({"title": "Test Project", "archetype": archetype_in_active}),
            encoding="utf-8",
        )
    return ws


class TestCoreGameplayQAArchetypes(unittest.TestCase):
    def test_tactical_grid_multipass_hex_and_units_passes_core_qa_and_sandbox_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            ws = _init_temp_workspace(tmp_dir, CHADO_TACTICS_GDD)
            self.assertEqual(resolve_workspace_archetype(ws), "tactical_grid")

            # 1. SandboxGuard on a brand-new empty web_client/js/ workspace (no milestone_v0_1_0.js on disk yet)
            engineer = CodebaseEngineerAgent(workspace_root=ws)
            candidate_path = ws / "web_client" / "js" / "milestone_v0_1_0.js"
            ok_sandbox, msg_sandbox = engineer._verify_full_stack_in_sandbox(
                candidate_path,
                TACTICAL_GRID_V1_MULTIPASS_JS,
            )
            self.assertTrue(ok_sandbox, f"SandboxGuard unexpectedly rejected tactical_grid v0.1.0: {msg_sandbox}")
            self.assertIn("archetype=tactical_grid", msg_sandbox)
            self.assertIn("renderWorldFloor", msg_sandbox)
            self.assertIn("renderEntities", msg_sandbox)
            self.assertIn("renderHUD", msg_sandbox)

            # 2. Written milestone_v0_1_0.js passes StudioSelfHealer and validate_webapp audit directly
            candidate_path.write_text(TACTICAL_GRID_V1_MULTIPASS_JS, encoding="utf-8")
            ok_healer, msg_healer = StudioSelfHealer.verify_core_gameplay_invariants(
                [candidate_path],
                archetype="tactical_grid",
            )
            self.assertTrue(ok_healer, msg_healer)
            self.assertIn("Self-Healing QA v7.0", msg_healer)

            ok_audit, msg_audit = validate_webapp.run_headless_microkernel_audit(workspace_root=ws)
            self.assertTrue(ok_audit, msg_audit)

            # 3. Re-verifying an updated milestone_v0_1_0.js via SandboxGuard does not trigger duplicate module errors
            ok_resynth, msg_resynth = engineer._verify_full_stack_in_sandbox(
                candidate_path,
                TACTICAL_GRID_V1_MULTIPASS_JS,
            )
            self.assertTrue(ok_resynth, f"SandboxGuard failed re-verification of existing v0.1.0: {msg_resynth}")

    def test_tactical_grid_without_render_loop_or_board_structures_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir) / "milestone_v0_1_0.js"

            # Case 1: No render hooks at all
            p.write_text(
                'window.StudioEngine.registerModule("Milestone_v0_1_0", {\n'
                '  init: function(state) { state.world.hexes = []; },\n'
                '  update: function(dt, state) {}\n'
                "});\n",
                encoding="utf-8",
            )
            ok, msg = StudioSelfHealer.verify_core_gameplay_invariants([p], archetype="tactical_grid")
            self.assertFalse(ok)
            self.assertIn("missing render loop", msg)

            # Case 2: Has renderSky backdrop only, no board/grid/hex/tile/unit/entity draw
            p.write_text(
                'window.StudioEngine.registerModule("Milestone_v0_1_0", {\n'
                '  renderSky: function(ctx) { ctx.fillStyle = "#111"; ctx.fillRect(0, 0, 800, 600); }\n'
                "});\n",
                encoding="utf-8",
            )
            ok2, msg2 = StudioSelfHealer.verify_core_gameplay_invariants([p], archetype="tactical_grid")
            self.assertFalse(ok2)
            self.assertIn("missing tactical_grid board/grid/hex/unit render loop", msg2)

    def test_platformer_missing_player_render_loop_still_fails_qa_and_sandbox_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            ws = _init_temp_workspace(tmp_dir, PLATFORMER_GDD)
            self.assertEqual(resolve_workspace_archetype(ws), "platformer")

            engineer = CodebaseEngineerAgent(workspace_root=ws)
            candidate_path = ws / "web_client" / "js" / "milestone_v0_1_0.js"

            # Mutates state.player in init/update, draws sky & platforms, but never renders player
            ok_sandbox, msg_sandbox = engineer._verify_full_stack_in_sandbox(
                candidate_path,
                PLATFORMER_V1_MISSING_PLAYER_RENDER_JS,
            )
            self.assertFalse(ok_sandbox, "Platformer missing player render loop should fail SandboxGuard")
            self.assertIn("missing protagonist/player render loop", msg_sandbox)

            # Commented-out player draw must not fool the static check
            commented_only = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  init: function(state) { state.player.x = 100; },
  // renderEntities: function(ctx, state) { ctx.fillRect(state.player.x, state.player.y, 20, 30); }
  renderSky: function(ctx) { ctx.fillRect(0, 0, 800, 600); }
});
"""
            ok_commented, msg_commented = engineer._verify_full_stack_in_sandbox(
                candidate_path,
                commented_only,
            )
            self.assertFalse(ok_commented)
            self.assertIn("missing protagonist/player render loop", msg_commented)

            # Valid Studio v10.0 multi-pass platformer with 1-hop helper delegation passes
            ok_valid, msg_valid = engineer._verify_full_stack_in_sandbox(
                candidate_path,
                PLATFORMER_V1_VALID_MULTIPASS_JS,
            )
            self.assertTrue(ok_valid, msg_valid)

    def test_vector_arena_and_dungeon_25d_enforce_protagonist_render_loop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir) / "milestone_v0_1_0.js"

            # Hex-only board with no state.player must fail for spatial protagonist archetypes
            p.write_text(TACTICAL_GRID_V1_MULTIPASS_JS, encoding="utf-8")
            for arch in ("platformer", "vector_arena", "dungeon_25d"):
                ok, msg = StudioSelfHealer.verify_core_gameplay_invariants([p], archetype=arch)
                self.assertFalse(ok, f"Archetype '{arch}' should reject non-player v0.1.0")
                self.assertIn("missing protagonist/player render loop", msg)

            # Spatial protagonist rendered inside renderEntities passes for vector_arena & dungeon_25d
            spatial_js = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  init: function(state) { state.player.x = 400; state.player.y = 300; },
  renderEntities: function(ctx, state) {
    const p = state.player;
    ctx.beginPath();
    ctx.arc(p.x, p.y, 14, 0, Math.PI * 2);
    ctx.fill();
  }
});
"""
            p.write_text(spatial_js, encoding="utf-8")
            for arch in ("vector_arena", "dungeon_25d"):
                ok, msg = StudioSelfHealer.verify_core_gameplay_invariants([p], archetype=arch)
                self.assertTrue(ok, f"Archetype '{arch}' should pass valid multi-pass protagonist render: {msg}")

    def test_generic_canvas_accepts_multipass_entity_render_without_state_player(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir) / "milestone_v0_1_0.js"
            p.write_text(TACTICAL_GRID_V1_MULTIPASS_JS, encoding="utf-8")
            ok, msg = StudioSelfHealer.verify_core_gameplay_invariants([p], archetype="generic_canvas")
            self.assertTrue(ok, msg)

    def test_chado_tactics_gdd_infers_tactical_grid_and_contract_has_ambient_motion_guidance(self) -> None:
        self.assertEqual(infer_archetype(CHADO_TACTICS_GDD), "tactical_grid")
        pack = load_archetype("tactical_grid")
        contract = format_archetype_contract(pack)
        self.assertIn("state.world.hexes", contract)
        self.assertIn("hover", contract.lower())
        self.assertIn("0.0005", contract)

    def test_headless_telemetry_tactical_grid_motion_expectations_preserve_blank_detection(self) -> None:
        def _make_report(archetype: str, diff_ratio: float) -> dict:
            return {
                "archetype": archetype,
                "studio_errors": [],
                "page_errors": [],
                "frames": 300,
                "canvas": {"mounted": True, "width": 800, "height": 600},
                "framebuffer": {
                    "max_entropy": 2.1,
                    "max_contrast": 32.0,
                    "max_non_black_ratio": 0.68,
                    "max_frame_diff_ratio": diff_ratio,
                },
                "player": {"present": False, "visible_ratio": 0.0},
                "timing": {"fps": 60.0, "avg_dt_ms": 16.7, "max_dt_ms": 40.0},
            }

        # Subtle ambient pulse / hex hover motion (0.15%) passes for tactical_grid
        ok_grid, failures_grid, _ = htr.evaluate_telemetry_report(_make_report("tactical_grid", 0.0015))
        self.assertTrue(ok_grid, failures_grid)

        # Truly frozen tactical_grid (0.0%) still fails
        ok_frozen, failures_frozen, _ = htr.evaluate_telemetry_report(_make_report("tactical_grid", 0.0))
        self.assertFalse(ok_frozen)
        self.assertTrue(any("Frozen render" in f for f in failures_frozen))

        # Blank tactical_grid framebuffer still fails all three blank-framebuffer checks
        blank_grid = _make_report("tactical_grid", 0.01)
        blank_grid["framebuffer"]["max_entropy"] = 0.0
        blank_grid["framebuffer"]["max_contrast"] = 0.0
        blank_grid["framebuffer"]["max_non_black_ratio"] = 0.0
        ok_blank, failures_blank, _ = htr.evaluate_telemetry_report(blank_grid)
        self.assertFalse(ok_blank)
        self.assertGreaterEqual(len(failures_blank), 3)

        # Spatial platformer still enforces the stricter 0.005 motion floor
        plat_low_motion = _make_report("platformer", 0.0015)
        plat_low_motion["player"] = {"present": True, "screenX": 160, "screenY": 340, "visible_ratio": 1.0}
        ok_plat, failures_plat, _ = htr.evaluate_telemetry_report(plat_low_motion)
        self.assertFalse(ok_plat)
        self.assertTrue(any("Frozen render" in f for f in failures_plat))


if __name__ == "__main__":
    unittest.main()
