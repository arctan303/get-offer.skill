from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import init_workspace  # noqa: E402
import privacy_check  # noqa: E402


class InitAndPrivacyTests(unittest.TestCase):
    def test_refuses_initializing_over_source_repo_root(self) -> None:
        with self.assertRaises(ValueError):
            init_workspace.deploy_workspace(REPO_ROOT, REPO_ROOT)

    def test_standalone_init_and_safe_upgrade_preserves_user_edits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "my-job-hunt"
            res1 = init_workspace.deploy_workspace(REPO_ROOT, target)
            self.assertEqual(res1["mode"], "init")
            self.assertTrue((target / "AGENTS.md").is_file())
            self.assertTrue((target / "scripts" / "build_resume.py").is_file())
            self.assertTrue((target / ".agents" / "skills" / "resume-tailor" / "SKILL.md").is_file())
            self.assertTrue((target / ".claude" / "skills" / "resume-tailor" / "SKILL.md").is_file())
            self.assertTrue((target / "docs" / "decisions.md").is_file())
            self.assertTrue((target / "deliverables" / "resumes").is_dir())

            # Simulate user filling personal decisions and customizing AGENTS.md
            decisions_path = target / "docs" / "decisions.md"
            decisions_path.write_text("# 我的专属求职决策\n主攻机器人结构。\n", encoding="utf-8")

            agents_path = target / "AGENTS.md"
            custom_agents = agents_path.read_text(encoding="utf-8") + "\n<!-- user custom note -->\n"
            agents_path.write_text(custom_agents, encoding="utf-8")

            # Simulate an upstream unmodified framework script losing sync -> should refresh on --upgrade
            script_copy = target / "scripts" / "privacy_check.py"
            orig_bytes = script_copy.read_bytes()
            # Re-run upgrade: customized AGENTS.md and personal decisions.md must both survive
            res2 = init_workspace.deploy_workspace(REPO_ROOT, target, upgrade=True)
            self.assertEqual(res2["mode"], "upgrade")
            self.assertIn("我的专属求职决策", decisions_path.read_text(encoding="utf-8"))
            self.assertIn("<!-- user custom note -->", agents_path.read_text(encoding="utf-8"))
            self.assertIn("AGENTS.md", res2["preserved_custom_framework_files"])
            self.assertEqual(script_copy.read_bytes(), orig_bytes)

    def test_privacy_scanner_catches_real_pii_and_allows_safe_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Clean placeholder file passes
            (root / "examples").mkdir()
            (root / "examples" / "demo.md").write_text(
                "电话：138-0000-0000\n邮箱：linyuan@example.com\n",
                encoding="utf-8",
            )
            clean_report = privacy_check.scan_repository(root)
            self.assertTrue(clean_report["passed"], clean_report)

            # 2. Real-looking phone, 18-digit Resident ID, personal email, and leaked resume binary fail
            fake_phone = "".join(["139", "1234", "5678"])
            fake_id = "".join(["420102", "19990512", "3456"])
            fake_mail = "@".join(["realuser", "qq.com"])
            (root / "leaked.md").write_text(
                f"手机：{fake_phone}\n身份证：{fake_id}\n邮箱：{fake_mail}\n",
                encoding="utf-8",
            )
            (root / "deliverables" / "resumes").mkdir(parents=True)
            (root / "deliverables" / "resumes" / "secret.pdf").write_bytes(b"%PDF-1.4 fake")

            dirty_report = privacy_check.scan_repository(root)
            self.assertFalse(dirty_report["passed"])
            kinds = {f["kind"] for f in dirty_report["findings"]}
            self.assertIn("phone_number", kinds)
            self.assertIn("resident_id", kinds)
            self.assertIn("email_address", kinds)
            self.assertIn("sensitive_path", kinds)

    def test_source_repository_itself_is_pii_clean(self) -> None:
        report = privacy_check.scan_repository(REPO_ROOT)
        self.assertTrue(report["passed"], f"Unexpected PII findings: {report['findings']}")


if __name__ == "__main__":
    unittest.main()
