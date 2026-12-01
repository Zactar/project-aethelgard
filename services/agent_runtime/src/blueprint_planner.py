"""
services/agent_runtime/src/blueprint_planner.py
Project Aethelgard: 100% Game-Agnostic GDD Parser, Project Archiver & Roadmap Bootstrapper.
Zero hardcoded game titles or deliverables.
"""

import re
import sys
import json
import shutil
import hashlib
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

_WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
if str(_WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(_WORKSPACE_ROOT))

from schemas.studio_contracts import (
    StudioRoadmapState,
    StudioMilestone,
    DeliverableItem,
    DisciplineType,
    MilestoneStatus,
    DeliverableStatus
)
from services.agent_runtime.src.archetypes import (
    DEFAULT_ARCHETYPE_ID,
    infer_archetype,
    list_archetypes,
    load_archetype,
)

_LIGHT_MOOD_KEYWORDS = (
    "sunlit", "daylight", "daylit", "warm", "parchment", "tatami", "paper",
    "pastel", "ivory", "cream", "alabaster", "meadow", "garden", "bright",
    "linen", "bamboo", "ceramic", "morning", "tea house", "teahouse", "shoji",
    "sunbeam", "washi", "woodblock", "ukiyo", "botanical", "cozy",
)
_DARK_MOOD_KEYWORDS = (
    "twilight", "void", "obsidian", "neon", "cyberpunk", "brutalist", "dark",
    "shadow", "midnight", "noir", "abyss", "underworld", "indigo", "dystopian",
    "eclipse", "dungeon", "gothic", "grimdark", "sci-fi", "scifi", "orbital",
)
_HEX_COLOR_RE = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")

logger = logging.getLogger("Studio.BlueprintPlanner")
logger.propagate = False
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


class BlueprintPlanner:
    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = Path(workspace_root) if workspace_root else _WORKSPACE_ROOT
        self.projects_dir = self.workspace_root / "projects"
        self.inbox_gdd = self.projects_dir / "inbox" / "GDD.md"
        self.active_project_file = self.projects_dir / "active_project.json"
        self.aesthetic_target_file = self.projects_dir / "aesthetic_target.json"
        self.archive_dir = self.projects_dir / "archive"
        self.web_client_dir = self.workspace_root / "web_client"
        self.roadmap_file = self.workspace_root / "build" / "roadmap" / "studio_roadmap.json"

        self.archive_dir.mkdir(parents=True, exist_ok=True)
        self.roadmap_file.parent.mkdir(parents=True, exist_ok=True)

    def compute_gdd_hash(self, content: str) -> str:
        return hashlib.sha256(content.strip().encode("utf-8")).hexdigest()[:12]

    def extract_metadata(self, content: str) -> Dict[str, str]:
        title = "Untitled Studio Project"
        # Match first H1 heading (# Title)
        h1_match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
        if h1_match:
            raw_title = h1_match.group(1).strip()
            raw_title = re.sub(r"^(?:Game Design Document\s*(?:\(GDD\))?\s*:|GDD\s*:?)\s*", "", raw_title, flags=re.IGNORECASE)
            title = raw_title.strip(" *\"#")

        genre = "2D Arcade Action"
        g_match = re.search(r"\*\*Genre:?\*\*:?\s*(.+)$", content, re.MULTILINE | re.IGNORECASE)
        if g_match:
            genre = g_match.group(1).strip()

        engine_type = "CANVAS_2D"
        e_match = re.search(r"\*\*Engine(?:\s+Type)?:?\*\*:?\s*([A-Z0-9_]+)", content, re.MULTILINE | re.IGNORECASE)
        if e_match:
            engine_type = e_match.group(1).strip().upper()

        project_id = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
        gdd_hash = self.compute_gdd_hash(content)
        archetype = infer_archetype(content, genre=genre, title=title)
        return {
            "title": title,
            "genre": genre,
            "engine_type": engine_type,
            "archetype": archetype,
            "project_id": project_id,
            "gdd_hash": gdd_hash,
            "hash": gdd_hash
        }

    def _resolve_discipline(self, raw_disc: str) -> DisciplineType:
        s = raw_disc.strip().lower()
        if any(k in s for k in ("aesthetic", "graphic", "animat", "art", "shader", "vfx")):
            return DisciplineType.AESTHETICS
        if any(k in s for k in ("ui", "ux", "hud", "ergonom", "interface", "menu")):
            return DisciplineType.UI_UX
        for member in DisciplineType:
            if member.value.lower() in s or member.name.lower() in s:
                return member
        return DisciplineType.SYSTEMS

    def parse_milestones_from_gdd(self, content: str) -> List[StudioMilestone]:
        """
        Parses all `### Milestone vX.Y.Z: Theme` sections and bulleted deliverables
        from GDD.md regardless of colon/bracket punctuation style.
        """
        milestones: List[StudioMilestone] = []
        pattern = re.compile(
            r"^#{2,4}\s*Milestone\s+(v?\d+\.\d+\.\d+)\s*[:\-–]?\s*(.*)$",
            re.MULTILINE | re.IGNORECASE
        )
        matches = list(pattern.finditer(content))

        for idx, m in enumerate(matches):
            ver = m.group(1).strip()
            if not ver.startswith("v"):
                ver = "v" + ver
            theme = m.group(2).strip() or f"Milestone {ver}"
            start_pos = m.end()
            end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(content)
            section_body = content[start_pos:end_pos]

            deliverables: List[DeliverableItem] = []
            # Match bullets like: - **[Client]** Description OR - [Systems]: Description
            bullet_re = re.compile(
                r"^\s*[\-\*]\s*(?:\*\*)?\[([A-Za-z_\s]+)\](?:\*\*)?\s*:?(?:\*\*)?\s*(.+)$",
                re.MULTILINE
            )
            for b_idx, bm in enumerate(bullet_re.finditer(section_body), start=1):
                disc = self._resolve_discipline(bm.group(1))
                deliv_title = bm.group(2).strip()
                deliverables.append(
                    DeliverableItem(
                        deliverable_id=f"DELIV-{ver.upper().replace('.', '_')}-{b_idx:02d}",
                        discipline=disc,
                        title=deliv_title,
                        target_subsystem="web_client/index.html",
                        status=DeliverableStatus.PENDING
                    )
                )

            if deliverables:
                milestones.append(
                    StudioMilestone(
                        version=ver,
                        codename=f"Codename-{ver}",
                        theme=theme,
                        status=MilestoneStatus.IN_PROGRESS if len(milestones) == 0 else MilestoneStatus.PLANNED,
                        completion_percentage=0.0,
                        deliverables=deliverables
                    )
                )

        if not milestones:
            # Universal fallback if GDD has no Milestone headings
            milestones.append(
                StudioMilestone(
                    version="v0.1.0",
                    codename="Codename-v0.1.0",
                    theme="Core Engine Loop, Player Controls & Primary Mechanics",
                    status=MilestoneStatus.IN_PROGRESS,
                    completion_percentage=0.0,
                    deliverables=[
                        DeliverableItem(deliverable_id="DELIV-V0_1_0-01", discipline=DisciplineType.CLIENT, title="Core 800x600 Canvas Renderer, Background & Top Status Ribbon"),
                        DeliverableItem(deliverable_id="DELIV-V0_1_0-02", discipline=DisciplineType.GAMEPLAY, title="Primary Player Controller, Movement Physics & Action Mechanics"),
                        DeliverableItem(deliverable_id="DELIV-V0_1_0-03", discipline=DisciplineType.SYSTEMS, title="Core World Entity Spawner, Collision Detection & Scoring Loop")
                    ]
                )
            )
        return milestones

    def archive_previous_project(self, prev_meta: Dict[str, Any]) -> Optional[Path]:
        prev_id = prev_meta.get("project_id", "previous_project")
        try:
            from services.agent_runtime.src.studio_retrospective_memory import StudioRetrospectiveMemory
            StudioRetrospectiveMemory(workspace_root=self.workspace_root).conduct_project_retrospective(use_llm=True)
        except Exception as e:
            logger.warning(f"[BlueprintPlanner] Pre-archive retrospective skipped: {e}")

        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        dest = self.archive_dir / f"{prev_id}_{ts}"
        dest.mkdir(parents=True, exist_ok=True)

        if self.web_client_dir.exists():
            shutil.copytree(self.web_client_dir, dest / "web_client", dirs_exist_ok=True)
        if self.roadmap_file.exists():
            shutil.copy2(self.roadmap_file, dest / "studio_roadmap.json")
        if self.aesthetic_target_file.exists():
            shutil.copy2(self.aesthetic_target_file, dest / "aesthetic_target.json")
        releases_dir = self.workspace_root / "build" / "releases"
        if releases_dir.exists():
            shutil.copytree(releases_dir, dest / "releases", dirs_exist_ok=True)
            shutil.rmtree(releases_dir)
            releases_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"[BlueprintPlanner] Archived outgoing project '{prev_meta.get('title')}' to {dest}")
        return dest

    def scaffold_clean_client(self, title: str, engine_type: str) -> None:
        """Resets web_client/ from index_template.html and purges prior project RFCs & JS plugins."""
        self.web_client_dir.mkdir(parents=True, exist_ok=True)
        js_dir = self.web_client_dir / "js"
        if js_dir.exists():
            shutil.rmtree(js_dir)
        js_dir.mkdir(parents=True, exist_ok=True)

        for stale_dir in [
            self.workspace_root / "build" / "staging" / "rfcs",
            self.workspace_root / "build" / "rfcs" / "approved",
            self.workspace_root / "build" / "staging" / "meetings"
        ]:
            if stale_dir.exists():
                for f in stale_dir.glob("*.json"):
                    f.unlink()

        applied_file = self.workspace_root / "build" / "staging" / "applied_rfcs.json"
        if applied_file.exists():
            applied_file.unlink()

        template_file = self.web_client_dir / "index_template.html"
        index_file = self.web_client_dir / "index.html"
        if template_file.exists():
            html = template_file.read_text(encoding="utf-8")
            html = html.replace("<title>Aethelgard Universal Game Runtime</title>", f"<title>{title}</title>")
            index_file.write_text(html, encoding="utf-8")
            logger.info(f"[BlueprintPlanner] Cloned clean microkernel template for '{title}'.")

    @staticmethod
    def _slugify(text: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", str(text or "").lower()).strip("_")

    @staticmethod
    def _extract_palette_from_gdd(content: str) -> Dict[str, str]:
        """
        Deterministically extracts explicit hex color tokens (`#RRGGBB` / `#RGB`) and
        nearby descriptive labels from `GDD.md` without any hardcoded game palettes.
        """
        palette: Dict[str, str] = {}
        seen_hex = set()
        for line in content.splitlines():
            for m in _HEX_COLOR_RE.finditer(line):
                hex_code = m.group(0).lower()
                if hex_code in seen_hex:
                    continue
                seen_hex.add(hex_code)
                # Inspect text immediately preceding the hex token on the same line
                before = line[: m.start()]
                # Trim list bullets, markdown emphasis, colons, parens, backticks
                before = re.sub(r"^[\s\-\*#]+", "", before)
                before = re.split(r"[,;/|]", before)[-1]
                before = re.sub(r"[`*_()\[\]:\"']+", " ", before).strip()
                words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9_-]*", before) if w.lower() not in {"color", "hex", "code", "palette", "and", "or", "the", "a", "an", "with", "for", "of", "in", "on", "to"}]
                label = "_".join(w.lower() for w in words[-3:]) if words else f"color_{len(palette) + 1}"
                if not label or label in palette:
                    label = f"{label}_{len(palette) + 1}" if label else f"color_{len(palette) + 1}"
                palette[label] = hex_code
                if len(palette) >= 12:
                    return palette
        return palette

    @staticmethod
    def _hex_luminance(hex_code: str) -> float:
        h = hex_code.lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        if len(h) != 6:
            return 0.5
        r = int(h[0:2], 16) / 255.0
        g = int(h[2:4], 16) / 255.0
        b = int(h[4:6], 16) / 255.0
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    @classmethod
    def _infer_lighting_mood(cls, content: str, palette: Dict[str, str]) -> str:
        low = content.lower()
        light_hits = sum(1 for kw in _LIGHT_MOOD_KEYWORDS if kw in low)
        dark_hits = sum(1 for kw in _DARK_MOOD_KEYWORDS if kw in low)
        if palette:
            lums = [cls._hex_luminance(v) for v in palette.values()]
            avg_lum = sum(lums) / len(lums)
            if avg_lum >= 0.52:
                light_hits += 2
            elif avg_lum <= 0.28:
                dark_hits += 2
        if light_hits > dark_hits and light_hits > 0:
            return "LIGHT_DAYLIT"
        if dark_hits > light_hits and dark_hits > 0:
            return "DARK_ATMOSPHERIC"
        return "GDD_DERIVED"

    @staticmethod
    def _extract_visual_direction(content: str) -> str:
        """Extracts a compact visual/aesthetic direction excerpt directly from GDD.md."""
        sec_re = re.compile(
            r"^#{2,4}\s+[^\n]*(?:aesthetic|visual|art\s+direction|palette|atmosphere|vision)[^\n]*$",
            re.MULTILINE | re.IGNORECASE,
        )
        m = sec_re.search(content)
        if not m:
            return ""
        tail = content[m.end() :]
        next_heading = re.search(r"^#{1,4}\s+", tail, re.MULTILINE)
        section = tail[: next_heading.start()] if next_heading else tail
        cleaned = re.sub(r"\s+", " ", section).strip()
        return cleaned[:360]

    def _is_aesthetic_target_stale(self, meta: Dict[str, Any]) -> bool:
        """
        Returns True if `projects/aesthetic_target.json` is missing, unreadable, or belongs
        to a different project / GDD revision than `meta`.
        """
        if not self.aesthetic_target_file.exists():
            return True
        try:
            data = json.loads(self.aesthetic_target_file.read_text(encoding="utf-8"))
        except Exception:
            return True
        if not isinstance(data, dict):
            return True

        target_pid = str(data.get("project_id") or "").strip()
        meta_pid = str(meta.get("project_id") or "").strip()
        if target_pid and meta_pid and target_pid != meta_pid:
            return True

        target_title = str(data.get("project_title") or "").strip()
        if target_title and meta_pid and self._slugify(target_title) != meta_pid:
            return True

        target_hash = str(data.get("gdd_hash") or "").strip()
        meta_hash = str(meta.get("gdd_hash") or "").strip()
        if target_hash and meta_hash and target_hash != meta_hash:
            return True

        return False

    def derive_aesthetic_target(self, content: str, meta: Dict[str, Any]) -> Dict[str, Any]:
        """
        Derives a lightweight, 100% GDD-driven `projects/aesthetic_target.json` at $0.00 cost
        using `GDD.md` cues + the resolved genre archetype pack (`hud_safe_zones` & `assets_primitives`).
        """
        archetype_id = str(meta.get("archetype") or DEFAULT_ARCHETYPE_ID)
        pack = load_archetype(archetype_id)
        hud_zones = pack.get("hud_safe_zones") or {}
        assets_prim = pack.get("assets_primitives") or {}

        paradigm_match = re.search(
            r"\*\*(?:Visual\s+Paradigm|Art\s+Direction|Visual\s+Style):?\*\*:?\s*(.+)$",
            content,
            re.MULTILINE | re.IGNORECASE,
        )
        if paradigm_match:
            raw_paradigm = paradigm_match.group(1).strip(" *`\"'")
            visual_paradigm = re.sub(r"[^A-Z0-9]+", "_", raw_paradigm.upper()).strip("_")[:64] or f"{archetype_id.upper()}_CANVAS_2D"
        else:
            visual_paradigm = f"{archetype_id.upper()}_CANVAS_2D"

        palette = self._extract_palette_from_gdd(content)
        lighting_mood = self._infer_lighting_mood(content, palette)
        visual_direction = self._extract_visual_direction(content)

        target: Dict[str, Any] = {
            "project_title": meta["title"],
            "project_id": meta["project_id"],
            "gdd_hash": meta["gdd_hash"],
            "archetype": archetype_id,
            "genre": meta["genre"],
            "visual_paradigm": visual_paradigm,
            "lighting_mood": lighting_mood,
            "hud_layout": hud_zones.get("layout_name") or "Adaptive Screen-Space HUD",
            "playfield_viewport": hud_zones.get("playfield_viewport") or {
                "x_min": 0,
                "x_max": 800,
                "y_min": 40,
                "y_max": 588,
            },
            "approved_palette": palette,
            "visual_direction": visual_direction,
            "animation_standards": list(assets_prim.get("rendering_mandates") or [])[:4],
            "ui_ux_laws": list(hud_zones.get("rules") or [])[:4],
            "source": "gdd_derived",
        }
        return target

    def sync_aesthetic_target(self, content: str, meta: Dict[str, Any], force: bool = False) -> bool:
        """
        Ensures `projects/aesthetic_target.json` matches the active GDD. Preserves an existing
        custom target when it already matches the active project (unless `force=True`).
        """
        if not force and not self._is_aesthetic_target_stale(meta):
            return False
        target = self.derive_aesthetic_target(content, meta)
        self.aesthetic_target_file.parent.mkdir(parents=True, exist_ok=True)
        self.aesthetic_target_file.write_text(json.dumps(target, indent=2), encoding="utf-8")
        logger.info(
            f"[BlueprintPlanner] Derived GDD aesthetic target for '{meta['title']}' "
            f"(paradigm={target['visual_paradigm']}, mood={target['lighting_mood']}, "
            f"palette_colors={len(target['approved_palette'])})."
        )
        return True

    def check_inbox_and_bootstrap(self, force: bool = False) -> Dict[str, Any]:
        if not self.inbox_gdd.exists():
            return {"bootstrapped": False, "reason": "No GDD.md in projects/inbox/"}

        content = self.inbox_gdd.read_text(encoding="utf-8")
        new_meta = self.extract_metadata(content)

        if self.active_project_file.exists() and not force:
            try:
                cur_meta = json.loads(self.active_project_file.read_text(encoding="utf-8"))
                if cur_meta.get("gdd_hash") == new_meta["gdd_hash"] and cur_meta.get("project_id") == new_meta["project_id"]:
                    known = set(list_archetypes())
                    if not cur_meta.get("archetype") or cur_meta.get("archetype") not in known:
                        cur_meta["archetype"] = new_meta["archetype"]
                        self.active_project_file.write_text(json.dumps(cur_meta, indent=2), encoding="utf-8")
                        logger.info(
                            f"[BlueprintPlanner] Backfilled archetype '{cur_meta['archetype']}' on active project '{new_meta['title']}'."
                        )
                    self.sync_aesthetic_target(content, cur_meta, force=False)
                    logger.info(f"Project '{new_meta['title']}' is up to date (hash: {new_meta['gdd_hash']}, archetype: {cur_meta['archetype']}).")
                    return {"bootstrapped": False, "meta": cur_meta}
                else:
                    self.archive_previous_project(cur_meta)
            except Exception:
                pass

        logger.info(
            f"[BlueprintPlanner] Bootstrapping NEW project space for: '{new_meta['title']}' "
            f"(archetype: {new_meta['archetype']})..."
        )
        self.scaffold_clean_client(new_meta["title"], new_meta["engine_type"])
        self.sync_aesthetic_target(content, new_meta, force=force)

        milestones = self.parse_milestones_from_gdd(content)
        roadmap_state = StudioRoadmapState(
            active_version=milestones[0].version,
            milestones=milestones
        )
        self.roadmap_file.write_text(
            json.dumps(roadmap_state.model_dump(mode="json"), indent=2),
            encoding="utf-8"
        )

        new_meta["bootstrapped_at"] = datetime.utcnow().isoformat()
        self.active_project_file.write_text(json.dumps(new_meta, indent=2), encoding="utf-8")
        return {"bootstrapped": True, "meta": new_meta, "milestones_count": len(milestones)}

    def get_active_project(self) -> Dict[str, Any]:
        if self.active_project_file.exists():
            try:
                meta = json.loads(self.active_project_file.read_text(encoding="utf-8"))
                known = set(list_archetypes())
                if not meta.get("archetype") or meta.get("archetype") not in known:
                    if self.inbox_gdd.exists():
                        gdd_text = self.inbox_gdd.read_text(encoding="utf-8")
                        meta["archetype"] = infer_archetype(
                            gdd_text,
                            genre=str(meta.get("genre", "")),
                            title=str(meta.get("title", "")),
                        )
                    else:
                        meta["archetype"] = infer_archetype(
                            genre=str(meta.get("genre", "")),
                            title=str(meta.get("title", "")),
                        )
                return meta
            except Exception:
                pass
        if self.inbox_gdd.exists():
            return self.extract_metadata(self.inbox_gdd.read_text(encoding="utf-8"))
        return {
            "title": "None",
            "genre": "None",
            "engine_type": "CANVAS_2D",
            "archetype": DEFAULT_ARCHETYPE_ID,
            "project_id": "none",
            "gdd_hash": "none",
        }
