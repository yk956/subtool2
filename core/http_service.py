from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from core.services import ComboService


class ComboHttpService:
    def __init__(self, combo_service: ComboService, host: str = "127.0.0.1", port: int = 8765) -> None:
        self.combo_service = combo_service
        self.host = host
        self.port = port
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self.is_running:
            return

        service = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                service._handle_get(self)

            def log_message(self, fmt: str, *args: Any) -> None:
                # Keep GUI app quiet.
                return

        self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if not self._server:
            return
        self._server.shutdown()
        self._server.server_close()
        if self._thread:
            self._thread.join(timeout=1.0)
        self._server = None
        self._thread = None

    @property
    def is_running(self) -> bool:
        return self._server is not None and self._thread is not None and self._thread.is_alive()

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def combo_url(self, combo_id: str) -> str:
        return f"{self.base_url}/combo/{combo_id}.yaml"

    def _handle_get(self, h: BaseHTTPRequestHandler) -> None:
        path = urlparse(h.path).path
        if path == "/health":
            payload = {
                "ok": True,
                "service": "combo-http",
                "combo_count": len(self.combo_service.list()),
            }
            self._send_json(h, payload, 200)
            return

        if path.startswith("/combo/") and path.endswith(".yaml"):
            combo_id = path[len("/combo/") : -len(".yaml")]
            combo = self.combo_service.get(combo_id)
            if not combo:
                self._send_text(h, "combo not found\n", "text/plain; charset=utf-8", 404)
                return

            text = self.combo_service.render_combo_yaml(combo)
            self._send_text(h, text, "application/yaml; charset=utf-8", 200)
            return

        self._send_text(h, "not found\n", "text/plain; charset=utf-8", 404)

    def _send_json(self, h: BaseHTTPRequestHandler, payload: dict[str, Any], code: int) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        h.send_response(code)
        h.send_header("Content-Type", "application/json; charset=utf-8")
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)

    def _send_text(self, h: BaseHTTPRequestHandler, text: str, content_type: str, code: int) -> None:
        body = text.encode("utf-8")
        h.send_response(code)
        h.send_header("Content-Type", content_type)
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)
