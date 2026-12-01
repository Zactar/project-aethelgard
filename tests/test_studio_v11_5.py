"""
tests/test_studio_v11_5.py
Pure-Python unit tests for Studio v11.5:
  1. Deterministic JS State-Tree AST Compiler (`services/agent_runtime/src/state_tree_compiler.py`)
     and `CodebaseEngineerAgent` `state.d.ts` prompt injection.
  2. Full-Workspace Git Hygiene (`tools/release_packager.py`, `codebase_engineer.py`,
     `tools/autonomous_runner.py`, `.gitignore`) in isolated temporary Git and non-Git workspaces.

Zero Node.js dependencies, zero edits to `web_client/js/milestone_*.js`, and $0.00 LLM spend.
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from services.agent_runtime.src.codebase_engineer import CodebaseEngineerAgent
from services.agent_runtime.src.state_tree_compiler import (
    StateTreeCompiler,
    compile_js_to_dts,
    compile_workspace_state_contract,
    tokenize_js,
)
from tools import autonomous_runner
from tools.release_packager import ReleasePackager

REPO_ROOT = Path(__file__).resolve().parents[1]

OUTRUNNER_V1_FIXTURE_JS = """
window.StudioEngine.registerModule("Milestone_v0_1_0", {
  init: function(state) {
    state.gameOver = false;
    state.paused = false;
    state.score = 0;

    state.player.x = 180;
    state.player.y = 320;
    state.player.vx = 280;
    state.player.jumpForce = -520;
    state.player.grounded = true;
    state.player.JumpHeld = false;
    state.player.pose = "RUN";

    state.world.platforms = [];
    const plat = { x: 0, y: 380, w: 640, h: 220, hasAtrium: true, roofH: 96, pillars: [] };
    state.world.platforms.push(plat);

    state.world.glassPanes = [];
    state.world.glassPanes.push({ x: 420, y: 280, w: 12, h: 90, shattered: false });

    state.world.bgMountains = [];
    state.world.bgMountains.push({ x: 0, w: 320, h: 180 });

    state.world.bgMonoliths = [];
    state.world.bgMonoliths.push({ x: 140, w: 80, h: 260, spire: true });

    state.world.birds = [];
    state.world.birds.push({ x: 220, y: 120, vx: 60, vy: -8, wingPhase: 0.4, scared: false });

    state.world.dust = [];
    state.world.dust.push({ x: 180, y: 378, vx: -20, vy: -12, life: 0.8, color: "#94a3b8" });
  },
  renderWorldFloor: function(ctx, state) {
    ctx.fillStyle = "#070b19";
    ctx.fillRect(0, 0, 800, 600);
  }
});
"""

OUTRUNNER_V2_FIXTURE_JS = """
window.StudioEngine.registerModule("Milestone_v0_2_0", {
  init: function(state) {
    state.world.viaductSegments = [];
    state.world.viaductSegments.push({ x: 700, y: 390, w: 180, h: 18, triggered: false });

    state.world.laserGates = [];
    state.world.laserGates.push({ x: 960, y: 260, h: 120, active: true });

    state.world.debris = [];
    state.world.debris.push({ x: 720, y: 395, vx: 15, vy: 80, life: 1.2 });
  },
  renderEntities: function(ctx, state) {}
});
"""


def _run_git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )


def _init_temp_git_repo(repo: Path) -> None:
    """Initializes an isolated temp git repo using the project's real `.gitignore`."""
    _run_git(repo, "init")
    _run_git(repo, "config", "user.name", "Aethelgard Test Bot")
    _run_git(repo, "config", "user.email", "test@aethelgard.local")
    shutil.copy2(REPO_ROOT / ".gitignore", repo / ".gitignore")
    (repo / "README.md").write_text("# Temp Workspace\n", encoding="utf-8")
    _run_git(repo, "add", ".gitignore", "README.md")
    _run_git(repo, "commit", "-m", "chore: initial baseline")


def _git_commit_count(repo: Path) -> int:
    res = _run_git(repo, "rev-list", "--count", "HEAD")
    return int(res.stdout.strip())


class TestStateTreeCompiler(unittest.TestCase):
    def test_compiles_real_milestone_v0_1_0_to_deterministic_dts(self) -> None:
        # 1. Dynamically verify determinism & invariants against the active workspace's real v0.1.0
        v1_path = REPO_ROOT / "web_client" / "js" / "milestone_v0_1_0.js"
        self.assertTrue(v1_path.exists(), "Expected real web_client/js/milestone_v0_1_0.js to exist")

        live_a = StateTreeCompiler.compile_files([v1_path])
        live_b = StateTreeCompiler.compile_files([v1_path])

        self.assertFalse(live_a.used_fallback)
        self.assertEqual(live_a.dts, live_b.dts, "Compiled state.d.ts must be byte-identical across runs")
        self.assertIn("interface StudioState {", live_a.dts)
        self.assertIn("world: {", live_a.dts)
        self.assertIn("player: {", live_a.dts)
        self.assertIn("state.world.lasers === state.world.bullets === state.world.projectiles", live_a.dts)
        self.assertIn("state.world.asteroids === state.world.rocks === state.world.obstacles === state.world.hazards", live_a.dts)
        self.assertIn("state.world.loot === state.world.items === state.world.drops", live_a.dts)
        self.assertIn("state.player.health <-> state.player.shields", live_a.dts)

        # 2. Verify rich platformer AST shape inference on a self-contained OUTRUNNER v0.1.0 fixture
        with tempfile.TemporaryDirectory() as tmp:
            fixture_v1 = Path(tmp) / "milestone_v0_1_0.js"
            fixture_v1.write_text(OUTRUNNER_V1_FIXTURE_JS, encoding="utf-8")

            compiled_a = StateTreeCompiler.compile_files([fixture_v1])
            compiled_b = StateTreeCompiler.compile_files([fixture_v1])

            self.assertFalse(compiled_a.used_fallback)
            self.assertEqual(compiled_a.dts, compiled_b.dts, "Compiled state.d.ts must be byte-identical across runs")

            dts = compiled_a.dts
            self.assertIn("interface StudioState {", dts)
            # Top-level primitives
            self.assertIn("gameOver: boolean;", dts)
            self.assertIn("paused: boolean;", dts)
            self.assertIn("score: number;", dts)
            # Player typed properties
            self.assertIn("x: number;", dts)
            self.assertIn("y: number;", dts)
            self.assertIn("vx: number;", dts)
            self.assertIn("jumpForce: number;", dts)
            self.assertIn("grounded: boolean;", dts)
            self.assertIn("JumpHeld: boolean;", dts)
            self.assertIn("pose: string;", dts)
            # World array-of-object shapes inferred from `.push(...)` and local `const plat = { ... }`
            self.assertIn(
                "platforms: Array<{ h: number; hasAtrium: boolean; pillars: unknown[]; roofH: number; w: number; x: number; y: number }>;",
                dts,
            )
            self.assertIn(
                "glassPanes: Array<{ h: number; shattered: boolean; w: number; x: number; y: number }>;",
                dts,
            )
            self.assertIn(
                "bgMountains: Array<{ h: number; w: number; x: number }>;",
                dts,
            )
            self.assertIn(
                "bgMonoliths: Array<{ h: number; spire: boolean; w: number; x: number }>;",
                dts,
            )
            self.assertIn(
                "birds: Array<{ scared: boolean; vx: number; vy: number; wingPhase: number; x: number; y: number }>;",
                dts,
            )
            self.assertIn(
                "dust: Array<{ color: string; life: number; vx: number; vy: number; x: number; y: number }>;",
                dts,
            )
            # Shared engine alias invariants
            self.assertIn("state.world.lasers === state.world.bullets === state.world.projectiles", dts)
            self.assertIn("state.world.asteroids === state.world.rocks === state.world.obstacles === state.world.hazards", dts)
            self.assertIn("state.world.loot === state.world.items === state.world.drops", dts)
            self.assertIn("state.player.health <-> state.player.shields", dts)

    def test_tricky_js_syntax_comments_strings_templates_regex_and_nested_objects(self) -> None:
        tricky_js = r"""
        // state.world.fakeLineComment = "{ [ ] }";
        /*
         * Multi-line comment with braces { } [ ] and decoy:
         * state.player.fakeBlockComment = 999;
         */
        window.StudioEngine.registerModule("Milestone_v0_1_0", {
          init(state, engine) {
            const { player: pl, world: wrd } = state;

            // Escaped quotes & braces inside single/double strings and template literals
            const decoySingle = 'don\'t break { [ } ] state.world.fakeSingle = 1';
            const decoyDouble = "escaped \" quote { [ } ] state.world.fakeDouble = 2";
            const decoyTemplate = `outer ${ { innerObj: `nested ${1 + 2} { } "quote"` } } state.world.fakeTemplate = 3`;
            const decoyRegex = /state\.world\.fakeRegex\s*=\s*\{[^}]+\}/g;
            const ratio = 100 / 4; // division operator, not a regex

            // Real assignments AFTER tricky strings/templates/regex prove brace depth never drifted
            state.mode = "TACTICAL";
            pl.hp = 100;
            pl.alive = true;
            pl.label = `Unit-${ratio}`;

            wrd.lattice = {
              size: 3,
              theme: {
                accent: "#38bdf8",
                glow: true
              }
            };
            wrd.items = [{ id: "orb", weight: 2.5, active: true }];
            (wrd.bulkheads || (wrd.bulkheads = [])).push({ id: "bh_1", shattered: false, hp: 50 });

            // Dynamic dotted assignment + array length truncation must not corrupt Array<T>
            state.world.foo = 42;
            state.world.bar.baz = "nested_dynamic";
            wrd.items.length = 0;

            // Shadowed parameter `pl` inside arrow callback must NOT pollute state.player
            const cb = (pl) => { pl.shadowedOnly = 123; };
            cb({});
          }
        });
        """
        tokens = tokenize_js(tricky_js)
        self.assertTrue(any(t.kind == "TEMPLATE" for t in tokens))
        self.assertTrue(any(t.kind == "REGEX" for t in tokens))

        dts = compile_js_to_dts(tricky_js, source_name="tricky.js")

        # Decoys in comments, strings, templates, regexes, and shadowed params MUST NOT leak
        for decoy in (
            "fakeLineComment",
            "fakeBlockComment",
            "fakeSingle",
            "fakeDouble",
            "fakeTemplate",
            "fakeRegex",
            "shadowedOnly",
        ):
            self.assertNotIn(decoy, dts, f"Decoy symbol '{decoy}' leaked into compiled state.d.ts")

        # Real typed structures MUST be captured accurately
        self.assertIn("mode: string;", dts)
        self.assertIn("hp: number;", dts)
        self.assertIn("alive: boolean;", dts)
        self.assertIn("label: string;", dts)
        self.assertIn("foo: number;", dts)
        self.assertIn("baz: string;", dts)
        self.assertIn("accent: string;", dts)
        self.assertIn("glow: boolean;", dts)
        self.assertIn("size: number;", dts)
        self.assertIn("items: Array<{ active: boolean; id: string; weight: number }>;", dts)
        self.assertNotIn("{ length: number }", dts)
        self.assertIn("bulkheads: Array<{ hp: number; id: string; shattered: boolean }>;", dts)

    def test_multi_milestone_additive_merging(self) -> None:
        # 1. Self-contained fixture additive merge across v0.1.0 + v0.2.0
        with tempfile.TemporaryDirectory() as tmp:
            v1 = Path(tmp) / "milestone_v0_1_0.js"
            v2 = Path(tmp) / "milestone_v0_2_0.js"
            v1.write_text(OUTRUNNER_V1_FIXTURE_JS, encoding="utf-8")
            v2.write_text(OUTRUNNER_V2_FIXTURE_JS, encoding="utf-8")
            merged = StateTreeCompiler.compile_files([v1, v2])

            self.assertFalse(merged.used_fallback)
            self.assertEqual(merged.sources, ["milestone_v0_1_0.js", "milestone_v0_2_0.js"])
            # Base v0.1.0 fields retained
            self.assertIn("platforms: Array<{", merged.dts)
            self.assertIn("jumpForce: number;", merged.dts)
            # Additive v0.2.0 fields merged cleanly
            self.assertIn("viaductSegments: Array<{", merged.dts)
            self.assertIn("laserGates: Array<{", merged.dts)
            self.assertIn("debris: Array<{", merged.dts)

        # 2. Game-agnostic live workspace merge check when real v0.1.0 & v0.2.0 exist
        live_v1 = REPO_ROOT / "web_client" / "js" / "milestone_v0_1_0.js"
        live_v2 = REPO_ROOT / "web_client" / "js" / "milestone_v0_2_0.js"
        if live_v1.exists() and live_v2.exists():
            merged_live_a = StateTreeCompiler.compile_files([live_v1, live_v2])
            merged_live_b = StateTreeCompiler.compile_files([live_v1, live_v2])
            self.assertFalse(merged_live_a.used_fallback)
            self.assertEqual(merged_live_a.sources, ["milestone_v0_1_0.js", "milestone_v0_2_0.js"])
            self.assertEqual(merged_live_a.dts, merged_live_b.dts)
            self.assertIn("interface StudioState {", merged_live_a.dts)

    def test_clean_fallback_on_missing_or_unusual_legacy_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            missing_msg = compile_workspace_state_contract(ws)
            self.assertIn("Foundational v0.1.0 milestone", missing_msg)

            # Unusual legacy file with only state reads and no assignments
            legacy_js = "function tick(state) { if (state.player.legacyFlag && state.world.legacyMode) return 1; }"
            compiled = StateTreeCompiler.compile_source(legacy_js, source_name="legacy.js")
            self.assertTrue(compiled.used_fallback)
            self.assertIn("interface StudioState {", compiled.dts)
            self.assertIn("legacyFlag: unknown;", compiled.dts)
            self.assertIn("legacyMode: unknown;", compiled.dts)

    def test_codebase_engineer_injects_compiled_dts_into_synthesis_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            js_dir = ws / "web_client" / "js"
            js_dir.mkdir(parents=True)
            (ws / "projects" / "inbox").mkdir(parents=True)
            (ws / "web_client" / "index.html").write_text("<html><body></body></html>", encoding="utf-8")
            (ws / "projects" / "inbox" / "GDD.md").write_text("# TEST RUNNER\n**Genre:** Platformer\n", encoding="utf-8")
            (js_dir / "milestone_v0_1_0.js").write_text(OUTRUNNER_V1_FIXTURE_JS, encoding="utf-8")

            eng = CodebaseEngineerAgent(workspace_root=ws)
            captured_prompts = []

            def fake_complete(system_prompt: str, user_prompt: str, temperature: float = 0.1) -> str:
                captured_prompts.append((system_prompt, user_prompt))
                return (
                    'window.StudioEngine.registerModule("Milestone_v0_2_0", {\n'
                    "  init: function(state) { state.world.testFlag = true; },\n"
                    "  update: function(dt, state) {},\n"
                    "  renderEntities: function(ctx, state) {}\n"
                    "});"
                )

            with (
                mock.patch.object(eng.gateway, "complete", side_effect=fake_complete),
                mock.patch.object(eng, "_verify_full_stack_in_sandbox", return_value=(True, "ok")),
            ):
                ok = eng._synthesize_cohesive_milestone_plugin(
                    "v0.2.0",
                    [{"discipline": "Gameplay", "title": "Test Feature", "technical_specification": "Add testFlag"}],
                )

            self.assertTrue(ok)
            self.assertEqual(len(captured_prompts), 1)
            user_prompt = captured_prompts[0][1]
            self.assertIn("LOCKED STUDIO STATE CONTRACT (`state.d.ts`", user_prompt)
            self.assertIn("interface StudioState {", user_prompt)
            self.assertIn("platforms: Array<{", user_prompt)
            self.assertIn("jumpForce: number;", user_prompt)


class TestFullWorkspaceGitHygiene(unittest.TestCase):
    def test_atomic_workspace_commit_stages_all_sprint_artifacts_and_respects_gitignore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_temp_git_repo(repo)
            baseline_commits = _git_commit_count(repo)

            # Simulate sprint artifacts across all canonical studio directories
            (repo / "web_client" / "js").mkdir(parents=True)
            (repo / "web_client" / "index.html").write_text("<html><body>v0.2.0</body></html>", encoding="utf-8")
            (repo / "web_client" / "js" / "milestone_v0_2_0.js").write_text("// plugin v0.2.0\n", encoding="utf-8")

            (repo / "build" / "roadmap").mkdir(parents=True)
            (repo / "build" / "roadmap" / "studio_roadmap.json").write_text(
                json.dumps({"active_version": "v0.3.0", "milestones": []}, indent=2),
                encoding="utf-8",
            )

            (repo / "build" / "rfcs" / "approved").mkdir(parents=True)
            (repo / "build" / "rfcs" / "approved" / "RFC-001.json").write_text(
                json.dumps({"rfc_id": "RFC-001", "milestone_tag": "v0.2.0"}),
                encoding="utf-8",
            )

            (repo / "projects").mkdir(parents=True)
            (repo / "projects" / "active_project.json").write_text(
                json.dumps({"title": "Outrunner", "archetype": "platformer"}),
                encoding="utf-8",
            )
            (repo / "projects" / "aesthetic_target.json").write_text(
                json.dumps({"palette": ["#070b19", "#38bdf8"]}),
                encoding="utf-8",
            )

            # Create .gitignored runtime logs, PIDs, cache, and scratch screenshots
            (repo / "build" / "logs").mkdir(parents=True)
            (repo / "build" / "logs" / "studio.log").write_text("runtime log\n", encoding="utf-8")
            (repo / ".studio_pids.json").write_text('{"http": 12345}\n', encoding="utf-8")
            (repo / "build" / "staging" / "llm_cache").mkdir(parents=True)
            (repo / "build" / "staging" / "visual_critique_frame_v0_2_0.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (repo / "build" / "staging" / "llm_cache" / "entry.txt").write_text("cached\n", encoding="utf-8")

            packager = ReleasePackager(workspace_root=repo)
            packager.package_release("v0.2.0")
            result = packager.commit_sprint_workspace("v0.2.0", next_version="v0.3.0")

            self.assertTrue(result["committed"], f"Expected atomic commit to succeed: {result}")
            self.assertEqual(result["reason"], "ok")
            self.assertTrue(result["commit_sha"])
            self.assertEqual(_git_commit_count(repo), baseline_commits + 1)

            committed_files = set(
                line.strip()
                for line in _run_git(repo, "show", "--name-only", "--pretty=format:", "HEAD").stdout.splitlines()
                if line.strip()
            )
            for expected_path in (
                "web_client/index.html",
                "web_client/js/milestone_v0_2_0.js",
                "build/roadmap/studio_roadmap.json",
                "build/releases/v0.2.0/release_manifest.json",
                "build/releases/v0.2.0/studio_roadmap.json",
                "build/releases/v0.2.0/web_client/js/milestone_v0_2_0.js",
                "build/rfcs/approved/RFC-001.json",
                "projects/active_project.json",
                "projects/aesthetic_target.json",
            ):
                self.assertIn(expected_path, committed_files, f"Missing sprint artifact '{expected_path}' in atomic commit")

            # Ignored files MUST NEVER be staged or committed
            for forbidden in (
                "build/logs/studio.log",
                ".studio_pids.json",
                "build/staging/visual_critique_frame_v0_2_0.png",
                "build/staging/llm_cache/entry.txt",
            ):
                self.assertNotIn(forbidden, committed_files, f"Ignored file '{forbidden}' was committed!")

            # Working tree must have zero unstaged sprint leftovers
            status_out = _run_git(repo, "status", "--porcelain").stdout.strip()
            self.assertEqual(status_out, "", f"Expected clean git status after atomic commit, got:\n{status_out}")

            # Re-invoking commit_sprint_workspace with no new changes must be an idempotent no-op
            second = packager.commit_sprint_workspace("v0.2.0", next_version="v0.3.0")
            self.assertFalse(second["committed"])
            self.assertEqual(second["reason"], "no_changes")
            self.assertEqual(_git_commit_count(repo), baseline_commits + 1)

    def test_codebase_engineer_avoids_split_brain_and_runner_creates_single_atomic_commit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_temp_git_repo(repo)
            baseline_commits = _git_commit_count(repo)

            (repo / "web_client" / "js").mkdir(parents=True)
            (repo / "web_client" / "index.html").write_text("<html><body></body></html>", encoding="utf-8")
            (repo / "build" / "staging" / "rfcs").mkdir(parents=True)
            (repo / "build" / "rfcs" / "approved").mkdir(parents=True)
            (repo / "build" / "roadmap").mkdir(parents=True)
            (repo / "projects").mkdir(parents=True)

            (repo / "build" / "rfcs" / "approved" / "RFC-002.json").write_text(
                json.dumps({"rfc_id": "RFC-002", "milestone_tag": "v0.2.0", "title": "Feature", "technical_specification": "Spec"}),
                encoding="utf-8",
            )
            roadmap_file = repo / "build" / "roadmap" / "studio_roadmap.json"
            roadmap_file.write_text(json.dumps({"active_version": "v0.2.0"}), encoding="utf-8")
            (repo / "projects" / "active_project.json").write_text(json.dumps({"title": "Demo"}), encoding="utf-8")

            # 1. Verify CodebaseEngineerAgent.implement_approved_rfcs() does NOT create a premature partial commit
            eng = CodebaseEngineerAgent(workspace_root=repo)

            def fake_synth(ver: str, rfcs: list) -> bool:
                (repo / "web_client" / "js" / "milestone_v0_2_0.js").write_text("// synthesized\n", encoding="utf-8")
                return True

            with mock.patch.object(eng, "_synthesize_cohesive_milestone_plugin", side_effect=fake_synth):
                count = eng.implement_approved_rfcs(active_version="v0.2.0")

            self.assertEqual(count, 1)
            self.assertEqual(
                _git_commit_count(repo),
                baseline_commits,
                "CodebaseEngineer must not create a premature web_client-only split-brain commit by default",
            )

            # 2. Verify AutonomousProductionOrchestrator Phase 6 creates ONE atomic workspace commit
            orch = autonomous_runner.AutonomousProductionOrchestrator(workspace_root=repo)
            fake_ms = SimpleNamespace(version="v0.2.0", theme="Sprint Two", deliverables=[])
            fake_next = SimpleNamespace(version="v0.3.0", theme="Sprint Three")
            fake_roadmap = SimpleNamespace(active_version="v0.2.0", milestones=[fake_ms])

            def fake_evolve():
                roadmap_file.write_text(json.dumps({"active_version": "v0.3.0"}), encoding="utf-8")
                return fake_next

            with (
                mock.patch.object(orch.planner, "check_inbox_and_bootstrap"),
                mock.patch.object(orch.roadmap_engine, "load_roadmap", return_value=fake_roadmap),
                mock.patch.object(orch.team_sync, "conduct_standup"),
                mock.patch.object(orch.studio_engine, "evaluate_staged_rfcs", return_value=[]),
                mock.patch.object(orch.codebase_engineer, "implement_approved_rfcs", return_value=1),
                mock.patch.object(orch.roadmap_engine, "audit_active_milestone", return_value={"completion_percentage": 100.0}),
                mock.patch.object(orch.roadmap_engine, "evolve_to_next_milestone", side_effect=fake_evolve),
                mock.patch.object(autonomous_runner, "audit_webapp_playability", return_value=True),
            ):
                cycle_res = orch.run_cycle(cycle_index=1)

            self.assertIsNotNone(cycle_res["git_commit"])
            self.assertTrue(cycle_res["git_commit"]["committed"])
            self.assertEqual(_git_commit_count(repo), baseline_commits + 1)
            self.assertEqual(_run_git(repo, "status", "--porcelain").stdout.strip(), "")

    def test_graceful_noop_in_non_git_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / "web_client").mkdir(parents=True)
            (ws / "web_client" / "index.html").write_text("<html></html>", encoding="utf-8")

            packager = ReleasePackager(workspace_root=ws)
            res = packager.commit_sprint_workspace("v0.1.0")
            self.assertFalse(res["committed"])
            self.assertEqual(res["reason"], "not_a_git_repo")

            eng = CodebaseEngineerAgent(workspace_root=ws)
            self.assertFalse(eng._git_commit("web_client/", "should no-op outside git"))


if __name__ == "__main__":
    unittest.main()
