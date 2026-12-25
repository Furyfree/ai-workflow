---
name: commit
description: Commit, and optionally push, on the current branch. Use when the user says "/commit", "commit this", "commit and push", "commit det", "lav et commit", "commit og push". Not in Pi, where the git extension's /commit does this, and not for pull requests (use pr).
---

# Commit

The request to commit is the go for this flow; every step below still waits
where it says so. Ask each question with the agent's question prompt
(AskUserQuestion in Claude Code), not in chat; use chat only when there is no
such prompt.

1. Check `git status`. Stop on a detached HEAD or an unfinished merge,
   rebase, cherry-pick, or revert, and say so.
2. If something is staged, commit only that. If nothing is staged, the commit
   covers every changed file and step 5's question names them. Stage nothing
   before the answer. If there is nothing to commit but there are unpushed
   commits, go to step 6 and offer Push or Cancel.
3. Read the diff of everything that will be committed, staged or not,
   including new untracked files. If it may contain a secret (key, token,
   password, private key, `.env`), show the file and line with the value
   masked, and ask for an explicit yes. Never print the value.
4. Draft one message. Subject: match the prefix and wording of
   `git log --oneline -15`, imperative, at most 72 characters, aim for 50, no
   trailing period. Add a body only for a reason the diff does not show;
   never restate the diff. Use the user's guidance if given.
5. Show the message, the files, and any earlier unpushed commits with the
   push destination (`git rev-parse --abbrev-ref @{push}`). Ask one question:
   Commit & push, Commit only, Edit message, or Cancel. With nothing staged,
   ask: Commit & push, Commit only, Pick files, or Cancel; an edited message
   can be typed as a free answer. After Pick files, ask which files, then this
   question again for them. Cancel leaves staging and files as they were.
6. With nothing staged, first stage exactly the files the question named.
   Commit with the message as approved. Push only if chosen, to that
   destination. Never use `--no-verify`, `--amend`, `--force`, or
   `--no-gpg-sign`.
7. A failed hook or commit: show the error, keep staging, do not retry. If
   the push is rejected because the remote has new commits, offer the pull
   skill; never force. Signing and push go through 1Password. A signing error
   or `Permission denied (publickey)` usually means 1Password is locked: ask
   me to unlock it, then retry once. Never turn off signing or change the
   remote to get around it.
