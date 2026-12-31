# Project Workbench v2 candidate

Version: **2.0.0-rc.4** plus an unreleased local runtime.

The [local runtime guide](references/local-runtime.md) covers opt-in context, read-only historical lookup, generated handoffs and transactional task claims across Git worktrees. Run `python -I -B -X utf8 project-workbench/scripts/continuity.py context --brief` from a checkout for an initial observation. The older snapshot checker remains independent.

rc.4 makes Project Workbench a smaller cross-agent control plane:

- Fast Resume by default; Deep Recovery only when needed.
- GitHub-first durable ledger.
- Compact Handoff as an index, not a duplicate database.
- Lightweight Cloud Queue + CLAIM protocol.
- Explicit branch/worktree isolation for concurrent writable tasks.
- One canonical Skill shared by every agent.
- Host/runtime differences moved to global guidance.

Canonical local authority:

`~/.agents/skills/project-workbench`

Active references: `fast-resume.md`, `project-continuity.md`, `github.md`, `cloud-queue.md`, `git-worktrees.md`, `everos.md`, `workflows.md`, `agent-setup.md`.

Older rc.3 checker/install assets remain for historical compatibility but are no longer required to understand the core workflow.

File presence, Skill discovery, and correct receiver behavior remain separate gates. The rc.3 50-test result does not automatically certify the changed rc.4 Skill.

Queue rules added in this tree without a version bump: `D1`/`D2`/`D3` effort tags (separate from L0-L3 risk), advisory capability self-selection, and replaceable coordinator/worker takeover. The earliest valid CLAIM wins. `Coordinator hosts` is per-project configuration. These rules are not a fresh-receiver acceptance claim.
