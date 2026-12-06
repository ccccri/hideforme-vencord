# CLAUDE.md

Claude Code entry point. The shared rules for all agents (Claude Code and OpenCode) are in
`AGENTS.md`; the shared project memory is in `team/`. Follow them exactly.

@AGENTS.md
@team/STATUS.md

## Claude Code specifics

- Begin each turn with `python3 tools/handoff.py start --agent claude` and end it with
  `python3 tools/handoff.py end --agent claude` (see AGENTS.md section 1-2).
- Claude's private memory for this project only points to this repository. Write project knowledge in
  `team/`, never only in private memory.
- Commit trailer: the one your harness asks for; the handoff tool prints the generic form.
- Language: chat in Italian; the repository in English unless this project says otherwise (AGENTS.md section 3).
