---
name: validate
description: Second opinion on a diff, plan, or file from the default set of other models, or a question put to the council, read-only. Use when the user says "validate", "validate this", "second opinion", "cross-check", "council", "valider", "få en second opinion", "få det tjekket af andre modeller". Not when the user names one model ("get opus to check") - that is the subagent skill.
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

Entries: `grok`, `claude`, `codex`, `agy`, `glm`, `opencode:<provider/model>`.
Leave out the model you are running as, except in a council; a model reviewing
itself is not a second opinion. Claude, Codex and Gemini run on rate-limited
subscriptions; add them only when the user says so ("validate, with codex
too").

## Council

Only when the user says "council", because it uses their Claude and GPT limits:
one flagship model each from Claude, GPT, and Gemini, also when you are one of
them.

Pick the contract:

- [prompt.txt](prompt.txt): a plain diff or code change. No lookups and no
  workers. Opening the one file with a command such as `cat` is allowed.
- [council.txt](council.txt): a question, or a plan that depends on facts
  outside the material.

"With research" or "research workers" from the user always means council.txt;
"no research" means prompt.txt.

1. Gather the material as in step 1 above and save it to a file outside the
   repository. Save the output of `git status --short` and `git diff HEAD` too,
   before any reviewer starts.
   For council.txt, first find the main facts yourself, following the
   [research skill](../research/SKILL.md), and check the ones that carry the
   decision at the source. Write the question, the facts (marked checked or
   not checked), evidence on both sides, and numbered sub-questions into the
   file. Leave out your own preference and conclusions: every member reads this
   file, so a slant there comes back looking like agreement.
2. In T3 Code, first run `VALIDATORS=" " "$dir/run.sh" <file>`: it does the key
   and origin checks and sends nothing. Handle exit 3 and 4 as in step 2 above,
   keep `VALIDATORS=" "` on a rerun, and delete the empty directory it prints.
   Then find the models with `orchestrator_capabilities` and start all three in
   one message, as the [subagent skill](../subagent/SKILL.md) says: use
   `delegate_task` with `role: "review"` and `mode: "async"` for the other
   providers, and a native agent for your own. Use high reasoning. Give each the
   contract and the file's absolute path. With prompt.txt, say that reading this
   one file, with `cat` if needed, is the only tool use allowed. Nothing
   technically stops these reviewers or their workers from editing, so compare
   with the saved output afterwards and report any change.

   With council.txt, also give each member:
   - A different research focus, so they don't all look up the same thing.
   - How to start its workers, which are Claude agents, at most two per member.
     GPT and Gemini use `delegate_task` with `role: "research"` and
     `mode: "async"`, then end their turn; the results wake them (`wait` is
     capped at 45 seconds). The Claude member uses its native agent tool with
     `run_in_background: false`, both workers in one message; the result of a
     background worker can miss the member and reach you instead.
   - The workers' exact model id, found with `orchestrator_capabilities` (never
     from memory), and reasoning. Default: a smaller Claude model at medium; a
     flagship at high when the user says "smart models".

   Elsewhere, run
   `VALIDATORS="claude@high codex@high agy:<flagship>@high" "$dir/run.sh" <file>`,
   with Gemini's flagship id from `agy models`. It does the same checks itself.
   Members can't look things up or have workers there: do the research yourself
   first, put it in the file, and say so.
3. Check each result as it arrives. A short "waiting for helpers" message is not
   a result: that member has not answered yet. When every reviewer you started
   is in, or reported unavailable, continue from step 4 above, and also check
   the claims that decide the answer. For a diff, give step 5's numbered list.
   For a question, give a short answer, where the members agree and disagree,
   then your recommendation. Run one round; another only when the user asks.
   Never loop for a score.
