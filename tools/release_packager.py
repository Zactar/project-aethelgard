"""
tools/release_packager.py
Project Aethelgard: Autonomous SemVer Release Packager & Full-Workspace Git Hygiene (Studio v11.5)
Snapshots web_client/, roadmap state, and approved RFCs into build/releases/<version>/,
and performs a single atomic end-of-sprint Git commit across all canonical sprint artifacts.
"""

import json
import shutil
import logging
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List, Sequence, Tuple

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger("Aethelgard.ReleasePackager")
logger.propagate = False
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

SPRINT_WORKSPACE_ARTIFACT_PATHS: Tuple[str, ...] = (
    "web_client",
    "build/roadmap/studio_roadmap.json",
    "build/rfcs/approved",
    "projects/active_project.json",
    "projects/aesthetic_target.json",
    "projects/studio_skill_cards.json",
)


class ReleasePackager:
    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = Path(workspace_root) if workspace_root else WORKSPACE_ROOT
        self.releases_dir = self.workspace_root / "build" / "releases"
        self.releases_dir.mkdir(parents=True, exist_ok=True)

    def package_release(self, version: str) -> Dict[str, Any]:
        target_dir = self.releases_dir / version
        if target_dir.exists():
            shutil.rmtree(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)

        # Copy web_client snapshot
        web_src = self.workspace_root / "web_client"
        if web_src.exists():
            shutil.copytree(web_src, target_dir / "web_client")

        # Copy roadmap snapshot
        roadmap_src = self.workspace_root / "build" / "roadmap" / "studio_roadmap.json"
        if roadmap_src.exists():
            shutil.copy2(roadmap_src, target_dir / "studio_roadmap.json")

        manifest = {
            "version": version,
            "packaged_at": datetime.utcnow().isoformat(),
            "artifacts": [str(p.relative_to(target_dir)) for p in target_dir.rglob("*") if p.is_file()]
        }
        (target_dir / "release_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        logger.info(f"[✓] Packaged release {version} to {target_dir} ({len(manifest['artifacts'])} files).")
        return manifest

    def package_milestone(self, version: str) -> Dict[str, Any]:
        return self.package_release(version)

    # --- Studio v11.5 Full-Workspace Git Hygiene ---

    def _is_git_repo_root(self) -> bool:
        """
        Verifies `self.workspace_root` is the root of a Git work tree.
        Checking exact root equality prevents isolated temporary test directories
        from ever mutating a parent repository.
        """
        try:
            res = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=self.workspace_root,
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode != 0 or not res.stdout.strip():
                return False
            return Path(res.stdout.strip()).resolve() == self.workspace_root.resolve()
        except (FileNotFoundError, OSError):
            return False

    def _is_git_ignored(self, rel_path: str) -> bool:
        try:
            res = subprocess.run(
                ["git", "check-ignore", "-q", "--", rel_path],
                cwd=self.workspace_root,
                capture_output=True,
                check=False,
            )
            return res.returncode == 0
        except (FileNotFoundError, OSError):
            return False

    def _is_git_tracked(self, rel_path: str) -> bool:
        try:
            res = subprocess.run(
                ["git", "ls-files", "--error-unmatch", "--", rel_path],
                cwd=self.workspace_root,
                capture_output=True,
                check=False,
            )
            return res.returncode == 0
        except (FileNotFoundError, OSError):
            return False

    def commit_sprint_workspace(
        self,
        version: str,
        next_version: Optional[str] = None,
        message: Optional[str] = None,
        extra_paths: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """
        Atomically stages and commits all canonical sprint-produced studio & release artifacts:
          - web_client/
          - build/roadmap/studio_roadmap.json
          - build/releases/<version>/
          - build/rfcs/approved/
          - projects/active_project.json
          - projects/aesthetic_target.json
        Strictly respects `.gitignore` (never uses `--force` and never stages logs, PIDs,
        LLM cache, or `.png` scratch screenshots). Gracefully no-ops outside a Git repo or
        when there are no staged changes.
        """
        if not self._is_git_repo_root():
            logger.info("[Git] Workspace is not a Git repository root; skipping atomic sprint commit.")
            return {
                "committed": False,
                "reason": "not_a_git_repo",
                "version": version,
                "message": None,
                "staged_files": [],
                "commit_sha": None,
            }

        raw_candidates: List[str] = list(SPRINT_WORKSPACE_ARTIFACT_PATHS)
        if version:
            raw_candidates.append(f"build/releases/{version}")
        if extra_paths:
            raw_candidates.extend(extra_paths)

        seen: set[str] = set()
        for raw in raw_candidates:
            rel = str(raw).strip().lstrip("./").rstrip("/")
            if not rel or rel in seen:
                continue
            seen.add(rel)

            abs_path = self.workspace_root / rel
            if not abs_path.exists() and not self._is_git_tracked(rel):
                continue
            if self._is_git_ignored(rel):
                continue

            subprocess.run(
                ["git", "add", "--", rel],
                cwd=self.workspace_root,
                capture_output=True,
                text=True,
                check=False,
            )

        diff_res = subprocess.run(
            ["git", "diff", "--cached", "--name-only"],
            cwd=self.workspace_root,
            capture_output=True,
            text=True,
            check=False,
        )
        staged_files = [line.strip() for line in diff_res.stdout.splitlines() if line.strip()]
        if not staged_files:
            logger.info(f"[Git] No workspace artifact changes to commit for Milestone {version}.")
            return {
                "committed": False,
                "reason": "no_changes",
                "version": version,
                "message": None,
                "staged_files": [],
                "commit_sha": None,
            }

        if message:
            commit_message = message
        elif next_version:
            commit_message = f"auto(studio): checkpoint Milestone {version} release & advance roadmap to {next_version}"
        else:
            commit_message = f"auto(studio): checkpoint Milestone {version} workspace & release artifacts"

        commit_res = subprocess.run(
            ["git", "commit", "-m", commit_message],
            cwd=self.workspace_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if commit_res.returncode != 0:
            err_detail = (commit_res.stderr or commit_res.stdout or "").strip()
            logger.warning(f"[Git] Atomic sprint commit failed for {version}: {err_detail}")
            return {
                "committed": False,
                "reason": "git_commit_failed",
                "error": err_detail,
                "version": version,
                "message": commit_message,
                "staged_files": staged_files,
                "commit_sha": None,
            }

        sha_res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=self.workspace_root,
            capture_output=True,
            text=True,
            check=False,
        )
        commit_sha = sha_res.stdout.strip() if sha_res.returncode == 0 else None
        logger.info(
            f"[Git] Atomically committed {len(staged_files)} workspace artifact(s) "
            f"({commit_sha or 'HEAD'}): {commit_message}"
        )
        return {
            "committed": True,
            "reason": "ok",
            "version": version,
            "message": commit_message,
            "staged_files": staged_files,
            "commit_sha": commit_sha,
        }
