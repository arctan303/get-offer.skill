# Phase 03：五大求职核心 Skills 与三态交付/调档脚本

- **目标与范围**：
  - 实现 `scripts/manage_deliverables.py`：提供确定性的子命令：
    - `promote`：将用户确认的预览简历转正至 `deliverables/resumes/`，自动按日期归档旧正式版至 `archive/` 并更新版本台账。
    - `snapshot`：为正式简历生成带日期与 SHA256 短指纹的 `deliverables/submitted/` 投递快照，避免多公司投递版本混淆。
    - `recall`：按公司或岗位关键词检索投递台账，调出当时实际投递的快照与源码，并对比当前事实库输出差异提醒。
    - `scan-impact`：当某个项目/实习事实文件发生更正时，扫描引用该文件的在用简历源码与面试材料。
  - 在 `.agents/skills/` 编写 5 个职责清晰、包含统一七章节（Purpose / Trigger / Required context / Workflow / Output / Stop or escalate / References）及阶段参考模板的求职核心 Skills，并在 `.claude/skills/` 建立薄发现适配层：
    1. `profile-onboarding`（冷启动导入旧简历与高价值追问建库）
    2. `resume-tailor`（岗位族/JD 选材、力度保护改写、构建与双重审计）
    3. `job-pipeline`（硬门槛预检、防重台账、网申粘贴块与直投邮件包）
    4. `interview-coach`（快照调档、一页临场关键词锚点卡 `Cue Card` 与分级连环追问）
    5. `career-review`（单场面试双维归因与批次转化漏斗复盘回写策略）
- **非目标**：不在核心仓库绑定特定招聘平台的专有爬虫或私有运行时（在扩展文档中说明如何接入外部搜岗 MCP/脚本）。
- **依据**：[Product-Spec.md](../Product-Spec.md) `REQ-02`、`REQ-05`、`REQ-06`、`AC-04`、`AC-05`。
- **depends_on**：`Phase 01`（`AGENTS.md` 全局契约与工作区结构）、`Phase 02`（`build_resume.py`、`export_pdf.py`、`audit_resume.py` CLI 接口）。
- **supersedes**：无。
- **任务与预期产物**：
  - `scripts/manage_deliverables.py`
  - `.agents/skills/{profile-onboarding,resume-tailor,job-pipeline,interview-coach,career-review}/SKILL.md`（及对应 `references/` 模板与 `agents/openai.yaml`）
  - `.claude/skills/{profile-onboarding,resume-tailor,job-pipeline,interview-coach,career-review}/SKILL.md`
- **验收与验证**：
  - 测试 `manage_deliverables.py` 的 `promote → snapshot → 修改事实 → scan-impact → recall` 全链路状态流转。
  - 编写并运行 Skill 结构校验器，确保所有 `SKILL.md` frontmatter、章节、相对链接、命令引用有效且与 `AGENTS.md` 无冲突。
- **风险及具体影响**：R1。改变 Agent 提示词与技能契约直接影响用户交互体验（如防止退回审讯式提问或生成长篇背诵稿），需在各 Skill 中明确反例与停止条件。
- **状态与证据**：实施：完成｜验证：通过（`tests/test_deliverables_and_skills.py` 验证 `promote` 旧版归档、`snapshot` 指纹绑定、`recall` 投后事实更新识别、`scan-impact` 影响扫描，以及 5 个 Skills 章节、YAML 与 Claude 适配层全链接校验）｜审查：不适用
- **当前适用性**：active
