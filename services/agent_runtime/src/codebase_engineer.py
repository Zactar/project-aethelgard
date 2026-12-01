from services.agent_runtime.src.aesthetic_critique_engine import AestheticCritiqueEngine
from services.agent_runtime.src.playtest_inspector import PlaytestInspector
from services.agent_runtime.src.studio_self_healer import StudioSelfHealer
"""
services/agent_runtime/src/codebase_engineer.py
Universal Multi-Agent Studio: Cohesive Milestone Plugin Engineer
Features:
- Cohesive 1-call per-milestone plugin synthesis (web_client/js/milestone_<ver>.js)
- Flat-token cross-milestone state & interface digest
- Node.js vm.runInContext headless sandbox with 1-pass closed-loop self-healing
"""

import os
import sys
import json
import logging
import shutil
import subprocess
import tempfile
import re
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

_WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
if str(_WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(_WORKSPACE_ROOT))

from services.agent_runtime.src.archetypes import (
    DEFAULT_ARCHETYPE_ID,
    format_archetype_contract,
    infer_archetype,
    list_archetypes,
    load_archetype,
)
from services.agent_runtime.src.blueprint_planner import BlueprintPlanner
from services.agent_runtime.src.state_tree_compiler import compile_workspace_state_contract
from services.agent_runtime.src.studio_retrospective_memory import StudioRetrospectiveMemory
from services.agent_runtime.src.llm_gateway import LLMGateway

logger = logging.getLogger("Studio.CodebaseEngineer")
logger.propagate = False
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


UNIVERSAL_MICROKERNEL_CONTRACT = """
UNIVERSAL STUDIOENGINE MICROKERNEL CONTRACT (800x600 Canvas — Studio v10.0 Multi-Pass Scene Graph):
Register one cohesive module using declarative render-pass hooks (implement only the passes this milestone needs):
window.StudioEngine.registerModule("Milestone_vX_Y_Z", {
  init: function(state, engine) { /* initialize state properties */ },
  update: function(dt, state, engine) { /* dt in seconds; update physics & logic */ },
  // Studio v10.0 Declarative Multi-Pass Scene Graph Hooks (executed in strict deterministic order across all plugins):
  //   renderSky -> renderParallax -> renderWorldFloor -> renderEntities -> renderLighting -> renderForeground -> renderHUD -> renderModal
  // Target these explicit pass hooks instead of legacy `renderPostWorldPass` (do NOT define `renderPostWorldPass` in new milestones).
  renderSky: function(ctx, state, engine) { /* backdrop gradient / sky dome */ },
  renderParallax: function(ctx, state, engine) { /* distant & mid-ground parallax depth layers */ },
  renderWorldFloor: function(ctx, state, engine) { /* terrain, structures, boards, floors */ },
  renderEntities: function(ctx, state, engine) { /* protagonist, actors, enemies, projectiles, pickups */ },
  renderLighting: function(ctx, state, engine) { /* glow, volumetric beams, shadows, vignettes */ },
  renderForeground: function(ctx, state, engine) { /* near-camera silhouettes, weather, particles */ },
  renderHUD: function(ctx, state, engine) { /* steady screen-space HUD (identity transform pre-applied) */ },
  renderModal: function(ctx, state, engine) { /* active menus, drafts, or end-of-run overlays */ }
});
(Legacy `render(ctx, state, engine)` remains backward-compatible for older plugins, but new milestones MUST prefer the explicit pass hooks above.)

SHARED BLACKBOARD (`state` / `window.StudioEngine.state`):
- state.running (bool), state.paused (bool), state.tick (int), state.dt (float), state.score (int)
- state.player: { x: 400, y: 220, vx: 0, vy: 0, width: 24, height: 32, angle: 0, z: 0, vz: 0, isAirborne: false, state: 'IDLE', health: 3, maxHealth: 3, wipeouts: 0, cooldown: 0 }
- state.stats: { level: 1, xp: 0, nextLevelXp: 100, unspentPoints: 0, combo: 1, attributes: { VEL: 10, AGI: 10, BAL: 10, MOX: 10, LCK: 10 }, characterClass: null }
- state.inventory: { items: [], relics: [], currency: 0, pendingDraft: null }
- state.world (alias state.level): { distance: 0, speed: 0, cameraX: 0, cameraY: 0, cameraShake: 0, biome: 'DEFAULT', entities: [], obstacles: [], gates: [], particles: [] }
- state.keys: { up, down, left, right, jump, action, map, digit1, digit2, digit3, digit4 }
- state.pointer: { x, y, clicked }
- Events: engine.on("EVENT_NAME", (payload, state) => {}) and engine.emit("EVENT_NAME", payload)

UNIVERSAL STUDIO INVARIANTS (ALL GENRES):
- CONTEXT-AWARE SCREEN SHAKE & STEADY HUD LAW: Apply `cameraShake` translations ONLY inside `ctx.save()...ctx.restore()` around world-space playfield rendering. Always call `ctx.setTransform(1,0,0,1,0,0)` before drawing HUD overlays so UI text never shakes or clips past `x = 800`. Keep `ctx.save()` and `ctx.restore()` strictly balanced and set `ctx.textAlign = 'left'` inside `render()`.
- SINGLE-OWNER CONTROL MUTATION LAW: Only Milestone `v0.1.0` may own primary movement/input state transitions, and only Milestone `v0.2.0` may bind `[SHIFT/E]` (`state.keys.action`) specials. Later milestones (`v0.3.0+`) MUST NOT add competing velocity impulses (`player.vx += ...`) or steal primary movement keys!
- MENU SCENE ISOLATION & MODAL LOCKING: Always begin `update(dt, state)` and `render(ctx, state)` in `v0.3.0+` gameplay/hazard modules with `if (state.paused) return;` (unless that module owns the active modal). NEVER open a modal if `state.paused === true` is already locked by another milestone; always set `state.paused = true` while a modal is open and restore `state.paused = false` on dismissal.
- ADDITIVE PLUGIN SAFETY: Never wipe the full canvas with an opaque non-modal `fillRect` in `v0.2.0+` plugins, and never re-initialize core world arrays created by `v0.1.0`.
- HUD NUMBER FORMATTING: Always format HUD scores as integers (`Math.floor(state.score)`) and multipliers to at most 1 decimal place (`combo.toFixed(1)`).
- DIEGETIC WORLD MECHANICS, COORDINATE CONSISTENCY & JUICE: Prefer visual world-space feedback over static text boxes; match `v0.1.0`'s coordinate space before spawning entities; use particle bursts, de-collided `state.world.floatingTexts`, and subtle `state.world.cameraShake` impulses on heavy impacts.
- CRITICAL CODE RULES:
  1. Keep code concise (<120 lines), modular, and 100% self-contained. For large item/relic/entity databases (50-100+ entries), use compact tuple arrays or combinatorial generators (<25 lines).
  2. Always initialize any custom arrays/objects on `state` inside `init(state)` before reading them in `update` or `render`.
  3. Output ONLY valid, raw JavaScript code. No markdown fences, no prose.
"""

# Backward-compatible export alias (universal baseline; archetype rules are appended dynamically)
MICROKERNEL_CONTRACT = UNIVERSAL_MICROKERNEL_CONTRACT


def build_microkernel_contract(archetype_id: Optional[str] = None) -> str:
    """Combines universal microkernel invariants with the resolved genre archetype pack."""
    pack = load_archetype(archetype_id or DEFAULT_ARCHETYPE_ID)
    return UNIVERSAL_MICROKERNEL_CONTRACT.strip() + "\n\n" + format_archetype_contract(pack)


class CodebaseEngineerAgent:
    def __init__(self, workspace_root: Optional[Path] = None, memory: Optional[StudioRetrospectiveMemory] = None):
        self.workspace_root = Path(workspace_root) if workspace_root else _WORKSPACE_ROOT
        self.memory = memory or StudioRetrospectiveMemory(workspace_root=self.workspace_root)
        self.node_bin = shutil.which("node")
        self.applied_rfcs_file = self.workspace_root / "build" / "staging" / "applied_rfcs.json"
        self.applied_rfcs_file.parent.mkdir(parents=True, exist_ok=True)
        self.gateway = LLMGateway(workspace_root=self.workspace_root)

    def _get_applied_rfcs(self) -> List[str]:
        if self.applied_rfcs_file.exists():
            try:
                return json.loads(self.applied_rfcs_file.read_text(encoding="utf-8"))
            except Exception:
                return []
        return []

    def _mark_rfcs_applied(self, rfc_ids: List[str]) -> None:
        applied = self._get_applied_rfcs()
        for rfc_id in rfc_ids:
            if rfc_id not in applied:
                applied.append(rfc_id)
        self.applied_rfcs_file.write_text(json.dumps(applied, indent=2), encoding="utf-8")

    def resolve_active_archetype(self, gdd_content: Optional[str] = None) -> str:
        """
        Resolves the active genre archetype ID dynamically:
        1. Explicit `gdd_content` argument (used by tests or direct invocations).
        2. Recorded `archetype` in `projects/active_project.json` when its `gdd_hash` matches
           `projects/inbox/GDD.md` (or when no `GDD.md` is present).
        3. Fallback inference directly from `projects/inbox/GDD.md` (handles pre-v10.5
           `active_project.json` lacking an `archetype` key as well as hot-swapped GDDs).
        4. Fallback to `generic_canvas` if neither yields a genre signal.
        """
        if gdd_content is not None:
            return infer_archetype(gdd_content)

        known = set(list_archetypes())
        planner = BlueprintPlanner(workspace_root=self.workspace_root)
        active_file = self.workspace_root / "projects" / "active_project.json"
        gdd_path = self.workspace_root / "projects" / "inbox" / "GDD.md"

        active_meta: Dict[str, Any] = {}
        if active_file.exists():
            try:
                active_meta = json.loads(active_file.read_text(encoding="utf-8"))
            except Exception:
                active_meta = {}

        if gdd_path.exists():
            gdd_text = gdd_path.read_text(encoding="utf-8")
            gdd_hash = planner.compute_gdd_hash(gdd_text)
            recorded = active_meta.get("archetype")
            if recorded in known and active_meta.get("gdd_hash") == gdd_hash:
                return str(recorded)
            return infer_archetype(
                gdd_text,
                genre=str(active_meta.get("genre", "")) if active_meta.get("gdd_hash") == gdd_hash else "",
                title=str(active_meta.get("title", "")) if active_meta.get("gdd_hash") == gdd_hash else "",
            )

        recorded = active_meta.get("archetype")
        if recorded in known:
            return str(recorded)
        if active_meta.get("genre") or active_meta.get("title"):
            return infer_archetype(
                genre=str(active_meta.get("genre", "")),
                title=str(active_meta.get("title", "")),
            )
        return DEFAULT_ARCHETYPE_ID

    def get_microkernel_contract(
        self,
        archetype_id: Optional[str] = None,
        gdd_content: Optional[str] = None,
    ) -> str:
        """Builds the full microkernel + active genre archetype prompt contract."""
        resolved_id = archetype_id or self.resolve_active_archetype(gdd_content=gdd_content)
        return build_microkernel_contract(resolved_id)

    def _extract_v1_blackboard_schema(self, include_extensions: bool = True) -> str:
        """
        Studio v11.5: Compiles `milestone_v0_1_0.js` (and optional additive property
        extensions from subsequent milestone plugins) via the deterministic pure-Python
        JS State-Tree AST Compiler into a typed TypeScript `state.d.ts` contract.
        """
        return compile_workspace_state_contract(
            self.workspace_root,
            include_extensions=include_extensions,
        )

    def _extract_prior_modules_summary(self) -> str:
        """
        Builds a token-bounded context of existing milestone plugins:
        Includes v0.1.0 base code + compact interface digests of subsequent milestones.
        """
        js_dir = self.workspace_root / "web_client" / "js"
        if not js_dir.exists():
            return "No prior milestone modules registered yet (Foundational v0.1.0 milestone)."
        files = sorted(js_dir.glob("*.js"))
        if not files:
            return "No prior milestone modules registered yet."

        summaries = []
        for idx, f in enumerate(files):
            content = f.read_text(encoding="utf-8")
            if idx == 0 or idx == len(files) - 1:
                # Include source for base v0.1.0 and the immediately preceding milestone
                summaries.append(f"// --- LOADED MODULE: {f.name} ---\n{content[:2500]}")
            else:
                mods = re.findall(r'registerModule\(\s*["\']([^"\']+)["\']', content)
                events = list(set(re.findall(r'engine\.(?:on|emit)\(\s*["\']([^"\']+)["\']', content)))
                props = sorted(list(set(re.findall(r'state\.[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)?', content))))[:20]
                summaries.append(f"// --- DIGEST OF {f.name}: Modules={mods}, Events={events}, StateProps={props} ---")
        return "\n\n".join(summaries)

    def implement_approved_rfcs(
        self,
        review_results: Optional[List[Any]] = None,
        active_version: Optional[str] = None,
        auto_commit: bool = False,
    ) -> int:
        approved_dir = self.workspace_root / "build" / "rfcs" / "approved"
        if not approved_dir.exists():
            return 0

        applied_rfcs = self._get_applied_rfcs()
        pending_rfc_data: List[Dict[str, Any]] = []
        already_applied_count = 0

        for f in sorted(approved_dir.glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                tag = data.get("milestone_tag") or data.get("target_milestone") or data.get("milestone_target")
                if active_version and tag != active_version:
                    continue
                rfc_id = data.get("rfc_id", f.stem)
                if rfc_id in applied_rfcs:
                    already_applied_count += 1
                    continue
                pending_rfc_data.append(data)
            except Exception as e:
                logger.warning(f"Could not read approved RFC {f.name}: {e}")

        if not pending_rfc_data:
            return already_applied_count

        milestone_ver = active_version or pending_rfc_data[0].get("milestone_tag", "v0.1.0")
        rfc_ids = [r.get("rfc_id", "RFC") for r in pending_rfc_data]

        logger.info(
            f"[CodebaseEngineer] Batch-synthesizing {len(pending_rfc_data)} approved RFCs for Milestone {milestone_ver} in 1 cohesive LLM call..."
        )

        if self._synthesize_cohesive_milestone_plugin(milestone_ver, pending_rfc_data):
            self._mark_rfcs_applied(rfc_ids)
            if auto_commit:
                # Studio v11.5: Optional standalone commit path; full sprints defer to
                # Phase 6 `ReleasePackager.commit_sprint_workspace()` to prevent split-brain commits.
                self._git_commit("web_client/", f"auto(studio): implement Milestone {milestone_ver} ({len(rfc_ids)} RFCs)")
            return already_applied_count + len(pending_rfc_data)

        return already_applied_count

    def _sanitize_code(self, raw_text: str) -> str:
        text = raw_text.strip()
        match = re.search(r"```(?:javascript|js)?\s*\n(.*?)\n```", text, re.DOTALL)
        if match:
            text = match.group(1).strip()
        else:
            lines = [line for line in text.splitlines() if not line.strip().startswith("```")]
            text = "\n".join(lines).strip()
        # Automatically guard dotted `.push(` calls against undefined arrays
        text = re.sub(
            r"(?<![a-zA-Z0-9_$\.\(\)])([a-zA-Z_$][a-zA-Z0-9_$]*(?:\.[a-zA-Z_$][a-zA-Z0-9_$]*)+)\.push\(",
            lambda m: f"({m.group(1)} || ({m.group(1)} = [])).push(",
            text
        )
        return text

    def _apply_post_synthesis_healers(self, plugin_filename: str, js_code: str) -> Tuple[str, List[str]]:
        """
        Applies deterministic zero-token post-synthesis healing passes before sandbox verification
        and disk write:
          1. StudioSelfHealer (v7.0): strips fullscreen non-modal wipes, cameraY hijacks, platform resets.
          2. PlaytestInspector (v9.0): isolates echo/afterimage runner draws and relocates occluded HUD banners.
        """
        healed_code, v7_repairs = StudioSelfHealer.heal_plugin_code(plugin_filename, js_code)
        inspector = PlaytestInspector(self.workspace_root)
        healed_code, v9_repairs = inspector.heal_plugin_code(healed_code, plugin_filename)
        all_repairs = [f"v7:{r}" for r in v7_repairs] + [f"v9:{r}" for r in v9_repairs]
        if all_repairs:
            logger.info(
                f"[Post-Synthesis Healer] {plugin_filename} applied {len(all_repairs)} repair(s): {all_repairs}"
            )
        return healed_code, all_repairs

    def _verify_full_stack_in_sandbox(self, candidate_file: Path, candidate_code: str) -> Tuple[bool, str]:
        """
        Executes the actual web_client/index.html microkernel + all prior plugins + candidate_code
        and asserts 0 uncaught exceptions AND 0 isolated faults in window.__STUDIO_ERRORS__.
        """
        from tools.validate_webapp import run_headless_microkernel_audit
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as cand_tf:
            cand_tf.write(candidate_code)
            cand_path = cand_tf.name
        try:
            passed, msg = run_headless_microkernel_audit(extra_plugin_path=cand_path)
            if not passed:
                logger.warning(f"[SandboxGuard] Candidate failed real-microkernel audit:\n{msg}")
            return passed, msg
        finally:
            if os.path.exists(cand_path):
                os.unlink(cand_path)

    def _synthesize_cohesive_milestone_plugin(self, milestone_ver: str, rfcs: List[Dict[str, Any]]) -> bool:
        js_dir = self.workspace_root / "web_client" / "js"
        js_dir.mkdir(parents=True, exist_ok=True)
        safe_ver = re.sub(r"[^a-zA-Z0-9_]", "_", milestone_ver)
        plugin_filename = f"milestone_{safe_ver}.js"
        plugin_path = js_dir / plugin_filename

        prior_summary = self._extract_v1_blackboard_schema() + "\n\n" + AestheticCritiqueEngine(self.workspace_root).format_prompt_directive() + "\n\n" + self._extract_prior_modules_summary()
        gdd_path = self.workspace_root / "projects" / "inbox" / "GDD.md"
        gdd_excerpt = gdd_path.read_text(encoding="utf-8")[:1500] if gdd_path.exists() else ""

        specs_block = []
        for r in rfcs:
            disc = r.get("discipline", "Systems")
            title = r.get("title", "")
            spec = r.get("technical_specification") or r.get("payload_diff", {}).get("technical_specification", "")
            specs_block.append(f"### [{disc}] {title}\n{spec}")
        combined_specs = "\n\n".join(specs_block)

        eng_card = self.memory.get_training_directive("Codebase_Engineer") if hasattr(self.memory, "get_training_directive") else ""
        active_archetype = self.resolve_active_archetype()
        logger.info(f"[CodebaseEngineer] Active genre archetype contract: '{active_archetype}'")
        dynamic_contract = self.get_microkernel_contract(archetype_id=active_archetype)
        system_prompt = (
            eng_card + "\n\nYou are the Lead Systems & Gameplay Integration Architect in an autonomous game studio.\n"
            "Synthesize a single, concise, cohesive, bug-free JavaScript plugin file implementing all deliverables for the active milestone.\n\n"
            + dynamic_contract
        )

        user_prompt = f"""ACTIVE MILESTONE: {milestone_ver}

GAME OVERVIEW EXCERPT:
{gdd_excerpt}

EXISTING WORKSPACE MODULES (ALREADY LOADED):
{prior_summary}

DELIVERABLE SPECIFICATIONS TO IMPLEMENT IN THIS MILESTONE:
{combined_specs}

Write the complete JavaScript code for `web_client/js/{plugin_filename}` using `window.StudioEngine.registerModule(...)`."""

        js_code = self._sanitize_code(self.gateway.complete(system_prompt, user_prompt, temperature=0.1))
        if not js_code or "registerModule" not in js_code:
            logger.error(f"[CodebaseEngineer] Invalid or truncated module code returned for {milestone_ver}.")
            return False

        js_code, _ = self._apply_post_synthesis_healers(plugin_filename, js_code)
        passed, err_trace = self._verify_full_stack_in_sandbox(plugin_path, js_code)
        if not passed:
            logger.info(f"[Self-Healer] Attempting 1-pass autonomous repair for {plugin_filename}...")
            repair_prompt = (
                f"Your previous JavaScript module for {milestone_ver} failed headless microkernel audit:\n"
                f"{err_trace}\n\n"
                f"BROKEN CODE:\n{js_code}\n\n"
                "Fix the bug and output ONLY the corrected, complete raw JavaScript module."
            )
            js_code = self._sanitize_code(self.gateway.complete(system_prompt, repair_prompt, temperature=0.1))
            js_code, _ = self._apply_post_synthesis_healers(plugin_filename, js_code)
            passed, err_trace = self._verify_full_stack_in_sandbox(plugin_path, js_code)
            if not passed:
                logger.error(f"[CodebaseEngineer] Self-healing failed for {plugin_filename}. Aborting commit.")
                return False

        header = f"// Cohesive Milestone Plugin: {milestone_ver}\n"
        plugin_path.write_text(header + js_code + "\n", encoding="utf-8")
        logger.info(f"[CodebaseEngineer] Verified & wrote cohesive milestone plugin: web_client/js/{plugin_filename}")

        index_path = self.workspace_root / "web_client" / "index.html"
        if index_path.exists():
            html = index_path.read_text(encoding="utf-8")
            script_tag = f'  <script src="js/{plugin_filename}"></script>'
            if script_tag not in html and "</body>" in html:
                html = html.replace("</body>", f"{script_tag}\n</body>")
                index_path.write_text(html, encoding="utf-8")
                logger.info(f"[CodebaseEngineer] Attached {plugin_filename} to web_client/index.html")

        return True

    def _git_commit(self, relative_path: str, message: str) -> bool:
        """
        Safe single-path Git commit helper. Verifies `self.workspace_root` is an actual Git
        repository root, respects `.gitignore`, and no-ops cleanly if nothing changed.
        """
        try:
            top = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=self.workspace_root,
                capture_output=True,
                text=True,
                check=False,
            )
            if top.returncode != 0 or not top.stdout.strip():
                return False
            if Path(top.stdout.strip()).resolve() != self.workspace_root.resolve():
                return False

            rel = relative_path.strip().lstrip("./").rstrip("/")
            if not rel:
                return False

            ignored = subprocess.run(
                ["git", "check-ignore", "-q", "--", rel],
                cwd=self.workspace_root,
                capture_output=True,
                check=False,
            )
            if ignored.returncode == 0:
                return False

            subprocess.run(["git", "add", "--", rel], cwd=self.workspace_root, check=False, capture_output=True)
            diff = subprocess.run(
                ["git", "diff", "--cached", "--name-only"],
                cwd=self.workspace_root,
                capture_output=True,
                text=True,
                check=False,
            )
            if not diff.stdout.strip():
                return False

            res = subprocess.run(
                ["git", "commit", "-m", message],
                cwd=self.workspace_root,
                check=False,
                capture_output=True,
                text=True,
            )
            if res.returncode == 0:
                logger.info(f"[Git] Committed: {message}")
                return True
            return False
        except (FileNotFoundError, OSError):
            return False
