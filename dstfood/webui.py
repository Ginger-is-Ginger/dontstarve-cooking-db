# -*- coding: utf-8 -*-
"""本地 Web 图形界面（纯标准库，无需任何第三方依赖）。

用法::

    python main.py web                # 启动并自动打开浏览器
    python main.py web --port 9000
    python main.py web --no-browser   # 只打印地址

实现方式：``http.server.ThreadingHTTPServer`` 提供两种资源

* ``/`` 及 ``/style.css`` ``/app.js``：``web/`` 目录下的静态文件
* ``/api/*``：调用 :class:`dstfood.service.Service` 的 JSON 接口

服务只监听回环地址，且不提供任何写操作，因此可以放心开在后台。
"""

from __future__ import annotations

import json
import mimetypes
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from .service import Service, get_service

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".png": "image/png",
}


def _json_body(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [p.strip() for p in value.replace("，", ",").split(",") if p.strip()]
    if isinstance(value, (list, tuple)):
        out: list[str] = []
        for item in value:
            out.extend(_as_list(item))
        return out
    return [str(value)]


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "dst-food-web/1.0"
    service: Service  # 由 make_server 注入

    # -- 基础设施 ----------------------------------------------------------
    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: D401
        if self.server.verbose:  # type: ignore[attr-defined]
            sys.stderr.write("  %s\n" % (fmt % args))

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):  # pragma: no cover
            pass

    def _send_json(self, data: Any, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _send_error_json(self, message: str, status: int = 400) -> None:
        self._send_json({"ok": False, "error": message}, status)

    def _serve_static(self, path: str) -> None:
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        target = (WEB_DIR / rel).resolve()
        if not str(target).startswith(str(WEB_DIR.resolve())) or not target.is_file():
            self._send(404, "404 Not Found".encode("utf-8"),
                       "text/plain; charset=utf-8")
            return
        ctype = CONTENT_TYPES.get(
            target.suffix.lower(),
            mimetypes.guess_type(str(target))[0] or "application/octet-stream",
        )
        self._send(200, target.read_bytes(), ctype)

    # -- 路由 --------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        try:
            if path.startswith("/api/"):
                self._route_get(path, query)
            else:
                self._serve_static(path)
        except Exception as exc:  # pragma: no cover - 兜底
            self._send_error_json(f"{type(exc).__name__}: {exc}", 500)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        body = _json_body(self)
        try:
            self._route_post(parsed.path, body)
        except Exception as exc:  # pragma: no cover - 兜底
            self._send_error_json(f"{type(exc).__name__}: {exc}", 500)

    def _route_get(self, path: str, q: dict[str, str]) -> None:
        svc = self.service
        if path == "/api/meta":
            self._send_json(svc.meta())
        elif path == "/api/ingredients":
            self._send_json({"items": svc.ingredients()})
        elif path == "/api/search":
            self._send_json(
                svc.search(
                    q.get("q", ""),
                    kind=q.get("kind") or None,
                    food_type=q.get("type") or None,
                    category=q.get("category") or None,
                    limit=int(q.get("limit") or 30),
                )
            )
        elif path == "/api/detail":
            key = q.get("id") or q.get("name") or ""
            data = svc.detail(key)
            if data is None:
                self._send_error_json(f"没有找到「{key}」", 404)
            else:
                self._send_json(data)
        elif path == "/api/browse":
            self._send_json(
                svc.browse(
                    kind=q.get("kind") or None,
                    food_type=q.get("type") or None,
                    category=q.get("category") or None,
                    sort=q.get("sort") or "name",
                    query=q.get("query") or "",
                    diet=q.get("diet") or "",
                    effect=q.get("effect") or "",
                    limit=int(q.get("limit") or 400),
                )
            )
        elif path == "/api/recipe":
            data = svc.recipe(q.get("dish", ""), limit=int(q.get("limit") or 6))
            if data is None:
                self._send_error_json("没有找到这道料理", 404)
            else:
                self._send_json(data)
        else:
            self._send_error_json(f"未知接口 {path}", 404)

    def _route_post(self, path: str, body: dict[str, Any]) -> None:
        svc = self.service
        if path == "/api/cook":
            self._send_json(
                svc.cook(_as_list(body.get("names")),
                         portable=bool(body.get("portable")))
            )
        elif path == "/api/recommend":
            kinds = _as_list(body.get("kinds")) or ["dish", "ingredient"]
            self._send_json(
                svc.recommend(
                    character=body.get("character") or None,
                    needs=_as_list(body.get("needs")),
                    have=_as_list(body.get("have")),
                    exclude=_as_list(body.get("exclude")),
                    kinds=kinds,
                    top=int(body.get("top") or 12),
                )
            )
        elif path == "/api/combos":
            self._send_json(
                svc.combos(
                    _as_list(body.get("have")),
                    character=body.get("character") or None,
                    needs=_as_list(body.get("needs")),
                    top=int(body.get("top") or 10),
                )
            )
        else:
            self._send_error_json(f"未知接口 {path}", 404)


class GuiServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, handler: Callable[..., ApiHandler], service: Service,
                 verbose: bool = False):
        super().__init__(addr, handler)
        self.service = service
        self.verbose = verbose


def make_server(host: str = "127.0.0.1", port: int = 8765,
                service: Service | None = None,
                verbose: bool = False) -> GuiServer:
    svc = service or get_service()
    handler = type("BoundApiHandler", (ApiHandler,), {"service": svc})
    return GuiServer((host, port), handler, svc, verbose)


def serve(host: str = "127.0.0.1", port: int = 8765, *,
          open_browser: bool = True, verbose: bool = False,
          service: Service | None = None) -> int:
    """启动本地界面服务，阻塞直到 Ctrl+C。"""
    if not WEB_DIR.is_dir():  # pragma: no cover - 目录缺失
        print(f"找不到前端目录：{WEB_DIR}", file=sys.stderr)
        return 1

    server = None
    last_error: Exception | None = None
    for candidate in range(port, port + 20):
        try:
            server = make_server(host, candidate, service, verbose)
            break
        except OSError as exc:  # 端口被占用，顺延
            last_error = exc
    if server is None:  # pragma: no cover
        print(f"无法监听端口 {port}：{last_error}", file=sys.stderr)
        return 1

    real_port = server.server_address[1]
    url = f"http://{host}:{real_port}/"
    print("=" * 62)
    print(" 《饥荒：联机版》食谱管理工具 · 图形界面")
    print(f" 已经启动： {url}")
    print(f" 条目统计： {server.service.counts()}")
    print(" 停止服务： 按 Ctrl+C（或直接关掉这个窗口）")
    print("=" * 62)

    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        print("\n正在关闭…")
    finally:
        server.shutdown()
        server.server_close()
    return 0
