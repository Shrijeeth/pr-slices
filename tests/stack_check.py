"""Starts the local-setup templates in Docker and checks what the skill promises. Run: npm run test:stack

It uses its own project name and ports, and removes only what it started."""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skills", "local-setup")
PORT = 18099


def compose(work, *args, fail=False, **env):
    """As the skill says to: from the root of the repository, naming the file."""
    command = ["docker", "compose", "-f", "local/compose.yaml"]
    done = subprocess.run([*command, *args], cwd=work, env={**os.environ, "LOCAL_PROXY_PORT": str(PORT), "LOCAL_POSTGRES_PORT": "15499", **env},
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
    if done.returncode and not fail:
        logs = subprocess.run([*command, "logs", "--tail", "40"], cwd=work, stdout=subprocess.PIPE, text=True, check=False).stdout
        raise AssertionError(f"docker compose {' '.join(args)}: exit {done.returncode}\n{done.stdout[-2000:]}\n{logs}")
    return done.stdout


def ask(path, body=None, host=None):
    link = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
    link.request("POST" if body else "GET", path, body, {"Host": host} if host else {})
    reply = link.getresponse()
    answer = reply.status, reply.read().decode()
    link.close()
    return answer


class OnThisMachine(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"from the editor " + self.path.encode())

    def log_message(self, *args):
        pass


class Stack(unittest.TestCase):
    def test_what_the_skill_promises(self):
        work = tempfile.mkdtemp(prefix="pr-slices-stack-")
        self.addCleanup(shutil.rmtree, work, True)
        shutil.copytree(os.path.join(ROOT, "tests", "fixtures", "shop", "services"), os.path.join(work, "services"))
        folder = os.path.join(work, "local")
        shutil.copytree(os.path.join(SKILL, "assets", "stack"), folder)
        file = os.path.join(folder, "compose.yaml")
        with open(file) as handle:
            text = handle.read()
        with open(file, "w") as handle:
            handle.write(text.replace("CHANGE-ME-local", "pr-slices-stack-test"))
        # The project's older setup, in the place Compose looks first.
        with open(os.path.join(work, "compose.yaml"), "w") as handle:
            handle.write("name: pr-slices-not-this-one\nservices: {old: {image: 'none:latest'}}\n")
        # An ordinary app's own settings. None of them may change the template.
        with open(os.path.join(folder, ".env"), "w") as handle:
            handle.write("PORT=3000\nWEB_URL=http://localhost:8080\nORDERS_URL=http://orders.invalid\nPOSTGRES_PORT=5432\nPROXY_URL=x\n")
        self.addCleanup(compose, work, "down", "--volumes", "--rmi", "local", fail=True)

        with self.subTest("the checker is happy with the template"):
            config = compose(work, "--profile", "*", "config", "--format", "json")
            done = subprocess.run([sys.executable, os.path.join(SKILL, "scripts", "check_stack.py")], input=config, stdout=subprocess.PIPE, text=True, check=False)
            self.assertEqual((done.returncode, done.stdout), (0, "problems: none\nnotes: none\n"))
        compose(work, "up", "--build", "--wait", "--wait-timeout", "240")
        with self.subTest("one address reaches every service, with the path and host unchanged"):
            self.assertIn("<h1>Shop</h1>", ask("/")[1])
            answer = json.loads(ask("/api/orders/7?x=a%2Fb")[1])
            self.assertEqual((answer["path"], answer["host"], answer["items"]), ("/api/orders/7?x=a%2Fb", f"127.0.0.1:{PORT}", ["Sample melon"]))
            self.assertIn("404", str(ask("/api/ordersx")))
        with self.subTest("data survives a stop, and starting again changes nothing"):
            self.assertEqual(ask("/api/orders", "Pear")[0], 201)
            compose(work, "down")
            compose(work, "up", "--wait", "--wait-timeout", "120")
            self.assertEqual(json.loads(ask("/api/orders")[1])["items"], ["Sample melon", "Pear"])
        with self.subTest("a stopped service does not take the others down, and is found again"):
            compose(work, "rm", "--stop", "--force", "orders")
            self.assertEqual((ask("/")[0], ask("/api/orders")[0]), (200, 502))
            compose(work, "up", "--wait", "--wait-timeout", "120")
            self.assertEqual(ask("/api/orders")[0], 200)
        with self.subTest("one service can run outside Docker"):
            server = HTTPServer(("0.0.0.0", 0), OnThisMachine)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            compose(work, "up", "--wait", "--wait-timeout", "120", "--scale", "orders=0", PROXY_TO_ORDERS_URL=f"http://host.docker.internal:{server.server_port}/")
            self.assertNotIn("orders", compose(work, "ps", "--services").split())
            self.assertEqual(ask("/api/orders/7?x=1"), (200, "from the editor /api/orders/7?x=1"))  # The slash above changes nothing.
            self.assertEqual(ask("/")[0], 200)

        with self.subTest("the parts that are commented out work when turned on: removing the prefix, and a host name"):
            route = os.path.join(folder, "proxy", "default.conf.template")
            with open(route) as handle:
                text = handle.read()
            self.assertEqual(text.count("#rewrite "), 1)
            with open(route, "w") as handle:
                start = text.index("#server {")
                named = re.sub(r"^#", "", text[start:], flags=re.MULTILINE).replace("PROXY_TO_WEB_URL", "PROXY_TO_ORDERS_URL")
                handle.write(text[:start].replace("#rewrite ", "rewrite ") + named)
            compose(work, "up", "--wait", "--wait-timeout", "120")
            compose(work, "up", "--wait", "--wait-timeout", "120", "--force-recreate", "proxy")  # As the guide says.
            self.assertEqual([json.loads(ask(path)[1])["path"] for path in ("/api/orders/7?x=1", "/api/orders")], ["/7?x=1", "/"])
            self.assertEqual(json.loads(ask("/a", host="shop.localhost:8080")[1])["host"], "shop.localhost:8080")
            self.assertIn("<h1>Shop</h1>", ask("/")[1])


if __name__ == "__main__":
    unittest.main()
