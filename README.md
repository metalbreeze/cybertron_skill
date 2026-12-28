# Claude Skills 合集

一组从真实项目实践中提炼出来的可复用 Claude Skills（`SKILL.md`）。它们不绑定某个具体技术栈或行业，
专注于把"踩过一次坑之后总结出的方法论"沉淀成可以被 Claude 在未来任何项目里直接触发、直接照做的
检查清单和流程。覆盖 **协作纪律**（诚实、清晰地沟通，不静默截断用户数据、不说内部黑话）、
**工程方法**（跨层一致性、编码源核对、项目文档和第三方API查阅）与 **浏览器测试**（独立Chrome实例和项目profile复用）。

## Skills 一览

| 分类 | Skill | 一句话用途 |
|---|---|---|
| 协作纪律 discipline | [no-fudging](skills/discipline/no-fudging/SKILL.md) | 没验证过的「字段/数据对应关系」不能用肯定语气冒充确定答案 |
| 协作纪律 discipline | [no-internal-jargon](skills/discipline/no-internal-jargon/SKILL.md) | 对用户说话用「名称 + 平台ID」，不说内部数据库序号/开发代号；非通用名称进术语字典，有据可查 |
| 协作纪律 discipline | [no-silent-truncation](skills/discipline/no-silent-truncation/SKILL.md) | 用户输入超限时要校验并提示，不能悄悄截断/钳制/丢弃 |
| 协作纪律 discipline | [academic-register](skills/discipline/academic-register/SKILL.md) | 报告用书面语体和学科规范术语，不自造词、不用网络口语；中文无公认译名时直接用英文 |
| 工程方法 engineering | [cross-layer-consistency](skills/engineering/cross-layer-consistency/SKILL.md) | 字段/联动要在 UI→前端payload→后端→第三方接口 四层都落实，缺一层就是 bug |
| 工程方法 engineering | [read-the-encoding](skills/engineering/read-the-encoding/SKILL.md) | 结构性事实只能从编码源（DOM/schema/源码）读，不能从渲染物/转写稿读 |
| 工程方法 engineering | [probe-before-fix](skills/engineering/probe-before-fix/SKILL.md) | 有两个以上候选原因时，先做一次能区分它们的观测再改代码；修法必须能解释全部已有观测 |
| 浏览器测试 testing | [cdp-test-browser](skills/testing/cdp-test-browser/SKILL.md) | 按项目复用独立Chrome测试profile，核对实例归属，通过CDP/Playwright做页面验证、截图及授权范围内的同源查询；兼容旧版脚本的用法和正在运行的实例 |
| 文档流程 docs-process | [organizing-project-docs](skills/docs-process/organizing-project-docs/SKILL.md) | 项目文档四分法：原文快照/内部理解/外部API参考/踩坑笔记 各自独立成文 |
| 文档流程 docs-process | [claude-md-entry-point](skills/docs-process/claude-md-entry-point/SKILL.md) | CLAUDE.md 精简作 AI 会话入口，详细状态放 docs/status.md，AI 私有记忆只留跨项目经验 |
| 文档流程 docs-process | [portable-claude-project](skills/docs-process/portable-claude-project/SKILL.md) | 换机器/搬文件夹后 AI 仍完整可用：会话记录靠 SessionEnd hook 落进 repo，`/export` 自动化不了 |
| 集成对接 integration | [third-party-api-lookup](skills/integration/third-party-api-lookup/SKILL.md) | 查阅/逆向第三方开放平台 API，从 DOM 编码源抓字段层级，落库+回读验证 |

> 根目录的 `SKILL.md`（`cybertron-studio`）是一个独立的全栈脚手架 skill（React 前端 + Go 后端 +
> SQLite/MySQL/PostgreSQL），与上表可复用的专项 skill 性质不同，按需单独使用。
> 引入时连同 `references/`（后端与前端模板、接口核对、界面文字规范）和 `scripts/`（界面文字扫描与核对脚本）一起拷贝。

## 怎么用

- **单个引入**：把某个 skill 目录（例如 `skills/discipline/no-fudging/`）整个拷贝进
  `~/.claude/skills/`（全局生效）或项目内 `.claude/skills/`（仅该项目生效），Claude Code 会根据
  `SKILL.md` 里的 `description` 自动匹配触发时机。
- **Codex**：单个 skill 目录也可放入 `~/.codex/skills/`，遵循同一份 `SKILL.md`；无需复制某个项目的路径或账号。
- **整库参考**：也可以把整个仓库克隆下来，当成一份"方法论清单"直接查阅，按需摘取段落写进自己的
  项目规范里。
- 每个skill目录包含入口说明及其需要的参考资料/辅助脚本，按完整目录引入；入口不依赖原项目的会话上下文。

`cdp-test-browser` 带可执行辅助脚本，安装后在它的目录运行 `npm ci`（只装驱动）。
在目标项目中固定 `PROJECT_ID` 使用（不指定时兼容旧版用法）；Chrome程序可共用，每项目profile与调试端口独立。
资料和实例记录保存在用户目录，不能随skill或项目提交。详见该skill的profile策略。

## 项目状态存档 projects/

除 skills 外，本仓库还承担**项目状态的可搬迁存档**（见 [claude-md-entry-point](skills/docs-process/claude-md-entry-point/SKILL.md) 与
[portable-claude-project](skills/docs-process/portable-claude-project/SKILL.md) 的分层方案）：

| 项目 | 存档 | 说明 |
|---|---|---|
| ai.water（专利+demo 项目） | [projects/ai.water/status.md](projects/ai.water/status.md) | 详版状态/交付清单/工艺约定/待办/决策记录 |
| 同上 | [projects/ai.water/CLAUDE.md](projects/ai.water/CLAUDE.md) | 精简会话入口，恢复时拷到项目根 `ai.water/CLAUDE.md` |
| linglong（B2B 订购商城 + 管家婆 ERP） | [projects/linglong/status.md](projects/linglong/status.md) | 详版状态/订单状态模型/踩坑摘要/决策记录/待办 |
| 同上 | [projects/linglong/CLAUDE.md](projects/linglong/CLAUDE.md) | 精简会话入口，恢复时拷到项目根 `linglong/CLAUDE.md` |

换机器接续：clone 本仓库 → 把 `projects/<项目>/CLAUDE.md` 拷到项目根 → 新会话自动接上。

> ⚠️ 本仓库是 **public**：`projects/` 下只放状态与约定，**凭据一律不进**，只写"它在生产 systemd / 在本机某个 gitignore 文件里"。见 [portable-claude-project](skills/docs-process/portable-claude-project/SKILL.md) 的「会话归档会泄密」一节。
