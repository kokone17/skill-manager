import argparse
import json
import shutil
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent


def install_antigravity(home: Path, dry_run: bool) -> None:
    dest = home / ".gemini" / "config" / "plugins" / "skill-manager"
    files = [
        "plugin.json",
        "mcp_config.json",
        "hooks.json",
        "server.py",
        "web_ui.py",
        "hook_logger.py",
        "install.py",
        "README.md",
        "rules/AGENTS.md",
        "ui/app.html",
        "ui/ext-apps.mjs",
    ]
    print(f"[antigravity] -> {dest}")
    if dry_run:
        return
    for rel in files:
        src = REPO_ROOT / rel
        dst = dest / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def merge_mcp_json(cfg_path: Path, server_py: str, dry_run: bool, label: str) -> None:
    print(f"[{label}] -> {cfg_path}")
    if dry_run:
        return
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    data: dict = {}
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    if not isinstance(data, dict):
        data = {}
    servers = data.setdefault("mcpServers", {})
    servers["skill_manager"] = {
        "command": "python",
        "args": [server_py],
    }
    cfg_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def install_codex(home: Path, server_py: str, dry_run: bool) -> None:
    cfg_path = home / ".codex" / "config.toml"
    print(f"[codex] -> {cfg_path}")
    if dry_run:
        return
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    existing = cfg_path.read_text(encoding="utf-8") if cfg_path.is_file() else ""
    if "[mcp_servers.skill_manager]" in existing:
        print("  skill_manager already present in config.toml; skipping append.")
        return
    block = (
        "\n[mcp_servers.skill_manager]\n"
        'command = "python"\n'
        f'args = [{json.dumps(server_py)}]\n'
    )
    cfg_path.write_text(existing + block, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Install Skill Manager for Antigravity and other agents")
    parser.add_argument(
        "--target",
        choices=["antigravity", "codex", "claude", "workbuddy", "deepseek-harness", "all"],
        default="antigravity",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    home = Path.home()
    server_py = str((REPO_ROOT / "server.py").resolve())

    targets = (
        ["antigravity", "codex", "claude", "workbuddy", "deepseek-harness"]
        if args.target == "all"
        else [args.target]
    )

    for t in targets:
        if t == "antigravity":
            install_antigravity(home, args.dry_run)
        elif t == "codex":
            install_codex(home, server_py, args.dry_run)
        elif t == "claude":
            merge_mcp_json(home / ".claude.json", server_py, args.dry_run, "claude")
        elif t == "workbuddy":
            merge_mcp_json(home / ".workbuddy" / "mcp.json", server_py, args.dry_run, "workbuddy")
        elif t == "deepseek-harness":
            merge_mcp_json(home / ".dsh" / "mcp.json", server_py, args.dry_run, "deepseek-harness")


if __name__ == "__main__":
    main()
