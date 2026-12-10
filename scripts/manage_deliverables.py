"""Deterministic lifecycle manager for 3-state resume deliverables, recall, and impact scan.

Subcommands:
- promote: Promote a user-approved preview into `deliverables/resumes/<formal_name>`,
           archiving any previous formal file into `archive/resumes/` with version receipt.
- snapshot: Snapshot an active formal resume into `deliverables/submitted/` with date and
            SHA256 short fingerprint for immutable application ledger linking.
- recall: Given a company or job keyword, retrieve matching ledger rows, exact submitted
          resume snapshot, source Markdown, and fact files modified after that submission.
- scan-impact: Given a changed fact file path or topic keyword, list active resume sources
               and interview materials under `docs/applications/` that reference it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json_list(path: Path) -> list[dict]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def save_json_list(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rel_or_str(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def refresh_workspace_readme_resumes(workspace: Path, manifest: list[dict]) -> bool:
    readme = workspace / "README.md"
    if not readme.exists():
        return False
    # Build latest formal entry per formal_file
    latest_by_name: dict[str, dict] = {}
    for rec in manifest:
        latest_by_name[rec["formal_file"]] = rec
    if not latest_by_name:
        return False

    links: list[str] = []
    for rel_path, rec in sorted(latest_by_name.items()):
        label = Path(rel_path).stem
        item = f"[{label}]({rel_path})"
        if rec.get("source_md"):
            item += f"（[源码]({rec['source_md']})）"
        links.append(item)
    replacement = f"- **当前正式简历**：{' · '.join(links)}"

    lines = readme.read_text(encoding="utf-8").splitlines()
    updated = False
    for idx, line in enumerate(lines):
        if line.strip().startswith("- **当前正式简历**"):
            lines[idx] = replacement
            updated = True
            break
    if updated:
        readme.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return updated


def promote_preview(
    workspace: Path,
    preview_path: Path,
    formal_name: str,
    *,
    source_md: Path | None = None,
    note: str = "",
) -> dict:
    workspace = workspace.resolve()
    preview_path = preview_path.resolve()
    if not preview_path.exists():
        raise FileNotFoundError(f"Preview file does not exist: {preview_path}")
    if "/" in formal_name or "\\" in formal_name:
        raise ValueError("--name must be a clean filename (e.g. '姓名_方向简历.pdf'), not a path.")

    resumes_dir = workspace / "deliverables" / "resumes"
    archive_dir = workspace / "archive" / "resumes"
    resumes_dir.mkdir(parents=True, exist_ok=True)
    formal_path = resumes_dir / formal_name

    now_utc = datetime.now(timezone.utc)
    stamp = now_utc.strftime("%Y%m%d-%H%M%S")
    archived_rel: str | None = None
    if formal_path.exists():
        archive_dir.mkdir(parents=True, exist_ok=True)
        arch_target = archive_dir / f"{formal_path.stem}_{stamp}{formal_path.suffix}"
        shutil.move(str(formal_path), str(arch_target))
        archived_rel = rel_or_str(arch_target, workspace)

    shutil.copy2(preview_path, formal_path)
    digest = sha256_file(formal_path)

    # Also promote sibling .docx if preview was .pdf and sibling .docx exists (or vice versa)
    companion_promoted: str | None = None
    alt_suffix = ".docx" if preview_path.suffix.lower() == ".pdf" else (
        ".pdf" if preview_path.suffix.lower() == ".docx" else None
    )
    if alt_suffix and Path(formal_name).suffix.lower() == preview_path.suffix.lower():
        sibling_preview = preview_path.with_suffix(alt_suffix)
        if sibling_preview.exists():
            sibling_formal = formal_path.with_suffix(alt_suffix)
            if sibling_formal.exists():
                archive_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(
                    str(sibling_formal),
                    str(archive_dir / f"{sibling_formal.stem}_{stamp}{sibling_formal.suffix}"),
                )
            shutil.copy2(sibling_preview, sibling_formal)
            companion_promoted = rel_or_str(sibling_formal, workspace)

    manifest_path = resumes_dir / "manifest.json"
    manifest = load_json_list(manifest_path)
    record = {
        "formal_file": rel_or_str(formal_path, workspace),
        "companion_file": companion_promoted,
        "from_preview": rel_or_str(preview_path, workspace),
        "source_md": rel_or_str(source_md, workspace) if source_md else None,
        "sha256": digest,
        "promoted_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "archived_previous": archived_rel,
        "note": note,
    }
    manifest.append(record)
    save_json_list(manifest_path, manifest)
    readme_updated = refresh_workspace_readme_resumes(workspace, manifest)

    return {
        **record,
        "readme_entry_updated": readme_updated,
    }


def create_snapshot(
    workspace: Path,
    formal_path: Path,
    *,
    date_tag: str | None = None,
) -> dict:
    workspace = workspace.resolve()
    formal_path = formal_path.resolve()
    if not formal_path.exists():
        raise FileNotFoundError(f"Formal resume file not found: {formal_path}")

    now_utc = datetime.now(timezone.utc)
    tag = date_tag or now_utc.strftime("%Y%m%d")
    digest = sha256_file(formal_path)
    sha8 = digest[:8]

    submitted_dir = workspace / "deliverables" / "submitted"
    submitted_dir.mkdir(parents=True, exist_ok=True)
    snap_name = f"{formal_path.stem}_{tag}_{sha8}{formal_path.suffix}"
    snap_path = submitted_dir / snap_name
    if not snap_path.exists():
        shutil.copy2(formal_path, snap_path)

    # Inherit source_md from resumes/manifest.json if recorded
    resumes_manifest = load_json_list(workspace / "deliverables" / "resumes" / "manifest.json")
    source_md: str | None = None
    formal_rel = rel_or_str(formal_path, workspace)
    for rec in reversed(resumes_manifest):
        if rec.get("formal_file") == formal_rel or rec.get("sha256") == digest:
            source_md = rec.get("source_md")
            break

    sub_manifest_path = submitted_dir / "manifest.json"
    sub_manifest = load_json_list(sub_manifest_path)
    snap_rel = rel_or_str(snap_path, workspace)
    existing = next((r for r in sub_manifest if r.get("snapshot_file") == snap_rel), None)
    if existing is None:
        existing = {
            "snapshot_file": snap_rel,
            "from_formal": formal_rel,
            "source_md": source_md,
            "sha256": digest,
            "date_tag": tag,
            "created_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        sub_manifest.append(existing)
        save_json_list(sub_manifest_path, sub_manifest)

    return existing


def recall_submission(workspace: Path, query: str) -> dict:
    workspace = workspace.resolve()
    apps_dir = workspace / "docs" / "applications"
    sub_manifest = load_json_list(workspace / "deliverables" / "submitted" / "manifest.json")
    snap_by_name = {Path(r["snapshot_file"]).name: r for r in sub_manifest}

    matches: list[dict] = []
    referenced_snaps: set[str] = set()
    q_lower = query.lower()

    if apps_dir.exists():
        for md_file in sorted(apps_dir.rglob("*.md")):
            text = md_file.read_text(encoding="utf-8", errors="ignore")
            file_snaps = re.findall(r"deliverables/submitted/([^\s)\]`'\"]+)", text)
            for lineno, line in enumerate(text.splitlines(), start=1):
                if q_lower in line.lower():
                    row_snaps = re.findall(r"deliverables/submitted/([^\s)\]`'\"]+)", line)
                    effective_snaps = row_snaps or file_snaps
                    for s in effective_snaps:
                        referenced_snaps.add(s)
                    matches.append({
                        "ledger_file": rel_or_str(md_file, workspace),
                        "line": lineno,
                        "excerpt": line.strip(),
                        "linked_snapshots": [f"deliverables/submitted/{s}" for s in effective_snaps],
                    })

    snapshot_details: list[dict] = []
    updated_facts_since_submission: list[str] = []
    earliest_ts: float | None = None

    for sname in sorted(referenced_snaps):
        snap_file = workspace / "deliverables" / "submitted" / sname
        meta = snap_by_name.get(sname, {"snapshot_file": f"deliverables/submitted/{sname}"})
        snapshot_details.append(meta)
        if snap_file.exists():
            mtime = snap_file.stat().st_mtime
            earliest_ts = mtime if earliest_ts is None else min(earliest_ts, mtime)

    # Check if core fact files were modified after the snapshot was taken
    docs_dir = workspace / "docs"
    if earliest_ts is not None and docs_dir.exists():
        for fact_file in sorted(docs_dir.rglob("*.md")):
            rel = rel_or_str(fact_file, workspace)
            if rel.startswith("docs/applications/"):
                continue
            if fact_file.stat().st_mtime > earliest_ts + 1.0:
                updated_facts_since_submission.append(rel)

    return {
        "query": query,
        "match_count": len(matches),
        "matches": matches,
        "snapshots": snapshot_details,
        "fact_files_modified_after_snapshot": updated_facts_since_submission,
        "interview_prep_hint": (
            "存在投递后更新过的事实文件，请核对当时快照与当前最新口径差异，防止面试官持旧版简历提问时对不上号。"
            if updated_facts_since_submission
            else "未检测到快照生成后的事实库变更，可直接基于对应快照源码生成一页临场提示卡（Cue Card）。"
        ),
    }


def scan_fact_impact(workspace: Path, fact_target: str) -> dict:
    workspace = workspace.resolve()
    apps_dir = workspace / "docs" / "applications"
    needle = Path(fact_target).name.lower()
    raw_lower = fact_target.lower()

    affected_active_docs: list[dict] = []
    if apps_dir.exists():
        for md_file in sorted(apps_dir.rglob("*.md")):
            rel = rel_or_str(md_file, workspace)
            if "/history/" in rel:
                continue
            text = md_file.read_text(encoding="utf-8", errors="ignore")
            hit_lines = [
                idx for idx, ln in enumerate(text.splitlines(), start=1)
                if needle in ln.lower() or raw_lower in ln.lower()
            ]
            if hit_lines:
                affected_active_docs.append({
                    "file": rel,
                    "hit_lines": hit_lines[:10],
                })

    return {
        "fact_query": fact_target,
        "affected_count": len(affected_active_docs),
        "affected_active_documents": affected_active_docs,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage 3-state resume deliverables, recall, and impact scan.")
    parser.add_argument("--workspace", type=Path, default=Path("."), help="Job-hunting workspace root.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_prom = sub.add_parser("promote", help="Promote approved preview to formal resume and archive previous.")
    p_prom.add_argument("--preview", type=Path, required=True, help="Approved preview file (.pdf or .docx).")
    p_prom.add_argument("--name", required=True, help="Target formal filename under deliverables/resumes/.")
    p_prom.add_argument("--source-md", type=Path, default=None, help="Source resume Markdown path.")
    p_prom.add_argument("--note", default="", help="Short revision note.")

    p_snap = sub.add_parser("snapshot", help="Create immutable dated/hashed submission snapshot.")
    p_snap.add_argument("--formal", type=Path, required=True, help="Formal resume path to snapshot.")
    p_snap.add_argument("--tag", default=None, help="Optional date/batch tag (default: YYYYMMDD).")

    p_rec = sub.add_parser("recall", help="Recall exact resume snapshot and fact drift for an interview.")
    p_rec.add_argument("--query", required=True, help="Company or job keyword to search in ledgers.")

    p_imp = sub.add_parser("scan-impact", help="Find active resumes/handbooks referencing a modified fact.")
    p_imp.add_argument("--fact", required=True, help="Modified fact file name or topic keyword.")

    args = parser.parse_args()
    if args.command == "promote":
        res = promote_preview(
            args.workspace,
            args.preview,
            args.name,
            source_md=args.source_md,
            note=args.note,
        )
    elif args.command == "snapshot":
        res = create_snapshot(args.workspace, args.formal, date_tag=args.tag)
    elif args.command == "recall":
        res = recall_submission(args.workspace, args.query)
    elif args.command == "scan-impact":
        res = scan_fact_impact(args.workspace, args.fact)
    else:
        raise ValueError(f"Unknown command: {args.command}")

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
