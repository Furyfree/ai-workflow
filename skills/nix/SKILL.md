---
name: nix
description: Write, change, or review Nix - flake.nix, dev shells, packages, overlays, NixOS, nix-darwin and Home Manager. Use for "add a dev shell", "add a flake", "set up Nix in this repo", "package this for Nix", "update this package", "is X in unstable yet", "where should this tool go", "tilføj en dev shell", "sæt Nix op i projektet", "pak det til Nix", "opdater pakken", "er X kommet i unstable", "hvor skal værktøjet ligge". Not for running commands inside an existing dev shell or for diagnosing a running machine.
---

# Nix

The repository's AGENTS.md wins where it differs.

These are the defaults until something better comes along. Before a setup
plan or a new approach, check what Nix and the tools' own docs recommend now
with the research skill; when that differs, say so and propose updating this
skill.

## Where a tool goes

- Nix (`~/Projects/nix`): system, desktop, services, drivers, GUI apps, and
  anything that needs root, system libraries, or rollback with a generation.
- Mise (`configs/mise` in that repo): CLI tools and runtimes kept at `latest`
  and updated more often than the system, the same on Linux and Mac. NixOS
  runs Mise's downloads through nix-ld. Never move these into Nix.
- A repo's dev shell: the tools its own checks need, pinned by its
  `flake.lock`.

## Facts

Never state versions or option names from memory.

- Version on a branch:
  `nix eval --refresh --raw github:NixOS/nixpkgs/<branch>#<pkg>.version`.
  For the pin, use the rev in `flake.lock` instead of the branch.
- Merged in nixpkgs but not yet in the channel: find the nixpkgs PR with `gh`.
  Channels are usually a few days behind master.
- Options: search.nixos.org, Home Manager's option search, or the pinned
  source.

## Dev shells

- Use one `nixpkgs` input on `nixos-unstable`, with `legacyPackages`; no
  flake-utils or flake-parts.
- Use `mkShellNoCC`; use `mkShell` when something compiles or links native
  code, such as C, Rust or Swift.
- List the systems the repo runs on through `lib.genAttrs`.
- Tools in `packages`, plain variables in `env`. `shellHook` only for values
  that need the shell, such as `$HOME`, and to turn on the repo's Git hooks.
- Secrets: `.githooks/pre-commit` runs betterleaks on staged changes, turned on
  by `core.hooksPath` in `shellHook`. A repo that uses Lefthook, such as Loft,
  runs it there. Exceptions go in `.betterleaks.toml`, which is read only when
  passed with `-c`.
- `justfile`: `just check` runs every check at once and `just fix` repairs what
  it can. Give each recipe a comment and a group. In a new repo, copy
  `flake.nix`, `justfile` and `.githooks` from `~/Projects/homelab` and swap
  the tools; in an existing one keep its names, such as Loft's `just verify`.
- Python: uv, with `UV_PYTHON` from Nix and `UV_PYTHON_DOWNLOADS = "never"`.
  The language's own tool manages project dependencies and their lock file.
- Add `.envrc` with `use flake`, and `/.direnv` to `.gitignore`, so editors
  load the shell through nix-direnv. Exclude `.direnv` in tools that do not
  read `.gitignore`, such as basedpyright and Biome: it links to all of
  nixpkgs. The README lists what to run once per clone, starting with
  `direnv allow`, which I run myself.
- devenv only when a repo needs several services started together; just
  recipes first.
- Run checks as `nix develop --command just <recipe>`, also with direnv, and
  name that command in AGENTS.md.

## Packages

Take the first that works:

1. The nixpkgs package.
2. `.override` for package options.
3. `.overrideAttrs` for version, source or patches.
4. An overlay, only when other packages must see the change.
5. Your own `stdenv.mkDerivation (finalAttrs: { ... })` from the upstream
   release, pinned by `hash`, with a comment saying how to update it.
6. A new flake input, only for a project maintained as a flake.

- Newer than the channel: use an overlay guarded by
  `lib.versionOlder prev.<pkg>.version "<version>"`, with a comment linking
  the nixpkgs PR, so it switches itself off once the channel catches up.
- A patch: use `fetchpatch`, applied only while `pkgs.<pkg>.version` is the
  version it was made for, so it drops out at the next release. Link an issue
  that says when to remove it. Tell me that every machine then compiles the
  package itself.
- For a new hash: set `hash = lib.fakeHash;`, build, and copy the hash from
  the error. When `src` changes, update `cargoHash`, `vendorHash` or
  `npmDepsHash` too.
- Flakes ignore files Git does not track: `git add` new files first. Never use
  `path:.` to get around it: it copies ignored files such as `.env` into the
  Nix store, where every user can read them. Only system builds in the nix repo
  need `path:`, for their ignored `local/` data.

## NixOS, nix-darwin, Home Manager

- On NixOS, every system change goes through the nix repo and a rebuild.
  Never edit `/etc` or install system tools with `nix profile`.
- With `useGlobalPkgs = true`, overlays and unfree settings go in the
  system's `nixpkgs.*`; Home Manager's are ignored.
- Use an upstream option before your own module or a raw file.
- Use `mkDefault` and `mkForce` only to settle a real conflict.
- For settings that an app or I change in place: use `mkOutOfStoreSymlink`
  with an absolute path into the checkout, never a `./path` literal.
- Never raise `stateVersion` as part of an upgrade.
- On nixos-unstable, removed options fail evaluation. When a build breaks
  after an update, read the release notes.

## Verify

Build; never activate unless asked.

- NixOS: `nix build .#nixosConfigurations.<host>.config.system.build.toplevel`
- Mac: `nix build .#darwinConfigurations.<host>.system`; `nix flake check`
  skips it.
- Then run the repo's checks, such as `just check`. A build does not prove
  boot, login, sleep or rollback; say what needs a machine check.
