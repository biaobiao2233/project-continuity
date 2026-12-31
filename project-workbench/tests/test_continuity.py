"""No host writes, credentials, network, or real cloud claims."""
import concurrent.futures
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import continuity as pc


class Adapters(unittest.TestCase):
    def test_memory_scope_and_minimization(self):
        episodes = [
            dict(session_id="a", subject="Project Continuity", memory_stores=[1997]),
            dict(session_id="b", subject="Other project", memory_stores=[1999]),
            dict(session_id="c", subject="Project Continuity", memory_stores=[1996]),
            dict(session_id="d", subject="Project Continuity", summary="token=canary", memory_stores=[1999]),
        ]
        body = {"status": "partial", "results": {"episodes": episodes}}
        with patch.object(pc.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = json.dumps(body)
            data = pc.history("Project Continuity", "resume", Path(__file__))
        self.assertEqual(data["state"], "partial")
        self.assertTrue(data["derived_only"])
        self.assertEqual([v["session"] for v in data["clues"]], ["a"])
        self.assertIn("Project Continuity resume", run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs["env"]["EVEROS_MEMORY_MODE"], "rebuilt")

    def test_no_history_when_unavailable(self):
        with patch.object(pc.subprocess, "run", side_effect=OSError):
            self.assertEqual(pc.history("demo", "why", Path(__file__))["state"], "unavailable")
        with self.assertRaises(ValueError):
            pc.history("demo", "password=not-a-real-secret", Path(__file__))

    def test_tracker_uses_only_bound_numbers(self):
        config = dict(github="sample/demo", active_issue=7, active_pr=None)
        with patch.object(pc.subprocess, "run") as run:
            run.return_value.stdout = json.dumps(dict(number=7, title="Task", state="open", updated_at="now"))
            self.assertEqual(pc.tracker(config)["active_issue"]["state"], "open")
            self.assertEqual(run.call_args.args[0][-1], "repos/sample/demo/issues/7")
            run.side_effect = OSError
            self.assertEqual(pc.tracker(config)["active_issue"]["state"], "unavailable")

    def test_redaction_and_budget(self):
        self.assertEqual(pc.clip("api_key=secret"), "[redacted]")
        packet = dict(project="Demo", git=dict(branch="dev", head="a", changes=0,
                      files=[], fingerprint_complete=True), checkpoint=None, queue=[],
                      handoff=dict(state="found", excerpt="x"*8000))
        self.assertLessEqual(len(pc.brief(packet)), 4200)


@unittest.skipUnless(shutil.which("git"), "needs Git")
class Runtime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.base = Path(cls.tmp.name).resolve()
        cls.root = cls.base / "project space"
        cls.root.mkdir()
        cls.other = cls.base / "other"
        cls.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                       GIT_AUTHOR_NAME="Example", GIT_COMMITTER_NAME="Example",
                       GIT_AUTHOR_EMAIL="a@example.invalid", GIT_COMMITTER_EMAIL="a@example.invalid")
        cls.git("init", "-b", "main")
        (cls.root / "README.md").write_text(
            "# Example\n## Fast Resume\nNext Action: run tests\nAPI_KEY=canary\n## Older\nstale text",
            encoding="utf8")
        cls.git("add", ".")
        cls.git("commit", "-m", "baseline")
        cls.git("switch", "-c", "task/a")
        cls.git("worktree", "add", "-b", "task/b", str(cls.other), "main")

    @classmethod
    def git(cls, *args):
        subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, *args], check=True,
                       env=cls.env, cwd=cls.root, capture_output=True)

    def setUp(self):
        self.state = self.base / self._testMethodName

    def cli(self, *args, root=None, stdin="", code=0):
        result = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(SCRIPTS / "continuity.py"),
                                 "--state", str(self.state), *args],
                                cwd=root or self.root, capture_output=True, input=stdin,
                                encoding="utf8", timeout=20, env=self.env)
        self.assertEqual(result.returncode, code, result.stderr)
        return json.loads(result.stdout) if result.stdout else None

    def event(self, name, root=None):
        return self.cli("hook", stdin=json.dumps(dict(cwd=str(root or self.root),
                        hook_event_name=name, last_assistant_message="private unstructured text")))

    def test_hooks_opt_in_bounded_and_no_transcript(self):
        self.assertEqual(self.event("SessionStart"), {})
        self.assertFalse(self.state.exists())
        self.cli("enable")
        self.assertEqual(self.event("SessionStart", self.other), {})
        start = self.event("SessionStart")["hookSpecificOutput"]
        self.assertEqual(start["hookEventName"], "SessionStart")
        self.assertIn("Next Action: run tests", start["additionalContext"])
        self.assertNotIn("canary", str(start))
        self.assertNotIn("stale text", str(start))
        self.event("PreCompact")
        self.event("Stop")
        self.assertNotIn(b"private unstructured", (self.state / "runtime.sqlite").read_bytes())
        self.cli("disable")
        self.assertEqual(self.event("SessionStart"), {})
        self.assertEqual(self.cli("hook", stdin="{"), {})

    def test_fresh_resume_and_drift(self):
        self.cli("enable")
        f = self.root / "changed.txt"
        self.addCleanup(f.unlink, missing_ok=True)
        f.write_text("first", encoding="utf8")
        args = ["checkpoint", "--result", "candidate", "--next", "复核", "--protect", "No deploy"]
        self.assertTrue(self.cli(*args)["saved"])
        self.assertFalse(self.cli(*args)["saved"])
        self.cli("check", "unit", "--", sys.executable, "-c", "pass")
        self.assertTrue(self.cli("context")["checkpoint"]["check"]["current"])
        f.write_text("later", encoding="utf8")
        card = self.cli("context")["checkpoint"]
        self.assertTrue(card["drift"])
        self.assertFalse(card["check"]["current"])
        self.event("Interrupt")
        s = self.event("SessionStart")["hookSpecificOutput"]["additionalContext"]
        for term in ("复核", "SOURCE_DRIFT", "INTERRUPTED", "No deploy"):
            self.assertIn(term, s)
        self.assertIsNone(self.cli("context", root=self.other)["checkpoint"])

    def test_cards_only_change_at_material_updates(self):
        self.cli("enable")
        self.event("Stop")
        path, = (self.state / "cards").glob("*.md")
        t = path.stat().st_mtime_ns
        self.event("PreCompact")
        self.assertEqual(path.stat().st_mtime_ns, t)
        self.cli("checkpoint", "--result", "unit tested", "--next", "check api")
        self.assertIn("Next Action: check api", path.read_text(encoding="utf8"))
        self.assertNotIn("canary", path.read_text(encoding="utf8"))
        self.assertNotIn("unit tested", (self.root / "README.md").read_text(encoding="utf8"))

    def test_bound_project_handoff_and_local_history_guard(self):
        self.cli("history", "topic", code=2)
        doc = self.base / "external.md"
        doc.write_text("# Title\n## Handoff Card\nNext Action: inspect candidate",
                       encoding="utf8")
        self.cli("enable", "--handoff", str(doc), "--project", "example")
        packet = self.cli("context")
        self.assertEqual(packet["project"], "example")
        self.assertIn("inspect candidate", packet["handoff"]["excerpt"])
        doc.unlink()
        self.assertEqual(self.cli("context")["handoff"]["state"], "unavailable")

    def test_commit_changes_and_other_project_are_distinct(self):
        folder = self.base / "another project"
        folder.mkdir()
        def git(*args):
            subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, *args], cwd=folder,
                           env=self.env, capture_output=True, check=True)
        git("init", "-b", "main")
        git("commit", "--allow-empty", "-m", "init")
        self.cli("enable", root=folder)
        self.event("Stop", folder)
        (folder / "api.txt").write_text("v1", encoding="utf8")
        git("add", "api.txt")
        git("commit", "-m", "api")
        self.event("Stop", folder)
        self.assertEqual(self.cli("context", root=folder)["checkpoint"]["commit_delta"]["paths"], ["api.txt"])
        self.cli("add", "job", "--scope", "api.txt", "--goal", "fix", "--difficulty", "D1", root=folder)
        self.cli("claim", "--capacity", "D1", "--worker", "run", root=folder, code=2)
        git("remote", "add", "origin", "https://example.invalid/other/project.git")
        self.assertEqual(self.event("SessionStart", folder), {})
        self.cli("disable", root=folder)
        self.assertIsNone(self.cli("context", root=folder)["checkpoint"])

    def test_failed_check_and_unsafe_note(self):
        r = self.cli("check", "fail", "--", sys.executable, "-c", "raise SystemExit(3)", code=1)
        self.assertEqual(r["check"]["exit_code"], 3)
        self.cli("checkpoint", "--result", "password=canary", "--next", "next", code=2)
        self.assertNotIn(b"canary", (self.state / "runtime.sqlite").read_bytes())

    def test_generated_hook(self):
        hooks = self.cli("hook-config")["hooks"]
        self.assertEqual(set(hooks), {"SessionStart", "PreCompact", "Stop", "Interrupt"})
        for group in hooks.values():
            self.assertIn("continuity.py", group[0]["hooks"][0]["command"])

    def add(self, task, scope, *more, code=0):
        self.cli("add", task, "--scope", scope, "--goal", "test " + task,
                 "--difficulty", "D2", "--need", "python", *more, code=code)

    def claim(self, name, root=None, code=0, level="D2", skill="python"):
        return self.cli("claim", "--capacity", level, "--worker", name,
                        "--can", skill, root=root, code=code)

    def test_concurrent_claim_exactly_one_winner(self):
        self.add("job", "src")
        def try_claim(pair):
            name, root = pair
            result = subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "continuity.py"),
                                     "--state", str(self.state), "claim", "--worker", name,
                                     "--capacity", "D2", "--can", "python"],
                                    cwd=root, env=self.env, capture_output=True, timeout=15)
            return result.returncode, json.loads(result.stdout)["claimed"]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(try_claim, [("first", self.root), ("second", self.other)]))
        self.assertCountEqual(results, [(0, "job"), (1, None)])

    def test_conflicting_scopes_and_independent_work(self):
        self.add("base", "src", "--scope", "shared:port-3000")
        self.add("nested", "src/ui")
        self.add("db", "other", "--scope", "shared:port-3000")
        self.add("safe", "src2")
        self.assertEqual(self.claim("a")["claimed"], "base")
        same = self.claim("b", code=1)
        self.assertEqual(same["blocked"]["safe"], "WORKTREE_IN_USE")
        for task in ("nested", "db"):
            conflict = self.cli("claim", "--worker", "b", "--capacity", "D2", "--can", "python",
                                "--task", task, root=self.other, code=1)
            self.assertEqual(conflict["blocked"][task], "SCOPE_CONFLICT")
        self.assertEqual(self.claim("b", self.other)["claimed"], "safe")
        self.add("escape", "../folder", code=2)

    def test_exact_task_branch_and_difficulty(self):
        self.add("hard", "tools", "--need", "mesh")
        self.cli("add", "easy", "--difficulty", "D1", "--goal", "docs", "--scope", "docs")
        self.assertEqual(self.claim("writer", level="D1")["claimed"], "easy")
        self.assertEqual(self.cli("tasks")["tasks"][0]["status"], "ready")

    def test_capability_release_resume_and_summary(self):
        self.add("code", "a")
        for kwargs in (dict(level="D1"), dict(skill="docs")):
            self.assertEqual(self.claim("a", code=1, **kwargs)["blocked"]["code"], "CAPABILITY_MISMATCH")
        key = self.claim("a")["lease_key"]
        data = ["code", "--result", "built", "--evidence", "unit#1"]
        self.cli("progress", *data, "--next", "test", stdin=key)
        idle = self.cli("tasks", "--idle-hours", "0")["tasks"][0]
        self.assertEqual(idle["status"], "active")
        self.assertIn("VERIFY_OWNER", idle["attention"])
        self.claim("b", self.other, code=1)
        self.cli("release", *data, "--next", "test", stdin="wrong", code=2)
        self.cli("release", *data, "--next", "test", stdin=key, root=self.other, code=2)
        self.cli("release", *data, "--next", "test", stdin=key)
        result = self.claim("b", self.other)
        self.assertEqual(result["resume_from"], "test")
        self.assertEqual(result["attempt"], 2)
        self.cli("finish", *data, root=self.other, stdin=key, code=2)
        self.cli("finish", *data, root=self.other, stdin=result["lease_key"])
        report = self.cli("tasks")
        self.assertEqual(report["tasks"][0]["status"], "complete")
        self.assertNotIn(key, str(report))
        self.assertNotIn(result["lease_key"], str(report))
        self.assertFalse(report["complete_is_acceptance"])
