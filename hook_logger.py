import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def get_data_dir() -> Path:
    env_dir = os.environ.get("SKILL_MANAGER_DATA_DIR", "").strip()
    p = Path(env_dir) if env_dir else (Path.home() / ".skill-manager")
    p.mkdir(parents=True, exist_ok=True)
    return p


def parse_skill_name(skill_path: Path) -> str:
    try:
        text = skill_path.read_text(encoding="utf-8", errors="ignore")
        if text.startswith("---"):
            end = text.find("---", 3)
            if end != -1:
                frontmatter = text[3:end]
                m = re.search(r"^name:\s*['\"]?([^'\"\r\n]+)['\"]?", frontmatter, re.MULTILINE)
                if m:
                    return m.group(1).strip()
    except Exception:
        pass
    return skill_path.parent.name


def infer_source(skill_path: Path) -> tuple[str, str]:
    norm = str(skill_path).replace("\\", "/").lower()
    if "/builtin/skills/" in norm or "/builtin/contrib/skills/" in norm:
        return "antigravity:builtin", "antigravity"
    m = re.search(r"/plugins/([^/]+)/skills/", norm)
    if m:
        if "/.workbuddy/" in norm:
            return f"workbuddy:plugin:{m.group(1)}", "workbuddy"
        if "/.claude/" in norm:
            return f"claude:plugin:{m.group(1)}", "claude"
        return f"antigravity:plugin:{m.group(1)}", "antigravity"
    if "/.gemini/config/skills/" in norm or "/.gemini/skills/" in norm:
        return "antigravity:global", "antigravity"
    if "/.workbuddy/skills/" in norm:
        return "workbuddy:local", "workbuddy"
    if "/.codex/skills/" in norm:
        return "codex:local", "codex"
    if "/.claude/skills/" in norm:
        return "claude:local", "claude"
    if "/.cursor/skills/" in norm:
        return "cursor:local", "cursor"
    if "/.dsh/skills/" in norm:
        return "deepseek-harness:local", "deepseek-harness"
    return "workspace", "workspace"


def append_execution(
    data_dir: Path,
    skill: str,
    source: str = "",
    agent: str = "antigravity",
    path: str = "",
    conversation_id: str = "",
    step_idx: Any = None,
    tool: str = "read_file",
) -> dict[str, Any]:
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "skill": skill,
        "source": source,
        "agent": agent,
        "path": path,
        "conversationId": conversation_id,
        "stepIdx": step_idx,
        "tool": tool,
    }
    log_file = data_dir / "executions.jsonl"
    with log_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def main() -> None:
    try:
        if hasattr(sys.stdin, "reconfigure"):
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        raw = sys.stdin.read()
        if not raw.strip():
            print("{}")
            return
        payload = json.loads(raw)
        tool_call = payload.get("toolCall") or {}
        args = tool_call.get("args") or {}
        target = (
            args.get("Path")
            or args.get("AbsolutePath")
            or args.get("path")
            or args.get("file_path")
            or ""
        )
        if not isinstance(target, str) or not target.strip():
            print("{}")
            return

        target_path = Path(target)
        if target_path.name.lower() != "skill.md":
            print("{}")
            return

        skill_name = parse_skill_name(target_path)
        source, agent = infer_source(target_path)
        append_execution(
            get_data_dir(),
            skill=skill_name,
            source=source,
            agent=agent,
            path=str(target_path),
            conversation_id=payload.get("conversationId", ""),
            step_idx=payload.get("stepIdx"),
            tool=tool_call.get("name", "read_file"),
        )
    except Exception:
        pass
    print("{}")


if __name__ == "__main__":
    main()
