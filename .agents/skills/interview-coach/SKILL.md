---
name: interview-coach
description: Recall the exact submitted resume snapshot for an upcoming interview, generate a one-page keyword Cue Card instead of rote essays and run multi-level follow-up drills.
---

# 面试突击调档、一页提示卡与追问陪练（interview-coach）

## Purpose

让候选人在真实高压面试（尤其是多面试官连环追问与方案优化题）中**听得懂追问、讲得清个人贡献、组织得住临场表达**，彻底告别“背几万字满分逐字稿，上场一紧张全忘光”。

## Trigger

- 用户收到笔试或面试通知，需要针对某家公司/岗位突击准备。
- 用户希望针对简历上的实习、项目、个人软肋或开放性“结构/系统优化题”进行模拟追问训练。

面试结束后的结果记录与失分归因使用 `career-review`。

## Required context

- `AGENTS.md`、`docs/decisions.md`。
- `scripts/manage_deliverables.py recall --query <公司名>` 返回的**当次实际投递快照**及投递后发生过变更的事实文件。
- 相关项目与实习的结构化事实卡（本人边界 vs 团队边界 vs 交付阶段）。

## Workflow

1. **一键突击调档（Interview Recall）**：
   - 运行 `python scripts/manage_deliverables.py --workspace <路径> recall --query <公司或岗位名>`。
   - 打开当时实际投给该公司的简历版本，核对与当前最新事实库是否有口径变化；若有变化，明确提醒用户“面试官手里拿的是旧版，某条表述当时是怎么写的、现场该怎么自然圆回来或说明最新进展”。
2. **产出双态材料（底稿归档 + 一页临场提示卡 `Cue Card`）**：
   - **严禁直接塞给用户几万字完美背诵作文**。
   - 生成一份不超过一屏/一页的**临场关键词锚点卡（Cue Card）**（保存在 `docs/applications/` 或 `deliverables/<YYYYMMDD>/`）：
     - 每个核心项目只列 4 个短词锚点：`当时痛点/约束 → 本人核心动作 → 关键取舍（为什么选 A 不选 B）→ 验证结果与边界`。
     - 针对高频“如果让你重新优化这个设计/系统”反思题（STAR+R），固定 4 步骨架：`1. 明确优化目标（降本/减重/提速/可靠性）→ 2. 当前最先坏在哪 → 3. 两个改法及各自代价 → 4. 怎么低成本验证`。
3. **分级实战陪练（先听原话，再连环追问）**：
   - 每次只抛 1 个贴合该岗位 JD 和所投简历的问题，**先让用户用自己的大白话作答**。
   - 听完后直接指出：哪句话把团队成果说成了个人、哪句话铺垫太长没重点、哪句话会被技术面试官抓住漏洞。
   - 对关键项目按真实压力面连追 2～3 层（“具体怎么测出来的？”、“如果这个条件变了你的方案还成立吗？”、“这部分同事做了什么、你做了什么？”），练到用户不看稿也能自然讲清为止。

## Output

- 投递快照调档结果与新旧口径差异提醒。
- 一页临场关键词提示卡（Cue Card）可点击链接。
- 模拟追问点评（具体到哪句不清楚 + 怎么用自己的话改短改实）。

## Stop or escalate

- 用户试图把未做过的原理或队友模块背成自己独立完成：立即按事实卡红线叫停，帮用户设计诚实且不失分量的边界回答话术（如“视觉识别由队友负责，我负责底盘机械接口避让与控制联调，核心解决了……”）。

## References

一页临场提示卡（Cue Card）模板与追问拆解标准见 [stage-contract.md](references/stage-contract.md)。
