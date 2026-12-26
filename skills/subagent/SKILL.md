---
name: subagent
description: Hand work to another agent or model - native subagents, or the claude, grok, codex, agy, opencode, and pi CLIs. Use when the user says "use a subagent", "use subagents", "brug subagents", or names a model - "ask grok", "have codex review this", "get opus to check", "ask pi", "ask gemini", "spørg grok", "spørg gemini", "få codex til at tjekke". Also when a flagship session hands an approved implementation to one smaller capable, trusted agent - "hand this to a smaller model", "have a smaller model implement", "giv det til en mindre model", "lad en mindre model implementere". Not for the default set of reviewers; use validate. Not when this session is already the smaller model.
---

# Subagent

## Which agent

- Honour an explicit CLI request; never replace it with a native subagent.
- No provider or model named: use native subagents. If there are none, ask.
- Provider or model named: use its own CLI below. Use a native subagent only
  if its provider and any requested model are verified and no CLI was requested.
- Never reach Claude, Grok, GPT, or Gemini through OpenCode or OpenRouter
  unless the user says so. At a usage limit, ask whether to use OpenCode and
  wait; never switch providers or models automatically.

CLI routes:

| The user says | CLI | List its models |
| --- | --- | --- |
| claude, fable, opus, sonnet, haiku | `claude` | aliases in `claude --help` under `--model` |
| grok | `grok` | `grok models` |
| codex, gpt | `codex` | no list command: omit `-m` for the default, or pass the id the user names |
| gemini | `agy` | `agy models` (pick a Gemini one; it lists Claude models too) |
| pi | `pi` | `pi --list-models [search]` |
| anything else (glm, deepseek, qwen ...) | `opencode` | `opencode models [provider]` |

Never write a model name from memory. Use the native tool's model list or,
after the permission check below, the CLI command above. Then
pick the matching entry; verify that an alias resolves to the requested model.
If nothing matches, show the closest three and ask.

## Subagents or a workflow

- Subagents: up to about ten different questions, and any job with GPT or
  Gemini, because workflows run only Claude.
- A workflow (Claude Code only): the same job repeated many times, such as one
  agent per lecture, or when a second agent should check every finding.

## Which model

Match the model and reasoning to the task, following the shared rules. When the
route offers no model choice or discovery, use its default unless the user names
a model. When the user names a set of models, run only those. Use only reasoning
settings supported by the selected model and tool. A flagship handing off an
approved implementation picks one smaller model from its own provider's list.
The parent does not edit alongside it. A session already on the smaller model
does not hand off. For reviews, follow [validate](../validate/SKILL.md), keeping
the requested model set. Native reviewers receive its
[prompt](../validate/prompt.txt).

## Native subagents

Pass the task directly to the native tool; no prompt file or CLI is needed. Give
it the goal, paths, constraints, expected output, and a word limit. Use the
tool's supported model and context options. Whether the subagent sees this
conversation depends on the harness and those options; give it any context it
will not get. Put the shared permission rules in the task, because research
agents may not read rule files. For read-only work, use an agent or sandbox you
have verified is read-only; a role name alone is not enough. When the harness
reports which model ran, check it and reject a substitute. Only one agent may
edit at a time, and that includes the parent. Parallel reads are fine. Use
native controls to collect results, send follow-ups, and stop hangs.

- Claude: use restricted research tools; do not enable agent teams. A model
  allowlist can swap in another model. Check the reported identity.
- Codex: children inherit the live parent sandbox. `explorer` alone does not
  make a child read-only. Model and reasoning overrides depend on the tool.
- Grok: `explore` and `plan` omit shell and editing tools. Check which native
  controls the session exposes; do not assume CLI flags apply to native agents.
- OpenCode: children use their own permissions, not a subset of the parent's.
  Use Explore for reads and verify any custom agent's permissions.
- Pi with this repository's `subagent` tool: use it for Pi children and explicit
  CLI requests. It manages waiting, background results, inspection, and stopping.
  One-shot runners do not support steering or continuing a child session.

## External CLIs

Before model discovery or execution, check the session's filesystem and
network permissions. A CLI needs network access and writes to its own logs
and cache, even for a read-only review. If the harness blocks that, report
it and stop that provider. Never work around the sandbox or switch model.

Give the CLI a self-contained task; it does not inherit this conversation.
[run.sh](run.sh) sets the CLI flags and the time limit. It sits next to this
SKILL.md. Set `dir` to the absolute path of the directory this file was loaded
from; never assume the working directory.

    printf '%s\n' "$prompt" | "$dir/run.sh" <cli> [model] [effort]

It reads the task from stdin and prints the answer. For Grok and OpenCode,
it creates and removes a temporary prompt file to support large tasks.
An empty model argument uses the CLI default; OpenCode needs `provider/model`.
Pass the chosen effort explicitly, using only settings the CLI supports.
Omitting effort keeps the CLI default. Report a nonzero exit as unavailable.

Modes go before the CLI name (`--events` is only for the Pi manager):

- No mode flag: read-only. Claude gets file-reading tools; Grok also selects its
  read-only sandbox. Codex selects read-only for sandboxed commands. OpenCode V2
  gets a temporary read-only agent, not Plan. Pi gets read, grep, find, and ls
  without extensions. `agy` is denied file writes, shell commands, and MCP.
- `--review`, used by `validate`: Claude gets an empty tool list. Grok keeps
  its file-reading tools because it treats an empty list as all tools.
  Codex and OpenCode stay as in read-only mode. Pi gets no tools. `agy` is
  also denied reading files and URLs.
- `--edit`: only when the user authorised edits. Uses the CLI's saved permissions.

Every call stops after ten minutes, edits included. The Pi manager handles the
deadline and process group for `--events`; never use that flag as a standalone
runner. The Pi manager does not support `agy`; use `run.sh` without that flag.
Split editing work into tasks that finish well inside that. An edit that
times out may leave partial changes: run `git status` and `git diff`, show the
user what changed, and wait. Never retry or clean up those edits on your own.

Codex and Grok select filesystem sandboxes; tool lists and OpenCode permissions
are not OS sandboxes. Trusted CLI hooks, MCP servers, and saved permissions need
separate checks; the Codex command sandbox does not confine remote tools.
Editing scope is an instruction, not filesystem enforcement. Native delegation
is disabled where supported; no command can stop arbitrary shell code from
starting another program. `agy`'s helper agents can't be turned off, but get
the same limits. Never claim stronger isolation than the route
provides. OpenCode V2 uses `provider/model#variant` and a private server so
stopping the owned process also stops its task. If `OPENCODE_CONFIG_CONTENT` is
already set, stop and say so; never overwrite it silently. If a flag is
rejected, check the CLI's `--help` and report the mismatch.

- Run independent read-only subagents in parallel, and do steps that must happen
  in order yourself.
- Start all independent agents in one message and collect every result before
  you answer. In T3 Code, other providers' models go through `delegate_task`:
  put those calls first, with `mode: "async"`, then the native agents. Never
  use `mode: "wait"` when you start more than one agent, because each call
  blocks the next. Async results wake you when they finish. Elsewhere, run in
  the background only when the user asks.
  In Pi, finished background jobs reach the parent only when it is idle, outside
  user dialogs.
- Subagents never start subagents, except [council](../validate/SKILL.md)
  members, which may start research workers.
- Report a subagent that times out as unavailable. Do not retry it silently.
- Check the results against the code before using them, and say which model
  did what.
