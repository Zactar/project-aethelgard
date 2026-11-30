"""
tools/checkpoint_studio_v9.py
Pure-Python Studio v9.0 patcher, ChaosQA health checker, and full-workspace Git checkpointer.

Stages:
  1. Verifies/installs Studio v9.0 PlaytestInspector (`playtest_inspector.py`).
  2. Hardens `tools/validate_webapp.py` (`import json`) & replaces hardcoded
     `Path("/workspaces/project-aethelgard...")` calls with dynamic repo-root resolution.
  3. AST-wires `AestheticCritiqueEngine.format_prompt_directive()` into
     `services/agent_runtime/src/autonomous_authoring.py` (variable-name agnostic)
     and live-smoke-tests the directive call.
  4. Runs `py_compile`, `DeliverableStatus` enum audit, `.github/workflows` CI audit,
     Port 3000 readiness check, `tools/manage.py` status/roadmap/budget, and `validate_webapp.py`.
  5. Guards against unignored secret files, stages the full workspace (`git add -A`),
     commits cleanly, and pushes to `origin main` when `--push` is passed.
"""

from __future__ import annotations

import argparse
import ast
import importlib
import inspect
import json
import py_compile
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import List, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def banner(title: str) -> None:
    print(f"\n{'=' * 74}\n  {title}\n{'=' * 74}")


def run_cmd(cmd: List[str], check: bool = True, capture: bool = False) -> subprocess.CompletedProcess:
    print(f"  $ {' '.join(cmd)}")
    return subprocess.run(
        cmd,
        cwd=str(ROOT),
        check=check,
        text=True,
        capture_output=capture,
    )


# ---------------------------------------------------------------------------
# Stage 1: Verify / Install Studio v9.0 PlaytestInspector
# ---------------------------------------------------------------------------
def ensure_playtest_inspector_v9(dry_run: bool) -> None:
    banner("STAGE 1/5 — Studio v9.0 PlaytestInspector Verification")
    inspector_path = ROOT / "services" / \
        "agent_runtime" / "src" / "playtest_inspector.py"
    installer_path = ROOT / "tools" / "install_playtest_inspector_v9.py"

    if inspector_path.exists():
        print(f"[✓] Found {inspector_path.relative_to(ROOT)}")
        return

    if not installer_path.exists():
        raise FileNotFoundError(
            f"Missing both {inspector_path.relative_to(ROOT)} and {installer_path.relative_to(ROOT)}."
        )

    if dry_run:
        print(
            f"[DRY-RUN] Would execute: python3 {installer_path.relative_to(ROOT)}")
        return

    print(
        f"[→] Installing Studio v9.0 PlaytestInspector via {installer_path.relative_to(ROOT)}...")
    run_cmd([sys.executable, str(installer_path)], check=True)
    if not inspector_path.exists():
        raise RuntimeError(
            "Installer completed, but playtest_inspector.py was not created.")
    print(f"[✓] Installed {inspector_path.relative_to(ROOT)}")


# ---------------------------------------------------------------------------
# Stage 2: Ensure `import json` & Dynamic Repo-Root Paths for CI Portability
# ---------------------------------------------------------------------------
def harden_paths_and_imports(dry_run: bool) -> None:
    banner("STAGE 2/5 — Pure-Python Import & CI Path Portability Hardening")
    vw_path = ROOT / "tools" / "validate_webapp.py"
    if vw_path.exists():
        src = vw_path.read_text(encoding="utf-8")
        tree = ast.parse(src)
        has_json_import = any(
            isinstance(node, ast.Import) and any(
                alias.name == "json" for alias in node.names)
            for node in tree.body
        )
        if not has_json_import:
            lines = src.splitlines(keepends=True)
            insert_idx = 0
            for i, line in enumerate(lines):
                if line.startswith(("import ", "from ")) and "__future__" not in line:
                    insert_idx = i
                    break
            lines.insert(insert_idx, "import json\n")
            updated = "".join(lines)
            ast.parse(updated)
            if dry_run:
                print(
                    "[DRY-RUN] Would add top-level `import json` to tools/validate_webapp.py")
            else:
                vw_path.write_text(updated, encoding="utf-8")
                print(
                    "[✓] Added missing top-level `import json` to tools/validate_webapp.py")
        else:
            print("[✓] tools/validate_webapp.py already has top-level `import json`")

    # Replace Path("/workspaces/project-aethelgard...") with dynamic Path(__file__).resolve().parents[N]
    path_pattern = re.compile(
        r"""Path\(\s*['"]/workspaces/project-aethelgard(?:/([^'"]+))?['"]\s*\)"""
    )
    scan_dirs = [ROOT / "tools", ROOT / "services" / "agent_runtime" / "src"]
    patched_files = 0

    for d in scan_dirs:
        if not d.exists():
            continue
        for py_file in sorted(d.glob("*.py")):
            if py_file.name == Path(__file__).name:
                continue
            src = py_file.read_text(encoding="utf-8")
            if "/workspaces/project-aethelgard" not in src:
                continue
            depth = len(py_file.relative_to(ROOT).parts) - 1

            def _repl(match: re.Match) -> str:
                subpath = match.group(1)
                base_expr = f"Path(__file__).resolve().parents[{depth}]"
                return f'({base_expr} / "{subpath}")' if subpath else base_expr

            updated, count = path_pattern.subn(_repl, src)
            if count > 0 and updated != src:
                ast.parse(updated)
                rel = py_file.relative_to(ROOT)
                if dry_run:
                    print(
                        f"[DRY-RUN] Would dynamically harden {count} hardcoded Path(...) in {rel}")
                else:
                    py_file.write_text(updated, encoding="utf-8")
                    print(
                        f"[✓] Hardened {count} hardcoded Path(...) in {rel} for GitHub Actions portability")
                patched_files += 1

    if patched_files == 0:
        print("[✓] Zero hardcoded Path('/workspaces/project-aethelgard') calls remaining in tools/ or services/")


# ---------------------------------------------------------------------------
# Stage 3: AST-Wire AestheticCritiqueEngine into autonomous_authoring.py
# ---------------------------------------------------------------------------
def _char_index_from_ast_pos(lines: List[str], lineno: int, col_offset_bytes: int) -> int:
    prefix_len = sum(len(lines[i]) for i in range(lineno - 1))
    line_bytes = lines[lineno - 1].encode("utf-8")
    char_col = len(line_bytes[:col_offset_bytes].decode("utf-8"))
    return prefix_len + char_col


def _discover_gateway_methods() -> Set[str]:
    methods = {"generate", "generate_json", "generate_text",
               "complete", "call", "invoke", "chat"}
    gw_path = ROOT / "services" / "agent_runtime" / "src" / "llm_gateway.py"
    if gw_path.exists():
        try:
            tree = ast.parse(gw_path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    for item in node.body:
                        if isinstance(item, ast.FunctionDef) and not item.name.startswith("_"):
                            if any(k in item.name.lower() for k in ("gen", "call", "comp", "ask", "json", "run")):
                                methods.add(item.name)
        except Exception:
            pass
    return methods


HELPER_BLOCK = '''
def _with_aesthetic_directive(prompt_text: str) -> str:
    """Studio v8.0/v9.0 hook: appends AestheticCritiqueEngine Visual Fidelity directives to RFC prompts."""
    try:
        import inspect as _inspect
        from pathlib import Path as _Path
        from services.agent_runtime.src.aesthetic_critique_engine import AestheticCritiqueEngine

        _root = _Path(__file__).resolve().parents[3]
        _init_params = [
            p for p in _inspect.signature(AestheticCritiqueEngine.__init__).parameters.values()
            if p.name != "self"
            and p.default is _inspect.Parameter.empty
            and p.kind in (_inspect.Parameter.POSITIONAL_ONLY, _inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        if not _init_params:
            _eng = AestheticCritiqueEngine()
        else:
            _arg = (_root / "web_client") if "web" in _init_params[0].name.lower() else _root
            _eng = AestheticCritiqueEngine(_arg)

        _fn = _eng.format_prompt_directive
        _req_params = [
            p for p in _inspect.signature(_fn).parameters.values()
            if p.default is _inspect.Parameter.empty
            and p.kind in (_inspect.Parameter.POSITIONAL_ONLY, _inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        if not _req_params:
            _directive = _fn()
        else:
            _directive = ""
            for _audit_m in ("critique_workspace", "evaluate_workspace", "audit_workspace", "evaluate", "audit", "analyze"):
                if hasattr(_eng, _audit_m):
                    _directive = _fn(getattr(_eng, _audit_m)())
                    break

        if isinstance(_directive, str) and _directive.strip() and _directive.strip() not in prompt_text:
            return f"{prompt_text}\\n\\n{_directive.strip()}"
    except Exception as _exc:
        print(f"[AestheticCritiqueEngine] Authoring prompt hook skipped: {_exc}")
    return prompt_text
'''


def wire_aesthetic_critique_into_authoring(dry_run: bool) -> None:
    banner("STAGE 3/5 — Wire AestheticCritiqueEngine into autonomous_authoring.py")
    aa_path = ROOT / "services" / "agent_runtime" / "src" / "autonomous_authoring.py"
    ace_path = ROOT / "services" / "agent_runtime" / \
        "src" / "aesthetic_critique_engine.py"

    if not aa_path.exists():
        raise FileNotFoundError(f"Missing {aa_path.relative_to(ROOT)}")
    if not ace_path.exists():
        raise FileNotFoundError(f"Missing {ace_path.relative_to(ROOT)}")

    src = aa_path.read_text(encoding="utf-8")
    if "format_prompt_directive" in src or "_with_aesthetic_directive" in src:
        print("[✓] AestheticCritiqueEngine prompt directive hook is already active in autonomous_authoring.py")
        return

    tree = ast.parse(src)
    gw_methods = _discover_gateway_methods()
    target_arg_nodes: List[ast.AST] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in gw_methods:
                # Prefer explicit prompt/user_prompt/contents keyword if present, else first positional arg
                chosen: Optional[ast.AST] = None
                for kw in node.keywords:
                    if kw.arg in ("prompt", "user_prompt", "contents", "prompt_text"):
                        chosen = kw.value
                        break
                if chosen is None and node.args:
                    chosen = node.args[0]
                if chosen is not None and hasattr(chosen, "end_lineno"):
                    target_arg_nodes.append(chosen)

    if not target_arg_nodes:
        raise RuntimeError(
            "Could not automatically locate LLM gateway call in autonomous_authoring.py; "
            f"checked gateway methods: {sorted(gw_methods)}"
        )

    lines = src.splitlines(keepends=True)
    spans: List[Tuple[int, int]] = []
    for arg_node in target_arg_nodes:
        start = _char_index_from_ast_pos(
            lines, arg_node.lineno, arg_node.col_offset)
        end = _char_index_from_ast_pos(
            lines, arg_node.end_lineno, arg_node.end_col_offset)
        spans.append((start, end))

    # Apply replacements back-to-front so earlier character offsets never shift
    patched = src
    for start, end in sorted(set(spans), key=lambda s: s[0], reverse=True):
        orig_expr = patched[start:end]
        patched = f"{patched[:start]}_with_aesthetic_directive({orig_expr}){patched[end:]}"

    # Insert helper right before the first class definition (after imports/constants)
    patched_tree = ast.parse(patched)
    patched_lines = patched.splitlines(keepends=True)
    insert_line = len(patched_lines)
    for node in patched_tree.body:
        if isinstance(node, ast.ClassDef):
            insert_line = node.lineno - 1
            break

    patched_lines.insert(insert_line, HELPER_BLOCK + "\n\n")
    final_src = "".join(patched_lines)
    ast.parse(final_src)

    if dry_run:
        print(
            f"[DRY-RUN] Would inject `_with_aesthetic_directive(...)` around "
            f"{len(set(spans))} LLM gateway call(s) in autonomous_authoring.py"
        )
        return

    aa_path.write_text(final_src, encoding="utf-8")
    mod = importlib.import_module(
        "services.agent_runtime.src.autonomous_authoring")
    importlib.reload(mod)
    sample_out = mod._with_aesthetic_directive("SMOKE_PROMPT_HEADER")
    injected = len(sample_out) > len("SMOKE_PROMPT_HEADER")
    print(
        f"[✓] Wired AestheticCritiqueEngine into autonomous_authoring.py "
        f"({len(set(spans))} gateway call(s) wrapped; live smoke directive injected={injected})"
    )


# ---------------------------------------------------------------------------
# Stage 4: Pure-Python Studio Health, Roadmap Enum, CI YAML & Port 3000 Checks
# ---------------------------------------------------------------------------
def _is_port_open(port: int = 3000) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def run_studio_and_ci_checks() -> None:
    banner("STAGE 4/5 — Studio Compilation, Roadmap Enum, CI Workflow & ChaosQA Checks")

    # 1. Byte-compile all studio Python files
    py_files: List[Path] = []
    for folder in ("schemas", "services", "tools"):
        base = ROOT / folder
        if base.exists():
            py_files.extend(sorted(base.rglob("*.py")))
    for pf in py_files:
        py_compile.compile(str(pf), doraise=True)
    print(
        f"[✓] Byte-compiled {len(py_files)} Python files across schemas/, services/, and tools/")

    # 2. Verify DeliverableStatus enum integrity in build/roadmap/studio_roadmap.json
    roadmap_path = ROOT / "build" / "roadmap" / "studio_roadmap.json"
    if roadmap_path.exists():
        raw_rm = roadmap_path.read_text(encoding="utf-8")
        json.loads(raw_rm)
        if '"COMPLETED"' in raw_rm:
            raise ValueError(
                "Invalid DeliverableStatus 'COMPLETED' found in studio_roadmap.json! "
                "Pydantic strictly requires 'PENDING' | 'IN_PROGRESS' | 'VERIFIED'."
            )
        print(
            "[✓] Verified studio_roadmap.json schema & DeliverableStatus enum discipline")

    # 3. Audit .github/workflows/*.yml for known 14-23s CI failure triggers
    wf_dir = ROOT / ".github" / "workflows"
    if wf_dir.exists():
        for wf in sorted(wf_dir.glob("*.y*ml")):
            wf_text = wf.read_text(encoding="utf-8")
            warnings: List[str] = []
            if re.search(r"\b(node|npm|npx|eslint)\b", wf_text):
                warnings.append(
                    "references node/npm/npx (ensure CI image installs Node or keep pure-Python)")
            if "/workspaces/project-aethelgard" in wf_text:
                warnings.append(
                    "hardcodes /workspaces/project-aethelgard (use ${{ github.workspace }})")
            if re.search(r"(autonomous_runner\.py|aethelgard\s+auto)", wf_text) and "GEMINI_API_KEY" not in wf_text:
                warnings.append(
                    "invokes live autonomous sprint without GEMINI_API_KEY / mock guard")
            if warnings:
                print(
                    f"[!] CI Workflow Advisory ({wf.relative_to(ROOT)}): " + "; ".join(warnings))
            else:
                print(f"[✓] CI Workflow clean: {wf.relative_to(ROOT)}")

    # 4. Ensure Port 3000 web_client HTTP server is reachable before validate_webapp.py
    spawned_server: Optional[subprocess.Popen] = None
    try:
        if not _is_port_open(3000):
            print(
                "[→] Port 3000 not active; starting background Python HTTP server for web_client/...")
            spawned_server = subprocess.Popen(
                [sys.executable, "-m", "http.server", "3000",
                    "--directory", str(ROOT / "web_client")],
                cwd=str(ROOT),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            for _ in range(20):
                if _is_port_open(3000):
                    break
                time.sleep(0.15)

        with urllib.request.urlopen("http://127.0.0.1:3000/index.html", timeout=3) as resp:
            print(f"[✓] Port 3000 HTTP check: {resp.status} OK")

        # 5. Run aethelgard CLI status/roadmap/budget & ChaosQA validate_webapp.py
        manage_py = ROOT / "tools" / "manage.py"
        if manage_py.exists():
            for subcmd in (["project", "status"], ["roadmap", "--audit"], ["budget"]):
                run_cmd([sys.executable, str(manage_py), *subcmd], check=False)

        run_cmd([sys.executable, str(ROOT / "tools" /
                "validate_webapp.py")], check=True)
        print("[✓] ChaosQA validate_webapp.py passed cleanly!")
    finally:
        if spawned_server is not None:
            spawned_server.terminate()
            spawned_server.wait(timeout=3)


# ---------------------------------------------------------------------------
# Stage 5: Secret Guard & Full-Workspace Git Checkpoint
# ---------------------------------------------------------------------------
FORBIDDEN_SECRET_PATTERNS = re.compile(
    r"(^|/)\.env(\..+)?$|credentials\.json$|client_secret|\.pem$|\.key$",
    re.IGNORECASE,
)


def git_checkpoint(dry_run: bool, skip_commit: bool, push: bool, commit_msg: str) -> None:
    banner("STAGE 5/5 — Full-Workspace Git Checkpoint (Preventing Split-Brain)")
    status_proc = run_cmd(["git", "status", "-s"], check=True, capture=True)
    status_lines = [ln for ln in status_proc.stdout.splitlines() if ln.strip()]

    if not status_lines:
        print(
            "[✓] Working tree is already clean; checking ahead/behind state vs origin/main...")
        run_cmd(["git", "status", "-sb"], check=False)
        if push and not dry_run:
            run_cmd(["git", "push", "origin", "main"], check=True)
        return

    print(
        f"[i] Detected {len(status_lines)} modified/untracked path(s) across workspace:")
    for ln in status_lines[:35]:
        print(f"    {ln}")
    if len(status_lines) > 35:
        print(f"    ... (+{len(status_lines) - 35} more)")

    # Secret safety check before `git add -A`
    leaked_secrets = []
    for ln in status_lines:
        path_part = ln[3:].strip().strip('"')
        if not path_part.endswith(".example") and FORBIDDEN_SECRET_PATTERNS.search(path_part):
            leaked_secrets.append(path_part)
    if leaked_secrets:
        raise RuntimeError(
            f"Refusing `git add -A` — unignored secret/env file(s) detected: {leaked_secrets}. "
            "Add them to .gitignore first."
        )

    if dry_run or skip_commit:
        mode = "DRY-RUN" if dry_run else "SKIP-COMMIT"
        print(f"[{mode}] Skipping `git add -A` and `git commit`.")
        return

    run_cmd(["git", "add", "-A"], check=True)
    run_cmd(["git", "commit", "-m", commit_msg], check=True)
    run_cmd(["git", "status", "-sb"], check=True)
    print("[✓] Created full-workspace Git checkpoint commit.")

    if push:
        run_cmd(["git", "push", "origin", "main"], check=True)
        print("[✓] Pushed checkpoint to origin/main.")
    else:
        print("\n[Next] Review `git log -n 3 --stat` and push when ready:")
        print("       git push origin main")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Project Aethelgard Studio v9.0 Patch, Check & Git Checkpoint")
    parser.add_argument("--dry-run", action="store_true",
                        help="Audit and preview patches without modifying files or Git")
    parser.add_argument("--skip-commit", action="store_true",
                        help="Apply patches and run checks without creating a Git commit")
    parser.add_argument("--push", action="store_true",
                        help="Push to origin/main immediately after committing")
    parser.add_argument(
        "--message",
        default="feat(studio): checkpoint Studio v6.0-v9.0 pipeline, v8.0 authoring hook & OUTRUNNER v0.5.0",
        help="Git commit message",
    )
    args = parser.parse_args()

    ensure_playtest_inspector_v9(dry_run=args.dry_run)
    harden_paths_and_imports(dry_run=args.dry_run)
    wire_aesthetic_critique_into_authoring(dry_run=args.dry_run)
    run_studio_and_ci_checks()
    git_checkpoint(
        dry_run=args.dry_run,
        skip_commit=args.skip_commit,
        push=args.push,
        commit_msg=args.message,
    )


if __name__ == "__main__":
    main()
