"""
Project Aethelgard: Closed-Loop Aesthetic & UI/UX Critique Engine (v8.0)
Evaluates existing game visuals, procedural asset usage, depth composition, and UI/UX
ergonomics across `web_client/js/*.js` against `projects/aesthetic_target.json`.
Generates actionable enhancement directives so `Aesthetics` and `UI_UX` continuously
elevate visual fidelity across sprints.
"""

import json
import re
from pathlib import Path
from typing import Dict, Any, List, Tuple


class AestheticCritiqueEngine:
    """Audits active milestone rendering code and prescribes concrete visual/UX refinements."""

    def __init__(self, workspace_root: Path = Path(__file__).resolve().parents[3]) -> None:
        self.workspace_root = workspace_root
        self.js_dir = self.workspace_root / "web_client" / "js"
        self.target_path = self.workspace_root / "projects" / "aesthetic_target.json"

    def evaluate_current_build(self) -> Dict[str, Any]:
        plugins = sorted(self.js_dir.glob("*.js")) if self.js_dir.exists() else []
        combined_code = "\n".join(p.read_text(encoding="utf-8") for p in plugins)

        poly_calls = len(re.findall(r"(?:drawChahiPolygon|drawAnatomicalLimb|drawBrutalistStructure|drawTrussViaduct|drawBiomechanicalStrider|lineTo\()", combined_code))
        box_calls = len(re.findall(r"(?:fillRect|strokeRect)\(", combined_code))
        grad_calls = len(re.findall(r"(?:createLinearGradient|createRadialGradient)\(", combined_code))
        has_fg_parallax = "drawForegroundSilhouettePass" in combined_code
        has_anatomical_rig = "drawArticulatedRunner" in combined_code

        # Compute 0-100 Visual Fidelity Score
        poly_ratio = poly_calls / max(1, poly_calls + box_calls)
        score = 45
        if has_anatomical_rig:
            score += 18
        if has_fg_parallax:
            score += 12
        score += min(15, int(poly_ratio * 25))
        score += min(10, grad_calls * 2)
        score = min(100, score)

        critiques: List[str] = []
        if box_calls > poly_calls:
            critiques.append(
                f"Primitive Box Over-Reliance ({box_calls} rect calls vs {poly_calls} polygon ops): "
                "Replace hollow strokeRect/fillRect obstacles with `engine.Assets.drawChahiPolygon` or `drawTrussViaduct`."
            )
        if not has_fg_parallax:
            critiques.append(
                "Missing Foreground Parallax Depth Plane (1.35x): Add `engine.Assets.drawForegroundSilhouettePass` "
                "to frame the widescreen viewport with fast-scrolling foreground silhouettes."
            )
        if grad_calls < 3:
            critiques.append(
                "Flat Lighting Gradients: Increase atmospheric perspective using multi-stop horizon haze and rim-lit edges."
            )
        if not critiques:
            critiques.append(
                "High Polygon & Skeletal Cohesion Achieved: Focus next sprint on environmental reflection shaders, "
                "secondary particle physics, and seamless dimensional morph transitions."
            )

        return {
            "fidelity_score": score,
            "polygon_ops": poly_calls,
            "primitive_rect_ops": box_calls,
            "gradient_shaders": grad_calls,
            "has_5_plane_parallax": has_fg_parallax,
            "critiques": critiques,
        }

    def format_prompt_directive(self) -> str:
        report = self.evaluate_current_build()
        bullets = "\n".join(f"  * {c}" for c in report["critiques"])
        return (
            f"=== LIVE AESTHETIC & UI/UX CRITIQUE TELEMETRY (Fidelity Score: {report['fidelity_score']}/100) ===\n"
            f"- Active Polygon/Spline Ops: {report['polygon_ops']} | Primitive Rect Ops: {report['primitive_rect_ops']} | Shader Gradients: {report['gradient_shaders']}\n"
            f"- Mandatory Visual & UX Refinements for This Sprint:\n{bullets}\n"
            "- ALWAYS leverage `engine.Assets.drawChahiPolygon`, `engine.Assets.drawBrutalistStructure`, "
            "`engine.Assets.drawTrussViaduct`, `engine.Assets.drawBiomechanicalStrider`, and `engine.Assets.drawArticulatedRunner`!"
        )
