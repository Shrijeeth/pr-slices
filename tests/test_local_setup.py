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
            "mounts /var/run, which holds docker.sock": {"volumes": [{"type": "bind", "source": "/var/run"}, {"type": "bind", "source": "/var/run/postgresql"}]},
            "mounts /, which holds docker.sock": {"volumes": [{"type": "bind", "source": "/"}]},
        }
        first = {"image": "a:1", "ports": [{"host_ip": "127.0.0.1", "published": "7000"}]}
        for words, service in cases.items():
            problems, _ = run(stack(a=first, b={"image": "b:1", **service}))
            self.assertEqual(len(problems), 1, words)
            self.assertIn(words, problems[0])
        self.assertIn("placeholder name", run({"name": "change-me-local"})[0][0])

    def notes(self, key, value):
        problems, notes = run(stack(api={"image": "a:1", "environment": {key: value}}, db={"image": "d:1"}, kafka={"image": "k:1"}))
        self.assertEqual(problems, [])
        return notes

    def test_a_setting_that_leaves_the_setup_is_named_with_its_host(self):
        for key, value, *hosts in (
            ("DATABASE_URL", "postgresql://root:hunter2@db.prod.acme.com:5432/x", "db.prod.acme.com"),
            ("DATABASE_URL", "postgresql://root:p@ssw0rd@db.prod.acme.com/x", "db.prod.acme.com"),
            ("MONGO_URL", "mongodb://u:hunter2@db:27017,m2.acme.com:27017/x?replicaSet=r", "m2.acme.com"),
            ("ORIGINS", '["http://localhost:3000", "https://shop.acme.com"]', "shop.acme.com"),
            ("CACHE", "redis://[2001:db8::1]:6379", "2001:db8::1"),
            ("API_URL", "https://api.prodexample.com", "api.prodexample.com"), ("API_URL", "https://127.acme.com", "127.acme.com"),
            ("DB", "postgresql:///x?host=db.prod.acme.com&password=hunter2", "db.prod.acme.com"),
            ("DSN", "root:hunter2@tcp(db.prod.acme.com:3306)/x", "db.prod.acme.com"),
            ("SMTP_SERVER", "mailer:hunter2@smtp.acme.com:587", "smtp.acme.com"),
            ("SQL_SERVER", "Server=tcp:sql.acme.com,1433;User Id=sa;Password=hunter2", "sql.acme.com"),
            ("ConnectionStrings__Main", "Data Source=sql.acme.com\\MAIN;Password=hunter2", "sql.acme.com"),
            ("PG", "host=a.acme.com,b.acme.com user=root password=hunter2", "a.acme.com", "b.acme.com"),
            ("BUS", "Endpoint=sb://bus.acme.com/;SharedAccessKey=hunter2=", "bus.acme.com"),
            ("SQL", "Password= host=hunter2;Server=sql.acme.com", "sql.acme.com"),
            ("PGHOST", "db.prod.acme.com", "db.prod.acme.com"),
            ("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092,b2.acme.com:9092", "b2.acme.com"),
            ("ELASTICSEARCH_HOSTS", "es1.acme.com, es2.acme.com:9200", "es1.acme.com", "es2.acme.com"),
            ("DB_ADDRESS", "10.1.2.3:5432", "10.1.2.3"),
            ("Redis__Host", "cache", "cache"),
            ("dbHost", "cache", "cache"), ("DBHOST", "prod-db", "prod-db"), ("REDISHOST", "prod-redis:6379", "prod-redis"), ("SMTPSERVER", "prod-mail", "prod-mail"),
            ("DATABASE_URL", "postgresql://app:hunter2@db/app?sslmode=require&host=prod-db", "prod-db"),
        ):
            with self.subTest(key=key, value=value):
                self.assertEqual(self.notes(key, value), [f"api: {key} points outside this setup, at {host}. Make sure it is not production" for host in hosts])

    def test_what_cannot_be_read_for_certain_is_reported_but_not_shown(self):
        for key, value in (
            ("DATABASE_URL", "postgresql://root:hun/ter2@db.prod.acme.com/x"), ("DATABASE_URL", "postgresql://root:hun ter2@db.prod.acme.com/x"),
            ("DATABASE_URL", "postgresql://root:hun#ter2@db"), ("DATABASE_URL", "jdbc:postgresql://db/x?user=root&password=hunter2@x"),
            ("DATABASE_URL", "jdbc:oracle:thin:root/hunter2@db.prod.acme.com:1521:x"), ("REDIS_URL", "redis://:hunter2"),
            ("AMQP", "amqp://u:hunter2@db,u:hunter2@rabbit.acme.com"), ("SMTP_SERVER", "smtp.acme.com password hunter2"),
            ("PG", "password='x host=hunter2' host=db.prod.acme.com"), ("DB_HOST", "hunter2!"),
            ("WHATEVER", "db.prod.acme.com"), ("CONFIG", '{"db": "db.prod.acme.com", "key": "hunter2"}'), ("API_KEY", "hunter2.acme.com"),
            ("REGION_DB", "root:hunter2@10.1.2.3"),
            ("SQL", "Server=sql.acme.com;Password=;Server=hunter2"), ("SQL", "Password=a://hunter2;Server=sql.acme.com;Host=x"),
            ("DATABASE_URL", "postgresql://root:;host=hunter2/@db.prod.acme.com/x"), ("DSN", "root:x@tcp(hunter2)@tcp(db.prod.acme.com)/x"),
            ("DATABASE_URL", "jdbc:postgresql://db/x?password=,a://hunter2"), ("SMTP_SERVER", "mailer:x@tcp(hunter2)@smtp.acme.com"),
            ("SMTP_SERVER", "mailer:x@tcp(hunter2)/@smtp.acme.com"),
            ("PG", "host=db.prod.acme.com password=,hunter2; user=x"),
            ("REDIS_URL", "redis://:hun,hunter2'x://@db"),
            ("DATABASE_URL", "jdbc:postgresql://db/x?user=a&password=&host=hunter2"), ("DATABASE_URL", "postgresql://db/x?host=y&password=@tcp(=[a://hunter2"),
            ("DATABASE_URL", "jdbc:postgresql://db/x?password=a@tcp(hunter2)"), ("PG", "password=a://hunter2 host=db.prod.acme.com host=x"),
        ):
            with self.subTest(key=key, value=value):
                text = " ".join(self.notes(key, value))
                self.assertIn(f"api: {key} ", text)
                for secret in ("hun", "ter2", "root", "smtp.acme", "db.prod"):
                    self.assertNotIn(secret, text)

    def test_settings_that_stay_inside_or_name_no_host_are_quiet(self):
        for key, value in (
            ("DATABASE_URL", "postgresql://app:local-only@db:5432/app?sslmode=disable"), ("DATABASE_URL", "sqlite:///data/app.db"),
            ("PG", "host=/var/run/postgresql user=app"), ("PG", "host=db port=5432 password=local-only"), ("SQL", "Server=db,1433;Password=x"),
            ("HOST", "0.0.0.0"), ("HOST", "::1"), ("HOST", "::"), ("BIND_ADDR", "[::]:8080"), ("LISTEN_ADDR", ":8080"), ("ASPNETCORE_URLS", "http://+:8080;http://*:8081"),
            ("SELF", "http://api.localhost:8080"), ("ORIGIN", "https://shop.example.com"), ("ORIGIN", "https://example.com"), ("KAFKA_BROKERS", "kafka:9092,localhost:19092"),
            ("DJANGO_SETTINGS_MODULE", "shop.settings.dev"), ("ENTRY", "main.py"), ("LOG_FILE", "/var/log/app.log"), ("VERSION", "1.31.11"),
            ("RABBITMQ_DEFAULT_VHOST", "shop"), ("VHOST", "shop"), ("WEBSERVER", "gunicorn"), ("WEB_SERVER", "puma"), ("APP_SERVER", "gunicorn"), ("VITE_HOST", "true"), ("MAC_ADDRESS", "02:42:ac:11:00:02"),
            ("ALLOWED_HOSTS", ".localhost,127.0.0.1"), ("FLASK_APP", "shop.app"), ("DBHOST", "db"), ("CALLBACK", "http://api.localhost/x?server=blue"),
            ("DATABASE_URL", "postgresql://app:x@db/app?host=%2Fvar%2Frun%2Fpostgresql"), ("DATABASE_URL", "postgresql:///app?host=%2Fvar%2Frun%2Fpostgresql"),
            ("JAVA_OPTS", "-Xmx1g -Ddb.host=db -Duser.timezone=Asia/Kolkata -agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=*:5005"),
            ("NODE_OPTIONS", "--max-old-space-size=4096 --require ./trace.js"), ("PRIVATE_KEY", "-----BEGIN PRIVATE KEY-----\nMIIEvQ==\n-----END PRIVATE KEY-----"),
            ("API_KEY", "sk-hunter2"), ("TZ", "Asia/Kolkata"), ("MAIN_CLASS", "com.acme.Main"), ("DEBUG", True), ("WORKERS", 4),
        ):
            with self.subTest(key=key, value=value):
                self.assertEqual(self.notes(key, value), [])

    def test_hosts_in_a_command_are_found_wherever_they_stand(self):
        shown, hinted = "points outside this setup. Make sure", "seems to contain a host name outside this setup"
        for command, words in (
            (["psql", "-h", "db.prod.acme.com"], hinted), ("mysql -hdb.prod.acme.com", hinted), ("curl shop.acme.ru", hinted), ("python -m shop.dev db.prod.acme.com", hinted), (["serve", "--db-host=db.prod.acme.com"], shown),
            (["serve", "--db-host", "prod-db"], shown),
            (["java", "-Dspring.datasource.url=jdbc:postgresql://db.prod.acme.com/x", "-jar", "a.jar"], shown),
            (["sh", "-c", "DATABASE_URL=postgresql://root:hunter2@db.prod.acme.com/x npm run migrate"], shown),
        ):
            for part in ("command", "entrypoint"):
                with self.subTest(command=command, part=part):
                    _, notes = run(stack(api={"image": "a:1", part: command}))
                    self.assertEqual(len(notes), 1, notes)
                    self.assertIn(f"api: its {part} {words}", notes[0])
                    self.assertNotIn("hunter2", notes[0])
                    self.assertNotIn("db.prod", notes[0])
        _, notes = run(stack(api={"image": "a:1", "command": ["sh", "-c", "DATABASE_URL=postgresql://root:ab@hunter2 ef@db/x npm start"]}, db={"image": "d:1"}))
        self.assertTrue(notes)
        self.assertNotIn("hunter2", " ".join(notes))
        for command in ("python setup.py", "gunicorn shop.app:api --bind 0.0.0.0:8000", "node server.js", "java -jar app.jar", "psql -h db", "npm run build:dev",
                        "wait-for http://db:80", "mongod --replSet rs0 --bind_ip_all", "serve --host --port 80", "serve --db-host db --reload",
                        "go run ./cmd/main.go", "ruby app.rb", "rackup -o 0.0.0.0 config.ru", "elixir script.ex", "vite --host true", "celery -A shop.app worker",
                        "flask --app shop.app run", "python -m shop.dev", "mysqld --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci"):
            with self.subTest(command=command):
                self.assertEqual(run(stack(api={"image": "a:1", "command": command}, db={"image": "d:1"})), ([], []))

    def test_build_arguments_are_read_like_settings(self):
        args = {"VITE_API_URL": "https://root:hunter2@api.prod.acme.com", "API": "http://db:80", "MODE": "", "NODE_VERSION": "24"}
        problems, notes = run(stack(web={"build": {"context": ".", "args": args}}, db={"image": "d:1"}))
        self.assertEqual((problems, notes), ([], ["web: build argument VITE_API_URL points outside this setup, at api.prod.acme.com. Make sure it is not production",
                                                  "web: build argument MODE is empty"]))

    def test_a_setting_that_holds_options_is_read_like_a_command(self):
        for value in ("-Xmx1g -Ddb.host=prod-db -Ddb.password=hunter2", "--db-host prod-db", "-Ddb.url=jdbc:postgresql://root:ab@hunter2 ef@prod-db/x"):
            with self.subTest(value=value):
                notes = self.notes("JAVA_OPTS", value)
                self.assertTrue(notes)
                self.assertNotIn("hunter2", " ".join(notes))
                self.assertNotIn("prod-db", " ".join(notes))

    def test_names_shared_with_other_projects(self):
        def named(name="shop-local", **parts):
            return run({"name": name, "services": {}, **parts})
        self.assertIn("local, which is only the name of its folder", named("local")[0][0])
        own = {"name": "shop-local_pg"}
        self.assertEqual(named(volumes={"pg": own}, networks={"default": {"name": "shop-local_default"}}), ([], []))
        self.assertIn("volume pgdata has a fixed name", named(volumes={"pg": own, "x": {"name": "pgdata"}})[0][0])
        self.assertIn("network edge has a fixed name", named(networks={"x": {"name": "edge"}})[1][0])
        problems, notes = named(volumes={"x": {"name": "pgdata", "external": True}}, networks={"y": {"name": "edge", "external": True}})
        self.assertEqual((problems, len(notes)), ([], 2))
        self.assertIn("volume pgdata belongs to something outside this setup", notes[0])

    def test_empty_settings_and_commands_are_read_too(self):
        self.assertEqual(self.notes("TOKEN", ""), ["api: TOKEN is empty"])
        self.assertEqual(self.notes("TOKEN", None), ["api: TOKEN is empty"])
        _, notes = run(stack(api={"image": "a:1", "command": ["serve", "--db", "postgresql://root:hunter2@db.prod.acme.com/x"]}))
        self.assertEqual(notes, ["api: its command points outside this setup. Make sure it is not production"])

    def test_one_port_number_can_be_used_twice_when_nothing_clashes(self):
        def ports(*all_ports, busy=()):
            return run(stack(a={"image": "a:1", "ports": [dict(zip(("host_ip", "published", "protocol"), port)) for port in all_ports]}), busy)
        both = [("127.0.0.1", "53", "tcp"), ("127.0.0.1", "53", "udp"), ("::1", "53", "tcp"), ("::1", "53", "udp")]
        self.assertEqual(ports(*both), ([], []))
        self.assertEqual(len(ports(*both, busy=(53,))[1]), 1)
        self.assertEqual(ports(both[0], both[0])[0], ["a: port 53 is also published by a"])
        self.assertIn("a: port 53 is also published by a", ports(both[0], (None, "53", "tcp"))[0])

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
