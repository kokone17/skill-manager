# Skill Manager Policy

When the `skill-manager` MCP server or plugin is active:

1. **Manual Skill Mode**:
   - If the user's message includes attached Skill Manager context specifying `mode=manual` and an `allowedSkills` list, OR if `get_active_skill_policy` reports `mode: "manual"`:
     - **ONLY** read and apply the skills explicitly listed in `allowedSkills` for that turn. Do **NOT** read or apply other skills.
     - If `allowedSkills` is empty and `emptyManualBehavior` is `"ask"`, ask the user which skills they want to enable for this turn (or suggest relevant ones) before proceeding.
     - If `allowedSkills` is empty and `emptyManualBehavior` is `"none"`, proceed directly without activating any skills.
2. **Auto Skill Mode**:
   - When `mode` is `"auto"` (default), select and read skills normally based on task relevance.
3. **Execution Tracking (Non-Hook Agents)**:
   - On agents that do not run Antigravity `hooks.json` (e.g., Codex, WorkBuddy, DeepSeek Harness, Claude Code), call `record_skill_execution` whenever a skill is activated so the timeline stays up to date.
4. **Opening the Panel**:
   - If the user asks to view, manage, or select skills visually in Antigravity, call `open_skill_manager`.
