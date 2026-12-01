"""
tests/test_studio_v9_to_v10.py
Pure-Python unit and live headless verification tests covering:
  - Studio v9.0: PlaytestInspector + StudioSelfHealer wiring in codebase_engineer.py and validate_webapp.py
  - Studio v9.5: Headless Browser Framebuffer & Behavioral Telemetry Runner (entropy, contrast, motion,
                 archetype-safe state.player visibility, CI/require-headless enforcement)
  - Studio v10.0: Declarative Multi-Pass Scene Graph API pass ordering & legacy render/renderPostWorldPass compatibility
"""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services.agent_runtime.src.codebase_engineer import (
    CodebaseEngineerAgent,
    UNIVERSAL_MICROKERNEL_CONTRACT,
)
from services.agent_runtime.src.playtest_inspector import PlaytestInspector
from tools import headless_telemetry_runner as htr
from tools import validate_webapp

REPO_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_PASS_ORDER = [
    "renderSky",
    "renderParallax",
    "renderWorldFloor",
    "renderEntities",
    "renderLighting",
    "renderForeground",
    "renderHUD",
    "renderModal",
]


class TestStudioV9Wiring(unittest.TestCase):
    def test_playtest_inspector_heals_echo_and_occluded_hud(self) -> None:
        buggy_js = """
window.StudioEngine.registerModule("Milestone_v0_2_0", {
  render: function(ctx, state, engine) {
    engine.Assets.drawArticulatedRunner(ctx, echo.x, echo.y, 'RUN', 0, 200, 0, { scale: 1.0 });
    ctx.fillText("BIOME: CITADEL", 40, 68);
  }
});
"""
        inspector = PlaytestInspector(REPO_ROOT)
        healed, repairs = inspector.heal_plugin_code(buggy_js, "milestone_v0_2_0.js")
        self.assertEqual(len(repairs), 2)
        self.assertIn("isAfterimage: true", healed)
        self.assertIn(f"ctx.fillText(\"BIOME: CITADEL\", 40, {PlaytestInspector.SAFE_BOTTOM_HUD_Y})", healed)

        # Idempotent on second pass
        healed2, repairs2 = inspector.heal_plugin_code(healed, "milestone_v0_2_0.js")
        self.assertEqual(repairs2, [])
        self.assertEqual(healed2, healed)

    def test_playtest_inspector_verify_invariants_audit_and_auto_heal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "milestone_v0_3_0.js"
            p.write_text(
                'window.StudioEngine.registerModule("Milestone_v0_3_0", {\n'
                '  renderHUD: function(ctx) { ctx.fillText("SECTOR 04", 20, 72); }\n'
                "});\n",
                encoding="utf-8",
            )
            inspector = PlaytestInspector(Path(tmp))
            ok_strict, msg_strict = inspector.verify_playtest_invariants([p], auto_heal=False)
            self.assertFalse(ok_strict)
            self.assertIn("unhealed regression", msg_strict)

            ok_heal, msg_heal = inspector.verify_playtest_invariants([p], auto_heal=True)
            self.assertTrue(ok_heal)
            self.assertIn("Auto-Healed", msg_heal)
            self.assertIn(str(PlaytestInspector.SAFE_BOTTOM_HUD_Y), p.read_text(encoding="utf-8"))

    def test_codebase_engineer_post_synthesis_healers_run_v7_and_v9(self) -> None:
        buggy_v2 = """
window.StudioEngine.registerModule("Milestone_v0_2_0", {
  update: function(dt, state) {
    state.world.cameraY = state.player.y - 300;
  },
  render: function(ctx, state, engine) {
    ctx.fillRect(0, 0, 800, 600);
    engine.Assets.drawArticulatedRunner(ctx, afterimage.x, afterimage.y, 'RUN', 0, 200, 0, { scale: 1.0 });
    ctx.fillText("BIOME: REACTOR", 40, 64);
  }
});
"""
        engineer = CodebaseEngineerAgent(workspace_root=REPO_ROOT)
        healed, repairs = engineer._apply_post_synthesis_healers("milestone_v0_2_0.js", buggy_v2)

        self.assertTrue(any(r.startswith("v7:") for r in repairs), f"Missing v7 repairs: {repairs}")
        self.assertTrue(any(r.startswith("v9:") for r in repairs), f"Missing v9 repairs: {repairs}")
        self.assertNotIn("ctx.fillRect(0, 0, 800, 600);", healed)
        self.assertNotIn("state.world.cameraY = state.player.y - 300;", healed)
        self.assertIn("isAfterimage: true", healed)
        self.assertIn(str(PlaytestInspector.SAFE_BOTTOM_HUD_Y), healed)

    def test_codebase_engineer_synthesis_writes_healed_plugin(self) -> None:
        buggy_llm_output = """```javascript
window.StudioEngine.registerModule("Milestone_v0_2_0", {
  init: function(state) {},
  update: function(dt, state) {
    state.world.cameraY = state.player.y - 250;
  },
  renderEntities: function(ctx, state, engine) {
    engine.Assets.drawArticulatedRunner(ctx, echo.x, echo.y, 'RUN', 0, 200, 0, { scale: 1.0 });
  },
  renderHUD: function(ctx, state) {
    ctx.fillText("SECTOR: BADLANDS", 24, 62);
  }
});
```"""
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / "web_client" / "js").mkdir(parents=True)
            (ws / "web_client" / "index.html").write_text(
                (REPO_ROOT / "web_client" / "index_template.html").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            engineer = CodebaseEngineerAgent(workspace_root=ws)
            with (
                mock.patch.object(engineer.gateway, "complete", return_value=buggy_llm_output),
                mock.patch.object(engineer, "_verify_full_stack_in_sandbox", return_value=(True, "ok")),
            ):
                ok = engineer._synthesize_cohesive_milestone_plugin(
                    "v0.2.0",
                    [{"discipline": "Gameplay", "title": "Echo", "technical_specification": "Add echo."}],
                )
            self.assertTrue(ok)
            written = (ws / "web_client" / "js" / "milestone_v0_2_0.js").read_text(encoding="utf-8")
            self.assertIn("isAfterimage: true", written)
            self.assertIn(str(PlaytestInspector.SAFE_BOTTOM_HUD_Y), written)
            self.assertNotIn("state.world.cameraY = state.player.y - 250;", written)

    def test_validate_webapp_microkernel_audit_includes_playtest_inspector(self) -> None:
        ok, detail = validate_webapp.run_headless_microkernel_audit()
        self.assertTrue(ok, detail)
        self.assertIn("Aesthetic Critique v8.0", detail)
        self.assertIn("Self-Healing QA v7.0", detail)
        self.assertIn("PlaytestInspector v9.0 Verified", detail)


class TestStudioV95Telemetry(unittest.TestCase):
    def test_rgba_entropy_and_contrast_distinguishes_blank_vs_rich_frames(self) -> None:
        w, h = 16, 16
        black = [0, 0, 0, 255] * (w * h)
        black_stats = htr.compute_rgba_entropy_and_contrast(black, w, h)
        self.assertEqual(black_stats["shannon_entropy"], 0.0)
        self.assertEqual(black_stats["luminance_stddev"], 0.0)
        self.assertEqual(black_stats["non_black_ratio"], 0.0)

        solid_blue = [20, 40, 120, 255] * (w * h)
        solid_stats = htr.compute_rgba_entropy_and_contrast(solid_blue, w, h)
        self.assertEqual(solid_stats["shannon_entropy"], 0.0)
        self.assertEqual(solid_stats["luminance_stddev"], 0.0)
        self.assertEqual(solid_stats["non_black_ratio"], 1.0)

        # Rich gradient scene
        rich: list[int] = []
        for y in range(h):
            for x in range(w):
                rich.extend([x * 16, y * 16, ((x + y) * 8) % 256, 255])
        rich_stats = htr.compute_rgba_entropy_and_contrast(rich, w, h)
        self.assertGreater(rich_stats["shannon_entropy"], 2.0)
        self.assertGreater(rich_stats["luminance_stddev"], 30.0)
        self.assertGreater(rich_stats["non_black_ratio"], 0.9)

        # Motion diff check
        self.assertEqual(htr.compute_frame_diff_ratio(rich, rich), 0.0)
        shifted = rich[4:] + rich[:4]
        self.assertGreater(htr.compute_frame_diff_ratio(rich, shifted), 0.5)

    def _base_passing_report(self) -> dict:
        return {
            "archetype": "platformer",
            "studio_errors": [],
            "page_errors": [],
            "frames": 300,
            "canvas": {"mounted": True, "width": 800, "height": 600},
            "framebuffer": {
                "max_entropy": 2.4,
                "max_contrast": 38.5,
                "max_non_black_ratio": 0.72,
                "max_frame_diff_ratio": 0.25,
            },
            "player": {"present": True, "screenX": 160, "screenY": 340, "visible_ratio": 0.98},
            "timing": {"fps": 58.2, "avg_dt_ms": 17.2, "max_dt_ms": 48.0},
        }

    def test_evaluate_telemetry_report_validates_all_invariants(self) -> None:
        ok, failures, summary = htr.evaluate_telemetry_report(self._base_passing_report())
        self.assertTrue(ok, failures)
        self.assertIn("300 frames", summary)

        # Non-zero studio errors
        bad_err = self._base_passing_report()
        bad_err["studio_errors"] = [{"source": "test", "msg": "boom"}]
        ok, failures, _ = htr.evaluate_telemetry_report(bad_err)
        self.assertFalse(ok)
        self.assertTrue(any("__STUDIO_ERRORS__" in f for f in failures))

        # Blank canvas
        bad_blank = self._base_passing_report()
        bad_blank["framebuffer"]["max_entropy"] = 0.0
        bad_blank["framebuffer"]["max_contrast"] = 0.0
        bad_blank["framebuffer"]["max_non_black_ratio"] = 0.0
        ok, failures, _ = htr.evaluate_telemetry_report(bad_blank)
        self.assertFalse(ok)
        self.assertGreaterEqual(len(failures), 3)

        # Frozen render
        bad_frozen = self._base_passing_report()
        bad_frozen["framebuffer"]["max_frame_diff_ratio"] = 0.0
        ok, failures, _ = htr.evaluate_telemetry_report(bad_frozen)
        self.assertFalse(ok)
        self.assertTrue(any("Frozen render" in f for f in failures))

        # Off-screen spatial player fails
        bad_player = self._base_passing_report()
        bad_player["player"]["visible_ratio"] = 0.0
        ok, failures, _ = htr.evaluate_telemetry_report(bad_player)
        self.assertFalse(ok)
        self.assertTrue(any("state.player viewport visibility" in f for f in failures))

    def test_evaluate_telemetry_report_is_archetype_safe_for_non_spatial_games(self) -> None:
        # Tactical grid (TRINITAS-style) without spatial player avatar must not fail player bbox check
        grid_report = self._base_passing_report()
        grid_report["archetype"] = "tactical_grid"
        grid_report["player"] = {"present": True, "screenX": -999, "screenY": -999, "visible_ratio": 0.0}
        ok, failures, summary = htr.evaluate_telemetry_report(grid_report)
        self.assertTrue(ok, failures)
        self.assertIn("playerVis=N/A(tactical_grid)", summary)

        # Generic game with state.player = null (no spatial player entity) also skips bbox check
        null_player = self._base_passing_report()
        null_player["archetype"] = "generic_canvas"
        null_player["player"] = {"present": False, "visible_ratio": 0.0}
        ok2, failures2, _ = htr.evaluate_telemetry_report(null_player)
        self.assertTrue(ok2, failures2)

    def test_templates_contain_v95_error_and_telemetry_hooks(self) -> None:
        for rel in ("web_client/index_template.html", "web_client/index.html"):
            html = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("window.__STUDIO_ERRORS__", html, rel)
            self.assertIn("unhandledrejection", html, rel)
            self.assertIn("window.__STUDIO_TELEMETRY__", html, rel)
            self.assertIn("activeVisibleFrames", html, rel)

    def test_validate_webapp_graceful_local_skip_vs_ci_strict_enforcement(self) -> None:
        unavailable = {
            "available": False,
            "passed": False,
            "skip_reason": "mocked missing playwright",
            "failures": ["mocked missing playwright"],
            "summary": "unavailable",
        }
        with (
            mock.patch.object(validate_webapp, "run_headless_microkernel_audit", return_value=(True, "ok")),
            mock.patch.object(htr, "run_headless_telemetry_gauntlet", return_value=unavailable),
            mock.patch("urllib.request.urlopen") as mock_open,
            mock.patch.dict(os.environ, {"CI": "", "AETHELGARD_REQUIRE_HEADLESS": ""}, clear=False),
        ):
            mock_open.return_value.__enter__.return_value.status = 200
            # Local non-CI shell gracefully warns and returns True
            self.assertTrue(validate_webapp.audit_webapp_playability(require_headless=None))
            # Explicit --require-headless fails hard
            self.assertFalse(validate_webapp.audit_webapp_playability(require_headless=True))

        with (
            mock.patch.object(validate_webapp, "run_headless_microkernel_audit", return_value=(True, "ok")),
            mock.patch.object(htr, "run_headless_telemetry_gauntlet", return_value=unavailable),
            mock.patch.dict(os.environ, {"CI": "true"}, clear=False),
        ):
            # CI=true fails hard even if skip_headless=True is passed
            self.assertFalse(validate_webapp.audit_webapp_playability(require_headless=None, skip_headless=True))


class TestStudioV10SceneGraph(unittest.TestCase):
    def test_templates_declare_exact_eight_pass_scene_graph_order_and_legacy_compat(self) -> None:
        for rel in ("web_client/index_template.html", "web_client/index.html"):
            html = (REPO_ROOT / rel).read_text(encoding="utf-8")
            match = re.search(r"const STUDIO_RENDER_PASS_ORDER\s*=\s*\[(.*?)\];", html, re.DOTALL)
            self.assertIsNotNone(match, f"Missing STUDIO_RENDER_PASS_ORDER in {rel}")
            declared = re.findall(r"'([a-zA-Z0-9_]+)'", match.group(1))
            self.assertEqual(declared, EXPECTED_PASS_ORDER, f"Incorrect pass order in {rel}")
            self.assertIn("renderPostWorldPass", html, f"Legacy renderPostWorldPass missing in {rel}")
            self.assertIn("engine.hooks.render", html, f"Legacy hooks.render missing in {rel}")

    def test_microkernel_contract_targets_declarative_multipass_hooks(self) -> None:
        for pass_name in EXPECTED_PASS_ORDER:
            self.assertIn(pass_name, UNIVERSAL_MICROKERNEL_CONTRACT)
        self.assertIn("do NOT define `renderPostWorldPass` in new milestones", UNIVERSAL_MICROKERNEL_CONTRACT)
        # Ensure universal contract stays genre-neutral (no platformer leaks)
        for forbidden in ("Coyote Time", "Jump Buffer", "LEDGE_MANTLE", "drawArticulatedRunner", "2.35:1"):
            self.assertNotIn(forbidden, UNIVERSAL_MICROKERNEL_CONTRACT)

    def test_live_headless_chromium_multipass_order_and_legacy_compat(self) -> None:
        pw_ok, _ = htr.is_playwright_available()
        if not pw_ok:
            self.skipTest("Playwright not installed")

        from playwright.sync_api import sync_playwright

        template_html = (REPO_ROOT / "web_client" / "index_template.html").read_text(encoding="utf-8")
        probe_script = """
        <script>
        window.__PASS_LOG__ = [];
        window.StudioEngine.registerModule("Milestone_v0_1_0", {
          render: function(ctx) {
            window.__PASS_LOG__.push("Legacy:render");
            ctx.fillStyle = "#112233";
            ctx.fillRect(0, 0, 800, 600);
          },
          renderPostWorldPass: function(ctx) {
            window.__PASS_LOG__.push("Legacy:renderPostWorldPass");
          }
        });
        window.StudioEngine.registerModule("PluginA", {
          renderSky: function() { window.__PASS_LOG__.push("A:renderSky"); },
          renderParallax: function() { window.__PASS_LOG__.push("A:renderParallax"); },
          renderWorldFloor: function() { window.__PASS_LOG__.push("A:renderWorldFloor"); },
          renderEntities: function() { window.__PASS_LOG__.push("A:renderEntities"); },
          renderLighting: function() { window.__PASS_LOG__.push("A:renderLighting"); },
          renderForeground: function() { window.__PASS_LOG__.push("A:renderForeground"); },
          renderHUD: function() { window.__PASS_LOG__.push("A:renderHUD"); },
          renderModal: function() { window.__PASS_LOG__.push("A:renderModal"); }
        });
        window.StudioEngine.registerModule("PluginB", {
          renderSky: function() { window.__PASS_LOG__.push("B:renderSky"); },
          renderParallax: function() { window.__PASS_LOG__.push("B:renderParallax"); },
          renderEntities: function() { window.__PASS_LOG__.push("B:renderEntities"); },
          renderHUD: function() { window.__PASS_LOG__.push("B:renderHUD"); }
        });
        </script>
        """
        injected_html = template_html.replace("</body>", probe_script + "\n</body>", 1)

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception as exc:
                self.skipTest(f"Headless Chromium unavailable: {exc}")
            try:
                page = browser.new_page(viewport={"width": 900, "height": 700})
                page.set_content(injected_html, wait_until="domcontentloaded")
                page.wait_for_function(
                    "() => window.__STUDIO_TELEMETRY__ && window.__STUDIO_TELEMETRY__.frames >= 2",
                    timeout=10000,
                )
                result = page.evaluate(
                    """() => ({
                      errors: window.__STUDIO_ERRORS__,
                      lastFramePasses: window.__STUDIO_TELEMETRY__.lastFramePasses,
                      passOrder: window.StudioEngine.renderPassOrder,
                      firstFrameLog: window.__PASS_LOG__.slice(0, 14)
                    })"""
                )
                # Also verify unhandledrejection listener captures async errors
                page.evaluate("() => { Promise.reject(new Error('synthetic_async_fault')); }")
                page.wait_for_function(
                    "() => window.__STUDIO_ERRORS__.some(e => e.source === 'unhandledrejection')",
                    timeout=5000,
                )
                rejection_errors = page.evaluate("() => window.__STUDIO_ERRORS__")
            finally:
                browser.close()

        self.assertEqual(result["errors"], [])
        self.assertEqual(result["passOrder"], EXPECTED_PASS_ORDER)
        self.assertEqual(
            result["firstFrameLog"],
            [
                "A:renderSky",
                "B:renderSky",
                "A:renderParallax",
                "B:renderParallax",
                "A:renderWorldFloor",
                "Legacy:render",
                "A:renderEntities",
                "B:renderEntities",
                "A:renderLighting",
                "A:renderForeground",
                "Legacy:renderPostWorldPass",
                "A:renderHUD",
                "B:renderHUD",
                "A:renderModal",
            ],
        )
        self.assertEqual(
            result["lastFramePasses"],
            [
                "PluginA:renderSky",
                "PluginB:renderSky",
                "PluginA:renderParallax",
                "PluginB:renderParallax",
                "PluginA:renderWorldFloor",
                "Milestone_v0_1_0:render",
                "PluginA:renderEntities",
                "PluginB:renderEntities",
                "PluginA:renderLighting",
                "PluginA:renderForeground",
                "Milestone_v0_1_0:renderPostWorldPass",
                "PluginA:renderHUD",
                "PluginB:renderHUD",
                "PluginA:renderModal",
            ],
        )
        self.assertTrue(
            any(e.get("source") == "unhandledrejection" and "synthetic_async_fault" in e.get("msg", "") for e in rejection_errors)
        )


if __name__ == "__main__":
    unittest.main()
