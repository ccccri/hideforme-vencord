# team/ — shared project memory

Claude Code and OpenCode take turns on this project: the owner sends the next request to one or the other. Neither can see the other's chat or
private memory, so **this folder is the memory of the project**. The rules are in `../AGENTS.md`.

| File | Purpose | When to update |
| --- | --- | --- |
| `STATUS.md` | Where the project stands, next step, task list (T-NN), unverified assumptions, risks. **Short**: loaded in every session | Every turn |
| `LOG.md` | Journal of agent turns, newest first: request, done, verified, open, next | Every turn (new entry at the top) |
| `DECISIONS.md` | Settled decisions (D-NNN) with reasons; the owner's are marked | When you or the owner decide something |
| `CONTEXT.md` | The owner, machines and access, words, references | When you learn something durable |
| `KNOWLEDGE.md` | Technical lessons, recipes and traps | When something cost you time, or turned out wrong |
| `ARCHITECTURE.md` | The code map | When code layout or behaviour changes |
| `USER_STEPS.md` | Plain steps only the owner can do | When a step changes |
| `handoff.json` | Optional settings of `tools/handoff.py` (test command, secret patterns, size limit) | Rarely |

The turn:

```sh
python3 tools/handoff.py start --agent <claude|opencode>   # status, last log entry, commits and changes since it; takes the lock
# ... work in small steps, committing as you go ...
python3 tools/handoff.py end   --agent <claude|opencode>   # tests, log and status check, secret scan; releases the lock
```

If a turn ended without `end`, the next `start` says so and refuses until `--force`, after looking at `git status` and `git diff`: the unfinished work
is somebody's; keep it, finish or park it, and say so in the log entry.

Write what is true with its evidence ("tried: ..." beats "works"), name the next command, keep IDs (`T-NN`, `D-NNN`) in log entries and commit messages,
never write a secret (a line that must mention one on purpose carries the word `team-allow-secret`).
