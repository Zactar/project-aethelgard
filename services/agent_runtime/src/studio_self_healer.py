"""
Project Aethelgard: Autonomous Self-Healing & Core-Gameplay Protection Engine (v7.0 + Studio v10.0/v10.5)
Automatically inspects and repairs additive milestone plugins (`milestone_v0_2_0.js`+)
on-the-fly during synthesis and QA to guarantee core gameplay systems (archetype-appropriate
render loops, camera framing, core platform arrays, and audio scheduling) are never broken by patches.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from services.agent_runtime.src.archetypes import DEFAULT_ARCHETYPE_ID, load_archetype

STUDIO_V10_RENDER_PASS_HOOKS: Tuple[str, ...] = (
    "renderSky",
    "renderParallax",
    "renderWorldFloor",
    "renderEntities",
    "renderLighting",
    "renderForeground",
    "renderHUD",
    "renderModal",
)
LEGACY_RENDER_HOOKS: Tuple[str, ...] = ("render", "renderPostWorldPass")
ALL_RENDER_HOOKS: Tuple[str, ...] = STUDIO_V10_RENDER_PASS_HOOKS + LEGACY_RENDER_HOOKS

PROTAGONIST_ARCHETYPES = frozenset({"platformer", "vector_arena", "dungeon_25d"})
NON_PROTAGONIST_ARCHETYPES = frozenset({"tactical_grid", "generic_canvas"})

_HOOKS_ALT = "|".join(ALL_RENDER_HOOKS)
_RENDER_PROP_RE = re.compile(
    rf"(?<![a-zA-Z0-9_$.])(?P<hook>{_HOOKS_ALT})\s*:\s*"
    rf"(?:async\s+)?(?:"
    rf"function\b[^{{]*\{{|"
    rf"\([^)]*\)\s*=>\s*\{{?|"
    rf"[a-zA-Z_$][a-zA-Z0-9_$]*\s*=>\s*\{{?|"
    rf"(?!null\b|undefined\b|false\b|0\b)(?P<ref>[a-zA-Z_$][a-zA-Z0-9_$.]*)"
    rf")"
)
_RENDER_METHOD_RE = re.compile(
    rf"(?<![a-zA-Z0-9_$.])(?P<hook>{_HOOKS_ALT})\s*\([^)]*\)\s*\{{"
)

_CANVAS_DRAW_PATTERN = re.compile(
    r"(?:\.(?:fillRect|strokeRect|fillText|strokeText|beginPath|arc|ellipse|"
    r"lineTo|moveTo|rect|roundRect|quadraticCurveTo|bezierCurveTo|fill|stroke|"
    r"drawImage|putImageData)|Assets\.draw|drawArticulatedRunner|drawChahiPolygon)"
)
_PROTAGONIST_RENDER_PATTERN = re.compile(
    r"(?:drawArticulatedRunner|state\.player\b|"
    r"\bplayer\.(?:x|y|vx|vy|angle|pose|width|height)\b|"
    r"\bp\.(?:x|y|vx|vy|angle|pose)\b)"
)
_BOARD_OR_ENTITY_RENDER_PATTERN = re.compile(
    r"\b(?:"
    r"board|grid|hex|hexes|hexGrid|tile|tiles|tilemap|cell|cells|sector|sectors|lattice|"
    r"unit|units|squad|squads|piece|pieces|entity|entities|actor|actors|token|tokens|"
    r"sigil|sigils|pawn|pawns|ally|allies|enemy|enemies|party|faction|factions|node|nodes"
    r")\b",
    re.IGNORECASE,
)
_GENERIC_WORLD_RENDER_PATTERN = re.compile(
    r"(?:state\.world\b|\bw\.(?:entities|objects|items|obstacles|platforms|particles|"
    r"nodes|cells|hexes|units|tiles|grid|board|lattice)\b)"
)
_JS_KEYWORDS = frozenset({
    "if", "for", "while", "switch", "catch", "function", "return", "typeof",
    "new", "delete", "void", "throw", "case", "else", "do", "try", "finally",
    "Math", "Number", "String", "Boolean", "Array", "Object", "JSON", "Date",
})

_CTX_PARAM_NAMES = frozenset({
    "ctx", "context", "c", "g", "canvasctx", "ctx2d", "renderingcontext", "_ctx",
})
_STATE_PARAM_NAMES = frozenset({
    "state", "st", "s", "gamestate", "gs", "appstate", "_state",
})
_UNAMBIGUOUS_NON_CTX_SINGLE_PARAMS = frozenset({
    "state", "st", "gamestate", "gs", "appstate", "_state",
    "dt", "delta", "deltatime", "elapsed", "timestep",
    "engine", "eng", "studio", "studioengine",
})
_ENGINE_PARAM_NAMES = frozenset({"engine", "eng", "studio", "studioengine"})
_DT_PARAM_NAMES = frozenset({"dt", "delta", "deltatime", "elapsed", "timestep"})
_STATE_DESTRUCTURE_KEYS = frozenset({
    "world", "player", "stats", "inventory", "keys", "pointer", "paused", "running", "tick",
})

_RENDER_SIG_PROP_FN_RE = re.compile(
    rf"(?<![a-zA-Z0-9_$.])(?P<hook>{_HOOKS_ALT})\s*:\s*"
    rf"(?:async\s+)?function(?:\s+[a-zA-Z_$][a-zA-Z0-9_$]*)?\s*\((?P<params>[^)]*)\)\s*\{{"
)
_RENDER_SIG_PROP_ARROW_RE = re.compile(
    rf"(?<![a-zA-Z0-9_$.])(?P<hook>{_HOOKS_ALT})\s*:\s*"
    rf"(?:async\s+)?\((?P<params>[^)]*)\)\s*=>"
)
_RENDER_SIG_PROP_SINGLE_ARROW_RE = re.compile(
    rf"(?<![a-zA-Z0-9_$.])(?P<hook>{_HOOKS_ALT})\s*:\s*"
    rf"(?:async\s+)?(?P<params>[a-zA-Z_$][a-zA-Z0-9_$]*)\s*=>"
)
_RENDER_SIG_METHOD_RE = re.compile(
    rf"(?<![a-zA-Z0-9_$.])(?:async\s+)?(?P<hook>{_HOOKS_ALT})\s*\((?P<params>[^)]*)\)\s*\{{"
)


def _mask_js_comments_and_strings(js_code: str) -> str:
    """
    Replaces JS comments (//, /* */) and string/template literals with spaces while
    preserving newlines and exact character indices (1-to-1 offset alignment with `js_code`).
    """
    out: List[str] = []
    i = 0
    n = len(js_code)
    state = "CODE"
    escaped = False

    while i < n:
        ch = js_code[i]
        nxt = js_code[i + 1] if i + 1 < n else ""

        if state == "LINE_COMMENT":
            if ch == "\n":
                state = "CODE"
                out.append("\n")
            else:
                out.append(" ")
            i += 1
            continue

        if state == "BLOCK_COMMENT":
            if ch == "*" and nxt == "/":
                state = "CODE"
                out.append("  ")
                i += 2
                continue
            out.append("\n" if ch == "\n" else " ")
            i += 1
            continue

        if state in ("SINGLE_Q", "DOUBLE_Q", "TEMPLATE"):
            out.append("\n" if ch == "\n" else " ")
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif (
                (state == "SINGLE_Q" and ch == "'")
                or (state == "DOUBLE_Q" and ch == '"')
                or (state == "TEMPLATE" and ch == "`")
            ):
                state = "CODE"
            i += 1
            continue

        if ch == "/" and nxt == "/":
            state = "LINE_COMMENT"
            out.append("  ")
            i += 2
            continue
        if ch == "/" and nxt == "*":
            state = "BLOCK_COMMENT"
            out.append("  ")
            i += 2
            continue
        if ch == "'":
            state = "SINGLE_Q"
            out.append(" ")
            i += 1
            continue
        if ch == '"':
            state = "DOUBLE_Q"
            out.append(" ")
            i += 1
            continue
        if ch == "`":
            state = "TEMPLATE"
            out.append(" ")
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def _split_top_level_commas(text: str) -> List[str]:
    """Splits a JS parameter or argument list on top-level commas, respecting nesting."""
    stripped = text.strip()
    if not stripped:
        return []
    parts: List[str] = []
    buf: List[str] = []
    depth = 0
    for ch in text:
        if ch in "({[":
            depth += 1
            buf.append(ch)
        elif ch in ")}]":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _normalize_param_token(param_raw: str) -> str:
    """Extracts the normalized base parameter token (stripping default values)."""
    s = param_raw.strip()
    if s.startswith("..."):
        return "..."
    # Strip default assignment at nesting depth 0
    depth = 0
    for idx, ch in enumerate(s):
        if ch in "({[":
            depth += 1
        elif ch in ")}]":
            depth = max(0, depth - 1)
        elif ch == "=" and depth == 0:
            s = s[:idx].strip()
            break
    return s.lower()


def _is_state_destructure(param_norm: str) -> bool:
    if not (param_norm.startswith("{") and param_norm.endswith("}")):
        return False
    keys = re.findall(r"[a-zA-Z_$][a-zA-Z0-9_$]*", param_norm)
    return any(k.lower() in _STATE_DESTRUCTURE_KEYS for k in keys)


def _strip_js_comments(js_code: str) -> str:
    """Strips // and /* ... */ JS comments while preserving string/template literals."""
    out: List[str] = []
    i = 0
    n = len(js_code)
    state = "CODE"
    escaped = False

    while i < n:
        ch = js_code[i]
        nxt = js_code[i + 1] if i + 1 < n else ""

        if state == "LINE_COMMENT":
            if ch == "\n":
                state = "CODE"
                out.append("\n")
            i += 1
            continue

        if state == "BLOCK_COMMENT":
            if ch == "*" and nxt == "/":
                state = "CODE"
                out.append(" ")
                i += 2
                continue
            if ch == "\n":
                out.append("\n")
            i += 1
            continue

        if state in ("SINGLE_Q", "DOUBLE_Q", "TEMPLATE"):
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif (state == "SINGLE_Q" and ch == "'") or (state == "DOUBLE_Q" and ch == '"') or (state == "TEMPLATE" and ch == "`"):
                state = "CODE"
            i += 1
            continue

        if ch == "/" and nxt == "/":
            state = "LINE_COMMENT"
            i += 2
            continue
        if ch == "/" and nxt == "*":
            state = "BLOCK_COMMENT"
            i += 2
            continue
        if ch == "'":
            state = "SINGLE_Q"
            out.append(ch)
            i += 1
            continue
        if ch == '"':
            state = "DOUBLE_Q"
            out.append(ch)
            i += 1
            continue
        if ch == "`":
            state = "TEMPLATE"
            out.append(ch)
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def _extract_balanced_brace_block(code: str, open_brace_idx: int) -> Optional[str]:
    """Extracts a balanced `{ ... }` block starting at `open_brace_idx` (comment-stripped JS)."""
    if open_brace_idx < 0 or open_brace_idx >= len(code) or code[open_brace_idx] != "{":
        return None
    depth = 0
    state = "CODE"
    escaped = False
    for idx in range(open_brace_idx, len(code)):
        ch = code[idx]
        if state in ("SINGLE_Q", "DOUBLE_Q", "TEMPLATE"):
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif (state == "SINGLE_Q" and ch == "'") or (state == "DOUBLE_Q" and ch == '"') or (state == "TEMPLATE" and ch == "`"):
                state = "CODE"
            continue
        if ch == "'":
            state = "SINGLE_Q"
        elif ch == '"':
            state = "DOUBLE_Q"
        elif ch == "`":
            state = "TEMPLATE"
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return code[open_brace_idx : idx + 1]
    return None


def _extract_helper_body(stripped_code: str, helper_name: str) -> Optional[str]:
    """Locates the balanced body of a same-file helper function or module method named `helper_name`."""
    esc = re.escape(helper_name)
    patterns = (
        re.compile(rf"\bfunction\s+{esc}\s*\([^)]*\)\s*\{{"),
        re.compile(rf"(?<![a-zA-Z0-9_$.]){esc}\s*:\s*(?:async\s+)?(?:function\b[^{{]*|\([^)]*\)\s*=>\s*)\{{"),
        re.compile(rf"(?<![a-zA-Z0-9_$.]){esc}\s*\([^)]*\)\s*\{{"),
        re.compile(rf"\b(?:const|let|var)\s+{esc}\s*=\s*(?:async\s+)?(?:function\b[^{{]*|\([^)]*\)\s*=>\s*|[a-zA-Z_$][a-zA-Z0-9_$]*\s*=>\s*)\{{"),
    )
    for pat in patterns:
        m = pat.search(stripped_code)
        if m:
            block = _extract_balanced_brace_block(stripped_code, m.end() - 1)
            if block:
                return block
    return None


class StudioSelfHealer:
    """Detects and auto-repairs cross-milestone core gameplay regressions."""

    @classmethod
    def detect_render_hooks(cls, js_code: str) -> List[str]:
        """
        Detects all recognized Studio v10.0 multi-pass hooks and legacy render hooks
        (`render`, `renderPostWorldPass`) declared in a plugin file.
        """
        hooks, _ = cls._extract_render_scope(js_code)
        return hooks

    @classmethod
    def _extract_render_scope(cls, js_code: str) -> Tuple[List[str], str]:
        """
        Extracts recognized render hook names and their effective render code scope
        (hook bodies plus 1-hop same-file helper functions invoked by those hooks).
        """
        stripped = _strip_js_comments(js_code)
        found_hooks: List[str] = []
        body_chunks: List[str] = []
        ref_helpers: List[str] = []

        def _record_hook(name: str) -> None:
            if name not in found_hooks:
                found_hooks.append(name)

        for m in _RENDER_PROP_RE.finditer(stripped):
            hook = m.group("hook")
            _record_hook(hook)
            matched_text = m.group(0)
            if matched_text.endswith("{"):
                block = _extract_balanced_brace_block(stripped, m.end() - 1)
                if block:
                    body_chunks.append(block)
            elif "=>" in matched_text:
                # Concise expression arrow: capture until comma/semicolon/newline
                tail = stripped[m.end() : m.end() + 400]
                end_match = re.search(r"[;\n]", tail)
                body_chunks.append(tail[: end_match.start()] if end_match else tail)
            else:
                ref = (m.group("ref") or "").split(".")[-1]
                if ref:
                    ref_helpers.append(ref)

        for m in _RENDER_METHOD_RE.finditer(stripped):
            hook = m.group("hook")
            _record_hook(hook)
            block = _extract_balanced_brace_block(stripped, m.end() - 1)
            if block:
                body_chunks.append(block)

        # Resolve referenced function identifiers and 1-hop same-file helper calls
        combined_direct = "\n".join(body_chunks)
        called_helpers = set(ref_helpers)
        for call_m in re.finditer(r"(?:(?<![a-zA-Z0-9_$.])|this\.)([a-zA-Z_$][a-zA-Z0-9_$]*)\s*\(", combined_direct):
            ident = call_m.group(1)
            if ident not in _JS_KEYWORDS and ident not in ALL_RENDER_HOOKS:
                called_helpers.add(ident)

        for helper_name in sorted(called_helpers):
            helper_body = _extract_helper_body(stripped, helper_name)
            if helper_body:
                body_chunks.append(helper_body)

        return found_hooks, "\n".join(body_chunks)

    @classmethod
    def _validate_v1_render_loop(cls, raw_code: str, archetype_id: str) -> Tuple[bool, List[str], str]:
        """
        Archetype-aware (Studio v10.5) & multi-pass-aware (Studio v10.0) validation of
        `milestone_v0_1_0.js`'s core render loop.
        """
        found_hooks, render_scope = cls._extract_render_scope(raw_code)
        has_canvas_draw = bool(_CANVAS_DRAW_PATTERN.search(render_scope))

        if archetype_id in PROTAGONIST_ARCHETYPES:
            has_protagonist = bool(_PROTAGONIST_RENDER_PATTERN.search(render_scope))
            if not found_hooks or not has_canvas_draw or not has_protagonist:
                return (
                    False,
                    found_hooks,
                    (
                        "Core Gameplay QA Failed: milestone_v0_1_0.js missing protagonist/player render loop "
                        f"(archetype={archetype_id}, hooks={found_hooks or ['none']})."
                    ),
                )
            return True, found_hooks, ""

        if not found_hooks:
            return (
                False,
                found_hooks,
                (
                    "Core Gameplay QA Failed: milestone_v0_1_0.js missing render loop "
                    f"(expected Studio v10.0 pass hooks or legacy render() for archetype '{archetype_id}')."
                ),
            )

        has_board_or_entity = bool(_BOARD_OR_ENTITY_RENDER_PATTERN.search(render_scope))
        if archetype_id == "tactical_grid":
            if not has_canvas_draw or not has_board_or_entity:
                return (
                    False,
                    found_hooks,
                    (
                        "Core Gameplay QA Failed: milestone_v0_1_0.js missing tactical_grid "
                        f"board/grid/hex/unit render loop (hooks={found_hooks})."
                    ),
                )
            return True, found_hooks, ""

        # `generic_canvas` (and any future non-protagonist archetype)
        has_protagonist = bool(_PROTAGONIST_RENDER_PATTERN.search(render_scope))
        has_generic_world = bool(_GENERIC_WORLD_RENDER_PATTERN.search(render_scope))
        if not has_canvas_draw or not (has_board_or_entity or has_protagonist or has_generic_world):
            return (
                False,
                found_hooks,
                (
                    f"Core Gameplay QA Failed: milestone_v0_1_0.js missing {archetype_id} "
                    f"playfield/entity render loop (hooks={found_hooks})."
                ),
            )
        return True, found_hooks, ""

    @classmethod
    def _iter_render_hook_signatures(cls, js_code: str) -> List[Dict[str, Any]]:
        """
        Locates all Studio v10.0 multi-pass and legacy render hook declarations with
        exact 1-to-1 character spans into `js_code` (immune to comments and strings).
        """
        masked = _mask_js_comments_and_strings(js_code)
        seen_spans = set()
        results: List[Dict[str, Any]] = []

        patterns = (
            ("prop_fn", _RENDER_SIG_PROP_FN_RE),
            ("prop_arrow", _RENDER_SIG_PROP_ARROW_RE),
            ("prop_single_arrow", _RENDER_SIG_PROP_SINGLE_ARROW_RE),
            ("method", _RENDER_SIG_METHOD_RE),
        )
        for style, pat in patterns:
            for m in pat.finditer(masked):
                if style == "method":
                    prefix = masked[max(0, m.start() - 24) : m.start()]
                    if re.search(r"\b(?:function|return|new|else|case)\s+$", prefix):
                        continue
                p_start, p_end = m.span("params")
                hook = m.group("hook")
                span_key = (hook, p_start, p_end)
                if span_key in seen_spans:
                    continue
                seen_spans.add(span_key)
                raw_params_text = js_code[p_start:p_end]
                raw_params = _split_top_level_commas(raw_params_text)
                results.append(
                    {
                        "hook": hook,
                        "style": style,
                        "match_start": m.start(),
                        "match_end": m.end(),
                        "param_start": p_start,
                        "param_end": p_end,
                        "raw_params_text": raw_params_text,
                        "raw_params": raw_params,
                    }
                )

        results.sort(key=lambda item: item["match_start"])
        return results

    @classmethod
    def audit_render_signatures(cls, js_code: str) -> List[Dict[str, Any]]:
        """
        Audits all Studio v10.0 declarative pass hooks (`renderSky`..`renderModal`) and
        legacy render hooks (`render`, `renderPostWorldPass`) for swapped `(state, ctx)`
        or otherwise invalid parameter signatures.
        """
        issues: List[Dict[str, Any]] = []
        for entry in cls._iter_render_hook_signatures(js_code):
            hook = entry["hook"]
            raw_params: List[str] = entry["raw_params"]
            norm_params = [_normalize_param_token(p) for p in raw_params]

            if not norm_params or norm_params[0] == "...":
                continue

            if len(norm_params) > 3:
                issues.append(
                    {
                        **entry,
                        "kind": "invalid",
                        "repairable": False,
                        "reason": (
                            f"{hook}({', '.join(raw_params)}) declares {len(norm_params)} parameters; "
                            "expected (ctx, state, engine)"
                        ),
                    }
                )
                continue

            p0 = norm_params[0]
            if len(norm_params) == 1:
                if _is_state_destructure(p0) or p0 in _UNAMBIGUOUS_NON_CTX_SINGLE_PARAMS:
                    issues.append(
                        {
                            **entry,
                            "kind": "invalid",
                            "repairable": False,
                            "reason": (
                                f"{hook}({raw_params[0]}) binds '{raw_params[0]}' to arg #1 (which is Canvas 2D ctx); "
                                "expected (ctx, state, engine)"
                            ),
                        }
                    )
                continue

            p1 = norm_params[1]
            p2 = norm_params[2] if len(norm_params) >= 3 else ""

            # Deterministically repairable swapped `(state, ctx[, engine])`
            if (
                p0 in _STATE_PARAM_NAMES
                and p1 in _CTX_PARAM_NAMES
                and (not p2 or p2 not in (_CTX_PARAM_NAMES | _STATE_PARAM_NAMES | _DT_PARAM_NAMES))
            ):
                repaired = f"{raw_params[1]}, {raw_params[0]}" + (f", {raw_params[2]}" if len(raw_params) == 3 else "")
                issues.append(
                    {
                        **entry,
                        "kind": "swapped",
                        "repairable": True,
                        "replacement_params": repaired,
                        "reason": (
                            f"{hook}({', '.join(raw_params)}) swaps (state, ctx); "
                            f"expected ({repaired})"
                        ),
                    }
                )
                continue

            # Unrepairable invalid render* signatures
            invalid_reason: Optional[str] = None
            if p0 in _DT_PARAM_NAMES:
                invalid_reason = f"{hook}({', '.join(raw_params)}) uses delta-time '{raw_params[0]}' as arg #1; render hooks receive (ctx, state, engine)"
            elif p0 in _ENGINE_PARAM_NAMES:
                invalid_reason = f"{hook}({', '.join(raw_params)}) uses engine '{raw_params[0]}' as arg #1; expected (ctx, state, engine)"
            elif p0 in _STATE_PARAM_NAMES or _is_state_destructure(p0):
                invalid_reason = f"{hook}({', '.join(raw_params)}) uses state '{raw_params[0]}' as arg #1; expected (ctx, state, engine)"
            elif p1 in _CTX_PARAM_NAMES or p2 in _CTX_PARAM_NAMES:
                invalid_reason = f"{hook}({', '.join(raw_params)}) places ctx outside arg #1; expected (ctx, state, engine)"
            elif p1 in _ENGINE_PARAM_NAMES and p2 in _STATE_PARAM_NAMES:
                invalid_reason = f"{hook}({', '.join(raw_params)}) swaps (engine, state); expected (ctx, state, engine)"
            elif p1 in _DT_PARAM_NAMES or p2 in _DT_PARAM_NAMES:
                invalid_reason = f"{hook}({', '.join(raw_params)}) includes delta-time param; render hooks receive (ctx, state, engine)"

            if invalid_reason:
                issues.append(
                    {
                        **entry,
                        "kind": "invalid",
                        "repairable": False,
                        "reason": invalid_reason,
                    }
                )

        return issues

    @classmethod
    def heal_render_signatures(cls, js_code: str) -> Tuple[str, List[str]]:
        """
        Deterministically repairs swapped `(state, ctx[, engine])` parameter lists on any
        Studio v10.0 declarative pass hook or legacy render hook. Idempotent on re-run.
        """
        swapped = [item for item in cls.audit_render_signatures(js_code) if item.get("repairable")]
        if not swapped:
            return js_code, []

        repairs: List[str] = []
        healed = js_code
        # Apply in reverse character offset order so earlier indices remain valid
        for item in sorted(swapped, key=lambda x: x["param_start"], reverse=True):
            p_start = item["param_start"]
            p_end = item["param_end"]
            healed = healed[:p_start] + item["replacement_params"] + healed[p_end:]
            repairs.append(f"swapped-render-params:{item['hook']}")

        repairs.reverse()
        return healed, repairs

    @classmethod
    def _find_missing_ctx_fg_silhouette_calls(cls, js_code: str) -> List[Dict[str, Any]]:
        """
        Detects 1-argument calls like `engine.Assets.drawForegroundSilhouettePass(1.35)`
        that omit the mandatory first `ctx` argument (`ctx.save is not a function`).
        """
        masked = _mask_js_comments_and_strings(js_code)
        call_prefix_re = re.compile(
            r"(?:(?:window\.)?(?:StudioEngine|engine)\.)?Assets\.drawForegroundSilhouettePass\s*\("
        )
        findings: List[Dict[str, Any]] = []
        for m in call_prefix_re.finditer(masked):
            open_idx = m.end() - 1
            depth = 0
            close_idx = -1
            for idx in range(open_idx, len(masked)):
                ch = masked[idx]
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        close_idx = idx
                        break
            if close_idx <= open_idx:
                continue
            raw_args_text = js_code[open_idx + 1 : close_idx]
            args = _split_top_level_commas(raw_args_text)
            if len(args) != 1:
                continue
            first_norm = _normalize_param_token(args[0])
            if first_norm in _CTX_PARAM_NAMES or first_norm.endswith(".ctx"):
                continue
            findings.append(
                {
                    "open_idx": open_idx,
                    "close_idx": close_idx,
                    "arg_text": args[0],
                    "ctx_ident": cls._resolve_enclosing_ctx_ident(js_code, open_idx),
                }
            )
        return findings

    @classmethod
    def _resolve_enclosing_ctx_ident(cls, js_code: str, call_pos: int) -> str:
        """Resolves the active `ctx` parameter name of the render hook enclosing `call_pos`."""
        hooks = cls._iter_render_hook_signatures(js_code)
        enclosing = None
        for h in hooks:
            if h["match_start"] <= call_pos:
                enclosing = h
            else:
                break
        if enclosing and enclosing["raw_params"]:
            first_raw = enclosing["raw_params"][0].strip()
            if _normalize_param_token(first_raw) in _CTX_PARAM_NAMES and re.match(r"^[a-zA-Z_$][a-zA-Z0-9_$]*$", first_raw):
                return first_raw
        return "ctx"

    @classmethod
    def heal_missing_ctx_asset_calls(cls, js_code: str) -> Tuple[str, List[str]]:
        """
        Deterministically injects the missing `ctx` first argument into 1-arg
        `Assets.drawForegroundSilhouettePass(cameraX)` calls (e.g. `drawForegroundSilhouettePass(1.35)`
        -> `drawForegroundSilhouettePass(ctx, 1.35)`). Idempotent on re-run.
        """
        findings = cls._find_missing_ctx_fg_silhouette_calls(js_code)
        if not findings:
            return js_code, []

        healed = js_code
        repairs: List[str] = []
        for f in sorted(findings, key=lambda x: x["open_idx"], reverse=True):
            open_idx = f["open_idx"]
            close_idx = f["close_idx"]
            healed = (
                healed[: open_idx + 1]
                + f"{f['ctx_ident']}, {f['arg_text']}"
                + healed[close_idx:]
            )
            repairs.append("injected-ctx-arg:drawForegroundSilhouettePass")
        return healed, repairs

    @classmethod
    def heal_plugin_code(cls, plugin_name: str, js_code: str) -> Tuple[str, List[str]]:
        repairs: List[str] = []

        # 0. Universal Studio v10.0 signature & Assets ctx-arg repairs (applies to ALL plugins including v0.1.0!)
        js_code, sig_repairs = cls.heal_render_signatures(js_code)
        repairs.extend(sig_repairs)
        js_code, asset_repairs = cls.heal_missing_ctx_asset_calls(js_code)
        repairs.extend(asset_repairs)

        if plugin_name == "milestone_v0_1_0.js":
            return js_code, repairs

        # 1. Heal Full-Viewport Opaque `fillRect` Wipes in v0.2.0+ (Prevents erasing v0.1.0 world/player)
        full_wipe_pattern = re.compile(
            r"(ctx\.fillRect\(\s*0\s*,\s*(?:0|36|48)\s*,\s*800\s*,\s*(?:504|552|564|600)\s*\)\s*;)"
        )
        if full_wipe_pattern.search(js_code) and "modal" not in js_code.lower():
            js_code = full_wipe_pattern.sub(
                r"/* [SelfHealer v7.0: stripped full-viewport fillRect wipe to preserve v0.1.0 world & player] */",
                js_code
            )
            repairs.append("stripped-fullscreen-fillRect-wipe")

        # 2. Heal Absolute CameraY Hijacking (`w.cameraY = p.y - ...` -> relative offset clamp)
        cam_hijack_pattern = re.compile(
            r"((?:w|world|state\.world)\.cameraY\s*=\s*[^;]*?(?:p|player)\.y[^;]*;)"
        )
        if cam_hijack_pattern.search(js_code):
            js_code = cam_hijack_pattern.sub(
                r"/* [SelfHealer v7.0: prevented absolute cameraY override] */",
                js_code
            )
            repairs.append("healed-cameraY-offscreen-override")

        # 3. Heal Destructive Platform Array Re-Initialization (`w.platforms = []`)
        plat_wipe_pattern = re.compile(
            r"(?:w|world|state\.world)\.platforms\s*=\s*\[\s*\]\s*;"
        )
        if plat_wipe_pattern.search(js_code):
            js_code = plat_wipe_pattern.sub(
                r"/* [SelfHealer v7.0: preserved v0.1.0 w.platforms array] */",
                js_code
            )
            repairs.append("preserved-core-platforms-array")

        return js_code, repairs

    @classmethod
    def verify_core_gameplay_invariants(
        cls,
        plugin_files: List[Path],
        archetype: Optional[str] = None,
        auto_heal: bool = True,
    ) -> Tuple[bool, str]:
        """
        Verifies that:
        1. `milestone_v0_1_0.js` renders an archetype-appropriate playfield/entity or protagonist loop
           via Studio v10.0 multi-pass hooks (`renderSky`..`renderModal`) or legacy `render`/`renderPostWorldPass`.
        2. All plugins (`v0.1.0` and `v0.2.0+`) have valid `(ctx, state, engine)` render hook signatures
           and valid `Assets.drawForegroundSilhouettePass(ctx, cameraX)` calls (auto-healing swapped
           `(state, ctx)` and missing-`ctx` calls when `auto_heal=True`, and failing hard on unrepairable
           or unhealed invalid signatures).
        3. All `v0.2.0+` plugins have been scanned and healed of screen-wipes and camera hijacks.
        """
        arch_id = (
            str(load_archetype(archetype).get("archetype_id") or DEFAULT_ARCHETYPE_ID)
            if archetype
            else DEFAULT_ARCHETYPE_ID
        )
        healed_summary: List[str] = []
        sig_failures: List[str] = []
        v1_present = False
        v1_ok = False
        v1_hooks: List[str] = []
        v1_err = ""

        for pf in plugin_files:
            raw = pf.read_text(encoding="utf-8")
            current = raw
            if auto_heal:
                healed_code, actions = cls.heal_plugin_code(pf.name, raw)
                if actions:
                    pf.write_text(healed_code, encoding="utf-8")
                    healed_summary.append(f"{pf.name}:{','.join(actions)}")
                    current = healed_code

            remaining_sig_issues = cls.audit_render_signatures(current)
            for issue in remaining_sig_issues:
                sig_failures.append(f"{pf.name}:{issue['reason']}")

            missing_ctx_calls = cls._find_missing_ctx_fg_silhouette_calls(current)
            for call in missing_ctx_calls:
                sig_failures.append(
                    f"{pf.name}:Assets.drawForegroundSilhouettePass({call['arg_text']}) omits mandatory first ctx argument"
                )

            if pf.name == "milestone_v0_1_0.js":
                v1_present = True
                v1_ok, v1_hooks, v1_err = cls._validate_v1_render_loop(current, arch_id)

        if sig_failures:
            return (
                False,
                "Core Gameplay QA Failed: Invalid render hook signature(s) — "
                + "; ".join(sig_failures),
            )

        if plugin_files and not v1_present:
            if arch_id in PROTAGONIST_ARCHETYPES:
                return (
                    False,
                    f"Core Gameplay QA Failed: milestone_v0_1_0.js missing protagonist/player render loop (milestone_v0_1_0.js not found; archetype={arch_id}).",
                )
            return (
                False,
                f"Core Gameplay QA Failed: milestone_v0_1_0.js missing render loop (milestone_v0_1_0.js not found; archetype={arch_id}).",
            )

        if plugin_files and not v1_ok:
            return False, v1_err

        heal_msg = f"Auto-Healed: {healed_summary}" if healed_summary else "0 regressions"
        hooks_msg = ",".join(v1_hooks) if v1_hooks else "none"
        return (
            True,
            f"Core-Gameplay & Self-Healing QA v7.0 Verified (archetype={arch_id}; hooks={hooks_msg}; {heal_msg})",
        )
