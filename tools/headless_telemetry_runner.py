#!/usr/bin/env python3
"""
tools/headless_telemetry_runner.py
Studio v9.5: Headless Browser Framebuffer & Behavioral Telemetry Runner.
Pure-Python Playwright Chromium verification engine (zero Node/npm CLI calls,
zero external imaging libraries required) that drives 300 frames of automated
inputs against Port 3000 and asserts:
  - Zero window.__STUDIO_ERRORS__ and zero uncaught page errors
  - Mounted #gameCanvas with non-zero dimensions
  - Non-blank framebuffer pixel entropy & luminance contrast + cross-frame motion
  - Archetype-safe state.player viewport bounding-box visibility
  - Stable frame timing across the 300-frame session
"""

from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import math
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

# Archetypes whose core game loop is board/grid-centric without a moving spatial player avatar.
NON_SPATIAL_ARCHETYPES = frozenset({"tactical_grid"})

# Deterministic 20-step input script (15 frames per step -> 300 frames total)
DEFAULT_INPUT_SCRIPT: List[Tuple[str, Any]] = [
    ("key", "Space"),
    ("key", "KeyD"),
    ("click", (400, 300)),
    ("key", "ShiftLeft"),
    ("key", "Space"),
    ("key", "KeyW"),
    ("key", "KeyA"),
    ("key", "Space"),
    ("key", "KeyS"),
    ("click", (400, 300)),
    ("key", "Space"),
    ("key", "ShiftLeft"),
    ("key", "KeyD"),
    ("key", "Space"),
    ("key", "KeyW"),
    ("click", (400, 300)),
    ("key", "Space"),
    ("key", "ShiftLeft"),
    ("key", "KeyD"),
    ("key", "Space"),
]


def is_playwright_available() -> Tuple[bool, str]:
    """Checks whether the Python `playwright` package is importable (pure-Python check)."""
    if importlib.util.find_spec("playwright") is None:
        return (
            False,
            "Python package 'playwright' is not installed "
            "(install with: pip install playwright && playwright install chromium --with-deps).",
        )
    return True, "Playwright Python wheel available."


def resolve_workspace_archetype(workspace_root: Path = WORKSPACE_ROOT) -> str:
    """Resolves the active project archetype safely without raising on missing metadata."""
    try:
        from services.agent_runtime.src.codebase_engineer import CodebaseEngineerAgent

        return CodebaseEngineerAgent(workspace_root=workspace_root).resolve_active_archetype()
    except Exception:
        active_file = workspace_root / "projects" / "active_project.json"
        if active_file.exists():
            try:
                data = json.loads(active_file.read_text(encoding="utf-8"))
                if data.get("archetype"):
                    return str(data["archetype"])
            except Exception:
                pass
        return "generic_canvas"


def compute_rgba_entropy_and_contrast(
    rgba_values: Sequence[int],
    width: int,
    height: int,
) -> Dict[str, float]:
    """
    Pure-Python framebuffer pixel statistics over flat RGBA bytes/ints (`len == width * height * 4`):
      - `shannon_entropy`: Shannon entropy (bits, 0..6) over 64-bin quantized luminance
      - `luminance_stddev`: population standard deviation of pixel luminance (0..255)
      - `non_black_ratio`: fraction of pixels with max(R, G, B) > 8
      - `unique_colors`: count of distinct RGB triplets
    """
    total_pixels = min(width * height, len(rgba_values) // 4)
    if total_pixels <= 0:
        return {
            "shannon_entropy": 0.0,
            "luminance_stddev": 0.0,
            "non_black_ratio": 0.0,
            "unique_colors": 0,
            "pixel_count": 0,
        }

    lum_bins: collections.Counter[int] = collections.Counter()
    unique_rgb = set()
    sum_lum = 0.0
    sum_lum_sq = 0.0
    non_black = 0

    for idx in range(0, total_pixels * 4, 4):
        r = rgba_values[idx]
        g = rgba_values[idx + 1]
        b = rgba_values[idx + 2]
        lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
        sum_lum += lum
        sum_lum_sq += lum * lum
        lum_bins[int(lum) >> 2] += 1  # 64 luminance buckets (0..63)
        if r > 8 or g > 8 or b > 8:
            non_black += 1
        unique_rgb.add((r, g, b))

    mean_lum = sum_lum / total_pixels
    variance = max(0.0, (sum_lum_sq / total_pixels) - (mean_lum * mean_lum))
    stddev = math.sqrt(variance)

    entropy = 0.0
    for count in lum_bins.values():
        p = count / total_pixels
        if p > 0.0:
            entropy -= p * math.log2(p)

    return {
        "shannon_entropy": round(entropy, 4),
        "luminance_stddev": round(stddev, 4),
        "non_black_ratio": round(non_black / total_pixels, 4),
        "unique_colors": len(unique_rgb),
        "pixel_count": total_pixels,
    }


def compute_frame_diff_ratio(
    frame_a: Sequence[int],
    frame_b: Sequence[int],
    threshold: int = 4,
) -> float:
    """Computes fraction of pixels whose max RGB channel difference exceeds `threshold`."""
    total_pixels = min(len(frame_a), len(frame_b)) // 4
    if total_pixels <= 0:
        return 0.0
    changed = 0
    for idx in range(0, total_pixels * 4, 4):
        if (
            abs(frame_a[idx] - frame_b[idx]) > threshold
            or abs(frame_a[idx + 1] - frame_b[idx + 1]) > threshold
            or abs(frame_a[idx + 2] - frame_b[idx + 2]) > threshold
        ):
            changed += 1
    return round(changed / total_pixels, 4)


def evaluate_telemetry_report(
    report: Dict[str, Any],
    *,
    min_frames: int = 300,
    min_entropy: float = 0.5,
    min_contrast: float = 5.0,
    min_non_black_ratio: float = 0.01,
    min_frame_diff: float = 0.005,
    min_visible_ratio: float = 0.5,
    max_avg_dt_ms: float = 250.0,
    max_spike_dt_ms: float = 2500.0,
    require_motion: bool = True,
) -> Tuple[bool, List[str], str]:
    """
    Deterministically validates a Studio v9.5 headless telemetry report.
    Archetype-safe: only enforces `state.player` viewport bounding-box visibility
    when a spatial player entity is present and the active archetype is spatial.
    """
    failures: List[str] = []

    studio_errors = report.get("studio_errors") or []
    page_errors = report.get("page_errors") or []
    if studio_errors:
        failures.append(f"Non-zero window.__STUDIO_ERRORS__ ({len(studio_errors)}): {studio_errors[:3]}")
    if page_errors:
        failures.append(f"Uncaught browser page errors ({len(page_errors)}): {page_errors[:3]}")

    canvas = report.get("canvas") or {}
    if not canvas.get("mounted"):
        failures.append("Canvas #gameCanvas is not mounted in the DOM.")
    if int(canvas.get("width", 0)) <= 0 or int(canvas.get("height", 0)) <= 0:
        failures.append(
            f"Canvas #gameCanvas has invalid dimensions ({canvas.get('width')}x{canvas.get('height')})."
        )

    frames = int(report.get("frames", 0))
    if frames < min_frames:
        failures.append(f"Insufficient frames rendered: observed {frames}, required >= {min_frames}.")

    fb = report.get("framebuffer") or {}
    max_entropy = float(fb.get("max_entropy", 0.0))
    max_contrast = float(fb.get("max_contrast", 0.0))
    max_non_black = float(fb.get("max_non_black_ratio", 0.0))
    max_diff = float(fb.get("max_frame_diff_ratio", 0.0))

    if max_entropy < min_entropy:
        failures.append(
            f"Blank/flat framebuffer entropy detected: {max_entropy:.3f} bits < {min_entropy:.3f} bits."
        )
    if max_contrast < min_contrast:
        failures.append(
            f"Blank/low-contrast framebuffer detected: stddev={max_contrast:.2f} < {min_contrast:.2f}."
        )
    if max_non_black < min_non_black_ratio:
        failures.append(
            f"Black render detected: non_black_ratio={max_non_black:.4f} < {min_non_black_ratio:.4f}."
        )
    if require_motion and max_diff < min_frame_diff:
        failures.append(
            f"Frozen render detected across frames: max_frame_diff_ratio={max_diff:.4f} < {min_frame_diff:.4f}."
        )

    # Archetype-safe state.player bounding-box visibility check
    archetype = str(report.get("archetype") or "generic_canvas")
    player_info = report.get("player") or {}
    player_present = bool(player_info.get("present", False))
    enforce_player_vis = bool(
        report.get("enforce_player_visibility", player_present and archetype not in NON_SPATIAL_ARCHETYPES)
    )
    vis_ratio = float(player_info.get("visible_ratio", 0.0))
    if enforce_player_vis:
        if not player_present:
            failures.append("Expected spatial state.player entity is missing or has non-finite coordinates.")
        elif vis_ratio < min_visible_ratio:
            failures.append(
                f"state.player viewport visibility below threshold: "
                f"{vis_ratio:.2%} < {min_visible_ratio:.2%} (last screen pos={player_info.get('screenX')},{player_info.get('screenY')})."
            )

    timing = report.get("timing") or {}
    fps = float(timing.get("fps", 0.0))
    avg_dt_ms = float(timing.get("avg_dt_ms", 0.0))
    max_dt_ms = float(timing.get("max_dt_ms", 0.0))
    if fps <= 0.0 or avg_dt_ms <= 0.0:
        failures.append(f"Invalid frame timing telemetry: fps={fps:.1f}, avg_dt_ms={avg_dt_ms:.2f}.")
    elif avg_dt_ms > max_avg_dt_ms:
        failures.append(f"Unstable frame timing: avg_dt_ms={avg_dt_ms:.2f}ms > {max_avg_dt_ms:.2f}ms.")
    if max_dt_ms > max_spike_dt_ms:
        failures.append(f"Frame stall detected: max_dt_ms={max_dt_ms:.1f}ms > {max_spike_dt_ms:.1f}ms.")

    vis_label = f"playerVis={vis_ratio:.0%}" if enforce_player_vis else f"playerVis=N/A({archetype})"
    summary = (
        f"Studio v9.5 Headless Telemetry [{frames} frames | {fps:.1f} FPS | avgDt={avg_dt_ms:.1f}ms | "
        f"entropy={max_entropy:.2f}b | contrast={max_contrast:.1f} | motion={max_diff:.2%} | "
        f"{vis_label} | errors={len(studio_errors) + len(page_errors)}]"
    )
    return len(failures) == 0, failures, summary


def _ensure_local_server(
    url: str,
    workspace_root: Path,
) -> Optional[subprocess.Popen]:
    """Returns None if `url` is already reachable; otherwise boots a temporary Port 3000 HTTP server."""
    try:
        with urllib.request.urlopen(url, timeout=1.5) as resp:
            if resp.status == 200:
                return None
    except Exception:
        pass

    proc = subprocess.Popen(
        [sys.executable, "-m", "http.server", "3000", "--directory", str(workspace_root / "web_client")],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(30):
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return proc
        except Exception:
            time.sleep(0.15)
    proc.terminate()
    raise RuntimeError(f"Temporary Port 3000 server failed to respond at {url}.")


def _sample_canvas_rgba(page: Any, sample_w: int = 80, sample_h: int = 60) -> List[int]:
    """Samples downscaled RGBA framebuffer directly from `#gameCanvas` via an offscreen 2D canvas."""
    return page.evaluate(
        """([sw, sh]) => {
          const src = document.getElementById('gameCanvas');
          if (!src || src.width <= 0 || src.height <= 0) return [];
          const off = document.createElement('canvas');
          off.width = sw;
          off.height = sh;
          const octx = off.getContext('2d');
          octx.drawImage(src, 0, 0, sw, sh);
          return Array.from(octx.getImageData(0, 0, sw, sh).data);
        }""",
        [sample_w, sample_h],
    )


def run_headless_telemetry_gauntlet(
    url: str = "http://127.0.0.1:3000/index.html",
    target_frames: int = 300,
    workspace_root: Optional[Path] = None,
    timeout_ms: int = 25000,
    archetype: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Launches headless Chromium via the Python `playwright` wheel, runs `target_frames` frames
    of automated inputs (`SPACE`, `SHIFT`, `WASD`, `CLICK`), samples downscaled RGBA framebuffers,
    and evaluates all Studio v9.5 behavioral and visual invariants.
    """
    ws_root = Path(workspace_root) if workspace_root else WORKSPACE_ROOT
    pw_ok, pw_msg = is_playwright_available()
    if not pw_ok:
        return {
            "available": False,
            "passed": False,
            "skip_reason": pw_msg,
            "failures": [pw_msg],
            "summary": f"Studio v9.5 Headless Telemetry unavailable: {pw_msg}",
        }

    from playwright.sync_api import sync_playwright

    resolved_archetype = archetype or resolve_workspace_archetype(ws_root)
    server_proc: Optional[subprocess.Popen] = None
    page_errors: List[str] = []
    console_errors: List[str] = []
    sample_w, sample_h = 80, 60
    snapshots: List[Tuple[int, List[int], Dict[str, float]]] = []

    try:
        server_proc = _ensure_local_server(url, ws_root)
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception as launch_exc:
                msg = (
                    f"Headless Chromium failed to launch ({launch_exc}). "
                    "Run `playwright install chromium --with-deps` (or install libnss3 libnspr4)."
                )
                return {
                    "available": False,
                    "passed": False,
                    "skip_reason": msg,
                    "failures": [msg],
                    "summary": f"Studio v9.5 Headless Telemetry unavailable: {msg}",
                }

            try:
                page = browser.new_page(viewport={"width": 900, "height": 700})
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.on(
                    "console",
                    lambda m: console_errors.append(m.text) if m.type == "error" else None,
                )

                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                page.wait_for_function(
                    "() => Boolean(document.getElementById('gameCanvas') && window.__STUDIO_TELEMETRY__)",
                    timeout=timeout_ms,
                )

                canvas_box = page.locator("#gameCanvas").bounding_box() or {
                    "x": 50,
                    "y": 50,
                    "width": 800,
                    "height": 600,
                }
                cx = canvas_box["x"] + canvas_box["width"] * 0.5
                cy = canvas_box["y"] + canvas_box["height"] * 0.5

                steps = len(DEFAULT_INPUT_SCRIPT)
                step_frames = max(1, math.ceil(target_frames / steps))
                snapshot_steps = {2, max(3, steps // 2), steps}

                for idx, (action, arg) in enumerate(DEFAULT_INPUT_SCRIPT, start=1):
                    if action == "key":
                        page.keyboard.down(arg)
                        page.wait_for_timeout(45)
                        page.keyboard.up(arg)
                    elif action == "click":
                        page.mouse.click(cx, cy)

                    next_frame = min(target_frames, idx * step_frames)
                    page.wait_for_function(
                        "target => window.__STUDIO_TELEMETRY__ && window.__STUDIO_TELEMETRY__.frames >= target",
                        arg=next_frame,
                        timeout=timeout_ms,
                    )

                    if idx in snapshot_steps:
                        rgba = _sample_canvas_rgba(page, sample_w, sample_h)
                        stats = compute_rgba_entropy_and_contrast(rgba, sample_w, sample_h)
                        snapshots.append((next_frame, rgba, stats))

                raw_snapshot = page.evaluate(
                    """() => {
                      const tel = window.__STUDIO_TELEMETRY__ || {};
                      const c = document.getElementById('gameCanvas');
                      return {
                        studio_errors: (window.__STUDIO_ERRORS__ || []).slice(),
                        compat_report: window.__COMPAT_REPORT__ || {},
                        frames: tel.frames || 0,
                        canvas: {
                          mounted: Boolean(c && document.body.contains(c)),
                          width: c ? c.width : 0,
                          height: c ? c.height : 0
                        },
                        timing: {
                          fps: tel.fps || 0,
                          avg_dt_ms: tel.avgDtMs || 0,
                          min_dt_ms: tel.minDtMs || 0,
                          max_dt_ms: tel.maxDtMs || 0
                        },
                        active_frames: tel.activeFrames || 0,
                        visible_frames: tel.visibleFrames || 0,
                        active_visible_frames: tel.activeVisibleFrames || 0,
                        last_frame_passes: tel.lastFramePasses || [],
                        player: tel.player || { present: false }
                      };
                    }"""
                )
            finally:
                browser.close()
    finally:
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=3)
            except Exception:
                server_proc.kill()

    max_entropy = max((s[2]["shannon_entropy"] for s in snapshots), default=0.0)
    max_contrast = max((s[2]["luminance_stddev"] for s in snapshots), default=0.0)
    max_non_black = max((s[2]["non_black_ratio"] for s in snapshots), default=0.0)
    max_diff = 0.0
    for i in range(len(snapshots)):
        for j in range(i + 1, len(snapshots)):
            diff = compute_frame_diff_ratio(snapshots[i][1], snapshots[j][1])
            if diff > max_diff:
                max_diff = diff

    active_frames = int(raw_snapshot.get("active_frames", 0))
    total_frames = max(1, int(raw_snapshot.get("frames", 0)))
    if active_frames > 0:
        visible_ratio = float(raw_snapshot.get("active_visible_frames", 0)) / active_frames
    else:
        visible_ratio = float(raw_snapshot.get("visible_frames", 0)) / total_frames

    player_data = dict(raw_snapshot.get("player") or {})
    player_data["visible_ratio"] = round(visible_ratio, 4)

    report = {
        "available": True,
        "url": url,
        "archetype": resolved_archetype,
        "studio_errors": raw_snapshot.get("studio_errors") or [],
        "page_errors": page_errors,
        "console_errors": console_errors,
        "frames": int(raw_snapshot.get("frames", 0)),
        "canvas": raw_snapshot.get("canvas") or {},
        "timing": raw_snapshot.get("timing") or {},
        "player": player_data,
        "last_frame_passes": raw_snapshot.get("last_frame_passes") or [],
        "framebuffer": {
            "snapshots_captured": len(snapshots),
            "max_entropy": max_entropy,
            "max_contrast": max_contrast,
            "max_non_black_ratio": max_non_black,
            "max_frame_diff_ratio": max_diff,
            "samples": [{"frame": s[0], **s[2]} for s in snapshots],
        },
    }

    passed, failures, summary = evaluate_telemetry_report(report, min_frames=target_frames)
    report["passed"] = passed
    report["failures"] = failures
    report["summary"] = summary
    return report


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Studio v9.5 Headless Browser Framebuffer & Behavioral Telemetry Runner"
    )
    parser.add_argument("--url", default="http://127.0.0.1:3000/index.html", help="Target client URL")
    parser.add_argument("--frames", type=int, default=300, help="Minimum frames to simulate (default: 300)")
    parser.add_argument("--json", action="store_true", help="Emit full JSON telemetry report")
    args = parser.parse_args(argv)

    result = run_headless_telemetry_gauntlet(url=args.url, target_frames=args.frames)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(result["summary"])
        for fail in result.get("failures") or []:
            print(f"  [✗] {fail}")
    return 0 if result.get("passed") else 1


if __name__ == "__main__":
    sys.exit(main())
