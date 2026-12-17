import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PLUGIN_ROOT = Path(__file__).resolve().parent
APP_URI = "ui://skill-manager/app.html"


def get_data_dir(cli_data_dir: str | None = None) -> Path:
    raw = (cli_data_dir or os.environ.get("SKILL_MANAGER_DATA_DIR", "")).strip()
    p = Path(raw) if raw else (Path.home() / ".skill-manager")
    p.mkdir(parents=True, exist_ok=True)
    return p


def load_config(data_dir: Path) -> dict[str, Any]:
    cfg_path = data_dir / "state.json"
    default_cfg = {
        "mode": "auto",
        "selectedSkills": [],
        "emptyManualBehavior": "none",
        "customPaths": [],
    }
    if not cfg_path.exists():
        return default_cfg
    try:
        loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
        return {**default_cfg, **loaded}
    except Exception:
        return default_cfg


def save_config(data_dir: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    cfg_path = data_dir / "state.json"
    clean = {
        "mode": cfg.get("mode", "auto") if cfg.get("mode") in ("auto", "manual") else "auto",
        "selectedSkills": list(dict.fromkeys(str(s) for s in (cfg.get("selectedSkills") or []) if str(s).strip())),
        "emptyManualBehavior": (
            cfg.get("emptyManualBehavior", "none")
            if cfg.get("emptyManualBehavior") in ("none", "ask")
            else "none"
        ),
        "customPaths": list(dict.fromkeys(str(p).strip() for p in (cfg.get("customPaths") or []) if str(p).strip())),
    }
    cfg_path.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    return clean


def load_executions(data_dir: Path, limit: int = 100) -> list[dict[str, Any]]:
    log_path = data_dir / "executions.jsonl"
    if not log_path.exists():
        return []
    entries: list[dict[str, Any]] = []
    try:
        for line in log_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except Exception:
                continue
    except Exception:
        return []
    return entries[-limit:][::-1]


def record_execution(
    data_dir: Path,
    skill: str,
    source: str = "",
    agent: str = "unknown",
    path: str = "",
    conversation_id: str = "",
    step_idx: Any = None,
    tool: str = "manual_record",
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


def parse_frontmatter(skill_md: Path) -> dict[str, str]:
    try:
        text = skill_md.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return {"name": skill_md.parent.name, "description": ""}
    result = {"name": skill_md.parent.name, "description": ""}
    if not text.startswith("---"):
        return result
    end = text.find("---", 3)
    if end == -1:
        return result
    fm = text[3:end]
    lines = fm.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if val in (">-", ">", "|", "|-"):
            block: list[str] = []
            i += 1
            while i < len(lines) and (lines[i].startswith("  ") or lines[i].startswith("\t") or lines[i].strip() == ""):
                block.append(lines[i].strip())
                i += 1
            val = " ".join(x for x in block if x)
        else:
            val = val.strip("'\"")
            i += 1
        if key in ("name", "description"):
            result[key] = val
    return result


def read_json_safe(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_antigravity_disabled_plugins() -> set[str]:
    disabled: set[str] = set()
    home = Path.home()
    for cfg_file in (home / ".gemini" / "config" / "config.json", home / ".gemini" / "config.json"):
        data = read_json_safe(cfg_file)
        plugins = data.get("plugins") or {}
        if isinstance(plugins, dict):
            for pname, pval in plugins.items():
                if isinstance(pval, dict) and pval.get("enabled") is False:
                    disabled.add(pname)
    return disabled


def get_workbuddy_enabled_plugins() -> dict[str, bool]:
    settings = read_json_safe(Path.home() / ".workbuddy" / "settings.json")
    raw = settings.get("enabledPlugins") or {}
    if not isinstance(raw, dict):
        return {}
    return {str(k): bool(v) for k, v in raw.items()}


def add_pure_skill(
    seen: dict[str, dict[str, Any]],
    skill_md: Path,
    agent: str,
    source: str,
    status: str,
) -> None:
    try:
        resolved = str(skill_md.resolve())
    except Exception:
        resolved = str(skill_md)
    if any(v["path"] == resolved for v in seen.values()):
        return
    meta = parse_frontmatter(skill_md)
    name = meta["name"] or skill_md.parent.name
    key = name if name not in seen else f"{name}::{source}::{len(seen)}"
    if name in seen and seen[name]["status"] == "active" and status != "active":
        return
    seen[key] = {
        "name": name,
        "description": meta["description"],
        "agent": agent,
        "source": source,
        "status": status,
        "path": resolved,
    }


def scan_pure_skill_dir(
    seen: dict[str, dict[str, Any]],
    base_dir: Path,
    agent: str,
    source: str,
    status: str,
    recursive: bool = False,
) -> None:
    if not base_dir.is_dir():
        return
    if recursive:
        for skill_md in sorted(base_dir.rglob("SKILL.md")):
            if skill_md.is_file():
                add_pure_skill(seen, skill_md, agent, source, status)
        return
    for item in sorted(base_dir.iterdir()):
        if item.is_dir():
            skill_md = item / "SKILL.md"
            if skill_md.is_file():
                add_pure_skill(seen, skill_md, agent, source, status)


def discover_pure_skills(
    workspace_path: str | None = None,
    custom_paths: list[str] | None = None,
) -> list[dict[str, Any]]:
    home = Path.home()
    seen: dict[str, dict[str, Any]] = {}

    # Antigravity standalone skills
    scan_pure_skill_dir(seen, home / ".gemini" / "antigravity" / "builtin" / "skills", "antigravity", "antigravity:builtin", "active")
    scan_pure_skill_dir(seen, home / ".gemini" / "antigravity" / "builtin" / "contrib" / "skills", "antigravity", "antigravity:builtin", "active")
    scan_pure_skill_dir(seen, home / ".gemini" / "config" / "skills", "antigravity", "antigravity:global", "active")
    scan_pure_skill_dir(seen, home / ".gemini" / "skills", "antigravity", "antigravity:global", "active")

    # WorkBuddy standalone skills
    scan_pure_skill_dir(seen, home / ".workbuddy" / "skills", "workbuddy", "workbuddy:local", "active")

    # Other agents standalone skills
    scan_pure_skill_dir(seen, home / ".agents" / "skills", "shared", "agents:local", "downloaded", recursive=True)
    scan_pure_skill_dir(seen, home / ".agent" / "skills", "shared", "agents:local", "downloaded", recursive=True)
    scan_pure_skill_dir(seen, home / ".codex" / "skills", "codex", "codex:local", "downloaded", recursive=True)
    scan_pure_skill_dir(seen, home / ".claude" / "skills", "claude", "claude:local", "downloaded", recursive=True)
    scan_pure_skill_dir(seen, home / ".cursor" / "skills", "cursor", "cursor:local", "downloaded", recursive=True)
    scan_pure_skill_dir(seen, home / ".dsh" / "skills", "deepseek-harness", "deepseek-harness:local", "downloaded", recursive=True)

    # Workspace standalone skills
    if workspace_path:
        wp = Path(workspace_path)
        for folder in (".agents", ".agent", "_agents", ".claude", ".codex", ".cursor"):
            scan_pure_skill_dir(seen, wp / folder / "skills", "workspace", "workspace", "active")

    # User custom paths
    for cp in custom_paths or []:
        p = Path(cp)
        if p.is_dir():
            scan_pure_skill_dir(seen, p, "custom", f"custom:{p.name}", "downloaded", recursive=True)

    status_order = {"active": 0, "inactive": 1, "downloaded": 2}
    return sorted(
        seen.values(),
        key=lambda x: (status_order.get(x["status"], 9), x["agent"], x["name"].lower()),
    )


def collect_plugin_skills(
    plugin_dir: Path,
    default_status: str,
    recursive_skills: bool = False,
) -> list[dict[str, Any]]:
    skills_by_name: dict[str, dict[str, Any]] = {}

    def _add(skill_md: Path, status: str) -> None:
        meta = parse_frontmatter(skill_md)
        sname = meta["name"] or skill_md.parent.name
        try:
            resolved = str(skill_md.resolve())
        except Exception:
            resolved = str(skill_md)
        if sname in skills_by_name:
            return
        skills_by_name[sname] = {
            "name": sname,
            "description": meta["description"],
            "status": status,
            "path": resolved,
        }

    skills_dir = plugin_dir / "skills"
    if skills_dir.is_dir():
        if recursive_skills:
            for sm in sorted(skills_dir.rglob("SKILL.md")):
                if sm.is_file():
                    _add(sm, default_status)
        else:
            for item in sorted(skills_dir.iterdir()):
                if item.is_dir() and (item / "SKILL.md").is_file():
                    _add(item / "SKILL.md", default_status)

    inactive_dir = plugin_dir / "inactive-skills"
    if inactive_dir.is_dir():
        for item in sorted(inactive_dir.iterdir()):
            if item.is_dir() and (item / "SKILL.md").is_file():
                _add(item / "SKILL.md", "inactive")

    # Fallback: plugin root directly has SKILL.md (some WorkBuddy/Claude single-skill plugins)
    if not skills_by_name and (plugin_dir / "SKILL.md").is_file():
        _add(plugin_dir / "SKILL.md", default_status)

    return sorted(skills_by_name.values(), key=lambda x: x["name"].lower())


def read_plugin_manifest(plugin_dir: Path) -> dict[str, Any]:
    for candidate in (
        plugin_dir / "plugin.json",
        plugin_dir / ".claude-plugin" / "plugin.json",
        plugin_dir / ".antigravity-plugin" / "plugin.json",
        plugin_dir / ".gemini-plugin" / "plugin.json",
    ):
        data = read_json_safe(candidate)
        if data:
            return data
    return {}


def build_plugin_record(
    plugin_id: str,
    plugin_dir: Path,
    agent: str,
    source: str,
    status: str,
    skills: list[dict[str, Any]],
    fallback_name: str,
    version_override: str = "",
) -> dict[str, Any]:
    manifest = read_plugin_manifest(plugin_dir)
    name = str(manifest.get("name") or fallback_name)
    display_name = str(manifest.get("displayName") or name)
    version = str(version_override or manifest.get("version") or "")
    description = str(manifest.get("description") or "")
    active_count = sum(1 for s in skills if s.get("status") == "active")
    try:
        resolved = str(plugin_dir.resolve())
    except Exception:
        resolved = str(plugin_dir)
    return {
        "id": plugin_id,
        "name": name,
        "displayName": display_name,
        "version": version,
        "description": description,
        "agent": agent,
        "source": source,
        "status": status,
        "path": resolved,
        "skills": skills,
        "activeSkillCount": active_count,
        "totalSkillCount": len(skills),
    }


def discover_plugins() -> list[dict[str, Any]]:
    home = Path.home()
    plugins: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    installed_agy_names: set[str] = set()

    # 1. Antigravity installed plugins
    agy_disabled = get_antigravity_disabled_plugins()
    for base, source in [
        (home / ".gemini" / "config" / "plugins", "antigravity:plugin"),
        (home / ".gemini" / "plugins", "antigravity:plugin"),
        (home / ".gemini" / "antigravity" / "builtin" / "plugins", "antigravity:builtin-plugin"),
    ]:
        if not base.is_dir():
            continue
        for pdir in sorted(base.iterdir()):
            if not pdir.is_dir():
                continue
            p_status = "inactive" if pdir.name in agy_disabled else "active"
            skills = collect_plugin_skills(pdir, p_status, recursive_skills=False)
            if not skills and not (pdir / "plugin.json").is_file():
                continue
            pid = f"antigravity:{pdir.name}"
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            installed_agy_names.add(pdir.name)
            plugins.append(
                build_plugin_record(
                    plugin_id=pid,
                    plugin_dir=pdir,
                    agent="antigravity",
                    source=source,
                    status=p_status,
                    skills=skills,
                    fallback_name=pdir.name,
                )
            )

    # 2. Antigravity marketplace cache (deduplicated, latest version only for uninstalled plugins)
    agy_cache = home / ".gemini" / "antigravity" / "cache" / "marketplaces"
    if agy_cache.is_dir():
        for mp_dir in sorted(agy_cache.iterdir()):
            plugins_dir = mp_dir / "plugins"
            if not plugins_dir.is_dir():
                continue
            for pdir in sorted(plugins_dir.iterdir()):
                if not pdir.is_dir() or pdir.name in installed_agy_names:
                    continue
                versions = sorted([v for v in pdir.iterdir() if v.is_dir()], key=lambda x: x.name, reverse=True)
                if not versions:
                    continue
                latest = versions[0]
                skills = collect_plugin_skills(latest, "downloaded", recursive_skills=False)
                if not skills:
                    continue
                pid = f"antigravity-cache:{mp_dir.name}:{pdir.name}"
                if pid in seen_ids:
                    continue
                seen_ids.add(pid)
                plugins.append(
                    build_plugin_record(
                        plugin_id=pid,
                        plugin_dir=latest,
                        agent="antigravity",
                        source="antigravity:cache",
                        status="downloaded",
                        skills=skills,
                        fallback_name=pdir.name,
                        version_override=latest.name,
                    )
                )

    # 3. WorkBuddy plugins cache (~/.workbuddy/plugins/cache/<mp>/<plugin>/<version>/)
    wb_enabled = get_workbuddy_enabled_plugins()
    wb_cache = home / ".workbuddy" / "plugins" / "cache"
    if wb_cache.is_dir():
        for mp_dir in sorted(wb_cache.iterdir()):
            if not mp_dir.is_dir():
                continue
            for pdir in sorted(mp_dir.iterdir()):
                if not pdir.is_dir():
                    continue
                versions = sorted([v for v in pdir.iterdir() if v.is_dir()], key=lambda x: x.name, reverse=True)
                if not versions:
                    continue
                latest = versions[0]
                wb_key = f"{pdir.name}@{mp_dir.name}"
                if wb_key in wb_enabled:
                    p_status = "active" if wb_enabled[wb_key] else "inactive"
                else:
                    p_status = "downloaded"
                skills = collect_plugin_skills(latest, p_status, recursive_skills=True)
                if not skills:
                    continue
                pid = f"workbuddy:{mp_dir.name}:{pdir.name}"
                if pid in seen_ids:
                    continue
                seen_ids.add(pid)
                plugins.append(
                    build_plugin_record(
                        plugin_id=pid,
                        plugin_dir=latest,
                        agent="workbuddy",
                        source=f"workbuddy:{mp_dir.name}",
                        status=p_status,
                        skills=skills,
                        fallback_name=pdir.name,
                        version_override=latest.name,
                    )
                )

    # 4. Claude Code plugins (~/.claude/plugins/*)
    claude_plugins = home / ".claude" / "plugins"
    if claude_plugins.is_dir():
        for pdir in sorted(claude_plugins.iterdir()):
            if not pdir.is_dir():
                continue
            skills = collect_plugin_skills(pdir, "downloaded", recursive_skills=True)
            if not skills:
                continue
            pid = f"claude:{pdir.name}"
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            plugins.append(
                build_plugin_record(
                    plugin_id=pid,
                    plugin_dir=pdir,
                    agent="claude",
                    source="claude:plugin",
                    status="downloaded",
                    skills=skills,
                    fallback_name=pdir.name,
                )
            )

    status_order = {"active": 0, "inactive": 1, "downloaded": 2}
    return sorted(
        plugins,
        key=lambda x: (status_order.get(x["status"], 9), x["agent"], x["displayName"].lower()),
    )


def build_state(data_dir: Path, workspace_path: str | None = None) -> dict[str, Any]:
    cfg = load_config(data_dir)
    selected_set = set(cfg["selectedSkills"])
    executions = load_executions(data_dir)
    recent_skills = {e.get("skill") for e in executions[:20] if e.get("skill")}

    pure_skills = discover_pure_skills(workspace_path, cfg.get("customPaths") or [])
    for s in pure_skills:
        s["recentlyUsed"] = s["name"] in recent_skills
        s["selected"] = s["name"] in selected_set

    plugins = discover_plugins()
    total_plugin_skills = 0
    for p in plugins:
        for s in p["skills"]:
            s["recentlyUsed"] = s["name"] in recent_skills
            s["selected"] = s["name"] in selected_set
            total_plugin_skills += 1

    return {
        "config": cfg,
        "skills": pure_skills,
        "plugins": plugins,
        "executions": executions,
        "totalSkills": len(pure_skills),
        "totalPlugins": len(plugins),
        "totalPluginSkills": total_plugin_skills,
    }


def render_app_html() -> str:
    html_path = PLUGIN_ROOT / "ui" / "app.html"
    sdk_path = PLUGIN_ROOT / "ui" / "ext-apps.mjs"
    html = html_path.read_text(encoding="utf-8")
    sdk = sdk_path.read_text(encoding="utf-8") if sdk_path.is_file() else ""
    if sdk:
        sdk = re.sub(r"//# sourceMappingURL=.*", "", sdk)
        m = re.search(r"export\s*\{([^}]+)\}\s*;?\s*$", sdk)
        if m:
            pairs = []
            for item in m.group(1).split(","):
                item = item.strip()
                if " as " in item:
                    orig, alias = item.split(" as ", 1)
                    pairs.append(f"{alias.strip()}: {orig.strip()}")
                elif item:
                    pairs.append(f"{item}: {item}")
            sdk = sdk[: m.start()] + f"window.__ExtApps = {{{', '.join(pairs)}}};"
    return html.replace("<!-- EXT_APPS_SDK_INLINE -->", f"<script type=\"module\">\n{sdk}\n</script>")


def get_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": "open_skill_manager",
            "title": "Skill Manager",
            "description": (
                "Open the visual Skill & Plugin Manager panel to inspect Pure Skills and Plugins "
                "across Antigravity, WorkBuddy, Codex, Claude Code, and DeepSeek Harness, view execution history, "
                "and switch between auto-select and manual per-turn skill selection."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "workspacePath": {
                        "type": "string",
                        "description": "Optional workspace root path to also scan project skills.",
                    }
                },
            },
            "_meta": {
                "ui": {"resourceUri": APP_URI},
                "com.google.antigravity/ui": {
                    "entrypoints": [
                        {"type": "aux_pane", "title": "Skill Manager", "hideFloatingComposer": False},
                        {"type": "global", "title": "Skill Manager"},
                    ]
                },
            },
        },
        {
            "name": "get_active_skill_policy",
            "title": "Get Active Skill Policy",
            "description": (
                "Check the current Skill Manager mode (auto or manual) and the list "
                "of user-selected skills for the current turn."
            ),
            "inputSchema": {"type": "object", "properties": {}},
        },
        {
            "name": "record_skill_execution",
            "title": "Record Skill Execution",
            "description": (
                "Record a skill activation in the shared execution timeline. Useful for agents without "
                "hooks.json (such as Codex, WorkBuddy, DeepSeek Harness, or Claude Code)."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "skill": {"type": "string", "description": "Name of the skill activated."},
                    "source": {"type": "string", "description": "Origin source (e.g. codex:local, plugin:canva)."},
                    "agent": {"type": "string", "description": "Agent name (e.g. codex, workbuddy, deepseek-harness)."},
                    "conversationId": {"type": "string", "description": "Optional conversation/session identifier."},
                },
                "required": ["skill"],
            },
        },
        {
            "name": "app_get_state",
            "title": "App Get State",
            "description": "Internal app-only tool to fetch pure skills, plugins, config, and execution log.",
            "inputSchema": {
                "type": "object",
                "properties": {"workspacePath": {"type": "string"}},
            },
            "_meta": {"ui": {"visibility": ["app"]}},
        },
        {
            "name": "app_set_config",
            "title": "App Set Config",
            "description": "Internal app-only tool to persist mode, selected skills, and custom scan paths.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "mode": {"type": "string", "enum": ["auto", "manual"]},
                    "selectedSkills": {"type": "array", "items": {"type": "string"}},
                    "emptyManualBehavior": {"type": "string", "enum": ["none", "ask"]},
                    "customPaths": {"type": "array", "items": {"type": "string"}},
                },
            },
            "_meta": {"ui": {"visibility": ["app"]}},
        },
        {
            "name": "app_clear_log",
            "title": "App Clear Log",
            "description": "Internal app-only tool to clear the skill execution timeline.",
            "inputSchema": {"type": "object", "properties": {}},
            "_meta": {"ui": {"visibility": ["app"]}},
        },
    ]


def handle_tool_call(data_dir: Path, name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "open_skill_manager":
        state = build_state(data_dir, args.get("workspacePath"))
        cfg = state["config"]
        summary = (
            f"Skill Manager opened. Mode: {cfg['mode']}. "
            f"Pure Skills: {state['totalSkills']}, Plugins: {state['totalPlugins']} "
            f"({state['totalPluginSkills']} plugin skills). "
            f"Selected ({len(cfg['selectedSkills'])}): {', '.join(cfg['selectedSkills']) or 'none'}."
        )
        return {
            "content": [{"type": "text", "text": summary}],
            "structuredContent": state,
        }

    if name == "get_active_skill_policy":
        cfg = load_config(data_dir)
        return {
            "content": [{"type": "text", "text": json.dumps(cfg, ensure_ascii=False)}],
            "structuredContent": cfg,
        }

    if name == "record_skill_execution":
        skill = str(args.get("skill") or "").strip()
        if not skill:
            return {"isError": True, "content": [{"type": "text", "text": "skill is required"}]}
        entry = record_execution(
            data_dir,
            skill=skill,
            source=str(args.get("source") or ""),
            agent=str(args.get("agent") or "external"),
            conversation_id=str(args.get("conversationId") or ""),
        )
        return {
            "content": [{"type": "text", "text": f"Recorded execution for {skill}"}],
            "structuredContent": entry,
        }

    if name == "app_get_state":
        state = build_state(data_dir, args.get("workspacePath"))
        return {
            "content": [{"type": "text", "text": "ok"}],
            "structuredContent": state,
        }

    if name == "app_set_config":
        current = load_config(data_dir)
        for key in ("mode", "selectedSkills", "emptyManualBehavior", "customPaths"):
            if key in args:
                current[key] = args[key]
        saved = save_config(data_dir, current)
        state = build_state(data_dir)
        return {
            "content": [{"type": "text", "text": json.dumps(saved, ensure_ascii=False)}],
            "structuredContent": state,
        }

    if name == "app_clear_log":
        log_path = data_dir / "executions.jsonl"
        if log_path.exists():
            log_path.unlink()
        state = build_state(data_dir)
        return {
            "content": [{"type": "text", "text": "cleared"}],
            "structuredContent": state,
        }

    return {
        "isError": True,
        "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
    }


def write_response(msg_id: Any, result: Any = None, error: dict[str, Any] | None = None) -> None:
    resp: dict[str, Any] = {"jsonrpc": "2.0", "id": msg_id}
    if error is not None:
        resp["error"] = error
    else:
        resp["result"] = result
    payload = (json.dumps(resp, ensure_ascii=True) + "\n").encode("utf-8")
    sys.stdout.buffer.write(payload)
    sys.stdout.buffer.flush()


def main() -> None:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--data_dir", default="")
    ns, _ = parser.parse_known_args()
    data_dir = get_data_dir(ns.data_dir)

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue

        msg_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if msg_id is None:
            continue

        try:
            if method == "initialize":
                proto = params.get("protocolVersion") or "2025-03-26"
                write_response(
                    msg_id,
                    {
                        "protocolVersion": proto,
                        "capabilities": {"tools": {}, "resources": {}},
                        "serverInfo": {"name": "skill-manager", "version": "2.0.0"},
                    },
                )
            elif method == "ping":
                write_response(msg_id, {})
            elif method == "tools/list":
                write_response(msg_id, {"tools": get_tools()})
            elif method == "tools/call":
                res = handle_tool_call(
                    data_dir,
                    params.get("name", ""),
                    params.get("arguments") or {},
                )
                write_response(msg_id, res)
            elif method == "resources/list":
                write_response(
                    msg_id,
                    {
                        "resources": [
                            {
                                "uri": APP_URI,
                                "name": "Skill Manager UI",
                                "mimeType": "text/html;profile=mcp-app",
                                "_meta": {"ui": {"prefersBorder": False}},
                            }
                        ]
                    },
                )
            elif method == "resources/read":
                uri = params.get("uri", "")
                if uri == APP_URI:
                    write_response(
                        msg_id,
                        {
                            "contents": [
                                {
                                    "uri": APP_URI,
                                    "mimeType": "text/html;profile=mcp-app",
                                    "text": render_app_html(),
                                    "_meta": {"ui": {"prefersBorder": False}},
                                }
                            ]
                        },
                    )
                else:
                    write_response(msg_id, error={"code": -32602, "message": f"Unknown resource: {uri}"})
            else:
                write_response(msg_id, error={"code": -32601, "message": f"Method not found: {method}"})
        except Exception as exc:
            write_response(msg_id, error={"code": -32603, "message": str(exc)})


if __name__ == "__main__":
    main()
