# 当前仓库状态（get-offer.skill）

当前阶段：**v0.1.0（Phase 01～04）已完成开发、本地 Word 单页渲染验证、自动化回归测试与零隐私扫描**。

## 架构与核心能力快照

- **全局求职契约**：[`AGENTS.md`](../AGENTS.md) 定义单一事实源、三级采信（用户口述即采信、异步归档不阻塞、仅追问高价值直接冲突）、力度保护、三态交付与外发强授权。
- **五大核心 Skills**：规范目录位于 [`.agents/skills/`](../.agents/skills/)（`profile-onboarding`、`resume-tailor`、`job-pipeline`、`interview-coach`、`career-review`），并在 [`.claude/skills/`](../.claude/skills/) 提供薄发现适配入口，兼容对话式安装与 `npx skills add`。
- **零第三方强依赖 Python 标准库工具链**（[`scripts/`](../scripts/)）：
  - `init_workspace.py`：一键将框架与空白求职骨架部署到任意私有目录，支持 `--upgrade` 无损升级（保留用户事实库与自定义修改）。
  - `build_resume.py` + [`default-zh-single.json`](../templates/themes/default-zh-single.json)：纯代码从零构建可编辑 `.docx`（支持有照/无照自适应抬头、`--mode compact` 与 `--mode ats` 标准教育栏切换）。
  - `export_pdf.py` + `export_docx_pdf.ps1`：优先调用本地 Word/WPS COM 原生导出 PDF（跨平台回退 LibreOffice），自动检查一页溢出。
  - `audit_resume.py`：拦截草稿标记/禁用词泄漏、中文 AI 空洞套话，并模拟北森/Moka 网申纯文本流抽取预警。
  - `manage_deliverables.py`：确定性收口 `promote`（转正归档）、`snapshot`（指纹快照）、`recall`（面试调档）与 `scan-impact`（事实变更影响扫描）。
  - `privacy_check.py`：公开仓库提交前扫描手机号、身份证号、个人邮箱及私有路径文件。
- **完整虚构闭环样例**：[`examples/demo-candidate/`](../examples/demo-candidate/)（含合成证件照及经本地 Word 实际编译导出的单页 [`.docx`](../examples/demo-candidate/deliverables/resumes/林远_机械结构简历.docx) 与 [`.pdf`](../examples/demo-candidate/deliverables/resumes/林远_机械结构简历.pdf)）。

## 验证入口

```bash
python -B -m unittest discover -s tests -v
python scripts/privacy_check.py --root .
```

## 文档导航

- 开源首页与 AI 助手一键安装说明：[README.md](../README.md) · [快速上手指南](quickstart.md)
- 产品需求规范：[Product-Spec.md](Product-Spec.md)
- 开发阶段与验收记录：[DEV-PLAN.md](DEV-PLAN.md)

## 当前限制

- 招聘平台（如 BOSS 直聘、实习僧等）网页自动化未纳入核心仓库强依赖，由外部可选 MCP / 浏览器工具按用户授权配合 `job-pipeline` 台账使用。
- 无本地 Microsoft Word / WPS / LibreOffice 的纯无头环境可正常编译 `.docx` 并完成文本审计，但 PDF 导出需安装 LibreOffice 或桌面办公软件。
