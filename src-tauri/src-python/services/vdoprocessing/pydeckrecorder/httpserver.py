# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/httpserver.md
"""Local HTTP server used to serve local 3D assets safely to Playwright."""

import http.server
import os
import socketserver
import threading
import urllib.parse


class ThreadedHTTPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_local_server(directory, assets_dir=None):
    assets_root = os.path.join(assets_dir, "assets") if assets_dir else None

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=directory, **kwargs)

        def translate_path(self, path):
            if assets_root and (path == "/assets" or path.startswith("/assets/")):
                rel = urllib.parse.unquote(path[len("/assets/"):] if path.startswith("/assets/") else "")
                rel = rel.split("?", 1)[0].split("#", 1)[0]
                full = os.path.normpath(os.path.join(assets_root, *rel.split("/")))
                # super().translate_path drops '..'; this branch must too, or /assets/../../ reads any file.
                if os.path.commonpath([full, os.path.normpath(assets_root)]) != os.path.normpath(assets_root):
                    return os.path.join(assets_root, "__outside__")
                return full
            return super().translate_path(path)

        def log_message(self, format, *args):
            pass

    server = ThreadedHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port
