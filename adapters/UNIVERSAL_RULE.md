# Universal Skill Manager Rule (for Codex, WorkBuddy, DeepSeek Harness, Claude Code)

Add this snippet to your agent's instruction file (`AGENTS.md`, `CLAUDE.md`, or system prompt):

```markdown
## Skill Manager Policy
Before activating or reading any `SKILL.md`, call the `skill_manager` MCP tool `get_active_skill_policy` (or follow `[Skill Manager]` context if provided by the user):
- If `mode == "manual"`:
  - Only read and apply skills listed in `selectedSkills`. Do not activate other skills.
  - If `selectedSkills` is empty and `emptyManualBehavior == "ask"`, ask the user which skills to enable before proceeding.
  - If `selectedSkills` is empty and `emptyManualBehavior == "none"`, proceed without loading any skills.
- If `mode == "auto"`: choose skills normally based on task relevance.
- Whenever you activate a skill, call `record_skill_execution` with `{skill, source, agent}` so the shared timeline updates.
```
