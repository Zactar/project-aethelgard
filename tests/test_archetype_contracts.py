"""
tests/test_archetype_contracts.py
Pure-Python unit tests for Studio v10.5: Genre-Modular Archetype Packs & Dynamic Contract Loader.
Verifies BlueprintPlanner and CodebaseEngineerAgent archetype resolution for active OUTRUNNER,
archived TRINITAS, additional genre packs, fallback behavior, and pre-v10.5 backward compatibility.
"""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from services.agent_runtime.src.archetypes import (
    ARCHETYPES_DIR,
    DEFAULT_ARCHETYPE_ID,
    infer_archetype,
    list_archetypes,
    load_archetype,
)
from services.agent_runtime.src.blueprint_planner import BlueprintPlanner
from services.agent_runtime.src.codebase_engineer import (
    CodebaseEngineerAgent,
    UNIVERSAL_MICROKERNEL_CONTRACT,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

OUTRUNNER_FIXTURE_GDD = """# OUTRUNNER // ECHOES OF AETHEL

**Genre:** Cinematic Vector-Polygon Adventure Platformer
**Engine Type:** CANVAS_2D

## 1. Executive Vision & Aesthetic Direction
An atmospheric side-scrolling rooftop parkour runner inspired by Another World and Canabalt.
- **Obsidian Sky:** #070b19
- **Cyan Rim:** #38bdf8
- **Crimson Scarf:** #f43f5e

## 2. Core Platformer Mechanics
- Momentum-based sprinting, Coyote Time, Jump Buffer, vaulting, and LEDGE_MANTLE across rooftops.
- 2.35:1 widescreen cinematic letterbox framing (`y: 0..48`, `y: 552..600`).
"""

TRINITAS_FALLBACK_GDD = """# TRINITAS // THE NINEFOLD LATTICE

**Genre:** Minimalist Geometric Tactical Duel & Abstract Spatial Strategy
**Engine Type:** CANVAS_2D

## 1. Executive Vision & Aesthetic Direction
Two minds compete for geometric dominance across a sacred Ninefold Matrix of nine discrete
spatial sectors arranged in three ranks and three files.

## 2. Formal Topological Ruleset
1. Alternating Contender Phases (`PLAYER_TURN` -> `AI_THINKING` -> `ROUND_OVER`).
2. Collinear Triad Victory & Equilibrium Deadlock detection with Minimax Oracle AI.
3. Single Top Status Ribbon (`y: 0..36`) and dual Mouse Click + Keyboard WASD/Arrows + SPACE controls.
"""


def _load_archived_trinitas_gdd() -> str:
    """Loads the exact archived TRINITAS GDD from git history if available, else fallback fixture."""
    try:
        res = subprocess.run(
            ["git", "show", "b09c0e4:projects/inbox/GDD.md"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        if res.stdout and "TRINITAS" in res.stdout:
            return res.stdout
    except Exception:
        pass
    return TRINITAS_FALLBACK_GDD


class TestArchetypeContracts(unittest.TestCase):
    def test_registry_discovers_all_five_archetypes_dynamically(self) -> None:
        expected = {"dungeon_25d", "generic_canvas", "platformer", "tactical_grid", "vector_arena"}
        found = set(list_archetypes())
        self.assertTrue(expected.issubset(found), f"Missing packs: {expected - found}")
        self.assertEqual(
            ARCHETYPES_DIR,
            REPO_ROOT / "services" / "agent_runtime" / "src" / "archetypes",
        )
        for arch_id in expected:
            pack = load_archetype(arch_id)
            self.assertEqual(pack["archetype_id"], arch_id)
            for section in ("physics_and_controls", "hud_safe_zones", "assets_primitives", "audio_dsp_profile"):
                self.assertIn(section, pack, f"{arch_id} missing section '{section}'")

    def test_outrunner_resolves_to_platformer_with_backward_compat(self) -> None:
        """
        Verifies that an OUTRUNNER GDD resolves to `platformer` even when
        `projects/active_project.json` has no `archetype` key, emits full platformer rules,
        and the live repository workspace resolves to a valid registered archetype.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            ws = Path(tmp_dir)
            (ws / "projects" / "inbox").mkdir(parents=True)
            (ws / "projects" / "inbox" / "GDD.md").write_text(OUTRUNNER_FIXTURE_GDD, encoding="utf-8")

            planner = BlueprintPlanner(workspace_root=ws)
            meta = planner.extract_metadata(OUTRUNNER_FIXTURE_GDD)
            self.assertEqual(meta["archetype"], "platformer")

            legacy_meta = {
                "title": meta["title"],
                "genre": meta["genre"],
                "engine_type": meta["engine_type"],
                "project_id": meta["project_id"],
                "gdd_hash": meta["gdd_hash"],
            }
            (ws / "projects" / "active_project.json").write_text(json.dumps(legacy_meta), encoding="utf-8")

            active_meta = planner.get_active_project()
            self.assertEqual(active_meta["archetype"], "platformer")

            engineer = CodebaseEngineerAgent(workspace_root=ws)
            resolved = engineer.resolve_active_archetype()
            self.assertEqual(resolved, "platformer")

            contract = engineer.get_microkernel_contract()
            self.assertIn("ACTIVE GENRE ARCHETYPE CONTRACT [platformer", contract)
            self.assertIn("Coyote Time", contract)
            self.assertIn("Jump Buffer", contract)
            self.assertIn("LEDGE_MANTLE", contract)
            self.assertIn("drawArticulatedRunner", contract)
            self.assertIn("2.35:1", contract)
            self.assertIn("y: 0..48", contract)
            self.assertIn("y: 552..600", contract)

        # Game-agnostic sanity check on the active repository workspace
        live_engineer = CodebaseEngineerAgent(workspace_root=REPO_ROOT)
        self.assertIn(live_engineer.resolve_active_archetype(), set(list_archetypes()))

    def test_archived_trinitas_resolves_to_tactical_grid_without_platformer_rules(self) -> None:
        """
        Verifies that an archived TRINITAS GDD resolves to `tactical_grid` in both
        BlueprintPlanner and CodebaseEngineerAgent and omits hardcoded platformer mandates.
        """
        trinitas_gdd = _load_archived_trinitas_gdd()

        with tempfile.TemporaryDirectory() as tmp_dir:
            ws = Path(tmp_dir)
            (ws / "projects" / "inbox").mkdir(parents=True)
            (ws / "web_client").mkdir(parents=True)
            (ws / "projects" / "inbox" / "GDD.md").write_text(trinitas_gdd, encoding="utf-8")

            planner = BlueprintPlanner(workspace_root=ws)
            meta = planner.extract_metadata(trinitas_gdd)
            self.assertEqual(meta["archetype"], "tactical_grid")

            # Before bootstrap (no active_project.json yet): fallback to GDD.md
            engineer = CodebaseEngineerAgent(workspace_root=ws)
            self.assertEqual(engineer.resolve_active_archetype(), "tactical_grid")

            # After bootstrap: active_project.json persists `archetype: tactical_grid`
            res = planner.check_inbox_and_bootstrap()
            self.assertTrue(res["bootstrapped"])
            saved = json.loads((ws / "projects" / "active_project.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["archetype"], "tactical_grid")
            self.assertEqual(engineer.resolve_active_archetype(), "tactical_grid")

            contract = engineer.get_microkernel_contract()
            self.assertIn("ACTIVE GENRE ARCHETYPE CONTRACT [tactical_grid", contract)
            self.assertIn("Single Top Status Ribbon", contract)
            self.assertIn("y: 0..36", contract)
            self.assertIn("PLAYER_TURN", contract)
            for forbidden in ("Coyote Time", "Jump Buffer", "LEDGE_MANTLE", "drawArticulatedRunner", "2.35:1"):
                self.assertNotIn(forbidden, contract, f"Platformer rule '{forbidden}' leaked into tactical_grid contract")

    def test_legacy_active_project_without_archetype_falls_back_to_gdd_inference(self) -> None:
        """
        Simulates a pre-v10.5 `projects/active_project.json` lacking an `archetype` key
        and verifies CodebaseEngineerAgent infers `platformer` from GDD.md (not `generic_canvas`).
        """
        outrunner_gdd = OUTRUNNER_FIXTURE_GDD
        with tempfile.TemporaryDirectory() as tmp_dir:
            ws = Path(tmp_dir)
            (ws / "projects" / "inbox").mkdir(parents=True)
            (ws / "projects" / "inbox" / "GDD.md").write_text(outrunner_gdd, encoding="utf-8")

            planner = BlueprintPlanner(workspace_root=ws)
            legacy_meta = {
                "title": "OUTRUNNER // ECHOES OF AETHEL",
                "genre": "Cinematic Vector-Polygon Adventure Platformer",
                "engine_type": "CANVAS_2D",
                "project_id": "outrunner_echoes_of_aethel",
                "gdd_hash": planner.compute_gdd_hash(outrunner_gdd),
            }
            (ws / "projects" / "active_project.json").write_text(json.dumps(legacy_meta), encoding="utf-8")

            engineer = CodebaseEngineerAgent(workspace_root=ws)
            self.assertEqual(engineer.resolve_active_archetype(), "platformer")

    def test_other_archetypes_override_and_generic_fallback(self) -> None:
        arena_gdd = (
            "# HYPERVOID // NEON SHATTER\n"
            "**Genre:** Neon Vector Arena Space Shooter\n"
            "360-degree zero-G ship kinematics with thruster, retro-brake, toroidal wrap, and wave 1 asteroids.\n"
        )
        self.assertEqual(infer_archetype(arena_gdd), "vector_arena")

        dungeon_gdd = (
            "# BLACK CHALICE // DOOM OF THE UNDERWORLD\n"
            "**Genre:** Top-Down OSR Dungeon Crawler & Dark-Fantasy Roguelike\n"
            "Procedural stone rooms, torchlight fog-of-war, stamina melee cleave, shrines, and character creation.\n"
        )
        self.assertEqual(infer_archetype(dungeon_gdd), "dungeon_25d")

        novel_gdd = (
            "# CLOUD GARDENER\n"
            "**Genre:** Cozy Botanical Weather Toy\n"
            "Drift soft clouds across a tranquil sky and water blooming terraced gardens.\n"
        )
        self.assertEqual(infer_archetype(novel_gdd), DEFAULT_ARCHETYPE_ID)

        explicit_override_gdd = (
            "# EXPERIMENTAL HYBRID\n"
            "**Genre:** Cozy Weather Toy\n"
            "**Archetype:** tactical_grid\n"
            "Custom board experiment.\n"
        )
        self.assertEqual(infer_archetype(explicit_override_gdd), "tactical_grid")

        # Verify universal contract itself is free of platformer-specific rules
        for platformer_term in ("Coyote Time", "Jump Buffer", "LEDGE_MANTLE", "drawArticulatedRunner", "2.35:1"):
            self.assertNotIn(platformer_term, UNIVERSAL_MICROKERNEL_CONTRACT)


if __name__ == "__main__":
    unittest.main()
