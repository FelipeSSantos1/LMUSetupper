import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from lmu_setup_coach.core.garage_client import GarageUnavailable, fetch_garage_data


def _serve(body: bytes, ctype: str):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.path == "/rest/garage/getPlayerGarageData"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


def test_json_ok():
    srv, url = _serve(json.dumps({"car": "Z06"}).encode(), "application/json")
    try:
        assert fetch_garage_data(url) == {"car": "Z06"}
    finally:
        srv.shutdown()


def test_html_is_unavailable():
    srv, url = _serve(b"<html>nope</html>", "text/html")
    try:
        with pytest.raises(GarageUnavailable):
            fetch_garage_data(url)
    finally:
        srv.shutdown()


def test_closed_port_is_unavailable():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    with pytest.raises(GarageUnavailable):
        fetch_garage_data(f"http://127.0.0.1:{port}", timeout=1.0)
