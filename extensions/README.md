# Pi extensions

Install with the [repository instructions](../README.md), then restart Pi or
run `/reload`. To try an extension without installing:

```sh
pi -e ./extensions/footer.ts
```

Change the filename or repeat `-e` to load more extensions. Do not load the same
extension both from the install and with `-e`. Use Pi's interactive terminal for
the UI features. Include [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES), with source
and licence credits, when copying or distributing `fast.ts` or `question.ts`;
the installer does not link it.

## Fast mode

`/fast` turns fast mode on or off and remembers the choice across projects and
restarts. Use `/fast on`, `off`, or `status` to set or inspect it. Default: off.
It requests priority processing for `openai-codex` models without changing
reasoning.

OpenAI may reject or downgrade priority and charge extra usage; Pi's cost estimate
may miss it. Use only one service-tier extension.

## Compact footer

For `openai-codex` models:

```text
ai-workflow (main) · context 20.5%/272k · ⏱ 1m23s       gpt-6.1-sol · high · fast
```

The clock includes tool calls, retries, in-run summarisation, and time spent
waiting for your answers. It freezes when Pi finishes or stops, resets for the
next prompt, and clears on session changes or reload. Background jobs keep their
own timers. `fast` shows when fast mode is on. The context figure keeps Pi's
warning colours and capacity. Narrow terminals use two rows. Token totals and
cost remain in `/session`. Other providers keep Pi's default footer. Use only
one custom footer extension.

## Image previews

Paste with Pi's clipboard shortcut (normally Ctrl+V). Pi shows `[image #1]`
labels but receives original paths. Move the input cursor inside a label or just
after it to show that image's thumbnail above the prompt. Elsewhere, no preview
appears; mouse hover does not select images. Undo and restored drafts keep attachments.

PNG, JPEG, GIF, and WebP work. Pi's image settings apply; in unsupported
terminals, and for unreadable, invalid, or oversized images, you see the
filename instead. Image files are never changed. If another extension already
replaces Pi's editor, this one does not take over.

## Web

`web_search` accepts up to three `queries` and returns source links plus a
model-generated summary, with a separate request per query. Set `provider` to
`codex` or `claude`; without it, Codex is used when a Codex model is selected,
otherwise Claude. Codex uses your selected model and Pi login at minimal
reasoning and counts toward Pi's session totals. Claude runs the `claude` CLI
with Haiku, WebSearch only, in safe mode, with `ANTHROPIC_API_KEY` and
`ANTHROPIC_AUTH_TOKEN` removed, so searches use your Claude subscription, never
API billing. Only send public search terms, not private code or chat.

`web_read` accepts up to three `urls`. GitHub source links return raw text;
other pages open in a fresh Brave through agent-browser, which returns Markdown
locally. Each call gets a throwaway profile, and Brave reaches the web only
through a local proxy that refuses private addresses, redirects included.
Use `offset` and `limit` for longer pages. Each result is bounded to 12 KB,
with a 2 MiB reader limit, a 30-second reading deadline and a 60-second search
deadline. Private-network access and credential URLs are blocked. Neither tool
retries or switches providers. Pages remain untrusted data.

Codex search requires a Codex model on the official endpoint; Claude search
requires Claude Code signed in with a subscription. Once SearXNG runs in the
homelab, switch the search backends to it, but keep local page reading and the
tool names. SearXNG is not set up yet.

## Question

The agent calls `question`; you choose from 2–4 options or type an answer. When
the agent asks several questions in a row, choose **Back** or press Shift+Tab to
go back to an earlier one. Use your selection keys (default ↑/↓, Enter, Esc).
Esc leaves the answer editor; Esc in choices cancels the whole call without
submitting partial answers.

Use your paging keys to scroll long lists of choices. In fullscreen mode, use
Shift+PageUp/PageDown. Pi restores your chat draft when the dialog closes.

## Notify

`/notify` toggles alerts for this runtime; `/notify on`, `off`, and `test` also
work. Default: on. You get an alert when the agent finishes, or when a question,
a commit, or a subagent's edit needs your approval. Child agents never alert. An
alert shows the repository and status, never chat text.

Supports Ghostty, WezTerm, Kitty, and iTerm2. No alerts are sent while the
terminal reports that you are looking at it; before its first focus report,
alerts can still appear. `/notify test` alerts even when you are looking or
alerts are off. Test in your terminal that alerts arrive and that clicking one
brings you back.

## Git

### Commit

Use `/commit [message guidance]` or ask to commit. If you have staged changes,
only those are committed. With nothing staged, choose Everything, Pick files, or
Cancel. Space selects whole files in the picker; Enter continues. Nothing is
staged until you approve.

One screen shows the editable message, scope, push destination, and earlier unpushed
commits. Use ↑/↓ or Tab to choose controls and Enter to select. Edit message opens
an inline editor: Enter adds a line; Tab returns to controls. Expand files, diff,
or warnings in place; Shift+PageUp/PageDown scrolls details. Regenerate asks the
current model for another message.

Choose Commit & push, Commit only, or Cancel (the default). Git's push
destination is prefilled when unambiguous; Destination lets you choose another.
With nothing to commit, the screen offers Push for commits you have not pushed
yet. Esc cancels at any point, also while the message is being drafted.
Cancelling leaves staging and working files as they were. If new commits on the
remote block the push, the screen explains whether history is missing or
branches have diverged. **Commit, then preview pull** saves the approved commit
and opens `/pull`'s preview; it does not approve integration or push. Pull
source and push destination can differ.

If something looks like a secret, you see a warning with the value masked and
must approve it explicitly; flagged content is never sent to the model or shown
in the diff. The guard does not catch all secrets. If the repository or remote
changes after you approve, you must approve again. Hooks and signing stay
enabled. If something fails, staging and local commits stay as they are, with no
retry or rollback; check the history after an interrupted operation. Detached
HEAD and active Git operations need manual handling.

### Pull

Use `/pull [guidance]` or ask to pull. Pi downloads history and simulates integration
in a temporary repository, then the current model explains incoming changes.
Choose a source if no upstream exists. Review commits, changed files, and diff;
↑/↓ or Tab selects controls, and Shift+PageUp/PageDown scrolls details. Cancel is
the default and leaves your repository unchanged.

If your branch is only behind, pull fast-forwards it; otherwise it prefers
rebase, which changes local commit IDs. On conflicts, choose **Propose fixes**
to get a diff that resolves them. **Apply proposal in preview** changes only the
temporary repository. Review the completed result before approving real
integration. A clean simulation is not a passing test. A fast-forward can leave
unrelated uncommitted edits and staging as they are; edits to the same files
block integration. Rebase requires a clean working tree. Pi protects ignored
files and never stashes or commits pending work for a pull. After integration,
**Push preview** requires a separate push approval.

Known shared commits, rewritten remote history, local merge commits, shallow
repositories, and sparse checkouts need manual handling. Custom merge drivers
and checkout filters on affected paths need manual handling. Unrelated global
filter configuration does not block pulling. Pi disables custom drivers and
filters in the temporary preview. Index flags that hide file changes
(`assume-unchanged` or `skip-worktree`) also block integration. The check for
shared commits only uses remote refs known locally, so it cannot prove that a
commit was never shared. Binary, symlink, oversized, and sensitive conflicts
need manual resolution; flagged contents stay out of the model. Real hooks and
signing remain enabled. Unexpected conflicts or hook changes stop the pull, with
no retry or rollback; inspect any active rebase before continuing. Aborting
after integration starts may leave partial work; it does not undo the pull or a
saved commit.

## Subagents

Ask in plain words: "use two subagents to search" or "ask Grok in the
background". A foreground job makes Pi wait. A background job runs only when you
ask for one, and its results arrive when Pi is idle and no dialog is open. Up to
four jobs can run. CLI costs are separate from Pi's usage.

`/subagents` opens jobs and results. Enter opens a result, `t` switches between
the task and its output, and `s` asks to stop a running job. Esc closes the
view; closing does not stop jobs. Use ←/→ for pages and Shift+PageUp/PageDown
for long views. Direct controls: `/subagents inspect|wait|stop <id>`.

Before a subagent edits, you confirm its task and paths. Only one editing
subagent runs at a time; while it runs, Pi blocks the parent's other tools
except reads, questions, and subagent controls. The allowed paths are
instructions, not a filesystem sandbox. Check partial edits after stopping.
Foreground cancellation stops children. Session changes, tree navigation,
reload, and shutdown stop owned processes; if cleanup fails, editing stays
blocked. Saved jobs do not resume, and you can stop a run but not steer or
continue it.

Requires POSIX process groups, Bash, and `ps`; the editing guard does not cover
other agent sessions. Keep the repository layout, because the extension needs
[the launcher](../skills/subagent/run.sh).

## Ideas

| Idea | Purpose | Starting point |
| --- | --- | --- |
| Message queue | View, edit, remove, and reorder queued prompts. Pi already has steering and follow-up queues. | [Pi's queue controls](https://github.com/earendil-works/pi/blob/v1.0.3/packages/coding-agent/docs/usage.md#change-direction) |
| Bookmark | Label points in the conversation tree. | [Pi example](https://github.com/earendil-works/pi/blob/v1.0.3/packages/coding-agent/examples/extensions/bookmark.ts) |
| Handoff | Review a summary before starting a fresh session. | [Pi example](https://github.com/earendil-works/pi/blob/v1.0.3/packages/coding-agent/examples/extensions/handoff.ts) |
| GitHub issues | Complete issue references in prompts. | [Pi example](https://github.com/earendil-works/pi/blob/v1.0.3/packages/coding-agent/examples/extensions/github-issue-autocomplete.ts) |
| Permission gate | Confirm dangerous commands; not a filesystem sandbox. | [Pi example](https://github.com/earendil-works/pi/blob/v1.0.3/packages/coding-agent/examples/extensions/permission-gate.ts) |
| Presets | Switch model, tools, reasoning, and instructions together. | [Pi example](https://github.com/earendil-works/pi/blob/v1.0.3/packages/coding-agent/examples/extensions/preset.ts) |
| Plan mode | Read-only exploration and progress tracking. | [Pi example](https://github.com/earendil-works/pi/tree/v1.0.3/packages/coding-agent/examples/extensions/plan-mode) |
| Browser | Reuse existing browser tools before adding an adapter. | [Browser skill](../skills/browser/SKILL.md) |
| Notebook context | Bring notebook content into prompts. | [Notebook reader](../skills/notebook/SKILL.md) |
| PDF context | Add page-aware document context. | [Document analysis](../skills/document-analysis/SKILL.md) |
| Git checkpoints | Confirm snapshots and restoration of staged, unstaged, and untracked files; never push snapshot refs. | [Pi example](https://github.com/earendil-works/pi/blob/v1.0.3/packages/coding-agent/examples/extensions/git-checkpoint.ts) |
