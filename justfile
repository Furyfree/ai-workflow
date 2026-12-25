[private]
default:
    @just --list

# Install the Node and Python dependencies
[group('setup')]
setup:
    pnpm install --frozen-lockfile --ignore-scripts
    uv sync --locked

# Link rules, skills and extensions into the agents
[group('setup')]
[positional-arguments]
install *args:
    python install.py "$@"

# Update the vendor skills
[group('update')]
update-vendor:
    python update_vendor.py

# The secret scan reads only real commits, because T3 Code keeps snapshots in .git.
# Run every check at the same time
[group('check')]
[parallel]
check: \
    (run "just lint") \
    (run "just typecheck-python") \
    (run "just typecheck-typescript") \
    (run "just test") \
    (run "nixfmt --check flake.nix") \
    (run "statix check") \
    (run "deadnix --fail flake.nix") \
    (run "betterleaks git --no-banner --redact --log-opts=HEAD .")

# Repair what the checks can repair
[group('check')]
fix:
    uv run --locked ruff check --fix .
    uv run --locked ruff format .
    pnpm exec biome check --write .
    nixfmt flake.nix
    statix fix
    deadnix --edit flake.nix

# Check Python and TypeScript style
[group('check')]
lint:
    uv run --locked ruff check .
    uv run --locked ruff format --check .
    pnpm run lint

# Type-check the Python code
[group('check')]
typecheck-python:
    uv run --locked basedpyright

# Type-check the TypeScript code
[group('check')]
typecheck-typescript:
    pnpm exec tsc --noEmit

# Run the TypeScript and Python tests
[group('check')]
test:
    pnpm test
    uv run --locked python -m unittest discover -s tests

# Print one check's result and its output together
[private]
run command:
    @out=$({{ command }} 2>&1) || { printf 'FAIL %s\n%s\n' {{ quote(command) }} "$out"; exit 1; }; echo PASS {{ quote(command) }}
