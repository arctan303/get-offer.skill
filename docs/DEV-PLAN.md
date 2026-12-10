# get-offer.skill 开发计划索引（DEV-PLAN）

## 已完成阶段（v0.1.0 首版交付）

| 阶段 | 核心交付成果 | 前置依赖（`depends_on`） | 风险等级 | 当前状态 |
| --- | --- | --- | --- | --- |
| [Phase 01](dev-plan/phase-01.md) | 全局工作契约 `AGENTS.md`、双层隔离骨架、`init_workspace.py`（支持无损 `--upgrade`）与 `privacy_check.py` | 无 | R1 | 已完成并验证（2026-12-10） |
| [Phase 02](dev-plan/phase-02.md) | 参数化默认中文单栏 DOCX 纯代码构建器 `build_resume.py`、跨平台 PDF 导出与 `audit_resume.py`（去 AI 腔 + 北森/Moka 网申解析预检） | Phase 01 | R1 | 已完成并验证（2026-12-10） |
| [Phase 03](dev-plan/phase-03.md) | 五大求职核心 Skills（含 Claude 适配层）与 `manage_deliverables.py`（`promote` / `snapshot` / `recall` / `scan-impact`） | Phase 01、Phase 02 | R1 | 已完成并验证（2026-12-10） |
| [Phase 04](dev-plan/phase-04.md) | 虚构候选人“林远”完整闭环样例（含 Word 原生导出单页 PDF 视觉核验）、8 项 `unittest` 回归套件、开源 `README.md` 与全仓隐私扫描 | Phase 01～03 | R1 | 已完成并验证（2026-12-10） |

## 后续可选演进方向（按真实使用反馈开启）

- 补充可选主题变体（如社招多段经历紧凑两页版、中英双语对照主题）。
- 补充将旧版自由格式 `.docx` / `.pdf` 自动预转换为初版事实卡草稿的辅助导入脚本。
