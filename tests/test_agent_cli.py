#!/usr/bin/env python3
"""Agent-facing contract tests. No network and no real downloads.

    python3 tests/test_agent_cli.py
"""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import select
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "aria-dl")
MCP = os.path.join(ROOT, "examples", "mcp_server.py")


def load_module(home):
    os.environ["ARIA_DL_HOME"] = home
    loader = importlib.machinery.SourceFileLoader("aria_dl_under_test", SCRIPT)
    spec = importlib.util.spec_from_loader("aria_dl_under_test", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class AriaDlAgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        self.bin = os.path.join(self.home, "bin")
        os.makedirs(self.bin)

    def tearDown(self):
        self.tmp.cleanup()


    def script_version(self):
        with open(SCRIPT, encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VERSION = "):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
        self.fail("VERSION not found in aria-dl")

    def run_cli(self, args, *, env=None, input=None, timeout=10):
        child = os.environ.copy()
        for key in ("ARIA_DL_JSON", "ARIA_DL_YES", "ARIA_DL_YOUTUBE_PROXY", "ARIA_DL_PROXY",
                    "ARIA_DL_COOKIES_FROM_BROWSER", "ARIA_DL_PATH"):
            child.pop(key, None)
        child["ARIA_DL_HOME"] = self.home
        child["ARIA_DL_MAX_MEDIA"] = "0"
        child["ARIA_DL_MAX_ARIA"] = "0"
        child["ARIA_DL_NET_PROBE_HOSTS"] = "127.0.0.1:9"  # never probe the real network
        child["PATH"] = os.environ.get("PATH", "")
        if env:
            child.update(env)
        kwargs = {"capture_output": True, "text": True, "env": child, "timeout": timeout}
        if input is None:
            kwargs["stdin"] = subprocess.DEVNULL
        else:
            kwargs["input"] = input
        return subprocess.run([sys.executable, SCRIPT, *args], **kwargs)

    def parse(self, proc):
        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            self.fail("stdout is not one JSON value:\n%s\nstderr:\n%s\n%s" % (proc.stdout, proc.stderr, exc))

    def add(self, url="https://example.com/file.zip", extra=None, env=None):
        args = ["add", url, "--json", "--non-interactive"]
        if extra:
            args.extend(extra)
        proc = self.run_cli(args, env=env)
        return proc, self.parse(proc) if proc.stdout.strip() else None

    def job_path(self, job_id):
        return os.path.join(self.home, "jobs", job_id, "job.json")

    def write_job(self, job):
        with open(self.job_path(job["id"]), "w", encoding="utf-8") as fh:
            json.dump(job, fh)

    def read_job(self, job_id):
        with open(self.job_path(job_id), encoding="utf-8") as fh:
            return json.load(fh)

    def test_pure_functions(self):
        mod = load_module(self.home)
        self.assertEqual(mod.parse_size("5242880B"), 5242880)
        self.assertEqual(mod.parse_size("10.00MiB"), 10485760)
        self.assertEqual(mod.parse_size("1.5KiB"), 1536)
        self.assertEqual(mod.parse_size("2MB"), 2000000)
        self.assertIsNone(mod.parse_size("nope"))
        self.assertEqual(mod.proxy_hostport("http://user:s3cret@127.0.0.1:2081"), "127.0.0.1:2081")
        self.assertEqual(mod.proxy_hostport("socks5://127.0.0.1:1080"), "127.0.0.1:1080")
        red = mod.redact("see http://user:s3cret@127.0.0.1:2081/x Cookie: SECRETVALUE")
        self.assertNotIn("s3cret", red)
        self.assertNotIn("SECRETVALUE", red)
        self.assertIn("[redacted]", red)
        with open(SCRIPT, encoding="utf-8") as fh:
            source = fh.read()
        self.assertNotIn("input(", source)
        self.assertNotIn("getpass", source)

    def test_help_stays_text_when_json_env_set(self):
        proc = self.run_cli(["--help"], env={"ARIA_DL_JSON": "1"})
        self.assertEqual(proc.returncode, 0)
        self.assertIn("AI agents", proc.stdout)
        self.assertIn("Exit codes", proc.stdout)
        self.assertNotIn('"ok"', proc.stdout)

    def test_usage_json_and_exit_code(self):
        proc = self.run_cli([], env={"ARIA_DL_JSON": "1"})
        self.assertEqual(proc.returncode, 2)
        body = self.parse(proc)
        self.assertFalse(body["ok"])
        self.assertEqual(body["error"], "usage")
        self.assertIn("hint", body)
        bare = self.run_cli(["add", "--retries", "-1"])
        self.assertEqual(bare.returncode, 2)
        self.assertEqual(bare.stdout, "")
        self.assertIn("retries", bare.stderr)
        negative = self.run_cli(["status", "abc", "--timeout", "-1", "--json"])
        self.assertEqual(negative.returncode, 2)
        many = self.run_cli(["status", "abc", "def", "--wait", "--json"])
        self.assertEqual(many.returncode, 2)

    def test_add_json_shape_and_human_line(self):
        url = "https://example.com/file.zip"
        proc, body = self.add(url)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        job_id = hashlib.sha1(url.encode()).hexdigest()[:8]
        for key in ("id", "url", "source", "kind", "state", "progress", "bytes", "output_paths", "dir", "last_error", "hint"):
            self.assertIn(key, body)
        self.assertEqual(body["id"], job_id)
        self.assertEqual(body["url"], url)
        self.assertEqual(body["kind"], "url")
        self.assertEqual(body["state"], "queued")
        self.assertIsNone(body["last_error"])
        self.assertIsNone(body["progress"]["percent"])
        self.assertEqual(body["bytes"], {"done": None, "total": None})
        self.assertEqual(body["output_paths"], [])
        self.assertTrue(body["hint"])
        self.assertFalse(body["existed"])
        self.assertEqual(body["action"], "created")
        self.assertTrue(body["ok"])
        self.assertIsNone(body["proxy"])
        self.assertFalse(body["proxy_configured"])
        human = self.run_cli(["list"])
        self.assertEqual(human.returncode, 0)
        self.assertIn(job_id, human.stdout)
        self.assertIn("queued", human.stdout)
        self.assertNotIn("{", human.stdout)

    def test_global_json_and_env(self):
        url = "https://example.com/env.zip"
        proc = self.run_cli(["--json", "add", url])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.parse(proc)["url"], url)
        listed = self.run_cli(["list"], env={"ARIA_DL_JSON": "1"})
        self.assertIsInstance(self.parse(listed), list)
        yes = self.run_cli(["list", "--yes"])
        self.assertEqual(yes.returncode, 0)
        nonint = self.run_cli(["-y", "version"])
        self.assertEqual(nonint.returncode, 0)
        self.assertTrue(nonint.stdout.startswith("aria-dl "))
        self.assertIn(self.script_version(), nonint.stdout.splitlines()[0])

    def test_idempotent_add(self):
        url = "https://example.com/once.zip"
        first, body = self.add(url)
        self.assertEqual(first.returncode, 0)
        job = self.read_job(body["id"])
        job["state"] = "complete"
        self.write_job(job)
        again, second = self.add(url)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(second["id"], body["id"])
        self.assertTrue(second["existed"])
        self.assertEqual(second["action"], "exists")
        self.assertEqual(second["state"], "complete")
        self.assertEqual(len(os.listdir(os.path.join(self.home, "jobs"))), 1)
        job["state"] = "failed"
        job["retry_count"] = 4
        self.write_job(job)
        _, third = self.add(url)
        self.assertEqual(third["action"], "requeued")
        self.assertTrue(third["existed"])
        self.assertEqual(third["state"], "queued")
        self.assertEqual(third["retry_count"], 0)
        self.assertEqual(len(os.listdir(os.path.join(self.home, "jobs"))), 1)

    def test_running_add_does_not_duplicate(self):
        url = "https://example.com/running.zip"
        _, body = self.add(url)
        job = self.read_job(body["id"])
        job["state"] = "running"
        job["pid"] = os.getpid()
        self.write_job(job)
        _, second = self.add(url)
        self.assertEqual(second["action"], "exists")
        self.assertEqual(second["state"], "running")
        self.assertEqual(second["id"], body["id"])

    def test_stdin_not_consumed_when_args_present_and_no_hang(self):
        proc = self.run_cli(
            ["add", "https://example.com/ok.zip", "--json"],
            input="https://example.com/ignored.zip\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        body = self.parse(proc)
        self.assertEqual(body["url"], "https://example.com/ok.zip")
        listed = self.parse(self.run_cli(["list", "--json"]))
        self.assertEqual(len(listed), 1)
        empty = self.run_cli(["add", "--json"], timeout=5)
        self.assertEqual(empty.returncode, 2)
        self.assertFalse(self.parse(empty)["ok"])
        quick = self.run_cli(["list", "--non-interactive"], timeout=5)
        self.assertEqual(quick.returncode, 0)

    def test_not_found(self):
        proc = self.run_cli(["status", "deadbeef", "--json"])
        self.assertEqual(proc.returncode, 3)
        body = self.parse(proc)
        self.assertFalse(body["ok"])
        self.assertEqual(body["error"], "not_found")
        self.assertIn("aria-dl:", proc.stderr)
        plain = self.run_cli(["status", "deadbeef"])
        self.assertEqual(plain.returncode, 3)
        self.assertEqual(plain.stdout, "")

    def test_status_array_and_schema_required_fields(self):
        self.add("https://example.com/a.zip")
        _, second = self.add("https://example.com/b.zip")
        listed = self.parse(self.run_cli(["list", "--json"]))
        self.assertEqual(len(listed), 2)
        both = self.run_cli(["status", listed[0]["id"], listed[1]["id"], "--json"])
        self.assertEqual(both.returncode, 0)
        self.assertIsInstance(self.parse(both), list)
        one = self.parse(self.run_cli(["status", second["id"], "--json"]))
        self.assertIsInstance(one, dict)
        schema = self.parse(self.run_cli(["schema"]))
        for key in schema["job"]["required"]:
            self.assertIn(key, one)
        self.assertEqual(schema["exit_codes"]["4"][:1], "s")
        tools = self.parse(self.run_cli(["tools"]))
        names = [t["name"] for t in tools["tools"]]
        self.assertIn("status", names)
        status = next(t for t in tools["tools"] if t["name"] == "status")
        self.assertEqual(status["parameters"], status["input_schema"])
        self.assertIn("ids", status["parameters"]["properties"])
        self.assertEqual(status["parameters"]["additionalProperties"], False)

    def test_progress_bytes_and_output_paths(self):
        _, body = self.add("https://example.com/video-page", extra=["--media"])
        dest = os.path.join(self.home, "video.mp4")
        log = os.path.join(self.home, "jobs", body["id"], "aria2.log")
        with open(log, "w", encoding="utf-8") as fh:
            fh.write(
                "==== start 2026-01-01 00:00:00 ====\n"
                "[#abcd 5242880B/10485760B(50%) CN:2 SD:1 DL:1000B ETA:5s]\n"
                "[download] Destination: " + dest + "\n"
                "Cookie: SUPERSECRETVALUE\n"
                "http://user:s3cret@127.0.0.1:9/track\n"
            )
        proc = self.run_cli(["status", body["id"], "--json"])
        got = self.parse(proc)
        self.assertEqual(got["percent"], 50)
        self.assertEqual(got["progress"]["percent"], 50)
        self.assertEqual(got["bytes"]["done"], 5242880)
        self.assertEqual(got["bytes"]["total"], 10485760)
        self.assertEqual(got["output_paths"], [dest])
        logged = self.run_cli(["log", body["id"], "--json"])
        text = logged.stdout
        self.assertNotIn("SUPERSECRETVALUE", text)
        self.assertNotIn("s3cret", text)
        self.assertIn("[redacted]", text)
        self.assertEqual(self.parse(logged)["id"], body["id"])

    def test_proxy_secret_not_in_output(self):
        secret = "http://user:s3cret@127.0.0.1:2081"
        proc = self.run_cli(["config", "set", "youtube_proxy", secret, "--json"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        body = self.parse(proc)
        self.assertEqual(body["value"], "127.0.0.1:2081")
        self.assertNotIn("s3cret", proc.stdout)
        self.assertNotIn("s3cret", proc.stderr)
        with open(os.path.join(self.home, "config.json"), encoding="utf-8") as fh:
            stored = fh.read()
        self.assertIn("s3cret", stored)
        self.assertEqual(os.stat(os.path.join(self.home, "config.json")).st_mode & 0o777, 0o600)
        text = self.run_cli(["config", "get", "youtube_proxy"])
        self.assertEqual(text.stdout.strip(), "127.0.0.1:2081")
        self.assertNotIn("s3cret", text.stdout)
        direct, direct_body = self.add("https://example.com/plain.zip")
        self.assertIsNone(direct_body["proxy"])
        self.assertFalse(direct_body["proxy_configured"])
        media = self.run_cli(["add", "https://www.youtube.com/watch?v=exampleid", "--json"])
        media_body = self.parse(media)
        self.assertEqual(media_body["kind"], "media")
        self.assertEqual(media_body["proxy"], "127.0.0.1:2081")
        self.assertTrue(media_body["proxy_configured"])
        blob = media.stdout + media.stderr + self.run_cli(["list"]).stdout
        self.assertNotIn("s3cret", blob)
        unknown = self.run_cli(["config", "get", "nope", "--json"])
        self.assertEqual(unknown.returncode, 2)
        self.assertEqual(self.parse(unknown)["error"], "usage")

    def test_cookies_status_hides_values(self):
        path = os.path.join(self.home, "cookies", "youtube.txt")
        os.makedirs(os.path.dirname(path))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("# Netscape HTTP Cookie File\n")
            fh.write(".youtube.com\tTRUE\t/\tTRUE\t2000000000\tSAPISID\tSUPERSECRETVALUE\n")
        proc = self.run_cli(["cookies", "status", "--json"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        body = self.parse(proc)
        self.assertTrue(body["exists"])
        self.assertTrue(body["login"])
        self.assertEqual(body["cookie_count"], 1)
        self.assertNotIn("SUPERSECRETVALUE", proc.stdout)
        self.assertNotIn("SUPERSECRETVALUE", proc.stderr)
        human = self.run_cli(["cookies", "status"])
        self.assertNotIn("SUPERSECRETVALUE", human.stdout)

    def test_wait_outcomes(self):
        _, body = self.add("https://example.com/wait.zip")
        job = self.read_job(body["id"])
        job["state"] = "complete"
        self.write_job(job)
        done = self.run_cli(["status", body["id"], "--wait", "--timeout", "5", "--json"])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.parse(done)["state"], "complete")
        self.assertFalse(self.parse(done)["timed_out"])

        job["state"] = "failed"
        job["last_error"] = "youtube_bot_check"
        self.write_job(job)
        bot = self.run_cli(["status", body["id"], "--wait", "--json"])
        self.assertEqual(bot.returncode, 4)
        self.assertEqual(self.parse(bot)["last_error"], "youtube_bot_check")
        self.assertIn("cookies refresh", self.parse(bot)["hint"])

        job["last_error"] = "network"
        self.write_job(job)
        net = self.run_cli(["status", body["id"], "--timeout", "0", "--json"])
        self.assertEqual(net.returncode, 4)

        job["last_error"] = "dependency_missing"
        job["missing_tool"] = "aria2c"
        self.write_job(job)
        dep = self.run_cli(["status", body["id"], "--wait", "--json"])
        self.assertEqual(dep.returncode, 5)

        job["last_error"] = None
        job["state"] = "failed"
        self.write_job(job)
        other = self.run_cli(["status", body["id"], "--wait", "--json"])
        self.assertEqual(other.returncode, 1)

        job["state"] = "queued"
        job["last_error"] = None
        self.write_job(job)
        timed = self.run_cli(["status", body["id"], "--timeout", "0", "--json"])
        self.assertEqual(timed.returncode, 6)
        self.assertTrue(self.parse(timed)["timed_out"])
        self.assertEqual(self.parse(timed)["state"], "queued")
        query = self.run_cli(["status", body["id"], "--json"])
        self.assertEqual(query.returncode, 0)
        self.assertNotIn("timed_out", self.parse(query))

    def test_log_detection_of_bot_check_and_network(self):
        _, body = self.add("https://www.youtube.com/watch?v=exampleid")
        stamp = os.path.join(self.home, ".cookies-refresh-ts")
        with open(stamp, "w", encoding="utf-8") as fh:
            fh.write(str(time.time()))
        job = self.read_job(body["id"])
        job["state"] = "running"
        job["pid"] = 2 ** 30
        job["max_retries"] = 0
        self.write_job(job)
        log = os.path.join(self.home, "jobs", body["id"], "aria2.log")
        with open(log, "w", encoding="utf-8") as fh:
            fh.write("Sign in to confirm you're not a bot\n")
        with open(os.path.join(self.home, "jobs", body["id"], "exitcode"), "w", encoding="utf-8") as fh:
            fh.write("1\n")
        proc = self.run_cli(["status", body["id"], "--wait", "--json"], timeout=8)
        self.assertEqual(proc.returncode, 4, proc.stderr)
        self.assertEqual(self.parse(proc)["last_error"], "youtube_bot_check")
        self.assertEqual(self.parse(proc)["state"], "failed")

        job = self.read_job(body["id"])
        job["state"] = "running"
        job["max_retries"] = 0
        job["last_error"] = None
        self.write_job(job)
        with open(log, "w", encoding="utf-8") as fh:
            fh.write("network is unreachable\n")
        net = self.run_cli(["status", body["id"], "--json"])
        self.assertEqual(net.returncode, 0)
        self.assertEqual(self.parse(net)["last_error"], "network")

    def test_missing_dependency_exit(self):
        empty = os.path.join(self.home, "empty-bin")
        os.makedirs(empty)
        proc = self.run_cli(
            ["add", "https://example.com/needs-aria2.bin", "--json"],
            env={"PATH": empty, "ARIA_DL_PATH": empty, "ARIA_DL_MAX_ARIA": "3", "ARIA_DL_MAX_MEDIA": "0"},
        )
        self.assertEqual(proc.returncode, 5, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)
        body = self.parse(proc)
        self.assertFalse(body["ok"])
        self.assertEqual(body["state"], "failed")
        self.assertEqual(body["last_error"], "dependency_missing")
        self.assertEqual(body["missing_tool"], "aria2c")
        self.assertIn("aria2c", body["hint"])

    def test_bulk_resume_remove_and_partial_add(self):
        _, body = self.add("https://example.com/bulk.zip")
        job = self.read_job(body["id"])
        job["state"] = "failed"
        self.write_job(job)
        text = self.run_cli(["resume", "failed"])
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertIn("resumed 1 job", text.stdout)
        again = self.read_job(body["id"])
        again["state"] = "complete"
        self.write_job(again)
        removed = self.run_cli(["remove", body["id"]])
        self.assertIn("removed job", removed.stdout)
        self.assertIn("files kept", removed.stdout)
        self.assertFalse(os.path.exists(self.job_path(body["id"])))
        partial = self.run_cli(["add", "not a source", "https://example.com/good.zip", "--json"])
        self.assertEqual(partial.returncode, 1)
        rows = self.parse(partial)
        self.assertIsInstance(rows, list)
        self.assertTrue(any(row.get("ok") is False for row in rows))
        self.assertTrue(any(row.get("ok") is True for row in rows))

    def test_version_dependencies(self):
        proc = self.run_cli(["version", "--json"])
        body = self.parse(proc)
        self.assertEqual(body["name"], "aria-dl")
        self.assertEqual(body["version"], self.script_version())
        self.assertEqual(set(body["dependencies"]), {"aria2c", "yt-dlp", "ffmpeg", "gallery-dl", "rqbit"})

    def test_mcp_roundtrip(self):
        env = os.environ.copy()
        env["ARIA_DL_HOME"] = self.home
        env["ARIA_DL_MAX_MEDIA"] = "0"
        env["ARIA_DL_MAX_ARIA"] = "0"
        proc = subprocess.Popen(
            [sys.executable, MCP],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )

        def rpc(msg):
            proc.stdin.write((json.dumps(msg) + "\n").encode())
            proc.stdin.flush()
            ready, _, _ = select.select([proc.stdout], [], [], 8)
            if not ready:
                proc.kill()
                err = proc.stderr.read().decode("utf-8", "replace")
                self.fail("mcp server timed out: %s" % err)
            line = proc.stdout.readline()
            self.assertTrue(line)
            return json.loads(line.decode())

        init = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "aria-dl")
        proc.stdin.write((json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n").encode())
        proc.stdin.flush()
        listed = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [item["name"] for item in listed["result"]["tools"]]
        self.assertIn("version", names)
        self.assertIn("inputSchema", listed["result"]["tools"][0])
        called = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "version", "arguments": {}}})
        self.assertFalse(called["result"]["isError"])
        self.assertEqual(json.loads(called["result"]["content"][0]["text"])["name"], "aria-dl")
        empty = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "list", "arguments": {}}})
        self.assertFalse(empty["result"]["isError"])
        self.assertEqual(json.loads(empty["result"]["content"][0]["text"]), [])
        proc.stdin.close()
        self.assertEqual(proc.wait(timeout=5), 0)
        proc.stdout.close()
        proc.stderr.close()


    def make_job(self, mod, job_id, **fields):
        job = {"id": job_id, "source": "https://example.com/%s.bin" % job_id, "kind": "url", "dir": self.home,
               "when": "now", "state": "retrying", "created": "2026-12-01 00:00:00"}
        job.update(fields)
        os.makedirs(mod.jdir(job_id), exist_ok=True)
        mod.save(job)
        return job

    def test_auto_resume_only_network_stops_after_recovery(self):
        mod = load_module(self.home)
        mod.save_config({"net_probe_interval": "0"})
        t0 = 1_000_000.0
        self.make_job(mod, "aaaa0001", state="retrying", stop_cause="network", last_error="network",
                       retry_count=2, next_retry_ts=t0 + 3000)
        self.make_job(mod, "aaaa0002", state="failed", stop_cause="network", last_error="network", retry_count=5)
        self.make_job(mod, "aaaa0003", state="paused", stop_cause="network", last_error="network", paused_by="user")
        self.make_job(mod, "aaaa0004", state="retrying", kind="magnet", stop_cause="stalled", last_error="stalled")
        self.make_job(mod, "aaaa0005", state="failed", stop_cause="error", last_error=None)
        jobs = [mod.load(i) for i in sorted(os.listdir(mod.JOBS))]
        st = mod.net_watch(jobs, now_ts=t0, probe=lambda: False)
        self.assertEqual(st["state"], "down")
        self.assertEqual(mod.load("aaaa0001")["state"], "retrying")
        jobs = [mod.load(i) for i in sorted(os.listdir(mod.JOBS))]
        st = mod.net_watch(jobs, now_ts=t0 + 40, probe=lambda: True)
        self.assertEqual(st["state"], "up")
        self.assertEqual(sorted(st["last_resumed"]), ["aaaa0001", "aaaa0002"])
        self.assertEqual(mod.load("aaaa0001")["state"], "queued")
        self.assertIsNone(mod.load("aaaa0001")["next_retry_ts"])
        self.assertEqual(mod.load("aaaa0002")["state"], "queued")
        self.assertEqual(mod.load("aaaa0002")["retry_count"], 0)
        self.assertEqual(mod.load("aaaa0003")["state"], "paused")
        self.assertEqual(mod.load("aaaa0004")["state"], "retrying")
        self.assertEqual(mod.load("aaaa0005")["state"], "failed")
        with open(mod.autoresume_log_path(), encoding="utf-8") as fh:
            log = fh.read()
        self.assertIn("network down", log)
        self.assertIn("auto-resume aaaa0001", log)
        self.assertNotIn("aaaa0003", log)

        # A second flap inside auto_resume_gap stays pending, then runs; per-job backoff applies.
        mod.save(dict(mod.load("aaaa0001"), state="retrying", stop_cause="network"))
        jobs = [mod.load(i) for i in sorted(os.listdir(mod.JOBS))]
        mod.net_watch(jobs, now_ts=t0 + 80, probe=lambda: False)
        st = mod.net_watch(jobs, now_ts=t0 + 90, probe=lambda: True)
        self.assertTrue(st["pending"])
        self.assertEqual(mod.load("aaaa0001")["state"], "retrying")
        self.assertEqual(mod.auto_resume_state(mod.load("aaaa0001")), "armed")
        st = mod.net_watch(jobs, now_ts=t0 + 101, probe=lambda: True)
        self.assertFalse(st["pending"])
        self.assertEqual(mod.load("aaaa0001")["state"], "queued")
        self.assertEqual(len(mod.load("aaaa0001")["auto_resume_hist"]), 2)
        mod.save(dict(mod.load("aaaa0001"), state="retrying", stop_cause="network"))
        self.assertEqual(mod.auto_resume_block(mod.load("aaaa0001"), t0 + 150), "backoff")

    def test_auto_resume_can_be_disabled(self):
        mod = load_module(self.home)
        mod.save_config({"auto_resume": "off"})
        self.make_job(mod, "bbbb0001", state="retrying", stop_cause="network", last_error="network")
        jobs = [mod.load("bbbb0001")]
        mod.net_watch(jobs, now_ts=1000.0, probe=lambda: False)
        st = mod.net_watch(jobs, now_ts=1100.0, probe=lambda: True)
        self.assertEqual(st["last_resumed"], [])
        self.assertEqual(mod.load("bbbb0001")["state"], "retrying")
        self.assertEqual(mod.auto_resume_state(mod.load("bbbb0001")), "off")

    def test_stop_classification(self):
        mod = load_module(self.home)
        url_job = self.make_job(mod, "cccc0001", state="running", started_ts=time.time() - 5)
        mod.mark_stopped(url_job, 6)
        self.assertEqual((url_job["stop_cause"], url_job["last_error"], url_job["state"]), ("network", "network", "retrying"))
        media = self.make_job(mod, "cccc0002", kind="media", state="running", started_ts=time.time() - 5)
        mod.mark_stopped(media, 2)
        self.assertEqual(media["stop_cause"], "error")
        logged = self.make_job(mod, "cccc0003", kind="media", state="running", started_ts=time.time() - 5)
        with open(os.path.join(mod.jdir("cccc0003"), "aria2.log"), "w") as fh:
            fh.write("==== start x ====\nERROR: Unable to download webpage: <urlopen error [Errno 61] Connection refused>\n")
        mod.mark_stopped(logged, 1)
        self.assertEqual(logged["stop_cause"], "network")
        seen_down = self.make_job(mod, "cccc0004", kind="gallery", state="running", started_ts=time.time() - 50)
        mod.write_net_state({"state": "up", "last_down": time.time() - 10})
        mod.mark_stopped(seen_down, 1)
        self.assertEqual(seen_down["stop_cause"], "network")

    def test_pause_records_origin_and_net_command(self):
        _, body = self.add("https://example.com/pause-me.bin")
        jid = body["id"]
        paused = self.parse(self.run_cli(["pause", jid, "--json"]))
        self.assertEqual(paused["paused_by"], "user")
        self.assertIsNone(paused["auto_resume"])
        resumed = self.parse(self.run_cli(["resume", jid, "--json"]))
        self.assertIsNone(resumed["paused_by"])
        info = self.parse(self.run_cli(["net", "--json"]))
        for key in ("enabled", "state", "recoveries", "armed", "probe_targets", "log"):
            self.assertIn(key, info)
        self.assertEqual(info["probe_targets"], ["127.0.0.1:9"])
        checked = self.parse(self.run_cli(["net", "--check", "--json"]))
        self.assertFalse(checked["reachable_now"])
        tools = {t["name"] for t in self.parse(self.run_cli(["tools", "--json"]))["tools"]}
        self.assertIn("net", tools)


    def test_privacy_cleanup_keeps_only_downloads(self):
        mod = load_module(self.home)
        dl = os.path.join(self.home, "dl")
        os.makedirs(dl)
        out = os.path.join(dl, "f.bin")
        for path in (out, out + ".aria2", os.path.join(dl, "ab" * 20 + ".torrent"), os.path.join(dl, "other.bin")):
            with open(path, "w") as fh:
                fh.write("x")
        src = "magnet:?xt=urn:btih:" + "AB" * 20 + "&dn=f.bin&tr=http://t/announce?passkey=SECRET"
        job = self.make_job(mod, "dddd0001", kind="magnet", source=src, dir=dl, state="complete",
                            name="f.bin", rpc_secret="RPCSECRET", completed_ts=time.time() - 5,
                            aria2_options=["--bt-tracker=x"])
        with open(os.path.join(mod.jdir(job["id"]), "aria2.log"), "w") as fh:
            fh.write("==== start x ====\nDownload complete: %s\n" % out)
        with open(os.path.join(mod.jdir(job["id"]), "dht.dat"), "w") as fh:
            fh.write("nodes")
        self.assertEqual(mod.privacy_sweep(), ["dddd0001"])
        self.assertEqual(os.listdir(mod.jdir("dddd0001")), ["job.json"])
        with open(os.path.join(mod.jdir("dddd0001"), "job.json")) as fh:
            raw = fh.read()
        for secret in ("SECRET", "RPCSECRET", "btih", "f.bin\"", "bt-tracker"):
            self.assertNotIn(secret, raw.replace(out, ""))
        stub = json.loads(raw)
        self.assertTrue(stub["purged"])
        self.assertEqual(stub["output_paths"], [out])
        self.assertTrue(os.path.isfile(out))
        self.assertTrue(os.path.isfile(os.path.join(dl, "other.bin")))
        self.assertFalse(os.path.exists(out + ".aria2"))
        self.assertFalse(os.path.exists(os.path.join(dl, "ab" * 20 + ".torrent")))
        view = mod.view(mod.load("dddd0001"))
        self.assertEqual((view["state"], view["output_paths"], view["purged"]), ("complete", [out], True))

    def test_privacy_cleanup_delay_and_off(self):
        mod = load_module(self.home)
        t = time.time()
        self.make_job(mod, "eeee0001", state="complete", completed_ts=t)
        mod.save_config({"privacy_cleanup": "1d"})
        self.assertEqual(mod.privacy_sweep(now_ts=t + 3600), [])
        self.assertIn("source", mod.load("eeee0001"))
        self.assertEqual(mod.privacy_sweep(now_ts=t + 86401), ["eeee0001"])
        self.make_job(mod, "eeee0002", state="complete", completed_ts=t)
        mod.save_config({"privacy_cleanup": "off"})
        self.assertEqual(mod.privacy_sweep(now_ts=t + 10 ** 7), [])
        self.assertIn("source", mod.load("eeee0002"))

    def test_purge_never_touches_active_jobs(self):
        _, body = self.add("https://example.com/active.bin?token=abc")
        jid = body["id"]
        proc = self.run_cli(["purge", jid, "--json"])
        self.assertEqual(proc.returncode, 1)
        res = self.parse(proc)
        self.assertEqual(res["skipped"][0]["state"], "queued")
        self.parse(self.run_cli(["pause", jid, "--json"]))
        res = self.parse(self.run_cli(["purge", "--all", "--json"]))
        self.assertEqual((res["purged"], res["forgotten"]), ([], []))
        status = self.parse(self.run_cli(["status", jid, "--json"]))
        self.assertEqual(status["state"], "paused")
        self.assertIn("token=abc", status["source"])
        mod = load_module(self.home)
        self.make_job(mod, "ffff0001", state="failed", last_error="network")
        res = self.parse(self.run_cli(["purge", "ffff0001", "--json"]))
        self.assertEqual(res["forgotten"], ["ffff0001"])
        self.assertFalse(os.path.exists(mod.jdir("ffff0001")))
        self.assertTrue(os.path.exists(mod.jdir(jid)))

    def test_log_filter_redacts_tokens(self):
        path = os.path.join(self.home, "f.log")
        data = "[generic] Extracting URL: https://cdn.example/v.mp4?sig=S1G&token=T0K&x=1\nCookie: SID=zzz\nplain line\n"
        proc = subprocess.run([sys.executable, SCRIPT, "__logfilter", path], input=data, text=True,
                              capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 0)
        with open(path) as fh:
            text = fh.read()
        for secret in ("S1G", "T0K", "zzz"):
            self.assertNotIn(secret, text)
        self.assertIn("x=1", text)
        self.assertIn("plain line", text)


    def test_idle_aria2_rpc_is_shut_down_after_bt_completion(self):
        import http.server, threading
        calls = []
        class Fake(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                calls.append(req["method"])
                result = {"aria2.tellActive": [], "aria2.tellWaiting": [],
                          "aria2.tellStopped": [{"gid": "1", "status": "complete", "followedBy": ["2"], "files": [{"path": "[METADATA]x"}]},
                                                {"gid": "2", "status": "complete", "files": [{"path": "/dl/t.bin"}]}],
                          "aria2.shutdown": "OK"}[req["method"]]
                body = json.dumps({"id": req["id"], "result": result}).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        srv = http.server.HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            mod = load_module(self.home)
            job = self.make_job(mod, "abab0001", kind="magnet", source="magnet:?xt=urn:btih:" + "c" * 40, state="running",
                                engine="aria2", rpc_port=srv.server_address[1], rpc_secret="s")
            self.assertTrue(mod.maybe_finish_bt_rpc(job))
            self.assertIn("aria2.shutdown", calls)
            self.assertEqual(mod.load("abab0001")["output_paths"], ["/dl/t.bin"])
            calls.clear()
            busy = dict(job, state="running")
            self.assertFalse(mod.maybe_finish_bt_rpc(dict(busy, rpc_port=None)))
        finally:
            srv.shutdown()


    def make_torrent(self, path, payload, announce=b"http://127.0.0.1:9/announce", webseed=None):
        info = b"d6:lengthi%de4:name%d:%s12:piece lengthi16384e6:pieces%d:" % (len(payload), len(os.path.basename(path)), os.path.basename(path).encode(), 20 * ((len(payload) + 16383) // 16384))
        pieces = b"".join(hashlib.sha1(payload[i:i + 16384]).digest() for i in range(0, len(payload), 16384))
        info += pieces + b"e"
        body = b"d8:announce%d:%s" % (len(announce), announce)
        body += b"4:info" + info
        if webseed:
            body += b"8:url-list%d:%s" % (len(webseed), webseed)
        body += b"e"
        with open(path, "wb") as fh:
            fh.write(body)
        return hashlib.sha1(info).hexdigest()

    def test_fallback_sources_verified_by_size_and_infohash(self):
        import http.server, threading
        payload = os.urandom(40000)
        class Srv(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_HEAD(self):
                size = len(payload) if self.path.startswith("/good") else 123
                self.send_response(200); self.send_header("Content-Length", str(size)); self.end_headers()
            do_GET = do_HEAD
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Srv)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d" % srv.server_address[1]
        try:
            mod = load_module(self.home)
            mod.save_config({"fallback_after": "0"})
            job = self.make_job(mod, "fbfb0001", kind="url", source=base + "/good/orig.bin", state="running", started_ts=1.0)
            mod.attach_sources(job, [base + "/good/copy.bin", base + "/bad/other.bin"], None, None)
            acc = mod.verify_sources(job)
            self.assertEqual(acc["mirrors"], [base + "/good/copy.bin"])
            self.assertEqual(acc["rejected"][0]["source"], base + "/bad/other.bin")
            # BT: same-infohash torrent accepted with its trackers and a size-checked web seed; other infohash rejected
            good_t = os.path.join(self.home, "same.torrent"); other_t = os.path.join(self.home, "other.torrent")
            ih = self.make_torrent(good_t, payload, announce=b"http://127.0.0.1:7/announce")
            self.make_torrent(other_t, os.urandom(500))
            bt = self.make_job(mod, "fbfb0002", kind="magnet", source="magnet:?xt=urn:btih:" + ih, state="running", started_ts=1.0)
            mod.attach_sources(bt, [base + "/good/seed.bin", base + "/bad/seed.bin"], [good_t, other_t, "magnet:?xt=urn:btih:" + "0" * 40], None)
            mod.save(bt)
            acc = mod.verify_sources(bt)
            self.assertTrue(acc["torrent"].endswith(".torrent"))
            self.assertEqual(acc["trackers"], ["http://127.0.0.1:7/announce"])
            self.assertEqual(acc["mirrors"], [base + "/good/seed.bin"])
            self.assertEqual(sorted(r["why"] for r in acc["rejected"]), ["infohash differs", "infohash differs", "size 123 != 40000"])
            # trigger: restart into fallback, keep it once active, and privacy cleanup drops the sources
            mod.stop = lambda j, state: mod.save(dict(j, state=state, pid=None))
            self.assertTrue(mod.maybe_source_fallback(mod.load("fbfb0002"), now_ts=10.0))
            rec = mod.load("fbfb0002")
            self.assertEqual((rec["state"], rec["fallback"]["active"], mod.fallback_state(rec)), ("queued", True, "active"))
            self.assertEqual(mod.fallback_inputs(rec)[:3], ["-T", acc["torrent"], base + "/good/seed.bin"])
            mod.save(dict(rec, state="complete", completed_ts=1.0))
            mod.privacy_sweep()
            with open(os.path.join(mod.jdir("fbfb0002"), "job.json")) as fh:
                raw = fh.read()
            self.assertNotIn("127.0.0.1", raw)
            self.assertEqual(os.listdir(mod.jdir("fbfb0002")), ["job.json"])
        finally:
            srv.shutdown()

    def test_fallback_needs_one_source_and_off_switch(self):
        proc = self.run_cli(["add", "https://a.example/1", "https://a.example/2", "--mirror", "https://b.example/1", "--json"])
        self.assertEqual(proc.returncode, 2)
        _, body = self.add("https://a.example/one.bin", extra=["--mirror", "https://b.example/one.bin", "--sha256", "a" * 64])
        self.assertEqual(body["fallback"], "armed")
        self.run_cli(["config", "set", "fallback", "off"])
        status = self.parse(self.run_cli(["status", body["id"], "--json"]))
        self.assertEqual(status["fallback"], "off")
        bad = self.run_cli(["add", "https://www.youtube.com/watch?v=aaaaaaaaaaa", "--mirror", "https://b.example/x", "--json"])
        self.assertNotEqual(bad.returncode, 0)
        src = self.parse(self.run_cli(["sources", body["id"], "--mirror", "https://c.example/one.bin", "--json"]))
        self.assertEqual(src["fallback_sources"]["mirrors"], 2)


    def test_fallback_after_failed_attempt_and_stall_floor(self):
        import http.server, threading
        class Srv(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_HEAD(self):
                self.send_response(200); self.send_header("Content-Length", "5000"); self.end_headers()
            do_GET = do_HEAD
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Srv)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        mirror = "http://127.0.0.1:%d/m.bin" % srv.server_address[1]
        try:
            mod = load_module(self.home)
            mod.save_config({"fallback_after": "0"})
            j = self.make_job(mod, "fbfb0003", kind="url", source="http://127.0.0.1:9/dead.bin", state="retrying",
                              stop_cause="network", next_retry_ts=9e9)
            mod.attach_sources(j, [mirror], None, "b" * 64); mod.save(j)
            self.assertFalse(mod.maybe_source_fallback(mod.load("fbfb0003"), now_ts=5.0))  # outage: auto-resume's job
            mod.save(dict(mod.load("fbfb0003"), stop_cause="error"))
            self.assertTrue(mod.maybe_source_fallback(mod.load("fbfb0003"), now_ts=5.0))
            rec = mod.load("fbfb0003")
            self.assertEqual((rec["state"], rec["next_retry_ts"], rec["fallback"]["reason"]), ("queued", None, "failed"))
            self.assertEqual(rec["fallback"]["mirrors"], [mirror])  # size unknown, accepted because sha256 is set
            run = self.make_job(mod, "fbfb0004", kind="url", source="http://127.0.0.1:9/x.bin", state="running", started_ts=1.0)
            self.assertIsNone(mod.fallback_trigger(run, 10.0))
            self.assertIsNone(mod.fallback_trigger(run, 100.0))  # under the 120 s floor despite fallback_after 0
            self.assertEqual(mod.fallback_trigger(run, 131.0), "stalled")
            # trickling progress (about 5 KiB/s) is still a stall; 10 KiB/s default floor
            slow = self.make_job(mod, "fbfb0005", kind="url", source="http://127.0.0.1:9/y.bin", state="running", started_ts=1.0)
            log = os.path.join(mod.jdir("fbfb0005"), "aria2.log")
            with open(log, "w") as fh: fh.write("[#a1 1.0MiB/30MiB(3%) CN:8 DL:0B]\n")
            self.assertIsNone(mod.fallback_trigger(slow, 0.0))
            with open(log, "a") as fh: fh.write("[#a1 1.6MiB/30MiB(5%) CN:8 DL:5KiB]\n")
            self.assertEqual(mod.fallback_trigger(slow, 125.0), "stalled")
            mod.save_config({"fallback_after": "0", "fallback_min_speed": "1K"})
            self.assertEqual(mod.fallback_min_speed(), 1024)
            self.assertIsNone(mod.fallback_trigger(slow, 125.0))
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
