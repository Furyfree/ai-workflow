#!/usr/bin/env bash
# Usage: run.sh [--events] [--edit|--review] <cli> [model] [effort]
# Task on stdin; text on stdout, or native JSON with --events.
# --events is for the Pi manager, which owns the process group and deadline.
set -euo pipefail
mode=read-only events=false
while [[ "${1:-}" == --* ]]; do
  case "$1" in
    --edit|--review) mode="${1#--}" ;;
    --events) events=true ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done
if (($# < 1 || $# > 3)); then
  echo 'usage: run.sh [--events] [--edit|--review] <cli> [model] [effort]' >&2
  exit 2
fi
[[ "${AI_WORKFLOW_SUBAGENT:-}" != 1 ]] || { echo 'nested subagents are disabled' >&2; exit 2; }
export AI_WORKFLOW_SUBAGENT=1
provider="$1" model="${2:-}" effort="${3:-}"
case "$provider" in
  claude)
    cmd=(claude -p --disallowed-tools "Agent,Workflow")
    $events && cmd+=(--output-format json)
    case "$mode" in
      read-only) cmd+=(--tools "Read,Grep,Glob" --strict-mcp-config) ;;
      review) cmd+=(--tools "" --strict-mcp-config) ;;
    esac
    [[ -z "$model" ]] || cmd+=(--model "$model")
    [[ -z "$effort" ]] || cmd+=(--effort "$effort")
    ;;
  grok)
    export GROK_DISABLE_AUTOUPDATER=1
    cmd=(grok --no-subagents)
    $events && cmd+=(--output-format json)
    # Grok treats --tools "" as all tools; never pass it.
    if [[ "$mode" != edit ]]; then cmd+=(--sandbox read-only --tools "read_file,grep,list_dir"); fi
    [[ -z "$model" ]] || cmd+=(-m "$model")
    [[ -z "$effort" ]] || cmd+=(--reasoning-effort "$effort")
    ;;
  codex)
    cmd=(codex exec --skip-git-repo-check -c agents.enabled=false -c features.multi_agent_v2=false)
    $events && cmd+=(--json)
    if [[ "$mode" != edit ]]; then cmd+=(-s read-only); fi
    [[ -z "$model" ]] || cmd+=(-m "$model")
    [[ -z "$effort" ]] || cmd+=(-c "model_reasoning_effort=\"$effort\"")
    cmd+=(-)
    ;;
  opencode)
    [[ -n "$model" ]] || { echo 'opencode needs a discovered provider/model' >&2; exit 2; }
    [[ -z "${OPENCODE_CONFIG_CONTENT:-}" ]] || {
      echo 'cannot combine subagent permissions with OPENCODE_CONFIG_CONTENT; ask before changing that override' >&2
      exit 2
    }
    selection="$model"
    if [[ -n "$effort" ]]; then
      [[ "$model" != *'#'* ]] || { echo 'pass the OpenCode variant either in the model or as effort, not both' >&2; exit 2; }
      selection+="#$effort"
    fi
    cmd=(opencode run --standalone -m "$selection" --agent)
    if [[ "$mode" == edit ]]; then
      export OPENCODE_CONFIG_CONTENT='{"agents":{"build":{"permissions":[{"action":"subagent","resource":"*","effect":"deny"}]}}}'
      cmd+=(build)
    else
      export OPENCODE_CONFIG_CONTENT='{"agents":{"ai-workflow-reader":{"mode":"primary","permissions":[{"action":"*","resource":"*","effect":"deny"},{"action":"read","resource":"*","effect":"allow"},{"action":"read","resource":"*.env","effect":"ask"},{"action":"read","resource":"*.env.*","effect":"ask"},{"action":"read","resource":"*.env.example","effect":"allow"},{"action":"glob","resource":"*","effect":"allow"},{"action":"grep","resource":"*","effect":"allow"}]}}}'
      cmd+=(ai-workflow-reader)
    fi
    $events && cmd+=(--format json)
    ;;
  pi)
    # Pi has no sandbox: read-only rests on the tool allowlist alone.
    cmd=(pi -p --no-session)
    $events && cmd+=(--mode json)
    case "$mode" in
      read-only) cmd+=(--no-extensions --tools "read,grep,find,ls") ;;
      review) cmd+=(--no-extensions --no-tools) ;;
      # Keep saved permission extensions, but omit delegation/codemode tools.
      edit) cmd+=(--tools "read,bash,edit,write,grep,find,ls") ;;
    esac
    [[ -z "$model" ]] || cmd+=(--model "$model")
    [[ -z "$effort" ]] || cmd+=(--thinking "$effort")
    ;;
  agy)
    ! $events || { echo 'the Pi manager does not support agy; run it without --events' >&2; exit 2; }
    cmd=(agy --input-format stream-json --output-format stream-json)
    # agy cannot turn off its helper agents, but these denies hold for them too.
    deny='"write_file(*)","command(*)","mcp(*)"'
    [[ "$mode" != review ]] || deny+=',"read_file(*)","read_url(*)","execute_url(*)"'
    if [[ "$mode" == edit ]]; then
      cmd+=(--mode accept-edits)
    else
      cmd+=(--settings "{\"permissions\":{\"deny\":[$deny]}}")
    fi
    [[ -z "$model" ]] || cmd+=(--model "$model")
    [[ -z "$effort" ]] || cmd+=(--effort "$effort")
    ;;
  *) echo "unknown CLI: $provider" >&2; exit 2 ;;
esac
if [[ "$provider" == grok || "$provider" == opencode || "$provider" == agy ]]; then
  tmp="$(mktemp -d)"
  trap 'rm -rf -- "$tmp"' EXIT
  trap 'exit 143' TERM
  trap 'exit 130' INT
  cat >"$tmp/prompt.txt"
  case "$provider" in
    grok) cmd+=(--prompt-file "$tmp/prompt.txt") ;;
    opencode) cmd+=(-f "$tmp/prompt.txt" -- "Follow the attached task.") ;;
    agy)
      # agy silently cuts a prompt at about 190 KB.
      (($(wc -c <"$tmp/prompt.txt") <= 180000)) || { echo 'prompt is over 180000 bytes; agy would cut it' >&2; exit 2; }
      # agy -p ignores stdin, so send the task as one JSON line.
      python3 -I -c 'import json, sys
prompt = sys.stdin.buffer.read().decode(errors="replace")
line = {"event": "user", "message": {"content": prompt}}
sys.stdout.buffer.write(json.dumps(line, ensure_ascii=False).encode() + b"\n")
' <"$tmp/prompt.txt" >"$tmp/input.jsonl"
      ;;
  esac
fi
# Managed runs stay in the manager's process group; GNU timeout would create
# another group. The manager kills the whole group after ten minutes.
if $events; then
  case "$provider" in
    grok|opencode) "${cmd[@]}" </dev/null ;;
    *) exec "${cmd[@]}" ;;
  esac
else
  # Grok High can exceed five minutes. Bound every standalone caller.
  case "$provider" in
    agy)
      status=0
      timeout -k 5 600 "${cmd[@]}" <"$tmp/input.jsonl" >"$tmp/output.jsonl" || status=$?
      # agy can exit 0 without an answer: only a SUCCESS result counts.
      python3 -I -c 'import json, sys
result = None
for line in sys.stdin.buffer:
    try:
        event = json.loads(line)
    except ValueError:
        continue
    if isinstance(event, dict) and event.get("event") == "result":
        result = event.get("result")
if not isinstance(result, dict):
    sys.exit("agy gave no result")
if result.get("status") != "SUCCESS":
    sys.exit("agy {}: {}".format(result.get("status"), result.get("error") or "no answer"))
sys.stdout.buffer.write(str(result.get("response", "")).encode(errors="replace") + b"\n")
' <"$tmp/output.jsonl" || { ((status)) || status=1; }
      exit "$status"
      ;;
    grok|opencode) timeout -k 5 600 "${cmd[@]}" </dev/null ;;
    *) exec timeout -k 5 600 "${cmd[@]}" ;;
  esac
fi
