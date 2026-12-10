"""Deterministic Chinese resume quality & domestic ATS (Beisen/Moka) parse auditor.

Checks:
1. Draft/placeholder leakage & forbidden fact-boundary phrases (blocking errors).
2. Robotic AI buzzwords, empty self-evaluations, and high-commitment overclaims (warnings).
3. Domestic campus/social recruiting portal (Beisen / Moka / Feishu) linear text-stream
   extraction simulation, including the classic '202X 届' missing date-range trap.
"""
from __future__ import annotations

import argparse
import json
import re
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

DRAFT_MARKERS = (
    "待确认",
    "待补充",
    "_待填写_",
    "待核实",
    "TODO",
    "TBD",
    "FIXME",
)

META_LEAK_MARKERS = (
    "版本说明",
    "投递策略",
    "面试引导",
    "禁用表述",
    "内部备注",
)

AI_CLICHE_PATTERNS: list[tuple[str, str]] = [
    (r"赋能", "空洞套话“赋能”，建议改为具体技术/工程手段与实际改善对象"),
    (r"抓手", "互联网黑话“抓手”，建议直接写具体工具、机制或交付物"),
    (r"形成闭环|打通闭环|实现闭环", "套话“闭环”，建议写明从输入、处理到验证的实际环节"),
    (r"底层逻辑|顶层设计|组合拳|生态化", "空泛概念词，建议替换为具体架构取舍或工程约束"),
    (r"极强的(抗压|自驱|学习|沟通)|良好的团队协作精神|热爱.*事业", "无证据主观自评，正式简历应靠经历事实证明，建议删去"),
]

HIGH_COMMITMENT_PATTERNS: list[tuple[str, str]] = [
    (r"精通", "高承诺词“精通”极易引发面试官底层原理极限追问；建议改为“独立完成 XX 设计/开发/排障”"),
    (r"全面主导|全权负责|从零到一独立打造", "高归因承诺词，请确认与团队/同事分工边界完全一致，经得起“别人做了什么”追问"),
    (r"完美解决|彻底攻克|行业领先", "绝对化表述，建议改为具体验证状态、指标变化或交付阶段"),
]

STANDARD_SECTION_FAMILIES = {
    "skills": {"核心技能", "专业技能", "技术栈", "技能特长"},
    "experience": {"实习经历", "工作经历", "工作与实习经历"},
    "projects": {"项目经历", "项目经验", "科研与项目经历"},
    "education": {"教育经历", "教育背景"},
    "awards": {"竞赛与证书", "荣誉奖项", "奖项与证书", "荣誉与证书", "证书与奖项"},
}

DATE_RANGE_RE = re.compile(
    r"(20\d{2})[./年-](\d{1,2})\s*(?:[-–—~至到])\s*(?:(20\d{2})[./年-](\d{1,2})|至今)"
)
GRAD_COHORT_RE = re.compile(r"20\d{2}\s*届")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def extract_resume_markdown_segments(md_text: str) -> str:
    parts: list[str] = []
    for seg in ("header", "body"):
        s_tag = f"<!-- resume-{seg}:start -->"
        e_tag = f"<!-- resume-{seg}:end -->"
        if s_tag in md_text and e_tag in md_text:
            parts.append(md_text.split(s_tag, 1)[1].split(e_tag, 1)[0].strip())
    return "\n".join(parts) if parts else md_text


def extract_docx_linear_text(docx_path: Path) -> list[str]:
    lines: list[str] = []
    with zipfile.ZipFile(docx_path) as zin:
        root = ET.fromstring(zin.read("word/document.xml"))
    for p in root.iter(f"{{{W_NS}}}p"):
        chunks = [t.text for t in p.iter(f"{{{W_NS}}}t") if t.text]
        text = "".join(chunks).strip()
        if text:
            lines.append(text)
    return lines


def audit_resume(
    *,
    content_path: Path | None = None,
    docx_path: Path | None = None,
    forbidden_terms: list[str] | None = None,
) -> dict:
    if content_path is None and docx_path is None:
        raise ValueError("Provide at least one of --content or --docx.")

    errors: list[dict] = []
    warnings: list[dict] = []
    ats_notes: list[str] = []

    raw_lines: list[str] = []
    section_titles: list[str] = []

    if content_path is not None:
        seg_text = extract_resume_markdown_segments(content_path.read_text(encoding="utf-8"))
        raw_lines = [ln.strip() for ln in seg_text.splitlines() if ln.strip()]
        for ln in raw_lines:
            if ln.startswith("## "):
                section_titles.append(ln[3:].strip())
            for m in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", ln):
                url = m.group(2).strip()
                if not url.startswith(("https://", "http://")):
                    errors.append({
                        "kind": "invalid_hyperlink",
                        "text": ln,
                        "message": f"正式简历链接须为完整公网 http(s) URL：{url}",
                    })

    docx_lines: list[str] = []
    if docx_path is not None:
        docx_lines = extract_docx_linear_text(docx_path)
        if not raw_lines:
            raw_lines = docx_lines

    full_text = "\n".join(docx_lines if docx_lines else raw_lines)

    # 1. Draft markers, meta leaks, and custom forbidden terms
    for ln in raw_lines:
        for marker in DRAFT_MARKERS:
            if marker in ln:
                errors.append({
                    "kind": "draft_marker_leak",
                    "text": ln,
                    "message": f"正式简历残留未决草稿标记“{marker}”",
                })
        for meta in META_LEAK_MARKERS:
            if meta in ln:
                errors.append({
                    "kind": "internal_meta_leak",
                    "text": ln,
                    "message": f"正式简历混入内部说明字段“{meta}”",
                })
        for term in (forbidden_terms or []):
            if term and term in ln:
                errors.append({
                    "kind": "forbidden_claim",
                    "text": ln,
                    "message": f"触碰事实卡禁用表述红线：“{term}”",
                })

    # 2. Anti-AI cliché & high-commitment checks
    for ln in raw_lines:
        for pattern, msg in AI_CLICHE_PATTERNS:
            if re.search(pattern, ln):
                warnings.append({
                    "kind": "ai_cliche_or_empty_claim",
                    "text": ln,
                    "message": msg,
                })
        for pattern, msg in HIGH_COMMITMENT_PATTERNS:
            if re.search(pattern, ln):
                warnings.append({
                    "kind": "high_commitment_qualifier",
                    "text": ln,
                    "message": msg,
                })

    # 3. Domestic ATS (Beisen / Moka / Feishu) linear stream simulation
    has_phone = bool(PHONE_RE.search(full_text))
    has_email = bool(EMAIL_RE.search(full_text))
    date_ranges = DATE_RANGE_RE.findall(full_text)
    has_cohort_only = bool(GRAD_COHORT_RE.search(full_text))

    all_known_sections = set().union(*STANDARD_SECTION_FAMILIES.values())
    non_standard_sections = [s for s in section_titles if s not in all_known_sections]
    has_edu_section = any(
        s in STANDARD_SECTION_FAMILIES["education"] for s in section_titles
    ) or any(ln.strip() in STANDARD_SECTION_FAMILIES["education"] for ln in docx_lines)

    if not has_phone:
        ats_notes.append("未检测到 11 位手机号，网申与 HR 联系可能受阻。")
    if not has_email:
        ats_notes.append("未检测到邮箱地址，建议补充固定求职邮箱以便接收笔面试通知。")
    if non_standard_sections:
        ats_notes.append(
            f"存在非标准栏目标题 {non_standard_sections}，北森/Moka 解析器可能归类错位，建议改用标准名（如核心技能/实习经历/项目经历/教育经历）。"
        )
    if has_cohort_only and not has_edu_section:
        ats_notes.append(
            "北森/Moka 网申特别提醒：当前为紧凑抬头（标注“202X 届”但未单列“教育经历 + YYYY.MM - YYYY.MM 起止年月”）。"
            "直投邮箱与线下双选会视觉紧凑效果好；若上传企业网申自动填表，提交前请务必人工核对入学与毕业年份，或用 `build_resume.py --mode ats` 导出网申兼容版。"
        )

    return {
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "ats_simulation": {
            "phone_detected": has_phone,
            "email_detected": has_email,
            "date_range_count": len(date_ranges),
            "standalone_education_section": has_edu_section,
            "non_standard_sections": non_standard_sections,
            "extracted_line_preview": (docx_lines or raw_lines)[:8],
            "portal_notes": ats_notes,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit Chinese resume for AI clichés, fact leaks, and ATS parsing.")
    parser.add_argument("--content", type=Path, default=None, help="Resume Markdown file path.")
    parser.add_argument("--docx", type=Path, default=None, help="Compiled .docx file path.")
    parser.add_argument(
        "--forbid",
        action="append",
        default=[],
        help="Forbidden claim substring from fact cards (repeatable).",
    )
    args = parser.parse_args()
    report = audit_resume(
        content_path=args.content,
        docx_path=args.docx,
        forbidden_terms=args.forbid,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
