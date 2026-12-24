"""A tiny orders service, used to test the local-setup templates."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psycopg


class Orders(BaseHTTPRequestHandler):
    def reply(self, code, body):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            items = [row[0] for row in db.execute("SELECT item FROM orders ORDER BY id")]
        self.reply(200, {"path": self.path, "host": self.headers["Host"], "items": items})

    def do_POST(self):
        item = self.rfile.read(int(self.headers["Content-Length"])).decode()
        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            db.execute("INSERT INTO orders (item) VALUES (%s) ON CONFLICT DO NOTHING", [item])
        self.reply(201, {"item": item})


ThreadingHTTPServer(("0.0.0.0", 3000), Orders).serve_forever()
