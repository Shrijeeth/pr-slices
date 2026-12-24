"""Starts every service in backing.yaml, and checks that what it saves survives a stop. Run: npm run test:backing

It uses its own project name, and removes only what it started. The images take about 3 GB."""
import os
import subprocess
import sys
import unittest

FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "local-setup", "assets", "backing.yaml")
KAFKA = "/opt/kafka/bin/kafka-{}.sh --bootstrap-server kafka:9092 "
# For each service: save something, then read it back. `mail` and `aws` say in the file that they start empty.
KEEPS = {
    "mysql": ("mysql -uapp -plocal-only app -e 'CREATE TABLE t (v text); INSERT INTO t VALUES (\"melon\")'", "mysql -uapp -plocal-only app -Ne 'SELECT v FROM t'"),
    "mongo": ("mongosh --quiet app --eval 'db.t.insertOne({ v: \"melon\" })'", "mongosh --quiet app --eval 'db.t.findOne().v'"),
    "redis": ("redis-cli set v melon", "redis-cli get v"),
    "rabbitmq": ("rabbitmqctl eval 'rabbit_amqqueue:declare({resource, <<\"/\">>, queue, <<\"melon\">>}, true, false, [], none, <<\"app\">>).'",
                 "rabbitmqctl -q list_queues name"),
    "kafka": (KAFKA.format("topics") + "--create --topic t && echo melon | " + KAFKA.format("console-producer") + "--topic t",
              KAFKA.format("console-consumer") + "--topic t --from-beginning --max-messages 1 --timeout-ms 20000"),
}
EMPTY = {"mail", "aws"}


def compose(*args):
    done = subprocess.run(["docker", "compose", "-p", "pr-slices-backing-test", "-f", FILE, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
    if done.returncode:
        raise AssertionError(f"docker compose {' '.join(args)}: exit {done.returncode}\n{done.stdout[-3000:]}")
    return done.stdout


class Backing(unittest.TestCase):
    def test_everything_starts_and_keeps_its_data(self):
        only = sys.argv[1:]
        services = set(only or compose("config", "--services").split())
        self.assertLessEqual(services, set(KEEPS) | EMPTY, "say here how each new service keeps its data")
        self.addCleanup(compose, "down", "--volumes")
        compose("up", "--wait", "--wait-timeout", "240", *only)
        for name in services & set(KEEPS):
            compose("exec", "-T", name, "sh", "-c", KEEPS[name][0])
        compose("down")
        compose("up", "--wait", "--wait-timeout", "240", *only)
        for name in sorted(services & set(KEEPS)):
            with self.subTest(name):
                self.assertIn("melon", compose("exec", "-T", name, "sh", "-c", KEEPS[name][1]))


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
