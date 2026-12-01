"""
tests/test_visual_multimodal_critique.py
Pure-Python unit and live headless verification tests for Studio v11.0:
  - Low-res headless PNG capture & IHDR dimension verification (<=512px, mid-run frame, zero Pillow/Node)
  - Multimodal LLMGateway inline_data payload construction, image+MIME SHA-256 disk caching,
    and $1.00 USD Budget Watchdog accounting (mocked HTTP, $0.00 CI spend)
  - Milestone trigger gating (v0.3.0, v0.5.0, v0.7.0... vs skipped milestones, force=True)
  - Graceful $0.00 static fallback when Playwright, screenshot, or GEMINI_API_KEY is absent
  - Active project_id tagging & cross-project isolation in build/staging/visual_critique_latest.json
  - Automatic prompt directive merging into autonomous_authoring.py and codebase_engineer.py
  - Autonomous runner Phase 5.5 wiring and `manage.py critique --visual` CLI command
"""

from __future__ import annotations

import base64
import io
import json
import os
import struct
import tempfile
import unittest
import zlib
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from services.agent_runtime.src.aesthetic_critique_engine import (
    AestheticCritiqueEngine,
    VISUAL_CRITIQUE_DIMENSIONS,
)
from services.agent_runtime.src.autonomous_authoring import AutonomousAuthoringAgent
from services.agent_runtime.src.codebase_engineer import CodebaseEngineerAgent
from services.agent_runtime.src.llm_gateway import LLMGateway
from tools import autonomous_runner
from tools import headless_telemetry_runner as htr
from tools import manage

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_minimal_png(width: int = 16, height: int = 12, rgb: tuple[int, int, int] = (24, 180, 240)) -> bytes:
    """Builds a valid RGB PNG byte stream in pure Python stdlib (no Pillow required)."""

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_scanlines = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    idat = zlib.compress(raw_scanlines)
    return (
        htr.PNG_SIGNATURE
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", idat)
        + _chunk(b"IEND", b"")
    )


def _mock_gemini_http_response(text_payload: str, in_tok: int = 420, out_tok: int = 180) -> mock.MagicMock:
    body = json.dumps(
        {
            "usageMetadata": {
                "promptTokenCount": in_tok,
                "candidatesTokenCount": out_tok,
                "thoughtsTokenCount": 0,
            },
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": text_payload}]},
                }
            ],
        }
    ).encode("utf-8")
    cm = mock.MagicMock()
    cm.__enter__.return_value.read.return_value = body
    cm.__exit__.return_value = False
    return cm


class TestHeadlessScreenshotCapture(unittest.TestCase):
    def test_read_png_dimensions_parses_valid_and_rejects_invalid_bytes(self) -> None:
        png = _make_minimal_png(320, 240)
        self.assertEqual(htr.read_png_dimensions(png), (320, 240))
        with self.assertRaises(ValueError):
            htr.read_png_dimensions(b"not-a-png")

    def test_cli_arg_parser_supports_capture_screenshot_flags(self) -> None:
        parser = htr._build_arg_parser()
        args = parser.parse_args(
            [
                "--frames",
                "180",
                "--capture-screenshot",
                "build/staging/frame.png",
                "--screenshot-max-width",
                "480",
                "--screenshot-frame",
                "140",
            ]
        )
        self.assertEqual(args.frames, 180)
        self.assertEqual(args.capture_screenshot, "build/staging/frame.png")
        self.assertEqual(args.screenshot_max_width, 480)
        self.assertEqual(args.screenshot_frame, 140)

    def test_live_headless_png_capture_and_low_res_dimensions(self) -> None:
        pw_ok, _ = htr.is_playwright_available()
        if not pw_ok:
            self.skipTest("Playwright not installed")

        with tempfile.TemporaryDirectory() as tmp:
            out_png = Path(tmp) / "captured_gameplay.png"
            report = htr.run_headless_telemetry_gauntlet(
                url="http://127.0.0.1:3000/index.html",
                target_frames=180,
                workspace_root=REPO_ROOT,
                capture_screenshot_path=out_png,
                screenshot_max_width=512,
            )
            if not report.get("available", False):
                self.skipTest(report.get("skip_reason") or "Headless Chromium unavailable")

            self.assertTrue(report.get("passed"), report.get("failures"))
            shot = report.get("screenshot") or {}
            self.assertTrue(shot.get("captured"), f"Expected captured screenshot metadata, got {shot}")
            self.assertTrue(out_png.exists(), "Expected PNG file to be written to disk")

            png_bytes = out_png.read_bytes()
            self.assertTrue(png_bytes.startswith(htr.PNG_SIGNATURE))
            width, height = htr.read_png_dimensions(png_bytes)
            self.assertGreater(width, 0)
            self.assertLessEqual(width, 512)
            self.assertGreater(height, 0)
            self.assertLessEqual(height, 512)
            self.assertEqual(shot["width"], width)
            self.assertEqual(shot["height"], height)
            # Mid-run active gameplay frame (around 120-180, never boot frame 0/1)
            self.assertGreaterEqual(shot["frame"], 120)
            self.assertLessEqual(shot["frame"], 195)


class TestMultimodalLLMGateway(unittest.TestCase):
    def test_multimodal_payload_construction_budget_accounting_and_image_cache_key(self) -> None:
        png_a = _make_minimal_png(64, 48, (10, 20, 30))
        png_b = _make_minimal_png(64, 48, (200, 50, 80))
        response_json = json.dumps({"overall_score": 82, "summary": "Sharp silhouettes."})

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-dummy-key"}, clear=False):
                gw = LLMGateway(workspace_root=ws)
                gw.min_interval_seconds = 0.0

                # Distinct cache keys for different images or different MIME types with the same prompt
                key_text = gw._get_cache_key("sys", "usr")
                key_img_a = gw._get_cache_key("sys", "usr", image_bytes=png_a, image_mime_type="image/png")
                key_img_b = gw._get_cache_key("sys", "usr", image_bytes=png_b, image_mime_type="image/png")
                key_img_a_jpeg = gw._get_cache_key("sys", "usr", image_bytes=png_a, image_mime_type="image/jpeg")
                self.assertEqual(len({key_text, key_img_a, key_img_b, key_img_a_jpeg}), 4)

                captured_payloads = []

                def _fake_urlopen(req, timeout=60):
                    captured_payloads.append(json.loads(req.data.decode("utf-8")))
                    return _mock_gemini_http_response(response_json, in_tok=500, out_tok=120)

                with mock.patch("urllib.request.urlopen", side_effect=_fake_urlopen) as mock_open:
                    out1 = gw.complete_multimodal(
                        system_prompt="Joint visual reviewer",
                        user_prompt="Return a valid JSON object.",
                        image_bytes=png_a,
                        image_mime_type="image/png",
                    )
                    self.assertEqual(out1, response_json)
                    self.assertEqual(mock_open.call_count, 1)

                    # Verify Gemini inline_data + text parts and thinkingBudget: 0
                    payload = captured_payloads[0]
                    parts = payload["contents"][0]["parts"]
                    self.assertEqual(len(parts), 2)
                    self.assertIn("inline_data", parts[0])
                    self.assertEqual(parts[0]["inline_data"]["mime_type"], "image/png")
                    self.assertEqual(base64.b64decode(parts[0]["inline_data"]["data"]), png_a)
                    self.assertEqual(parts[1]["text"], "Return a valid JSON object.")
                    self.assertEqual(payload["generationConfig"]["thinkingConfig"]["thinkingBudget"], 0)
                    self.assertEqual(payload["generationConfig"]["responseMimeType"], "application/json")

                    # Verify Budget Watchdog spend ledger updated
                    ledger = gw._load_ledger()
                    self.assertEqual(ledger["total_calls"], 1)
                    self.assertEqual(ledger["total_input_tokens"], 500)
                    self.assertEqual(ledger["total_output_tokens"], 120)
                    expected_cost = (500 / 1_000_000 * 0.30) + (120 / 1_000_000 * 2.50)
                    self.assertAlmostEqual(ledger["total_spend_usd"], expected_cost, places=6)

                    # Repeat identical prompt + identical PNG -> disk cache HIT ($0.00)
                    out2 = gw.complete_multimodal(
                        system_prompt="Joint visual reviewer",
                        user_prompt="Return a valid JSON object.",
                        image_bytes=png_a,
                        image_mime_type="image/png",
                    )
                    self.assertEqual(out2, response_json)
                    self.assertEqual(mock_open.call_count, 1)
                    self.assertEqual(gw._load_ledger()["cache_hits"], 1)

                    # Identical prompt + DIFFERENT PNG bytes -> cache MISS (must not collide!)
                    out3 = gw.complete_multimodal(
                        system_prompt="Joint visual reviewer",
                        user_prompt="Return a valid JSON object.",
                        image_bytes=png_b,
                        image_mime_type="image/png",
                    )
                    self.assertEqual(out3, response_json)
                    self.assertEqual(mock_open.call_count, 2)
                    self.assertEqual(gw._load_ledger()["total_calls"], 2)

    def test_budget_circuit_breaker_blocks_multimodal_at_one_dollar_cap(self) -> None:
        png = _make_minimal_png(32, 24)
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            ledger_file = ws / "build" / "staging" / "spend_ledger.json"
            ledger_file.parent.mkdir(parents=True, exist_ok=True)
            ledger_file.write_text(
                json.dumps({"total_spend_usd": 1.00, "total_calls": 10, "cache_hits": 0}),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-dummy-key"}, clear=False):
                gw = LLMGateway(workspace_root=ws)
                gw.min_interval_seconds = 0.0
                with mock.patch("urllib.request.urlopen") as mock_open:
                    res = gw.complete_multimodal("sys", "Return valid JSON", image_bytes=png)
                    self.assertEqual(res, "")
                    mock_open.assert_not_called()


class TestVisualMultimodalCritiqueEngine(unittest.TestCase):
    def _setup_workspace(self, tmp_dir: str, project_id: str = "outrunner_echoes_of_aethel") -> Path:
        ws = Path(tmp_dir)
        (ws / "projects" / "inbox").mkdir(parents=True)
        (ws / "web_client" / "js").mkdir(parents=True)
        (ws / "projects" / "active_project.json").write_text(
            json.dumps({"title": "Test Game", "project_id": project_id, "archetype": "platformer"}),
            encoding="utf-8",
        )
        (ws / "projects" / "aesthetic_target.json").write_text(
            (REPO_ROOT / "projects" / "aesthetic_target.json").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        (ws / "web_client" / "index.html").write_text(
            (REPO_ROOT / "web_client" / "index_template.html").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        (ws / "web_client" / "js" / "milestone_v0_1_0.js").write_text(
            'window.StudioEngine.registerModule("Milestone_v0_1_0", { renderEntities: function(ctx, s, e) { e.Assets.drawArticulatedRunner(ctx, 100, 300); } });\n',
            encoding="utf-8",
        )
        return ws

    def test_milestone_trigger_gating_and_force_override(self) -> None:
        for qualifying in ("v0.3.0", "v0.5.0", "v0.7.0", "v0.9.0", "v0.11.0"):
            ok, _ = AestheticCritiqueEngine.should_trigger_visual_critique(qualifying)
            self.assertTrue(ok, f"Expected {qualifying} to trigger visual critique")

        for skipped in ("v0.1.0", "v0.2.0", "v0.4.0", "v0.6.0", "v0.8.0"):
            ok, _ = AestheticCritiqueEngine.should_trigger_visual_critique(skipped)
            self.assertFalse(ok, f"Expected {skipped} to skip visual critique")
            ok_forced, _ = AestheticCritiqueEngine.should_trigger_visual_critique(skipped, force=True)
            self.assertTrue(ok_forced, f"Expected force=True to override {skipped}")

    def test_graceful_zero_dollar_fallback_missing_screenshot_api_key_or_playwright(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = self._setup_workspace(tmp)
            engine = AestheticCritiqueEngine(workspace_root=ws)

            # 1. Gated-out milestone returns skipped ($0.00)
            skipped = engine.run_visual_multimodal_critique(milestone_version="v0.4.0")
            self.assertEqual(skipped["mode"], "skipped")
            self.assertFalse(skipped["triggered"])
            self.assertEqual(skipped["llm_spend_usd"], 0.0)

            # 2. Missing screenshot -> graceful static_fallback ($0.00)
            missing = engine.run_visual_multimodal_critique(
                screenshot_path=ws / "nonexistent.png",
                milestone_version="v0.3.0",
            )
            self.assertEqual(missing["mode"], "static_fallback")
            self.assertEqual(missing["llm_spend_usd"], 0.0)
            self.assertFalse(engine.visual_critique_latest_path.exists())

            # 3. Valid PNG but unset GEMINI_API_KEY -> graceful static_fallback ($0.00)
            png_path = ws / "build" / "staging" / "frame.png"
            png_path.parent.mkdir(parents=True, exist_ok=True)
            png_path.write_bytes(_make_minimal_png(128, 96))
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
                no_key = engine.run_visual_multimodal_critique(
                    screenshot_path=png_path,
                    milestone_version="v0.3.0",
                )
            self.assertEqual(no_key["mode"], "static_fallback")
            self.assertIn("GEMINI_API_KEY", no_key["fallback_reason"])
            self.assertEqual(no_key["llm_spend_usd"], 0.0)

            # 4. capture_if_missing=True when Playwright unavailable -> graceful static_fallback ($0.00)
            unavail = {"available": False, "passed": False, "skip_reason": "Playwright not installed"}
            with mock.patch.object(htr, "run_headless_telemetry_gauntlet", return_value=unavail):
                no_pw = engine.run_visual_multimodal_critique(
                    screenshot_path=None,
                    milestone_version="v0.3.0",
                    capture_if_missing=True,
                )
            self.assertEqual(no_pw["mode"], "static_fallback")
            self.assertIn("Playwright", no_pw["fallback_reason"])
            self.assertEqual(no_pw["llm_spend_usd"], 0.0)

    def test_persistence_project_id_isolation_and_prompt_merging(self) -> None:
        critique_payload = {
            "overall_score": 76,
            "dimensions": {
                "silhouette_contrast": {
                    "score": 84,
                    "finding": "Runner ivory silhouette reads cleanly against dark indigo horizon.",
                },
                "secondary_prop_craft": {
                    "score": 61,
                    "finding": "Rooftop beacons use flat rectangles instead of bevelled Chahi polygons.",
                },
                "hud_legibility_safe_bands": {
                    "score": 90,
                    "finding": "All HUD counters reside cleanly inside the 2.35:1 letterbox bars.",
                },
                "entity_pose_surface_alignment": {
                    "score": 70,
                    "finding": "Echo afterimage feet float 6px above sloped viaduct deck.",
                },
            },
            "summary": "Strong protagonist readability, but secondary props look schematic and echo alignment drifts.",
            "directives": [
                "Replace rectangular rooftop props with bevelled polygonal trusses and rim-lit struts.",
                "Snap echo afterimage foot contact points to the active platform surface height.",
                "Boost mid-ground parallax contrast separating distant monoliths from active rooftops.",
            ],
        }

        with tempfile.TemporaryDirectory() as tmp:
            ws = self._setup_workspace(tmp, project_id="game_alpha")
            png_path = ws / "build" / "staging" / "frame_v0_3_0.png"
            png_path.parent.mkdir(parents=True, exist_ok=True)
            png_path.write_bytes(_make_minimal_png(512, 384))

            mock_gw = mock.MagicMock()
            mock_gw.is_live.return_value = True
            mock_gw._load_ledger.side_effect = [{"total_spend_usd": 0.01}, {"total_spend_usd": 0.0102}]
            mock_gw.complete_multimodal.return_value = json.dumps(critique_payload)

            engine = AestheticCritiqueEngine(workspace_root=ws)
            report = engine.run_visual_multimodal_critique(
                screenshot_path=png_path,
                milestone_version="v0.3.0",
                gateway=mock_gw,
            )

            self.assertEqual(report["mode"], "multimodal")
            self.assertEqual(report["project_id"], "game_alpha")
            self.assertEqual(report["overall_score"], 76)
            for key, _label in VISUAL_CRITIQUE_DIMENSIONS:
                self.assertIn(key, report["dimensions"])
            self.assertEqual(len(report["directives"]), 3)

            latest_file = ws / "build" / "staging" / "visual_critique_latest.json"
            snapshot_file = ws / "build" / "staging" / "visual_critique_v0_3_0.json"
            self.assertTrue(latest_file.exists())
            self.assertTrue(snapshot_file.exists())
            saved = json.loads(latest_file.read_text(encoding="utf-8"))
            self.assertEqual(saved["project_id"], "game_alpha")

            # Prompt directive merges visual critique for active project "game_alpha"
            directive = engine.format_prompt_directive()
            self.assertIn("STUDIO v11.0 MULTIMODAL VISUAL CRITIQUE", directive)
            self.assertIn("Replace rectangular rooftop props with bevelled polygonal trusses", directive)
            self.assertIn("Snap echo afterimage foot contact points", directive)

            # Verify AutonomousAuthoringAgent receives merged visual directives in system_prompt
            authoring = AutonomousAuthoringAgent(workspace_root=ws)
            captured_auth_prompts = []

            def _fake_auth_complete(sys_p, usr_p, temperature=0.1):
                captured_auth_prompts.append((sys_p, usr_p))
                return json.dumps({"rfcs": [{"index": 0, "summary": "s", "technical_specification": "spec"}]})

            with (
                mock.patch.object(authoring.gateway, "is_live", return_value=True),
                mock.patch.object(authoring.gateway, "complete", side_effect=_fake_auth_complete),
            ):
                deliv = SimpleNamespace(discipline="Aesthetics", title="Upgrade rooftop props", target_subsystem="web_client/index.html")
                authoring.author_milestone_rfcs_batch([deliv], milestone="v0.4.0")
            self.assertEqual(len(captured_auth_prompts), 1)
            self.assertIn("STUDIO v11.0 MULTIMODAL VISUAL CRITIQUE", captured_auth_prompts[0][0])
            self.assertIn("Replace rectangular rooftop props with bevelled polygonal trusses", captured_auth_prompts[0][0])

            # Verify CodebaseEngineerAgent receives merged visual directives in user_prompt
            engineer = CodebaseEngineerAgent(workspace_root=ws)
            captured_eng_prompts = []

            def _fake_eng_complete(sys_p, usr_p, temperature=0.1):
                captured_eng_prompts.append((sys_p, usr_p))
                return 'window.StudioEngine.registerModule("Milestone_v0_4_0", { init: function() {} });'

            with (
                mock.patch.object(engineer.gateway, "complete", side_effect=_fake_eng_complete),
                mock.patch.object(engineer, "_verify_full_stack_in_sandbox", return_value=(True, "ok")),
            ):
                ok = engineer._synthesize_cohesive_milestone_plugin(
                    "v0.4.0",
                    [{"discipline": "Aesthetics", "title": "Props", "technical_specification": "Bevelled trusses."}],
                )
            self.assertTrue(ok)
            self.assertEqual(len(captured_eng_prompts), 1)
            self.assertIn("STUDIO v11.0 MULTIMODAL VISUAL CRITIQUE", captured_eng_prompts[0][1])
            self.assertIn("Snap echo afterimage foot contact points", captured_eng_prompts[0][1])

            # Cross-project isolation: switching active_project.json to "game_beta" ignores "game_alpha" critique!
            (ws / "projects" / "active_project.json").write_text(
                json.dumps({"title": "Brand New Game", "project_id": "game_beta", "archetype": "tactical_grid"}),
                encoding="utf-8",
            )
            self.assertIsNone(engine.load_latest_visual_critique(match_active_project=True))
            beta_directive = engine.format_prompt_directive()
            self.assertNotIn("STUDIO v11.0 MULTIMODAL VISUAL CRITIQUE", beta_directive)
            self.assertNotIn("Replace rectangular rooftop props", beta_directive)


class TestRunnerAndCLIIntegration(unittest.TestCase):
    def _run_mocked_cycle(self, version: str, critique_side_effect=None) -> tuple[dict, mock.MagicMock, mock.MagicMock]:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / "build" / "staging" / "rfcs").mkdir(parents=True)
            (ws / "build" / "rfcs" / "approved").mkdir(parents=True)
            orch = autonomous_runner.AutonomousProductionOrchestrator(workspace_root=ws)

            fake_ms = SimpleNamespace(version=version, theme="Visual Polish", deliverables=[])
            fake_roadmap = SimpleNamespace(active_version=version, milestones=[fake_ms])

            with (
                mock.patch.object(orch.planner, "check_inbox_and_bootstrap"),
                mock.patch.object(orch.roadmap_engine, "load_roadmap", return_value=fake_roadmap),
                mock.patch.object(orch.team_sync, "conduct_standup"),
                mock.patch.object(orch.studio_engine, "evaluate_staged_rfcs", return_value=[]),
                mock.patch.object(orch.codebase_engineer, "implement_approved_rfcs", return_value=1),
                mock.patch.object(orch.roadmap_engine, "audit_active_milestone", return_value={"completion_percentage": 50.0}),
                mock.patch.object(autonomous_runner, "audit_webapp_playability", return_value=True) as mock_audit,
                mock.patch.object(
                    orch.aesthetic_engine,
                    "run_visual_multimodal_critique",
                    side_effect=critique_side_effect,
                    return_value={"mode": "static_fallback", "overall_score": 80},
                ) as mock_critique,
            ):
                res = orch.run_cycle(cycle_index=1)
            return res, mock_audit, mock_critique

    def test_autonomous_runner_triggers_visual_critique_on_v030_skips_v040_and_is_non_blocking(self) -> None:
        res_v3, audit_v3, critique_v3 = self._run_mocked_cycle("v0.3.0")
        self.assertTrue(res_v3["webapp_valid"])
        self.assertIsNotNone(res_v3["visual_critique"])
        audit_v3.assert_called_once()
        self.assertIn("capture_screenshot_path", audit_v3.call_args.kwargs)
        critique_v3.assert_called_once()

        res_v4, audit_v4, critique_v4 = self._run_mocked_cycle("v0.4.0")
        self.assertTrue(res_v4["webapp_valid"])
        self.assertIsNone(res_v4["visual_critique"])
        audit_v4.assert_called_once_with()
        critique_v4.assert_not_called()

        # Non-blocking even if visual critique raises unexpectedly
        res_err, _, critique_err = self._run_mocked_cycle("v0.5.0", critique_side_effect=RuntimeError("boom"))
        self.assertTrue(res_err["webapp_valid"])
        self.assertIsNone(res_err["visual_critique"])
        critique_err.assert_called_once()

    def test_manage_cli_critique_visual_command(self) -> None:
        fake_report = {
            "mode": "static_fallback",
            "milestone_version": "v0.5.0",
            "project_id": "test_proj",
            "overall_score": 88,
            "llm_spend_usd": 0.0,
            "summary": "Fallback summary",
            "dimensions": {k: {"score": 88, "finding": "ok"} for k, _ in VISUAL_CRITIQUE_DIMENSIONS},
            "directives": ["Directive A", "Directive B"],
        }
        buf = io.StringIO()
        with (
            mock.patch.object(AestheticCritiqueEngine, "run_visual_multimodal_critique", return_value=fake_report) as mock_run,
            mock.patch("sys.argv", ["manage.py", "critique", "--visual", "--milestone", "v0.5.0", "--json"]),
            redirect_stdout(buf),
        ):
            manage.main()
        mock_run.assert_called_once()
        self.assertTrue(mock_run.call_args.kwargs["force"])
        self.assertEqual(mock_run.call_args.kwargs["milestone_version"], "v0.5.0")
        emitted = json.loads(buf.getvalue())
        self.assertEqual(emitted["overall_score"], 88)


if __name__ == "__main__":
    unittest.main()
