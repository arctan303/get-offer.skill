---
name: resume-tailor
description: Select evidence for a target JD or role family, write competitive anti-cliche Chinese resume bullets, compile editable single-column DOCX/PDF and run ATS/quality audits.
---

# 简历定制、构建与双重审计（resume-tailor）

## Purpose

围绕单个目标 JD 或岗位族，从 `docs/` 事实库选取最强个人证据，写出**有竞争力、无 AI 套话、经得起追问**的中文简历源码，并调用确定性工具链输出干净可编辑的默认单栏 `.docx`、`.pdf` 及质量/网申解析报告。

## Trigger

- 用户要求针对某个岗位 JD 或某个岗位族生成、修改、压缩或微调简历。
- 用户要求调整简历版式细节（有无证件照、抬头字段增删、一页篇幅裁剪、导出北森/Moka 网申高兼容版）。
- 用户明确认可某版预览稿，要求定稿转正（调用 `promote`）。

事实库完全空白时先走 `profile-onboarding`。

## Required context

- `AGENTS.md`、`docs/decisions.md`（生效版式与方向决定）、`docs/basic-info.md`、`docs/education.md`。
- 目标岗位 JD（若有）或对应 `docs/targets/<方向>.md`，以及被选用的实习/项目事实卡。
- 默认主题配置 `templates/themes/default-zh-single.json` 与构建/审计脚本。

## Workflow

1. **证据映射与选材**：
   - 有 JD 时：将 JD 核心职责逐项对应到个人最强证据；弱相关经历大胆折叠或剔除，保一页高信息密度。
   - 无 JD 时：按对应 `docs/targets/` 岗位族选材规则构建方向基准版。
2. **撰写受控 Markdown 简历源码**（存入 `docs/applications/<YYYYMMDD>-<slug>.md`）：
   - 顶部简记本轮用途、引用事实源与选材改动依据。
   - 正文严格包裹在 `<!-- resume-header:start/end -->` 与 `<!-- resume-body:start/end -->` 标记内。
   - **技能栏**写能独立承担的具体工作；**经历要点**遵循 `**加粗动作焦点：**本人行动 + 对象/工程或业务约束 + 可核验交付或结果`。
   - **力度保护**：核对每个项目事实卡的 `禁用表述`，不越界揽功，但也绝不把内部免责备注写进正式简历。
3. **编译可编辑 `.docx` 并导出 `.pdf`（输出至 `deliverables/resume-previews/`）**：
   - 运行 `python scripts/build_resume.py --content <md> --output deliverables/resume-previews/<名称>_预览.docx`（需要北森/Moka 网申自动解析教育时间时加 `--mode ats` 或双出）。
   - 运行 `python scripts/export_pdf.py --docx <预览.docx> --pdf deliverables/resume-previews/<名称>_预览.pdf --max-pages 1`。若报一页溢出，优先删减低相关条目或赘字后重编，不用缩到极小字号硬塞。
4. **执行确定性双重审计**：
   - 运行 `python scripts/audit_resume.py --content <md> --docx <预览.docx> --forbid <事实卡禁用词>`。
   - 存在 `errors`（草稿标记泄漏、禁用词违规、非法链接）必须修正后重出；对 `warnings`（AI 套话、高承诺词）主动替用户改实或说明追问风险；如实向用户汇报 `ats_simulation.portal_notes` 中的网申填表提醒。
5. **预览交付与确认转正**：
   - 交付预览 `.docx` 与 `.pdf` 的可点击文件链接。**未经用户明确认可，严禁直接覆盖 `deliverables/resumes/` 下的正式简历**。
   - 用户确认定稿后，调用 `python scripts/manage_deliverables.py --workspace <路径> promote --preview <预览文件> --name <正式文件名> --source-md <md>` 自动归档旧版并刷新首页。

## Output

- 简历 Markdown 源码及生成的预览 `.docx` / `.pdf` 可点击链接。
- 选材与改动要点、实际页数、`audit_resume.py` 审计结论及北森/Moka 网申填表注意事项。

## Stop or escalate

- 核心卖点存在未决事实冲突（位于 `conflicts-and-open-questions.md`）：暂停使用争议句，用已确认事实先行出稿并提示用户。
- 本地无 Word/WPS/LibreOffice 导致 PDF 自动导出不可用：如实交付已通过审计的可编辑 `.docx` 链接并说明本地导出缺口，不伪造 PDF 已验证结论。

## References

Markdown 简历源码规范与改写对照见 [stage-contract.md](references/stage-contract.md)。
