"""Initialize or upgrade a get-offer.skill job-hunting workspace safely.

Supports two primary modes:
1. Agent / user installation into any target folder:
   python scripts/init_workspace.py --target "D:/MyJobHunt"
   Deploys framework files (AGENTS.md, .agents/skills, .claude/skills, scripts,
   templates/themes) AND initializes the empty personal fact-base skeleton without
   overwriting existing personal records.
2. Safe framework upgrade of an existing workspace:
   python scripts/init_workspace.py --target "D:/MyJobHunt" --upgrade
   Refreshes unmodified framework-owned files tracked in .get-offer-manifest.json
   while never touching user docs/, deliverables/, assets/ or customized files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

FRAMEWORK_VERSION = "0.1.0"
MANIFEST_NAME = ".get-offer-manifest.json"

FRAMEWORK_PATHS = [
    "AGENTS.md",
    ".agents/skills",
    ".claude/skills",
    "scripts",
    "templates/themes",
]

RUNTIME_DIRS = [
    "assets/source-files",
    "deliverables/resume-previews",
    "deliverables/resumes",
    "deliverables/submitted",
    "archive",
    ".work",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def iter_files(base: Path, rel_entry: str) -> list[Path]:
    target = base / rel_entry
    if not target.exists():
        return []
    if target.is_file():
        return [target]
    return sorted(
        p for p in target.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith((".pyc", ".pyo"))
    )


def deploy_workspace(
    repo_root: Path,
    target_dir: Path,
    *,
    upgrade: bool = False,
    force_framework: bool = False,
    include_framework: bool = True,
) -> dict:
    repo_root = repo_root.resolve()
    target_dir = target_dir.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    same_root = target_dir == repo_root
    if same_root:
        raise ValueError(
            "Target directory cannot be the get-offer.skill source repository root itself. "
            "Use --target ./workspace or an external private folder."
        )

    manifest_path = target_dir / MANIFEST_NAME
    old_manifest: dict[str, str] = {}
    if manifest_path.exists():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        old_manifest = data.get("framework_files", {})

    created_user_files: list[str] = []
    skipped_user_files: list[str] = []
    installed_framework: list[str] = []
    preserved_custom_framework: list[str] = []
    new_manifest_files: dict[str, str] = dict(old_manifest)

    # 1. Deploy framework files when installing to an external / standalone workspace
    if include_framework:
        for entry in FRAMEWORK_PATHS:
            for src in iter_files(repo_root, entry):
                rel = src.relative_to(repo_root).as_posix()
                dst = target_dir / rel
                src_hash = sha256_file(src)
                if dst.exists():
                    dst_hash = sha256_file(dst)
                    if dst_hash == src_hash:
                        new_manifest_files[rel] = src_hash
                        continue
                    recorded_hash = old_manifest.get(rel)
                    is_unmodified_owned = recorded_hash is not None and dst_hash == recorded_hash
                    if not force_framework and not (upgrade and is_unmodified_owned):
                        preserved_custom_framework.append(rel)
                        continue
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                new_manifest_files[rel] = src_hash
                installed_framework.append(rel)

    # 2. Deploy user workspace skeleton (NEVER overwrite existing user files)
    skeleton_root = repo_root / "templates" / "workspace-skeleton"
    if skeleton_root.exists():
        for src in sorted(p for p in skeleton_root.rglob("*") if p.is_file()):
            rel = src.relative_to(skeleton_root).as_posix()
            dst = target_dir / rel
            if dst.exists():
                skipped_user_files.append(rel)
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            created_user_files.append(rel)

    # 3. Ensure standard deliverable & working directories exist
    for d in RUNTIME_DIRS:
        (target_dir / d).mkdir(parents=True, exist_ok=True)

    manifest_payload = {
        "schema_version": 1,
        "workflow": "get-offer.skill",
        "workflow_version": FRAMEWORK_VERSION,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "framework_files": dict(sorted(new_manifest_files.items())),
    }
    manifest_path.write_text(
        json.dumps(manifest_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    return {
        "target": str(target_dir),
        "mode": "upgrade" if upgrade else "init",
        "workflow_version": FRAMEWORK_VERSION,
        "installed_framework_count": len(installed_framework),
        "installed_framework_files": installed_framework,
        "preserved_custom_framework_files": preserved_custom_framework,
        "created_user_files": created_user_files,
        "skipped_existing_user_files": skipped_user_files,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Initialize or safely upgrade a get-offer.skill job-hunting workspace."
    )
    repo_root = Path(__file__).resolve().parent.parent
    parser.add_argument(
        "--target",
        type=Path,
        default=repo_root / "workspace",
        help="Target workspace folder (default: ./workspace inside repo; pass any path for standalone setup).",
    )
    parser.add_argument(
        "--upgrade",
        action="store_true",
        help="Upgrade unmodified framework files while preserving all personal docs and customizations.",
    )
    parser.add_argument(
        "--force-framework",
        action="store_true",
        help="Overwrite customized framework files during upgrade (still never overwrites personal docs/).",
    )
    parser.add_argument(
        "--skeleton-only",
        action="store_true",
        help="Only initialize user workspace skeleton without copying framework scripts/skills.",
    )
    args = parser.parse_args()
    summary = deploy_workspace(
        repo_root,
        args.target,
        upgrade=args.upgrade,
        force_framework=args.force_framework,
        include_framework=not args.skeleton_only,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
