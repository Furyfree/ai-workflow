---
name: tangled
description: Work with repositories, issues, pull requests, CI pipelines and secrets on Tangled (tangled.org, tngl.sh) through the `tangled` CLI. Use when the user says "open an issue on Tangled", "make a PR on Tangled", "check the Tangled pipeline", "opret et issue på Tangled", "lav en PR på Tangled", "tjek pipelinen på Tangled". Not for GitHub repositories (use pr or commit).
---

# Tangled

The official `tangled` CLI ships its own skill, which always matches the
installed version. Use that, not a copy here.

1. Run `tangled skill path`, read the whole file it prints, and follow it.
2. The shared rules still decide what needs my go: commits, pushes, issues,
   PRs and merges.
3. If `tangled` is not installed, say so and stop. On Windows it is in NixOS
   in WSL. Never install it or use another Tangled CLI instead.
4. Login is mine: ask me to run `tangled auth login <handle>`.
