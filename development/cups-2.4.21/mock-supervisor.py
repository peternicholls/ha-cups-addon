#!/usr/bin/python3
"""Local API fixture for the disposable s6 startup test; never shipped at runtime."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/addons/self/options/config":
            data = {"result": "ok", "data": json.loads(Path("/data/options.json").read_text())}
        elif self.path == "/supervisor/ping":
            data = {"result": "ok", "data": {}}
        elif self.path == "/core/api/config":
            data = {"internal_url": "http://ha-cups-test:8123",
                    "external_url": "http://ha-cups-test:8123"}
        elif self.path == "/info":
            data = {"result": "ok", "data": {
                "hostname": "ha-cups-test", "arch": "amd64",
                "machine": "generic-x86-64", "operating_system": "CI fixture",
                "hassos": "fixture", "homeassistant": "fixture",
                "supervisor": "fixture", "channel": "dev",
                "timezone": "UTC", "supported": True, "healthy": True}}
        elif self.path in ("/addons/self/info", "/supervisor/info", "/core/info", "/os/info"):
            data = {"result": "ok", "data": {
                "name": "CUPS startup test", "description": "Disposable CI fixture",
                "version": "1.3.0-dev.1", "version_latest": "1.3.0-dev.1",
                "slug": "cups", "arch": "amd64", "machine": "generic-x86-64",
                "hostname": "ha-cups-test", "supported": True,
                "update_available": False, "logging": "info", "timezone": "Etc/UTC"}}
        else:
            self.send_error(404, "Unimplemented fixture endpoint")
            return
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


HTTPServer(("127.0.0.1", 80), Handler).serve_forever()
