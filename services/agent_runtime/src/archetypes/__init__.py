"""
services/agent_runtime/src/archetypes/__init__.py
Project Aethelgard Studio v10.5: Genre-Modular Archetype Packs & Dynamic Contract Loader.
Strictly pure-Python, zero hardcoded workspace paths (`Path(__file__).resolve().parent`),
auto-discovers all `*.json` genre archetype packs in this directory.
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

ARCHETYPES_DIR = Path(__file__).resolve().parent
DEFAULT_ARCHETYPE_ID = "generic_canvas"
MIN_INFERENCE_SCORE = 3


def _load_all_packs() -> Dict[str, Dict[str, Any]]:
    packs: Dict[str, Dict[str, Any]] = {}
    for json_path in sorted(ARCHETYPES_DIR.glob("*.json")):
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        arch_id = str(data.get("archetype_id") or json_path.stem).strip().lower()
        if not arch_id:
            continue
        data["archetype_id"] = arch_id
        packs[arch_id] = data
    return packs


def list_archetypes() -> List[str]:
    """Returns all registered archetype IDs discovered in the archetypes directory."""
    return sorted(_load_all_packs().keys())


def load_archetype(archetype_id: Optional[str]) -> Dict[str, Any]:
    """
    Loads an archetype pack by ID (or alias). Falls back cleanly to `generic_canvas.json`
    if the requested ID is missing or unrecognized.
    """
    packs = _load_all_packs()
    if archetype_id:
        norm = re.sub(r"[^a-z0-9_]+", "_", str(archetype_id).strip().lower()).strip("_")
        if norm in packs:
            return packs[norm]
        for pack in packs.values():
            aliases = [
                re.sub(r"[^a-z0-9_]+", "_", str(a).strip().lower()).strip("_")
                for a in pack.get("detection", {}).get("explicit_aliases", [])
            ]
            if norm in aliases:
                return pack
    if DEFAULT_ARCHETYPE_ID in packs:
        return packs[DEFAULT_ARCHETYPE_ID]
    if packs:
        return next(iter(packs.values()))
    return {
        "archetype_id": DEFAULT_ARCHETYPE_ID,
        "display_name": "Universal 2D Canvas Game",
        "version": "10.5",
        "description": "Fallback generic 2D Canvas contract.",
        "physics_and_controls": {"control_scheme": [], "invariants": []},
        "hud_safe_zones": {"layout_name": "Top Status Ribbon", "playfield_viewport": {"x_min": 0, "x_max": 800, "y_min": 40, "y_max": 600}, "reserved_zones": [], "rules": []},
        "assets_primitives": {"recommended": [], "rendering_mandates": []},
        "audio_dsp_profile": {"synthesis_style": "Procedural Web Audio", "max_gain": 0.06, "guidelines": []},
    }


def _keyword_present(text: str, keyword: str) -> bool:
    kw = keyword.strip().lower()
    if not kw:
        return False
    pattern = r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])"
    return re.search(pattern, text) is not None


def _extract_header_fields(gdd_content: str, genre: str = "", title: str = "") -> tuple[str, str]:
    resolved_title = title.strip()
    if not resolved_title and gdd_content:
        h1_match = re.search(r"^#\s+(.+)$", gdd_content, re.MULTILINE)
        if h1_match:
            resolved_title = h1_match.group(1).strip()

    resolved_genre = genre.strip()
    if not resolved_genre and gdd_content:
        g_match = re.search(r"\*\*Genre:?\*\*:?\s*(.+)$", gdd_content, re.MULTILINE | re.IGNORECASE)
        if g_match:
            resolved_genre = g_match.group(1).strip()

    return resolved_title, resolved_genre


def infer_archetype_details(
    gdd_content: str = "",
    genre: str = "",
    title: str = "",
) -> Dict[str, Any]:
    """
    Infers the best-matching genre archetype pack from GDD markdown content, genre line,
    and title with $0.00 LLM cost. Returns diagnostic scoring metadata alongside `archetype_id`.
    """
    packs = _load_all_packs()
    if not packs:
        return {"archetype_id": DEFAULT_ARCHETYPE_ID, "reason": "no_packs_loaded", "scores": {}}

    # 1. Explicit GDD directive override: `**Archetype:** <id_or_alias>`
    if gdd_content:
        explicit_match = re.search(
            r"\*\*Archetype:?\*\*:?\s*([a-zA-Z0-9_\-\s/]+)$",
            gdd_content,
            re.MULTILINE | re.IGNORECASE,
        )
        if explicit_match:
            raw_override = explicit_match.group(1).strip()
            norm_override = re.sub(r"[^a-z0-9_]+", "_", raw_override.lower()).strip("_")
            if norm_override in packs:
                return {"archetype_id": norm_override, "reason": f"explicit:{raw_override}", "scores": {norm_override: 100}}
            for arch_id, pack in packs.items():
                aliases = [
                    re.sub(r"[^a-z0-9_]+", "_", str(a).strip().lower()).strip("_")
                    for a in pack.get("detection", {}).get("explicit_aliases", [])
                ]
                if norm_override in aliases:
                    return {"archetype_id": arch_id, "reason": f"explicit_alias:{raw_override}", "scores": {arch_id: 100}}

    resolved_title, resolved_genre = _extract_header_fields(gdd_content, genre=genre, title=title)
    header_text = f"{resolved_title} {resolved_genre}".lower()
    body_text = (gdd_content or "").lower()

    scores: Dict[str, int] = {}
    candidates: List[tuple[int, int, str]] = []

    for arch_id, pack in packs.items():
        det = pack.get("detection", {})
        if det.get("is_fallback") or arch_id == DEFAULT_ARCHETYPE_ID:
            continue

        score = 0
        for kw in det.get("genre_keywords", []):
            if _keyword_present(header_text, kw):
                score += 5
            elif body_text and _keyword_present(body_text, kw):
                score += 2

        for kw in det.get("body_keywords", []):
            if body_text and _keyword_present(body_text, kw):
                score += 1

        for kw in det.get("negative_keywords", []):
            if _keyword_present(header_text, kw):
                score -= 3

        scores[arch_id] = score
        priority = int(det.get("priority", 50))
        candidates.append((-score, priority, arch_id))

    if candidates:
        candidates.sort()
        neg_best_score, _, best_id = candidates[0]
        best_score = -neg_best_score
        if best_score >= MIN_INFERENCE_SCORE:
            return {"archetype_id": best_id, "reason": f"scored:{best_score}", "scores": scores}

    return {"archetype_id": DEFAULT_ARCHETYPE_ID, "reason": "fallback_below_threshold", "scores": scores}


def infer_archetype(gdd_content: str = "", genre: str = "", title: str = "") -> str:
    """Returns the resolved archetype ID for a GDD (defaults to `generic_canvas`)."""
    return str(infer_archetype_details(gdd_content=gdd_content, genre=genre, title=title)["archetype_id"])


def resolve_workspace_archetype(
    workspace_root: Path,
    gdd_content: Optional[str] = None,
) -> str:
    """
    Pure, side-effect-free resolver for a workspace's active genre archetype ID:
    1. Explicit `gdd_content` argument (used by tests or direct invocations).
    2. Recorded `archetype` in `projects/active_project.json` when its `gdd_hash` matches
       `projects/inbox/GDD.md` (or when no `GDD.md` is present).
    3. Fallback inference directly from `projects/inbox/GDD.md` (handles pre-v10.5
       `active_project.json` lacking an `archetype` key as well as hot-swapped GDDs).
    4. Fallback to `generic_canvas` if neither yields a genre signal.
    """
    if gdd_content is not None:
        return infer_archetype(gdd_content)

    ws_root = Path(workspace_root)
    known = set(list_archetypes())
    active_file = ws_root / "projects" / "active_project.json"
    gdd_path = ws_root / "projects" / "inbox" / "GDD.md"

    active_meta: Dict[str, Any] = {}
    if active_file.exists():
        try:
            active_meta = json.loads(active_file.read_text(encoding="utf-8"))
        except Exception:
            active_meta = {}

    if gdd_path.exists():
        gdd_text = gdd_path.read_text(encoding="utf-8")
        gdd_hash = hashlib.sha256(gdd_text.strip().encode("utf-8")).hexdigest()[:12]
        recorded = active_meta.get("archetype")
        if recorded in known and active_meta.get("gdd_hash") == gdd_hash:
            return str(recorded)
        same_hash = active_meta.get("gdd_hash") == gdd_hash
        return infer_archetype(
            gdd_text,
            genre=str(active_meta.get("genre", "")) if same_hash else "",
            title=str(active_meta.get("title", "")) if same_hash else "",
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


def format_archetype_contract(pack: Dict[str, Any]) -> str:
    """
    Renders a loaded archetype JSON pack into a concise, structured contract section
    for injection into `CodebaseEngineerAgent`'s system prompt.
    """
    arch_id = pack.get("archetype_id", DEFAULT_ARCHETYPE_ID)
    display_name = pack.get("display_name", arch_id)
    description = pack.get("description", "")

    physics = pack.get("physics_and_controls", {})
    controls = physics.get("control_scheme", [])
    invariants = physics.get("invariants", [])

    hud = pack.get("hud_safe_zones", {})
    layout_name = hud.get("layout_name", "Standard Top Ribbon")
    viewport = hud.get("playfield_viewport", {})
    zones = hud.get("reserved_zones", [])
    hud_rules = hud.get("rules", [])

    assets = pack.get("assets_primitives", {})
    recommended_assets = assets.get("recommended", [])
    render_mandates = assets.get("rendering_mandates", [])

    audio = pack.get("audio_dsp_profile", {})
    synth_style = audio.get("synthesis_style", "Procedural Web Audio")
    max_gain = audio.get("max_gain", 0.06)
    audio_guidelines = audio.get("guidelines", [])

    lines: List[str] = [
        f"ACTIVE GENRE ARCHETYPE CONTRACT [{arch_id} — {display_name}]:",
    ]
    if description:
        lines.append(f"- Genre Profile: {description}")

    if controls or invariants:
        lines.append("- PHYSICS & CONTROL INVARIANTS:")
        for c in controls:
            lines.append(f"  * Control: {c}")
        for inv in invariants:
            lines.append(f"  * {inv}")

    lines.append(f"- HUD SAFE ZONES & LAYOUT ({layout_name}):")
    if viewport:
        lines.append(
            f"  * Active Playfield Viewport: x: {viewport.get('x_min', 0)}..{viewport.get('x_max', 800)}, "
            f"y: {viewport.get('y_min', 0)}..{viewport.get('y_max', 600)}"
        )
    for z in zones:
        lines.append(f"  * {z.get('zone', 'Zone')} ({z.get('rect', '')}): {z.get('purpose', '')}")
    for rule in hud_rules:
        lines.append(f"  * {rule}")

    if recommended_assets or render_mandates:
        lines.append("- VISUAL & ASSET PIPELINE (`window.StudioEngine.Assets`):")
        for prim in recommended_assets:
            lines.append(f"  * Asset Primitive: {prim}")
        for mandate in render_mandates:
            lines.append(f"  * {mandate}")

    lines.append(f"- WEB AUDIO DSP PROFILE ({synth_style} | max gain <= {max_gain}):")
    for ag in audio_guidelines:
        lines.append(f"  * {ag}")

    return "\n".join(lines) + "\n"


__all__ = [
    "ARCHETYPES_DIR",
    "DEFAULT_ARCHETYPE_ID",
    "list_archetypes",
    "load_archetype",
    "infer_archetype",
    "infer_archetype_details",
    "resolve_workspace_archetype",
    "format_archetype_contract",
]
