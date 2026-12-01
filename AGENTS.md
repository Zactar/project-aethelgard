# Project Aethelgard — Repository Engineering & Agent Guardrails (`GEMINI.md`)

**Canonical Strategic Documentation (Google Drive):** [Project Aethelgard — Master Reference](https://docs.google.com/document/d/1BNBpvHlKJgORLwZsl2TAP5wl9cLA56UhXxnfzoDuLbw/edit)
**Architecture:** Autonomous 9-role LLM virtual game development studio (`services/agent_runtime/src/`) + additive HTML5 2D Canvas microkernel (`web_client/index_template.html`) running on `gemini-flash-latest` (`thinkingBudget: 0`).

---

## 1. Core Operating Heuristic: Studio-First & Zero-Touch Game Code
- **Dynamic GDD Derivation:** All game mechanics, milestones, color palettes, and visual rules MUST be derived autonomously from `projects/inbox/GDD.md`. Never hardcode game-specific rules, palettes, or physics permanently into Python studio modules.
- **Zero-Touch Generated Game Files:** Do NOT manually hand-patch generated plugins (`web_client/js/milestone_*.js`). When a game exhibits a bug or visual regression, upgrade the studio's internal engines (`studio_self_healer.py`, `aesthetic_critique_engine.py`, `playtest_inspector.py`, `web_client/index_template.html`, or agent prompts) so the studio heals the game autonomously.
- **Meta-Architect Scope:** Engineering work in this repo targets the virtual studio platform—orchestration, asset pipelines, static/headless QA (`tools/validate_webapp.py`), Git hygiene, and CI—not hand-building whatever benchmark game is currently active.

---

## 2. Hard Runtime & Environment Constraints
- **Pure-Python Devcontainer (NO `node` Binary):** The Linux container runs Python 3 with **no `node`, `npm`, or `npx` installed**. Never invoke Node CLI tools in `tools/validate_webapp.py` or studio scripts unless bundled as a self-contained Python wheel (planned for Studio v9.5).
- **Live Services (`aethelgard start`):**
  - ChromaDB Vector Bus: Port `8000` (`build/chroma/`)
  - WebSocket IPC Server: Port `8765`
  - Web Client HTTP Server: Port `3000` (`web_client/`)
- **Dynamic Repo-Root Paths Only:** Never hardcode `Path("/workspaces/project-aethelgard")` in `tools/` or `services/`. Always resolve dynamically via `Path(__file__).resolve().parents[N]` so GitHub Actions (`$GITHUB_WORKSPACE`) matches local devcontainers.

---

## 3. Strict Schema, Cost & Microkernel Invariants
- **`DeliverableStatus` Enum (`schemas/studio_contracts.py`):** Strictly `'PENDING' | 'IN_PROGRESS' | 'VERIFIED'`. **NEVER** write `"COMPLETED"` into `build/roadmap/studio_roadmap.json`.
- **9 Active `DisciplineType` Roles:** `Executive_Producer`, `Systems`, `Gameplay`, `Level`, `Aesthetics` (horizontal co-signer), `UI_UX` (horizontal co-signer), `Client`, `Narrative`, `Codebase_Engineer`.
- **2-Call Batched Cost Discipline (`llm_gateway.py`):**
  - Use `gemini-flash-latest` with `thinkingBudget: 0` (`+0` thought tokens).
  - Keep sprints to **2 LLM calls** (1 call for all 3 RFCs in `autonomous_authoring.py`; 1 call for `milestone_vX_Y_Z.js` in `codebase_engineer.py`), plus 1 Horizon Planner call post-`v0.5.0`.
  - Respect the `$1.00 USD` global hard-cap watchdog in `llm_gateway.py` and keep `projects/studio_skill_cards.json` directives compressed (~45 words/role).
- **Microkernel & Rendering Laws (`web_client/index_template.html`):**
  - Additive plugins only (`milestone_vX_Y_Z.js`); never wipe the full canvas with non-modal `fillRect`.
  - Preserve `_smartCtx` Dual-Canvas Modal Z-Compositor (`globalAlpha = 1.0` on `_modalCanvas`), balanced `ctx.save()`/`ctx.restore()`, clamped `cameraY` (`[-45, 45]`), and clamped delta-time.
  - Preserve shared reference array aliases on `state.world`: `lasers === bullets === projectiles`, `asteroids === rocks === obstacles === hazards`, `loot === items === drops`, and bidirectional `health <-> shields` sync.
  - Isolate afterimage/echo draws (`opts.isAfterimage || ctx.globalAlpha < 0.85` skips Verlet cloth mutation; `maxSegLen = 5.5` in local coordinates) and keep 100% of HUD text inside designated ribbon or `2.35:1` letterbox bars (`y: 0..48` or `y: 552..600`).

---

## 4. Verification & Full-Workspace Git Hygiene
- **Mandatory Pre-Commit Checks:**
  ```bash
  python3 tools/validate_webapp.py
  aethelgard roadmap --audit
  aethelgard budget

