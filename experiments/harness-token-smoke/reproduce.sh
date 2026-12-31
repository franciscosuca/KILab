#!/usr/bin/env bash
set -uo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
PROMPT_FILE="$ROOT/prompt.txt"
MODEL='openai/gpt-6-luna'

if [[ "${1:-}" == "--dry-run" ]]; then
  printf 'Codex: %s via OpenRouter\n' "$MODEL"
  printf 'Hermes: %s via OpenRouter\n' "$MODEL"
  printf 'Pi: %s via OpenRouter\n' "$MODEL"
  printf 'Prompt: prompt.txt\n'
  exit 0
fi

if [[ ! -f "$PROMPT_FILE" ]]; then
  printf 'Missing prompt file: %s\n' "$PROMPT_FILE" >&2
  exit 1
fi

for cli in codex hermes pi git python3; do
  if ! command -v "$cli" >/dev/null 2>&1; then
    printf 'Required command not found: %s\n' "$cli" >&2
    exit 1
  fi
done

if [[ -z "${OPENROUTER_API_KEY:-}" ]]; then
  HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
  OPENROUTER_API_KEY="$(python3 - "$HERMES_HOME/.env" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
if path.is_file():
    for line in path.read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "OPENROUTER_API_KEY":
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            print(value, end="")
            break
PY
)"
  export OPENROUTER_API_KEY
fi

if [[ -z "$OPENROUTER_API_KEY" ]]; then
  printf 'OpenRouter key not found. Set OPENROUTER_API_KEY or add it to $HERMES_HOME/.env.\n' >&2
  exit 1
fi

RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)"
RUN_DIR="$ROOT/runs/$RUN_ID"
mkdir -p "$RUN_DIR"
cp "$PROMPT_FILE" "$RUN_DIR/prompt.txt"
PROMPT="$(cat "$PROMPT_FILE")"

make_workspace() {
  local name="$1"
  local work="$RUN_DIR/$name/workspace"
  mkdir -p "$work"
  git -C "$work" init -q
}

save_exit() {
  local name="$1"
  local status="$2"
  printf '%s\n' "$status" > "$RUN_DIR/$name/exit_code"
  printf '%s exit=%s\n' "$name" "$status"
}

for name in codex hermes pi; do
  make_workspace "$name"
done

printf 'Sending the shared prompt to 3 CLIs. Provider charges may apply.\n'
printf 'Run artifacts: %s\n' "$RUN_DIR"

WORK="$RUN_DIR/codex/workspace"
(
  cd "$WORK" || exit 1
  codex exec --json --ephemeral --ignore-user-config --ignore-rules \
    --model "$MODEL" --sandbox workspace-write --cd "$WORK" \
    --config 'model_provider="openrouter"' \
    --config 'model_reasoning_effort="minimal"' \
    --config 'model_providers.openrouter.name="OpenRouter"' \
    --config 'model_providers.openrouter.base_url="https://openrouter.ai/api/v1"' \
    --config 'model_providers.openrouter.env_key="OPENROUTER_API_KEY"' \
    --config 'model_providers.openrouter.wire_api="responses"' \
    "$PROMPT"
) > "$RUN_DIR/codex/events.jsonl" 2> "$RUN_DIR/codex/stderr.log"
RC=$?
save_exit codex "$RC"

WORK="$RUN_DIR/hermes/workspace"
hermes chat --query-file "$RUN_DIR/prompt.txt" --format stream-json \
  --provider openrouter --model "$MODEL" --reasoning minimal \
  --ignore-user-config --ignore-rules --max-turns 5 \
  --in "$WORK" --source tool \
  > "$RUN_DIR/hermes/events.jsonl" 2> "$RUN_DIR/hermes/stderr.log"
RC=$?
save_exit hermes "$RC"

WORK="$RUN_DIR/pi/workspace"
(
  cd "$WORK" || exit 1
  pi --mode json --provider openrouter --model "$MODEL" --thinking minimal \
    --no-extensions --no-skills --no-prompt-templates --no-context-files \
    --no-mcp --no-session -p -- "$PROMPT"
) > "$RUN_DIR/pi/events.jsonl" 2> "$RUN_DIR/pi/stderr.log"
RC=$?
save_exit pi "$RC"

printf 'Done. Check each events.jsonl, stderr.log, exit_code, and workspace/hello.py.\n'
