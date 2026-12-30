"""The gate passes a streamed answer on while the model is still writing it.

The model is a tiny script that writes one event every 0.1 s: nothing real is started.
"""
from __future__ import annotations

import http.client
import json
import threading
import time

from test_nexgen_local_gate import Box, _wait, box  # noqa: F401 - `box` is the fixture

from nexgen_local import gate, models_config

SLOW = '''
import http.server, json, sys, time
PORT, NAME = int(sys.argv[1]), sys.argv[2]
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def do_GET(self):
        if self.path == "/quit":
            self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
            import os, threading; threading.Timer(0.1, os._exit, (0,)).start(); return
        data = json.dumps({"object": "list", "data": [{"id": NAME}]}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(200); self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
        for n in range(100):
            event = ("data: w%d\\n\\n" % n).encode()
            self.wfile.write(b"%X\\r\\n%s\\r\\n" % (len(event), event)); self.wfile.flush(); time.sleep(0.1)
        self.wfile.write(b"0\\r\\n\\r\\n")
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
'''


def test_a_streamed_answer_arrives_while_it_is_written(box: Box) -> None:  # noqa: F811
    (box.tmp / "slow.py").write_text(SLOW, encoding="utf-8")
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha"), script="slow.py"))
    stop = threading.Event()
    thread = threading.Thread(target=gate.serve, args=(models_config.load_models(), stop),
                              kwargs={"say": lambda line: None}, daemon=True)
    thread.start()
    port = box.gate_ports["alpha"]
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=40)
    try:
        assert _wait(lambda: gate.answers(port, "alpha"))
        began = time.monotonic()
        connection.request("POST", "/v1/chat/completions", body=json.dumps({"stream": True, "messages": []}))
        assert b"data: w0" in connection.getresponse().read1(65536)
        assert time.monotonic() - began < 8  # the whole answer takes ten seconds
    finally:
        connection.close()
        stop.set()
        thread.join(30)
