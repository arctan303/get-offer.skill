from __future__ import annotations

import struct
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import audit_resume  # noqa: E402
import build_resume  # noqa: E402

THEME_PATH = REPO_ROOT / "templates" / "themes" / "default-zh-single.json"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

# Strict ECMA-376 CT_PPrBase element rank order enforced by Microsoft Word
PPR_ORDER = {
    "pStyle": 1,
    "keepNext": 2,
    "keepLines": 3,
    "numPr": 4,
    "pBdr": 5,
    "tabs": 6,
    "spacing": 7,
    "ind": 8,
    "contextualSpacing": 9,
    "jc": 10,
}


def make_tiny_png(w: int = 90, h: int = 120) -> bytes:
    raw = b"".join(b"\x00" + (b"\xd0\xd8\xe2" * w) for _ in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


SAMPLE_MD = """# 测试简历源码

<!-- resume-header:start -->
姓名：林远
身份：机械电子工程 / 本科 / 2027 届
学校：江城理工大学
排名：专业前 15%
电话：138-0000-0000
邮箱：linyuan@example.com
个人主页：[linyuan.example.com↗](https://linyuan.example.com)
网申教育栏：江城理工大学 · 机械电子工程（本科） | 2023.09 - 2027.06
<!-- resume-header:end -->

<!-- resume-body:start -->
## 核心技能
SolidWorks 建模 || AutoCAD 工程图 || 样机装调测试

## 实习经历
### 星瀚智能装备｜结构实习生 | 2026.06–2026.09 · 苏州
- **治具出图与排障：**拆分 26 张二维加工图，排查气缸行程干涉并跟进车间修订退刀槽。
<!-- resume-body:end -->
"""


class BuildAndAuditTests(unittest.TestCase):
    def _assert_openxml_word_schema_clean(self, docx_path: Path) -> ET.Element:
        with zipfile.ZipFile(docx_path) as zf:
            names = set(zf.namelist())
            self.assertIn("[Content_Types].xml", names)
            self.assertIn("_rels/.rels", names)
            self.assertIn("word/document.xml", names)
            self.assertIn("word/fontTable.xml", names)

            # Root of fontTable.xml MUST be <w:fonts>, otherwise Word flags file corruption
            ft_root = ET.fromstring(zf.read("word/fontTable.xml"))
            self.assertEqual(ft_root.tag, f"{{{W_NS}}}fonts")

            # OPC rels must use default package relationships namespace without ns0 prefix
            rels_raw = zf.read("_rels/.rels").decode("utf-8")
            self.assertIn('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">', rels_raw)

            doc_root = ET.fromstring(zf.read("word/document.xml"))
            for ppr in doc_root.iter(f"{{{W_NS}}}pPr"):
                ranks = [PPR_ORDER[c.tag.split("}", 1)[-1]] for c in ppr if c.tag.split("}", 1)[-1] in PPR_ORDER]
                self.assertEqual(ranks, sorted(ranks), f"Invalid CT_PPrBase element order: {ranks}")
            return doc_root

    def test_builds_no_photo_photo_and_ats_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            md_path = tdir / "resume.md"
            md_path.write_text(SAMPLE_MD, encoding="utf-8")
            photo_path = tdir / "avatar.png"
            photo_path.write_bytes(make_tiny_png())

            # 1. No-photo compact mode
            out_no_photo = tdir / "no_photo.docx"
            res1 = build_resume.build_resume_docx(md_path, THEME_PATH, out_no_photo)
            self.assertFalse(res1["has_photo"])
            self.assertEqual(res1["hyperlink_count"], 1)
            root1 = self._assert_openxml_word_schema_clean(out_no_photo)
            outer_tbl1 = root1.find(f".//{{{W_NS}}}tbl")
            self.assertEqual(len(outer_tbl1.find(f"{{{W_NS}}}tblGrid")), 1)

            # 2. With-photo compact mode
            out_photo = tdir / "with_photo.docx"
            res2 = build_resume.build_resume_docx(
                md_path, THEME_PATH, out_photo, photo_override=photo_path
            )
            self.assertTrue(res2["has_photo"])
            root2 = self._assert_openxml_word_schema_clean(out_photo)
            outer_tbl2 = root2.find(f".//{{{W_NS}}}tbl")
            self.assertEqual(len(outer_tbl2.find(f"{{{W_NS}}}tblGrid")), 2)

            # 3. ATS mode injects standalone 教育经历 section
            out_ats = tdir / "ats.docx"
            build_resume.build_resume_docx(md_path, THEME_PATH, out_ats, mode="ats")
            self._assert_openxml_word_schema_clean(out_ats)
            audit_ats = audit_resume.audit_resume(docx_path=out_ats)
            self.assertTrue(audit_ats["ats_simulation"]["standalone_education_section"])
            self.assertEqual(audit_ats["ats_simulation"]["portal_notes"], [])

    def test_auditor_catches_draft_leaks_cliches_forbidden_claims_and_beisen_trap(self) -> None:
        bad_md = """<!-- resume-header:start -->
姓名：林远
身份：2027 届本科
电话：138-0000-0000
邮箱：linyuan@example.com
<!-- resume-header:end -->
<!-- resume-body:start -->
## 核心技能
精通 SolidWorks，赋能研发团队打通闭环，具有极强的抗压能力。
## 项目经历
### 测试项目 | 2025.09–2026.01
- 实现工业级高速分拣产线落地（数据待确认）。
<!-- resume-body:end -->
"""
        with tempfile.TemporaryDirectory() as tmp:
            md_path = Path(tmp) / "bad.md"
            md_path.write_text(bad_md, encoding="utf-8")
            report = audit_resume.audit_resume(
                content_path=md_path,
                forbidden_terms=["工业级高速分拣产线落地"],
            )
            self.assertFalse(report["passed"])
            err_kinds = {e["kind"] for e in report["errors"]}
            self.assertIn("draft_marker_leak", err_kinds)
            self.assertIn("forbidden_claim", err_kinds)

            warn_kinds = {w["kind"] for w in report["warnings"]}
            self.assertIn("ai_cliche_or_empty_claim", warn_kinds)
            self.assertIn("high_commitment_qualifier", warn_kinds)

            notes = "\n".join(report["ats_simulation"]["portal_notes"])
            self.assertIn("北森/Moka", notes)


if __name__ == "__main__":
    unittest.main()
