"""
tests/test_multipass_signature_resilience.py
Pure-Python unit and live headless Chromium verification tests covering:
  - CodebaseEngineer UNIVERSAL_MICROKERNEL_CONTRACT strict (ctx, state, engine) parameter law
  - StudioSelfHealer detection & deterministic healing of swapped (state, ctx) signatures across
    all 8 Studio v10.0 declarative pass hooks + legacy render/renderPostWorldPass (on v0.1.0 & v0.2.0+)
  - StudioSelfHealer detection & deterministic healing of missing-ctx Assets.drawForegroundSilhouettePass(1.35)
  - Static QA rejection of unrepairable invalid render* signatures in StudioSelfHealer & validate_webapp
  - BlueprintPlanner dynamic $0.00 derivation/reset & archiving of projects/aesthetic_target.json
  - AestheticCritiqueEngine palette surfacing & platformer-only asset mandate gating
  - Live headless Chromium verification of (ctx, state, engine) argument order across all 10 hooks,
    crisp fault isolation (error dedup + save-stack unwinding + signature hints), and closed-loop healing
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from services.agent_runtime.src.aesthetic_critique_engine import AestheticCritiqueEngine
from services.agent_runtime.src.blueprint_planner import BlueprintPlanner
from services.agent_runtime.src.codebase_engineer import UNIVERSAL_MICROKERNEL_CONTRACT
from services.agent_runtime.src.studio_self_healer import (
    ALL_RENDER_HOOKS,
    STUDIO_V10_RENDER_PASS_HOOKS,
    StudioSelfHealer,
)
from tools import headless_telemetry_runner as htr
from tools import validate_webapp

REPO_ROOT = Path(__file__).resolve().parents[1]
INDEX_TEMPLATE_HTML = (REPO_ROOT / "web_client" / "index_template.html").read_text(encoding="utf-8")

CHADO_SUNLIT_GDD = """# CHADO TACTICS // SUNLIT TATAMI DUEL

**Genre:** Turn-Based Hex-Grid Tactical Roguelite
**Engine Type:** CANVAS_2D
**Art Direction:** Sunlit Washi & Ink Woodblock

## 1. Aesthetic Direction & Color Palette
Set inside a warm sunlit tea house bathed in morning light streaming through shoji paper screens.
- **Sunlit Tatami:** #e8dcb8
- **Matcha Jade:** #4a6b4e
- **Lacquer Crimson:** #b91c1c
- **Cedar Ink:** #2d241e
- **Porcelain Cream:** #faf6ed

## 2. Production Roadmap

### Milestone v0.1.0: Sunlit Hex Board & Ceremonial Squads
- **[Gameplay]** Discrete turn state machine (`PLAYER_TURN` -> `AI_THINKING` -> `ROUND_OVER`) on a centered hex grid.
- **[Aesthetics]** Render sunlit tatami hex tiles, porcelain tea units, and subtle drifting steam particles.
- **[UI_UX]** Clean top status ribbon displaying turn count and tea poise.
"""

OUTRUNNER_PLATFORMER_GDD = """# OUTRUNNER // ECHOES OF AETHEL

**Genre:** Cinematic Vector-Polygon Adventure Platformer
**Engine Type:** CANVAS_2D
**Art Direction:** Brutalist Chahi Vector Silhouette

## 1. Aesthetic Direction & Color Palette
An atmospheric nocturnal rooftop escape across brutalist megastructures.
- **Obsidian Sky:** #070b19
- **Cyan Rim:** #38bdf8
- **Crimson Scarf:** #f43f5e
- **Slate Concrete:** #1e293b

## 2. Production Roadmap

### Milestone v0.1.0: Brutalist Rooftop Sprint & Kinematic Runner
- **[Gameplay]** Momentum sprinting, Coyote Time, Jump Buffer, and ledge mantling across rooftop spans.
- **[Aesthetics]** Multi-depth parallax silhouettes, rim-lit brutalist facades, and articulated runner cloak.
- **[UI_UX]** 2.35:1 widescreen cinematic letterbox bars (`y: 0..48` and `y: 552..600`).
"""

OUTRUNNER_AESTHETIC_TARGET = {
    "project_title": "OUTRUNNER // ECHOES OF AETHEL",
    "project_id": "outrunner_echoes_of_aethel",
    "archetype": "platformer",
    "genre": "Cinematic Vector-Polygon Adventure Platformer",
    "visual_paradigm": "BRUTALIST_CHAHI_VECTOR_SILHOUETTE",
    "lighting_mood": "DARK_ATMOSPHERIC",
    "hud_layout": "2.35:1 Widescreen Letterbox Bands",
    "playfield_viewport": {"x_min": 0, "x_max": 800, "y_min": 48, "y_max": 552},
    "approved_palette": {
        "obsidian_sky": "#070b19",
        "cyan_rim": "#38bdf8",
        "crimson_scarf": "#f43f5e",
        "slate_concrete": "#1e293b",
    },
    "visual_direction": "Nocturnal brutalist skyline with stark rim lighting and articulated runner silhouette.",
    "animation_standards": [
        "Render articulated protagonist with Verlet scarf and high-contrast cyan rim light."
    ],
    "ui_ux_laws": [
        "Confine 100% of HUD text inside the 2.35:1 letterbox bands (y: 0..48 and y: 552..600)."
    ],
    "source": "custom_curated",
}


class TestMultipassContractAndStaticHealer(unittest.TestCase):
    def test_universal_contract_explicitly_mandates_ctx_state_engine_order(self) -> None:
        self.assertIn("STRICT RENDER-PASS PARAMETER ORDER", UNIVERSAL_MICROKERNEL_CONTRACT)
        self.assertIn("NEVER swap `(state, ctx)`", UNIVERSAL_MICROKERNEL_CONTRACT)
        self.assertIn("drawForegroundSilhouettePass(ctx, cameraX)", UNIVERSAL_MICROKERNEL_CONTRACT)
        for hook in STUDIO_V10_RENDER_PASS_HOOKS:
            self.assertIn(f"{hook}: function(ctx, state, engine)", UNIVERSAL_MICROKERNEL_CONTRACT)
        # Contract must remain strictly genre-neutral
        for forbidden in ("Coyote Time", "Jump Buffer", "LEDGE_MANTLE", "drawArticulatedRunner", "2.35:1"):
            self.assertNotIn(forbidden, UNIVERSAL_MICROKERNEL_CONTRACT)

    def test_healer_detects_and_repairs_swapped_state_ctx_across_all_ten_hooks_and_syntax_forms(self) -> None:
        # Build a plugin with swapped (state, ctx) / (state, ctx, engine) across all 10 hooks
        # mixing property functions, arrow functions, and ES6 method shorthands
        lines = ['window.StudioEngine.registerModule("Milestone_v0_1_0", {']
        for idx, hook in enumerate(ALL_RENDER_HOOKS):
            if idx % 3 == 0:
                lines.append(f"  {hook}: function(state, ctx) {{ ctx.save(); ctx.restore(); }},")
            elif idx % 3 == 1:
                lines.append(f"  {hook}: (state, ctx, engine) => {{ ctx.save(); ctx.restore(); }},")
            else:
                lines.append(f"  {hook}(st, c, eng) {{ c.save(); c.restore(); }},")
        lines.append("});")
        buggy_js = "\n".join(lines)

        issues = StudioSelfHealer.audit_render_signatures(buggy_js)
        self.assertEqual(len(issues), len(ALL_RENDER_HOOKS))
        self.assertTrue(all(i["kind"] == "swapped" and i["repairable"] for i in issues))

        # Must heal milestone_v0_1_0.js (previously bypassed by early return!)
        healed, repairs = StudioSelfHealer.heal_plugin_code("milestone_v0_1_0.js", buggy_js)
        self.assertEqual(len(repairs), len(ALL_RENDER_HOOKS))
        for hook in ALL_RENDER_HOOKS:
            self.assertIn(f"swapped-render-params:{hook}", repairs)
        self.assertEqual(StudioSelfHealer.audit_render_signatures(healed), [])

        # Verify exact rewritten parameter headers
        self.assertIn("renderSky: function(ctx, state) {", healed)
        self.assertIn("renderParallax: (ctx, state, engine) => {", healed)
        self.assertIn("renderWorldFloor(c, st, eng) {", healed)
        self.assertIn("renderLighting: (ctx, state, engine) => {", healed)
        self.assertIn("renderForeground(c, st, eng) {", healed)

        # Idempotent on second pass
        healed2, repairs2 = StudioSelfHealer.heal_plugin_code("milestone_v0_1_0.js", healed)
        self.assertEqual(repairs2, [])
        self.assertEqual(healed2, healed)

    def test_v0_1_0_heals_swapped_signature_without_stripping_v0_1_0_backdrop(self) -> None:
        v1_js = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  renderWorldFloor: function(ctx, state) {
    ctx.fillStyle = "#e8dcb8";
    ctx.fillRect(0, 0, 800, 600);
    const hexes = state.world.hexes || [];
    ctx.beginPath(); ctx.arc(400, 300, 20, 0, Math.PI * 2); ctx.fill();
  },
  renderForeground: function(state, ctx) {
    ctx.save();
    ctx.fillStyle = "rgba(255,255,255,0.1)";
    ctx.restore();
  }
});
"""
        healed, repairs = StudioSelfHealer.heal_plugin_code("milestone_v0_1_0.js", v1_js)
        self.assertEqual(repairs, ["swapped-render-params:renderForeground"])
        self.assertIn("renderForeground: function(ctx, state) {", healed)
        # v0.1.0 backdrop fillRect MUST be preserved
        self.assertIn("ctx.fillRect(0, 0, 800, 600);", healed)

    def test_heals_live_codespaces_missing_ctx_draw_foreground_silhouette_call(self) -> None:
        live_bug_js = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  renderWorldFloor: function(ctx, state) {
    const hexes = state.world.hexes || [];
    ctx.fillRect(0, 0, 800, 600);
  },
  renderForeground: function(ctx, state, engine) {
    if (engine.Assets && engine.Assets.drawForegroundSilhouettePass) {
      engine.Assets.drawForegroundSilhouettePass(1.35);
    }
  }
});
"""
        healed, repairs = StudioSelfHealer.heal_plugin_code("milestone_v0_1_0.js", live_bug_js)
        self.assertIn("injected-ctx-arg:drawForegroundSilhouettePass", repairs)
        self.assertIn("engine.Assets.drawForegroundSilhouettePass(ctx, 1.35);", healed)

        # Idempotent on second pass
        healed2, repairs2 = StudioSelfHealer.heal_plugin_code("milestone_v0_1_0.js", healed)
        self.assertEqual(repairs2, [])
        self.assertEqual(healed2, healed)

    def test_comments_and_strings_do_not_trigger_false_positive_signature_audits(self) -> None:
        safe_js = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  // Never write renderForeground: function(state, ctx) { ... }
  /* renderHUD: (state) => { ctx.fillText("nope", 0, 0); } */
  init: function(state) {
    state.note = "renderEntities: function(state, ctx) { engine.Assets.drawForegroundSilhouettePass(1.35); }";
  },
  renderEntities: function(ctx, state) {
    const hexes = state.world.hexes || [];
    ctx.beginPath(); ctx.arc(400, 300, 12, 0, Math.PI * 2); ctx.fill();
  }
});
"""
        self.assertEqual(StudioSelfHealer.audit_render_signatures(safe_js), [])
        healed, repairs = StudioSelfHealer.heal_plugin_code("milestone_v0_1_0.js", safe_js)
        self.assertEqual(repairs, [])
        self.assertEqual(healed, safe_js)

    def test_static_qa_flags_invalid_render_signatures_and_strict_mode_rejects_swapped(self) -> None:
        invalid_cases = [
            ("single_state", "renderForeground: function(state) { const h = state.world.hexes; ctx.fillRect(0,0,10,10); }"),
            ("single_arrow_state", "renderForeground: state => { const h = state.world.hexes; }"),
            ("dt_first", "renderEntities: function(dt, state) { const h = state.world.hexes; }"),
            ("dt_ctx_state", "renderEntities: function(dt, ctx, state) { ctx.fillRect(0,0,10,10); }"),
            ("engine_first", "renderHUD: function(engine, ctx, state) { ctx.fillText('hi', 10, 20); }"),
            ("ctx_engine_state", "renderHUD: function(ctx, engine, state) { ctx.fillText('hi', 10, 20); }"),
            ("too_many_args", "renderSky: function(ctx, state, engine, extra) { ctx.fillRect(0,0,800,600); }"),
            ("destructured_state", "renderEntities: function({ world }) { return world; }"),
        ]

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / "web_client" / "js").mkdir(parents=True)
            (ws / "web_client" / "index.html").write_text(INDEX_TEMPLATE_HTML, encoding="utf-8")
            (ws / "projects" / "inbox").mkdir(parents=True)
            (ws / "projects" / "inbox" / "GDD.md").write_text(CHADO_SUNLIT_GDD, encoding="utf-8")

            v1 = ws / "web_client" / "js" / "milestone_v0_1_0.js"
            for label, bad_hook in invalid_cases:
                code = (
                    'window.StudioEngine.registerModule("Milestone_v0_1_0", {\n'
                    '  renderWorldFloor: function(ctx, state) { const hexes = state.world.hexes || []; ctx.fillRect(0,0,800,600); },\n'
                    f"  {bad_hook}\n"
                    "});\n"
                )
                v1.write_text(code, encoding="utf-8")
                ok, msg = StudioSelfHealer.verify_core_gameplay_invariants([v1], archetype="tactical_grid")
                self.assertFalse(ok, f"Expected static QA failure for invalid signature '{label}', got: {msg}")
                self.assertIn("Invalid render hook signature", msg, label)

                ok_audit, msg_audit = validate_webapp.run_headless_microkernel_audit(
                    workspace_root=ws,
                    archetype="tactical_grid",
                )
                self.assertFalse(ok_audit, f"Expected validate_webapp failure for '{label}', got: {msg_audit}")

            # Strict mode (auto_heal=False) flags swapped (state, ctx) without mutating disk;
            # auto_heal=True deterministically repairs it and passes!
            swapped_code = (
                'window.StudioEngine.registerModule("Milestone_v0_1_0", {\n'
                '  renderWorldFloor: function(ctx, state) { const hexes = state.world.hexes || []; ctx.fillRect(0,0,800,600); },\n'
                '  renderForeground: function(state, ctx) { ctx.save(); ctx.restore(); }\n'
                "});\n"
            )
            v1.write_text(swapped_code, encoding="utf-8")
            ok_strict, msg_strict = StudioSelfHealer.verify_core_gameplay_invariants(
                [v1], archetype="tactical_grid", auto_heal=False
            )
            self.assertFalse(ok_strict)
            self.assertIn("swaps (state, ctx)", msg_strict)
            self.assertIn("renderForeground: function(state, ctx)", v1.read_text(encoding="utf-8"))

            ok_healed, msg_healed = StudioSelfHealer.verify_core_gameplay_invariants(
                [v1], archetype="tactical_grid", auto_heal=True
            )
            self.assertTrue(ok_healed, msg_healed)
            self.assertIn("swapped-render-params:renderForeground", msg_healed)
            self.assertIn("renderForeground: function(ctx, state)", v1.read_text(encoding="utf-8"))


class TestBlueprintPlannerAestheticTargetAndCritiqueGating(unittest.TestCase):
    def test_bootstrap_derives_aesthetic_target_and_replaces_stale_previous_game_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / "projects" / "inbox").mkdir(parents=True)
            (ws / "web_client" / "js").mkdir(parents=True)
            (ws / "web_client" / "index_template.html").write_text(INDEX_TEMPLATE_HTML, encoding="utf-8")
            (ws / "web_client" / "index.html").write_text(INDEX_TEMPLATE_HTML, encoding="utf-8")

            # Seed stale OUTRUNNER dark sci-fi state & aesthetic_target.json
            (ws / "projects" / "active_project.json").write_text(
                json.dumps({
                    "title": "OUTRUNNER // ECHOES OF AETHEL",
                    "project_id": "outrunner_echoes_of_aethel",
                    "archetype": "platformer",
                    "gdd_hash": "oldhash12345",
                }),
                encoding="utf-8",
            )
            outrunner_target = json.dumps(OUTRUNNER_AESTHETIC_TARGET, indent=2)
            (ws / "projects" / "aesthetic_target.json").write_text(outrunner_target, encoding="utf-8")

            # Drop brand-new CHADO TACTICS GDD into inbox and bootstrap
            (ws / "projects" / "inbox" / "GDD.md").write_text(CHADO_SUNLIT_GDD, encoding="utf-8")
            planner = BlueprintPlanner(workspace_root=ws)
            res = planner.check_inbox_and_bootstrap()
            self.assertTrue(res["bootstrapped"])
            self.assertEqual(res["meta"]["archetype"], "tactical_grid")

            # Outgoing OUTRUNNER aesthetic_target.json was archived
            archived_targets = list((ws / "projects" / "archive").glob("outrunner_echoes_of_aethel_*/aesthetic_target.json"))
            self.assertEqual(len(archived_targets), 1)
            self.assertIn("OUTRUNNER", archived_targets[0].read_text(encoding="utf-8"))

            # New projects/aesthetic_target.json derived dynamically from CHADO TACTICS GDD
            new_target = json.loads((ws / "projects" / "aesthetic_target.json").read_text(encoding="utf-8"))
            self.assertEqual(new_target["project_title"], "CHADO TACTICS // SUNLIT TATAMI DUEL")
            self.assertEqual(new_target["archetype"], "tactical_grid")
            self.assertEqual(new_target["lighting_mood"], "LIGHT_DAYLIT")
            self.assertEqual(new_target["source"], "gdd_derived")
            self.assertEqual(new_target["hud_layout"], "Single Top Status Ribbon")
            self.assertEqual(new_target["playfield_viewport"]["y_min"], 40)
            self.assertIn("#e8dcb8", new_target["approved_palette"].values())
            self.assertIn("#4a6b4e", new_target["approved_palette"].values())
            self.assertIn("#b91c1c", new_target["approved_palette"].values())
            self.assertNotIn("#070b19", new_target["approved_palette"].values())

            # AestheticCritiqueEngine surfaces CHADO palette & omits platformer-only helpers
            critique = AestheticCritiqueEngine(workspace_root=ws)
            directive = critique.format_prompt_directive()
            self.assertIn("LIGHT_DAYLIT", directive)
            self.assertIn("#e8dcb8", directive)
            self.assertIn("#4a6b4e", directive)
            for platformer_only in (
                "drawArticulatedRunner",
                "drawBrutalistStructure",
                "drawTrussViaduct",
                "drawBiomechanicalStrider",
                "drawForegroundSilhouettePass",
            ):
                self.assertNotIn(platformer_only, directive, f"Platformer helper '{platformer_only}' leaked into tactical_grid directive")

    def test_existing_matching_outrunner_aesthetic_target_is_preserved_and_platformer_critique_passes_ctx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / "projects" / "inbox").mkdir(parents=True)
            (ws / "web_client" / "js").mkdir(parents=True)
            outrunner_gdd = OUTRUNNER_PLATFORMER_GDD
            (ws / "projects" / "inbox" / "GDD.md").write_text(outrunner_gdd, encoding="utf-8")

            planner = BlueprintPlanner(workspace_root=ws)
            meta = planner.extract_metadata(outrunner_gdd)
            (ws / "projects" / "active_project.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

            target_payload = dict(OUTRUNNER_AESTHETIC_TARGET, gdd_hash=meta["gdd_hash"])
            orig_target = json.dumps(target_payload, indent=2)
            (ws / "projects" / "aesthetic_target.json").write_text(orig_target, encoding="utf-8")

            # Up-to-date check must NOT overwrite matching custom OUTRUNNER target
            res = planner.check_inbox_and_bootstrap()
            self.assertFalse(res["bootstrapped"])
            self.assertEqual((ws / "projects" / "aesthetic_target.json").read_text(encoding="utf-8"), orig_target)

            # Platformer directive includes explicit (ctx, state.world.cameraX) signature
            critique = AestheticCritiqueEngine(workspace_root=ws)
            directive = critique.format_prompt_directive()
            self.assertIn("drawForegroundSilhouettePass(ctx, state.world.cameraX)", directive)
            self.assertIn("#070b19", directive)


class TestHeadlessChromiumMultipassDispatchAndFaultIsolation(unittest.TestCase):
    def _require_playwright(self):
        pw_ok, _ = htr.is_playwright_available()
        if not pw_ok:
            self.skipTest("Playwright not installed")
        from playwright.sync_api import sync_playwright

        return sync_playwright

    def test_headless_chromium_verifies_exact_ctx_state_engine_order_for_all_ten_hooks(self) -> None:
        sync_playwright = self._require_playwright()

        probe_script = """
        <script>
        window.__ARG_AUDIT__ = {};
        function recordArgs(label, a0, a1, a2) {
          if (window.__ARG_AUDIT__[label]) return;
          window.__ARG_AUDIT__[label] = {
            arg0IsCtx: a0 === window.StudioEngine.ctx,
            arg0HasSave: Boolean(a0 && typeof a0.save === 'function' && typeof a0.fillRect === 'function'),
            arg1IsState: a1 === window.StudioEngine.state,
            arg2IsEngine: a2 === window.StudioEngine
          };
        }
        window.StudioEngine.registerModule("Milestone_v0_1_0", {
          renderSky: function(ctx, state, engine) { recordArgs("renderSky", ctx, state, engine); },
          renderParallax: function(ctx, state, engine) { recordArgs("renderParallax", ctx, state, engine); },
          renderWorldFloor: function(ctx, state, engine) { recordArgs("renderWorldFloor", ctx, state, engine); },
          render: function(ctx, state, engine) { recordArgs("render", ctx, state, engine); },
          renderEntities: function(ctx, state, engine) { recordArgs("renderEntities", ctx, state, engine); },
          renderLighting: function(ctx, state, engine) { recordArgs("renderLighting", ctx, state, engine); },
          renderForeground: function(ctx, state, engine) { recordArgs("renderForeground", ctx, state, engine); },
          renderPostWorldPass: function(ctx, state, engine) { recordArgs("renderPostWorldPass", ctx, state, engine); },
          renderHUD: function(ctx, state, engine) { recordArgs("renderHUD", ctx, state, engine); },
          renderModal: function(ctx, state, engine) { recordArgs("renderModal", ctx, state, engine); }
        });
        </script>
        """

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception as exc:
                self.skipTest(f"Headless Chromium unavailable: {exc}")
            try:
                for rel in ("web_client/index_template.html", "web_client/index.html"):
                    html = (REPO_ROOT / rel).read_text(encoding="utf-8")
                    # Strip external milestone <script src="js/..."> tags when testing index.html via set_content
                    cleaned_lines = [
                        line for line in html.splitlines() if '<script src="js/' not in line
                    ]
                    injected = "\n".join(cleaned_lines).replace("</body>", probe_script + "\n</body>", 1)
                    page = browser.new_page(viewport={"width": 900, "height": 700})
                    page.set_content(injected, wait_until="domcontentloaded")
                    page.wait_for_function(
                        "() => window.__STUDIO_TELEMETRY__ && window.__STUDIO_TELEMETRY__.frames >= 2",
                        timeout=10000,
                    )
                    res = page.evaluate(
                        "() => ({ errors: window.__STUDIO_ERRORS__, audit: window.__ARG_AUDIT__ })"
                    )
                    page.close()

                    self.assertEqual(res["errors"], [], f"Errors in {rel}: {res['errors']}")
                    for hook in ALL_RENDER_HOOKS:
                        self.assertIn(hook, res["audit"], f"{hook} did not run in {rel}")
                        entry = res["audit"][hook]
                        self.assertTrue(entry["arg0IsCtx"], f"{rel}:{hook} arg0 was not StudioEngine.ctx")
                        self.assertTrue(entry["arg0HasSave"], f"{rel}:{hook} arg0 lacked ctx.save/fillRect")
                        self.assertTrue(entry["arg1IsState"], f"{rel}:{hook} arg1 was not StudioEngine.state")
                        self.assertTrue(entry["arg2IsEngine"], f"{rel}:{hook} arg2 was not StudioEngine")
            finally:
                browser.close()

    def test_headless_chromium_fault_isolation_save_unwind_and_closed_loop_healing(self) -> None:
        sync_playwright = self._require_playwright()

        buggy_plugin_js = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  renderWorldFloor: function(ctx, state) {
    ctx.fillStyle = "#e8dcb8";
    ctx.fillRect(0, 0, 800, 600);
  },
  renderLighting: function(ctx, state) {
    ctx.save();
    ctx.translate(999, 999);
    throw new Error("synthetic_mid_save_crash");
  },
  renderForeground: function(state, ctx) {
    ctx.save();
    ctx.restore();
  },
  renderHUD: function(ctx, state) {
    const m = ctx.getTransform();
    window.__HUD_TRANSFORM__ = { a: m.a, d: m.d, e: m.e, f: m.f };
    window.__HUD_RAN__ = (window.__HUD_RAN__ || 0) + 1;
  }
});
"""
        live_asset_bug_js = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  renderWorldFloor: function(ctx, state) {
    ctx.fillStyle = "#e8dcb8";
    ctx.fillRect(0, 0, 800, 600);
  },
  renderForeground: function(ctx, state, engine) {
    if (engine.Assets && engine.Assets.drawForegroundSilhouettePass) {
      engine.Assets.drawForegroundSilhouettePass(1.35);
    }
  }
});
"""

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception as exc:
                self.skipTest(f"Headless Chromium unavailable: {exc}")
            try:
                # 1. Raw buggy plugin: crisp fault isolation, dedup, save-stack unwind, signature hint
                page = browser.new_page(viewport={"width": 900, "height": 700})
                page.set_content(
                    INDEX_TEMPLATE_HTML.replace("</body>", f"<script>{buggy_plugin_js}</script>\n</body>", 1),
                    wait_until="domcontentloaded",
                )
                page.wait_for_function(
                    "() => window.__STUDIO_TELEMETRY__ && window.__STUDIO_TELEMETRY__.frames >= 5",
                    timeout=10000,
                )
                res_fault = page.evaluate(
                    """() => ({
                      errors: window.__STUDIO_ERRORS__,
                      warnings: window.__COMPAT_REPORT__.warnings,
                      hudRan: window.__HUD_RAN__ || 0,
                      hudTransform: window.__HUD_TRANSFORM__
                    })"""
                )
                page.close()

                # Exactly 2 deduplicated faults (renderLighting + renderForeground), never 10 flooded duplicates
                self.assertEqual(len(res_fault["errors"]), 2, res_fault["errors"])
                by_src = {e["source"]: e for e in res_fault["errors"]}
                self.assertIn("Milestone_v0_1_0.renderLighting", by_src)
                self.assertIn("Milestone_v0_1_0.renderForeground", by_src)
                self.assertGreaterEqual(by_src["Milestone_v0_1_0.renderForeground"].get("count", 0), 4)
                self.assertIn("swapped signature (state, ctx)", by_src["Milestone_v0_1_0.renderForeground"]["msg"])
                self.assertTrue(
                    any("[SIGNATURE]" in w and "renderForeground" in w for w in res_fault["warnings"]),
                    res_fault["warnings"],
                )
                # renderHUD still ran every frame on a clean identity transform (no leaked translate(999, 999))
                self.assertGreaterEqual(res_fault["hudRan"], 4)
                self.assertEqual(res_fault["hudTransform"], {"a": 1, "d": 1, "e": 0, "f": 0})

                # 2. Live Codespaces trigger `drawForegroundSilhouettePass(1.35)` guarded cleanly in microkernel
                page2 = browser.new_page(viewport={"width": 900, "height": 700})
                page2.set_content(
                    INDEX_TEMPLATE_HTML.replace("</body>", f"<script>{live_asset_bug_js}</script>\n</body>", 1),
                    wait_until="domcontentloaded",
                )
                page2.wait_for_function(
                    "() => window.__STUDIO_TELEMETRY__ && window.__STUDIO_TELEMETRY__.frames >= 3",
                    timeout=10000,
                )
                res_asset = page2.evaluate(
                    "() => ({ errors: window.__STUDIO_ERRORS__, warnings: window.__COMPAT_REPORT__.warnings })"
                )
                page2.close()
                self.assertEqual(res_asset["errors"], [], res_asset["errors"])
                self.assertTrue(
                    any("[ASSETS]" in w and "drawForegroundSilhouettePass" in w for w in res_asset["warnings"]),
                    res_asset["warnings"],
                )

                # 3. Closed-loop StudioSelfHealer repair -> ZERO errors & ZERO warnings in Chromium!
                combined_buggy = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  renderWorldFloor: function(ctx, state) {
    ctx.fillStyle = "#e8dcb8";
    ctx.fillRect(0, 0, 800, 600);
  },
  renderForeground: function(state, ctx, engine) {
    ctx.save();
    if (engine.Assets && engine.Assets.drawForegroundSilhouettePass) {
      engine.Assets.drawForegroundSilhouettePass(1.35);
    }
    ctx.restore();
  }
});
"""
                healed_js, repairs = StudioSelfHealer.heal_plugin_code("milestone_v0_1_0.js", combined_buggy)
                self.assertIn("swapped-render-params:renderForeground", repairs)
                self.assertIn("injected-ctx-arg:drawForegroundSilhouettePass", repairs)

                page3 = browser.new_page(viewport={"width": 900, "height": 700})
                page3.set_content(
                    INDEX_TEMPLATE_HTML.replace("</body>", f"<script>{healed_js}</script>\n</body>", 1),
                    wait_until="domcontentloaded",
                )
                page3.wait_for_function(
                    "() => window.__STUDIO_TELEMETRY__ && window.__STUDIO_TELEMETRY__.frames >= 3",
                    timeout=10000,
                )
                res_healed = page3.evaluate(
                    "() => ({ errors: window.__STUDIO_ERRORS__, warnings: window.__COMPAT_REPORT__.warnings })"
                )
                page3.close()
                self.assertEqual(res_healed["errors"], [], res_healed["errors"])
                self.assertEqual(res_healed["warnings"], [], res_healed["warnings"])
            finally:
                browser.close()

    def test_headless_chromium_smart_ctx_guards_negative_and_non_finite_radii(self) -> None:
        sync_playwright = self._require_playwright()

        probe_script = """
        <script>
        window.__RADIUS_GUARD_PROBES__ = {
          completedFrames: 0,
          radialGradientValid: false,
          nonFiniteGradientValid: false
        };
        window.StudioEngine.registerModule("Milestone_v0_5_0", {
          renderWorldFloor: function(ctx, state) {
            // Clear backdrop on base canvas
            ctx.fillStyle = "#090d16";
            ctx.fillRect(0, 0, 800, 600);

            // Negative & non-finite arc calls (must no-op, never throw IndexSizeError)
            ctx.beginPath();
            ctx.arc(100, 100, -0.35, 0, Math.PI * 2);
            ctx.arc(100, 100, 0, 0, Math.PI * 2);
            ctx.arc(100, 100, NaN, 0, Math.PI * 2);
            ctx.arc(100, 100, Infinity, 0, Math.PI * 2);
            ctx.arc(100, 100, -Infinity, 0, Math.PI * 2, true);
            ctx.fill();

            // Negative & non-finite ellipse calls (must no-op, never throw IndexSizeError)
            ctx.beginPath();
            ctx.ellipse(100, 100, -5, 10, 0, 0, Math.PI * 2);
            ctx.ellipse(100, 100, 10, -5, 0, 0, Math.PI * 2);
            ctx.ellipse(100, 100, 0, 10, 0, 0, Math.PI * 2);
            ctx.ellipse(100, 100, NaN, 10, 0, 0, Math.PI * 2);
            ctx.ellipse(100, 100, 10, Infinity, 0, 0, Math.PI * 2, true);
            ctx.fill();

            // Negative & non-finite radial gradient calls (must clamp safely & return valid CanvasGradient)
            const g1 = ctx.createRadialGradient(10, 10, -2, 10, 10, 20);
            g1.addColorStop(0, "#ffffff");
            g1.addColorStop(1, "#000000");
            ctx.fillStyle = g1;
            ctx.fillRect(0, 0, 40, 40);

            const g2 = ctx.createRadialGradient(NaN, Infinity, -4, -Infinity, 10, NaN);
            g2.addColorStop(0, "#38bdf8");
            g2.addColorStop(1, "#0f172a");
            ctx.fillStyle = g2;
            ctx.fillRect(44, 0, 20, 20);

            // Positive valid geometry must still draw normally
            ctx.fillStyle = "#22c55e";
            ctx.beginPath();
            ctx.arc(200, 200, 15, 0, Math.PI * 2);
            ctx.fill();
            ctx.beginPath();
            ctx.ellipse(260, 200, 14, 8, 0, 0, Math.PI * 2);
            ctx.fill();

            window.__RADIUS_GUARD_PROBES__.radialGradientValid = Boolean(g1 && typeof g1.addColorStop === "function");
            window.__RADIUS_GUARD_PROBES__.nonFiniteGradientValid = Boolean(g2 && typeof g2.addColorStop === "function");
            window.__RADIUS_GUARD_PROBES__.completedFrames++;
          }
        });
        </script>
        """

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception as exc:
                self.skipTest(f"Headless Chromium unavailable: {exc}")
            try:
                for rel in ("web_client/index_template.html", "web_client/index.html"):
                    html = (REPO_ROOT / rel).read_text(encoding="utf-8")
                    cleaned_lines = [
                        line for line in html.splitlines() if '<script src="js/' not in line
                    ]
                    injected = "\n".join(cleaned_lines).replace("</body>", probe_script + "\n</body>", 1)
                    page = browser.new_page(viewport={"width": 900, "height": 700})
                    page.set_content(injected, wait_until="domcontentloaded")
                    page.wait_for_function(
                        "() => window.__STUDIO_TELEMETRY__ && window.__STUDIO_TELEMETRY__.frames >= 3",
                        timeout=10000,
                    )
                    res = page.evaluate(
                        """() => {
                          const canvas = document.getElementById('gameCanvas');
                          const rawCtx = canvas.getContext('2d');
                          const arcPx = Array.from(rawCtx.getImageData(200, 200, 1, 1).data);
                          const ellipsePx = Array.from(rawCtx.getImageData(260, 200, 1, 1).data);
                          return {
                            errors: window.__STUDIO_ERRORS__,
                            probes: window.__RADIUS_GUARD_PROBES__,
                            arcPx: arcPx,
                            ellipsePx: ellipsePx
                          };
                        }"""
                    )
                    page.close()

                    self.assertEqual(res["errors"], [], f"Unexpected errors in {rel}: {res['errors']}")
                    self.assertGreaterEqual(res["probes"]["completedFrames"], 2, rel)
                    self.assertTrue(res["probes"]["radialGradientValid"], rel)
                    self.assertTrue(res["probes"]["nonFiniteGradientValid"], rel)
                    # Verify positive arc/ellipse rendered solid #22c55e (rgb(34, 197, 94))
                    self.assertGreater(res["arcPx"][1], 180, f"Positive arc did not render in {rel}: {res['arcPx']}")
                    self.assertGreater(
                        res["ellipsePx"][1], 180, f"Positive ellipse did not render in {rel}: {res['ellipsePx']}"
                    )
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
