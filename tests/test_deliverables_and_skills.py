from __future__ import annotations

import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import init_workspace  # noqa: E402
import manage_deliverables  # noqa: E402

REQUIRED_SKILLS = {
    "profile-onboarding",
    "resume-tailor",
    "job-pipeline",
    "interview-coach",
    "career-review",
}

REQUIRED_SECTIONS = [
    "## Purpose",
    "## Trigger",
    "## Required context",
    "## Workflow",
    "## Output",
    "## Stop or escalate",
    "## References",
]


class DeliverablesAndSkillsTests(unittest.TestCase):
    def test_three_state_promote_snapshot_recall_and_impact_scan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            init_workspace.deploy_workspace(REPO_ROOT, ws, include_framework=False)

            src_md = ws / "docs" / "applications" / "20261201-mech.md"
            src_md.write_text(
                "# 机械简历源码\n引用事实：[实习](../experience.md) 与 [机械臂](../projects/sorting-arm.md)\n",
                encoding="utf-8",
            )
            prev1 = ws / "deliverables" / "resume-previews" / "preview_v1.pdf"
            prev1.write_bytes(b"%PDF-1.4 version-1")

            # 1. Promote v1
            prom1 = manage_deliverables.promote_preview(
                ws, prev1, "林远_机械简历.pdf", source_md=src_md, note="首版定稿"
            )
            formal_pdf = ws / prom1["formal_file"]
            self.assertTrue(formal_pdf.is_file())
            self.assertIsNone(prom1["archived_previous"])
            self.assertIn("林远_机械简历", (ws / "README.md").read_text(encoding="utf-8"))

            # 2. Promote v2 -> v1 must be archived safely
            prev2 = ws / "deliverables" / "resume-previews" / "preview_v2.pdf"
            prev2.write_bytes(b"%PDF-1.4 version-2-updated")
            prom2 = manage_deliverables.promote_preview(
                ws, prev2, "林远_机械简历.pdf", source_md=src_md, note="二版强化"
            )
            self.assertIsNotNone(prom2["archived_previous"])
            self.assertTrue((ws / prom2["archived_previous"]).is_file())
            self.assertEqual(formal_pdf.read_bytes(), b"%PDF-1.4 version-2-updated")

            # 3. Create immutable submission snapshot and record in ledger
            snap = manage_deliverables.create_snapshot(ws, formal_pdf, date_tag="20261202")
            snap_file = ws / snap["snapshot_file"]
            self.assertTrue(snap_file.is_file())
            self.assertEqual(snap["source_md"], "docs/applications/20261201-mech.md")

            ledger = ws / "docs" / "applications" / "pipeline.md"
            ledger.write_text(
                f"| 瀚海机器人 | 结构工程师 | 深圳 | 直投 | `{snap['snapshot_file']}` | 2026-12-02 | 约一面 |\n",
                encoding="utf-8",
            )

            # Simulate fact modification AFTER submission snapshot timestamp
            exp_file = ws / "docs" / "experience.md"
            future_ts = time.time() + 10
            exp_file.write_text(exp_file.read_text(encoding="utf-8") + "\n新增车间量产跟进补充。\n", encoding="utf-8")
            os.utime(exp_file, (future_ts, future_ts))

            # 4. Recall by company keyword detects snapshot and post-submission fact update
            recalled = manage_deliverables.recall_submission(ws, "瀚海机器人")
            self.assertEqual(recalled["match_count"], 1)
            self.assertEqual(recalled["snapshots"][0]["snapshot_file"], snap["snapshot_file"])
            self.assertIn("docs/experience.md", recalled["fact_files_modified_after_snapshot"])

            # 5. Impact scan finds active resume referencing experience.md, ignoring history/
            hist_dir = ws / "docs" / "applications" / "history"
            hist_dir.mkdir(parents=True)
            (hist_dir / "old.md").write_text("旧稿引用 experience.md\n", encoding="utf-8")

            impact = manage_deliverables.scan_fact_impact(ws, "experience.md")
            affected_files = [d["file"] for d in impact["affected_active_documents"]]
            self.assertIn("docs/applications/20261201-mech.md", affected_files)
            self.assertNotIn("docs/applications/history/old.md", affected_files)

    def test_all_skills_and_adapters_follow_contract_and_links_resolve(self) -> None:
        canonical_root = REPO_ROOT / ".agents" / "skills"
        claude_root = REPO_ROOT / ".claude" / "skills"
        discovered = {p.name for p in canonical_root.iterdir() if (p / "SKILL.md").is_file()}
        self.assertEqual(discovered, REQUIRED_SKILLS)

        for name in REQUIRED_SKILLS:
            skill_md = canonical_root / name / "SKILL.md"
            text = skill_md.read_text(encoding="utf-8")
            parts = text.split("---", 2)
            self.assertEqual(len(parts), 3, f"Missing frontmatter in {skill_md}")
            self.assertRegex(parts[1], rf"(?m)^name:\s*{re.escape(name)}\s*$")
            self.assertRegex(parts[1], r"(?m)^description:\s*\S+")
            for sec in REQUIRED_SECTIONS:
                self.assertIn(sec, parts[2], f"Missing {sec} in {skill_md}")

            yaml_file = canonical_root / name / "agents" / "openai.yaml"
            self.assertTrue(yaml_file.is_file(), f"Missing {yaml_file}")
            self.assertIn(f"${name}", yaml_file.read_text(encoding="utf-8"))

            adapter_md = claude_root / name / "SKILL.md"
            self.assertTrue(adapter_md.is_file(), f"Missing Claude adapter {adapter_md}")
            adapter_text = adapter_md.read_text(encoding="utf-8")
            self.assertIn(f"../../../.agents/skills/{name}/SKILL.md", adapter_text)

        # Verify relative file links across canonical docs, skills, and demo example
        link_re = re.compile(r"\[[^\]]+\]\((?!https?://|#|mailto:)([^)]+)\)")
        roots_to_check = [
            REPO_ROOT / "docs",
            REPO_ROOT / ".agents",
            REPO_ROOT / ".claude",
            REPO_ROOT / "examples" / "demo-candidate",
        ]
        broken: list[tuple[str, str]] = []
        for check_root in roots_to_check:
            for md in check_root.rglob("*.md"):
                content = md.read_text(encoding="utf-8")
                # Ignore links inside fenced code blocks
                stripped = re.sub(r"```.*?```", "", content, flags=re.DOTALL)
                for m in link_re.finditer(stripped):
                    rel_target = m.group(1).split("#", 1)[0].strip()
                    if not rel_target or "<" in rel_target:
                        continue
                    resolved = (md.parent / rel_target).resolve()
                    if not resolved.exists():
                        broken.append((md.relative_to(REPO_ROOT).as_posix(), rel_target))
        self.assertEqual(broken, [], f"Broken relative Markdown links: {broken}")


if __name__ == "__main__":
    unittest.main()
