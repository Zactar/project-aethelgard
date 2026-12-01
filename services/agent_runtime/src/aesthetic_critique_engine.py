"""
Project Aethelgard: Closed-Loop Aesthetic & UI/UX Critique Engine (v8.0 + Studio v11.0)
Evaluates existing game visuals, procedural asset usage, depth composition, and UI/UX
ergonomics across `web_client/js/*.js` against `projects/aesthetic_target.json`.
Studio v11.0 adds a milestone-gated Multimodal Visual Critique Loop using low-res
headless gameplay screenshots + `gemini-flash-latest` (`thinkingBudget: 0`) with
graceful `$0.00` static fallback and active `project_id` isolation.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

logger = logging.getLogger("Studio.AestheticCritique")
logger.propagate = False
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

VISUAL_CRITIQUE_DIMENSIONS: Tuple[Tuple[str, str], ...] = (
    ("silhouette_contrast", "Silhouette & Figure-Ground Contrast"),
    ("secondary_prop_craft", "Secondary Prop & Environment Craft"),
    ("hud_legibility_safe_bands", "HUD Legibility & Safe-Band Compliance"),
    ("entity_pose_surface_alignment", "Entity/Afterimage Pose & Surface Alignment"),
)


def _clamp_score(value: Any, default: int = 50) -> int:
    try:
        return max(0, min(100, int(round(float(value)))))
    except Exception:
        return default


class AestheticCritiqueEngine:
    """Audits active milestone rendering code and live rendered frames for visual/UX refinements."""

    def __init__(self, workspace_root: Path = Path(__file__).resolve().parents[3]) -> None:
        self.workspace_root = Path(workspace_root)
        self.js_dir = self.workspace_root / "web_client" / "js"
        self.target_path = self.workspace_root / "projects" / "aesthetic_target.json"
        self.active_project_path = self.workspace_root / "projects" / "active_project.json"
        self.staging_dir = self.workspace_root / "build" / "staging"
        self.visual_critique_latest_path = self.staging_dir / "visual_critique_latest.json"

    def _resolve_active_project_id(self) -> str:
        """Resolves the active project_id from projects/active_project.json (or aesthetic_target.json)."""
        if self.active_project_path.exists():
            try:
                data = json.loads(self.active_project_path.read_text(encoding="utf-8"))
                pid = str(data.get("project_id") or "").strip()
                if pid:
                    return pid
            except Exception:
                pass
        if self.target_path.exists():
            try:
                tdata = json.loads(self.target_path.read_text(encoding="utf-8"))
                title = str(tdata.get("project_title") or "").strip()
                if title:
                    return re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
            except Exception:
                pass
        return ""

    def _resolve_active_archetype(self, archetype: Optional[str] = None) -> str:
        if archetype:
            return str(archetype).strip()
        try:
            from services.agent_runtime.src.archetypes import resolve_workspace_archetype

            return resolve_workspace_archetype(self.workspace_root)
        except Exception:
            if self.active_project_path.exists():
                try:
                    data = json.loads(self.active_project_path.read_text(encoding="utf-8"))
                    if data.get("archetype"):
                        return str(data["archetype"]).strip()
                except Exception:
                    pass
            return "generic_canvas"

    def _load_aesthetic_target(self) -> Dict[str, Any]:
        if self.target_path.exists():
            try:
                data = json.loads(self.target_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return {
            "visual_paradigm": "ACTIVE_GDD_VISUAL_TARGET",
            "ui_ux_laws": [
                "Keep HUD legible and clear of the active playfield focal area.",
                "Maintain strong silhouette separation between playable entities, props, and background.",
            ],
        }

    def _load_matching_aesthetic_target(self) -> Optional[Dict[str, Any]]:
        """
        Loads `projects/aesthetic_target.json` only when it matches the active project
        (preventing a stale prior game's palette from leaking into a new project's prompts).
        """
        if not self.target_path.exists():
            return None
        try:
            data = json.loads(self.target_path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not isinstance(data, dict):
            return None

        active_pid = self._resolve_active_project_id()
        target_pid = str(data.get("project_id") or "").strip()
        if not target_pid and data.get("project_title"):
            target_pid = re.sub(r"[^a-z0-9]+", "_", str(data["project_title"]).lower()).strip("_")
        if active_pid and target_pid and target_pid != active_pid:
            return None
        return data

    @staticmethod
    def should_trigger_visual_critique(
        milestone_version: Optional[str],
        force: bool = False,
    ) -> Tuple[bool, str]:
        """
        Studio v11.0 milestone trigger gate:
        - Triggers on v0.3.0, v0.5.0, and every 2nd milestone thereafter (v0.7.0, v0.9.0, ...).
        - For major >= 1, triggers on every 2nd minor (v1.0.0, v1.2.0, ...).
        - `force=True` bypasses the cadence gate for on-demand reviews.
        """
        if force:
            return True, "Forced on-demand visual critique (force=True)."
        if not milestone_version:
            return False, "No milestone version provided for visual critique gate."
        match = re.search(r"v?(\d+)\.(\d+)\.(\d+)", str(milestone_version).strip())
        if not match:
            return False, f"Unparseable milestone version '{milestone_version}'."
        major, minor, _patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if major == 0:
            if minor >= 3 and (minor % 2 == 1):
                return True, f"Milestone {milestone_version} qualifies for Studio v11.0 visual critique."
            return (
                False,
                f"Milestone {milestone_version} skipped (visual critique cadence: v0.3.0, v0.5.0, and every 2nd milestone thereafter).",
            )
        if minor % 2 == 0:
            return True, f"Milestone {milestone_version} qualifies for Studio v11.0 visual critique."
        return (
            False,
            f"Milestone {milestone_version} skipped (visual critique cadence: every 2nd minor milestone).",
        )

    def evaluate_current_build(self, archetype: Optional[str] = None) -> Dict[str, Any]:
        plugins = sorted(self.js_dir.glob("*.js")) if self.js_dir.exists() else []
        combined_code = "\n".join(p.read_text(encoding="utf-8") for p in plugins)
        active_archetype = self._resolve_active_archetype(archetype)
        is_platformer = active_archetype == "platformer"

        if is_platformer:
            poly_calls = len(re.findall(r"(?:drawChahiPolygon|drawAnatomicalLimb|drawBrutalistStructure|drawTrussViaduct|drawBiomechanicalStrider|lineTo\()", combined_code))
        else:
            poly_calls = len(re.findall(r"(?:drawChahiPolygon|lineTo\(|arc\(|ellipse\(|quadraticCurveTo\(|bezierCurveTo\(|roundRect\()", combined_code))
        box_calls = len(re.findall(r"(?:fillRect|strokeRect)\(", combined_code))
        grad_calls = len(re.findall(r"(?:createLinearGradient|createRadialGradient)\(", combined_code))
        has_fg_parallax = "drawForegroundSilhouettePass" in combined_code
        has_anatomical_rig = "drawArticulatedRunner" in combined_code

        # Compute 0-100 Visual Fidelity Score
        poly_ratio = poly_calls / max(1, poly_calls + box_calls)
        if is_platformer:
            score = 45
            if has_anatomical_rig:
                score += 18
            if has_fg_parallax:
                score += 12
            score += min(15, int(poly_ratio * 25))
            score += min(10, grad_calls * 2)
        else:
            score = 55
            score += min(25, int(poly_ratio * 35))
            score += min(20, grad_calls * 4)
        score = min(100, score)

        critiques: List[str] = []
        if box_calls > poly_calls:
            if is_platformer:
                critiques.append(
                    f"Primitive Box Over-Reliance ({box_calls} rect calls vs {poly_calls} polygon ops): "
                    "Replace hollow strokeRect/fillRect obstacles with `engine.Assets.drawChahiPolygon(ctx, pts, fill, rim, rimW)` "
                    "or `engine.Assets.drawTrussViaduct(ctx, sx, y, w, h, triggered)`."
                )
            else:
                critiques.append(
                    f"Primitive Box Over-Reliance ({box_calls} rect calls vs {poly_calls} vector/polygon ops): "
                    "Prefer sculpted Canvas 2D paths (`beginPath`/`lineTo`/`arc`/`roundRect`) or "
                    "`engine.Assets.drawChahiPolygon(ctx, pts, fill, rim, rimW)` over flat rectangles."
                )
        if is_platformer and not has_fg_parallax:
            critiques.append(
                "Missing Foreground Parallax Depth Plane: Add `engine.Assets.drawForegroundSilhouettePass(ctx, state.world.cameraX)` "
                "(ALWAYS pass `ctx` as arg #1) to frame the widescreen viewport with foreground silhouettes."
            )
        if grad_calls < 3:
            critiques.append(
                "Flat Lighting Gradients: Increase atmospheric depth using multi-stop linear/radial gradients and crisp rim highlights."
            )
        if not critiques:
            if is_platformer:
                critiques.append(
                    "High Polygon & Skeletal Cohesion Achieved: Focus next sprint on environmental reflection shaders, "
                    "secondary particle physics, and seamless dimensional morph transitions."
                )
            else:
                critiques.append(
                    "Strong Vector & Lighting Cohesion Achieved: Focus next sprint on tactile hover/selection feedback, "
                    "ambient motion polish, and honoring the active GDD color palette."
                )

        return {
            "archetype": active_archetype,
            "fidelity_score": score,
            "polygon_ops": poly_calls,
            "primitive_rect_ops": box_calls,
            "gradient_shaders": grad_calls,
            "has_5_plane_parallax": has_fg_parallax if is_platformer else None,
            "critiques": critiques,
        }

    def _build_static_fallback_report(
        self,
        milestone_version: str,
        project_id: str,
        static_eval: Dict[str, Any],
        reason: str,
        screenshot_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        return {
            "schema_version": "11.0",
            "mode": "static_fallback",
            "triggered": True,
            "milestone_version": milestone_version,
            "project_id": project_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "screenshot_path": str(screenshot_path) if screenshot_path else None,
            "fallback_reason": reason,
            "overall_score": static_eval["fidelity_score"],
            "dimensions": {
                key: {"score": static_eval["fidelity_score"], "finding": f"Static heuristic baseline ({reason})."}
                for key, _label in VISUAL_CRITIQUE_DIMENSIONS
            },
            "summary": f"Static heuristic fallback for {milestone_version}: {reason}",
            "directives": list(static_eval.get("critiques") or [])[:4],
            "static_baseline": static_eval,
            "llm_spend_usd": 0.0,
        }

    def _build_multimodal_prompts(
        self,
        milestone_version: str,
        aesthetic_target: Dict[str, Any],
        static_eval: Dict[str, Any],
    ) -> Tuple[str, str]:
        system_prompt = (
            "You are the joint Aesthetics Director and UI_UX Director of an autonomous 2D game studio.\n"
            "Inspect the attached live gameplay screenshot against the active project's aesthetic_target.json.\n"
            "Evaluate visual craft honestly and concretely — call out schematic/primitive rectangles vs hero assets, "
            "figure-ground silhouette separation, HUD legibility/safe-band violations, and entity/afterimage pose or "
            "ground/surface alignment issues. Respond ONLY with a compact, valid JSON object."
        )
        target_json = json.dumps(aesthetic_target, indent=2)[:2400]
        user_prompt = (
            f"MILESTONE: {milestone_version}\n\n"
            f"ACTIVE AESTHETIC TARGET (projects/aesthetic_target.json):\n{target_json}\n\n"
            f"STATIC CODE TELEMETRY:\n"
            f"- fidelity_score={static_eval['fidelity_score']}/100, polygon_ops={static_eval['polygon_ops']}, "
            f"primitive_rect_ops={static_eval['primitive_rect_ops']}, gradient_shaders={static_eval['gradient_shaders']}\n\n"
            "Inspect the screenshot and return ONLY a valid JSON object matching this exact schema:\n"
            "{\n"
            '  "overall_score": 0,\n'
            '  "dimensions": {\n'
            '    "silhouette_contrast": {"score": 0, "finding": "<=25 words"},\n'
            '    "secondary_prop_craft": {"score": 0, "finding": "<=25 words"},\n'
            '    "hud_legibility_safe_bands": {"score": 0, "finding": "<=25 words"},\n'
            '    "entity_pose_surface_alignment": {"score": 0, "finding": "<=25 words"}\n'
            "  },\n"
            '  "summary": "1-2 sentence joint Aesthetics + UI_UX visual verdict.",\n'
            '  "directives": [\n'
            '    "2 to 4 concise, actionable visual/UI directives for the next sprint (<=25 words each)."\n'
            "  ]\n"
            "}"
        )
        return system_prompt, user_prompt

    def _parse_visual_critique_json(self, raw_text: str, static_eval: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not raw_text or not raw_text.strip():
            return None
        parsed: Optional[Dict[str, Any]] = None
        try:
            parsed = json.loads(raw_text)
        except Exception:
            match = re.search(r"\{.*\}", raw_text, re.DOTALL)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                except Exception:
                    return None
        if not isinstance(parsed, dict):
            return None

        raw_dims = parsed.get("dimensions") if isinstance(parsed.get("dimensions"), dict) else {}
        norm_dims: Dict[str, Dict[str, Any]] = {}
        dim_scores: List[int] = []
        for key, label in VISUAL_CRITIQUE_DIMENSIONS:
            entry = raw_dims.get(key) if isinstance(raw_dims.get(key), dict) else {}
            sc = _clamp_score(entry.get("score"), default=static_eval["fidelity_score"])
            finding = str(entry.get("finding") or f"No critical defects noted for {label.lower()}.").strip()[:220]
            norm_dims[key] = {"score": sc, "finding": finding}
            dim_scores.append(sc)

        avg_dim = int(round(sum(dim_scores) / max(1, len(dim_scores))))
        overall = _clamp_score(parsed.get("overall_score"), default=avg_dim)
        summary = str(parsed.get("summary") or "Joint Aesthetics + UI_UX visual inspection completed.").strip()[:360]

        raw_directives = parsed.get("directives")
        directives: List[str] = []
        if isinstance(raw_directives, list):
            for item in raw_directives:
                text = str(item).strip()
                if text:
                    directives.append(text[:220])
        directives = directives[:4]
        if len(directives) < 2:
            for fallback_item in static_eval.get("critiques") or []:
                if fallback_item not in directives:
                    directives.append(str(fallback_item)[:220])
                if len(directives) >= 2:
                    break

        return {
            "overall_score": overall,
            "dimensions": norm_dims,
            "summary": summary,
            "directives": directives,
        }

    def run_visual_multimodal_critique(
        self,
        screenshot_path: Optional[Union[Path, str]] = None,
        milestone_version: str = "v0.3.0",
        *,
        force: bool = False,
        gateway: Optional[Any] = None,
        capture_if_missing: bool = False,
        url: str = "http://127.0.0.1:3000/index.html",
        target_frames: int = 300,
        max_width: int = 512,
    ) -> Dict[str, Any]:
        """
        Studio v11.0: Sends a low-res gameplay PNG + `projects/aesthetic_target.json` to
        `gemini-flash-latest` (`thinkingBudget: 0`) for joint Aesthetics + UI_UX critique.
        Persists `build/staging/visual_critique_latest.json` and a per-milestone snapshot
        tagged with the active `project_id`, with graceful `$0.00` static fallback.
        """
        static_eval = self.evaluate_current_build()
        active_pid = self._resolve_active_project_id()

        should_run, gate_reason = self.should_trigger_visual_critique(milestone_version, force=force)
        if not should_run:
            return {
                "schema_version": "11.0",
                "mode": "skipped",
                "triggered": False,
                "milestone_version": milestone_version,
                "project_id": active_pid,
                "reason": gate_reason,
                "overall_score": static_eval["fidelity_score"],
                "static_baseline": static_eval,
                "llm_spend_usd": 0.0,
            }

        safe_ver = re.sub(r"[^a-zA-Z0-9_]", "_", str(milestone_version or "latest"))
        resolved_png: Optional[Path] = Path(screenshot_path) if screenshot_path else None

        if (resolved_png is None or not resolved_png.exists()) and capture_if_missing:
            from tools.headless_telemetry_runner import run_headless_telemetry_gauntlet

            target_png = resolved_png or (self.staging_dir / f"visual_critique_frame_{safe_ver}.png")
            telemetry = run_headless_telemetry_gauntlet(
                url=url,
                target_frames=target_frames,
                workspace_root=self.workspace_root,
                capture_screenshot_path=target_png,
                screenshot_max_width=max_width,
            )
            if not telemetry.get("available", False):
                reason = telemetry.get("skip_reason") or "Playwright unavailable for screenshot capture."
                logger.info(f"[VisualCritique v11.0] Falling back to static scoring ($0.00): {reason}")
                return self._build_static_fallback_report(milestone_version, active_pid, static_eval, reason)
            shot = telemetry.get("screenshot") or {}
            if not shot.get("captured") or not target_png.exists():
                reason = "Headless telemetry run did not produce a valid PNG screenshot."
                logger.warning(f"[VisualCritique v11.0] Falling back to static scoring ($0.00): {reason}")
                return self._build_static_fallback_report(milestone_version, active_pid, static_eval, reason)
            resolved_png = target_png

        if resolved_png is None or not resolved_png.exists():
            reason = f"Screenshot file not found ({resolved_png or 'none provided'})."
            logger.info(f"[VisualCritique v11.0] Falling back to static scoring ($0.00): {reason}")
            return self._build_static_fallback_report(milestone_version, active_pid, static_eval, reason, resolved_png)

        image_bytes = resolved_png.read_bytes()
        if len(image_bytes) < 24 or not image_bytes.startswith(PNG_SIGNATURE):
            reason = f"Invalid PNG image at {resolved_png}."
            logger.warning(f"[VisualCritique v11.0] Falling back to static scoring ($0.00): {reason}")
            return self._build_static_fallback_report(milestone_version, active_pid, static_eval, reason, resolved_png)

        if gateway is None:
            from services.agent_runtime.src.llm_gateway import LLMGateway

            gw = LLMGateway(workspace_root=self.workspace_root)
        else:
            gw = gateway

        if not gw.is_live():
            reason = "GEMINI_API_KEY not configured (mock fallback mode)."
            logger.info(f"[VisualCritique v11.0] Falling back to static scoring ($0.00): {reason}")
            return self._build_static_fallback_report(milestone_version, active_pid, static_eval, reason, resolved_png)

        aesthetic_target = self._load_aesthetic_target()
        system_prompt, user_prompt = self._build_multimodal_prompts(milestone_version, aesthetic_target, static_eval)

        spend_before = float(gw._load_ledger().get("total_spend_usd", 0.0)) if hasattr(gw, "_load_ledger") else 0.0
        if hasattr(gw, "complete_multimodal"):
            raw = gw.complete_multimodal(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                image_bytes=image_bytes,
                image_mime_type="image/png",
                temperature=0.1,
                response_mime_type="application/json",
            )
        else:
            raw = gw.complete(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,
                image_bytes=image_bytes,
                image_mime_type="image/png",
                response_mime_type="application/json",
            )
        spend_after = float(gw._load_ledger().get("total_spend_usd", 0.0)) if hasattr(gw, "_load_ledger") else spend_before
        call_spend = round(max(0.0, spend_after - spend_before), 6)

        parsed = self._parse_visual_critique_json(raw, static_eval)
        if parsed is None:
            reason = "Multimodal gateway returned empty or unparseable JSON (budget cap or API error)."
            logger.warning(f"[VisualCritique v11.0] Falling back to static scoring: {reason}")
            return self._build_static_fallback_report(milestone_version, active_pid, static_eval, reason, resolved_png)

        report: Dict[str, Any] = {
            "schema_version": "11.0",
            "mode": "multimodal",
            "triggered": True,
            "milestone_version": milestone_version,
            "project_id": active_pid,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "screenshot_path": str(resolved_png),
            "overall_score": parsed["overall_score"],
            "dimensions": parsed["dimensions"],
            "summary": parsed["summary"],
            "directives": parsed["directives"],
            "static_baseline": static_eval,
            "llm_spend_usd": call_spend,
        }

        self.staging_dir.mkdir(parents=True, exist_ok=True)
        snapshot_path = self.staging_dir / f"visual_critique_{safe_ver}.json"
        serialized = json.dumps(report, indent=2)
        self.visual_critique_latest_path.write_text(serialized, encoding="utf-8")
        snapshot_path.write_text(serialized, encoding="utf-8")
        report["snapshot_path"] = str(snapshot_path)

        logger.info(
            f"[VisualCritique v11.0] {milestone_version} ({active_pid or 'default'}) scored "
            f"{report['overall_score']}/100 | {len(report['directives'])} directive(s) persisted "
            f"(Call cost: ${call_spend:.5f})."
        )
        return report

    def load_latest_visual_critique(self, *, match_active_project: bool = True) -> Optional[Dict[str, Any]]:
        """
        Loads `build/staging/visual_critique_latest.json` if present and valid.
        When `match_active_project=True`, ignores critiques tagged for a different `project_id`
        so visual directives from a prior game never bleed into a newly bootstrapped game.
        """
        if not self.visual_critique_latest_path.exists():
            return None
        try:
            data = json.loads(self.visual_critique_latest_path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not isinstance(data, dict) or data.get("mode") != "multimodal":
            return None
        if match_active_project:
            active_pid = self._resolve_active_project_id()
            report_pid = str(data.get("project_id") or "").strip()
            if active_pid and report_pid != active_pid:
                return None
            if not active_pid and report_pid:
                return None
        directives = data.get("directives")
        if not isinstance(directives, list) or not directives:
            return None
        return data

    def format_prompt_directive(self, archetype: Optional[str] = None) -> str:
        active_archetype = self._resolve_active_archetype(archetype)
        is_platformer = active_archetype == "platformer"
        report = self.evaluate_current_build(archetype=active_archetype)
        bullets = "\n".join(f"  * {c}" for c in report["critiques"])

        target_lines: List[str] = []
        target = self._load_matching_aesthetic_target()
        if target:
            paradigm = str(target.get("visual_paradigm") or "").strip()
            mood = str(target.get("lighting_mood") or "").strip()
            hud_layout = str(target.get("hud_layout") or target.get("aspect_ratio") or "").strip()
            header_bits = [b for b in (paradigm, mood, hud_layout) if b]
            if header_bits:
                target_lines.append(f"- Active Aesthetic Target: {' | '.join(header_bits)}")
            palette = target.get("approved_palette")
            if isinstance(palette, dict) and palette:
                swatch_str = ", ".join(f"{k}={v}" for k, v in list(palette.items())[:10])
                target_lines.append(f"- Approved GDD Palette (HONOR FROM v0.1.0): {swatch_str}")
            vis_dir = str(target.get("visual_direction") or "").strip()
            if vis_dir:
                target_lines.append(f"- GDD Visual Direction: {vis_dir[:260]}")
            laws = target.get("ui_ux_laws")
            if isinstance(laws, list) and laws:
                target_lines.append(f"- Primary UI/UX Law: {str(laws[0])[:200]}")

        target_block = ("\n" + "\n".join(target_lines)) if target_lines else ""

        if is_platformer:
            asset_line = (
                "- Platformer Asset Helpers (ALWAYS pass `ctx` as arg #1): "
                "`engine.Assets.drawChahiPolygon(ctx, pts, fill, rim, rimW)`, "
                "`engine.Assets.drawBrutalistStructure(ctx, sx, y, w, h, hasAtrium, roofH, rim)`, "
                "`engine.Assets.drawTrussViaduct(ctx, sx, y, w, h, triggered)`, "
                "`engine.Assets.drawBiomechanicalStrider(ctx, sx, headY, phase, beamAngle)`, "
                "`engine.Assets.drawArticulatedRunner(ctx, x, y, pose, phase, vx, vy, opts)`, and "
                "`engine.Assets.drawForegroundSilhouettePass(ctx, state.world.cameraX)`."
            )
        else:
            asset_line = (
                "- Genre-Safe Rendering Craft: Honor the active GDD palette, lighting mood, and archetype layout "
                "using crisp Canvas 2D vector paths and gradients (if using `engine.Assets.drawChahiPolygon(ctx, pts, fill, rim, rimW)`, "
                "ALWAYS pass `ctx` as arg #1)."
            )

        base = (
            f"=== LIVE AESTHETIC & UI/UX CRITIQUE TELEMETRY (Archetype: {active_archetype} | Fidelity Score: {report['fidelity_score']}/100) ===\n"
            f"- Active Polygon/Spline Ops: {report['polygon_ops']} | Primitive Rect Ops: {report['primitive_rect_ops']} | Shader Gradients: {report['gradient_shaders']}"
            f"{target_block}\n"
            f"- Mandatory Visual & UX Refinements for This Sprint:\n{bullets}\n"
            f"{asset_line}"
        )

        visual = self.load_latest_visual_critique(match_active_project=True)
        if not visual:
            return base

        dims = visual.get("dimensions") or {}
        dim_parts = []
        for key, label in VISUAL_CRITIQUE_DIMENSIONS:
            d = dims.get(key) if isinstance(dims.get(key), dict) else {}
            if d:
                dim_parts.append(f"{label}: {d.get('score', '?')}/100 ({d.get('finding', '')})")
        dim_line = " | ".join(dim_parts)
        vis_bullets = "\n".join(f"  * {d}" for d in visual.get("directives", [])[:4])
        ms = visual.get("milestone_version", "latest")
        score = visual.get("overall_score", "?")
        summary = str(visual.get("summary") or "").strip()

        visual_block = (
            f"\n\n=== STUDIO v11.0 MULTIMODAL VISUAL CRITIQUE (Milestone {ms} | Visual Score: {score}/100) ===\n"
            + (f"- Verdict: {summary}\n" if summary else "")
            + (f"- Visual Audit Breakdown: {dim_line}\n" if dim_line else "")
            + f"- Actionable Visual & UI_UX Directives from Live Frame Inspection:\n{vis_bullets}"
        )
        return base + visual_block
