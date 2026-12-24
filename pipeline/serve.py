"""Threaded static server. The stdlib one-liner is single-threaded and drops requests when the
page fetches a dozen assets at once, which shows up in the UI as a tab claiming its data is missing."""
import sys, os, functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8800
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


class H(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"   # keep-alive: the 3D twin fetches hundreds of tiles; one connection per file was resetting sockets
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *a):
        if "200" not in (a[1] if len(a) > 1 else ""):
            super().log_message(fmt, *a)


ThreadingHTTPServer.request_queue_size = 128   # accept backlog (stdlib default 5) — bursts of tile requests were refused with connection resets
ThreadingHTTPServer.daemon_threads = True
srv = ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(H, directory=WEB))
print(f"Serving {WEB} on http://localhost:{PORT}", flush=True)
srv.serve_forever()
