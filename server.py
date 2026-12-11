from __future__ import annotations

import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR
UPLOADS_DIR = STATIC_DIR / "uploads"

CONTENT_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
}


class CraftStoreHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        print(f"[{self.address_string()}] {format % args}")

    def _send_json(self, status_code: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _resolve_safe_path(self, rel_path: str) -> Path | None:
        base_resolved = STATIC_DIR.resolve()
        target = (base_resolved / rel_path).resolve()
        if target == base_resolved or base_resolved not in target.parents:
            return None
        return target

    def _serve_file(self, file_path: Path) -> bool:
        if not file_path.exists() or not file_path.is_file():
            return False

        ext = file_path.suffix.lower()
        content_type = CONTENT_TYPES.get(ext)
        if not content_type:
            guessed, _ = mimetypes.guess_type(str(file_path))
            content_type = guessed or "application/octet-stream"

        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if ext in {".html", ".css", ".js"}:
            self.send_header("Cache-Control", "no-cache")
        else:
            self.send_header("Cache-Control", "public, max-age=3600")
        self.end_headers()
        self.wfile.write(data)
        return True

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        clean_path = unquote(parsed.path)

        if clean_path == "/api/health":
            self._send_json(200, {"status": "ok"})
            return

        if clean_path in ("", "/"):
            if self._serve_file(STATIC_DIR / "index.html"):
                return
            self._send_json(404, {"error": "index.html not found"})
            return

        if clean_path.startswith("/api/"):
            self._send_json(404, {"error": "API endpoint not found"})
            return

        rel_path = clean_path.lstrip("/")
        safe_file = self._resolve_safe_path(rel_path)
        if safe_file and self._serve_file(safe_file):
            return

        self._send_json(404, {"error": "File not found"})

    def do_POST(self) -> None:
        self._send_json(404, {"error": "Endpoint not found"})


def main() -> None:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), CraftStoreHandler)
    print(f"Serving Dakshina Kannada Crafts on http://0.0.0.0:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
