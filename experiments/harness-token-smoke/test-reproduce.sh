#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
OUTPUT="$(bash "$ROOT/reproduce.sh" --dry-run)"

for expected in \
  'Codex: openai/gpt-6-luna via OpenRouter' \
  'Hermes: openai/gpt-6-luna via OpenRouter' \
  'Pi: openai/gpt-6-luna via OpenRouter' \
  'Prompt: prompt.txt'; do
  case "$OUTPUT" in
    *"$expected"*) ;;
    *) printf 'Missing dry-run line: %s\n' "$expected" >&2; exit 1 ;;
  esac
done

printf 'Dry-run lists all 3 harnesses and the shared prompt.\n'
