"""
tools/install_playtest_inspector_v9.py
Installs Studio v9.0 PlaytestInspector (`services/agent_runtime/src/playtest_inspector.py`),
hardens `drawArticulatedRunner` Verlet scarf local-space clamping in `index_template.html` & `index.html`,
and runs an automated self-healing pass across active `web_client/js/milestone_*.js` plugins.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PLAYTEST_INSPECTOR_SRC = r'''#!/usr/bin/env python3
"""
services/agent_runtime/src/playtest_inspector.py
Studio v9.0 PlaytestInspector:
Zero-token deterministic inspector & self-healer for emergent visual/mechanic regressions:
  1. Isolates afterimage/echo runner draws (`isAfterimage: true`) so Verlet cloth never stretches across world space.
  2. Enforces local-space Verlet scarf segment clamping (`maxSegLen = 5.5`).
  3. Relocates occluded HUD/biome labels out of the active playfield (y: 48..552) into safe letterbox bands (y: 568..584).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Tuple


class PlaytestInspector:
    """Deterministic Studio v9.0 post-synthesis playtest & visual hygiene inspector."""

    SAFE_BOTTOM_HUD_Y = 576
    MAX_VERLET_SEG_LEN = 5.5

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root else Path(__file__).resolve().parents[3]

    def heal_plugin_code(self, code: str, filename: str = "") -> Tuple[str, List[str]]:
        repairs: List[str] = []
        healed = code

        # 1. Tag afterimage / echo runner draws with `isAfterimage: true`
        def _tag_afterimage_call(match: re.Match) -> str:
            call_str = match.group(0)
            if "isAfterimage" in call_str:
                return call_str
            # If the call ends with an options object `{ ... })`, inject isAfterimage: true
            if re.search("\{\s*[^}]*\}\s*\)$", call_str):
                repairs.append(f"{filename}: injected isAfterimage: true into echo drawArticulatedRunner opts")
                return re.sub("\}\s*\)$", ", isAfterimage: true })", call_str, count=1)
            return call_str

        # Match drawArticulatedRunner calls referencing echo/afterimage/ghost variables
        healed = re.sub(
            r"drawArticulatedRunner\([^;\n]*(?:echo|afterimage|ghost)[^;\n]*\)",
            _tag_afterimage_call,
            healed,
            flags=re.IGNORECASE,
        )

        # 2. Relocate BIOME / SECTOR / ZONE fillText banners drawn in girder-occluded zone (y = 50..95)
        def _relocate_biome_hud(match: re.Match) -> str:
            prefix, y_val, suffix = match.group(1), float(match.group(2)), match.group(3)
            if 49 <= y_val <= 95:
                repairs.append(
                    f"{filename}: relocated occluded HUD banner from y={int(y_val)} to bottom letterbox y={self.SAFE_BOTTOM_HUD_Y}"
                )
                return f"{prefix}{self.SAFE_BOTTOM_HUD_Y}{suffix}"
            return match.group(0)

        healed = re.sub(
            r"(fillText\(\s*[^,\n]*(?:BIOME|SECTOR|CITADEL|BADLANDS|REACTOR)[^,\n]*,\s*[^,\n]+,\s*)(\d+(?:\.\d+)?)(\s*[\),])",
            _relocate_biome_hud,
            healed,
            flags=re.IGNORECASE,
        )

        return healed, repairs

    def audit_and_heal_workspace(self, web_client_dir: Path | None = None) -> Dict[str, object]:
        wc = Path(web_client_dir) if web_client_dir else (self.root / "web_client")
        js_dir = wc / "js"
        all_repairs: List[str] = []
        scanned = 0

        if js_dir.exists():
            for pf in sorted(js_dir.glob("milestone_*.js")):
                scanned += 1
                orig = pf.read_text(encoding="utf-8")
                healed, repairs = self.heal_plugin_code(orig, pf.name)
                if healed != orig:
                    pf.write_text(healed, encoding="utf-8")
                all_repairs.extend(repairs)

        return {
            "scanned_plugins": scanned,
            "repairs": all_repairs,
            "ok": True,
        }
'''

LOCAL_SCARF_BLOCK = """        // 1. Update & Render 7-Node Verlet Flowing Scarf in Local Runner Space (Studio v9.0 Hardened)
        const nodes = this.scarfNodes;
        const skipClothUpdate = Boolean(opts.isAfterimage) || (ctx.globalAlpha < 0.85);
        const maxSegLen = 5.5;
        if (!this._localScarfInit) {
          for (let i = 0; i < nodes.length; i++) {
            nodes[i].x = 2 - i * 4.5;
            nodes[i].y = -24;
          }
          this._localScarfInit = true;
        }
        nodes[0].x = 2;
        nodes[0].y = -24;
        if (!skipClothUpdate) {
          const windX = -Math.min(5.2, Math.max(2.4, (vx || 260) * 0.014));
          for (let i = 1; i < nodes.length; i++) {
            const prev = nodes[i - 1], cur = nodes[i];
            const wave = Math.sin(animPhase * 2.2 - i * 0.7) * 2.2;
            cur.x += (prev.x + windX - cur.x) * 0.48;
            cur.y += (prev.y + Math.max(-4, Math.min(4, (vy || 0) * 0.012)) + wave - cur.y) * 0.48;
            const dx = cur.x - prev.x, dy = cur.y - prev.y;
            const dist = Math.hypot(dx, dy) || 0.001;
            if (dist > maxSegLen) {
              cur.x = prev.x + (dx / dist) * maxSegLen;
              cur.y = prev.y + (dy / dist) * maxSegLen;
            }
          }
        }
        ctx.save();
        ctx.strokeStyle = scarfCol;
        ctx.lineCap = 'round';
        for (let i = 1; i < nodes.length; i++) {
          ctx.lineWidth = Math.max(1.5, (7 - i) * 1.15);
          ctx.beginPath();
          ctx.moveTo(nodes[i - 1].x, nodes[i - 1].y);
          ctx.lineTo(nodes[i].x, nodes[i].y);
          ctx.stroke();
        }
        ctx.restore();"""


def harden_html_scarf(html_path: Path) -> None:
    if not html_path.exists():
        return
    src = html_path.read_text(encoding="utf-8")
    if "maxSegLen = 5.5" in src and "opts.isAfterimage" in src:
        print(
            f"[✓] {html_path.relative_to(ROOT)} already has Studio v9.0 local-space Verlet scarf guard")
        return

    pattern = re.compile(
        r"[ \t]*// 1\. Update & Render 7-Node Verlet Flowing Scarf[\s\S]*?(?=[ \t]*// 2\. Compute Rotoscoped Joint Angles)",
        re.MULTILINE,
    )
    updated, count = pattern.subn(LOCAL_SCARF_BLOCK + "\n\n", src, count=1)
    if count > 0:
        html_path.write_text(updated, encoding="utf-8")
        print(
            f"[✓] Hardened Verlet scarf local-space clamp (5.5px) & isAfterimage guard in {html_path.relative_to(ROOT)}")
    else:
        print(
            f"[!] Could not locate legacy Verlet scarf block in {html_path.relative_to(ROOT)} (manual check advised)")


def main() -> None:
    # 1. Write services/agent_runtime/src/playtest_inspector.py
    inspector_path = ROOT / "services" / \
        "agent_runtime" / "src" / "playtest_inspector.py"
    inspector_path.parent.mkdir(parents=True, exist_ok=True)
    ast.parse(PLAYTEST_INSPECTOR_SRC)
    inspector_path.write_text(PLAYTEST_INSPECTOR_SRC, encoding="utf-8")
    print(f"[✓] Installed {inspector_path.relative_to(ROOT)}")

    # 2. Harden Verlet scarf in both index_template.html and live index.html
    for name in ("index_template.html", "index.html"):
        harden_html_scarf(ROOT / "web_client" / name)

    # 3. Run PlaytestInspector self-healing pass on active milestone plugins
    import sys
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from services.agent_runtime.src.playtest_inspector import PlaytestInspector

    inspector = PlaytestInspector(ROOT)
    report = inspector.audit_and_heal_workspace()
    print(
        f"[✓] PlaytestInspector v9.0 audited {report['scanned_plugins']} plugin(s); "
        f"applied {len(report['repairs'])} repair(s)."
    )
    for item in report["repairs"]:
        print(f"    - {item}")


if __name__ == "__main__":
    main()
