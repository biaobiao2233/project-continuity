"""Local execution claims. The tracker remains authoritative for project acceptance."""
from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import time


SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    repo TEXT NOT NULL, task TEXT NOT NULL, goal TEXT NOT NULL,
    difficulty INTEGER NOT NULL, skills TEXT NOT NULL, scope TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ready', worker TEXT, token_hash TEXT,
    tree TEXT, branch TEXT, head TEXT, touched INTEGER NOT NULL,
    step TEXT, outcome TEXT, evidence TEXT, attempt INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(repo,task)
);
"""


def label(s):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", s or ""):
        raise ValueError("Use a short task, worker or capability identifier")
    return s


def paths(root, declarations):
    """Resolve real paths inside this tree, compare logical paths across worktrees."""
    result = set()
    for value in declarations:
        raw = value.replace("\\", "/")
        if raw.startswith("shared:"):
            result.add("shared:" + label(raw[7:]).casefold())
            continue
        if (not raw or raw.startswith("/") or ":" in raw or ".." in raw.split("/")
                or any(c in raw for c in "*?[]\n\r\0")):
            raise ValueError("Expected repo-relative paths or shared:NAME")
        suffix = (root / raw).resolve().relative_to(root)
        if any(part.casefold() == ".git" or part.endswith((" ", ".")) for part in suffix.parts):
            raise ValueError("Invalid resource path")
        result.add("code:/" + ("" if suffix == Path(".") else suffix.as_posix().casefold()))
    if not result:
        raise ValueError("An explicit write scope is required")
    return sorted(result)


def overlap(left, right):
    for x in left:
        for y in right:
            if x == y or x.startswith(y.rstrip("/") + "/") or y.startswith(x.rstrip("/") + "/"):
                return True
    return False


def public(row, now, idle_hours):
    data = {k: row[k] for k in ("task", "goal", "status", "worker", "branch", "head",
                               "attempt", "step", "outcome", "evidence", "touched")}
    data.update(difficulty="D" + str(row["difficulty"]),
                requires=json.loads(row["skills"]), scope=json.loads(row["scope"]))
    if row["status"] == "active" and now - row["touched"] >= idle_hours * 3600:
        data["attention"] = "NO_RECENT_CHECKPOINT_VERIFY_OWNER"
    return data


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def run(db, repo, root, snapshot, args, clean):
    """All claim decisions and updates run in one BEGIN IMMEDIATE transaction."""
    now = int(time.time())
    tree = str(root)
    branch, head = snapshot["branch"], snapshot["head"]
    if args.action == "tasks":
        rows = db.execute("SELECT * FROM tasks WHERE repo=? ORDER BY rowid", (repo,))
        tasks = [public(row, now, args.idle_hours) for row in rows]
        summary = {state: sum(t["status"] == state for t in tasks)
                   for state in ("ready", "active", "released", "complete")}
        summary["attention"] = sum("attention" in t for t in tasks)
        return {"tasks": tasks, "summary": summary, "complete_is_acceptance": False}
    if args.action == "add":
        skills = sorted(set(label(s) for s in args.need))
        db.execute("""INSERT INTO tasks(repo,task,goal,difficulty,skills,scope,touched)
                      VALUES(?,?,?,?,?,?,?)""",
                   (repo, label(args.task), clean(args.goal), int(args.difficulty[1]),
                    json.dumps(skills), json.dumps(paths(root, args.scope)), now))
        return {"queued": args.task}

    if args.action == "claim":
        worker = label(args.worker)
        if not branch or not head:
            raise ValueError("Use a named task branch with a commit")
        if branch.casefold() in {"master", "main", snapshot.get("default_branch", "").casefold()}:
            raise ValueError("Use an isolated task branch, not the integration branch")
        active = list(db.execute("SELECT * FROM tasks WHERE status='active'"))
        waiting = db.execute("""SELECT * FROM tasks WHERE repo=? AND status IN ('ready','released')
                                ORDER BY difficulty DESC, rowid""", (repo,))
        offered = set(label(s) for s in args.can)
        blocked = {}
        for row in waiting:
            task = row["task"]
            if args.task and task != args.task:
                continue
            if row["difficulty"] > int(args.capacity[1]) or not set(json.loads(row["skills"])) <= offered:
                blocked[task] = "CAPABILITY_MISMATCH"
                continue
            requested = json.loads(row["scope"])
            for peer in active:
                same = peer["repo"] == repo
                if same and (peer["tree"] == tree or peer["branch"] == branch):
                    blocked[task] = "WORKTREE_IN_USE"
                    break
                # Named shared resources (ports, datasets, etc.) span repositories.
                other = json.loads(peer["scope"])
                if overlap(requested, [s for s in other if same or s.startswith("shared:")]):
                    blocked[task] = "SCOPE_CONFLICT"
                    break
            if task in blocked:
                continue
            token = secrets.token_urlsafe(32)
            db.execute("""UPDATE tasks SET status='active', worker=?, token_hash=?, tree=?,
                        branch=?, head=?, touched=?, attempt=attempt+1 WHERE repo=? AND task=?""",
                       (worker, digest(token), tree, branch, head, now, repo, task))
            return {"claimed": task, "worker": worker, "lease_key": token,
                    "scope": requested, "goal": row["goal"], "resume_from": row["step"],
                    "prior_evidence": row["evidence"], "prior_head": row["head"],
                    "prior_outcome": row["outcome"], "attempt": row["attempt"] + 1}
        return {"claimed": None, "blocked": blocked}

    row = db.execute("SELECT * FROM tasks WHERE repo=? AND task=?", (repo, label(args.task))).fetchone()
    if not row or row["status"] != "active":
        raise ValueError("No active claim")
    if (row["tree"] != tree or row["branch"] != branch
            or not hmac.compare_digest(row["token_hash"], digest(args.key))):
        raise ValueError("OWNERSHIP_UNCERTAIN")
    status = {"progress": "active", "release": "released", "finish": "complete"}[args.action]
    step = clean(args.next) if status != "complete" else None
    db.execute("""UPDATE tasks SET status=?, touched=?, step=?, outcome=?, evidence=?,
                head=?, token_hash=? WHERE repo=? AND task=?""",
               (status, now, step, clean(args.result), clean(args.evidence), head,
                row["token_hash"] if status == "active" else None, repo, args.task))
    return {"task": args.task, "status": status, "step": step, "head": head,
            "complete_is_acceptance": False}
