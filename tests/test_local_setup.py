"""Tests for the local-setup skill's checker. Run: python3 -m unittest discover -s tests"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "skills", "local-setup", "scripts"))
import check_stack


def stack(**services):
    return {"name": "shop-local", "services": services}


def run(config, busy=()):
    return check_stack.check(config, busy=lambda port: port in busy)


class CheckStack(unittest.TestCase):
    def test_a_careful_setup_has_nothing_to_report(self):
        config = stack(
            api={"build": {"context": "."}, "ports": [{"host_ip": "127.0.0.1", "published": "8080", "target": 80}],
                 "environment": {"DATABASE_URL": "postgresql://app:x@db:5432/app", "SELF": "http://api.localhost:8080", "DB_HOST": "db"},
                 "depends_on": {"db": {"condition": "service_healthy"}}},
            db={"image": "registry.example:5000/postgres:18", "healthcheck": {"test": "pg_isready"}})
        self.assertEqual(run(config), ([], []))

    def test_what_can_harm_something_outside_is_a_problem(self):
        cases = {
            "open to your network": {"ports": [{"published": "5432", "target": 5432}]},
            "also published by a": {"ports": [{"host_ip": "127.0.0.1", "published": "7000"}]},
            "no fixed version": {"image": "registry.example:5000/redis"},
            "redis:latest has no fixed version": {"image": "redis:latest"},
            "container_name": {"container_name": "db"},
            "privileged": {"privileged": True},
            "network_mode host": {"network_mode": "host"},
            "docker.sock": {"volumes": [{"type": "bind", "source": "/var/run/docker.sock"}]},
        }
        first = {"image": "a:1", "ports": [{"host_ip": "127.0.0.1", "published": "7000"}]}
        for words, service in cases.items():
            problems, _ = run(stack(a=first, b={"image": "b:1", **service}))
            self.assertEqual(len(problems), 1, words)
            self.assertIn(words, problems[0])
        self.assertIn("placeholder name", run({"name": "change-me-local"})[0][0])

    def test_settings_that_leave_the_setup_are_named_but_never_shown(self):
        env = {"DATABASE_URL": "postgresql://root:hunter2@db.prod.acme.com:5432/x", "REDIS_HOST": "cache.acme.com:6379",
               "KAFKA_BROKERS": "kafka:9092,b2.acme.com:9092", "API_KEY": "sk-hunter2", "TOKEN": "", "NAME": "acme.com"}
        problems, notes = run(stack(api={"image": "a:1", "environment": env}, kafka={"image": "k:1"}))
        self.assertEqual(problems, [])
        self.assertEqual([note.split(".")[0] for note in notes], [
            "api: DATABASE_URL points outside this setup, at db", "api: REDIS_HOST points outside this setup, at cache",
            "api: KAFKA_BROKERS points outside this setup, at b2", "api: TOKEN is empty"])
        self.assertNotIn("hunter2", " ".join(notes))

    def test_start_order_and_busy_ports_are_notes(self):
        config = stack(
            api={"image": "a:1", "ports": [{"host_ip": "127.0.0.1", "published": "8080"}],
                 "depends_on": {"db": {"condition": "service_healthy"}, "mq": {"condition": "service_started"}}},
            db={"image": "d:1"}, mq={"image": "m:1"})
        problems, notes = run(config, busy=(8080,))
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 3)


if __name__ == "__main__":
    unittest.main()
