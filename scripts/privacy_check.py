"""Scan repository or staged files for accidental personal data (PII) leakage.

Protects users who fork/clone get-offer.skill or maintain open-source improvements
from accidentally committing real phone numbers, Resident ID numbers, private emails,
or personal resume binaries into a public repository.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

TEXT_EXTENSIONS = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".py", ".ps1", ".sh", ".html", ".xml", ".csv"
}

SAFE_DUMMY_PHONES = {
    "13800000000",
    "13900000000",
    "13000000000",
    "10000000000",
}

SAFE_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "example.cn",
    "demo.local",
    "demo.invalid",
    "users.noreply.github.com",
}

SENSITIVE_DIR_PREFIXES = (
    "workspace/",
    "my-workspace/",
    "private/",
    "deliverables/resumes/",
    "deliverables/submitted/",
    "deliverables/resume-previews/",
    "assets/source-files/",
)

# Mainland China 11-digit mobile numbers (plain or hyphen/space separated)
PHONE_RE = re.compile(r"(?<!\d)(1[3-9]\d)[\s-]?(\d{4})[\s-]?(\d{4})(?!\d)")
# Mainland China 18-digit Resident ID number
CN_ID_RE = re.compile(
    r"(?<!\d)([1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx])(?!\d)"
)
EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")


def collect_candidate_files(root: Path, *, staged_only: bool = False) -> list[Path]:
    root = root.resolve()
    git_dir = root / ".git"
    if git_dir.exists():
        cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"] if staged_only else [
            "git", "ls-files", "--cached", "--others", "--exclude-standard"
        ]
        proc = subprocess.run(
            cmd,
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if proc.returncode == 0:
            files = []
            for line in proc.stdout.splitlines():
                line = line.strip()
                if not line:
                    continue
                p = (root / line).resolve()
                if p.is_file():
                    files.append(p)
            return sorted(files)

    # Fallback directory walk when git is unavailable or target is not a git repo
    ignored_parts = {".git", "__pycache__", ".venv", "venv", "node_modules", ".work", ".deps"}
    return sorted(
        p for p in root.rglob("*")
        if p.is_file() and not (set(p.relative_to(root).parts) & ignored_parts)
    )


def scan_repository(
    root: Path,
    *,
    staged_only: bool = False,
    extra_forbidden_terms: list[str] | None = None,
) -> dict:
    root = root.resolve()
    files = collect_candidate_files(root, staged_only=staged_only)
    findings: list[dict] = []
    forbidden_terms = [t for t in (extra_forbidden_terms or []) if t]

    for path in files:
        rel = path.relative_to(root).as_posix()
        is_example = rel.startswith("examples/")

        if not is_example and any(rel.startswith(prefix) for prefix in SENSITIVE_DIR_PREFIXES):
            findings.append({
                "file": rel,
                "line": 0,
                "kind": "sensitive_path",
                "detail": f"Unignored file inside personal workspace path: {rel}",
            })

        if path.suffix.lower() not in TEXT_EXTENSIONS:
            if not is_example and path.suffix.lower() in {".pdf", ".docx", ".doc", ".jpg", ".jpeg", ".png"}:
                if not rel.startswith("templates/"):
                    findings.append({
                        "file": rel,
                        "line": 0,
                        "kind": "unexpected_binary",
                        "detail": f"Binary document/media outside examples/ or templates/: {rel}",
                    })
            continue

        text = path.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for m in PHONE_RE.finditer(line):
                digits = m.group(1) + m.group(2) + m.group(3)
                if digits not in SAFE_DUMMY_PHONES:
                    findings.append({
                        "file": rel,
                        "line": lineno,
                        "kind": "phone_number",
                        "detail": f"Suspected real mobile number ({digits[:3]}****{digits[-4:]})",
                    })

            for m in CN_ID_RE.finditer(line):
                val = m.group(1)
                if not val.endswith("0000"):
                    findings.append({
                        "file": rel,
                        "line": lineno,
                        "kind": "resident_id",
                        "detail": f"Suspected 18-digit Resident ID ({val[:4]}**********{val[-4:]})",
                    })

            for m in EMAIL_RE.finditer(line):
                domain = m.group(2).lower()
                if domain not in SAFE_EMAIL_DOMAINS and not domain.endswith(".example"):
                    findings.append({
                        "file": rel,
                        "line": lineno,
                        "kind": "email_address",
                        "detail": f"Non-placeholder email address (*@{domain})",
                    })

            for term in forbidden_terms:
                if term in line:
                    findings.append({
                        "file": rel,
                        "line": lineno,
                        "kind": "forbidden_term",
                        "detail": f"Matched forbidden personal term ({term[:1]}***)",
                    })

    return {
        "root": str(root),
        "scanned_files": len(files),
        "passed": len(findings) == 0,
        "finding_count": len(findings),
        "findings": findings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Check repository for accidental PII leakage.")
    parser.add_argument("--root", type=Path, default=Path("."), help="Repository root to scan.")
    parser.add_argument("--staged", action="store_true", help="Scan only git staged files.")
    parser.add_argument(
        "--forbid",
        action="append",
        default=[],
        help="Additional personal terms to block (may be specified multiple times).",
    )
    args = parser.parse_args()
    report = scan_repository(args.root, staged_only=args.staged, extra_forbidden_terms=args.forbid)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
