# Project Continuity

**让一个没参与旧聊天的 AI Agent，不重放完整历史，也能安全、准确地接手长期项目。**

[English](README.en.md) · [当前实用系统](docs/CURRENT-SYSTEM.zh-CN.md) · [Agent 安装/迁移](docs/AGENT-SETUP.zh-CN.md) · [规范](docs/SPECIFICATION.zh-CN.md) · [模板](docs/TEMPLATES.md) · [多会话协调](docs/COORDINATION.zh-CN.md) · [EverOS / 多项目联动](docs/EVEROS-INTEGRATION.md) · [路线图](ROADMAP.md)

## 本地接续工具（开发中）

在仓库根目录运行 `python -I -B -X utf8 project-workbench/scripts/continuity.py context --brief`，查看当前分支、提交、改动和交接线索。见[本地接续指南](project-workbench/references/local-runtime.md)，包含 Codex 会话事件、可选 EverOS 检索、交接卡与多工作区任务认领。默认不启动后台服务，不发布到 GitHub。

## 宣传片

https://github.com/user-attachments/assets/33304125-2ee3-4a0c-be0d-aebf209cf959

60 秒演示：主控拆任务、各 Agent 按难度认领、额度用尽时由其他 Agent 读同一份 Handoff 接手、EverOS 回源核验、评审合并归档。

角色图为网友 AI 生成，作者不详，如有侵权请联系删除。

Project Continuity 是一套面向 ChatGPT、Codex、Claude Code、Antigravity、OpenCode 等 Agent 的**跨会话 / 跨 Agent 项目连续记忆协议**。

它不是聊天记录归档器，也不是向量数据库。它只解决三个问题：

> **现在要记什么？什么能信？下一个 Agent 怎么继续？**

当前公开基线：**Project Continuity v1.1 稳定协议 + Project Workbench `2.0.0-rc.4` 预发布候选**。rc.4 将真实使用中的核心恢复/协作路径收紧为 **Fast Resume → active Issue/PR → minimal live check → Next Action**，并加入 GitHub Cloud Queue / CLAIM 与 branch/worktree 隔离。详见 [v2.0.0-rc.4 release notes](docs/release-notes-v2.0.0-rc.4.md)。

> Project Workbench 现在采用 **one canonical Skill, many runtime adapters**：所有 Agent 共用 `~/.agents/skills/project-workbench`；ChatGPT / Codex / Cursor / Antigravity 等差异只放各自全局提示词、User Rules 或 AGENTS.md，不维护长期分叉的 Agent 专用 Workbench。

## 为什么需要它

长项目最常见的问题不是模型完全失忆，而是：

- 新对话不知道项目真正做到哪；
- Worker 说“完成”被后续摘要误写成 PASS；
- 几个并行 Agent 修改同一项目后发生串台或双写；
- 为了恢复上下文，被迫重读几万字旧聊天和巨型 worklog；
- AI 生成的历史摘要被当成当前事实或生产授权；
- 已经关闭的阶段仍然长期占据活跃上下文。

Project Continuity 把这些问题拆成几个稳定对象：

```text
Project Spine
  ├─ Handoff Card              当前交接面
  ├─ Current Requirements      当前有效需求
  ├─ Protected Invariants      绝不能破坏的边界
  ├─ Work Node                 可独立推进 / 验收 / 关闭的工作单元
  ├─ Current Resume Point      半路暂停时的物理执行边界
  ├─ Closure Memory            已关闭阶段留下的压缩记忆
  └─ Source Pointers           需要时回到 repo / artifact / 原始证据
```

核心验收标准只有一个：

> **一个完全没参与前面工作的强 Agent，仅通过 Project Spine、相关 Closure Memory 和必要项目文件，能否安全开始下一步？**

## 核心原则

### Lifecycle over chronology

按**工作生命周期**拆 Work Node，不按日期、聊天次数或 Prompt 数量拆账本。已完成 Node 生成 Closure Memory，详细过程退出正常恢复路径。

### 授权、当前观测与验收分开

不要再把三种不同问题塞进一条“可信度排序”：

- **允许做什么**：看当前用户授权、任务 scope、权限与仓库策略；
- **现在实际是什么**：看当前 repo / files / tests / process / endpoint / live observations；
- **哪一版曾经通过验收**：看绑定到准确 source/artifact、环境和 required evidence 的验收记录。

因此遇到漂移时应表达为：

```text
A was accepted
B is running now
B has not been accepted yet
```

而不是让历史 PASS 覆盖当前运行事实，也不是让当前运行版本自动继承旧 PASS。

```text
Worker COMPLETE != PASS
Candidate != Accepted State
Merged Source != Staging Accepted != Production Released
```

### Closure over replay

正常接手优先读 Closure Memory，不重放完整旧聊天。

### In-flight 与 Closed Memory 分开

Closure Memory 适合“已经结束的阶段”；Current Resume Point 适合“文件改了一半、测试刚失败、临时服务还在跑”的中途接手。

### Multi-session fail closed

同一个项目可以有多个会话，但：

- 当前明确任务优先于项目级焦点；
- 有效 Session Pin 不被后来更新的 Primary Focus 静默带跑；
- fresh/cold conversation 不静默复用旧 Logical Session Key；
- claimant / ownership 无法证明时进入 `OWNERSHIP_UNCERTAIN`；
- shared/candidate 写入默认 fail-closed 为只读；
- 重叠写入串行，或用 branch/worktree 做真实物理隔离。

### Governance proportionality

不是所有任务都要 Issue、Milestone、Reviewer 和 RFC。高风险或长期工程可以使用：

```text
GitHub Issue / task
→ short-lived branch / worktree
→ implementation + focused checks
→ PR / candidate-bound review
→ early integration
→ Merge
→ Staging / Release Gate
→ compact handoff / Closure Memory

Work Node 只在执行连续性真的有帮助时补充，不复制完整 GitHub Issue
```

简单修改就保持简单；持续项目也只使用达到正确性与可恢复性所需的最小治理层级。

## 5 分钟开始使用

### 方式 A：纯 Markdown

复制：

- `examples/compact-project/README.md`：小项目；
- `examples/full-project/README.md` + `worklogs/`：长期项目；
- `docs/TEMPLATES.md`：完整模板。

把项目入口固定为一个 Project Spine，然后告诉 Agent：

```text
先读取本项目的 Project Spine。
恢复当前目标、有效需求、Protected Invariants、当前 Work Node、
Relevant Closure Memory 和 Next Action。
不要默认重放全部旧聊天；当前事实需要时重新检查 repo/live state。
```

### 方式 B：Project Workbench Skill

仓库内提供 `project-workbench/`，把 Project Continuity 变成按需工作流控制面。

平台适配见：

- [ChatGPT](integrations/chatgpt.md)
- [Codex](integrations/codex.md)
- [Cursor](integrations/cursor.md)
- [Claude Code](integrations/claude-code.md)
- [Antigravity / generic agents](integrations/generic-agent.md)

当前推荐结构：

- canonical Skill：`~/.agents/skills/project-workbench`；
- ChatGPT：`prompts/chatgpt-custom-instructions.zh-CN.md`；
- Codex：`prompts/codex-agents.zh-CN.md`；
- Cursor：`prompts/cursor-user-rules.zh-CN.md`；
- 其它 Agent：复用同一 Skill，仅在全局规则中写运行时差异。

平台中立模板见 `prompts/global-guidance.zh-CN.md`。

## 与 EverOS 联动

Project Continuity 和 EverOS 解决的是不同层：

```text
Source conversations / raw artifacts
                 │
                 ▼
              EverOS
  derived semantic memory / historical clue
                 │
       历史缺口时检索 source clue
                 ▼
         Project Continuity
 current project state / authority / handoff
                 │
                 ▼
       repo / files / live verification
```

**EverOS 不等于 Project Continuity，Project Continuity 也不替代 EverOS。**

- Project Continuity：回答“这个项目现在应该相信什么、下一步是什么”；
- EverOS：回答“过去可能发生过什么、相关来源在哪里”；
- 原始会话 / repo / live state：在需要精确证据时回源。

更重要的是，EverOS 让**多个彼此独立的项目共享历史经验，而不是共享当前 authority**：

```text
Project A source history ─┐
Project B source history ─┼──► EverOS shared historical index
Project C source history ─┘              ▲
                                         │ semantic search
Current Agent ─► Project B Spine ────────┘
                     │
                     ▼
             source / repo verify
                     │
                     ▼
           only update Project B state
```

因此一个项目里踩过的坑、做过的实验、设计取舍可以被另一个项目找到并复用；但 Project A 的 `PASS`、production state、authorization 或 owner **不会自动传播**给 Project B。

现有 EverOS 开源 fork：<https://github.com/biaobiao2233/EverOS>

桌面控制台：<https://github.com/biaobiao2233/everos-control-center>

完整联动效果、跨项目例子和 authority 边界见 [docs/EVEROS-INTEGRATION.md](docs/EVEROS-INTEGRATION.md)。

## 吸收了哪些项目 / 方法的优点

Project Continuity 不是这些项目的 fork，也没有复制它们的源代码。它吸收的是公开设计思想，再通过自己的跨 Agent dogfood 重新约束。

| 来源 | 吸收的核心思想 | 没有照搬的部分 |
|---|---|---|
| [SpineCodex](https://github.com/GhabiX/SpineCodex) | Work Node lifecycle、closed-node memory、完成阶段退出活跃上下文 | 不 fork Codex；v1 不做 SpineJIT runtime |
| GitHub 工程协作 | Issue、Milestone、PR-style Candidate、required checks、Merge ≠ Release | 不重造完整 Project Board / Bot / Webhook |
| [Orca](https://github.com/stablyai/orca) | authority decomposition、显式 ownership transfer、worktree 物理隔离、无法证明时 fail closed | 不引入 daemon / heartbeat / orchestration DB 作为 v1 前提 |
| EverOS 联动实践 | derived semantic memory 只做历史 clue / source locator | 不把 AI 压缩历史当 raw ground truth 或当前授权 |

完整 prior art 和边界见 [docs/PRIOR_ART.md](docs/PRIOR_ART.md)。

## 已实际验证过什么

公开设计来自真实 dogfood，不是只写了模板：

- fresh ChatGPT 在不读取旧聊天的情况下完成项目接手；
- ChatGPT → Antigravity → ChatGPT bounded handoff + independent review；
- 多会话 `Session Pin vs Primary Focus` 冲突；
- fresh claimant 冒用旧 Logical Session Key 时 fail-closed；
- explicit release → new receiver re-read/accept handoff；
- Codex Project Workbench explicit invocation / anti-ceremony Receiver Eval；
- Reviewer 修改 candidate 会使本轮独立性失效的边界验证。

设计演进见 [docs/EVOLUTION.md](docs/EVOLUTION.md)。

## 未来准备怎么更新

不会为了版本号强行堆功能。路线按真实摩擦触发：

### v1.x — Markdown ergonomics

- 更多真实项目 dogfood；
- Compact Spine 的长期维护收益量化；
- 公共示例与多平台安装说明；
- schema / drift lint，不改变 authority model。

### v2 — Fast Resume + GitHub-first multi-agent workflow（当前 RC）

`2.0.0-rc.4` 聚焦实际使用中最影响接手速度和多 Agent 协作的路径：

- fresh coordinator 默认 **Fast Resume**：Handoff → active Issue/PR → minimal live check → Next Action；
- Handoff 只保留 Objective / Gate / Active Item / Blocker / Invariants / Next Action，不复制项目历史；
- GitHub 负责 durable Issues / PRs / commits / reviews / CI，避免第二套长期账本；
- Cloud Queue + CLAIM 让多个 Agent 从 canonical tracker 自主领取 bounded task；
- 一个 writable task 对应一个独立 branch/worktree，并保持 reviewer/verifier candidate-read-only；
- 所有 Agent 共用 `~/.agents/skills/project-workbench` 这一份 canonical Skill；Cursor / Codex / ChatGPT 等运行时差异只放各自全局规则。

旧 rc.3 的 read-only checker / installer 仍保留为兼容资产，但不是 rc.4 核心工作流的前提。rc.4 尚未在所有 host 上完成 fresh-receiver 验收，因此不复用旧版本本地测试数字来声明本版本已通过。

当前 Skill 在不升 `VERSION` 的前提下补充了队列规则（未写入已发布的 rc.4 release notes）：

- 可领取任务另标工作量 `D1` / `D2` / `D3`（GitHub label + 正文栏位），与 L0-L3 风险层级分开；
- Worker 按剩余上下文、额度、工具和沙箱自选或放弃任务；这只是建议，不给厂商或模型排名，最早的有效 CLAIM 仍然有效；
- Coordinator 和 Worker 都可替换：读同一份 Handoff 和 active Issue/PR 即可接手，不重放聊天。离开时能写就留下 `RESULT: BLOCKED` 和 resume point；接手者对已释放、主人改派或按规则过期的 claim 发新 CLAIM。所有权无法证明时 `OWNERSHIP_UNCERTAIN`，只读并询问人。谁可以当 Coordinator 由项目的 `Coordinator hosts` 配置。

### v3 — Runtime Context Injection / Hooks（实验）

- 长期目标是不再依赖 Agent 主动调用 Skill / 主动读取 Project Spine；
- 由 host/runtime/adapter 在模型开始工作前自动 materialize 当前项目的最小 Project Context Packet；
- 根据 Active Node 选择相关 context，closed-node memory 只投影 Closure Memory；
- 优先覆盖 Codex，并设计可复用到 Claude Code / OpenCode / Antigravity / generic Agent；网页版 AI 在平台能力允许时通过 native hook 或 browser/local companion 接入；
- 自动注入只携带当前项目的 authority context；EverOS / 跨项目 memory 默认仍是 derived clue，不自动晋升为当前事实；
- injection 可见、可关闭、可审计，并 fail-open-to-original-context。

这里的 **automatic context feed 不等于 implicit Skill invocation**：implicit Skill 仍要靠模型主动决定调用，而 v3 目标是在模型做这个决定之前就把最小正确项目上下文送进去。这个方向受到 SpineCodex runtime context management 的启发，但 Project Continuity 不要求 fork Codex，也不把 SpineJIT 作为前提。

### v4 — Optional Local Context Proxy（研究）

- 请求发送前的工具输出去噪 / 上下文压缩；
- passthrough / secret redaction / protocol integrity；
- 不把 HTTPS MITM 作为默认方案。

`Tamp`、`ContextPilot`、`TokenTamer`、`secondwind` 目前只属于 v4 prior-art research，**尚未进入 Project Continuity v1.x 实现**。

详见 [ROADMAP.md](ROADMAP.md)。

## 仓库结构

```text
.
├─ docs/                       协议、模板、治理、并发、prior art
├─ examples/                   可直接复制的示例项目
├─ integrations/               ChatGPT / Codex / Claude Code / generic agent
├─ prompts/                    可选的全局提示词 / ChatGPT 用户级绑定
├─ project-workbench/          canonical Skill core
├─ ROADMAP.md
├─ CONTRIBUTING.md
└─ LICENSE
```

## 安全 / 隐私

Project Continuity 文件通常会保存项目状态，因此可能间接暴露：路径、内部架构、服务状态、客户信息或未发布功能。

公开仓库不要提交：

- token / password / OAuth secret / private key；
- 私有生产 endpoint；
- 用户完整聊天历史；
- 未经授权的第三方源码或日志；
- 把 derived memory 当成用户原话的内容。

生产或权限操作永远需要当前授权和 live verification，不能因为 Handoff 写着“可操作”就自动继承授权。

## License

MIT。详见 [LICENSE](LICENSE)。

Prior art 只做设计引用；本仓库没有包含 SpineCodex、Orca 或其它 prior-art 项目的源代码。

