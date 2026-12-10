---
name: profile-onboarding
description: Bootstrap or update the personal career fact base from raw resumes, project notes or spoken interviews using structured fact cards, direct oral acceptance and high-value gap questions.
---

# 冷启动建库与事实采信（profile-onboarding）

## Purpose

把零散的旧简历（DOCX / PDF / 文本）、作品材料或用户口述经历，快速拆解成结构清晰的 `docs/` 唯一事实源与首个目标岗位族，不让新用户面对空白 Markdown 无从下手，也绝不搞“审讯式技术问卷”。

## Trigger

- 工作区尚未建立个人事实库（`docs/basic-info.md`、`experience.md`、`projects/` 仍为模板占位状态）。
- 用户丢入旧简历、新项目材料或大段补充经历，要求录入/更新事实库。
- 用户切换或新增一个求职主方向（需新建 `docs/targets/<role-family>.md`）。

已有完整事实库且仅针对单个 JD 微调出稿时，直接使用 `resume-tailor`。

## Required context

- `AGENTS.md` 中的三级采信规则、力度保护原则与隐私披露分级。
- 用户提供的旧简历文件、项目链接、作品集或对话口述。
- 现有 `docs/` 目录文件（若为增量录入，先读 `docs/README.md` 与 `docs/decisions.md`）。

## Workflow

1. **若工作区未初始化**：先运行 `scripts/init_workspace.py --target <工作区路径>` 生成空白骨架。
2. **提取已知事实入库**：从用户提供的旧简历或自述中抽取基本信息、教育（务必保留 `YYYY.MM - YYYY.MM` 标准起止年月供网申使用）、实习/工作、项目、技能证据与奖项证书，写入对应 `docs/` 文件。
3. **建立顶部结构化事实卡**：每段主要实习与项目顶部必须补齐事实卡（`当前真实阶段 / 本人职责边界 / 团队或上游边界 / 可核验交付物 / 禁用表述`）。
4. **严格执行三级采信（拒绝过度盘问）**：
   - 用户本人明确口述或确认的经历直接作为有效事实入库；证书、照片等原件未就绪仅记入 `conflicts-and-open-questions.md` 的“异步资料归档待办”，**绝不阻塞后续写简历**。
   - 只筛选**新旧材料直接自相矛盾**或**严重缺失个人分工/交付物、直接影响目标岗位核心卖点**的缺口，单轮最多向用户追问 2 个高价值问题（不盘问边缘弱项或琐碎软件按钮参数）。
5. **生成首个目标岗位族与决策速览**：根据用户的求职意愿与硬约束（届别、四六级/外语证书、意向城市），更新 `docs/decisions.md` 顶部生效速览，并创建 `docs/targets/<主攻方向>.md`。
6. **若修改了既有事实**：运行 `scripts/manage_deliverables.py --workspace <路径> scan-impact --fact <文件名>`，列出受影响的在用简历源码与面试材料。

## Output

- 已写入的 `docs/` 事实文件链接与结构化事实卡摘要。
- 异步归档清单（不阻塞出稿）与真正待确认的 1～2 个高价值问题（若信息已足够则直接告知可进入 `resume-tailor` 出第一版预览）。
- 若为事实更正，附带受影响的在用稿件列表。

## Stop or escalate

- 用户尚未说明目标求职方向且从旧材料无法判断主线：先问清最想投的 1～2 个岗位方向及硬约束（城市/底线），再建 `targets/`。
- 发现旧简历存在明显越级揽功或前后时间线冲突：在 `conflicts-and-open-questions.md` 挂起争议句并向用户核实，不擅自删改用户真实贡献。

## References

执行细节与正反例见 [stage-contract.md](references/stage-contract.md)。
