from __future__ import annotations

import http.client
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from thesis_doctor import local_web


class Day391LocalWebHttpErrorCompatTests(unittest.TestCase):
    def test_favicon_returns_no_content_without_traceback(self) -> None:
        with _running_local_server() as server:
            status, body = _get(server, "/favicon.ico")

        self.assertEqual(status, 204)
        self.assertEqual(body, b"")

    def test_missing_page_returns_utf8_chinese_body_without_unicode_error(self) -> None:
        with _running_local_server() as server:
            status, body = _get(server, "/not-exist")

        self.assertEqual(status, 404)
        self.assertIn("页面不存在", body.decode("utf-8"))

    def test_local_web_source_does_not_send_chinese_reason_phrase(self) -> None:
        source = Path(local_web.__file__).read_text(encoding="utf-8")

        self.assertNotIn("send_error(", source)
        self.assertNotIn('send_response(HTTPStatus.NOT_FOUND, "页面不存在")', source)


class _ServerHandle:
    def __init__(
        self,
        server: ThreadingHTTPServer,
        thread: threading.Thread,
        temp_dir: tempfile.TemporaryDirectory[str],
    ) -> None:
        self.server = server
        self.thread = thread
        self.temp_dir = temp_dir

    @property
    def port(self) -> int:
        return int(self.server.server_address[1])

    def __enter__(self) -> "_ServerHandle":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.server.shutdown()
        self.thread.join(timeout=5)
        self.server.server_close()
        self.temp_dir.cleanup()


def _running_local_server() -> _ServerHandle:
    temp_dir = tempfile.TemporaryDirectory()

    class TestHandler(local_web.LocalWebHandler):
        base_dir = Path(temp_dir.name)

    server = ThreadingHTTPServer(("127.0.0.1", 0), TestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return _ServerHandle(server, thread, temp_dir)


def _get(server: _ServerHandle, path: str) -> tuple[int, bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=5)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


if __name__ == "__main__":
    unittest.main()
