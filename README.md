# Skill Manager (跨 Agent 可视化 Skill 与插件管理中心)

**Skill Manager** 是一个零外部依赖（纯 Python 3.11 + 自包含前端）的跨平台可视化 Skill 与插件管理器，支持 **Antigravity、DeepSeek Harness、WorkBuddy、Codex、Claude Code、Cursor** 等多种 AI Coding Agent。

## 核心功能

1. **「纯 Skills」与「插件（Plugins）」分离管理**
   - **纯 Skills**：自动扫描独立安装的本地 Skill（Antigravity 内置/全局、`~/.workbuddy/skills`、`~/.codex/skills`、`~/.claude/skills`、`~/.dsh/skills`、`~/.cursor/skills`、`~/.agents/skills`、工作区与自定义目录）。
   - **插件（Plugins）**：自动将同一插件包内的多个 Skill 合并为可展开/收起的插件卡片（例如 Antigravity 下载的 `Canva`、`invideo`、WorkBuddy 插件、Claude 插件等），支持整包一键全选或展开单独勾选子 Skill，并自动兼容 `inactive-skills` 与插件启用状态。
2. **自动选择 / 每轮手动选择模式**
   - **智能体自动选择（`auto`）**：由智能体按常规机制自行决定激活哪些 Skill。
   - **每轮手动选择（`manual`）**：在面板中勾选本轮允许使用的 Skill 或整套插件；配置持久化到共享的 `~/.skill-manager/state.json`，多个 Agent 间实时同步。
3. **跨端双模可视化界面**
   - **Antigravity MCP App 模式**：直接在 Antigravity 侧边栏（`aux_pane`）或全局视图中内嵌打开，勾选即自动通过 `updateModelContext` 附加到下一轮对话。
   - **独立 Web UI 模式（DeepSeek Harness / WorkBuddy / Codex / Claude Code）**：运行 `python web_ui.py` 启动本地浏览器界面（默认 `http://127.0.0.1:8765`），支持一键「复制本轮指令」。
4. **执行时间线（Execution Timeline）**
   - Antigravity 下通过 `hooks.json` 自动记录每次 `SKILL.md` 读取；其他 Agent 可通过 MCP 工具 `record_skill_execution` 上报执行记录。

---

## 快速开始

### 1. 环境要求
- Python 3.10+（零第三方依赖，无需 Node.js / npm）。

### 2. 在 Antigravity 中安装
```bash
python install.py --target antigravity
```
安装完成后在 Antigravity 中刷新 MCP 服务 `skill-manager_skill_manager`，即可从右上角 `+` 菜单打开 **Skill Manager**。

### 3. 在其他 Agent 中使用（DeepSeek Harness / WorkBuddy / Codex / Claude Code）

1. **启动独立 Web UI（可视化管理面板）**：
   ```bash
   python web_ui.py
   ```
   打开 `http://127.0.0.1:8765` 即可切换模式、查看纯 Skills / 插件并勾选本轮所需 Skill。

2. **将 `skill_manager` 作为 MCP Server 接入对应 Agent**：
   - 自动写入配置（支持 `codex` / `claude` / `workbuddy` / `deepseek-harness` / `all`）：
     ```bash
     python install.py --target all
     ```
   - 或参考 [adapters/](adapters/) 中的模板手动配置：
     - [adapters/codex.toml](adapters/codex.toml)
     - [adapters/deepseek-harness-mcp.json](adapters/deepseek-harness-mcp.json)
     - [adapters/workbuddy-mcp.json](adapters/workbuddy-mcp.json)
     - [adapters/claude-mcp.json](adapters/claude-mcp.json)
   - 将 [adapters/UNIVERSAL_RULE.md](adapters/UNIVERSAL_RULE.md) 中的规则添加到对应 Agent 的系统提示词或 `AGENTS.md` / `CLAUDE.md` 中，即可让该 Agent 在每次任务前查询 `get_active_skill_policy` 并记录 `record_skill_execution`。

---

## 目录结构

```text
skill-manager/
├── plugin.json                # Antigravity 插件清单
├── mcp_config.json            # Antigravity MCP 服务配置
├── hooks.json                 # Antigravity PostToolUse 执行追踪钩子
├── rules/AGENTS.md            # Antigravity 配套规则
├── .claude-plugin/plugin.json # Claude / DeepSeek Harness 插件清单
├── server.py                  # 跨 Agent Skill/Plugin 扫描器 + stdio MCP Server
├── web_ui.py                  # 独立本地 HTTP Web UI (127.0.0.1:8765)
├── hook_logger.py             # Hook 执行日志记录器
├── install.py                 # 跨端安装配置脚本
├── ui/
│   ├── app.html               # 双模前端（MCP App + HTTP Web UI）
│   └── ext-apps.mjs           # 自包含 MCP Apps SDK
└── adapters/                  # Codex / WorkBuddy / DeepSeek Harness / Claude 配置模板
```

## License
MIT
