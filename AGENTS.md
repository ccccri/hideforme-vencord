# AGENTS.md — HideForMe (Vencord)

This file is the shared instruction manual for **every AI agent** working on this repository.
Two agents work on HideForMe (Vencord) as a team, **taking turns** on the owner's requests:

- **Claude Code** (reads `CLAUDE.md`, which imports this file)
- **OpenCode** (reads this file directly, plus the files listed in `opencode.json`)

Everything an agent needs to know lives **inside this repository**. Agent-private memories (Claude's `~/.claude/...`, OpenCode's session history)
are not shared, so never rely on them alone: if something matters for the project, write it in `team/`.

---

## 1. Start here (every session, before touching anything)

```sh
python3 tools/handoff.py start --agent <claude|opencode>
```

It prints the status, the last handoff note, the commits made since that note and any uncommitted changes, and marks you as the active agent. Then read, in this order:

1. `team/STATUS.md` — where the project is, the task list (T-NN), what is next, what is unverified.
2. The top entry of `team/LOG.md` — what the previous agent did and left for you.
3. `team/DECISIONS.md` — settled decisions (D-NNN). Do not reopen them without a new reason; supersede, do not edit.
4. `team/CONTEXT.md` — the owner, machines and access, words, references.
5. `team/KNOWLEDGE.md` and `team/ARCHITECTURE.md` — what is known, what went wrong before, and where things live. Read the parts you are going to touch.
6. `team/USER_STEPS.md` — what only the owner can do.

If `start` warns that the other agent is still active or left uncommitted work, **stop and tell the owner** instead of overwriting it.

## 2. Finish here (every session, before answering for the last time)

1. Run the tests (see §7); they must pass.
2. Update `team/STATUS.md` (task list, next step, unverified, **Last updated**). Keep it short: it is loaded into every session of both agents.
3. Add a new entry **at the top** of `team/LOG.md` (template inside). Say exactly what was *tried for real*, what was only *tested*, *read* or *not verified*.
4. Add decisions to `team/DECISIONS.md`, lessons to `team/KNOWLEDGE.md`, durable facts to `team/CONTEXT.md`.
5. Run `python3 tools/handoff.py end --agent <claude|opencode>`; it runs the tests, checks the log and the status, scans for secrets and releases the lock.
6. Commit (see §6).

A turn is not finished until the log entry is written: the other agent cannot ask you questions. If you must stop in the middle, still write the entry
("unfinished", what state the files are in, the next command to run).

## 3. Language rules (from the owner)

- **Chat with the owner: Italian.**
- **The repository is English** (code, comments, commit messages, docs, `team/` files) unless this section says otherwise for this project.
- Refer to the owner as "the owner" or "they": no pronoun was ever given.

## 4. What the project is

Plugin Vencord HideForMe: nasconde messaggi o svuota una chat solo per te.

(Fill in: what it does, for whom, the stack, where it runs, what must never change.)

## 5. Repository map

(Fill in a short table; the full map goes in `team/ARCHITECTURE.md`.)

| Path | What |
| --- | --- |
| `AGENTS.md`, `CLAUDE.md`, `opencode.json` | Agent rules, Claude Code entry point, OpenCode config (auto-loads `team/STATUS.md`) |
| `team/` | **Shared project memory** |
| `tools/handoff.py` | Session start/end helper |

## 6. Working rules

- **One agent at a time.** The owner alternates requests between agents. Do what the request asks plus the bookkeeping in §2; leave other ideas as tasks in `team/STATUS.md`.
- **Done means checked.** Re-check what you finish, repeat the test, look for the bug you did not think of, and say honestly what was tried for real and what was not.
- **No secrets, ever** (passwords, tokens, keys, private addresses, personal data) in the repository, logs or notes. `handoff.py end` scans for the usual patterns; it does not replace care.
  The owner enters secrets themself. Never create or change accounts, spend money, or do anything outward-facing without the owner's yes in chat.
- **Tests first-class**: a behaviour change needs a test. Keep tests runnable without network or special hardware where possible.
- **Commits**: small, English, imperative subject, task id when there is one (`... (T-03)`), ending with a trailer naming the agent and model
  (`Co-Authored-By: Claude (<model>) <noreply@anthropic.com>` or `Co-Authored-By: OpenCode (<model>) <noreply@opencode.ai>`).
  Use `git add` for the files you mean. Push only as this project allows (fill in). Never rewrite pushed history.
- **When docs and code disagree, fix the docs** in the same turn.
- **Splitting work to spend less** (the owner uses two agents partly to save credits): the owner decides who gets which request. To make the cheaper agent useful,
  mark mechanical or well-specified tasks `[opencode-ok]` in `team/STATUS.md` with goal, files, how to verify and what not to touch; leave design, hard debugging and review
  of risky changes to whichever agent the owner trusts for them. Never leave a task half-described: the other agent cannot ask you.

## 7. Commands

```sh
(fill in: how to run the tests, build, run)           # tests: also set "test_command" in team/handoff.json if not `python3 -m unittest discover -s tests`
python3 tools/handoff.py start --agent claude          # begin a turn
python3 tools/handoff.py end   --agent claude          # end a turn (checks + unlock)
python3 tools/handoff.py status                        # read-only summary
```

## 8. Code conventions

(Fill in what a newcomer would otherwise get wrong.)
