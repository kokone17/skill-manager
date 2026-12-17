import argparse
import json
import webbrowser
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import server


class SkillManagerHandler(BaseHTTPRequestHandler):
    def __init__(self, *args: Any, data_dir: Path, **kwargs: Any) -> None:
        self.data_dir = data_dir
        super().__init__(*args, **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, status: int, payload: Any) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, status: int, html: str) -> None:
        raw = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self._send_html(200, server.render_app_html())
            return
        if parsed.path == "/api/state":
            qs = parse_qs(parsed.query)
            wp = qs.get("workspacePath", [None])[0]
            self._send_json(200, server.build_state(self.data_dir, wp))
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            return

        if parsed.path == "/api/config":
            res = server.handle_tool_call(self.data_dir, "app_set_config", body)
            self._send_json(200, res.get("structuredContent", {}))
            return
        if parsed.path == "/api/clear-log":
            res = server.handle_tool_call(self.data_dir, "app_clear_log", {})
            self._send_json(200, res.get("structuredContent", {}))
            return
        self._send_json(404, {"error": "Not found"})


def main() -> None:
    parser = argparse.ArgumentParser(description="Standalone Web UI for Skill Manager")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data_dir", default="")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    data_dir = server.get_data_dir(args.data_dir)
    handler_cls = partial(SkillManagerHandler, data_dir=data_dir)
    httpd = ThreadingHTTPServer((args.host, args.port), handler_cls)
    actual_port = httpd.server_address[1]
    url = f"http://{args.host}:{actual_port}"
    print(f"Skill Manager Web UI running at {url} (data_dir={data_dir})", flush=True)

    if not args.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
