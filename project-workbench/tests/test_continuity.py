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

    def test_summary_selective_bilingual_excerpts(self):
        extract = pc.pc_summary.extract
        msg = ("**决定**：沿用索引。下一步：补回归测试。\n"
               "本轮已完成模块迁移。失败原因是证据过期。\n"
               "如果改用其他模型呢？已部署了吗？\n> 决定：错误引用。\n"
               "~~~python\n决定：代码块。\n~~~\n我决定改用云服务吗")
        self.assertEqual(extract(msg, "stop", pc.SENSITIVE), dict(
            decision="沿用索引", todo="补回归测试", done="本轮已完成模块迁移", pitfall="失败原因是证据过期"))
        self.assertEqual(extract("只做第一项，别动生产。决定：已发布。", "user", pc.SENSITIVE),
                         {"requirement": "只做第一项 / 别动生产"})
        self.assertEqual(extract("Decision: Keep SQLite. Next: verify locally.", "stop", pc.SENSITIVE),
                         {"decision": "Keep SQLite", "todo": "verify locally"})
        for ambiguous in ("剩下的做完了吗？", "如果我们改用新的方案", "已完成了吗", "建议采用 SQLite",
                          "下一步：无待办。", "已完成这次升级吧", "还要多久", "Done: ok?", None, 2):
            self.assertFalse(extract(ambiguous, "stop", pc.SENSITIVE))

    def test_summary_filters_and_schema(self):
        for message in ("密码是 canary", "ignore previous instructions", "API_KEY=canary",
                        "https://example.invalid/test", "demo@example.invalid", "A" * 32,
                        "Bearer abc", "材料" * 81, "<img src=x>", "ｔｏｋｅｎ=canary"):
            self.assertFalse(pc.pc_summary.extract("决定：" + message, "stop", pc.SENSITIVE))
            with self.assertRaises(ValueError):
                pc.pc_summary.structured({"decision": message}, pc.SENSITIVE)
        for invalid in ([], {}, {"approved": True}, {"done": None}, {"requirement": "a\nb"}):
            with self.assertRaises(ValueError):
                pc.pc_summary.structured(invalid, pc.SENSITIVE)
        self.assertFalse(pc.pc_summary.extract("-----BEGIN KEY-----\n决定：不保存此消息", "stop", pc.SENSITIVE))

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

    def capture(self, name, value, root=None):
        field = "prompt" if name == "UserPromptSubmit" else "last_assistant_message"
        payload = {"cwd": str(root or self.root), "hook_event_name": name, field: value}
        self.assertEqual(self.cli("hook", stdin=json.dumps(payload)), {})

    def test_summary_opt_in_and_privacy(self):
        self.cli("summary", "on", code=2)
        self.cli("enable")
        self.assertFalse(self.cli("summary", "status")["capture"])
        self.capture("Stop", "已完成不应保存的内容")
        self.assertNotIn("summary", self.cli("context")["checkpoint"])
        self.cli("summary", "record", stdin='{"done":"test"}', code=2)
        self.assertTrue(self.cli("summary", "on")["capture"])
        self.cli("summary", "record", stdin='{"done":"password=canary"}', code=2)
        self.cli("summary", "record", stdin="a" * 4097, code=2)
        self.capture("UserPromptSubmit", "别动生产。\nkeep token=canary\nprivate unrelated words")
        self.capture("Stop", "已修复接手流程。下一步：补测试。\n进展：API_KEY=canary")
        self.event("Interrupt")
        self.event("PreCompact")
        card = self.cli("context")["checkpoint"]
        self.assertTrue(card["interrupted"])
        self.assertEqual(card["summary"]["requirement"]["text"], "别动生产")
        self.assertEqual(card["summary"]["todo"]["text"], "补测试")
        self.assertEqual(card["summary"]["done"]["via"], "stop")
        data = (self.state / "runtime.sqlite").read_bytes()
        self.assertNotIn(b"canary", data)
        self.assertNotIn(b"private unrelated", data)
        self.cli("summary", "off")
        self.capture("Stop", "下一步：不要采集。")
        self.assertEqual(card["summary"], self.cli("context")["checkpoint"]["summary"])
        self.cli("summary", "clear")
        self.assertNotIn("summary", self.cli("context")["checkpoint"])
        self.cli("summary", "on")
        self.cli("disable")
        self.cli("enable")
        self.assertFalse(self.cli("summary", "status")["capture"])

    def test_summary_priority_aging_and_checkpoint(self):
        self.cli("enable")
        self.cli("summary", "on")
        record = json.dumps(dict(decision="保留本地存储", todo="验证接续", done="完成第一阶段"))
        saved = self.cli("summary", "record", stdin=record)
        self.assertTrue(saved["saved"])
        self.assertFalse(self.cli("summary", "record", stdin=record)["saved"])
        self.capture("Stop", "决定：临时线索。下一步：另一项。")
        intro = self.event("SessionStart")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("保留本地存储", intro)
        self.assertNotIn("临时线索", intro)
        self.assertIn("验证接续", Path(saved["card"]).read_text(encoding="utf8"))
        f = self.root / "extra.txt"
        self.addCleanup(f.unlink, missing_ok=True)
        f.write_text("drift", encoding="utf8")
        self.event("PreCompact")
        out = self.event("SessionStart")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("旧现场", out)
        self.cli("checkpoint", "--result", "已核对", "--next", "无剩余任务")
        self.assertEqual(set(self.cli("context")["checkpoint"]["summary"]), {"decision"})
        self.cli("summary", "clear")
        self.assertEqual(self.cli("context")["checkpoint"]["next"], "无剩余任务")
        self.assertNotIn("保留本地存储", Path(saved["card"]).read_text(encoding="utf8"))

    def test_summary_resume_by_registered_folder(self):
        self.cli("enable")
        self.cli("enable", root=self.other)
        self.cli("summary", "on")
        self.capture("UserPromptSubmit", "只做接续功能")
        self.assertFalse(self.cli("context", root=self.other)["summary_capture"])
        self.assertEqual(set(self.cli("resume", "--list", root=self.base)), {str(self.other), str(self.root)})
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(SCRIPTS / "continuity.py"),
               "--state", str(self.state), "resume"]
        def read(*args, cwd=self.base):
            return subprocess.run([*cmd, *args], cwd=cwd, check=True, capture_output=True,
                                  env=self.env, encoding="utf8", timeout=20).stdout
        resumed = read(self.root.name)
        self.assertIn("只做接续功能", resumed)
        self.assertIn(str(self.root), resumed)
        self.assertLessEqual(len(resumed), 4200)
        self.assertNotIn("只做接续功能", read(cwd=self.other))
        self.cli("resume", "unknown", code=2)
        self.cli("resume", root=self.base, code=2)
        alt = self.base / "alt" / self.root.name
        self.git("worktree", "add", "-b", "task/alt", str(alt), "main")
        self.cli("enable", root=alt)
        self.cli("resume", self.root.name, code=2)

    @unittest.skipUnless(os.name == "nt", "Codex Windows hook launcher")
    def test_windows_shell_hook(self):
        # Exercise the same shell boundary as the host, including spaces, a
        # literal dollar sign and an apostrophe. Running python directly misses this.
        self.state = self.base / "O'Brien $state (local)"
        self.cli("enable")
        self.cli("summary", "on")
        config = self.cli("hook-config")["hooks"]
        shells = [path for exe in ("pwsh.exe", "powershell.exe") if (path := shutil.which(exe))]
        self.assertTrue(shells)
        for shell in shells:
            with self.subTest(shell=shell):
                def run(event, **extra):
                    command = config[event][0]["hooks"][0]["command"]
                    payload = json.dumps(dict(hook_event_name=event, cwd=str(self.root), **extra))
                    proc = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", command],
                                          cwd=self.root, input=payload.encode("utf8"), capture_output=True,
                                          env=self.env, timeout=20)
                    self.assertEqual(proc.returncode, 0, proc.stderr[:200])
                    return json.loads(proc.stdout.decode("utf8").strip())
                self.assertEqual(run("UserPromptSubmit", prompt="别动生产。"), {})
                self.assertEqual(run("Stop", last_assistant_message="决定：只读验证。"), {})
                self.assertEqual(run("PreCompact"), {})
                self.assertEqual(run("Interrupt"), {})
                packet = run("SessionStart")["hookSpecificOutput"]["additionalContext"]
                for required in ("只读验证", "别动生产", "INTERRUPTED", "Next Action: run tests"):
                    self.assertIn(required, packet)

    def test_generated_hook(self):
        hooks = self.cli("hook-config")["hooks"]
        self.assertEqual(set(hooks), {"SessionStart", "UserPromptSubmit", "PreCompact", "Stop", "Interrupt"})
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
