---
name: validate
description: Second opinion on a diff, plan, or file from the default set of other models, read-only. Use when the user says "validate", "validate this", "second opinion", "cross-check", "council", "valider", "få en second opinion", "få det tjekket af andre modeller". Not when the user names one model ("get opus to check") - that is the subagent skill.
---

# Validate

[run.sh](run.sh) sits next to this SKILL.md. Set `dir` to the absolute path
of the directory this file was loaded from; never assume the working directory.

1. Gather the diff or plan and context. For uncommitted changes to tracked
   files, use `git diff HEAD`; for a branch, `git diff <base>...`. Neither shows
   new files: list them with `git ls-files --others --exclude-standard` and
   include the relevant ones. Never stage anything. Ask when the scope is
   unclear. Never include secrets. Use the
   [subagent skill](../subagent/SKILL.md) for provider routing, model discovery,
   and permission checks.
2. Use [prompt.txt](prompt.txt) as the review contract. For external CLIs,
   run `"$dir/run.sh" <file|-> ["what to focus on"]`; `-` reads stdin.
   It adds the contract, starts reviewers in parallel through the shared
   subagent launcher, and prints the directory holding their answers and logs.
   Exit 3 means it found a possible key and sent nothing: show the user those
   lines with the value masked, and rerun with `ALLOW_SECRETS=1` only after an
   explicit yes. Exit 4 means the repository's `origin` is not mine, or there
   is none, and it sent nothing: say so, and rerun with `ALLOW_FOREIGN=1`
   only after an explicit yes.
   For native reviewers, pass the same contract and collect their results.
3. Read every output. Each ends with `[exit N]`. Any other exit code (124 means
   it hit the time limit), or an empty answer, means that validator is
   unavailable; never count it as LGTM. Its `.log` says why. Do not retry
   it. Delete the output directory afterwards. Apply the same failure rule to
   native results.
4. Check each finding against the real code. Drop the ones that are wrong,
   duplicated, or outside what was asked.
5. Give the user one numbered list, blockers first: finding, its mark (blocker,
   should fix or nit), `file:line`, your recommendation. Correct a reviewer's
   mark when it is wrong. If all validators say LGTM, say that in one line.

Never fix anything until the user answers by number.

The default reviewer set and GLM alias are defined in [run.sh](run.sh).
Override the set with `VALIDATORS`; each entry is `provider[:model][@effort]`:

    git diff HEAD | "$dir/run.sh" -  # simple review
    VALIDATORS="grok@high claude:opus@high" "$dir/run.sh" change.diff  # hard review

Use low effort for a simple review and raise it for hard ones, within the
shared rules; an explicit user choice wins.

Entries: `grok`, `claude`, `codex`, `glm`, `opencode:<provider/model>`.
Leave out the model you are running as, except in a council; a model reviewing
itself is not a second opinion. Claude and Codex run on rate-limited
subscriptions; add them only when the user says so ("validate, with codex
too").

## Council

Only when the user says "council", because it uses their Claude and GPT limits:
one flagship model each from Claude, GPT, and Gemini, also when you are one of
them.

1. Gather the material as in step 1 above and save it to a file outside the
   repository. Save the output of `git status --short` and `git diff HEAD` too,
   before any reviewer starts.
2. In T3 Code, first run `VALIDATORS=" " "$dir/run.sh" <file>`: it does the key
   and origin checks and sends nothing. Handle exit 3 and 4 as in step 2 above,
   keep `VALIDATORS=" "` on a rerun, and delete the empty directory it prints.
   Then find the models with `orchestrator_capabilities` and start all three in
   one message, as the [subagent skill](../subagent/SKILL.md) says: use
   `delegate_task` with `role: "review"` and `mode: "async"` for the other
   providers, and a native agent for your own. Use high reasoning. Give each the
   contract in [prompt.txt](prompt.txt) and the file's absolute path, and say
   that reading this one file is the only tool use allowed. Nothing technically
   stops these reviewers from editing, so compare with the saved output
   afterwards and report any change.
   Elsewhere, run `VALIDATORS="claude@high codex@high" "$dir/run.sh" <file>`,
   which does the same checks itself, and say that Gemini is missing.
3. Check each result as it arrives. When every reviewer you started is in, or
   reported unavailable, continue from step 4 above. Run one round; another only
   when the user asks. Never loop for a score.
